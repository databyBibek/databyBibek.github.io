"""Synthetic benchmark only. No production input, network, file output or raw evidence logging."""

import argparse
from collections import Counter
import resource
import sys
from time import perf_counter

from knowledge_classifier import KnowledgeClassifier, load_taxonomy
from knowledge_consolidator import consolidate_knowledge
from knowledge_segmenter import segment_knowledge
from knowledge_semantic import EvidenceSection, Policy, SemanticDecision, SemanticIndex, hybrid_decision, load_profiles, windows
from knowledge_topics import compare_topic_classification
from semantic_fixtures import CONTINUITY, DEVELOPMENT, HOLDOUT, PAIR_BOUNDARY_HOLDOUT, RELATIONSHIP_HOLDOUT


# Prototype operating point, held fixed for both fixed fixture sets. Transformer
# choices require validation and provider-specific calibration before any release.
BENCHMARK_POLICY = Policy(0.62, 0.055, 0.065)


def make_units(examples):
    tabs = []
    for index, example in enumerate(examples):
        blocks = [{"type": "heading", "style": "HEADING_1", "text": "Notes"}]
        for body in example.sections:
            blocks.extend((
                {"type": "heading", "style": "HEADING_2", "text": "Overview"},
                {"type": "paragraph", "text": body},
            ))
        tabs.append({"tab_id": str(index), "path": ["Notes"], "content": blocks})
    paths = {}
    segments = segment_knowledge([{
        "document_id": "synthetic-fixtures", "title": "Synthetic notes", "tabs": tabs,
    }], topic_paths=paths)
    units = consolidate_knowledge(segments)
    if len(units) != len(examples):
        raise ValueError("Synthetic cohort changed.")
    return units, paths


def report(label, predictions, examples):
    assigned = sum(result.status == "classified" for result in predictions)
    correct_category = 0
    correct_dimension = 0
    for result, example in zip(predictions, examples, strict=True):
        if result.status != "classified" or example.category is None:
            continue
        correct_category += result.category_id == example.category
        correct_dimension += result.dimension_id == example.category.split("-", 1)[0]
    status = Counter(result.status for result in predictions)
    eligible = sum(example.category is not None for example in examples)
    print(f"{label}: category precision {correct_category}/{assigned}; dimension precision {correct_dimension}/{assigned}; "
          f"category recall {correct_category}/{eligible}; dimension recall {correct_dimension}/{eligible}; "
          f"coverage {assigned}/{len(examples)}; abstention {len(examples) - assigned}/{len(examples)} "
          f"({status['ambiguous']} ambiguous, {status['unclassified']} unclassified)")
    reasons = Counter(result.reason for result in predictions)
    print("Aggregate outcomes:", ", ".join(f"{reason}={count}" for reason, count in sorted(reasons.items())))


def report_retrieval(index, examples):
    """Measure ranking on labeled synthetic examples without changing assignment thresholds."""
    categories = Counter()
    dimensions = Counter()
    eligible = sum(example.category is not None for example in examples)
    for example in examples:
        if example.category is None:
            continue
        bodies = [body for body, _ in windows(tuple(EvidenceSection(text) for text in example.sections))]
        if not bodies or not all(bodies):
            continue
        rankings = [index._rank(vector) for vector in index._encode(bodies, role="query")]
        dimension = example.category.split("-", 1)[0]
        for limit in (1, 3, 5):
            categories[limit] += all(example.category in [row[2] for row in ranking[:limit]]
                                     for ranking in rankings)
            dimensions[limit] += all(dimension in tuple(dict.fromkeys(row[3] for row in ranking))[:limit]
                                     for ranking in rankings)
    print("Held-out retrieval (no automatic decisions): "
          + ", ".join(f"top {limit} category {categories[limit]}/{eligible}, "
                      f"dimension {dimensions[limit]}/{eligible}" for limit in (1, 3, 5)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    providers = parser.add_mutually_exclusive_group(required=True)
    providers.add_argument("--baseline-only", action="store_true", help="Measure deterministic V3 without a model")
    providers.add_argument("--static", help="Path to the pinned spaCy model wheel")
    providers.add_argument("--onnx", help="Path to a separately reviewed model manifest")
    parser.add_argument("--relationships", action="store_true", help="Evaluate related or duplicate pair candidates")
    parser.add_argument("--workload", action="store_true", help="Also benchmark 326 repeated synthetic units")
    parser.add_argument("--retrieval", action="store_true", help="Measure held-out category and dimension rankings")
    args = parser.parse_args()
    if args.retrieval and args.baseline_only:
        parser.error("--retrieval requires a local embedding provider")
    index = None
    if not args.baseline_only:
        from semantic_backends import LocalOnnxEmbedder, StaticWordVectors

        started = perf_counter()
        provider = StaticWordVectors(args.static) if args.static else LocalOnnxEmbedder(args.onnx)
        loaded = perf_counter()
        index = SemanticIndex(provider, load_profiles(), BENCHMARK_POLICY)
        indexed = perf_counter()
        print(f"Provider setup: {loaded - started:.3f}s; profile indexing: {indexed - loaded:.3f}s")
    classifier = KnowledgeClassifier(load_taxonomy())
    cohorts = [("Development", DEVELOPMENT), ("Held-out", HOLDOUT), ("Continuity", CONTINUITY)]
    if args.workload:
        cohorts.append(("Synthetic workload", (HOLDOUT * 14)[:326]))
    for label, examples in cohorts:
        units, paths = make_units(examples)
        start = perf_counter()
        v2 = [classifier.classify(unit) for unit in units]
        v3, _ = compare_topic_classification(classifier, units, paths, v2)
        direct_time = perf_counter() - start
        print(f"\n{label}: {len(units)} units")
        report("V3", [SemanticDecision(x.status, x.primary_category, x.primary_dimension, "deterministic")
                      for x in v3], examples)
        if index is None:
            print(f"V3 {direct_time:.3f}s")
            continue
        start = perf_counter()
        semantic = [index.classify(unit) for unit in units]
        semantic_time = perf_counter() - start
        start = perf_counter()
        hybrid = [hybrid_decision(index, unit, baseline) for unit, baseline in zip(units, v3, strict=True)]
        hybrid_time = perf_counter() - start
        report("Semantic", semantic, examples)
        report("Hybrid", hybrid, examples)
        print(f"V3 {direct_time:.3f}s; semantic {semantic_time:.3f}s; hybrid increment {hybrid_time:.3f}s")
    if args.retrieval:
        report_retrieval(index, HOLDOUT)
    if args.relationships:
        from private_library.duplicate_intelligence import LocalEmbeddingSimilarity, TokenShingleSimilarity

        matchers = {"Lexical": TokenShingleSimilarity()}
        if index is not None:
            matchers["Local embeddings"] = LocalEmbeddingSimilarity(provider, "benchmark")
        for label, pairs in (("Pair holdout", RELATIONSHIP_HOLDOUT), ("Boundary holdout", PAIR_BOUNDARY_HOLDOUT)):
            for name, matcher in matchers.items():
                candidates = {"related_knowledge", "near_duplicate", "supplementary_material"}
                decisions = [(truth, matcher.assess(left, right).kind in candidates) for truth, left, right in pairs]
                correct = sum(truth and prediction for truth, prediction in decisions)
                print(f"{label}, {name}: precision {correct}/{sum(prediction for _, prediction in decisions)}, "
                      f"recall {correct}/{sum(truth for truth, _ in decisions)}, "
                      f"coverage {sum(prediction for _, prediction in decisions)}/{len(decisions)}, "
                      f"false links {sum(not truth and prediction for truth, prediction in decisions)}")
    usage = resource.getrusage(resource.RUSAGE_SELF)
    mib = usage.ru_maxrss / (1024 ** 2 if sys.platform == "darwin" else 1024)
    print(f"Process peak RSS: {mib:.1f} MiB; user CPU {usage.ru_utime:.3f}s; system CPU {usage.ru_stime:.3f}s")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Synthetic benchmark failed ({type(error).__name__}).", file=sys.stderr)
        sys.exit(1)
