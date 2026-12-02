"""Conservative pairwise comparison of authorized text renditions."""

from dataclasses import dataclass
from hashlib import sha256
import re
from typing import Protocol
import unicodedata


ALGORITHM = "text-shingle-v2"
MAX_CHARACTERS = 200_000
TOKENS = re.compile(r"[^\W\d_]+|\d+(?:[.:/-]\d+)*|[=<>!]+")
NUMBER_WORDS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                   "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty "
                   "ninety hundred thousand million billion".split())
NEGATIONS = {"no", "not", "never", "without", "enable", "disable", "enabled", "disabled"}


@dataclass(frozen=True)
class TextAssessment:
    disposition: str
    kind: str | None = None
    similarity: float | None = None
    reverse: bool = False


class SimilarityProvider(Protocol):
    version: str

    def assess(self, left: str, right: str) -> TextAssessment:
        """Compare private evidence locally. Never write registry state or grant rights."""


def _shingles(tokens):
    return set(zip(tokens, tokens[1:], tokens[2:]))


CRITICAL_WORDS = NEGATIONS | NUMBER_WORDS


def _critical(tokens):
    return tuple(token.casefold() for token in tokens
                 if token[0].isdigit() or token.casefold() in CRITICAL_WORDS or token[0] in "=<>!")


def _matching_paragraphs(first, second, threshold):
    def substantial(text):
        return [grams for paragraph in re.split(r"\n\s*\n", text)
                if len(grams := _shingles(TOKENS.findall(paragraph))) >= 4]

    left, right = substantial(first), substantial(second)
    if max(len(left), len(right)) > 128:
        return False
    return all(
        any(len(para & other) / len(para | other) >= threshold for other in candidates)
        for paragraphs, candidates in ((left, right), (right, left)) for para in paragraphs
    )


class TokenShingleSimilarity:
    version = ALGORITHM

    def assess(self, left, right):
        if max(len(left), len(right)) > MAX_CHARACTERS or not left.strip() or not right.strip():
            return TextAssessment("uncertain")
        left_tokens, right_tokens = (TOKENS.findall(text) for text in (left, right))
        if min(len(set(left_tokens)), len(set(right_tokens))) < 8:
            return TextAssessment("uncertain")
        # Keep case and punctuation in normalized fingerprints. Equality of extracted
        # renditions remains distinct from exact equality of authoritative source bytes.
        first, second = (sha256(" ".join(unicodedata.normalize("NFC", text).split()).encode()).digest()
                         for text in (left, right))
        if first == second:
            return TextAssessment("near_duplicate", "near_duplicate", 1.0)
        a, b = _shingles(left_tokens), _shingles(right_tokens)
        shared = len(a & b)
        similarity = shared / len(a | b)
        containment = shared / min(len(a), len(b))
        if (similarity >= 0.45 or containment >= 0.85) and _critical(left_tokens) != _critical(right_tokens):
            return TextAssessment("conflict_candidate", "conflicting_information", similarity)
        if similarity >= 0.80:
            if not _matching_paragraphs(left, right, 0.60):
                return TextAssessment("uncertain")
            return TextAssessment("near_duplicate", "near_duplicate", similarity)
        if containment >= 0.85 and max(len(a), len(b)) >= 1.25 * min(len(a), len(b)):
            return TextAssessment("additional_information_candidate", "supplementary_material",
                                  containment, reverse=len(a) < len(b))
        if similarity >= 0.50 and _matching_paragraphs(left, right, 0.50):
            return TextAssessment("complementary_candidate", "related_knowledge", similarity)
        if similarity < 0.12 and min(len(a), len(b)) >= 16:
            return TextAssessment("new_topic_candidate")
        return TextAssessment("uncertain")


class LocalEmbeddingSimilarity:
    """Optional inferred relationships from a separately approved offline embedder."""

    def __init__(self, embedder, provider_id):
        if type(provider_id) is not str or not re.fullmatch(r"[A-Za-z0-9._-]{1,50}", provider_id):
            raise ValueError("invalid_similarity_provider")
        self.embedder = embedder
        self.version = f"embedding-corroborated-v2.{provider_id}"
        self.lexical = TokenShingleSimilarity()

    def assess(self, left, right):
        from knowledge_semantic import cosine, unit_vector

        baseline = self.lexical.assess(left, right)
        if baseline.kind is not None or max(len(left), len(right)) > 8000:
            return baseline
        a, b = (TOKENS.findall(text.casefold()) for text in (left, right))
        if min(len(set(a)), len(set(b))) < 8 or _critical(a) != _critical(b):
            return baseline
        try:
            first, second = self.embedder.embed((left, right), role="query")
            if not 1 <= len(first) == len(second) <= 8192:
                return baseline
            strength = cosine(unit_vector(first), unit_vector(second))
        except Exception:
            return baseline
        if strength < .90:
            return baseline
        # Similar meaning cannot establish that altered details are redundant.
        # Keep these inferred links separate from exact and near-duplicate decisions.
        return TextAssessment("semantic_related_candidate", "related_knowledge", min(1.0, strength))
