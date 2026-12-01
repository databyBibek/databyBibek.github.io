import unittest

from editorial_intelligence import (
    Action, Article, Evidence, Finding, Proposal, plan_editorial,
)


from private_library.contracts import Page, Rights


class Index:
    def find(self, article_id):
        return Article("a", "/blog/synthetic/", "series") if article_id == "a" else None


class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.evidence = (Evidence("source", "revision", "unit", Page(1), True, Rights("owned", "internal", True)),)

    def test_revisions_series_and_unknown_targets(self):
        plans = plan_editorial((
            Proposal("revision", Finding.CORRECTION, self.evidence, "a"),
            Proposal("series", Finding.COMPLEMENT, self.evidence, "a"),
            Proposal("stale", Finding.CORRECTION, self.evidence, "removed"),
        ), Index())
        self.assertEqual([plan.action for plan in plans], [Action.REVISE, Action.EXTEND_SERIES, Action.HOLD])
        self.assertEqual(plans[0].article.canonical_url, "/blog/synthetic/")
        self.assertEqual(plans[0].evidence, self.evidence)

    def test_unclassified_novelty_and_reviewed_duplicate(self):
        plans = plan_editorial((
            Proposal("dup", Finding.DUPLICATE, self.evidence),
            Proposal("new", Finding.NEW, self.evidence, prerequisites=("dup",)),
        ), Index())
        self.assertEqual([plan.action for plan in plans], [Action.SKIP, Action.CREATE])
        self.assertIsNone(plans[1].category_id)

    def test_holds_dependencies_and_unauthorized_evidence(self):
        denied = (Evidence("source", "revision", "unit", Page(1), True, Rights()),)
        plans = plan_editorial((
            Proposal("blocked", Finding.NEW, self.evidence, prerequisites=("denied",)),
            Proposal("denied", Finding.NEW, denied),
            Proposal("cyclic", Finding.NEW, self.evidence, prerequisites=("cyclic",)),
            Proposal("missing", Finding.NEW, self.evidence, prerequisites=("unknown",)),
        ), Index())
        self.assertTrue(all(plan.action == Action.HOLD and not plan.evidence for plan in plans))

    def test_duplicate_proposal_ids_rejected(self):
        proposal = Proposal("same", Finding.NEW, self.evidence)
        with self.assertRaises(ValueError):
            plan_editorial((proposal, proposal), Index())

    def test_novelty_is_a_review_hint_from_authorized_comparisons(self):
        from editorial_intelligence.novelty import Rendition, assess_novelty

        text = "A background queue records pending inventory tasks before workers obtain exclusive leases for bounded processing of each item."
        candidate = Rendition(self.evidence[0], text)
        conflict = Rendition(self.evidence[0], text.replace("before", "never before"))
        denied = Rendition(Evidence("s", "r", "u", Page(1), False, Rights()), text)
        self.assertEqual(assess_novelty(candidate, (candidate,)), "near_duplicate_candidate")
        self.assertEqual(assess_novelty(candidate, (candidate, denied)), "catalog_review_required")
        self.assertEqual(assess_novelty(candidate, ()), "catalog_review_required")
        self.assertEqual(assess_novelty(candidate, (conflict, candidate)), "conflict_candidate")
