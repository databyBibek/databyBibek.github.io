import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from editorial_dashboard import storage
from editorial_dashboard.publication import OwnerAction, stage_owner_release, staged_content_index
from editorial_dashboard.review import initialize_review, transition
from publication_rehearsal import ReleaseRejected
from release_validation.gate import Claim, Evidence, ReleaseCandidate, digest_candidate


class StudioPublicationTests(unittest.TestCase):
    def setUp(self):
        sandbox = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.multiple(storage, ROOT=sandbox, DATABASE=sandbox / "studio.db"))
        storage.initialize()
        initialize_review()
        body = "A queue holds pending jobs."
        self.draft = storage.create_draft("Queue basics", body)
        self.candidate = ReleaseCandidate(
            "synthetic", self.draft["title"], body, "/blog/queue-basics/",
            (Claim(body, ("public-evidence",)),),
            (Evidence("public-evidence", body, "https://example.org/queue", True, True),),
        )
        self.action = OwnerAction(self.draft["id"], 1, digest_candidate(self.candidate),
                                  None, "synthetic-session", True)

    def stage(self, action=None, candidate=None):
        return stage_owner_release(
            action or self.action, candidate or self.candidate,
            authenticate_owner=lambda token: "owner" if token == "synthetic-session" else None,
        )

    def approve(self, revision):
        transition(self.draft["id"], revision, "submit")
        transition(self.draft["id"], revision, "approve")

    def test_owner_action_editorial_approval_and_retry(self):
        self.approve(1)
        with self.assertRaisesRegex(ReleaseRejected, "explicit_owner_action_required"):
            self.stage(replace(self.action, confirm_publication=False))
        with self.assertRaisesRegex(ReleaseRejected, "owner_authentication_required"):
            self.stage(replace(self.action, session_credential="expired"))
        first = self.stage()
        self.assertEqual(first, self.stage())
        with storage.connect() as db:
            records = db.execute(
                "SELECT owner_id, draft_revision, candidate_digest FROM editorial_release_rehearsals"
            ).fetchall()
            package = db.execute("SELECT * FROM editorial_release_packages").fetchone()
        self.assertEqual([tuple(row) for row in records], [("owner", 1, self.action.candidate_digest)])
        self.assertEqual(package["revision_id"], first.revision_id)
        self.assertIn(b'permalink: "/blog/queue-basics/"', package["markdown"])
        self.assertNotIn(b"public-evidence", package["markdown"])
        self.assertNotIn(b"synthetic-session", package["markdown"])

    def test_review_and_exact_revision_and_grounding_required(self):
        with self.assertRaisesRegex(ReleaseRejected, "editorial_review_required"):
            self.stage()
        self.approve(1)
        with self.assertRaisesRegex(ReleaseRejected, "release_validation_failed"):
            self.stage(replace(self.action, candidate_digest="forged"))
        with self.assertRaisesRegex(ReleaseRejected, "candidate_content_mismatch"):
            self.stage(candidate=replace(self.candidate, title="Changed"))
        storage.save_draft("Updated", self.draft["content"], 1, self.draft["id"])
        with self.assertRaisesRegex(ReleaseRejected, "draft_revision_mismatch"):
            self.stage()

    def test_approval_does_not_make_private_evidence_publishable(self):
        self.approve(1)
        prohibited = replace(self.candidate, evidence=(replace(self.candidate.evidence[0], rights_authorized=False),))
        with self.assertRaisesRegex(ReleaseRejected, "release_validation_failed"):
            self.stage(replace(self.action, candidate_digest=digest_candidate(prohibited)), prohibited)

    def test_owner_can_restore_exact_prior_payload_as_a_fresh_revision(self):
        article_id = self.draft["id"]
        self.approve(1)
        first = self.stage()
        body = "A queue can limit pending work."
        edit = storage.save_draft(self.draft["title"], body, 1, article_id)
        self.approve(edit["revision"])
        revised = replace(self.candidate, body=body, claims=(Claim(body, ("public-evidence",)),),
                          evidence=(replace(self.candidate.evidence[0], excerpt=body),))
        second = self.stage(replace(self.action, draft_revision=2, candidate_digest=digest_candidate(revised),
                                    expected_public_revision=first.revision_id), revised)
        storage.save_draft(self.draft["title"], first.body, 2, article_id)
        self.approve(3)
        action = replace(self.action, draft_revision=3, expected_public_revision=second.revision_id,
                         restore_revision=first.revision_id)
        restored = self.stage(action)
        self.assertEqual(restored.restores_revision, first.revision_id)
        self.assertEqual(restored.previous_revision, second.revision_id)
        self.assertEqual(restored.canonical_path, first.canonical_path)
        self.assertNotEqual(restored.revision_id, first.revision_id)

    def test_staged_index_omits_private_fields_and_holds_tampered_packages(self):
        self.assertEqual(staged_content_index(), ())
        self.approve(1)
        self.stage()
        entry, = staged_content_index()
        self.assertEqual(entry.canonical_path, self.candidate.canonical_path)
        self.assertFalse(hasattr(entry, "reviewer_id"))
        self.assertFalse(hasattr(entry, "body"))
        with storage.connect() as db:
            db.execute("UPDATE editorial_release_packages SET markdown = ?", (b"changed",))
        with self.assertRaisesRegex(ReleaseRejected, "release_package_unavailable"):
            staged_content_index()

    def test_staged_index_rejects_release_row_metadata_or_body_mismatch(self):
        self.approve(1)
        self.stage()
        for column, original, changed in (
            ("title", self.candidate.title, "Changed title"),
            ("canonical_path", self.candidate.canonical_path, "/blog/changed/"),
            ("body", self.candidate.body, "Changed body"),
        ):
            with self.subTest(column=column):
                with storage.connect() as db:
                    db.execute(f"UPDATE editorial_release_rehearsals SET {column} = ?", (changed,))
                with self.assertRaisesRegex(ReleaseRejected, "release_package_unavailable"):
                    staged_content_index()
                with storage.connect() as db:
                    db.execute(f"UPDATE editorial_release_rehearsals SET {column} = ?", (original,))
                self.assertEqual(len(staged_content_index()), 1)

    def test_session_revocation_during_staging_rolls_back_output(self):
        self.approve(1)
        identities = iter(("owner", None))
        with self.assertRaisesRegex(ReleaseRejected, "owner_authentication_required"):
            stage_owner_release(self.action, self.candidate, authenticate_owner=lambda _: next(identities))
        self.assertEqual(staged_content_index(), ())

    def test_preview_synchronization_is_atomic_and_idempotent(self):
        self.approve(1)
        first = stage_owner_release(self.action, self.candidate, authenticate_owner=lambda _: "owner",
                                    synchronize_preview=True)
        replay = stage_owner_release(self.action, self.candidate, authenticate_owner=lambda _: "owner",
                                     synchronize_preview=True)
        self.assertEqual(first.revision_id, replay.revision_id)
        with storage.connect() as db:
            self.assertEqual(tuple(db.execute("SELECT * FROM editorial_preview_destinations").fetchone()),
                             (first.canonical_path, first.revision_id))
            db.execute("DELETE FROM editorial_preview_destinations")
        body = "Pending work can occupy a queue."
        storage.save_draft(self.draft["title"], body, 1, self.draft["id"])
        self.approve(2)
        revised = replace(self.candidate, body=body, claims=(Claim(body, ("public-evidence",)),),
                          evidence=(replace(self.candidate.evidence[0], excerpt=body),))
        action = replace(self.action, draft_revision=2, candidate_digest=digest_candidate(revised),
                         expected_public_revision=first.revision_id)
        with self.assertRaisesRegex(ReleaseRejected, "preview_destination_stale"):
            stage_owner_release(action, revised, authenticate_owner=lambda _: "owner", synchronize_preview=True)
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM editorial_release_rehearsals").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM editorial_release_packages").fetchone()[0], 1)

    def test_editorial_audit_survives_withdrawal_and_excludes_draft_content(self):
        from editorial_dashboard.activity import recent_activity
        from editorial_dashboard.website_settings import initialize_settings

        initialize_settings()
        self.approve(1)
        transition(self.draft["id"], 1, "return")
        transition(self.draft["id"], 1, "return")
        with storage.connect() as db:
            rows = db.execute("SELECT action, previous_state, next_state FROM editorial_review_events ORDER BY id")
            self.assertEqual([tuple(row) for row in rows], [
                ("submit", "draft", "review"), ("approve", "review", "approved"),
                ("return", "approved", "draft"),
            ])
        activity = recent_activity()
        self.assertIn("Editorial review updated · return", {item["kind"] for item in activity})
        self.assertNotIn(self.candidate.title, repr(activity))
        self.assertNotIn(self.candidate.body, repr(activity))

    def test_preview_recovery_rebuilds_missing_pointer_from_exact_verified_history(self):
        from editorial_dashboard.publication import preview_content_index, recover_preview_destination

        self.approve(1)
        staged = stage_owner_release(self.action, self.candidate, authenticate_owner=lambda _: "owner",
                                     synchronize_preview=True)
        with storage.connect() as db:
            db.execute("DELETE FROM editorial_preview_destinations")
        options = dict(credential="session", confirmed=True, authenticate_owner=lambda _: "owner")
        with self.assertRaisesRegex(ReleaseRejected, "preview_history_unavailable"):
            recover_preview_destination(staged.canonical_path, "wrong-revision", **options)
        self.assertEqual(preview_content_index(), ())
        self.assertTrue(recover_preview_destination(staged.canonical_path, staged.revision_id, **options))
        self.assertEqual(preview_content_index(), staged_content_index())
        self.assertFalse(recover_preview_destination(staged.canonical_path, staged.revision_id, **options))
        with storage.connect() as db:
            self.assertEqual([row[0] for row in db.execute(
                "SELECT action FROM editorial_preview_journal ORDER BY sequence"
            )], ["synchronized", "restored"])
            db.execute("DELETE FROM editorial_preview_destinations")
            db.execute("UPDATE editorial_release_packages SET markdown = ?", (b"altered",))
        with self.assertRaisesRegex(ReleaseRejected, "release_package_unavailable"):
            recover_preview_destination(staged.canonical_path, staged.revision_id, **options)
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM editorial_preview_destinations").fetchone()[0], 0)
