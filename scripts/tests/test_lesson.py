from dataclasses import replace
import unittest

from grounded_drafts.contracts import DraftKind, DraftRequest, EvidenceItem, EvidenceKind, EvidenceRef, SectionRole
from grounded_drafts.lesson import LessonKind, OfflineSentenceVerifier, ProposedClaim, compose_lesson
from private_library.contracts import Page, Rights


class LessonTests(unittest.TestCase):
    def setUp(self):
        self.ref = EvidenceRef("synthetic-reference-id", "5", "unit", Page(2))
        self.excerpt = "A queue holds pending tasks."
        evidence = EvidenceItem(self.ref, self.excerpt, EvidenceKind.LEARNING, SectionRole.CONTEXT,
                                Rights("owned", "internal", True, "denied"), "usable", True, True)
        self.request = DraftRequest("fixture", "Queue basics", DraftKind.ARTICLE, (evidence,), (self.ref,),
                                    approved_plan=True)

    def test_new_teaching_text_requires_independent_support_and_keeps_revision(self):
        class Proposer:
            def propose(self, excerpts, kind):
                assert excerpts == ("A queue holds pending tasks.",)
                return (ProposedClaim("Pending tasks can wait in a queue.", (0,)),)

        class ReviewedFixture:
            def verify(self, text, evidence, kind):
                return (text, evidence) == ("Pending tasks can wait in a queue.", ("A queue holds pending tasks.",))

        for kind in (LessonKind.EXPLANATION, LessonKind.RESEARCH, LessonKind.RETROSPECTIVE, LessonKind.SERIES, LessonKind.TROUBLESHOOTING):
            lesson = compose_lesson(self.request, kind, provider=Proposer(), verifier=ReviewedFixture())
            self.assertTrue(lesson.review_required)
            self.assertEqual(lesson.claims[0][1], (self.ref,))
            self.assertNotEqual(lesson.claims[0][0], self.excerpt)
            self.assertNotIn("synthetic-reference-id", repr(lesson))
        self.assertIsNone(compose_lesson(self.request, LessonKind.CASE_STUDY,
                                         provider=Proposer(), verifier=ReviewedFixture()))

    def test_fabrication_sensitive_text_and_unreviewed_evidence_hold(self):
        class Proposer:
            def __init__(self, text):
                self.text = text

            def propose(self, excerpts, kind):
                return (ProposedClaim(self.text, (0,)),)

        class Reject:
            def verify(self, *args):
                return False

        self.assertIsNone(compose_lesson(self.request, LessonKind.RESEARCH,
                                         provider=Proposer("Queues guarantee instant execution."), verifier=Reject()))
        denied = replace(self.request, evidence=(replace(self.request.evidence[0], approved_for_drafting=False),))
        self.assertIsNone(compose_lesson(denied, LessonKind.TUTORIAL, provider=Proposer(self.excerpt), verifier=Reject()))
        self.assertIsNone(compose_lesson(self.request, LessonKind.EXPLANATION,
                                         provider=Proposer("Contact alice@example.org."), verifier=Reject()))

    def test_offline_verifier_accepts_full_support_and_holds_changes(self):
        verify = OfflineSentenceVerifier().verify
        kind = LessonKind.RESEARCH
        evidence = ("A queue holds pending tasks. The test included 12 tasks.",)
        self.assertTrue(verify("The test included 12 tasks.", evidence, kind))
        for claim in ("The test included 13 tasks.", "The test did not include 12 tasks.",
                      "included 12 tasks.", "A queue holds pending tasks. The test included 13 tasks."):
            self.assertFalse(verify(claim, evidence, kind))
        self.assertFalse(verify("The test included 12 tasks.",
                                evidence + ("The test included 13 tasks.",), kind))
        self.assertFalse(verify("The test included 12 tasks.", (), kind))

    def test_independent_technical_claim_matrix(self):
        verify = OfflineSentenceVerifier().verify
        cases = (
            (True, "IPv4 addresses are 32 bits long.",
             ("IPv4 addresses are 32 bits long. IPv6 addresses are 128 bits long.",)),
            (False, "IPv4 addresses are 128 bits long.",
             ("IPv4 addresses are 32 bits long. IPv6 addresses are 128 bits long.",)),
            (False, "Normal fallback starts after approx.",
             ("Normal fallback starts after approx. 10 seconds.",)),
            (False, "The service supports all standard profiles.",
             ("The isolated test supported two standard profiles.",)),
            (True, "The isolated test supported two standard profiles.",
             ("The isolated test supported two standard profiles.",)),
            (False, "The measured delay was 5 ms.",
             ("The measured delay was 5 ms.", "The measured delay was 5 seconds.")),
            (False, "The snapshot is not encrypted.", ("The snapshot is encrypted.",)),
            (False, "A queue retains pending jobs.", ("A queue holds pending jobs.",)),
            (True, "IPv6 addresses are 128 bits long.",
             ("IPv4 addresses are 32 bits long. IPv6 addresses are 128 bits long.",)),
        )
        for expected, claim, evidence in cases:
            with self.subTest(claim=claim):
                self.assertEqual(verify(claim, evidence, LessonKind.EXPLANATION), expected)
