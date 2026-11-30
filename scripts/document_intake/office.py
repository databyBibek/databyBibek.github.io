"""Parse selected Open XML parts without rendering, following links or running formulas."""

import re

from document_intake.contracts import Block, Cell, ExtractionError, Range, Section, Slide


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
CONTENT_TYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml": ("docx", "word/document.xml"),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml": ("xlsx", "xl/workbook.xml"),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml": ("pptx", "ppt/presentation.xml"),
}


def format_of(package):
    if "[Content_Types].xml" not in package.names:
        raise ExtractionError("unsupported_archive")
    matches = []
    for part in package.xml("[Content_Types].xml"):
        kind = part.get("ContentType", "")
        if any(flag in kind.lower() for flag in ("macroenabled", "vbaproject", "activex")):
            raise ExtractionError("active_office_content")
        if kind in CONTENT_TYPES:
            name, main = CONTENT_TYPES[kind]
            if part.get("PartName") != "/" + main or main not in package.names:
                raise ExtractionError("invalid_office_manifest")
            matches.append(name)
    if len(matches) != 1:
        raise ExtractionError("unsupported_office_format")
    return matches[0]


def _word_text(element):
    items = []
    for node in element.iter():
        if node.tag == W + "t":
            items.append(node.text or "")
        elif node.tag == W + "tab":
            items.append("\t")
        elif node.tag in (W + "br", W + "cr"):
            items.append("\n")
    return "".join(items)


def word(package):
    root = package.xml("word/document.xml")
    body = root.find(W + "body")
    if root.tag != W + "document" or body is None:
        raise ExtractionError("invalid_word_body")
    levels = {}
    if "word/styles.xml" in package.names:
        for style in package.xml("word/styles.xml").findall(W + "style"):
            name = style.find(W + "name")
            if name is not None and (match := re.fullmatch(r"heading\s*([1-9])", name.get(W + "val", ""), re.I)):
                levels[style.get(W + "styleId")] = int(match[1])
    section = 1
    for position, node in enumerate(body, 1):
        location = Section(section, position)
        if node.tag == W + "p":
            text = _word_text(node)
            style = node.find(f"{W}pPr/{W}pStyle")
            outline = node.find(f"{W}pPr/{W}outlineLvl")
            level = None
            if outline is not None and outline.get(W + "val") in [str(n) for n in range(9)]:
                level = int(outline.get(W + "val")) + 1
            if level is None and style is not None:
                name = style.get(W + "val", "")
                match = re.fullmatch(r"Heading([1-9])", name, re.I)
                level = levels.get(name) or (int(match[1]) if match else None)
            if text:
                yield Block("heading" if level else "paragraph", location, text, level=level)
            if node.find(f"{W}pPr/{W}sectPr") is not None:
                section += 1
        elif node.tag == W + "tbl":
            yield Block("table", location, rows=tuple(
                tuple("\n".join(_word_text(paragraph) for paragraph in cell.findall(W + "p"))
                      for cell in row.findall(W + "tc")) for row in node.findall(W + "tr")
            ))


def a1(address):
    match = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", address)
    if not match:
        raise ExtractionError("invalid_cell_address")
    column = 0
    for letter in match[1]:
        column = column * 26 + ord(letter) - ord("A") + 1
    row = int(match[2])
    if column > 16384 or row > 1048576:
        raise ExtractionError("invalid_cell_address")
    return row, column


def _column(index):
    letters = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


def sheet_block(name, cells):
    if not name or not isinstance(name, str):
        raise ExtractionError("invalid_sheet_name")
    positions = [a1(cell.address) for cell in cells]
    if len(positions) != len(set(positions)):
        raise ExtractionError("duplicate_cell_address")
    if not positions:
        return Block("table", Range(name, "A1"))
    rows, columns = zip(*positions)
    location = Range(name, f"{_column(min(columns))}{min(rows)}:{_column(max(columns))}{max(rows)}")
    return Block("table", location, cells=tuple(cells))


def _part(relations, reference, prefix, relation_type):
    path, kind = relations[reference]
    basename = path.removeprefix(prefix)
    if not (path.startswith(prefix) and "/" not in basename and basename.endswith(".xml")
            and kind == R[1:-1] + "/" + relation_type):
        raise ExtractionError("invalid_office_relationship")
    return path


def excel(package):
    root = package.xml("xl/workbook.xml")
    if root.tag != X + "workbook":
        raise ExtractionError("invalid_workbook")
    relations = package.relations("xl/workbook.xml")
    strings = []
    if "xl/sharedStrings.xml" in package.names:
        strings = ["".join(node.text or "" for node in entry.iter(X + "t"))
                   for entry in package.xml("xl/sharedStrings.xml").findall(X + "si")]
    count = 0
    for sheet in root.findall(f"{X}sheets/{X}sheet"):
        path = _part(relations, sheet.attrib[R + "id"], "xl/worksheets/", "worksheet")
        cells = []
        tree = package.xml(path)
        if tree.tag != X + "worksheet":
            raise ExtractionError("invalid_worksheet")
        for node in tree.iter(X + "c"):
            count += 1
            if count > package.limits.cells:
                raise ExtractionError("rendition_limit")
            value, formula = node.find(X + "v"), node.find(X + "f")
            text = (value.text or "") if value is not None else ""
            if node.get("t") == "s":
                if not text.isascii() or not text.isdecimal() or len(text) > 8:
                    raise ExtractionError("invalid_shared_string")
                text = strings[int(text)]
            elif node.get("t") == "inlineStr":
                text = "".join(child.text or "" for child in node.iter(X + "t"))
            cells.append(Cell(node.attrib["r"], text, (formula.text or "") if formula is not None else None))
        yield sheet_block(sheet.attrib["name"], cells)


def slides(package):
    root = package.xml("ppt/presentation.xml")
    if root.tag != P + "presentation":
        raise ExtractionError("invalid_presentation")
    relations = package.relations("ppt/presentation.xml")
    for number, reference in enumerate(root.findall(f"{P}sldIdLst/{P}sldId"), 1):
        if number > package.limits.pages:
            raise ExtractionError("rendition_limit")
        path = _part(relations, reference.attrib[R + "id"], "ppt/slides/", "slide")
        tree = package.xml(path)
        if tree.tag != P + "sld":
            raise ExtractionError("invalid_slide")
        for index, node in enumerate(tree.iter(), 1):
            location = Slide(number, index)
            if node.tag == P + "sp":
                body = node.find(P + "txBody")
                if body is None:
                    continue
                placeholder = node.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
                is_title = placeholder is not None and placeholder.get("type") in ("title", "ctrTitle")
                text = "\n".join("".join(part.text or "" for part in paragraph.iter(A + "t"))
                                 for paragraph in body.findall(A + "p"))
                if text:
                    yield Block("heading" if is_title else "paragraph", location, text, level=1 if is_title else None)
            elif node.tag == A + "tbl":
                yield Block("table", location, rows=tuple(
                    tuple("\n".join("".join(run.text or "" for run in paragraph.iter(A + "t"))
                                    for paragraph in cell.iter(A + "p"))
                          for cell in row.findall(A + "tc")) for row in node.findall(A + "tr")
                ))
