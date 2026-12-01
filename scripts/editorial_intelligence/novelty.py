"""Offer a review hint from a bounded, authorized catalog sample."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from editorial_intelligence import Evidence
from private_library.duplicate_intelligence import MAX_CHARACTERS, TokenShingleSimilarity


@dataclass(frozen=True)
class Rendition:
    evidence: Evidence = field(repr=False)
    text: str = field(repr=False)


def assess_novelty(candidate: Rendition, catalog: Sequence[Rendition]) -> str:
    """Return a content-free hint. Editorial decisions require a separate review."""
    if not 1 <= len(catalog) <= 32:
        return "catalog_review_required"
    for record in (candidate, *catalog):
        if (record.evidence.reviewed is not True or not record.evidence.rights.permits_processing
                or not record.text.strip() or len(record.text) > MAX_CHARACTERS):
            return "catalog_review_required"

    similarity = TokenShingleSimilarity()
    hints = {similarity.assess(candidate.text, item.text).disposition for item in catalog}
    if "conflict_candidate" in hints:
        return "conflict_candidate"
    if "near_duplicate" in hints:
        return "near_duplicate_candidate"
    if hints & {"additional_information_candidate", "complementary_candidate"}:
        return "related_candidate"
    if hints == {"new_topic_candidate"}:
        return "possible_new_topic"
    return "catalog_review_required"
