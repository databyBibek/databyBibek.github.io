from dataclasses import replace
import unittest

from editorial_intelligence import Action, Article, Evidence, Finding, Proposal, plan_editorial
from grounded_drafts.contracts import DraftKind, DraftRequest, EvidenceItem, EvidenceKind, EvidenceRef, SectionRole
from grounded_drafts.engine import draft_article
from private_library.contracts import Page, Rights
from publication_rehearsal import ReleaseRejected, rehearse
from release_validation.gate import Claim
from release_validation.gate import Evidence as ReleaseEvidence
from release_validation.gate import ReleaseApproval, ReleaseCandidate, digest_candidate


class Index:
    def find(self, article_id):
        return Article(article_id, "/blog/queue-basics/")


class HandoffTests(unittest.TestCase):
    def test_private_evidence_never_implies_publication_authority(self):
        locator = Page(2)
        rights = Rights("owned", "internal", True, "denied")
        evidence = Evidence("fixture-source", "fixture-v1", "fixture-unit", locator, True, rights)
        proposal = Proposal("reviewed-correction", Finding.CORRECTION, (evidence,), "queue-basics")
        plan, = plan_editorial((proposal,), Index())
        self.assertEqual(plan.action, Action.REVISE)
        reference = EvidenceRef(evidence.source_id, evidence.revision_id, evidence.unit_id, evidence.locator)
        request = DraftRequest(
            plan.proposal_id, "Queue basics", DraftKind.ARTICLE,
            (EvidenceItem(reference, "A queue holds pending jobs.", EvidenceKind.REFERENCE,
                          SectionRole.CONTEXT, rights, "usable", True, True),),
            required_refs=(reference,), approved_plan=True,
        )
        draft = draft_article(request)
        self.assertEqual(draft.status, "drafted", draft.reasons)
        grounded = draft.draft.sections[0].claims[0]
        self.assertEqual(grounded.reference, reference)
        claim = Claim(grounded.text, ("review-excerpt",))
        release_evidence = ReleaseEvidence("review-excerpt", grounded.text,
                                           "https://example.org/queues", False, True)
        candidate = ReleaseCandidate("reviewed-correction", draft.draft.title, grounded.text,
                                     plan.article.canonical_url, (claim,), (release_evidence,))
        approval = ReleaseApproval(digest_candidate(candidate), "fixture-reviewer", True)
        with self.assertRaisesRegex(ReleaseRejected, "release_validation_failed"):
            rehearse((), plan.article.article_id, candidate, approval, expected_revision=None)

        # An independent fixture represents a separately reviewed public reference.
        cleared = replace(candidate, evidence=(replace(release_evidence, rights_authorized=True),))
        with self.assertRaisesRegex(ReleaseRejected, "release_validation_failed"):
            rehearse((), plan.article.article_id, cleared, approval, expected_revision=None)
        renewed = replace(approval, candidate_digest=digest_candidate(cleared))
        staged, = rehearse((), plan.article.article_id, cleared, renewed, expected_revision=None)
        self.assertEqual(staged.canonical_path, "/blog/queue-basics/")
        self.assertNotIn("fixture-source", repr(staged))
        self.assertNotIn("fixture-reviewer", repr(staged))
