"""Synthetic notes representative of short and unstructured knowledge units."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import unittest

from knowledge_classifier import KnowledgeClassifier, load_taxonomy, print_summary
from knowledge_consolidator import consolidate_knowledge
from knowledge_segmenter import segment_knowledge


BODY_CASES = (
    ("The switch has switchport mode trunk enabled. The native VLAN is documented separately.",
     "D01-vlans-and-network-design"),
    ("CIDR notation is preferred for recording the IPv6 prefix.", "D01-ip-addressing-and-subnetting"),
    ("Increase DHCP lease time for stable endpoints.", "D02-dns-and-dhcp"),
    ("Example health check: systemctl status example.service", "D02-linux-and-unix"),
    ("The inventory export maps role-based access control permissions to job functions.",
     "D03-identity-and-access-management"),
    ("An EDR telemetry gap was observed during the endpoint pilot.", "D03-endpoint-security"),
    ("The XWC connector checks for a valid registration before polling for jobs.",
     "D04-xerox-workplace-cloud"),
    ("Archive old mail flow rules before updating notification routing.", "D04-exchange-online"),
    ("Intune compliance reports show enrolled devices with pending checks.", "D05-microsoft-intune"),
    ("Assign the ABM device assignment before starting provisioning.", "D05-apple-business-manager"),
    ("Prefer an Ansible playbook over maintaining one-off host commands.", "D06-it-automation"),
    ("Record the API endpoint and expected HTTP response status for the integration.",
     "D06-api-integration"),
    ("A draft summary uses =ARRAYFORMULA(A2:A) with the supported Sheets ARRAYFORMULA syntax.",
     "D06-google-sheets"),
    ("The rack PDU has some free sockets. Confirm UPS battery runtime at the measured load.",
     "D07-ups-and-power-distribution"),
    ("The rack elevation shows where to leave expansion space.", "D07-rack-and-equipment-management"),
    ("Update the project risk register before circulating the steering pack.",
     "D08-technology-project-management"),
    ("The architecture decision record captures constraints and alternatives.",
     "D08-technical-documentation"),
    ("Review vendor evaluation scoring with procurement.", "D08-procurement-and-vendor-management"),
    ("The python was resting. The guest brought a spare cable.", None),
    ("The word pythonic was used informally. No tools were evaluated.", None),
    ("An ups delivery arrived. The baseball raid was just a team joke.", None),
    ("Complete this checklist and share a copy when convenient.", None),
    ("Compare an Ansible playbook with firewall policy maintenance.", "ambiguous"),
)


def note(*sections, title="", tabs=()):
    return {
        "unit_id": "private-synthetic-unit",
        "source_document_title": title,
        "tab_path": list(tabs),
        "sections": [{"heading_path": list(path), "content": body} for path, body in sections],
    }


def evaluation_cases():
    for body, expected in BODY_CASES:
        yield note(((), body)), expected
    yield note((("Xerox Workplace Cloud", "Verification"), "Recheck the registration indicator.")), (
        "D04-xerox-workplace-cloud"
    )
    yield note((("Network Refresh Project", "Notes"), "Confirm the next milestone with the owner.")), (
        "D08-network-modernization"
    )
    yield note((("Windows Server", "Unrelated travel planning"), "Book lodging before Friday.")), None
    yield note((("Windows Server", "Travel planning", "Notes"), "Confirm the hotel booking.")), None
    yield note((("Windows Server", "Notes"), "Record the Azure resource group.")), "D04-microsoft-azure"
    yield note(((), "Check local notes first."), title="Microsoft Azure", tabs=("Azure Resource Group",)), None
    yield note(((), "Python was used for the prototype."), tabs=("Working notes", "Python")), "D06-python"
    yield note(((), "Python was used for the prototype."), tabs=("Python", "Miscellaneous notes")), None
    yield note(
        (("Notes",), "Review the DHCP lease before moving the client."),
        (("Notes",), "Refresh the vendor evaluation for the purchase."),
    ), "ambiguous"
    yield note((("Windows Server",), "The Azure resource group contains the staging deployment.")), "ambiguous"
    yield note(
        (("Linux and Unix", "Verification"), "Record the output."),
        (("Independent note",), "Some unrelated travel details."),
    ), None


class ProductionPatternTests(unittest.TestCase):
    def setUp(self):
        self.engine = KnowledgeClassifier(load_taxonomy())

    def test_labeled_production_pattern_evaluation(self):
        cases = list(evaluation_cases())
        predicted = [self.engine.classify(unit) for unit, _ in cases]
        classifications = sum(result.status == "classified" for result in predicted)
        correct = sum(result.primary_category == label and result.status == "classified"
                      for result, (_, label) in zip(predicted, cases))
        eligible = sum(label not in (None, "ambiguous") for _, label in cases)
        for index, (result, (_, label)) in enumerate(zip(predicted, cases)):
            with self.subTest(case=index, expected=label):
                status = "unclassified" if label is None else "ambiguous" if label == "ambiguous" else "classified"
                self.assertEqual(result.status, status)
                self.assertEqual(result.primary_category, label if status == "classified" else None)
        print(f"\nProduction-pattern synthetic evaluation: precision {correct}/{classifications}, "
              f"coverage {classifications}/{len(cases)}, eligible recall {correct}/{eligible}, "
              f"abstention {len(cases) - classifications}/{len(cases)}")

    def test_confidence_and_context_do_not_mutate_or_cross_sections(self):
        example = note((("Linux and Unix", "Verification"), "Repeat the test tomorrow."))
        before = deepcopy(example)
        inherited = self.engine.classify(example)
        direct = self.engine.classify(note((("Linux and Unix",), "Check the Linux kernel release.")))
        unrelated = self.engine.classify(note(
            (("Linux and Unix", "Verification"), "Repeat the test tomorrow."),
            (("Overview",), "Update the Azure resource group."),
        ))
        self.assertEqual(inherited.reason, "inherited_heading")
        self.assertLess(inherited.confidence, direct.confidence)
        self.assertEqual(unrelated.primary_category, "D04-microsoft-azure")
        self.assertEqual(example, before)

    def test_context_is_bounded_in_length_and_does_not_skip_unknown_heading(self):
        for path, description in (
            (("Active Directory", "Overview"), "confirm " * 121),
            (("Active Directory", "Travel planning", "Overview"), "confirm the departure"),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.engine.classify(note((path, description))).status, "unclassified")

    def test_document_and_tab_corroborate_but_do_not_change_primary_or_margin(self):
        section = (("Linux and Unix",), "Inspect the Linux kernel version and journalctl output.")
        plain = self.engine.classify(note(section))
        with_title = self.engine.classify(note(section, title="Linux and Unix"))
        with_tab = self.engine.classify(note(section, tabs=("Operations", "Linux and Unix")))
        for result, source in ((with_title, "document_title"), (with_tab, "tab")):
            self.assertEqual(result.primary_category, plain.primary_category)
            self.assertEqual(result.candidates[0].score, plain.candidates[0].score)
            self.assertGreater(result.confidence, plain.confidence)
            self.assertIn(source, result.candidates[0].evidence)

    def test_direct_evidence_precedes_inheritance_and_conflicting_fragments_abstain(self):
        result = self.engine.classify(note(
            (("Windows Server", "Verification"), "Repeat the check."),
            (("Python",), "The python example is pending."),  # Direct evidence wins over inheritance.
        ))
        self.assertEqual(result.primary_category, "D06-python")
        result = self.engine.classify(note(
            (("Windows Server", "Verification"), "Repeat the check."),
            (("Linux and Unix", "Notes"), "Record the date."),
        ))
        self.assertEqual((result.status, result.reason), ("ambiguous", "mixed_sections"))

    def test_structurally_consolidated_siblings_keep_provenance_when_topics_conflict(self):
        document = {
            "document_id": "synthetic-document",
            "title": "Operations journal",
            "tabs": [{
                "tab_id": "synthetic-tab",
                "path": ["Operations journal"],
                "content": [
                    {"type": "heading", "style": "HEADING_1", "text": "Weekly notes"},
                    {"type": "heading", "style": "HEADING_2", "text": "Verification"},
                    {"type": "paragraph", "text": "Review DHCP lease duration."},
                    {"type": "heading", "style": "HEADING_2", "text": "Notes"},
                    {"type": "paragraph", "text": "Revisit vendor evaluation."},
                ],
            }],
        }
        segments = segment_knowledge([document])
        units = consolidate_knowledge(segments)
        self.assertEqual(len(units), 1)
        before = deepcopy(units[0])
        result = self.engine.classify(units[0])
        self.assertEqual((result.status, result.reason), ("ambiguous", "mixed_sections"))
        self.assertEqual(units[0], before)
        self.assertEqual(units[0]["segment_ids"], [segment["segment_id"] for segment in segments])

    def test_diagnostics_use_fixed_labels_and_counts(self):
        output = StringIO()
        example = note((("Sensitive unrelated heading",), "private body marker"), title="Microsoft Azure")
        with redirect_stdout(output):
            print_summary([self.engine.classify(example)])
        summary = output.getvalue()
        self.assertIn("context_only: 1", summary)
        self.assertIn("Short (120 words or fewer): 0 classified, 0 ambiguous, 1 unclassified", summary)
        for private in ("private-synthetic-unit", "Sensitive unrelated heading", "private body marker", "Microsoft Azure"):
            self.assertNotIn(private, summary)
