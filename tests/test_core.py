"""End-to-end invariants, run with python -B -m unittest discover -s tests."""
import copy
from datetime import date
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import manage_profile as profile
from analyze_questions import analyze
from build_review import choose_format
from build_web import render
from course_core import changes, load_course, read_json, validate, verify_bundle, write_json
from validate_course import verify_sources
from record_source import record


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.c = load_course(ROOT / "examples/probability.json")
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.temp = Path(self.d.name)
        self.web = self.temp / "result" / "index.html"
        context = patch.dict(os.environ, {"COURSE_REVIEW_HOME": str(self.temp / "memory")})
        context.start()
        self.addCleanup(context.stop)

    def run_build(self, *args):
        subprocess.run([sys.executable, "-B", str(ROOT / "scripts/build_review.py"),
                        str(ROOT / "examples/probability.json"), "-d", str(self.web.parent), *args],
                       check=True, capture_output=True, cwd=self.temp)

    def test_formats(self):
        self.assertEqual(choose_format(), "web")
        for option in ["urgent", "mobile", "printing", "offline"]:
            self.assertEqual(choose_format(**{option: True}, preference="web"), "pdf")
            self.assertEqual(choose_format("web", **{option: True}), "web")
        self.assertEqual(choose_format(joint=True, preference="pdf"), "web")
        self.assertEqual(choose_format(preference="pdf"), "pdf")
        self.assertEqual(choose_format("pdf"), "pdf")

    def test_private_and_registered_builds(self):
        self.run_build("--private")
        self.assertEqual([self.web], list(self.web.parent.iterdir()))
        self.assertFalse(profile.location().exists())
        self.run_build("--deadline", "2027-04-01")
        p = profile.read()
        self.assertEqual(p["courses"][self.c["id"]]["deadline"], "2027-04-01")
        self.assertEqual(p["preferences"], profile.default()["preferences"])
        self.assertNotIn("2027-04-01", self.web.read_text(encoding="utf-8"))

    def test_history_suggests_does_not_merge(self):
        p = profile.read()
        profile.update_preferences(p, {"minutes_per_day": 75})
        with self.assertRaises(ValueError):
            profile.update_preferences(p, {"deadline": "2027-01-01"})
        profile.register(p, self.c, self.temp / "course.json")
        profile.save(p)
        self.assertEqual(profile.related(profile.read(), ["条件概率"])[0]["id"], self.c["id"])
        self.assertFalse(profile.read()["groups"])
        self.assertEqual(profile.read()["preferences"]["minutes_per_day"], 75)

    def test_unrelated_site_is_preserved(self):
        self.web.parent.mkdir()
        self.web.write_text("Unrelated", encoding="utf-8")
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_build()
        self.assertEqual(self.web.read_text(encoding="utf-8"), "Unrelated")
        self.assertFalse(profile.location().exists())

    def test_joint_guard_and_links(self):
        other = copy.deepcopy(self.c)
        other["id"] = "statistics"
        courses = [self.c, other]
        self.c["topics"][0]["related"].append({"topic": "conditional", "course": "statistics", "label": "复习"})
        with self.assertRaises(ValueError):
            render(courses, self.web)
        render(courses, self.web, joint=True)
        self.assertIn("statistics", self.web.read_text(encoding="utf-8"))
        self.c["topics"][0]["related"][-1]["topic"] = "unknown"
        with self.assertRaises(ValueError):
            verify_bundle(courses)

    def test_web_embeds_text_safely(self):
        self.c["title"] = "</script><script>document.title=9</script>"
        render([self.c], self.web)
        text = self.web.read_text(encoding="utf-8")
        self.assertNotIn(self.c["title"], text)
        payload = json.loads(re.search(r'id="course-data" type="application/json">(.*?)</script>', text)[1])
        self.assertEqual(payload["title"], self.c["title"])
        self.assertNotIn("<!--COURSE_", text)

    def test_invalid_exercises_and_dangling_refs(self):
        for field, value in (("topic", "absent"), ("answer", [-1]), ("answer", [99]),
                             ("answer", [0, 1]), ("options", ["A", "a"]), ("origin", "excerpt")):
            other = copy.deepcopy(self.c)
            other["questions"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate(other)
        self.c["topics"][0]["refs"][0]["source"] = "absent"
        with self.assertRaises(ValueError):
            validate(self.c)

    def test_update_ids(self):
        new = copy.deepcopy(self.c)
        q = new["questions"][0]
        q["explanation"] += " 补充提示"
        self.assertEqual(changes(self.c, new)["questions"]["changed"], [q["id"]])
        q["answer"] = [0]
        with self.assertRaises(ValueError):
            changes(self.c, new)
        q["id"] = "revised"
        self.assertEqual(changes(self.c, new)["questions"]["added"], ["revised"])

    def test_precise_location(self):
        file = self.temp / "笔记 1.pdf"
        file.touch()
        self.c["sources"].append({"id":"book","kind":"local","path":file.name,"title":"课本"})
        ref = self.c["topics"][0]["refs"][0]
        ref.update(source="book", location="第 2–3 页 · 例题")
        self.c["coverage"][0]["label"] = file.name
        extracted = self.temp / "extracted.json"
        write_json(extracted, {"mode":"extraction","files":[{"path":file.name,"status":"ok",
                    "sections":[{"kind":"page","start":x,"end":x} for x in (2,3,5)]}]})
        self.assertFalse(verify_sources(self.c, self.temp, extracted))
        render([self.c], self.web, materials_root=self.temp)
        self.assertIn("%20", self.web.read_text(encoding="utf-8"))
        ref["location"] = "第2-5页"
        with self.assertRaises(ValueError):
            verify_sources(self.c, self.temp, extracted)

    def test_bad_source_paths(self):
        src = self.c["sources"][0]
        for p in ("../other.pdf", "/private.pdf", "D:/a.pdf", ".hidden/a", "file:///etc", "a\\b"):
            src.update(kind="local", path=p)
            with self.subTest(path=p), self.assertRaises(ValueError):
                validate(self.c)
        del src["path"]
        src.update(kind="web",url="https://example.org/text")
        with self.assertRaises(ValueError):
            validate(self.c)
        src["accessed"] = "2026-02-28"
        self.assertFalse(validate(self.c))
        src["url"] = "javascript:foo"
        with self.assertRaises(ValueError):
            validate(self.c)

    def test_exam_priority_and_dedup(self):
        data = read_json(ROOT / "examples/papers.json")
        questions = data["papers"][0]["questions"]
        questions.append(dict(questions[0]))
        result = analyze(data)
        self.assertEqual(result["sample_size"], 2)
        self.assertEqual(len(result["duplicate_questions"]), 1)
        self.assertEqual(result["outside"][0]["id"], "variance")
        focused, frequent, auxiliary = result["ranking"]
        self.assertEqual(focused["id"], "conditional")
        self.assertEqual(frequent["hits"], 2)
        self.assertEqual(frequent["known_points"], 6)
        self.assertEqual(frequent["unknown_points"], 1)
        self.assertEqual(auxiliary["hits"], 0)
        self.assertTrue(auxiliary["auxiliary_papers"])
        data["distinct"] = ["a-copy"]
        self.assertEqual(analyze(data)["sample_size"], 3)
        questions[-1]["points"] = 5
        with self.assertRaises(ValueError):
            analyze(data)

    def test_public_source_log(self):
        out = self.temp / "readings.json"
        for _ in range(2):
            record(out, "text", "教材", "https://example.org/course", "第一章", "2024")
        entries = read_json(out)["readings"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["source"]["accessed"], date.today().isoformat())
        for url in ("https://example.org/b", "https://localhost/", "https://127.0.0.1/"):
            with self.assertRaises(ValueError):
                record(out, "text", "教材", url, "第二章")
        self.assertEqual(len(read_json(out)["readings"]), 1)

    def test_without_papers(self):
        data = {"topics":[{"id":"history"},{"id":"daily","importance":3}],"papers":[]}
        result = analyze(data)
        self.assertEqual(result["ranking"][0]["id"], "daily")
        self.assertTrue(result["warnings"])


if __name__ == "__main__":
    unittest.main()
