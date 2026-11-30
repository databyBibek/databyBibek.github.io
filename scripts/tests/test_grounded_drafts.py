"""Synthetic-only Phase E tests. No contents, IDs or locators are external."""

from dataclasses import replace
import unittest

from grounded_drafts.contracts import (
    ConceptTheme, DraftKind, DraftRequest, EvidenceItem, EvidenceKind, EvidenceRef,
    SectionRole, SectionSelection, VisualIntent,
)
from grounded_drafts.engine import MAX_CLAIMS, draft_article
from private_library.contracts import DocumentSection, Page, Rights, SheetRange, TimeRange
from visual_intelligence.contracts import Representation, VisualRights


RIGHTS = Rights("owned", "internal", True, "denied")


class Selector:
    version = "synthetic-selector-v1"

    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def select(self, request):
        self.calls.append(request)
        return self.outcome


def item(key="note", role=SectionRole.CONTEXT, kind=EvidenceKind.REFERENCE, locator=None):
    return EvidenceItem(
        EvidenceRef("synthetic-source-marker", "synthetic-revision-marker", key, locator or Page(3)),
        f"Synthetic evidence excerpt for {key}.",
        kind, role, RIGHTS, "usable", True, True,
    )


def request(*evidence, kind=DraftKind.ARTICLE, required=(), visual=None):
    return DraftRequest("synthetic-plan-marker", "Synthetic title marker", kind,
                        evidence, required, visual, True)


class GroundedDraftTests(unittest.TestCase):
    def test_extracts_exact_claims_and_keeps_all_typed_provenance(self):
        evidence = (
            item("lesson", SectionRole.CONTEXT, EvidenceKind.LEARNING, DocumentSection(2, 4)),
            item("timing", SectionRole.OBSERVATION, EvidenceKind.EXPERIMENT, TimeRange(20, 90)),
            item("worksheet", SectionRole.PROCEDURE, EvidenceKind.REFERENCE, SheetRange("Sheet", "A2:C4")),
        )
        result = draft_article(request(*evidence, kind=DraftKind.TUTORIAL))
        self.assertEqual(result.status, "drafted")
        self.assertEqual(result.draft.status, "private_review")
        self.assertTrue(result.draft.independent_review_required)
        claims = {claim.reference: claim for section in result.draft.sections for claim in section.claims}
        self.assertEqual(set(claims), {row.reference for row in evidence})
        for row in evidence:
            self.assertEqual(claims[row.reference].text, row.text)
            self.assertEqual(claims[row.reference].evidence_kind, row.evidence_kind)
        self.assertNotIn("evidence excerpt", repr(result.draft))
        self.assertNotIn("Synthetic title marker", repr(result.draft))

    def test_denied_uncertain_conflicting_and_out_of_scope_evidence_hold_before_provider(self):
        fixture = item()
        provider = Selector((SectionSelection(SectionRole.CONTEXT, (0,)),))
        for unsafe in (
            replace(fixture, rights=Rights("owned", "restricted", True, "authorized")),
            replace(fixture, rights=Rights("owned", "internal", False, "authorized")),
            replace(fixture, rights=Rights("unknown", "internal", True, "unknown")),
            replace(fixture, approved_for_drafting=False),
            replace(fixture, synthetic=False),
            replace(fixture, quality="uncertain"),
            replace(fixture, quality="conflicting"),
            replace(fixture, reference=replace(fixture.reference, locator=Page(0))),
        ):
            with self.subTest(unsafe=unsafe):
                result = draft_article(request(fixture, unsafe), provider=provider)
                self.assertEqual(result.reasons, ("evidence_requires_review",))
                self.assertIsNone(result.draft)
        self.assertEqual(provider.calls, [])

    def test_provider_input_has_ephemeral_keys_and_no_provenance_or_title(self):
        fixture = item()
        provider = Selector((SectionSelection(SectionRole.CONTEXT, (0,)),))
        result = draft_article(request(fixture, required=(fixture.reference,)), provider=provider)
        self.assertEqual(result.status, "drafted")
        seen, = provider.calls
        self.assertEqual(seen.required_keys, (0,))
        self.assertEqual(seen.candidates[0].excerpt, fixture.text)
        for name in ("source_id", "locator", "reference", "title", "plan_id"):
            self.assertFalse(hasattr(seen, name))
            self.assertFalse(hasattr(seen.candidates[0], name))
        self.assertNotIn(fixture.text, repr(seen.candidates[0]))

    def test_provider_cannot_insert_prose_mislabel_sections_or_omit_required_evidence(self):
        first, second = item("first"), item("second")
        req = request(first, second, required=(second.reference,))
        for choice, reason in (
            ("invented prose", "invalid_provider_selection"),
            ((SectionSelection(SectionRole.CONTEXT, (42,)),), "invalid_provider_selection"),
            ((SectionSelection(SectionRole.CONTEXT, ("invented prose",)),), "invalid_provider_selection"),
            ((SectionSelection(SectionRole.PROCEDURE, (1,)),), "invalid_provider_selection"),
            ((SectionSelection(SectionRole.CONTEXT, (1, 1)),), "invalid_provider_selection"),
            ((SectionSelection(SectionRole.CONTEXT, (True,)),), "invalid_provider_selection"),
            ((SectionSelection(SectionRole.CONTEXT, (0,)), SectionSelection(SectionRole.CONTEXT, (1,))),
             "invalid_provider_selection"),
            ((SectionSelection(SectionRole.CONTEXT, (0,)),), "missing_required_evidence"),
        ):
            with self.subTest(choice=choice):
                result = draft_article(req, provider=Selector(choice))
                self.assertEqual(result.reasons, (reason,))
                self.assertIsNone(result.draft)

    def test_provider_errors_omit_exception_content(self):
        class Broken:
            version = "synthetic-broken-v1"

            def select(self, request):
                raise RuntimeError(request.candidates[0].excerpt)

        fixture = item()
        result = draft_article(request(fixture), provider=Broken())
        self.assertEqual(result.reasons, ("provider_failed",))
        self.assertNotIn(fixture.text, repr(result))

    def test_draft_bounds_prioritize_required_over_optional(self):
        evidence = tuple(item(str(index)) for index in range(MAX_CLAIMS + 2))
        result = draft_article(request(*evidence, required=(evidence[-1].reference,)))
        self.assertEqual(result.status, "drafted")
        claims = result.draft.sections[0].claims
        self.assertEqual(len(claims), MAX_CLAIMS)
        self.assertEqual(claims[-1].reference, evidence[-1].reference)
        result = draft_article(request(*evidence, required=tuple(x.reference for x in evidence)))
        self.assertEqual(result.reasons, ("missing_required_evidence",))

    def test_draft_kind_keeps_proposed_work_distinct_from_completed_experience(self):
        proposal = item("proposal", SectionRole.OBSERVATION, EvidenceKind.PROPOSED)
        completed = item("completed", SectionRole.OBSERVATION, EvidenceKind.DOCUMENTED_EXPERIENCE)
        self.assertEqual(draft_article(request(proposal, kind=DraftKind.CASE_STUDY)).reasons,
                         ("missing_documented_experience",))
        self.assertEqual(draft_article(request(proposal, kind=DraftKind.TUTORIAL)).reasons,
                         ("missing_procedure_evidence",))
        result = draft_article(request(proposal, completed, kind=DraftKind.CASE_STUDY))
        self.assertEqual([claim.evidence_kind for claim in result.draft.sections[0].claims],
                         [EvidenceKind.PROPOSED, EvidenceKind.DOCUMENTED_EXPERIENCE])

    def test_conceptual_visual_is_opt_in_uses_reviewed_references_and_leaks_no_source_text(self):
        fixture = item()
        authorized = VisualIntent(ConceptTheme.FICTIONAL_NETWORK, (fixture.reference,),
                                  VisualRights(True, True, True))
        result = draft_article(request(fixture, visual=authorized))
        self.assertEqual(result.status, "drafted")
        visual = result.draft.visual
        self.assertEqual(visual.representation, Representation.CONCEPTUAL)
        self.assertTrue(visual.independent_review_required)
        self.assertEqual(visual.references, (fixture.reference,))
        visible = " ".join((visual.description, visual.caption, visual.alt_text, repr(visual)))
        for marker in (fixture.reference.source_id, fixture.reference.revision, fixture.text):
            self.assertNotIn(marker, visible)
        denied = replace(authorized, rights=VisualRights(True, True, False))
        unattached = replace(authorized, references=(item("other").reference,))
        for intent in (denied, unattached):
            self.assertEqual(draft_article(request(fixture, visual=intent)).reasons,
                             ("visual_requires_review",))

    def test_identity_cannot_refer_to_two_different_locators(self):
        first, second = item(locator=Page(1)), item(locator=Page(2))
        result = draft_article(request(first, second))
        self.assertEqual(result.reasons, ("ambiguous_evidence_identity",))
        result = draft_article(request(first, required=(second.reference,)))
        self.assertEqual(result.reasons, ("missing_required_evidence",))
        result = draft_article(replace(request(first), approved_plan=False))
        self.assertEqual(result.reasons, ("plan_requires_review",))
