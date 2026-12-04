"""Execute a fixed synthetic mixed-media intake and retry scenario locally."""

from dataclasses import replace
from hashlib import sha256
import json

from document_intake.contracts import Source
from document_intake.engine import DocumentExtractor
from editorial_intelligence import Evidence, Finding, Proposal, plan_editorial
from grounded_drafts.contracts import (
    DraftKind, DraftRequest, EvidenceItem, EvidenceKind, EvidenceRef, SectionRole,
)
from grounded_drafts.lesson import LessonKind, ProposedClaim, compose_lesson
from private_draft_handoff import HandoffRequest, UnitDesignation, handoff_private_draft
from knowledge_classifier import KnowledgeClassifier, load_taxonomy
from media_intelligence.contracts import MediaInfo, SourceRevision, Stream, TimeSpan, TranscriptSegment
from private_library.contracts import DiscoverySnapshot, Observation, Rights, SourceIdentity
from private_library.document_bridge import project_document
from private_library.multimodal_bridge import project_image, project_transcript
from private_library.relationship_contracts import Ref
from private_library.taxonomy_proposals import TaxonomyProposal, propose_taxonomy
from private_operations.intake import (
    PROVIDER, SCOPE, Policy, RetryableSyntheticRead, SyntheticOperationsRegistry, run_synthetic_tick,
)
from visual_intelligence.contracts import (
    ImageMetadata, OCRResult, OCRWord, Region, VisualAnalysis, VisualKind, VisualSource,
)


NETWORK = (
    b"Routing and switching relies on packet forwarding and a consistent view of the routing table. "
    b"Review switch port traffic, link status, and the network topology before adjusting forwarding policy. "
    b"Collect observations from the test network and compare the expected forwarding behavior. "
    b"Set the verification interval to 30 seconds."
)
DOCUMENTS = {
    "synthetic-network": ("D01", "network.txt", "text/plain", NETWORK),
    "synthetic-systems": ("D02", "systems.md", "text/markdown",
                          b"# Backup and disaster recovery\n\nTest recovery time from consistent system backups."),
    "synthetic-security": ("D03", "security.txt", "text/plain",
                           b"Endpoint security requires patch verification, access review and detection of suspicious activity."),
    "synthetic-cloud": ("D04", "cloud.txt", "text/plain",
                        b"Cloud computing fundamentals include service models and shared responsibility."),
    "synthetic-endpoint": ("D05", "devices.csv", "text/csv",
                           b"device,configuration\nunit-a,Microsoft Intune enrollment\n"),
    "synthetic-automation": ("D06", "automation.json", "application/json",
                             b'{"topic":"Data automation","process":"Validate records before automation"}'),
    "synthetic-operations": ("D07", "operations.md", "text/markdown",
                             b"# Infrastructure monitoring\n\nReview service health and alert thresholds."),
    "synthetic-project": ("D08", "project.txt", "text/plain",
                          b"Project retrospective captures lessons learned from a synthetic prototype deployment."),
    "synthetic-copy": ("D01", "copy.txt", "text/plain", NETWORK),
    "synthetic-restricted": ("D03", "restricted.txt", "text/plain", b"Restricted synthetic fixture."),
}


def run_multimodal_demo(path, *, editor_database=None):
    documents = tuple(
        Observation(SourceIdentity(PROVIDER, label), "1", mime, exact_sha256=sha256(body).hexdigest())
        for label, (_, _, mime, body) in DOCUMENTS.items()
    )
    observations = documents + (
        Observation(SourceIdentity(PROVIDER, "synthetic-diagram"), "1", "image/png"),
        Observation(SourceIdentity(PROVIDER, "synthetic-recording"), "1", "video/mp4"),
    )
    now = 1
    failed_once = False

    def rendition(lease):
        nonlocal failed_once
        if lease.identity.file_id == "synthetic-restricted":
            raise AssertionError("restricted fixture must not be read")
        if lease.identity.file_id in DOCUMENTS:
            _, filename, _, payload = DOCUMENTS[lease.identity.file_id]
            if lease.revision == "2":
                payload = payload.replace(b"30 seconds", b"60 seconds")
            source = Source(PROVIDER, lease.identity.file_id, lease.revision)
            return project_document(lease, DocumentExtractor().extract(source, payload, filename=filename))
        if lease.identity.file_id == "synthetic-diagram":
            return project_image(lease, VisualAnalysis(
                VisualSource(PROVIDER, lease.identity.file_id, lease.revision), VisualKind.NETWORK_DIAGRAM,
                ImageMetadata("PNG", 320, 120, "RGB", 50, False, None),
                sha256(b"synthetic-diagram-fixture").hexdigest(), 0, (),
                OCRResult("detected", (OCRWord("Isolated intake queue", Region(10, 15, 80, 15), 90, (1, 1, 1)),)),
                (), True, "fixture-v1",
            ))
        if not failed_once:
            failed_once = True
            raise RetryableSyntheticRead("simulated transient failure")
        source = SourceRevision(lease.source_id, lease.revision)
        asset = MediaInfo(source, "mp4", 4000, (Stream(1, "audio", "aac"),),
                          sha256(b"synthetic-recording-fixture").hexdigest())
        return project_transcript(lease, asset, (
            TranscriptSegment(source, 1, TimeSpan(200, 2100), "Retry transient failures with bounded backoff.", .88),
        ))

    policy = Policy(cadence_seconds=1, retry_base_seconds=2)
    with SyntheticOperationsRegistry(path, supported_mime_types={item.mime_type for item in observations},
                                     clock=lambda: now) as registry:
        initial = registry.reconcile(DiscoverySnapshot(SCOPE, now, True, observations))
        by_name = dict(zip((item.identity.file_id for item in observations), initial, strict=True))
        for name, record in by_name.items():
            if name != "synthetic-restricted":
                registry.set_rights(record.source_id, record.revision, Rights("owned", "internal", True, "denied"))
        reports = []
        for now in (2, 3, 4):
            snapshot = DiscoverySnapshot(SCOPE, now, True, observations)
            report = run_synthetic_tick(registry, snapshot, rendition, policy=policy)
            if report.status != "ran":
                raise RuntimeError("synthetic_intake_not_run")
            reports.append(json.loads(report.to_json()))
        network = by_name["synthetic-network"]
        duplicate = by_name["synthetic-copy"]
        before = Ref("revision", network.source_id, "1")
        exact = registry.assess_pair(before, Ref("revision", duplicate.source_id, "1"))
        changed = replace(observations[0], revision="2", exact_sha256=sha256(
            NETWORK.replace(b"30 seconds", b"60 seconds")
        ).hexdigest())
        updated = (changed, *observations[1:])
        now = 5
        reports.append(json.loads(run_synthetic_tick(
            registry, DiscoverySnapshot(SCOPE, now, True, updated), rendition, policy=policy
        ).to_json()))
        registry.set_rights(network.source_id, "2", Rights("owned", "internal", True, "denied"))
        now = 6
        reports.append(json.loads(run_synthetic_tick(
            registry, DiscoverySnapshot(SCOPE, now, True, updated), rendition, policy=policy
        ).to_json()))
        conflict = registry.assess_pair(before, Ref("revision", network.source_id, "2"))
        draft_id = None
        lesson_preview = None
        taxonomy_id = None
        if editor_database is not None:
            state = registry.get_revision(network.source_id, "2")
            rendition_unit, = registry.read_units(network.source_id, "2")

            class EmptyPublicIndex:
                def find(self, article_id):
                    return None

            ref = EvidenceRef(network.source_id, "2", rendition_unit.unit.key, rendition_unit.unit.location)
            evidence = Evidence(ref.source_id, ref.revision, ref.unit_key, ref.locator, True, state.rights)
            plan, = plan_editorial((Proposal("synthetic-network-acceptance", Finding.NEW, (evidence,)),),
                                   EmptyPublicIndex())
            request = HandoffRequest(
                plan, "Sample routing validation", DraftKind.ARTICLE,
                (UnitDesignation(ref, EvidenceKind.REFERENCE, SectionRole.CONTEXT),), True,
            )
            imported = handoff_private_draft(registry, editor_database, request)
            if imported.status not in {"staged", "reused"}:
                raise RuntimeError("synthetic_draft_not_staged")
            draft_id = imported.draft_id
            taxonomy_id = propose_taxonomy(registry, TaxonomyProposal(
                "D01", "Forwarding verification labs",
                "Review whether repeatable lab verification deserves a dedicated learning subcategory.",
                Ref("unit", ref.source_id, ref.revision, ref.unit_key), "D01-routing-and-switching",
            ))
            lesson_evidence = EvidenceItem(ref, rendition_unit.unit.text, EvidenceKind.REFERENCE,
                                           SectionRole.CONTEXT, state.rights, "usable", True, True)

            class FixtureProposer:
                def propose(self, excerpts, kind):
                    return (ProposedClaim("Use the routing table to guide checks of packet forwarding.", (0,)),)

            class FixtureVerifier:
                def verify(self, claim_text, excerpts, kind):
                    return (claim_text == "Use the routing table to guide checks of packet forwarding."
                            and excerpts == (NETWORK.replace(b"30 seconds", b"60 seconds").decode("ascii"),))

            lesson = compose_lesson(
                DraftRequest("synthetic-routing-lesson", "Sample routing explanation", DraftKind.ARTICLE,
                             (lesson_evidence,), (ref,), approved_plan=True),
                LessonKind.EXPLANATION, provider=FixtureProposer(), verifier=FixtureVerifier(),
            )
            if lesson is None:
                raise RuntimeError("synthetic_lesson_not_verified")
            lesson_preview = {
                "title": lesson.title, "claim": lesson.claims[0][0], "exercise": lesson.exercise,
                "evidence_revision": ref.revision,
            }

        classifier = KnowledgeClassifier(load_taxonomy())
        classification = {"classified": 0, "ambiguous": 0, "unclassified": 0, "held_evidence": 0}
        for name, record in by_name.items():
            if name == "synthetic-restricted":
                continue
            active_revision = "2" if name == "synthetic-network" else record.revision
            for stored in registry.read_units(record.source_id, active_revision):
                if stored.unit.quality != "usable":
                    classification["held_evidence"] += 1
                    continue
                result = classifier.classify({"unit_id": stored.unit.key, "content": stored.unit.text})
                classification[result.status] += 1
    return {
        "runs": reports, "classification": classification,
        "dimensions_in_fixture": len({row[0] for row in DOCUMENTS.values()}),
        "duplicate_verified": exact.disposition == "identical_source",
        "conflict_candidate": conflict.disposition == "conflict_candidate",
        "demo_draft_id": draft_id,
        "lesson_preview": lesson_preview,
        "taxonomy_proposal_id": taxonomy_id,
        "relationship_ids": conflict.relationship_ids,
    }
