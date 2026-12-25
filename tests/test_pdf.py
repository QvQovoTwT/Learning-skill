"""Run the offline Chrome integration checks with COURSE_REVIEW_TEST_PDF=1."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_pdf
from course_core import load_course


class TestPDF(unittest.TestCase):
    def setUp(self):
        self.course = load_course(ROOT / "examples" / "probability.json")

    def test_anchors_questions_and_chapter_order(self):
        course = self.course
        chapter_test = next(q for q in course["questions"] if q["stage"] == "chapter")
        course["questions"].remove(chapter_test)
        course["questions"].insert(0, chapter_test)
        markup = build_pdf.build_html(course)
        targets = re.findall(' id="([^"]+)"', markup)
        self.assertEqual(len(targets), len(set(targets)))
        self.assertFalse(set(re.findall(' href="#([^"]+)"', markup)) - set(targets))
        self.assertLess(markup.index('id="t-independent"'), markup.index('id="test-1"'))
        self.assertLess(markup.index('id="test-1"'), markup.index('id="ch-2"'))
        for topic in course["topics"]:
            for text in topic["steps"] + topic["example"]["steps"]:
                self.assertIn(build_pdf.plain(text), markup)
        for q in course["questions"]:
            article = markup.split(f'id="q-{q["id"]}"', 1)[1].split("</article>", 1)[0]
            self.assertLess(article.index(build_pdf.plain(q["prompt"])), article.index("参考答案"))
            self.assertLess(article.index("参考答案"), article.index(build_pdf.plain(q["explanation"])))
            self.assertIn("自编题", article)
            if q["type"] != "short":
                answer = article.split("参考答案")[1]
                for i in q["answer"]:
                    self.assertIn(build_pdf.choice(i, q["options"][i]), answer)
        self.assertNotIn('class="correct"', markup)

    def test_source_and_external_topic(self):
        self.course["sources"].append({
            "id": "public", "title": "<script>1</script>", "kind": "web",
            "url": "https://example.org/path?a=1&b=2", "accessed": "2026-01-02",
        })
        self.course["topics"][0]["related"].append({
            "course": "other", "topic": "foreign", "label": "跨课",
        })
        q = self.course["questions"][0]
        q.update(origin="excerpt", ref={"source": "public", "location": "第 1 题", "note": "检查分母"})
        markup = build_pdf.build_html(self.course, "mobile", True)
        for expected in ('class="mobile compact"', "原题节选", "第 1 题", "2026-01-02",
                         "https://example.org/path?a=1&amp;b=2", "&lt;script&gt;", "跨课"):
            self.assertIn(expected, markup)
        self.assertNotIn("<script>", markup)
        self.assertNotIn('href="#t-foreign"', markup)
        self.assertIn("default-src 'none'", markup)

    def test_previous_file_survives_failed_print(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "review.pdf"
            target.write_bytes(b"previous")
            with patch.object(build_pdf, "find_chrome", return_value="browser"), \
                    patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")):
                with self.assertRaises(RuntimeError):
                    build_pdf.render(self.course, target)
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertEqual(list(target.parent.iterdir()), [target])

    @unittest.skipUnless(os.environ.get("COURSE_REVIEW_TEST_PDF") == "1", "Use COURSE_REVIEW_TEST_PDF=1")
    def test_offline_chrome(self):
        for layout in ("a4", "mobile"):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as folder:
                target = Path(folder) / "review.pdf"
                build_pdf.render(self.course, target, layout)
                self.assertEqual(list(target.parent.iterdir()), [target])
                pdf = target.read_bytes()
                self.assertIn(b"/Outlines", pdf)
                self.assertNotIn(b"file:///", pdf)
                for anchor in ("t-conditional", "q-joint", "a-joint", "src-notes"):
                    self.assertIn(b"/Dest /" + anchor.encode(), pdf)
                if shutil.which("pdftotext"):
                    text = subprocess.check_output(["pdftotext", "-enc", "UTF-8", str(target), "-"],
                                                   encoding="utf-8")
                    for symbol in ("∩", "Σ", "ᵢ", "₁", "×", "概率论", "参考答案", "考前速查"):
                        self.assertIn(symbol, text)
                    self.assertEqual(text.count("参考答案"), len(self.course["questions"]))


if __name__ == "__main__":
    unittest.main()
