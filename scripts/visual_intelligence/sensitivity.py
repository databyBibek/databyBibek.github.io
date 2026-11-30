"""Private, conservative OCR indicators. A clean scan grants no clearance."""

from collections import defaultdict
from ipaddress import ip_address, ip_network
import re

from visual_intelligence.contracts import Region, SensitiveFinding


PATTERNS = {
    "credential_label": re.compile(
        r"\b(?:password|passwd|credential|secret|api[ _-]?key|access[ _-]?token|authorization|bearer)\b",
        re.IGNORECASE,
    ),
    "personal_or_organization_label": re.compile(
        r"\b(?:employee|student|staff|customer|client|organization|company|full name)\b", re.IGNORECASE,
    ),
    "equipment_identifier_label": re.compile(
        r"\b(?:serial(?:\s+number)?|service\s+tag|asset\s+(?:tag|id)|mac\s+address)\b", re.IGNORECASE,
    ),
    "email_address": re.compile(r"\b[\w.%+-]+@[\w.-]+\.[\w-]{2,}\b", re.IGNORECASE),
    "mac_address": re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.IGNORECASE),
    "physical_security_label": re.compile(
        r"\b(?:badge reader|access control panel|camera coverage|security desk|door controller)\b",
        re.IGNORECASE,
    ),
}
IPV4 = re.compile(r"(?<![\d.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![\d.])")
IPV6 = re.compile(r"(?<![\w:])[0-9a-fA-F:]{3,}(?![\w:])")
INTERNAL = tuple(ip_network(address) for address in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "fc00::/7", "fe80::/10", "::1/128",
))


def _has_internal_address(text):
    for expression in (IPV4, IPV6):
        for match in expression.finditer(text):
            try:
                address = ip_address(match.group())
            except ValueError:
                continue
            if any(address in network for network in INTERNAL):
                return True
    return False


def detect_sensitive(words):
    by_line = defaultdict(list)
    for word in words:
        by_line[word.line].append(word)
    findings = []
    for line in by_line.values():
        text = " ".join(word.text for word in line)
        kinds = [kind for kind, expression in PATTERNS.items() if expression.search(text)]
        if _has_internal_address(text):
            kinds.append("internal_address")
        if not kinds:
            continue
        left = min(word.region.x for word in line)
        top = min(word.region.y for word in line)
        right = max(word.region.x + word.region.width for word in line)
        bottom = max(word.region.y + word.region.height for word in line)
        region = Region(left, top, right - left, bottom - top)
        findings.extend(SensitiveFinding(kind, region) for kind in kinds)
    return tuple(findings)
