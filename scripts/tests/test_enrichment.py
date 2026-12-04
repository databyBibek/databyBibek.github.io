import shutil
import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from private_library.contracts import DiscoverySnapshot, Extraction, KnowledgeUnit, Page, Rights
from private_library.duplicate_intelligence import TokenShingleSimilarity
from private_library.enrichment_registry import ACTIONS, KINDS, EnrichmentRegistry
from private_library.relationship_contracts import Evidence, Ref
from private_library.sqlite_registry import MIGRATION_2, SQLiteRegistry
from test_private_registry import DOC, DIGEST, GRANT, observation


BASE = (
    "The calibration technician uses a reference probe in a stable laboratory chamber. "
    "Allow the chamber to settle before taking readings at each measurement position. "
    "Record the reference reading alongside ambient conditions and the equipment identifier. "
    "Compare the response with the expected range and repeat any inconsistent observation. "
    "Retain the raw readings and the final calibration certificate with the procedure."
)
EXTENSION = (
    " Archive the calibration worksheet alongside its maintenance history and include a summary of instrumentation "
    "conditions for later review. Preserve a copy of the approved worksheet so future technicians can trace "
    "changes in the procedure and understand earlier decisions about uncertainty."
)
OTHER = (
    "The museum curator records textile condition before arranging the exhibition. The conservation assistant "
    "chooses suitable backing materials and prepares a separate label for each artwork. "
    "Prepare the display cases and write an accessible interpretation of the artist's original approach."
)
RELATED = " ".join(BASE.split()[:47]) + (
    " Document how instrumentation uncertainty determines whether a second measurement is warranted. "
    "Explain the preparation requirements when a different reference probe is selected."
)
TEMPLATE = " ".join(f"Documentation review includes checklist stage {word} before circulation to the coordinator."
                    for word in ("alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa"))
CONFLICT = BASE + " Set the calibration interval to 30 days."
BOOTHS = ("Internal meeting planning uses a shared calendar to organize volunteer sessions across several venues. "
          "Assign an organizer to each workshop and account for room capacity, accessibility, and visitor transport.")


PAIR_CASES = (
    ("identical extracted phrasing", BASE, BASE, "near_duplicate"),
    ("formatting", BASE, "  " + BASE.replace(" ", "  "), "near_duplicate"),
    ("light copy editing", BASE, BASE.replace("technician", "operator"), "near_duplicate"),
    ("punctuation", BASE, BASE.replace("observation.", "observation;"), "near_duplicate"),
    ("extension", BASE, BASE + EXTENSION, "additional_information_candidate"),
    ("extension reversed", BASE + EXTENSION, BASE, "additional_information_candidate"),
    ("related material", BASE, RELATED, "complementary_candidate"),
    ("parameter conflict", CONFLICT, CONFLICT.replace("30", "60"), "conflict_candidate"),
    ("negation conflict", BASE + " Reports may include equipment identifiers.",
     BASE + " Reports may not include equipment identifiers.", "conflict_candidate"),
    ("template reuse", TEMPLATE + "\n\n" + OTHER, TEMPLATE + "\n\n" + BOOTHS, "uncertain"),
    ("unrelated with same wording", BASE, OTHER, "new_topic_candidate"),
    ("unrelated content", BASE, BOOTHS, "new_topic_candidate"),
    ("under-specified", "Maintenance complete.", "Documentation complete.", "uncertain"),
)


class SimilarityTests(unittest.TestCase):
    def test_synthetic_relationship_dispositions(self):
        provider = TokenShingleSimilarity()
        for label, a, b, expected in PAIR_CASES:
            with self.subTest(label=label):
                self.assertEqual(provider.assess(a, b).disposition, expected)


    def test_spelled_out_measurement_change_is_a_conflict_candidate(self):
        first = "Measure recovery on the internal staging database after restoring a four-hour-old copy."
        second = first.replace("four-hour", "six-hour")
        result = TokenShingleSimilarity().assess(first, second)
        self.assertEqual(result.kind, "conflicting_information")


class RegistryFixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "registry.sqlite3"
        self.sequence = 0
        self.registry = self.open_registry()
        self.addCleanup(self.registry.close)

    def open_registry(self, registry_type=EnrichmentRegistry, path=None):
        return registry_type(path or self.path, scope="synthetic", supported_mime_types={DOC})

    def ingest(self, name, text, *, revision="1", digest=None, quality="usable", registry=None):
        registry = registry or self.registry
        self.sequence += 1
        item = observation(name, revision, digest=digest)
        source, = registry.reconcile(DiscoverySnapshot("synthetic", self.sequence, False, (item,)))
        registry.set_rights(source.source_id, revision, GRANT)
        lease = registry.claim(source.source_id)
        if lease:
            registry.complete(lease, Extraction(lease.identity, revision, "synthetic-v1", (
                KnowledgeUnit("u", text, Page(1), quality),
            ), digest))
        return Ref("revision", source.source_id, revision)

    @staticmethod
    def unit(ref):
        return Ref("unit", ref.identifier, ref.revision, "u")

class EnrichmentTests(RegistryFixture):
    def test_raw_and_unit_exact_links_preserve_c1_dedup_and_rights(self):
        a = self.ingest("ab", BASE, digest=DIGEST)
        b = self.ingest("xy", BASE, digest=DIGEST)
        result = self.registry.assess_pair(a, b)
        relationship, = [self.registry.relationship(key) for key in result.relationship_ids]
        self.assertEqual((result.disposition, relationship.kind, relationship.status),
                         ("identical_source", "exact_duplicate", "verified"))
        self.assertEqual(self.registry.get_revision(b.identifier, "1").duplicate_of, (a.identifier, "1"))
        self.assertEqual(self.registry.read_units(b.identifier, "1"), ())
        self.assertEqual(self.registry.get_revision(b.identifier, "1").rights.publication, "denied")
        c = self.ingest("other", BASE)
        result = self.registry.assess_pair(self.unit(a), self.unit(c))
        self.assertEqual(result.disposition, "identical_unit_text")

    def test_inference_across_filenames_is_idempotent_and_review_is_append_only(self):
        a = self.ingest("ab", BASE)
        b = self.ingest("xy", BASE.replace("technician", "operator"))
        first = self.registry.assess_pair(a, b)
        self.assertEqual(first.disposition, "near_duplicate")
        self.assertEqual(first, self.registry.assess_pair(b, a))
        key, = first.relationship_ids
        self.assertEqual(self.registry.relationship(key).status, "inferred")
        review = Evidence("human_review", (self.unit(a), self.unit(b)), "Synthetic comparison checked.")
        self.registry.review_relationship(key, "verified", review)
        self.registry.review_relationship(key, "verified", review)
        self.assertEqual([r.status for r in self.registry.relationship(key).reviews], ["inferred", "verified"])
        self.assertEqual(self.registry.read_units(a.identifier, "1")[0].classification_status, "unclassified")

    def test_conflicting_revisions_and_corrections_preserve_both_units(self):
        a = self.ingest("source", CONFLICT)
        b = self.ingest("source", CONFLICT.replace("30", "60"), revision="2")
        result = self.registry.assess_pair(a, b)
        self.assertEqual(result.disposition, "conflict_candidate")
        relationships = {edge.kind: edge for edge in self.registry.relationships_for(a)}
        self.assertEqual(relationships["revision"].left, b)
        self.assertEqual(relationships["revision"].status, "verified")
        self.assertEqual(relationships["conflicting_information"].status, "inferred")
        proof = Evidence("reviewed_notice", (b, a), "Synthetic erratum.")
        correction = self.registry.propose_relationship("correction", b, a, proof)
        self.registry.review_relationship(correction, "verified", proof)
        self.assertIn("30 days", self.registry.read_units(a.identifier, "1")[0].unit.text)
        self.assertIn("60 days", self.registry.read_units(b.identifier, "2")[0].unit.text)

    def test_collection_history_and_article_proposals_preserve_url(self):
        a = self.ingest("same-folder-a", BASE)
        b = self.ingest("completely-different-name", OTHER)
        project = self.registry.create_collection("Synthetic project", "project")
        same_label = self.registry.create_collection("Synthetic project", "project")
        self.assertNotEqual(project, same_label)
        evidence = Evidence("synthetic_manifest", (a, b), "Verified association for test.")
        source = Ref("source", a.identifier)
        with self.assertRaisesRegex(ValueError, "pin a source revision"):
            self.registry.set_membership(project, source, active=True,
                                         evidence=Evidence("folder_match", (source,)))
        self.registry.set_membership(project, source, active=True, evidence=evidence)
        self.registry.set_membership(project, b, active=True, evidence=evidence)
        self.registry.set_membership(project, b, active=True, evidence=evidence)
        self.assertEqual(set(self.registry.collection_members(project)), {source, b})
        self.registry.set_membership(project, b, active=False, evidence=evidence)
        self.assertEqual(self.registry.collection_members(project), (source,))
        self.assertEqual([event[1] for event in self.registry.membership_history(project)], [True, True, False])
        self.assertEqual(self.registry.collection(project).kind, "project")

        publication = self.registry.register_publication("article", "/blog/synthetic/", "v1")
        newer = self.registry.register_publication("article", "/blog/synthetic/", "v2")
        self.assertNotEqual(publication, newer)
        with self.assertRaisesRegex(ValueError, "cannot be replaced"):
            self.registry.register_publication("article", "/different/", "v3")
        series = Ref("series", "D01-synthetic-series")
        for action in ACTIONS:
            target = series if action == "extend_learning_series" else publication if action == "revise_article" else None
            proposal = self.registry.propose_article_action(action, project, evidence, target=target)
            self.assertEqual(proposal, self.registry.propose_article_action(action, project, evidence, target=target))
        self.assertEqual(len(self.registry.article_proposals_for(project)), len(ACTIONS))
        for kind in KINDS:
            left, target = self.unit(a), publication
            if kind in ("exact_duplicate", "near_duplicate"):
                target = self.unit(b)
            elif kind == "revision":
                left, target = newer, publication
            elif kind == "related_learning_series":
                target = series
            key = self.registry.propose_relationship(kind, left, target, evidence)
            self.assertEqual(self.registry.relationship(key).status, "proposed")
        with self.assertRaisesRegex(ValueError, "comparable source"):
            self.registry.propose_relationship("exact_duplicate", self.unit(a), publication, evidence)

    def test_unavailable_provenance_hides_relationships_without_granting_processing(self):
        a = self.ingest("a", BASE)
        b = self.ingest("b", BASE)
        project = self.registry.create_collection("Synthetic project", "project")
        evidence = Evidence("synthetic_manifest", (a, b))
        edge = self.registry.propose_relationship("same_project", a, b, evidence)
        self.registry.set_membership(project, a, active=True, evidence=evidence)
        self.registry.propose_article_action("hold_for_review", project, evidence)
        self.registry.set_rights(b.identifier, b.revision, Rights())
        provider = unittest.mock.Mock()
        with self.assertRaises(PermissionError):
            self.registry.assess_pair(a, b, similarity=provider)
        provider.assess.assert_not_called()
        self.assertEqual(self.registry.relationships_for(a), ())
        self.assertEqual(self.registry.collection_members(project), ())
        self.assertEqual(self.registry.article_proposals_for(project), ())
        self.assertIsNone(self.registry.claim(b.identifier, retry_failed=True))
        with self.assertRaises(PermissionError):
            self.registry.relationship(edge)
        with self.assertRaises(PermissionError):
            self.registry.read_units(b.identifier, "1")
        self.assertEqual(self.registry.get_revision(b.identifier, "1").rights, Rights())

    def test_reviewed_classification_reuse_preserves_unclassified_history(self):
        from knowledge_classifier import load_taxonomy

        a = self.ingest("a", BASE)
        b = self.ingest("b", BASE)
        left, right = self.unit(a), self.unit(b)
        taxonomy = load_taxonomy()
        evidence = Evidence("synthetic_review", (left, right))
        self.registry.record_classification(right, status="unclassified", taxonomy_version=taxonomy.version,
                                            classifier_version="v3", evidence=evidence)
        self.registry.assess_pair(left, right)
        self.assertEqual(self.registry.classification_history(right)[0].status, "unclassified")
        selected = taxonomy.categories[0].category_id
        for ref in (left, right, right):
            self.registry.record_classification(ref, status="classified", category_id=selected,
                                                taxonomy_version=taxonomy.version, classifier_version="review",
                                                evidence=evidence)
        self.assertEqual([item.category_id for item in self.registry.classification_history(right)], [None, selected])
        with self.assertRaisesRegex(ValueError, "Unknown approved category"):
            self.registry.record_classification(right, status="classified", category_id="D09-unapproved",
                                                taxonomy_version=taxonomy.version, classifier_version="review",
                                                evidence=evidence)
        self.assertEqual(self.registry.read_units(b.identifier, "1")[0].classification_status, "unclassified")

    def test_uncertain_units_and_interrupted_relationship_writes(self):
        a = self.ingest("first", BASE, quality="uncertain")
        b = self.ingest("second", BASE)
        self.assertEqual(self.registry.assess_pair(a, b).disposition, "uncertain")
        self.assertEqual(self.registry.relationships_for(a), ())
        latest = self.ingest("second", BASE + EXTENSION, revision="2")

        class Interrupted:
            version = "synthetic-interruption"
            def assess(self, left, right):
                raise RuntimeError("synthetic worker failure")

        with self.assertRaises(RuntimeError):
            self.registry.assess_pair(b, latest, similarity=Interrupted())
        self.assertEqual(self.registry.relationships_for(b), ())
        recovered = self.registry.assess_pair(b, latest)
        self.assertEqual(recovered.disposition, "update_candidate")
        self.assertEqual(len(recovered.relationship_ids), 2)


class MigrationTests(RegistryFixture):
    def test_upgrade_rollback_and_retry_preserves_legacy_revisions(self):
        class LegacyRegistry(SQLiteRegistry):
            def _apply_schema(self, path):
                if path.name == "schema.sql":
                    super()._apply_schema(path)

        legacy_file = self.path.with_name("legacy.sqlite3")
        with self.open_registry(LegacyRegistry, legacy_file) as old:
            original = self.ingest("legacy", BASE, registry=old)
        with sqlite3.connect(legacy_file) as old:
            self.assertEqual(old.execute("PRAGMA user_version").fetchone()[0], 1)
        backup = self.path.with_name("backup.sqlite3")
        shutil.copyfile(legacy_file, backup)
        backup.chmod(0o600)
        bad = self.path.with_name("bad.sql")
        bad.write_text(MIGRATION_2.read_text(encoding="utf-8") + "\nSELECT missing_column;")
        with patch("private_library.sqlite_registry.MIGRATION_2", bad):
            with self.assertRaises(sqlite3.OperationalError):
                self.open_registry(path=legacy_file)
        with sqlite3.connect(legacy_file) as old:
            self.assertEqual(old.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertIsNone(old.execute("SELECT name FROM sqlite_master WHERE name='relationships'").fetchone())
        with self.open_registry(path=legacy_file) as upgraded:
            self.assertEqual(upgraded.read_units(original.identifier, "1")[0].unit.text, BASE)
            upgraded.create_collection("Synthetic migration check", "subject")
        # A protected offline backup restores the previous schema and source history.
        with sqlite3.connect(backup) as restored:
            self.assertEqual(restored.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(restored.execute("SELECT content FROM units").fetchone()[0], BASE)
