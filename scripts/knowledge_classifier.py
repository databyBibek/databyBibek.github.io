"""Deterministic, in-memory classification against the public site taxonomy."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import yaml


TAXONOMY_PATH = Path(__file__).resolve().parents[1] / "_data" / "dimensions.yml"
RULE_VERSION = 1
MIN_SCORE = 5
AMBIGUITY_MARGIN = 1
MAX_SECONDARY = 2
EVIDENCE_WEIGHTS = (
    ("parent_heading", 8),
    ("section_heading", 7),
    ("body", 4),
)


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
        self.terms = [
            (category, normalize(category.label),
             tuple(dict.fromkeys(normalize(alias) for alias in category.aliases)))
            for category in taxonomy.categories
        ]

    def classify(self, unit):
        sections = unit.get("sections", [])
        sources = {
            "parent_heading": unit.get("parent_heading_path", []),
            "section_heading": [
                heading for section in sections for heading in section.get("heading_path", [])
            ],
            "body": [section["content"] for section in sections] or [unit.get("content", "")],
        }
        fields = {
            name: tuple(f" {normalize(text)} " for text in texts)
            for name, texts in sources.items()
        }
        matches = []
        for category, label, aliases in self.terms:
            score = 0
            evidence = []
            for field, weight in EVIDENCE_WEIGHTS:
                exact = any(f" {label} " in text for text in fields[field])
                hits = [
                    alias for alias in aliases
                    if alias != label and any(f" {alias} " in text for text in fields[field])
                ]
                if exact or hits:
                    evidence.append(field)
                    # Repeated phrases and inherited headings do not inflate the score.
                    strength = weight if exact else weight - 1
                    if len(hits) >= 2:
                        strength += 2
                    score = max(score, strength)
            if score:
                if "body" in evidence and len(evidence) > 1:
                    score += 1
                matches.append(Match(category.category_id, category.dimension_id, score, tuple(evidence)))

        matches.sort(key=lambda match: (-match.score, match.category_id))
        candidates = tuple(match for match in matches if match.score >= MIN_SCORE)
        status = "unclassified"
        primary = None
        secondary = ()
        confidence = 0.0
        if candidates:
            best = candidates[0]
            runner_up = candidates[1].score if len(candidates) > 1 else 0
            margin = best.score - runner_up
            if len(candidates) > 1 and margin <= AMBIGUITY_MARGIN:
                status = "ambiguous"
            else:
                status = "classified"
                primary = best
                secondary = tuple(match.category_id for match in candidates[1:1 + MAX_SECONDARY])
                # This is a bounded evidence heuristic, not a calibrated probability.
                confidence = round(0.7 * min(best.score / 11, 1) + 0.3 * min(margin / 5, 1), 3)

        return Classification(
            unit["unit_id"], self.taxonomy.version, RULE_VERSION, status,
            primary.dimension_id if primary else None,
            primary.category_id if primary else None, secondary, confidence, candidates,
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
