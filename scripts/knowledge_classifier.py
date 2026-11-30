"""Deterministic, in-memory classification against the public site taxonomy."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import yaml


TAXONOMY_PATH = Path(__file__).resolve().parents[1] / "_data" / "dimensions.yml"
RULE_VERSION = 2
MIN_SCORE = 5
AMBIGUITY_MARGIN = 1
SHORT_UNIT_WORDS = 120
MAX_SECONDARY = 2
# A single ambiguous word in body text is weak evidence even when it is a category label.
DISTINCT_PRODUCTS = {"intune", "mosyle", "powershell", "journalctl"}
GENERIC_HEADINGS = {
    "", "overview", "notes", "steps", "procedure", "configuration", "settings",
    "verification", "checklist", "prerequisites", "implementation", "validation",
    "example", "examples", "deployment", "summary", "troubleshooting",
}


def normalize(text):
    """Match full words and tolerate differences in case, punctuation and spacing."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))


@dataclass(frozen=True)
class LearningSeries:
    series_id: str
    article_ids: tuple[str, ...]


@dataclass(frozen=True)
class Subcategory:
    subcategory_id: str
    learning_series: tuple[LearningSeries, ...]


@dataclass(frozen=True)
class Category:
    category_id: str
    dimension_id: str
    label: str
    scope: str
    aliases: tuple[str, ...]
    related: tuple[str, ...]
    subcategories: tuple[Subcategory, ...]


@dataclass(frozen=True)
class Taxonomy:
    version: int
    categories: tuple[Category, ...]


@dataclass(frozen=True)
class Match:
    category_id: str
    dimension_id: str
    score: int
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class Classification:
    unit_id: str
    taxonomy_version: int
    rule_version: int
    status: str
    primary_dimension: str | None
    primary_category: str | None
    secondary_categories: tuple[str, ...]
    confidence: float
    candidates: tuple[Match, ...]
    reason: str
    short: bool


def read_subcategories(data, category_id):
    """Read optional editorial references without assigning articles."""
    if not isinstance(data, dict):
        raise ValueError("Invalid subcategory mapping.")

    def valid_child_id(identifier, parent_id):
        return isinstance(identifier, str) and re.fullmatch(
            rf"{re.escape(parent_id)}-[a-z0-9]+(?:-[a-z0-9]+)*", identifier
        )

    subcategories = []
    for subcategory_id, entry in data.items():
        if not valid_child_id(subcategory_id, category_id) or not isinstance(entry, dict):
            raise ValueError("Invalid subcategory.")
        series_entries = entry.get("learning_series", {})
        if not isinstance(series_entries, dict):
            raise ValueError("Invalid learning series mapping.")

        series = []
        for series_id, series_entry in series_entries.items():
            if not valid_child_id(series_id, subcategory_id) or not isinstance(series_entry, dict):
                raise ValueError("Invalid learning series.")
            article_ids = series_entry.get("articles", [])
            if (
                not isinstance(article_ids, list)
                or any(not isinstance(article_id, str) or not article_id.strip() for article_id in article_ids)
                or len(article_ids) != len(set(article_ids))
            ):
                raise ValueError("Invalid article references.")
            series.append(LearningSeries(series_id, tuple(article_ids)))
        subcategories.append(Subcategory(subcategory_id, tuple(series)))
    return tuple(subcategories)


def load_taxonomy(path=TAXONOMY_PATH):
    with Path(path).open(encoding="utf-8") as source:
        dimensions = yaml.safe_load(source)

    expected_dimensions = {f"D{number:02}" for number in range(1, 9)}
    if len(dimensions) != len(expected_dimensions) or {
        dimension["id"] for dimension in dimensions
    } != expected_dimensions:
        raise ValueError("Invalid taxonomy dimensions.")

    versions = {dimension["taxonomy_version"] for dimension in dimensions}
    if len(versions) != 1 or any(type(version) is not int or version < 1 for version in versions):
        raise ValueError("Invalid taxonomy version.")

    categories = []
    ids = set()
    labels = set()
    for dimension in dimensions:
        dimension_id = dimension["id"]
        metadata = dimension["category_metadata"]
        if set(metadata) != set(dimension["categories"]):
            raise ValueError("Category metadata must cover the dimension labels.")
        for label in dimension["categories"]:
            entry = metadata[label]
            category_id = entry["id"]
            aliases = entry.get("aliases", [])
            related = entry.get("related", [])
            if (
                not re.fullmatch(rf"{dimension_id}-[a-z0-9]+(?:-[a-z0-9]+)*", category_id)
                or category_id in ids
                or not normalize(label)
                or normalize(label) in labels
                or not isinstance(entry["scope"], str)
                or not entry["scope"].strip()
                or not isinstance(aliases, list)
                or any(not isinstance(alias, str) or not normalize(alias) for alias in aliases)
                or not isinstance(related, list)
                or any(not isinstance(reference, str) for reference in related)
            ):
                raise ValueError("Invalid category metadata.")
            ids.add(category_id)
            labels.add(normalize(label))
            categories.append(Category(
                category_id, dimension_id, label, entry["scope"], tuple(aliases), tuple(related),
                read_subcategories(entry.get("subcategories", {}), category_id),
            ))

    for category in categories:
        if category.category_id in category.related or not set(category.related) <= ids:
            raise ValueError("Invalid related category reference.")
    return Taxonomy(versions.pop(), tuple(categories))


class KnowledgeClassifier:
    def __init__(self, taxonomy):
        self.taxonomy = taxonomy
        self.categories = {category.category_id: category for category in taxonomy.categories}
        self.terms = []
        for category in taxonomy.categories:
            label = normalize(category.label)
            for phrase in dict.fromkeys([label, *(normalize(alias) for alias in category.aliases)]):
                strong = " " in phrase or phrase in DISTINCT_PRODUCTS
                self.terms.append((category.category_id, phrase, strong, phrase == label))

    def _signals(self, texts, *, heading=False):
        """Collect distinct non-overlapping phrases within each field."""
        strength = {}
        for value in texts:
            text = f" {normalize(value)} "
            hits = {}
            for category_id, phrase, strong, canonical in self.terms:
                needle = f" {phrase} "
                offset = text.find(needle)
                while offset >= 0:
                    weight = 5 if strong or (heading and (canonical or text == needle)) else 2
                    hits.setdefault(category_id, []).append(
                        (offset + 1, offset + len(needle) - 1, weight, phrase)
                    )
                    offset = text.find(needle, offset + 1)

            for category_id, spans in hits.items():
                selected = []
                for start, end, weight, phrase in sorted(
                    spans, key=lambda span: (-(span[1] - span[0]), span[0])
                ):
                    if all(end <= left or start >= right for left, right, _, _ in selected):
                        selected.append((start, end, weight, phrase))
                score, phrases = strength.setdefault(category_id, (0, set()))
                phrases.update(phrase for _, _, _, phrase in selected)
                strength[category_id] = (max(score, *(weight for _, _, weight, _ in selected)), phrases)

        return {
            category_id: score + (2 if score >= MIN_SCORE and len(phrases) > 1 else 0)
            for category_id, (score, phrases) in strength.items()
        }

    def heading_topics(self, heading):
        return {
            category_id for category_id, score in self._signals([heading], heading=True).items()
            if score >= MIN_SCORE
        }

    def _section_matches(self, body, leaf, ancestors, tab, title, short):
        body_signals = self._signals(body.splitlines())
        leaf_signals = self._signals([leaf], heading=True)
        nearest = self.heading_topics(ancestors[-1]) if ancestors else set()
        matches = {}

        for category_id in body_signals.keys() | leaf_signals.keys():
            body_score = body_signals.get(category_id, 0)
            leaf_score = leaf_signals.get(category_id, 0)
            score = max(body_score, leaf_score + 2 if leaf_score >= MIN_SCORE else leaf_score)
            evidence = []
            if body_score:
                evidence.append("body")
            if leaf_score:
                evidence.append("section_heading")
            if body_score and leaf_score >= MIN_SCORE:
                score += 2 if body_score >= MIN_SCORE else 1
            if body_score >= MIN_SCORE and nearest == {category_id}:
                score += 4
                evidence.append("parent_heading")
            if score >= MIN_SCORE:
                # Broad sources can corroborate, but cannot resolve a close local contest.
                context = "tab" if tab == {category_id} else "document_title" if title == {category_id} else None
                if context and body_score >= MIN_SCORE and leaf_score >= MIN_SCORE:
                    evidence.append(context)
            matches[category_id] = (score, tuple(evidence))

        if (
            short and body.strip() and normalize(leaf) in GENERIC_HEADINGS
            and not any(score >= MIN_SCORE for score, _ in matches.values())
        ):
            weak_topics = set(body_signals) | set(leaf_signals)
            if nearest and weak_topics <= nearest:
                for category_id in nearest:
                    matches[category_id] = (
                        7 + int(category_id in body_signals),
                        ("inherited_heading",),
                    )
            elif not nearest and len(tab) == 1 and weak_topics == tab:
                category_id = next(iter(tab))
                matches[category_id] = (MIN_SCORE, ("tab", "local_corroboration"))
        heading_topics = {category_id for category_id, score in leaf_signals.items() if score >= MIN_SCORE}
        body_topics = {category_id for category_id, score in body_signals.items() if score >= MIN_SCORE}
        heading_dimensions = {self.categories[category_id].dimension_id for category_id in heading_topics}
        body_dimensions = {self.categories[category_id].dimension_id for category_id in body_topics}
        conflicting = bool(heading_dimensions and body_dimensions and heading_dimensions.isdisjoint(body_dimensions))
        return matches, bool(nearest), conflicting

    def classify(self, unit):
        sections = unit.get("sections") or [{"content": unit.get("content", "")}]
        words = unit.get("word_count")
        if words is None:
            words = sum(len(section["content"].split()) for section in sections)
        short = words <= SHORT_UNIT_WORDS
        tab_path = unit.get("tab_path", [])
        tab = self.heading_topics(tab_path[-1]) if tab_path else set()
        title = self.heading_topics(unit.get("source_document_title", ""))
        parent = unit.get("parent_heading_path", [])
        scores = {}
        section_leaders = set()
        inherited_candidates = {}
        inherited_leaders = set()
        has_context = bool(tab or title)
        local_conflict = False
        sections_with_body = 0
        sections_with_inheritance = 0

        for section in sections:
            path = section.get("heading_path", [])
            effective_path = path or parent
            leaf = effective_path[-1] if effective_path else ""
            ancestors = effective_path[:-1]
            matches, has_ancestor, conflicting = self._section_matches(
                section["content"], leaf, ancestors, tab, title, short
            )
            has_context |= has_ancestor
            local_conflict |= conflicting
            if section["content"].strip():
                sections_with_body += 1
                inherited_topics = {
                    category_id for category_id, (_, evidence) in matches.items()
                    if evidence[0] in ("inherited_heading", "tab")
                }
                if inherited_topics:
                    sections_with_inheritance += 1
                    if len(inherited_topics) == 1:
                        inherited_leaders.update(inherited_topics)
            eligible_direct = [
                (score, category_id) for category_id, (score, evidence) in matches.items()
                if score >= MIN_SCORE and evidence[0] in ("body", "section_heading")
            ]
            eligible_direct.sort(reverse=True)
            if eligible_direct and (
                len(eligible_direct) == 1 or eligible_direct[0][0] - eligible_direct[1][0] > AMBIGUITY_MARGIN
            ):
                section_leaders.add(eligible_direct[0][1])
            for category_id, (score, evidence) in matches.items():
                target = inherited_candidates if evidence[0] in ("inherited_heading", "tab") else scores
                if category_id not in target or score > target[category_id][0]:
                    target[category_id] = (score, evidence)

        # A sibling fragment cannot promote its inherited topic above direct evidence.
        if (
            sections_with_body == sections_with_inheritance
            and not any(score >= MIN_SCORE for score, _ in scores.values())
        ):
            scores.update(inherited_candidates)
            section_leaders = inherited_leaders
        candidates = tuple(
            Match(category_id, self.categories[category_id].dimension_id, score, evidence)
            for category_id, (score, evidence) in sorted(scores.items(), key=lambda item: (-item[1][0], item[0]))
            if score >= MIN_SCORE
        )

        status = "unclassified"
        reason = "weak_evidence" if scores else "context_only" if has_context else "no_evidence"
        primary = None
        secondary = ()
        confidence = 0.0
        if candidates:
            best = candidates[0]
            margin = best.score - (candidates[1].score if len(candidates) > 1 else 0)
            if local_conflict:
                status, reason = "ambiguous", "conflicting_heading_body"
            elif len(section_leaders) > 1:
                status, reason = "ambiguous", "mixed_sections"
            elif len(candidates) > 1 and margin <= AMBIGUITY_MARGIN:
                status, reason = "ambiguous", "competing_categories"
            else:
                status, reason = "classified", "direct_evidence"
                primary = best
                secondary = tuple(match.category_id for match in candidates[1:1 + MAX_SECONDARY])
                ceiling = 0.96
                if "inherited_heading" in best.evidence:
                    reason, ceiling = "inherited_heading", 0.68
                elif "local_corroboration" in best.evidence:
                    reason, ceiling = "corroborated_tab", 0.58
                corroboration = 0.03 if reason == "direct_evidence" and (
                    "tab" in best.evidence or "document_title" in best.evidence
                ) else 0
                strength = 0.65 * min(best.score / 12, 1) + 0.35 * min(margin / 6, 1)
                confidence = round(min(ceiling, strength + corroboration), 3)

        return Classification(
            unit["unit_id"], self.taxonomy.version, RULE_VERSION, status,
            primary.dimension_id if primary else None,
            primary.category_id if primary else None, secondary, confidence, candidates, reason, short,
        )


def summarize_classifications(results):
    statuses = Counter(result.status for result in results)
    dimensions = Counter(result.primary_dimension for result in results if result.primary_dimension)
    return statuses, dimensions


def print_summary(results):
    statuses, dimensions = summarize_classifications(results)
    print("\nKnowledge Classification Shadow Summary")
    if results:
        print("Taxonomy version:", results[0].taxonomy_version)
        print("Rule version:", results[0].rule_version)
    print("Units evaluated:", len(results))
    for status in ("classified", "ambiguous", "unclassified"):
        print(f"{status.title()}: {statuses[status]}")
    for number in range(1, 9):
        dimension = f"D{number:02}"
        print(f"{dimension}: {dimensions[dimension]}")

    print("\nClassification reasons (aggregate)")
    reasons = Counter(result.reason for result in results)
    for reason in (
        "direct_evidence", "inherited_heading", "corroborated_tab", "topic_context", "no_evidence",
        "weak_evidence", "context_only", "competing_categories", "mixed_sections", "conflicting_heading_body",
    ):
        print(f"{reason}: {reasons[reason]}")
    for short, label in ((True, "Short (120 words or fewer)"), (False, "Longer")):
        counts = Counter(result.status for result in results if result.short == short)
        print(f"{label}: {counts['classified']} classified, {counts['ambiguous']} ambiguous, "
              f"{counts['unclassified']} unclassified")
