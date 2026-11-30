from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import unittest
from unittest.mock import patch

from context_diagnostics import print_context_diagnostics
from document_extractor import extract_google_doc
from knowledge_classifier import KnowledgeClassifier, load_taxonomy
from knowledge_consolidator import consolidate_knowledge
from knowledge_segmenter import audit_word_counts, segment_knowledge
from knowledge_topics import compare_topic_classification, print_topic_comparison
from test_pipeline import paragraph, tab


def heading(text, level):
    return paragraph(text, f"HEADING_{level}")


def extract(document_id, *tabs):
    fixture = {"title": "Synthetic confidential source", "tabs": tabs}
    with patch("document_extractor.read_json", return_value=fixture):
        return extract_google_doc("synthetic-token", document_id)


def evaluate(test, documents):
    paths = {}
    segments = segment_knowledge(documents, topic_paths=paths)
    test.assertEqual(segments, segment_knowledge(documents))
    audit_word_counts(documents, segments)
    units = consolidate_knowledge(segments)
    prior = deepcopy(units)
    classifier = KnowledgeClassifier(load_taxonomy())
    baseline = [classifier.classify(unit) for unit in units]
    results, counts = compare_topic_classification(classifier, units, paths, baseline)
    test.assertEqual(units, prior)
    return classifier, segments, units, paths, baseline, results, counts


TECHNICAL_CASES = (
    ("Connector Registration", "Configure Xerox Workplace Cloud connector registration and monitor the indicator.",
     "Inspect connector registration and record the indicator.", "D04-xerox-workplace-cloud"),
    ("Script Execution", "The Python script documents interpreter startup and packaging checks.",
     "Check interpreter startup and confirm packaging.", "D06-python"),
    ("Approval Schedule", "Update the project risk register during steering approval schedule reviews.",
     "Confirm the steering approval schedule with the owner.", "D08-technology-project-management"),
    ("Trunk Port", "Record switchport mode trunk and confirm trunk port negotiation.",
     "Verify trunk port negotiation before the handoff.", "D01-vlans-and-network-design"),
    ("Lease Duration", "Set DHCP lease duration before the renewal deadline.",
     "Confirm lease duration and renewal deadline.", "D02-dns-and-dhcp"),
    ("Role Assignment", "Review role-based access control and stale role assignment exceptions.",
     "Check stale role assignment exceptions.", "D03-identity-and-access-management"),
    ("Enrollment Status", "Verify Microsoft Intune enrollment status and reporting indicator.",
     "Check enrollment status and reporting indicator.", "D05-microsoft-intune"),
    ("Battery Capacity", "Estimate UPS battery runtime and battery capacity using the measured reserve.",
     "Confirm battery capacity and measured reserve.", "D07-ups-and-power-distribution"),
)


class TopicTests(unittest.TestCase):
    def test_hierarchical_corpus_reports_precision_coverage_and_abstention(self):
        tabs = []
        expected = {}
        for index, (subject, anchor, fragment, label) in enumerate(TECHNICAL_CASES):
            scoped = [
                heading(subject + " Rollout", 1),
                heading(subject + " Pilot", 2),
                paragraph(anchor),
                heading("2.4 Verification", 3),
                paragraph(fragment),
            ]
            unrelated = [
                heading("Travel arrangements", 2),
                heading("Verification", 3),
                paragraph(f"Confirm hotel reservations and transport for team {index}."),
            ]
            tabs.append(tab(f"synthetic-tab-{index}", scoped + unrelated))
            expected[anchor] = expected[fragment] = label

        _, _, units, _, baseline, results, counts = evaluate(
            self, [extract("synthetic-document", *tabs)]
        )
        self.assertEqual(len(units), 24)
        self.assertEqual(counts["topic_context"], 8)
        self.assertEqual([result.rule_version for result in results], [3] * len(units))
        for unit, result in zip(units, results, strict=True):
            self.assertEqual(result.primary_category, expected.get(unit["content"]), unit["content"])
        for label, decisions in (("Unit-level", baseline), ("Topic-aware", results)):
            assigned = sum(item.status == "classified" for item in decisions)
            correct = sum(item.status == "classified" and item.primary_category == expected.get(unit["content"])
                          for unit, item in zip(units, decisions, strict=True))
            self.assertEqual(assigned, 8 if label == "Unit-level" else 16)
            self.assertEqual(correct, assigned)
            print(f"{label} hierarchy fixtures: precision {correct}/{assigned}, "
                  f"coverage {assigned}/{len(units)}, eligible recall {correct}/{len(expected)}, "
                  f"abstention {len(units) - assigned}/{len(units)}")

    def test_occurrence_fences_repeated_headings_tabs_and_documents(self):
        subject, anchor, fragment, _ = TECHNICAL_CASES[0]
        start = [heading(subject + " Rollout", 1), heading(subject + " Pilot", 2)]
        target = [heading("Verification", 3), paragraph(fragment)]
        tab_one = tab("tab-one", start + [paragraph(anchor)] + start + target)
        tab_two = tab("tab-two", start + target)
        tab_two["tabProperties"]["title"] = tab_one["tabProperties"]["title"]
        documents = [extract("source-a", tab_one, tab_two), extract("source-b", tab_two)]
        _, _, units, _, _, results, counts = evaluate(self, documents)
        self.assertEqual(len(units), 4)
        self.assertEqual([result.status for result in results], ["classified"] + ["unclassified"] * 3)
        self.assertEqual(counts["no_verified_topic_anchor"], 3)

    def test_named_sibling_is_a_boundary_even_when_body_words_repeat(self):
        subject, anchor, fragment, _ = TECHNICAL_CASES[0]
        blocks = [
            heading(subject + " Rollout", 1), heading(subject + " Pilot", 2), paragraph(anchor),
            heading("Independent procurement research", 2), heading("Verification", 3),
            paragraph(fragment),
        ]
        _, _, _, _, _, results, counts = evaluate(self, [extract("source", tab("tab", blocks))])
        self.assertEqual([result.status for result in results], ["classified", "unclassified"])
        self.assertEqual(counts["no_verified_topic_anchor"], 1)

    def test_local_overlap_and_visual_fragment_stay_unclassified(self):
        subject, anchor, _, _ = TECHNICAL_CASES[0]
        for fragment, reason in (
            ("Book a hotel room before departure.", "insufficient_local_overlap"),
            ("Connector registration aside, book lodging and prepare transport arrangements.",
             "insufficient_local_overlap"),
            ("See screenshot for connector registration indicator.", "insufficient_fragment_text"),
        ):
            with self.subTest(reason=reason):
                blocks = [heading(subject + " Rollout", 1), heading(subject + " Pilot", 2), paragraph(anchor),
                          heading("Verification", 3), paragraph(fragment)]
                _, _, _, _, _, results, counts = evaluate(self, [extract("source", tab("tab", blocks))])
                self.assertEqual(results[-1].status, "unclassified")
                self.assertEqual(counts[reason], 1)

    def test_topic_conflicts_and_no_chaining(self):
        subject, anchor, fragment, _ = TECHNICAL_CASES[0]
        blocks = [heading(subject + " Rollout", 1), heading(subject + " Pilot", 2), paragraph(anchor),
                  heading("Verification", 3), paragraph(fragment),
                  heading(subject + " Followup", 2), heading("Notes", 3), paragraph(fragment)]
        _, _, _, _, _, results, counts = evaluate(self, [extract("source", tab("tab", blocks))])
        self.assertEqual([result.status for result in results], ["classified", "classified", "unclassified"])
        self.assertEqual(counts["no_adjacent_topic_anchor"], 1)

        blocks += [heading("Configuration", 3), paragraph("Check the DHCP lease duration.")]
        _, _, _, _, baseline, results, counts = evaluate(self, [extract("source", tab("tab", blocks))])
        self.assertGreater(counts["topic_conflict"], 0)
        self.assertEqual([item.status for item in baseline], [item.status for item in results])

    def test_reporting_does_not_include_private_identifiers_labels_or_fragments(self):
        figure = {"paragraph": {"elements": [{"inlineObjectElement": {"inlineObjectId": "private-image"}}]}}
        child = tab("private-tab", [paragraph("private paragraph"), heading("Private Operations Title", 2), figure])
        documents = [extract("private-id", tab("outer", [paragraph("plain prose")], [child]))]
        classifier, segments, units, paths, baseline, results, counts = evaluate(self, documents)
        output = StringIO()
        with redirect_stdout(output):
            print_context_diagnostics(classifier, documents, segments, units, paths, baseline)
            print_topic_comparison(baseline, results, counts)
        text = output.getvalue()
        self.assertIn("Extraction nested_tabs: 1", text)
        self.assertIn("Extraction inline_only_paragraphs: 1", text)
        self.assertIn("Extraction structural_heading_level_gaps: 1", text)
        self.assertIn("Classification no_evidence units: 2", text)
        for private in ("private-id", "private-tab", "private paragraph", "Private Operations Title", "private-image"):
            self.assertNotIn(private, text)


if __name__ == "__main__":
    unittest.main()
