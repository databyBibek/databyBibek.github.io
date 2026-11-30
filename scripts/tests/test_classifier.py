from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import yaml

from knowledge_classifier import KnowledgeClassifier, TAXONOMY_PATH, load_taxonomy


LABELED_CASES = (
    ("Planning a VLAN trunk", "Use 802.1Q tagging.", "D01-vlans-and-network-design"),
    ("Operating BGP failover", "Border Gateway Protocol exchanges routes.", "D01-bgp-and-internet-failover"),
    ("Windows Server", "Maintain the server operating system.", "D02-windows-server"),
    ("Sizing a DHCP scope", "Reserve addresses before rollout.", "D02-dns-and-dhcp"),
    ("Security incident containment", "Recover after threat containment.", "D03-incident-response"),
    ("Identity federation", "Use least privilege for resource access.", "D03-identity-and-access-management"),
    ("Xerox Workplace Cloud", "Connect the product to the print fleet.", "D04-xerox-workplace-cloud"),
    ("Office 365", "Plan collaboration and licensing.", "D04-microsoft-365"),
    ("Microsoft Intune", "Define an endpoint compliance policy.", "D05-microsoft-intune"),
    ("Windows Autopilot provisioning", "Enroll laptops after deployment.", "D05-windows-endpoint-management"),
    ("Reviewing a SQL query", "Check database indexing and execution plans.", "D06-databases-and-sql"),
    ("Configuring an approval workflow", "Use process orchestration.", "D06-workflow-automation"),
    ("Choosing an uninterruptible power supply", "Calculate rack power distribution.", "D07-ups-and-power-distribution"),
    ("Video surveillance", "Assess CCTV coverage.", "D07-cctv-and-surveillance-infrastructure"),
    ("Business continuity planning", "Document the business impact analysis.", "D08-business-continuity-planning"),
    ("Project milestones", "Use project planning to sequence deliverables.", "D08-technology-project-management"),
    ("", "Plan print fleet sizing and print queue administration.", "D04-enterprise-print-management"),
    ("", "The pythonic approach worked.", None),
    ("Overview", "A general note about work.", None),
)


def unit(heading="", text="", section_heading=None):
    return {
        "unit_id": "synthetic-private-id",
        "parent_heading_path": [heading] if heading else [],
        "sections": [{"heading_path": [item for item in (heading, section_heading) if item] if section_heading else [], "content": text}],
    }


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.taxonomy = load_taxonomy()
        self.classifier = KnowledgeClassifier(self.taxonomy)

    def test_taxonomy_preserves_labels_and_dimension_counts(self):
        counts = [10, 11, 11, 11, 12, 13, 16, 14]
        self.assertEqual(len(self.taxonomy.categories), sum(counts))
        for number, count in enumerate(counts, 1):
            self.assertEqual(sum(category.dimension_id == f"D{number:02}"
                                 for category in self.taxonomy.categories), count)
        self.assertEqual(self.taxonomy.version, 2)
        self.assertTrue(all(len(category.aliases) >= 3 for category in self.taxonomy.categories))

    def test_invalid_related_reference_is_rejected(self):
        data = yaml.safe_load(TAXONOMY_PATH.read_text(encoding="utf-8"))
        data[0]["category_metadata"][data[0]["categories"][0]]["related"] = ["missing"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "taxonomy.yml"
            path.write_text(yaml.safe_dump(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid related category reference"):
                load_taxonomy(path)

    def test_optional_editorial_hierarchy_preserves_article_order(self):
        data = yaml.safe_load(TAXONOMY_PATH.read_text(encoding="utf-8"))
        entry = data[0]["category_metadata"][data[0]["categories"][0]]
        subcategory_id = entry["id"] + "-protocols"
        series_id = subcategory_id + "-basics"
        entry["subcategories"] = {
            subcategory_id: {"learning_series": {series_id: {"articles": ["z-intro", "a-advanced"]}}}
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "taxonomy.yml"
            path.write_text(yaml.safe_dump(data), encoding="utf-8")
            subcategory = load_taxonomy(path).categories[0].subcategories[0]
        self.assertEqual(subcategory.subcategory_id, subcategory_id)
        self.assertEqual(subcategory.learning_series[0].series_id, series_id)
        self.assertEqual(subcategory.learning_series[0].article_ids, ("z-intro", "a-advanced"))

    def test_labeled_evaluation(self):
        results = [(self.classifier.classify(unit(heading, text)), expected)
                   for heading, text, expected in LABELED_CASES]
        classified = [(result, expected) for result, expected in results if result.status == "classified"]
        correct = sum(result.primary_category == expected for result, expected in classified)
        eligible = sum(expected is not None for _, expected in results)
        abstentions = len(results) - len(classified)
        print(f"\nSynthetic evaluation: precision {correct}/{len(classified)}, "
              f"eligible coverage {correct}/{eligible}, overall coverage {len(classified)}/{len(results)}, "
              f"abstention {abstentions}/{len(results)}")
        for result, expected in results:
            with self.subTest(expected=expected):
                self.assertEqual(result.primary_category, expected)
                self.assertEqual(result.status, "classified" if expected else "unclassified")
                if expected:
                    self.assertEqual(result.primary_dimension, expected.split("-")[0])
                    self.assertGreater(result.confidence, 0)
                    self.assertLessEqual(result.confidence, 1)

    def test_ambiguous_evidence_abstains_and_repetition_does_not_change_scores(self):
        example = unit("Python and PowerShell", "Python. " * 50)
        before = deepcopy(example)
        result = self.classifier.classify(example)
        self.assertEqual(result, self.classifier.classify(unit("Python and PowerShell", "Python.")))
        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.primary_dimension)
        self.assertIsNone(result.primary_category)
        self.assertEqual(example, before)

    def test_secondary_category_requires_section_evidence(self):
        result = self.classifier.classify(unit(
            "Xerox Workplace Cloud", "Configure Xerox Workplace Cloud.",
            section_heading="Enterprise Print Management",
        ))
        self.assertEqual(result.primary_category, "D04-xerox-workplace-cloud")
        self.assertEqual(result.secondary_categories, ("D04-enterprise-print-management",))
