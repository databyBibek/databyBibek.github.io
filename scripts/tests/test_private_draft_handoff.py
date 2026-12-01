"""Integration with real SQLite registries and synthetic local H.2 storage."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from editorial_intelligence import Action, Article, Evidence, Finding, Proposal, plan_editorial
from grounded_drafts.contracts import DraftKind, EvidenceKind, EvidenceRef, SectionRole
from grounded_drafts.engine import ExtractiveDraftProvider
from private_draft_handoff import HandoffRequest, UnitDesignation, handoff_private_draft
from private_library.contracts import (
    DiscoverySnapshot, Extraction, KnowledgeUnit, Observation, Page, Rights, SourceIdentity,
)
from private_library.sqlite_registry import SQLiteRegistry


MIME = "text/plain"
SCOPE = "synthetic-editor-handoff"
RIGHTS = Rights("owned", "internal", True, "denied")
UNIT = KnowledgeUnit("synthetic-unit", "Synthetic excerpt.\n## Approval is not a workflow action.", Page(2))


class ArticleIndex:
    def find(self, article_id):
        return Article(article_id, "/blog/2000/01/01/synthetic-target/")


class PrivateDraftHandoffTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.private = root / "registry.sqlite3"
        self.editor = root / "editorial.sqlite3"

        # H.2's current module sets a restrictive umask when imported. Restore
        # process settings while still exercising its actual storage functions.
        previous = os.umask(0o077)
        try:
            from editorial_dashboard import storage
        finally:
            os.umask(previous)
        self.storage = storage
        self.enterContext(patch.multiple(storage, ROOT=root, DATABASE=self.editor))
        self.storage.initialize()

        self.registry = self.enterContext(SQLiteRegistry(
            self.private, scope=SCOPE, supported_mime_types={MIME},
        ))
        self.source, self.request = self.populate(self.registry)

    def populate(self, registry, provider="synthetic-fixture", *, quality="usable"):
        source = SourceIdentity(provider, "synthetic-source")
        observed, = registry.reconcile(DiscoverySnapshot(
            registry.scope, 1, True, (Observation(source, "r1", MIME),),
        ))
        registry.set_rights(observed.source_id, "r1", RIGHTS)
        lease = registry.claim(observed.source_id)
        registry.complete(lease, Extraction(source, "r1", "fixture-1", (replace(UNIT, quality=quality),)))
        planned = Evidence(observed.source_id, "r1", UNIT.key, UNIT.location, True, RIGHTS)
        plan, = plan_editorial((Proposal("synthetic-plan", Finding.NEW, (planned,)),), ArticleIndex())
        self.assertEqual(plan.action, Action.CREATE)
        designation = UnitDesignation(
            EvidenceRef(observed.source_id, "r1", UNIT.key, UNIT.location),
            EvidenceKind.REFERENCE, SectionRole.CONTEXT,
        )
        return source, HandoffRequest(plan, "Synthetic grounded draft", DraftKind.ARTICLE, (designation,), True)

    def handoff(self, request=None, *, provider=None, database=None):
        return handoff_private_draft(self.registry, database or self.editor,
                                     request or self.request, provider=provider)

    def assert_no_import(self):
        self.assertEqual([row["id"] for row in self.storage.list_drafts()], [1])
        with sqlite3.connect(self.editor) as db:
            self.assertIsNone(db.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'private_draft_handoffs'",
            ).fetchone())

    def test_stages_a_draft_only_with_private_typed_citations(self):
        result = self.handoff()
        self.assertEqual((result.status, result.imported_revision), ("staged", 1))
        draft = self.storage.get_draft(result.draft_id)
        self.assertEqual((draft["title"], draft["status"], draft["revision"]),
                         ("Synthetic grounded draft", "draft", 1))
        self.assertIn("> Synthetic excerpt.", draft["content"])
        self.assertIn("> ## Approval is not a workflow action.", draft["content"])
        ref = self.request.designations[0].reference
        self.assertNotIn(ref.source_id, draft["content"])
        self.assertNotIn(ref.unit_key, draft["content"])
        self.assertEqual(len(self.storage.get_revisions(result.draft_id)), 1)
        with sqlite3.connect(self.editor) as db:
            provenance, = db.execute("SELECT provenance FROM private_draft_handoffs").fetchone()
            self.assertEqual(json.loads(provenance)["citations"], [{
                "source_id": ref.source_id, "revision": "r1", "unit_key": UNIT.key,
                "locator_type": "Page", "locator": {"number": 2},
                "section_role": "context", "evidence_kind": "reference",
            }])
            self.assertIsNone(db.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'editorial_reviews'",
            ).fetchone())

    def test_replay_reuses_original_revision_without_provider_or_editor_overwrite(self):
        result = self.handoff()
        self.storage.save_draft("Human draft title", "Human body", 1, result.draft_id)
        with patch("private_draft_handoff.draft_article", side_effect=AssertionError("should not rerun")):
            replay = self.handoff()
        self.assertEqual((replay.status, replay.draft_id, replay.imported_revision),
                         ("reused", result.draft_id, 1))
        self.assertEqual(self.storage.get_draft(replay.draft_id)["revision"], 2)
        self.assertEqual(self.storage.get_draft(replay.draft_id)["content"], "Human body")
        self.assertEqual(self.handoff(replace(self.request, title="Different request")).reason,
                         "plan_identity_conflict")
        self.assertEqual(len(self.storage.list_drafts()), 2)

    def test_concurrent_handoffs_create_one_draft_and_provenance_record(self):
        barrier = Barrier(2, timeout=8)

        class WaitingSelector(ExtractiveDraftProvider):
            def select(self, request):
                barrier.wait()
                return super().select(request)

        def worker():
            with SQLiteRegistry(self.private, scope=SCOPE, supported_mime_types={MIME}) as registry:
                return handoff_private_draft(registry, self.editor, self.request, provider=WaitingSelector())

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [future.result(timeout=12) for future in (workers.submit(worker), workers.submit(worker))]
        self.assertEqual({item.status for item in results}, {"staged", "reused"})
        self.assertEqual(len({item.draft_id for item in results}), 1)
        self.assertEqual(len(self.storage.list_drafts()), 2)

    def test_revoked_processing_blocks_replay_even_at_same_revision(self):
        result = self.handoff()
        ref = self.request.designations[0].reference
        # Publication authorization alone cannot restore processing permission.
        self.registry.set_rights(ref.source_id, "r1", Rights("owned", "internal", False, "authorized"))
        self.assertEqual(self.handoff().reason, "evidence_requires_review")
        self.assertEqual(self.storage.get_draft(result.draft_id)["status"], "draft")

    def test_stale_revision_holds_even_when_the_prior_revision_can_be_read(self):
        self.registry.reconcile(DiscoverySnapshot(
            SCOPE, 2, True, (Observation(self.source, "r2", MIME),),
        ))
        ref = self.request.designations[0].reference
        self.assertEqual(self.registry.read_units(ref.source_id, "r1")[0].unit, UNIT)
        self.assertEqual(self.handoff().reason, "evidence_requires_review")
        self.assert_no_import()

    def test_revocation_and_restoration_during_provider_work_invalidates_snapshot(self):
        registry = self.registry
        ref = self.request.designations[0].reference

        class ChangingSelector(ExtractiveDraftProvider):
            def select(self, request):
                registry.set_rights(ref.source_id, "r1", Rights("owned", "internal", False, "denied"))
                registry.set_rights(ref.source_id, "r1", RIGHTS)
                return super().select(request)

        self.assertEqual(self.handoff(provider=ChangingSelector()).reason, "evidence_changed")
        self.assert_no_import()
        self.assertEqual(self.handoff().status, "staged")

    def test_hold_unapproved_unavailable_and_mismatched_evidence(self):
        self.assertEqual(self.handoff(replace(self.request, approved_for_drafting=False)).reason,
                         "plan_requires_review")
        held = replace(self.request.plan, action=Action.HOLD)
        self.assertEqual(self.handoff(replace(self.request, plan=held)).reason, "plan_requires_review")
        wrong = replace(self.request.designations[0], reference=replace(
            self.request.designations[0].reference, locator=Page(3),
        ))
        self.assertEqual(self.handoff(replace(self.request, designations=(wrong,))).reason,
                         "evidence_requires_review")
        self.registry.reconcile(DiscoverySnapshot(SCOPE, 2, True, ()))
        self.assertEqual(self.handoff().reason, "evidence_requires_review")
        self.assert_no_import()

    def test_production_scope_provider_and_uncertain_unit_cannot_stage(self):
        for scope, provider, quality in (
            ("production", "synthetic-fixture", "usable"),
            ("synthetic-second", "google-drive", "usable"),
            ("synthetic-third", "synthetic", "uncertain"),
        ):
            with self.subTest(scope=scope):
                with SQLiteRegistry(
                    self.private.with_name(scope + ".sqlite3"), scope=scope, supported_mime_types={MIME},
                ) as registry:
                    _, request = self.populate(registry, provider, quality=quality)
                    result = handoff_private_draft(registry, self.editor, request)
                    self.assertEqual(result.reason, "outside_synthetic_scope"
                                     if scope == "production" else "evidence_requires_review")
        self.assert_no_import()

    def test_editor_failure_rolls_back_provenance_draft_and_revision(self):
        with sqlite3.connect(self.editor) as db:
            db.execute("""
                CREATE TRIGGER stop_new BEFORE INSERT ON revisions WHEN new.draft_id > 1
                BEGIN SELECT RAISE(ABORT, 'fixture rollback'); END
            """)
        self.assertEqual(self.handoff().reason, "private_store_unavailable")
        self.assert_no_import()
        with sqlite3.connect(self.editor) as db:
            db.execute("DROP TRIGGER stop_new")
        self.assertEqual(self.handoff().status, "staged")

    def test_editor_path_must_be_an_existing_owner_only_regular_database(self):
        missing = self.editor.with_name("missing.sqlite3")
        self.assertEqual(self.handoff(database=missing).reason, "private_store_unavailable")
        self.assertFalse(missing.exists())
        alias = self.editor.with_name("symlink.sqlite3")
        alias.symlink_to(self.editor)
        self.assertEqual(self.handoff(database=alias).reason, "private_store_unavailable")
        self.editor.chmod(0o644)
        self.assertEqual(self.handoff().reason, "private_store_unavailable")
        self.editor.chmod(0o600)
        self.assert_no_import()

    def test_revision_plan_records_target_without_editing_existing_or_public_state(self):
        evidence = self.request.plan.evidence
        revised, = plan_editorial((Proposal(
            "synthetic-revision-plan", Finding.CORRECTION, evidence, "existing-synthetic",
        ),), ArticleIndex())
        self.assertEqual(revised.action, Action.REVISE)
        original = self.storage.get_draft(1)
        result = self.handoff(replace(self.request, plan=revised))
        self.assertEqual(result.status, "staged")
        self.assertNotEqual(result.draft_id, 1)
        self.assertEqual(self.storage.get_draft(1), original)
        with sqlite3.connect(self.editor) as db:
            provenance, = db.execute("SELECT provenance FROM private_draft_handoffs").fetchone()
        self.assertEqual(json.loads(provenance)["target"]["canonical_url"], revised.article.canonical_url)


    def test_private_intake_to_owner_release_index_keeps_source_provenance_private(self):
        from editorial_dashboard.owner_auth import OwnerAuth
        from editorial_dashboard.publication import OwnerAction, stage_owner_release, staged_content_index
        from editorial_dashboard.review import initialize_review, transition
        from publication_rehearsal import ReleaseRejected
        from release_validation.gate import Claim, Evidence as ReleaseEvidence, ReleaseCandidate, digest_candidate

        imported = self.handoff()
        initialize_review()
        body = "A queue holds pending jobs."
        draft = self.storage.save_draft("Queues", body, imported.imported_revision, imported.draft_id)
        release = ReleaseCandidate(
            "public-fixture", draft["title"], draft["content"], "/blog/queue-basics/",
            (Claim(body, ("fixture-reference",)),),
            (ReleaseEvidence("fixture-reference", body, "https://example.org/queues", True, True),),
        )
        auth = OwnerAuth("synthetic_owner_secret_for_pipeline_123456")
        token, _ = auth.login("synthetic_owner_secret_for_pipeline_123456")
        action = OwnerAction(draft["id"], draft["revision"], digest_candidate(release), None, token, True)

        def owner(credential):
            return "synthetic-owner" if auth.session(credential) else None

        with self.assertRaisesRegex(ReleaseRejected, "editorial_review_required"):
            stage_owner_release(action, release, authenticate_owner=owner)

        transition(draft["id"], draft["revision"], "submit")
        transition(draft["id"], draft["revision"], "approve")
        self.assertEqual(staged_content_index(), ())
        with self.assertRaisesRegex(ReleaseRejected, "explicit_owner_action_required"):
            stage_owner_release(replace(action, confirm_publication=False), release, authenticate_owner=owner)

        staged = stage_owner_release(action, release, authenticate_owner=owner)
        entry, = staged_content_index()
        self.assertEqual(entry.canonical_path, staged.canonical_path)
        with self.storage.connect() as db:
            package = db.execute("SELECT markdown FROM editorial_release_packages").fetchone()[0]
        self.assertNotIn(self.request.designations[0].reference.source_id.encode(), package)
        self.assertNotIn(b"fixture-reference", package)
        self.assertEqual(self.handoff().status, "reused")
        self.assertEqual(self.storage.get_draft(imported.draft_id)["content"], body)
        auth.logout(token)
        with self.assertRaisesRegex(ReleaseRejected, "owner_authentication_required"):
            stage_owner_release(action, release, authenticate_owner=owner)
