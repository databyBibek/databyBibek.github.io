"""Private, source-bound taxonomy proposals. Decisions never edit the site taxonomy."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re

from grounded_drafts.lesson import safe_prose
from knowledge_classifier import load_taxonomy
from private_library.relationship_contracts import Ref


@dataclass(frozen=True)
class TaxonomyProposal:
    dimension: str
    label: str
    rationale: str
    evidence: Ref
    parent_category: str = ""


def _tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS private_taxonomy_proposals (
        id TEXT PRIMARY KEY,
        payload TEXT NOT NULL,
        taxonomy_version INTEGER NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS private_taxonomy_reviews (
        id INTEGER PRIMARY KEY,
        proposal_id TEXT NOT NULL REFERENCES private_taxonomy_proposals(id),
        outcome TEXT NOT NULL CHECK(outcome IN ('proposed','verified','rejected')),
        happened_at INTEGER NOT NULL
    )""")


def propose_taxonomy(registry, proposal):
    if type(proposal) is not TaxonomyProposal or type(proposal.parent_category) is not str:
        raise ValueError("invalid_taxonomy_proposal")
    taxonomy = load_taxonomy()
    categories = {category.category_id: category for category in taxonomy.categories}
    parent = categories.get(proposal.parent_category)
    if (type(proposal.dimension) is not str or not re.fullmatch(r"D0[1-8]", proposal.dimension)
            or (proposal.parent_category and (parent is None or parent.dimension_id != proposal.dimension))
            or not safe_prose(proposal.label, 80) or not safe_prose(proposal.rationale, 400)
            or type(proposal.evidence) is not Ref or proposal.evidence.kind != "unit"):
        raise ValueError("invalid_taxonomy_proposal")
    if any(category.label.casefold() == proposal.label.strip().casefold() for category in categories.values()):
        raise ValueError("proposal_matches_existing_category")
    payload = json.dumps(asdict(proposal), sort_keys=True, ensure_ascii=True)
    identifier = sha256(f"{taxonomy.version}:{payload}".encode()).hexdigest()
    with registry._transaction():
        row = registry._checked_ref(proposal.evidence)
        if row["current_revision"] != proposal.evidence.revision or not registry._text(proposal.evidence, row):
            raise PermissionError("taxonomy_evidence_requires_review")
        _tables(registry._db)
        created = registry._db.execute("INSERT OR IGNORE INTO private_taxonomy_proposals VALUES (?, ?, ?)",
                                       (identifier, payload, taxonomy.version)).rowcount
        if created:
            registry._db.execute("""INSERT INTO private_taxonomy_reviews(proposal_id,outcome,happened_at)
                                    VALUES (?, 'proposed', ?)""", (identifier, int(registry.clock())))
    return identifier


def _lookup(registry, identifier):
    row = registry._db.execute("SELECT * FROM private_taxonomy_proposals WHERE id = ?", (identifier,)).fetchone()
    if row is None:
        raise KeyError("unknown_taxonomy_proposal")
    proposal = json.loads(row["payload"])
    evidence = Ref(**proposal.pop("evidence"))
    source = registry._checked_ref(evidence)
    if source["current_revision"] != evidence.revision or not registry._text(evidence, source):
        raise PermissionError("taxonomy_evidence_requires_review")
    reviews = tuple(item["outcome"] for item in registry._db.execute("""
        SELECT outcome FROM private_taxonomy_reviews WHERE proposal_id = ? ORDER BY id
    """, (identifier,)))
    return {**proposal, "id": identifier, "taxonomy_version": row["taxonomy_version"],
            "outcome": reviews[-1], "count": len(reviews)}


def read_taxonomy_proposal(registry, identifier):
    with registry._transaction(write=False):
        return _lookup(registry, identifier)


def review_taxonomy_proposal(registry, identifier, outcome, *, expected_count):
    if outcome not in ("verified", "rejected") or type(expected_count) is not int:
        raise ValueError("invalid_taxonomy_review")
    with registry._transaction():
        current = _lookup(registry, identifier)
        if (current["count"] != expected_count or current["outcome"] != "proposed"
                or current["taxonomy_version"] != load_taxonomy().version):
            raise ValueError("stale_taxonomy_review")
        registry._db.execute("""INSERT INTO private_taxonomy_reviews(proposal_id,outcome,happened_at)
                                VALUES (?, ?, ?)""", (identifier, outcome, int(registry.clock())))
