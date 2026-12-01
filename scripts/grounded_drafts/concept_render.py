"""Render fixed educational motifs from reviewed conceptual draft scaffolds."""

from io import BytesIO

from .contracts import ConceptTheme, ConceptualVisualDraft
from .engine import CONCEPTS


LABELS = {
    ConceptTheme.ABSTRACT_WORKFLOW: ("Input", "Review", "Output"),
    ConceptTheme.GENERIC_EQUIPMENT: ("Interface", "Controller", "Indicator"),
    ConceptTheme.FICTIONAL_NETWORK: ("Client", "Relay", "Service"),
}


def render_concept(visual):
    """Return a metadata-free PNG containing fixed, explicitly conceptual labels."""
    if type(visual) is not ConceptualVisualDraft or not visual.references:
        raise ValueError("reviewable_concept_required")
    theme = next((item for item, spec in CONCEPTS.items()
                  if spec == (visual.description, visual.caption, visual.alt_text)), None)
    if theme is None:
        raise ValueError("unsupported_concept")
    return _render(theme)


def _render(theme):
    from PIL import Image, ImageDraw, ImageFont

    with Image.new("RGB", (600, 250), "#eff5fa") as canvas:
        draw = ImageDraw.Draw(canvas)
        title_font = ImageFont.load_default(size=24)
        label_font = ImageFont.load_default(size=17)
        draw.text((34, 28), "Conceptual illustration", fill="#102a43", font=title_font)
        for index, label in enumerate(LABELS[theme]):
            x = 34 + 187 * index
            draw.rounded_rectangle((x, 99, x + 155, 171), radius=12, fill="#152e46")
            draw.text((x + 77, 135), label, fill="#ffffff", font=label_font, anchor="mm")
            if index < 2:
                draw.line((x + 161, 135, x + 181, 135), fill="#237d68", width=3)
                draw.polygon(((x + 182, 135), (x + 174, 130), (x + 174, 140)), fill="#237d68")
        draw.text((34, 196), "Generic roles for learning", fill="#28524e", font=label_font)
        output = BytesIO()
        canvas.save(output, format="PNG")
        return output.getvalue()
