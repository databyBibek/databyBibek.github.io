"""Private lesson composition with independent, revision-bound claim verification."""

from dataclasses import dataclass, field
from enum import StrEnum
import re
from typing import Protocol
import unicodedata

from release_validation.gate import _INJECTION, _SENSITIVE, _UNSAFE_MARKUP, _has_control, _has_private_address
from .contracts import DraftKind, DraftRequest, EvidenceRef
from .engine import draft_article


class LessonKind(StrEnum):
    TUTORIAL = "tutorial"
    EXPLANATION = "explanation"
    IMPLEMENTATION = "implementation"
    TROUBLESHOOTING = "troubleshooting"
    CASE_STUDY = "case_study"
    RESEARCH = "research_summary"
    RETROSPECTIVE = "lessons_learned"
    SERIES = "learning_series"


ACTIVITIES = {
    LessonKind.TUTORIAL: "Try the documented procedure in an isolated lab and record what you observe.",
    LessonKind.EXPLANATION: "Explain the idea in your own words and identify where the cited example stops applying.",
    LessonKind.IMPLEMENTATION: "Write an implementation checklist and decide how you would verify each step.",
    LessonKind.TROUBLESHOOTING: "Separate the observed symptom, your hypothesis, and the evidence needed to test it.",
    LessonKind.CASE_STUDY: "Separate documented outcomes from questions that require more evidence.",
    LessonKind.RESEARCH: "Describe what the cited material supports and what a follow-up study would need to test.",
    LessonKind.RETROSPECTIVE: "Identify one lesson you could test in another setting and explain its limitations.",
    LessonKind.SERIES: "Identify which prerequisite you would practice before moving to the next topic.",
}


@dataclass(frozen=True)
class ProposedClaim:
    text: str = field(repr=False)
    citation_keys: tuple[int, ...]


class LessonProvider(Protocol):
    def propose(self, excerpts: tuple[str, ...], kind: LessonKind) -> tuple[ProposedClaim, ...]: ...


class ClaimVerifier(Protocol):
    def verify(self, claim: str, cited_excerpts: tuple[str, ...], kind: LessonKind) -> bool: ...


@dataclass(frozen=True)
class Lesson:
    title: str
    kind: LessonKind
    claims: tuple[tuple[str, tuple[EvidenceRef, ...]], ...] = field(repr=False)
    exercise: str
    review_required: bool = True


def safe_prose(text, limit):
    if type(text) is not str or not text.strip() or len(text) > limit or _has_control(text):
        return False
    visible = unicodedata.normalize("NFKC", text)
    return not (_INJECTION.search(visible) or _SENSITIVE.search(visible)
                or _UNSAFE_MARKUP.search(visible) or _has_private_address(visible))


# Ambiguous short tokens before a period are conservatively treated as abbreviations.
_SENTENCE_BREAK = re.compile(r"(?<=[.!?]) +(?=[A-Z0-9])")
_ABBREVIATION = re.compile(r"(?:\b[A-Za-z]{1,3}|\b(?:prof|dept|approx|fig|spec|config|ref))\.$", re.IGNORECASE)


def _complete_excerpt_sentences(excerpt):
    pieces = _SENTENCE_BREAK.split(excerpt)
    pending = ""
    for piece in pieces:
        pending = f"{pending} {piece}" if pending else piece
        if not _ABBREVIATION.search(pending):
            yield pending
            pending = ""
    if pending:
        yield pending


class OfflineSentenceVerifier:
    """Require verbatim sentence-level support. Leave inference and truth review to the owner."""

    def verify(self, claim: str, cited_excerpts: tuple[str, ...], kind: LessonKind) -> bool:
        if not safe_prose(claim, 1200) or not cited_excerpts:
            return False
        expected = " ".join(claim.split())
        for excerpt in cited_excerpts:
            if not safe_prose(excerpt, 2000):
                return False
            # Keep case, units, numbers and negation intact. Only complete sentences qualify.
            normalized = " ".join(excerpt.split())
            if expected != normalized and (not expected.endswith((".", "!", "?"))
                    or expected not in _complete_excerpt_sentences(normalized)):
                return False
        return True


def compose_lesson(request: DraftRequest, kind: LessonKind, *, provider: LessonProvider,
                   verifier: ClaimVerifier) -> Lesson | None:
    """Keep generated claims private and hold any unsupported or missing evidence."""
    if not isinstance(kind, LessonKind) or provider is verifier or not isinstance(request, DraftRequest):
        return None
    required_kind = {
        LessonKind.CASE_STUDY: DraftKind.CASE_STUDY,
        LessonKind.TUTORIAL: DraftKind.TUTORIAL,
        LessonKind.IMPLEMENTATION: DraftKind.TUTORIAL,
    }.get(kind)
    if required_kind is not None and request.kind != required_kind:
        return None
    draft = draft_article(request)
    if draft.draft is None or not safe_prose(request.title, 140):
        return None
    claims = tuple(claim for section in draft.draft.sections for claim in section.claims)
    excerpts = tuple(claim.text for claim in claims)
    if not all(safe_prose(excerpt, 2000) for excerpt in excerpts):
        return None
    try:
        proposals = provider.propose(excerpts, kind)
        if type(proposals) is not tuple or not 1 <= len(proposals) <= 12:
            return None
        accepted = []
        covered = set()
        for proposal in proposals:
            if type(proposal) is not ProposedClaim or not safe_prose(proposal.text, 1200):
                return None
            keys = proposal.citation_keys
            if (type(keys) is not tuple or not 1 <= len(keys) <= 6
                    or any(type(key) is not int or not 0 <= key < len(claims) for key in keys)
                    or len(set(keys)) != len(keys)):
                return None
            if verifier.verify(proposal.text, tuple(excerpts[key] for key in keys), kind) is not True:
                return None
            references = tuple(claims[key].reference for key in keys)
            accepted.append((proposal.text, references))
            covered.update(references)
        if not set(request.required_refs) <= covered:
            return None
    except Exception:
        return None
    return Lesson(request.title, kind, tuple(accepted), ACTIVITIES[kind])
