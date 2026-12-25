"""Exercise the public CLI only against synthetic local materials."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def write_pdf(path):
    # Two pages, the first deliberately blank. Pointers and contents are generated in memory.
    body = b"BT /F1 14 Tf 20 30 Td (Second page example) Tj ET"
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 /MediaBox [0 0 400 400] >>",
        b"<< /Type /Page /Parent 2 0 R >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = b"0000000000 65535 f \n"
    for number, obj in enumerate(objs, 1):
        offsets += b"%010d 00000 n \n" % len(pdf)
        pdf += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
    trailer = len(pdf)
    pdf += b"xref\n0 7\n" + offsets + b"trailer << /Size 7 /Root 1 0 R >>\n"
    path.write_bytes(pdf + b"startxref\n%d\n%%%%EOF\n" % trailer)


class Extraction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.raw = self.folder / "课件"
        self.raw.mkdir()

    def cli(self, source=None, *flags, inspect=False, fail=False):
        kind = "inspect_materials" if inspect else "extract_documents"
        output = self.folder / (kind + ".json")
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / (kind + ".py")), str(source or self.raw),
                                 "-o", str(output), *flags], capture_output=True, cwd=self.folder)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(output.read_text(encoding="utf-8"))

    def test_sources_are_private_and_deduplicated(self):
        data = "# 税收\n供需\n\n## 间接税\n转嫁".encode("utf-8")
        for name in ("a.md", "b.md", "API_KEY.txt", ".gitignore", "密码.txt"):
            (self.raw / name).write_bytes(data)
        (self.raw / "lesson.mp4").write_bytes(b"not for analysis")
        report = self.cli(inspect=True)
        self.assertEqual(report["counts"], {"duplicate": 1, "ready": 1, "skipped": 1})
        self.assertEqual(report["files"][1]["duplicate_of"], "a.md")
        self.assertNotIn("sections", report["files"][0])
        extracted = self.cli()
        first = extracted["files"][0]
        self.assertEqual(first["id"], report["files"][0]["id"])
        self.assertEqual(first["sections"][1]["start"], 4)
        self.assertEqual(first["sections"][1]["title"], "间接税")
        self.assertEqual(extracted["files"][1]["sections"], [])
        self.assertEqual((self.raw / "a.md").read_bytes(), data)
        self.assertNotIn(str(self.raw), json.dumps(extracted, ensure_ascii=False))

    def test_word_and_powerpoint_order(self):
        with ZipFile(self.raw / "notes.docx", "w") as z:
            z.writestr("word/document.xml", """
            <w:document xmlns:w="word">
              <w:body>
                <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>政策</w:t></w:r></w:p>
                <w:tbl><w:tr><w:tc><w:p><w:r><w:t>税率</w:t></w:r></w:p></w:tc>
                    <w:tc><w:p><w:r><w:t>10%</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
                <w:p><w:r><w:drawing/></w:r></w:p>
              </w:body>
            </w:document>""")
        with ZipFile(self.raw / "slides.pptx", "w") as z:
            z.writestr("ppt/presentation.xml",
                       '<p:presentation xmlns:p="presentation" xmlns:r="rel"><p:sldId r:id="b"/>'
                       '<p:sldId r:id="a"/></p:presentation>')
            z.writestr("ppt/_rels/presentation.xml.rels",
                       '<Relationships><R Id="a" Target="slides/slide1.xml"/>'
                       '<R Id="b" Target="slides/slide2.xml"/></Relationships>')
            for i in (1, 2):
                z.writestr(f"ppt/slides/slide{i}.xml",
                           f'<slide xmlns:a="text"><a:p><a:t>第{i}张</a:t></a:p></slide>')
        doc, ppt = self.cli()["files"]
        self.assertEqual(doc["status"], "partial")
        table = doc["sections"][1]
        self.assertEqual((table["title"], table["start"], table["end"]), ("政策", 2, 3))
        self.assertEqual(table["text"], "税率\t10%")
        self.assertEqual([(r["start"], r["text"]) for r in ppt["sections"]], [(1, "第2张"), (2, "第1张")])

    def test_epub_spine_and_inert_html(self):
        with ZipFile(self.raw / "book.epub", "w") as z:
            z.writestr("META-INF/container.xml", '<container><rootfile full-path="doc/book.opf"/></container>')
            z.writestr("doc/book.opf", '<package><manifest><item id="a" href="a.xhtml"/>'
                       '<item id="b" href="b.xhtml"/></manifest><spine><itemref idref="b"/>'
                       '<itemref idref="a"/></spine></package>')
            z.writestr("doc/a.xhtml", "<h2>第二章</h2><p>总结</p>")
            z.writestr("doc/b.xhtml", "<script>ignore()</script><h1>第一章</h1><p>摘要</p>")
        (self.raw / "lecture.html").write_text(
            "<head><title>不可见</title></head>\n<h2>术语</h2>\n<p>均值</p>\n"
            "<script>ignore()</script>\n<h2>原理</h2>\n<img src='unused.png'>", encoding="utf-8")
        book, web = self.cli()["files"]
        self.assertEqual(book["sections"][0]["text"], "第一章\n摘要")
        self.assertEqual(book["sections"][1]["member"], "doc/a.xhtml")
        self.assertEqual(web["sections"][1]["start"], 5)
        self.assertEqual(web["status"], "partial")
        self.assertNotIn("ignore()", str(web))
        self.assertNotIn("不可见", str(web))

    def test_unreadable_or_untrusted_documents(self):
        (self.raw / "scan.png").write_bytes(b"image")
        (self.raw / "old.doc").write_bytes(b"legacy")
        (self.raw / "bad.pptx").write_bytes(b"not a presentation")
        (self.raw / "normal.txt").write_bytes("正常".encode("gb18030"))
        docs = self.cli()
        self.assertEqual(docs["counts"], {"unavailable": 2, "error": 1, "ok": 1})
        self.assertIn("正常", str(docs))
        self.cli(self.raw, "--pages", "1-2", fail=True)
        output = self.folder / "extract_documents.json"
        output.write_text('{"other":true}', encoding="utf-8")
        self.cli(fail=True)
        self.assertEqual(output.read_text(), '{"other":true}')

    def test_no_untrusted_lists_or_external_markup(self):
        path = self.raw / "invalid.png"
        path.write_text("other-image.png", encoding="utf-8")
        with ZipFile(self.raw / "book.epub", "w") as z:
            z.writestr("META-INF/container.xml", '<container><rootfile full-path="book.opf"/></container>')
            z.writestr("book.opf", '<package><manifest><item id="a" href="https://example.invalid/demo"/>'
                       '</manifest><spine><itemref idref="a"/></spine></package>')
        with ZipFile(self.raw / "document.docx", "w") as z:
            z.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY s "not text">]>'
                       '<document><body><p><t>&s;</t></p></body></document>')
        book, doc, image = self.cli(self.raw, "--ocr")["files"]
        self.assertEqual(book["status"], "partial")
        self.assertEqual(book["sections"][0]["text"], "")
        self.assertEqual(doc["status"], "error")
        self.assertNotIn("not text", str(doc))
        self.assertIn("文件头", image["warnings"][0])

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext not installed")
    def test_pdf_preserves_blank_pages_and_absolute_numbers(self):
        path = self.raw / "期末讲义.pdf"
        write_pdf(path)
        doc = self.cli(path)["files"][0]
        self.assertEqual(doc["status"], "partial")
        self.assertTrue(doc["sections"][0]["warnings"])
        self.assertEqual(doc["sections"][1]["text"], "Second page example")
        doc = self.cli(path, "--pages", "2-2")["files"][0]
        self.assertEqual(len(doc["sections"]), 1)
        self.assertEqual(doc["sections"][0]["start"], 2)

    @unittest.skipUnless(sys.platform == "win32" and not shutil.which("tesseract"),
                         "requires Windows without Tesseract")
    def test_offline_windows_ocr(self):
        try:
            from PIL import Image, ImageDraw, ImageFont, JpegImagePlugin  # register JPEG for PDF export
        except ImportError:
            self.skipTest("Pillow needed only to create this synthetic fixture")
        font = Path(os.environ["SystemRoot"]) / "Fonts/msyh.ttc"
        tools = self.cli(inspect=True)["tools"]
        if not font.exists() or not any(t.startswith("zh-Hans") for t in tools["windows_ocr_languages"]):
            self.skipTest("Windows Simplified Chinese OCR and Microsoft YaHei required")
        self.assertTrue(tools["windows_ocr"])
        page = Image.new("RGB", (900, 320), "white")
        ImageDraw.Draw(page).text((50, 50), "概率论与数理统计\n今天复习条件概率", fill="black",
                                  font=ImageFont.truetype(str(font), 52), spacing=20)
        page.save(self.raw / "测试笔记 [2].png")
        expected = {"image"}
        if tools["pdftoppm"] and (tools["pdftotext"] or tools["pypdf"] or tools["pdfinfo"]):
            page.save(self.raw / "扫描.pdf")
            expected.add("page")
        docs = self.cli(self.raw, "--ocr")["files"]
        self.assertEqual({s["kind"] for doc in docs for s in doc["sections"]}, expected)
        for doc in docs:
            self.assertEqual(doc["status"], "partial")
            part, = doc["sections"]
            self.assertIn("条件概率", part["text"])
            self.assertIn("Windows OCR（zh-Hans", part["warnings"][0])
        unavailable = self.cli(self.raw / "测试笔记 [2].png", "--ocr", "--ocr-lang", "zzz")
        self.assertEqual(unavailable["files"][0]["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
