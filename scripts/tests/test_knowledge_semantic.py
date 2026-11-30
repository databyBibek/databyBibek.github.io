from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import yaml

from knowledge_semantic import (
    EvidenceSection, InputTooLong, Policy, Profile, Profiles, SemanticIndex, hybrid_decision, load_profiles,
)
from semantic_backends import verified_bytes


class MockEmbedder:
    def __init__(self):
        self.queries = 0

    def embed(self, texts, *, role):
        result = []
        for text in texts:
            self.queries += role == "query"
            token = text.split()[0]
            if token == "overflow":
                raise InputTooLong
            vectors = {
                "alpha": [1, 0, 0], "beta": [0, 1, 0], "delta": [0, 0, 1],
                "near": [0.7, 0.7, 0], "d01": [0.7, 0.7, 0], "d02": [0, 0, 1],
            }
            result.append(vectors.get(token, [0, 0, 0]))
        return result


def unit(*bodies, heading=""):
    return {"sections": [{"content": body, "heading_path": [heading] if heading else []} for body in bodies]}


ALPHA = "alpha one two three four five six"
DELTA = "delta one two three four five six"


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.embedder = MockEmbedder()
        profiles = Profiles(1, (Profile("alpha", "D01", "alpha"), Profile("beta", "D01", "beta"),
                                Profile("delta", "D02", "delta")), (("D01", "d01"), ("D02", "d02")))
        self.index = SemanticIndex(self.embedder, profiles, Policy(0.6, 0.05, 0.05))

    def test_independent_scoring_mixed_windows_and_competing_categories(self):
        self.assertEqual(self.index.classify(unit(ALPHA)).category_id, "alpha")
        self.assertEqual(self.index.classify(unit(ALPHA, DELTA)).reason, "mixed_windows")
        self.assertEqual(self.index.classify(unit(ALPHA, heading="delta example")).reason, "heading_conflict")
        self.assertEqual(self.index.classify(unit("near one two three four five six")).reason, "close_categories")

    def test_abstention_on_novel_sparse_visual_or_uncertain_evidence(self):
        self.assertEqual(self.index.classify(unit("novel one two three four five six")).reason, "no_confident_fit")
        self.assertEqual(self.index.classify(unit("alpha yes", heading="alpha")).reason, "sparse_fragment")
        self.assertEqual(self.index.classify(unit(ALPHA + " see screenshot")).reason, "visual_reference")
        self.assertEqual(self.index.classify(unit("overflow one two three four five six")).reason, "token_limit")
        self.assertEqual(self.index.classify_evidence([EvidenceSection(ALPHA, usable=False)]).reason,
                         "uncertain_extraction")

    def test_v3_assignments_and_input_provenance_are_preserved(self):
        source = unit(ALPHA)
        source["source_document_id"] = "synthetic-private"
        before = deepcopy(source)
        for status in ("classified", "ambiguous"):
            baseline = SimpleNamespace(status=status, primary_category="prior" if status == "classified" else None,
                                       primary_dimension="D02" if status == "classified" else None)
            result = hybrid_decision(self.index, source, baseline)
            self.assertEqual(result.status, status)
            self.assertEqual(result.category_id, baseline.primary_category)
        self.assertEqual(self.embedder.queries, 0)
        self.assertEqual(source, before)

    def test_hybrid_only_fills_eligible_abstentions(self):
        available = SimpleNamespace(status="unclassified", reason="no_evidence")
        weak = SimpleNamespace(status="unclassified", reason="weak_evidence")
        self.assertEqual(hybrid_decision(self.index, unit(ALPHA), available).category_id, "alpha")
        before = self.embedder.queries
        self.assertEqual(hybrid_decision(self.index, unit(ALPHA), weak).reason,
                         "deterministic_weak_evidence")
        self.assertEqual(self.embedder.queries, before)

    def test_pin_mismatch_is_rejected_before_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory) / "model.onnx"
            asset.write_bytes(b"unverified synthetic bytes")
            with self.assertRaisesRegex(ValueError, "did not match"):
                verified_bytes(asset, "0" * 64)

    def test_taxonomy_can_extend_without_rewriting_existing_profiles(self):
        original = load_profiles()
        path = Path(__file__).resolve().parents[2] / "_data" / "dimensions.yml"
        catalog = yaml.safe_load(path.read_text(encoding="utf-8"))
        for dimension in catalog:
            dimension["taxonomy_version"] += 1
        catalog[0]["categories"].append("Synthetic Topic")
        catalog[0]["category_metadata"]["Synthetic Topic"] = {
            "id": "D01-synthetic-topic", "scope": "Example of a future public topic.",
            "aliases": ["synthetic scope"],
            "subcategories": {"D01-synthetic-topic-sample": {
                "learning_series": {"D01-synthetic-topic-sample-series": {"articles": ["stable-article-id"]}},
            }},
        }
        with tempfile.TemporaryDirectory() as directory:
            updated = Path(directory) / "dimensions.yml"
            updated.write_text(yaml.safe_dump(catalog), encoding="utf-8")
            extended = load_profiles(updated)
        self.assertEqual(extended.dimensions, original.dimensions)
        self.assertEqual(extended.taxonomy_version, original.taxonomy_version + 1)
        self.assertEqual(len(extended.categories), len(original.categories) + 1)
        self.assertEqual({item.category_id: item for item in extended.categories
                          if item.category_id != "D01-synthetic-topic"},
                         {item.category_id: item for item in original.categories})
