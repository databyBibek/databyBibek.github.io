import importlib.util
import io
from dataclasses import replace
import unittest
from unittest.mock import Mock
from zipfile import ZIP_DEFLATED, ZipFile

from document_intake.contracts import Block, Cell, ExtractionError, Page, Range, Section, Sheet, SheetsSnapshot
from document_intake.contracts import Slide, SlidesSnapshot, Source
from document_intake.engine import DocumentExtractor
from document_intake.guards import Limits
from document_intake.office import A, P, R, W, X


SOURCE = Source("synthetic", "synthetic-confidential-sentinel", "r1")
HAS_XML = importlib.util.find_spec("defusedxml") is not None
HAS_PDF = importlib.util.find_spec("pypdf") is not None
OFFICE_TYPES = {
    "word/document.xml": "wordprocessingml.document",
    "xl/workbook.xml": "spreadsheetml.sheet",
    "ppt/presentation.xml": "presentationml.presentation",
}


def archive(parts, compression=ZIP_DEFLATED):
    data = io.BytesIO()
    with ZipFile(data, "w", compression) as package:
        for name, body in parts.items():
            package.writestr(name, body)
    return data.getvalue()


def office(main, xml, **parts):
    manifest = (f'<Types><Override PartName="/{main}" ContentType="application/vnd.openxmlformats-'
                f'officedocument.{OFFICE_TYPES[main]}.main+xml"/></Types>')
    return archive({"[Content_Types].xml": manifest, main: xml, **parts})


def relations(target, kind):
    return f'<Relationships><Relationship Id="r1" Target="{target}" Type="{R[1:-1]}/{kind}"/></Relationships>'


class TextAndCloudTests(unittest.TestCase):
    def test_plain_code_and_config_preserve_technical_content(self):
        engine = DocumentExtractor()
        for filename, payload, kind in (
            ("wrong.pdf", b"An actual plain text note.", "text"),
            ("main.py", b"raise RuntimeError('must never run')\n\t# one\n", "code"),
            (".env", b"KEY=synthetic-only\r\n", "configuration"),
            ("service.ini", b"[runtime]\nworkers=2\n", "configuration"),
        ):
            with self.subTest(kind=kind):
                document = engine.extract(SOURCE, payload, filename=filename)
                self.assertEqual((document.source, document.format, document.blocks[0].text),
                                 (SOURCE, kind, payload.decode()))
                self.assertEqual(len(document.exact_sha256), 64)
                self.assertTrue(document.extractor_version.startswith("c4-"))

    def test_markdown_headings_and_fenced_literals(self):
        data = b"# Outline\n\n```sh\n# literal comment\n```\n\n## Result\nReview."
        document = DocumentExtractor().extract(SOURCE, data, filename="notes.md")
        headings = [(item.text, item.level, item.location.first)
                    for item in document.blocks if item.kind == "heading"]
        self.assertEqual(headings, [("Outline", 1, 1), ("Result", 2, 7)])
        self.assertIn("# literal comment", document.blocks[1].text)

    def test_structured_text_limits_and_parse_failures(self):
        engine = DocumentExtractor()
        csv = engine.extract(SOURCE, b'name,note\nfixture,"line 1\nline 2"\n')
        self.assertEqual(csv.blocks[0].rows[1], ("fixture", "line 1\nline 2"))
        self.assertEqual(csv.blocks[0].location.last, 3)
        parsed = engine.extract(SOURCE, b'{"ports":[8.0e1,"80",true,null]}')
        self.assertEqual(parsed.blocks[1].location.path, ("ports", 1))
        self.assertEqual([(item.kind, item.text) for item in parsed.blocks],
                         [("number", "8.0e1"), ("string", "80"), ("boolean", "true"), ("null", "null")])
        for value, filename, code in (
            (b'{"duplicate":1,"duplicate":2}', "", "duplicate_json_key"),
            (b'{"name": NaN}', "", "invalid_json_constant"),
            (b'name,note\nfixture\n', "x.csv", "inconsistent_csv_width"),
            (b'{"secret":"synthetic-confidential-sentinel', "", "invalid_document"),
            (b"\x00\x01", "misleading.txt", "unsupported_binary_format"),
        ):
            with self.subTest(code=code), self.assertRaisesRegex(ExtractionError, f"^{code}$"):
                engine.extract(SOURCE, value, filename=filename)
        with self.assertRaisesRegex(ExtractionError, "input_limit"):
            DocumentExtractor(Limits(input_bytes=4)).extract(SOURCE, b"excess")
        with self.assertRaisesRegex(ExtractionError, "rendition_limit"):
            DocumentExtractor(Limits(cells=3)).extract(SOURCE, b"A,B\nx,y\n", filename="a.csv")
        with self.assertRaisesRegex(ExtractionError, "structure_limit"):
            engine.extract(SOURCE, b"[" * 70 + b"0" + b"]" * 70)

    def test_read_only_interfaces_bind_revision_and_locations(self):
        engine = DocumentExtractor()
        sheet_reader = Mock()
        sheet_reader.read.return_value = SheetsSnapshot(SOURCE, (Sheet("Fixture", (Cell("B4", "3", "2+1"),)),))
        result = engine.google_sheets(SOURCE, sheet_reader)
        sheet_reader.read.assert_called_once_with(SOURCE)
        self.assertEqual(result.blocks[0].location, Range("Fixture", "B4:B4"))
        self.assertIsNone(result.exact_sha256)
        slides = Mock()
        slides.read.return_value = SlidesSnapshot(SOURCE, ((Block("heading", Slide(1, 1), "Slide heading"),),), True)
        self.assertIn("embedded_media_review", engine.google_slides(SOURCE, slides).review)
        slides.read.return_value = replace(slides.read.return_value, source=replace(SOURCE, revision="changed"))
        with self.assertRaisesRegex(ExtractionError, "source_revision_mismatch"):
            engine.google_slides(SOURCE, slides)
        slides.read.return_value = SlidesSnapshot(SOURCE, ((Block("heading", Slide(2), "Invalid location"),),))
        with self.assertRaisesRegex(ExtractionError, "invalid_slides_provenance"):
            engine.google_slides(SOURCE, slides)
        sheet_reader.read.side_effect = RuntimeError("synthetic-confidential-sentinel")
        with self.assertRaisesRegex(ExtractionError, "^invalid_sheets_snapshot$") as error:
            engine.google_sheets(SOURCE, sheet_reader)
        self.assertTrue(error.exception.__suppress_context__)


@unittest.skipUnless(HAS_XML, "C.4 XML dependency is optional in base CI")
class OfficeTests(unittest.TestCase):
    def test_word_headings_tables_sections_and_media(self):
        xml = f'''<w:document xmlns:w="{W[1:-1]}"><w:body>
        <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Runbook</w:t></w:r></w:p>
        <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Probe</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Ready</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        <w:p><w:pPr><w:sectPr/></w:pPr></w:p><w:p><w:r><w:t>Part two</w:t></w:r></w:p>
        </w:body></w:document>'''
        document = DocumentExtractor().extract(SOURCE, office("word/document.xml", xml, **{
            "word/media/synthetic.png": b"deferred bytes",
        }), filename="wrong.xlsx")
        self.assertEqual(document.format, "docx")
        self.assertEqual(document.blocks[0].level, 2)
        self.assertEqual(document.blocks[1].rows, (("Probe", "Ready"),))
        self.assertEqual(document.blocks[2].location, Section(2, 4))
        self.assertIn("embedded_media_review", document.review)

    def test_sheet_relationships_sparse_ranges_caches_and_formula_text(self):
        root = f'<workbook xmlns="{X[1:-1]}" xmlns:r="{R[1:-1]}"><sheets><sheet name="Fixture" r:id="r1"/></sheets></workbook>'
        part = (f'<worksheet xmlns="{X[1:-1]}"><sheetData><row r="2"><c r="B2" t="s"><v>0</v></c></row>'
                '<row r="4"><c r="D4"><f>2+3</f><v>5</v></c></row></sheetData></worksheet>')
        data = office("xl/workbook.xml", root, **{
            "xl/_rels/workbook.xml.rels": relations("worksheets/sheet9.xml", "worksheet"),
            "xl/worksheets/sheet9.xml": part,
            "xl/sharedStrings.xml": f'<sst xmlns="{X[1:-1]}"><si><t>Source cell</t></si></sst>',
        })
        result = DocumentExtractor().extract(SOURCE, data)
        self.assertEqual(result.blocks[0].location, Range("Fixture", "B2:D4"))
        self.assertEqual(result.blocks[0].cells, (Cell("B2", "Source cell"), Cell("D4", "5", "2+3")))

    def test_presentation_preserves_slide_order_title_and_table(self):
        root = (f'<p:presentation xmlns:p="{P[1:-1]}" xmlns:r="{R[1:-1]}">'
                '<p:sldIdLst><p:sldId id="512" r:id="r1"/></p:sldIdLst></p:presentation>')
        part = f'''<p:sld xmlns:p="{P[1:-1]}" xmlns:a="{A[1:-1]}"><p:sp>
        <p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
        <p:txBody><a:p><a:r><a:t>Fixture title</a:t></a:r></a:p></p:txBody></p:sp>
        <a:tbl><a:tr><a:tc><a:txBody><a:p><a:r><a:t>Cell</a:t></a:r></a:p></a:txBody></a:tc></a:tr></a:tbl>
        </p:sld>'''
        doc = DocumentExtractor().extract(SOURCE, office("ppt/presentation.xml", root, **{
            "ppt/_rels/presentation.xml.rels": relations("slides/slide7.xml", "slide"),
            "ppt/slides/slide7.xml": part,
        }))
        self.assertEqual(doc.blocks[0].location.number, 1)
        self.assertEqual(doc.blocks[0].kind, "heading")
        self.assertEqual(doc.blocks[1].rows, (("Cell",),))

    def test_archive_and_unsafe_xml_fail_closed(self):
        engine = DocumentExtractor()
        for data, code in (
            (archive({"../outside": "unsafe"}), "unsafe_archive_member"),
            (archive({"repeated": "x", "Repeated": "y"}), "unsafe_archive_member"),
            (archive({"compressed": "x" * 200000}), "archive_limit"),
            (archive({"word/vbaProject.bin": "never run"}), "active_office_content"),
            (b'<!DOCTYPE fixture [<!ENTITY leak SYSTEM "file:///synthetic-private">]><fixture>&leak;</fixture>',
             "invalid_document"),
            (bytes.fromhex("d0cf11e0a1b11ae1"), "legacy_or_encrypted_office"),
        ):
            with self.subTest(code=code), self.assertRaisesRegex(ExtractionError, f"^{code}$"):
                engine.extract(SOURCE, data)
        parsed = engine.extract(SOURCE, b'<root><entry attr="x">Fixture</entry></root>')
        self.assertEqual(parsed.blocks[2].location.path, ("root", 1, "entry", 1, "@attr"))

    def test_spreadsheet_does_not_follow_external_relationships(self):
        root = f'<workbook xmlns="{X[1:-1]}" xmlns:r="{R[1:-1]}"><sheets><sheet name="Fixture" r:id="r1"/></sheets></workbook>'
        rel = relations("https://example.invalid/fixture", "worksheet").replace('Id="r1"', 'Id="r1" TargetMode="External"')
        with self.assertRaisesRegex(ExtractionError, "invalid_document"):
            DocumentExtractor().extract(SOURCE, office("xl/workbook.xml", root, **{
                "xl/_rels/workbook.xml.rels": rel,
            }))


@unittest.skipUnless(HAS_PDF, "C.4 PDF dependency is optional in base CI")
class PDFTests(unittest.TestCase):
    def fixture(self, *, image=False, encrypted=False):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

        writer = PdfWriter()
        page = writer.add_blank_page(width=200, height=200)
        stream = DecodedStreamObject()
        n = NameObject
        if image:
            img = DecodedStreamObject()
            img.set_data(b"\x80")
            img.update({n("/Type"): n("/XObject"), n("/Subtype"): n("/Image"),
                        n("/Width"): NumberObject(1), n("/Height"): NumberObject(1),
                        n("/ColorSpace"): n("/DeviceGray"), n("/BitsPerComponent"): NumberObject(8)})
            page[n("/Resources")] = DictionaryObject({n("/XObject"): DictionaryObject({n("/Im1"): writer._add_object(img)})})
            stream.set_data(b"q 20 0 0 20 5 5 cm /Im1 Do Q")
        else:
            font = DictionaryObject({n("/Type"): n("/Font"), n("/Subtype"): n("/Type1"), n("/BaseFont"): n("/Helvetica")})
            page[n("/Resources")] = DictionaryObject({n("/Font"): DictionaryObject({n("/F1"): writer._add_object(font)})})
            stream.set_data(b"BT /F1 12 Tf 10 100 Td (Synthetic PDF evidence) Tj ET")
        page[n("/Contents")] = writer._add_object(stream)
        if not image:
            writer.add_outline_item(title="Synthetic bookmark", page_number=0)
        if encrypted:
            writer.encrypt("synthetic")
        buf = io.BytesIO()
        writer.write(buf)
        return buf.getvalue()

    def test_pdf_watchdog_and_output_limit(self):
        fixture = self.fixture()
        with self.assertRaisesRegex(ExtractionError, "pdf_timeout"):
            DocumentExtractor(Limits(pdf_timeout=0.0001)).extract(SOURCE, fixture)
        with self.assertRaisesRegex(ExtractionError, "rendition_limit"):
            DocumentExtractor(Limits(output_chars=4)).extract(SOURCE, fixture)

    def test_pdf_text_scans_and_encryption(self):
        engine = DocumentExtractor()
        document = engine.extract(SOURCE, self.fixture(), filename="wrong.csv")
        self.assertEqual((document.format, document.blocks[0].location), ("pdf", Page(1)))
        self.assertEqual((document.blocks[0].kind, document.blocks[0].text),
                         ("heading", "Synthetic bookmark"))
        self.assertIn("Synthetic PDF evidence", document.blocks[1].text)
        self.assertIn("ocr_required", engine.extract(SOURCE, self.fixture(image=True)).review)
        with self.assertRaisesRegex(ExtractionError, "encrypted_document"):
            engine.extract(SOURCE, self.fixture(encrypted=True))
        with self.assertRaisesRegex(ExtractionError, "invalid_pdf"):
            engine.extract(SOURCE, b"%PDF-1.7\nsynthetic damaged")
