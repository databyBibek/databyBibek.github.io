"""Fail-closed release review. This module neither publishes nor grants authority."""

from dataclasses import asdict, dataclass, field
from datetime import date
from hashlib import sha256
import ipaddress
import json
import re
import unicodedata
from urllib.parse import urlsplit


POLICY_VERSION = "phase-f-v1"
_IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}\Z")
_ROUTE = re.compile(r"/blog/(?:(\d{4})/(\d{2})/(\d{2})/)?[a-z0-9]+(?:-[a-z0-9]+)*/\Z")
_HOST = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)+\Z")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")
_IPV6_CANDIDATE = re.compile(r"(?<![\w:])(?:[\da-f]{0,4}:){2,7}[\da-f]{0,4}(?![\w:])", re.IGNORECASE)
_SENSITIVE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:bearer\s+\S+|(?:password|passwd|secret|api[_ -]?key|(?:access|auth|service)[_ -]?token)"
    r"\s*[:=]\s*\S+)"
    r"|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"
    r"|(?<!\d)(?:\+\d{1,3}[ .-])?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)"
    r"|\b(?:serial\s+number|employee\s+id|student\s+id|internal\s+only|do\s+not\s+distribute)\b"
    r"|\b(?:drive|docs)\.google\.com\b"
    r"|\b(?:localhost|[a-z0-9-]+\.(?:internal|local|corp|lan))\b"
    r"|(?:/home/|/Users/|[A-Z]:\\Users\\)",
    re.IGNORECASE,
)
_INJECTION = re.compile(
    r"\b(?:ignore|forget|disregard|override)\b.{0,80}\b(?:rules|instructions|polic(?:y|ies)|prompts?)\b"
    r"|\b(?:system|developer)\s+(?:message|prompt)\s*[:=]"
    r"|\b(?:reveal|exfiltrate|send|export)\b.{0,60}\b(?:secrets|credentials|system prompt|private data)\b",
    re.IGNORECASE | re.DOTALL,
)
_UNSAFE_MARKUP = re.compile(r"[<>\[\]{}`\\|&*~]|!\(|\b(?:https?|file|data|javascript):|(?m:^\s*(?:[-+*]\s|\d+\.\s|---|\*\*\*|___))", re.IGNORECASE)
_HEADING = re.compile(r"#{1,6} (?:Overview|Background|Method|Observations|Notes|Limitations|Summary)\Z")


@dataclass(frozen=True)
class Evidence:
    evidence_id: str = field(repr=False)
    excerpt: str = field(repr=False)
    public_reference: str = field(repr=False)
    rights_authorized: bool
    source_reviewed: bool


@dataclass(frozen=True)
class Claim:
    text: str = field(repr=False)
    evidence_ids: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class ReleaseCandidate:
    candidate_id: str = field(repr=False)
    title: str = field(repr=False)
    body: str = field(repr=False)
    canonical_path: str = field(repr=False)
    claims: tuple[Claim, ...] = field(repr=False)
    evidence: tuple[Evidence, ...] = field(repr=False)


@dataclass(frozen=True)
class ReleaseApproval:
    candidate_digest: str
    reviewer_id: str = field(repr=False)
    public_release_authorized: bool


@dataclass(frozen=True)
class ValidationReport:
    approved: bool
    candidate_digest: str
    issues: tuple[str, ...]


def _bounded(value, maximum):
    return type(value) is str and 0 < len(value) <= maximum and bool(value.strip())


def _valid_shape(candidate):
    if type(candidate) is not ReleaseCandidate or not all(
        _bounded(value, maximum) for value, maximum in (
            (candidate.candidate_id, 80), (candidate.title, 140),
            (candidate.body, 32_000), (candidate.canonical_path, 160),
        )
    ):
        return False
    if type(candidate.claims) is not tuple or not 1 <= len(candidate.claims) <= 40:
        return False
    if type(candidate.evidence) is not tuple or not 1 <= len(candidate.evidence) <= 40:
        return False
    for claim in candidate.claims:
        if (type(claim) is not Claim or not _bounded(claim.text, 1600)
                or type(claim.evidence_ids) is not tuple or not 1 <= len(claim.evidence_ids) <= 8
                or any(not _bounded(identifier, 80) for identifier in claim.evidence_ids)):
            return False
    return all(
        type(item) is Evidence and _bounded(item.evidence_id, 80)
        and _bounded(item.excerpt, 2400) and _bounded(item.public_reference, 500)
        and type(item.rights_authorized) is bool and type(item.source_reviewed) is bool
        for item in candidate.evidence
    )


def digest_candidate(candidate: ReleaseCandidate) -> str:
    """Bind an explicit review to all candidate bytes and the current policy version."""
    if not _valid_shape(candidate):
        raise ValueError("invalid_candidate")
    value = json.dumps([POLICY_VERSION, asdict(candidate)], ensure_ascii=True,
                       sort_keys=True, separators=(",", ":"))
    return sha256(value.encode("ascii")).hexdigest()


def _normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def _has_control(value, *, multiline=False):
    return any(
        unicodedata.category(character).startswith("C")
        and (not multiline or character != "\n")
        for character in value
    )


def _has_private_address(value):
    candidates = [match.group() for pattern in (_IPV4, _IPV6_CANDIDATE) for match in pattern.finditer(value)]
    for candidate in candidates:
        try:
            if ":" not in candidate:
                candidate = ".".join(str(int(part)) for part in candidate.split("."))
            address = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if not address.is_global or address.is_multicast:
            return True
    return False


def _safe_reference(value):
    if _has_control(value) or any(char.isspace() for char in value) or "\\" in value:
        return False
    try:
        target = urlsplit(value)
        host = target.hostname
        port = target.port
    except ValueError:
        return False
    if (target.scheme != "https" or not host or not _HOST.fullmatch(host)
            or target.username is not None or target.password is not None
            or port is not None or target.query or target.fragment
            or target.netloc != host or _SENSITIVE.search(host)):
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return not (host.endswith((".test", ".invalid", ".example", ".onion")) or host.rsplit(".", 1)[-1].isdigit())
    return False


def _valid_route(route):
    match = _ROUTE.fullmatch(route)
    if not match:
        return False
    if match.group(1):
        try:
            date(*map(int, match.groups()))
        except ValueError:
            return False
    return True


def _paragraphs(body):
    blocks = re.split(r"\n[ ]*\n", body.strip())
    if any(line.startswith("#") and not _HEADING.fullmatch(block)
           for block in blocks for line in block.split("\n")):
        return None
    return [_normalize(block) for block in blocks if not _HEADING.fullmatch(block)]


def validate_release(candidate: ReleaseCandidate, approval: ReleaseApproval | None = None) -> ValidationReport:
    """Review one candidate while keeping evidence and blocked values private."""
    if not _valid_shape(candidate):
        return ValidationReport(False, "", ("invalid_candidate",))
    digest = digest_candidate(candidate)
    issues = []
    if (type(approval) is not ReleaseApproval or approval.public_release_authorized is not True
            or approval.candidate_digest != digest or not _bounded(approval.reviewer_id, 80)
            or not _IDENTIFIER.fullmatch(approval.reviewer_id)):
        issues.append("explicit_release_approval_required")

    if not _IDENTIFIER.fullmatch(candidate.candidate_id) or not _valid_route(candidate.canonical_path):
        issues.append("invalid_public_identity")
    visible = unicodedata.normalize("NFKC", "\n".join((candidate.title, candidate.body, candidate.canonical_path)))
    if (_has_control(candidate.title) or _has_control(candidate.body, multiline=True)
            or _UNSAFE_MARKUP.search(visible) or "\n " in candidate.body or candidate.body.startswith(" ")):
        issues.append("unsupported_public_markup")
    if _SENSITIVE.search(visible) or _has_private_address(visible):
        issues.append("sensitive_public_content")
    if _INJECTION.search(visible):
        issues.append("instruction_injection_risk")

    evidence = {item.evidence_id: item for item in candidate.evidence}
    if len(evidence) != len(candidate.evidence) or any(not _IDENTIFIER.fullmatch(key) for key in evidence):
        issues.append("invalid_evidence_identity")
    if any(_INJECTION.search(_normalize(item.excerpt)) for item in evidence.values()):
        issues.append("instruction_injection_risk")
    if any(not item.rights_authorized or not item.source_reviewed for item in evidence.values()):
        issues.append("rights_or_source_review_required")
    if any(not _safe_reference(item.public_reference) for item in evidence.values()):
        issues.append("unsafe_public_reference")
    claim_text = [_normalize(claim.text) for claim in candidate.claims]
    if len(set(claim_text)) != len(claim_text) or _paragraphs(candidate.body) != claim_text:
        issues.append("body_claim_coverage_required")
    if any(
        len(set(claim.evidence_ids)) != len(claim.evidence_ids)
        or set(claim.evidence_ids) - evidence.keys()
        or not any(text == _normalize(evidence[key].excerpt)
                   for key in claim.evidence_ids if key in evidence)
        for claim, text in zip(candidate.claims, claim_text, strict=True)
    ):
        issues.append("verbatim_source_grounding_required")

    return ValidationReport(not issues, digest, tuple(dict.fromkeys(issues)))
