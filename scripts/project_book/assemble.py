"""Assemble the book master and selected historical engineering appendices."""

from pathlib import Path
import argparse


CHAPTERS = (
    ("Private knowledge registry and provenance", "PHASE_C3.md"),
    ("Document extraction", "PHASE_C4.md"),
    ("Photographs and visual evidence", "PHASE_C5.md"),
    ("Audio and video", "PHASE_C6.md"),
    ("Classification and model risk", "PHASE_B3.md"),
    ("Editorial planning", "PHASE_D.md"),
    ("Grounded drafts", "PHASE_E.md"),
    ("Release validation", "PHASE_F.md"),
    ("Publication rehearsal", "PHASE_G.md"),
    ("Professional inquiry and marketing design", "PHASE_H1.md"),
    ("Retry and operational design", "PHASE_I.md"),
    ("Offline scheduling, recovery and index", "OFFLINE_SCHEDULER.md"),
    ("Encrypted recovery and index controls", "RECOVERY_AND_INDEX.md"),
    ("Knowledge intelligence and taxonomy review", "INTELLIGENT_EDITORIAL.md"),
    ("Native speech and model evaluation", "OFFLINE_MODEL_ACCEPTANCE.md"),
    ("Deployment design and cost assumptions", "PHASE_C7.md"),
    ("Sandbox website and accessibility validation", "WEBSITE_REHEARSAL_ACCEPTANCE.md"),
    ("Intel MacBook local operator commands", "LOCAL_VISUAL_REVIEW.md"),
)


def assemble():
    directory = Path(__file__).resolve().parent
    sections = [(directory / "MASTER.md").read_text(encoding="utf-8").rstrip()]
    for number, (heading, filename) in enumerate(CHAPTERS, start=1):
        text = (directory.parent / filename).read_text(encoding="utf-8").splitlines()
        if text and text[0].startswith("# "):
            text = text[1:]
        sections.append(f"# Engineering appendix {number}. {heading}\n\n"
                        f"Historical source record: `{filename}`.\n\n" + "\n".join(text).strip())
    return "\n\n".join(sections) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(assemble(), encoding="utf-8")
