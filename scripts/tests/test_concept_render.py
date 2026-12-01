from dataclasses import replace
from io import BytesIO
import unittest

from PIL import Image

from grounded_drafts.concept_render import render_concept
from grounded_drafts.contracts import ConceptTheme, ConceptualVisualDraft, EvidenceRef
from grounded_drafts.engine import CONCEPTS
from private_library.contracts import Page


class ConceptRenderTests(unittest.TestCase):
    def test_fixed_concepts_produce_distinct_rasters_without_private_labels_or_metadata(self):
        private_ref = EvidenceRef("synthetic-marker", "1", "unit", Page(1))
        outputs = set()
        for theme in ConceptTheme:
            visual = ConceptualVisualDraft(*CONCEPTS[theme], (private_ref,))
            raster = render_concept(visual)
            with Image.open(BytesIO(raster)) as image:
                self.assertEqual((image.size, image.format, image.info), ((600, 250), "PNG", {}))
            self.assertNotIn(b"synthetic-marker", raster)
            self.assertTrue(visual.independent_review_required)
            outputs.add(raster)
            with self.assertRaisesRegex(ValueError, "unsupported_concept"):
                render_concept(replace(visual, description="Owner-supplied label"))
        self.assertEqual(len(outputs), len(ConceptTheme))
