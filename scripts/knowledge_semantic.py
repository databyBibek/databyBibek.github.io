"""In-memory semantic shadow comparison. This module performs no I/O to providers."""

from dataclasses import dataclass
from math import isfinite, sqrt
from typing import Literal, Protocol, Sequence

import yaml

from knowledge_classifier import GENERIC_HEADINGS, TAXONOMY_PATH, load_taxonomy, normalize
from knowledge_topics import references_visual


class InputTooLong(ValueError):
    """A provider could not encode the complete bounded input."""


class Embedder(Protocol):
    def embed(
        self, texts: Sequence[str], *, role: Literal["query", "profile"],
    ) -> Sequence[Sequence[float]]:
        """Embed an ordered batch using only local inference in approved runs."""


@dataclass(frozen=True)
class Profile:
    category_id: str
    dimension_id: str
    text: str


@dataclass(frozen=True)
class Profiles:
    taxonomy_version: int
    categories: tuple[Profile, ...]
    dimensions: tuple[tuple[str, str], ...]


def load_profiles(path=TAXONOMY_PATH):
    taxonomy = load_taxonomy(path)
    with open(path, encoding="utf-8") as source:
        dimensions = yaml.safe_load(source)
    categories = tuple(
        Profile(
            category.category_id, category.dimension_id,
            f"{category.label}. {category.scope} Technical examples: "
            f"{'; '.join(category.aliases) or category.scope}",
        )
        for category in taxonomy.categories
    )
    return Profiles(
        taxonomy.version, categories,
        tuple((dimension["id"], f"{dimension['name']}. {dimension['description']}")
              for dimension in dimensions),
    )


@dataclass(frozen=True)
class Policy:
    minimum_similarity: float
    category_margin: float
    dimension_margin: float


@dataclass(frozen=True)
class SemanticDecision:
    status: str
    category_id: str | None
    dimension_id: str | None
    reason: str


def unit_vector(values):
    vector = tuple(float(value) for value in values)
    norm = sqrt(sum(value * value for value in vector))
    if not vector or not isfinite(norm):
        raise ValueError("Invalid embedding.")
    return tuple(value / norm for value in vector) if norm else vector


def cosine(left, right):
    return sum(a * b for a, b in zip(left, right, strict=True))


@dataclass(frozen=True)
class EvidenceSection:
    """Text projection of a source section. Provenance stays with the caller."""
    text: str
    heading_path: tuple[str, ...] = ()
    usable: bool = True


def windows(sections):
    """Create bounded, independent body windows with an optional local heading."""
    for section in sections:
        path = section.heading_path
        if path and normalize(path[-1]) in GENERIC_HEADINGS:
            path = path[:-1]
        heading = path[-1] if path and normalize(path[-1]) not in GENERIC_HEADINGS else ""
        words = section.text.split()
        if len(set(normalize(section.text).split())) < 6:
            yield "", heading
            continue
        # Balanced windows avoid dropping a short remainder or joining sibling sections.
        count = (len(words) + 79) // 80
        for index in range(count):
            start, end = len(words) * index // count, len(words) * (index + 1) // count
            yield " ".join(words[start:end]), heading


class SemanticIndex:
    def __init__(self, embedder: Embedder, profiles: Profiles, policy: Policy, *, batch_size=16):
        if not 1 <= batch_size <= 64:
            raise ValueError("Invalid batch size.")
        if not 0 < policy.minimum_similarity <= 1 or not all(
            0 < margin <= 2 for margin in (policy.category_margin, policy.dimension_margin)
        ):
            raise ValueError("Invalid semantic policy.")
        if len({profile.dimension_id for profile in profiles.categories}) < 2:
            raise ValueError("At least two populated dimensions are required.")
        self.embedder = embedder
        self.profiles = profiles
        self.policy = policy
        self.batch_size = batch_size
        category_texts = [profile.text for profile in profiles.categories]
        dimension_texts = [text for _, text in profiles.dimensions]
        vectors = self._encode(category_texts + dimension_texts, role="profile")
        self.category_vectors = vectors[:len(category_texts)]
        self.dimension_vectors = vectors[len(category_texts):]
        self.dimensions = {dimension: vector for (dimension, _), vector
                           in zip(profiles.dimensions, self.dimension_vectors, strict=True)}

    def _encode(self, texts, *, role):
        vectors = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            result = self.embedder.embed(batch, role=role)
            if len(result) != len(batch):
                raise ValueError("Embedding batch length mismatch.")
            vectors.extend(unit_vector(vector) for vector in result)
        return vectors

    def _rank(self, vector):
        dimension_scores = {dimension: cosine(vector, profile) for dimension, profile in self.dimensions.items()}
        ranked = []
        for profile, category in zip(self.profiles.categories, self.category_vectors, strict=True):
            similarity = cosine(vector, category)
            ranking_score = 0.9 * similarity + 0.1 * dimension_scores[profile.dimension_id]
            ranked.append((ranking_score, similarity, profile.category_id, profile.dimension_id))
        return sorted(ranked, key=lambda row: (-row[0], row[2]))

    def classify(self, unit):
        sections = unit.get("sections") or [{"content": unit.get("content", "")}]
        return self.classify_evidence(tuple(
            EvidenceSection(section["content"], tuple(section.get("heading_path", ())))
            for section in sections
        ))

    def classify_evidence(self, sections: Sequence[EvidenceSection]):
        if any(not section.usable for section in sections):
            return SemanticDecision("unclassified", None, None, "uncertain_extraction")
        if any(references_visual(section.text) for section in sections):
            return SemanticDecision("unclassified", None, None, "visual_reference")
        inputs = list(windows(sections))
        if not inputs or any(not body for body, _ in inputs):
            return SemanticDecision("unclassified", None, None, "sparse_fragment")
        try:
            body_vectors = self._encode([body for body, _ in inputs], role="query")
        except InputTooLong:
            return SemanticDecision("unclassified", None, None, "token_limit")
        accepted = set()
        unclear = set()
        for vector in body_vectors:
            ranking = self._rank(vector)
            top, similarity, category, dimension = ranking[0]
            if similarity < self.policy.minimum_similarity:
                unclear.add("no_confident_fit")
                continue
            if top - ranking[1][0] < self.policy.category_margin:
                unclear.add("close_categories")
                continue
            opposite = next(other[0] for other in ranking if other[3] != dimension)
            if top - opposite < self.policy.dimension_margin:
                unclear.add("close_dimensions")
                continue
            accepted.add((category, dimension))

        if len(accepted) > 1:
            return SemanticDecision("ambiguous", None, None, "mixed_windows")
        if unclear:
            for reason in ("close_dimensions", "close_categories"):
                if reason in unclear:
                    return SemanticDecision("ambiguous", None, None, reason)
            return SemanticDecision("unclassified", None, None, "no_confident_fit")
        category, dimension = next(iter(accepted))
        # Headings can corroborate or veto a clear cross-dimension conflict.
        # They cannot make a weak body match eligible.
        headings = list(dict.fromkeys(heading for _, heading in inputs if heading))
        supported = False
        try:
            context_vectors = self._encode(headings, role="query")
        except InputTooLong:
            return SemanticDecision("unclassified", None, None, "token_limit")
        for vector in context_vectors:
            ranking = self._rank(vector)
            top, similarity, heading_category, heading_dimension = ranking[0]
            if similarity >= self.policy.minimum_similarity and top - ranking[1][0] >= self.policy.category_margin:
                if heading_dimension != dimension:
                    return SemanticDecision("ambiguous", None, None, "heading_conflict")
                supported |= heading_category == category
        return SemanticDecision("classified", category, dimension,
                                "semantic_with_heading" if supported else "semantic_body")


def hybrid_decision(index, unit, baseline):
    """Return a separate shadow decision while preserving all V3 positive and ambiguous results."""
    if baseline.status != "unclassified":
        return SemanticDecision(baseline.status, baseline.primary_category,
                                baseline.primary_dimension, "deterministic")
    if baseline.reason == "weak_evidence":
        return SemanticDecision("unclassified", None, None, "deterministic_weak_evidence")
    return index.classify(unit)
