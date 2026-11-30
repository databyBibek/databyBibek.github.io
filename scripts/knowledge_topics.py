"""Conservative topic inference over existing document, tab and heading occurrences."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import re

from knowledge_classifier import Classification, GENERIC_HEADINGS, Match, normalize, summarize_classifications


TOPIC_RULE_VERSION = 3
TOPIC_CONFIDENCE_CAP = 0.55
MIN_SHARED_TERMS = 2
COMMON_TERMS = frozenset("""
    about after also before both check configuration confirm deployment details document each example first
    following from further have here implementation into just more next notes once only other pilot
    please record repeat review rollout same section settings should steps such test testing than that
    their them then there these they this those through time under update used
    using verify what when where which while will with without work would your
""".split())
FIGURE_CUES = ("see figure", "see screenshot", "image below", "diagram above", "diagram below", "figure shows")


def content_terms(text):
    return {
        word for word in normalize(text).split()
        if len(word) >= 4 and any(character.isalpha() for character in word) and word not in COMMON_TERMS
    }


def references_visual(text):
    normalized = f" {normalize(text)} "
    return any(f" {cue} " in normalized for cue in FIGURE_CUES)


def is_generic_heading(text):
    # Numbered Markdown/Docs headings should use the same structural role.
    normalized = re.sub(r"^(?:step )?\d+(?: \d+)*(?: |$)", "", normalize(text))
    return normalized in GENERIC_HEADINGS


def topic_scope(section, path):
    if path is None:
        return None
    document, tab, positions = path
    headings = section["heading_path"]
    if not positions or len(positions) != len(headings):
        return None
    # A generic leaf may join its named parent. A named child may join one
    # additional level only when its label shares substantive topic vocabulary.
    depth = len(positions)
    if depth > 1 and is_generic_heading(headings[depth - 1]):
        if not is_generic_heading(headings[depth - 2]):
            depth -= 1
    if depth > 1:
        child, parent = headings[depth - 1], headings[depth - 2]
        if (
            not is_generic_heading(parent)
            and not is_generic_heading(child)
            and normalize(child) != normalize(parent)
            and len(content_terms(parent) & content_terms(child)) >= MIN_SHARED_TERMS
        ):
            depth -= 1
    return document, tab, positions[:depth]


@dataclass(frozen=True)
class Observation:
    decision: Classification
    anchor: bool
    conflict: bool
    terms: frozenset[str]


def build_observations(classifier, sections, scopes, wanted_scopes):
    by_scope = defaultdict(dict)
    for section in sections:
        scope = scopes[section["segment_id"]]
        if scope is None or scope not in wanted_scopes:
            continue
        body = section["content"]
        probe = {"unit_id": section["segment_id"], "content": body}
        body_only = classifier.classify(probe)
        with_heading = classifier.classify({
            **probe,
            "sections": [{"heading_path": section["heading_path"][-1:], "content": body}],
        })
        anchor = (
            body_only.status == with_heading.status == "classified"
            and body_only.primary_category == with_heading.primary_category
            and not references_visual(body)
        )
        conflict = (
            body_only.status == "ambiguous"
            or with_heading.status == "ambiguous"
            or (body_only.status == with_heading.status == "classified"
                and body_only.primary_category != with_heading.primary_category)
        )
        by_scope[scope][section["section_number"]] = Observation(
            with_heading, anchor, conflict, frozenset(content_terms(body)),
        )
    return by_scope


def evaluate_topic_context(observations, sections):
    decisions = [item.decision for item in observations.values()]
    categories = {decision.primary_category for decision in decisions if decision.primary_category}
    if len(categories) > 1 or any(item.conflict for item in observations.values()):
        return "topic_conflict", None
    if not any(item.anchor for item in observations.values()):
        return "no_verified_topic_anchor", None

    anchors = []
    for section in sections:
        number = section["section_number"]
        adjacent = [
            observations[index] for index in (number - 1, number + 1)
            if index in observations and observations[index].anchor
        ]
        if not adjacent:
            return "no_adjacent_topic_anchor", None
        terms = observations[number].terms
        # A small incidental overlap must not label an otherwise unrelated fragment.
        required = max(MIN_SHARED_TERMS, (len(terms) + 1) // 2)
        matching = [item.decision for item in adjacent if len(terms & item.terms) >= required]
        if not matching:
            return "insufficient_local_overlap", None
        anchors.extend(matching)
    return "topic_context", min(anchors, key=lambda decision: decision.confidence)


def compare_topic_classification(classifier, units, paths, baseline):
    sections = [section for unit in units for section in unit["sections"]]
    scopes = {section["segment_id"]: topic_scope(section, paths.get(section["segment_id"])) for section in sections}
    eligible = {}
    counts = Counter()
    for index, (unit, decision) in enumerate(zip(units, baseline, strict=True)):
        if decision.status != "unclassified":
            continue
        unit_sections = unit["sections"]
        counts["unclassified_with_visual_reference"] += any(
            references_visual(section["content"]) for section in unit_sections
        )
        counts["unclassified_with_sparse_text"] += any(
            len(content_terms(section["content"])) < MIN_SHARED_TERMS for section in unit_sections
        )
        keys = {scopes[section["segment_id"]] for section in unit_sections}
        if not decision.short:
            counts["above_topic_inference_length"] += 1
        elif decision.reason == "weak_evidence":
            counts["weak_local_evidence_preserved"] += 1
        elif not keys or None in keys:
            counts["no_verified_heading_scope"] += 1
        elif len(keys) != 1:
            counts["spans_topic_scopes"] += 1
        elif any(
            references_visual(section["content"]) or len(content_terms(section["content"])) < MIN_SHARED_TERMS
            for section in unit_sections
        ):
            counts["insufficient_fragment_text"] += 1
        else:
            eligible[index] = next(iter(keys))

    observations = build_observations(classifier, sections, scopes, set(eligible.values()))
    counts["scopes_examined"] = len(observations)
    results = []
    for index, (unit, decision) in enumerate(zip(units, baseline, strict=True)):
        result = replace(decision, rule_version=TOPIC_RULE_VERSION)
        if index in eligible:
            reason, anchor = evaluate_topic_context(observations[eligible[index]], unit["sections"])
            counts[reason] += 1
            if anchor is not None:
                counts[f"promoted_from_{decision.reason}"] += 1
                evidence = Match(anchor.primary_category, anchor.primary_dimension, 0, ("topic_context",))
                result = replace(
                    result, status="classified", reason=reason, primary_category=anchor.primary_category,
                    primary_dimension=anchor.primary_dimension, candidates=(evidence,),
                    confidence=min(TOPIC_CONFIDENCE_CAP, anchor.confidence),
                )
        results.append(result)
    return results, counts


def print_topic_comparison(baseline, results, counts):
    print("\nTopic-aware comparison on the same units")
    print("Topic-aware rule version:", TOPIC_RULE_VERSION)
    before, before_dimensions = summarize_classifications(baseline)
    after, after_dimensions = summarize_classifications(results)
    for status in ("classified", "ambiguous", "unclassified"):
        print(f"{status}: {before[status]} unit-level, {after[status]} topic-aware")
    for number in range(1, 9):
        dimension = f"D{number:02}"
        print(f"{dimension}: {before_dimensions[dimension]} unit-level, {after_dimensions[dimension]} topic-aware")
    for reason in (
        "scopes_examined", "above_topic_inference_length", "weak_local_evidence_preserved",
        "no_verified_heading_scope", "spans_topic_scopes",
        "insufficient_fragment_text", "no_verified_topic_anchor", "topic_conflict", "no_adjacent_topic_anchor",
        "insufficient_local_overlap", "topic_context", "unclassified_with_visual_reference",
        "unclassified_with_sparse_text", "promoted_from_no_evidence", "promoted_from_context_only",
    ):
        print(f"{reason}: {counts[reason]}")
