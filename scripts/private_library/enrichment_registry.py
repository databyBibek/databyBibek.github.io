"""Private graph and review operations over the revision registry."""

from dataclasses import asdict
import json
import math
import re
from uuid import uuid4

from knowledge_classifier import load_taxonomy

from private_library.duplicate_intelligence import MAX_CHARACTERS, SimilarityProvider, TokenShingleSimilarity
from private_library.relationship_contracts import (
    ArticleProposal, Assessment, ClassificationReview, Collection, Evidence, Ref, Relationship, Review,
)
from private_library.sqlite_registry import SQLiteRegistry


SYMMETRIC = frozenset({
    "exact_duplicate", "near_duplicate", "related_knowledge", "same_project", "conflicting_information",
})
KINDS = SYMMETRIC | {
    "supporting_evidence", "supplementary_material", "revision", "correction", "superseded_knowledge",
    "prerequisite_knowledge", "related_learning_series", "potential_article_enrichment",
}
ACTIONS = frozenset({
    "create_article", "extend_learning_series", "revise_article", "add_supporting_illustrations",
    "propose_category", "hold_for_review", "skip_redundant",
})
CONTENT_REFS = {"revision", "unit"}
MEMBER_REFS = CONTENT_REFS | {"source"}
INFERRED_KINDS = {"near_duplicate", "conflicting_information", "supplementary_material", "related_knowledge"}


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _ref(reference):
    return _json(asdict(reference))


def _decode(reference):
    return Ref(**json.loads(reference))


def _read_evidence(encoded):
    data = json.loads(encoded)
    return Evidence(data["method"], tuple(Ref(**ref) for ref in data["references"]), data["note"])


class EnrichmentRegistry(SQLiteRegistry):
    def _checked_ref(self, ref):
        if not isinstance(ref, Ref) or any(not isinstance(value, str) or len(value) > 512
                                           for value in (ref.identifier, ref.revision, ref.unit_key)):
            raise ValueError("Invalid relationship reference.")
        requires_revision = ref.kind in CONTENT_REFS and not ref.revision
        unexpected_revision = ref.kind not in CONTENT_REFS | {"publication"} and ref.revision
        if (not ref.identifier.strip() or (ref.kind == "unit") != bool(ref.unit_key)
                or requires_revision or unexpected_revision):
            raise ValueError("Invalid relationship reference shape.")
        if ref.kind in MEMBER_REFS:
            revision = ref.revision
            if ref.kind == "source":
                source = self._db.execute("SELECT current_revision FROM sources WHERE id = ?",
                                          (ref.identifier,)).fetchone()
                if source is None:
                    raise KeyError("Unknown relationship source.")
                revision = source["current_revision"]
            row = self._revision(ref.identifier, revision)
            if row["availability"] != "available" or not self._rights(row).permits_processing:
                raise PermissionError("Relationship provenance is not authorized.")
            if ref.kind == "unit" and self._db.execute(
                "SELECT 1 FROM units WHERE revision_id = ? AND unit_key = ?", (row["id"], ref.unit_key),
            ).fetchone() is None:
                raise KeyError("Unknown relationship unit.")
            return row
        if ref.kind == "collection":
            found = self._db.execute("SELECT 1 FROM collections WHERE id = ?", (ref.identifier,)).fetchone()
        elif ref.kind == "publication" and ref.revision:
            found = self._db.execute(
                "SELECT 1 FROM publication_revisions WHERE publication_id = ? AND revision = ?",
                (ref.identifier, ref.revision),
            ).fetchone()
        elif ref.kind == "publication":
            found = self._db.execute("SELECT 1 FROM publications WHERE id = ?", (ref.identifier,)).fetchone()
        elif ref.kind == "series" and re.fullmatch(r"D0[1-8]-[a-z0-9]+(?:-[a-z0-9]+)*", ref.identifier):
            return None  # Private proposal target. Editorial validation resolves it later.
        else:
            raise ValueError("Unsupported relationship reference.")
        if found is None:
            raise KeyError("Unknown relationship reference.")
        return None

    def _checked_evidence(self, evidence):
        if (not isinstance(evidence, Evidence) or not isinstance(evidence.method, str)
                or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", evidence.method)
                or not 1 <= len(evidence.references) <= 32
                or not isinstance(evidence.note, str) or len(evidence.note) > 2048):
            raise ValueError("Invalid relationship evidence.")
        for ref in evidence.references:
            self._checked_ref(ref)
        return _json(asdict(evidence))

    def _add_edge(self, kind, left, right, evidence, *, version, status, confidence):
        if kind not in KINDS or left == right or not re.fullmatch(r"[a-zA-Z0-9._-]{1,80}", version):
            raise ValueError("Invalid relationship.")
        if confidence is not None and (
            isinstance(confidence, bool) or not isinstance(confidence, (float, int))
            or not math.isfinite(confidence) or not 0 <= confidence <= 1
        ):
            raise ValueError("Invalid similarity or confidence.")
        self._checked_ref(left)
        self._checked_ref(right)
        if kind in ("exact_duplicate", "near_duplicate") and (
            left.kind not in MEMBER_REFS or left.kind != right.kind
        ):
            raise ValueError("Duplicate relationships require comparable source references.")
        if kind == "revision" and (
            left.kind not in CONTENT_REFS | {"publication"} or left.kind != right.kind
            or left.identifier != right.identifier or not left.revision or not right.revision
            or left.revision == right.revision
        ):
            raise ValueError("Revision relationships require distinct revisions of one identity.")
        if kind == "related_learning_series" and "series" not in (left.kind, right.kind):
            raise ValueError("A learning-series relationship must reference a series.")
        if kind == "potential_article_enrichment" and right.kind != "publication":
            raise ValueError("An enrichment relationship must target a publication.")
        encoded = self._checked_evidence(evidence)
        a, b = _ref(left), _ref(right)
        if kind in SYMMETRIC:
            a, b = sorted((a, b))
        existing = self._db.execute(
            """SELECT id FROM relationships
               WHERE kind = ? AND left_ref = ? AND right_ref = ? AND algorithm_version = ?""",
            (kind, a, b, version),
        ).fetchone()
        if existing:
            if version == "review-v1":
                prior = self._db.execute(
                    "SELECT evidence FROM relationship_events WHERE relationship_id = ? ORDER BY id LIMIT 1",
                    (existing["id"],),
                ).fetchone()
                if prior["evidence"] != encoded:
                    raise ValueError("Relationship already exists. Record additional evidence through review.")
            return existing["id"]
        identifier, at = uuid4().hex, int(self.clock())
        self._db.execute("INSERT INTO relationships VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (identifier, kind, a, b, version, at, confidence))
        self._db.execute(
            "INSERT INTO relationship_events (relationship_id, status, happened_at, evidence) VALUES (?, ?, ?, ?)",
            (identifier, status, at, encoded),
        )
        return identifier

    def propose_relationship(self, kind, left, right, evidence):
        with self._transaction():
            return self._add_edge(kind, left, right, evidence, version="review-v1",
                                  status="proposed", confidence=None)

    def _relationship(self, identifier):
        row = self._db.execute("SELECT * FROM relationships WHERE id = ?", (identifier,)).fetchone()
        if row is None:
            raise KeyError("Unknown relationship.")
        left, right = (_decode(row[key]) for key in ("left_ref", "right_ref"))
        self._checked_ref(left)
        self._checked_ref(right)
        reviews = []
        for event in self._db.execute(
            "SELECT * FROM relationship_events WHERE relationship_id = ? ORDER BY id", (identifier,),
        ):
            evidence = _read_evidence(event["evidence"])
            self._checked_evidence(evidence)
            reviews.append(Review(event["status"], event["happened_at"], evidence))
        return Relationship(identifier, row["kind"], left, right, row["algorithm_version"],
                            row["created_at"], row["confidence"], tuple(reviews))

    def relationship(self, identifier):
        with self._transaction(write=False):
            return self._relationship(identifier)

    def relationships_for(self, reference):
        """List visible links without revealing links to inaccessible evidence."""
        with self._transaction(write=False):
            self._checked_ref(reference)
            key = _ref(reference)
            visible = []
            for row in self._db.execute(
                "SELECT id FROM relationships WHERE left_ref = ? OR right_ref = ? ORDER BY created_at, id",
                (key, key),
            ):
                try:
                    visible.append(self._relationship(row["id"]))
                except PermissionError:
                    continue
            return tuple(visible)

    def review_relationship(self, identifier, status, evidence, *, expected_review_count=None):
        if status not in ("verified", "rejected"):
            raise ValueError("Invalid review decision.")
        with self._transaction():
            reviews = self._relationship(identifier).reviews
            if expected_review_count is not None and (
                type(expected_review_count) is not int or expected_review_count != len(reviews)
            ):
                raise ValueError("Stale relationship review.")
            previous = reviews[-1]
            encoded = self._checked_evidence(evidence)
            if (previous.status, previous.evidence) != (status, evidence):
                self._db.execute(
                    """INSERT INTO relationship_events (relationship_id, status, happened_at, evidence)
                       VALUES (?, ?, ?, ?)""",
                    (identifier, status, int(self.clock()), encoded),
                )

    def _text(self, reference, revision):
        if revision["status"] != "completed":
            return None
        params = (revision["id"], reference.unit_key, reference.unit_key)
        selection = "FROM units WHERE revision_id = ? AND (? = '' OR unit_key = ?)"
        size, usable = self._db.execute(
            "SELECT SUM(length(CAST(content AS BLOB)) + 2), MIN(quality = 'usable') " + selection, params,
        ).fetchone()
        if not size or size > MAX_CHARACTERS or not usable:
            return None
        return "\n\n".join(row["content"] for row in self._db.execute(
            "SELECT content " + selection + " ORDER BY rowid", params,
        ))

    def assess_pair(self, left, right, *, similarity: SimilarityProvider | None = None):
        if left == right or left.kind != right.kind or left.kind not in CONTENT_REFS:
            raise ValueError("Compare two distinct revisions or two distinct knowledge units.")
        # Canonical order makes a retry from either side produce the same proposals.
        left, right = sorted((left, right), key=_ref)
        provider = similarity if similarity is not None else TokenShingleSimilarity()
        with self._transaction():
            a, b = self._checked_ref(left), self._checked_ref(right)
            links = []
            lineage = left.kind == "revision" and left.identifier == right.identifier and a["id"] != b["id"]
            if lineage:
                newer, older = (right, left) if b["id"] > a["id"] else (left, right)
                links.append(self._add_edge(
                    "revision", newer, older, Evidence("provider_revision_history", (newer, older)),
                    version="source-lineage-v1", status="verified", confidence=None,
                ))
            if (left.kind == "revision" and a["status"] in ("completed", "duplicate")
                    and b["status"] in ("completed", "duplicate") and a["exact_sha256"]
                    and a["exact_sha256"] == b["exact_sha256"] and a["mime_type"] == b["mime_type"]):
                links.append(self._add_edge(
                    "exact_duplicate", left, right, Evidence("authoritative_sha256", (left, right)),
                    version="exact-source-v1", status="verified", confidence=1.0,
                ))
                return Assessment("identical_source", tuple(links))
            first, second = self._text(left, a), self._text(right, b)
            if first is None or second is None:
                return Assessment("update_candidate" if lineage else "uncertain", tuple(links))
            if left.kind == "unit" and first == second:
                links.append(self._add_edge(
                    "exact_duplicate", left, right, Evidence("identical_extracted_text", (left, right)),
                    version="exact-unit-text-v1", status="verified", confidence=1.0,
                ))
                return Assessment("identical_unit_text", tuple(links))

            decision = provider.assess(first, second)
            if decision.kind is not None:
                if decision.kind not in INFERRED_KINDS:
                    raise ValueError("Similarity provider returned an unsupported inference.")
                origin, target = (right, left) if decision.reverse else (left, right)
                links.append(self._add_edge(
                    decision.kind, origin, target, Evidence("rendition_similarity", (left, right)),
                    version=provider.version, status="inferred", confidence=decision.similarity,
                ))
            disposition = decision.disposition
            if lineage and disposition not in ("conflict_candidate", "near_duplicate"):
                disposition = "update_candidate"
            return Assessment(disposition, tuple(links))

    def create_collection(self, label, kind):
        if kind not in ("project", "subject") or not isinstance(label, str) or not 1 <= len(label.strip()) <= 256:
            raise ValueError("Invalid private collection.")
        identifier = uuid4().hex
        with self._transaction():
            self._db.execute("INSERT INTO collections VALUES (?, ?, ?, ?)",
                             (identifier, label, kind, int(self.clock())))
        return Ref("collection", identifier)

    def collection(self, ref):
        if ref.kind != "collection":
            raise ValueError("A collection reference is required.")
        with self._transaction(write=False):
            self._checked_ref(ref)
            row = self._db.execute("SELECT * FROM collections WHERE id = ?", (ref.identifier,)).fetchone()
            return Collection(ref, row["label"], row["kind"], row["created_at"])

    def set_membership(self, collection, member, *, active, evidence):
        if collection.kind != "collection" or member.kind not in MEMBER_REFS or type(active) is not bool:
            raise ValueError("Invalid collection membership.")
        with self._transaction():
            self._checked_ref(collection)
            self._checked_ref(member)
            encoded = self._checked_evidence(evidence)
            if member.kind == "source" and not any(
                ref.kind in CONTENT_REFS and ref.identifier == member.identifier for ref in evidence.references
            ):
                raise ValueError("Source membership evidence must pin a source revision.")
            key = _ref(member)
            latest = self._db.execute(
                """SELECT active, evidence FROM membership_events
                   WHERE collection_id = ? AND member_ref = ? ORDER BY id DESC LIMIT 1""",
                (collection.identifier, key),
            ).fetchone()
            if latest is None and not active:
                raise ValueError("Cannot remove an unknown member.")
            if latest is None or (latest["active"], latest["evidence"]) != (active, encoded):
                self._db.execute(
                    """INSERT INTO membership_events (collection_id, member_ref, active, happened_at, evidence)
                       VALUES (?, ?, ?, ?, ?)""",
                    (collection.identifier, key, active, int(self.clock()), encoded),
                )

    def collection_members(self, collection):
        if collection.kind != "collection":
            raise ValueError("A collection reference is required.")
        with self._transaction(write=False):
            self._checked_ref(collection)
            members = []
            for row in self._db.execute(
                """SELECT member_ref, evidence FROM membership_events
                   WHERE collection_id = ? AND active = 1 AND id IN (
                       SELECT MAX(id) FROM membership_events WHERE collection_id = ? GROUP BY member_ref
                   ) ORDER BY member_ref""",
                (collection.identifier, collection.identifier),
            ):
                member = _decode(row["member_ref"])
                try:
                    self._checked_ref(member)
                    self._checked_evidence(_read_evidence(row["evidence"]))
                except PermissionError:
                    continue
                members.append(member)
            return tuple(members)

    def membership_history(self, collection):
        if collection.kind != "collection":
            raise ValueError("A collection reference is required.")
        with self._transaction(write=False):
            self._checked_ref(collection)
            visible = []
            for row in self._db.execute(
                "SELECT * FROM membership_events WHERE collection_id = ? ORDER BY id", (collection.identifier,),
            ):
                member, evidence = _decode(row["member_ref"]), _read_evidence(row["evidence"])
                try:
                    self._checked_ref(member)
                    self._checked_evidence(evidence)
                except PermissionError:
                    continue
                visible.append((member, bool(row["active"]), row["happened_at"], evidence))
            return tuple(visible)

    def register_publication(self, identifier, canonical_path, revision):
        if (not isinstance(canonical_path, str) or not re.fullmatch(r"/(?:[A-Za-z0-9._~-]+/)*[A-Za-z0-9._~-]+/?", canonical_path)
                or {"..", "."} & set(canonical_path.split("/"))
                or any(not isinstance(value, str) or not 1 <= len(value.strip()) <= 512
                       for value in (identifier, revision))):
            raise ValueError("Invalid existing publication metadata.")
        with self._transaction():
            self._db.execute("INSERT INTO publications VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
                             (identifier, canonical_path))
            path = self._db.execute(
                "SELECT canonical_path FROM publications WHERE id = ?", (identifier,),
            ).fetchone()[0]
            if path != canonical_path:
                raise ValueError("An existing publication URL cannot be replaced.")
            self._db.execute("INSERT OR IGNORE INTO publication_revisions VALUES (?, ?, ?)",
                             (identifier, revision, int(self.clock())))
        return Ref("publication", identifier, revision)

    def propose_article_action(self, action, origin, evidence, *, target=None):
        if action not in ACTIONS or origin.kind not in ("unit", "collection"):
            raise ValueError("Invalid article proposal.")
        target_kind = {"revise_article": "publication", "extend_learning_series": "series"}.get(action)
        if target_kind and (target is None or target.kind != target_kind):
            raise ValueError("The proposal lacks its required target.")
        if target is not None and target.kind not in ("publication", "series"):
            raise ValueError("Invalid proposal target.")
        with self._transaction():
            self._checked_ref(origin)
            if target is not None:
                self._checked_ref(target)
            encoded = self._checked_evidence(evidence)
            a, b = _ref(origin), _ref(target) if target is not None else ""
            self._db.execute(
                """INSERT INTO article_proposals VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(action, origin_ref, target_ref, evidence) DO NOTHING""",
                (uuid4().hex, action, a, b, encoded, int(self.clock())),
            )
            row = self._db.execute(
                """SELECT id, created_at FROM article_proposals
                   WHERE action = ? AND origin_ref = ? AND target_ref = ? AND evidence = ?""",
                (action, a, b, encoded),
            ).fetchone()
            return ArticleProposal(row["id"], action, origin, target, evidence, row["created_at"])


    def article_proposals_for(self, origin):
        with self._transaction(write=False):
            self._checked_ref(origin)
            visible = []
            for row in self._db.execute(
                "SELECT * FROM article_proposals WHERE origin_ref = ? ORDER BY created_at, id", (_ref(origin),),
            ):
                target = _decode(row["target_ref"]) if row["target_ref"] else None
                evidence = _read_evidence(row["evidence"])
                try:
                    if target is not None:
                        self._checked_ref(target)
                    self._checked_evidence(evidence)
                except PermissionError:
                    continue
                visible.append(ArticleProposal(
                    row["id"], row["action"], origin, target, evidence, row["created_at"],
                ))
            return tuple(visible)


    def record_classification(self, reference, *, status, category_id=None, taxonomy_version,
                              classifier_version, evidence):
        """Append an explicitly reviewed decision. Relationship scores never assign categories."""
        if reference.kind != "unit" or status not in ("unclassified", "ambiguous", "classified"):
            raise ValueError("Invalid classification review.")
        if (not isinstance(classifier_version, str)
                or not re.fullmatch(r"[a-zA-Z0-9._-]{1,80}", classifier_version)):
            raise ValueError("A classifier version is required.")
        taxonomy = load_taxonomy()
        if type(taxonomy_version) is not int or taxonomy_version != taxonomy.version:
            raise ValueError("Review must reference the current approved taxonomy.")
        if status == "classified":
            if category_id not in {category.category_id for category in taxonomy.categories}:
                raise ValueError("Unknown approved category.")
        elif category_id is not None:
            raise ValueError("An abstention cannot carry a category.")
        with self._transaction():
            row = self._checked_ref(reference)
            encoded = self._checked_evidence(evidence)
            self._db.execute(
                """INSERT INTO classification_reviews
                   (revision_id, unit_key, status, category_id, taxonomy_version, classifier_version, evidence, happened_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(revision_id, unit_key, status, category_id, taxonomy_version, classifier_version, evidence)
                   DO NOTHING""",
                (row["id"], reference.unit_key, status, category_id or "", taxonomy_version,
                 classifier_version, encoded, int(self.clock())),
            )

    def classification_history(self, reference):
        if reference.kind != "unit":
            raise ValueError("A knowledge unit reference is required.")
        with self._transaction(write=False):
            revision = self._checked_ref(reference)
            history = []
            for row in self._db.execute(
                """SELECT * FROM classification_reviews WHERE revision_id = ? AND unit_key = ? ORDER BY id""",
                (revision["id"], reference.unit_key),
            ):
                evidence = _read_evidence(row["evidence"])
                try:
                    self._checked_evidence(evidence)
                except PermissionError:
                    continue
                history.append(ClassificationReview(
                    row["status"], row["category_id"] or None, row["taxonomy_version"],
                    row["classifier_version"], evidence, row["happened_at"],
                ))
            return tuple(history)
