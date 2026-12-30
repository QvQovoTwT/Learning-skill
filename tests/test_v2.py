"""Synthetic fixtures only. No private workbench data is required or modified."""
from copy import deepcopy
import json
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
import build_web
import diagnose_feedback as feedback
import learning_pack as pack
import manage_profile
import project_review as review
import study_markup
from course_core import changes, for_reading, load_course, read_json, validate, write_json
from validate_course import verify_sources

EXAMPLES = ROOT / "examples" / "v2"


def fixture(name):
    return load_course(EXAMPLES / f"{name}.json")


class LearningV2(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, {"COURSE_REVIEW_HOME": str(self.root / "private")})
        env.start()
        self.addCleanup(env.stop)
        self.theory = fixture("theory-exam")
        self.lab = fixture("engineering-project")

    def build(self, name, *flags):
        return subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "build_review.py"),
                               str(EXAMPLES / f"{name}.json"), "--private", "-d", str(self.root / name), *flags],
                              capture_output=True, check=True)

    def test_examples_all_archetypes(self):
        for name in pack.DOMAINS:
            with self.subTest(name=name):
                c = fixture(name)
                self.assertEqual(validate(c), [])
                self.build(name, "--format", "workbench-pack")
                saved = self.root / name / name / "pack.json"
                self.assertEqual(load_course(saved), c)
                self.assertEqual(saved, pack.export_pack(c, self.root / name))
                self.build(name, "--format", "web")
                page = (self.root / name / "index.html").read_text(encoding="utf-8")
                data = json.loads(re.search('type="application/json">(.*?)</script>', page)[1])
                self.assertEqual(data["courses"][0]["archetype"], name)
                self.assertIn("feedback-log.json", page)
                self.assertNotIn("https://cdn", page)
                body = build_pdf.build_html(c)
                self.assertNotIn("<script>", body)
                for q in c["challenges"]:
                    self.assertLess(body.index('id="q-' + q["id"]), body.index('id="a-' + q["id"]))
                    self.assertIn(pack.KINDS[q["type"]], body)
                self.assertFalse(manage_profile.location().exists())
                p = manage_profile.default()
                manage_profile.register(p, c, saved)
                self.assertEqual(p["courses"][c["id"]]["mode"], c["mode"])
                first = c["challenges"][0]
                log = self.root / name / "feedback-log.json"
                write_json(log, {"schemaVersion": 2, "attempts": [
                    dict(id="test", courseId=c["id"], unitId=first["unitId"], challengeId=first["id"],
                         at=1, correct=False, level=1, errorTags=["测试"])]})
                self.assertEqual(feedback.diagnose(read_json(log), c)["units"][0]["errors"], 1)
                self.assertIn(first["id"], [q["id"] for q in feedback.mistake_course(c, log)["questions"]])

    def test_graph_cycle_and_foreign_edges(self):
        c = self.theory
        c["units"].reverse()
        self.assertEqual(pack.ordered_units(c)[0]["id"], "total")
        edge = {"from":"weighted", "to":"total", "relation":"contrasts-with"}
        c["graph"].append(edge)
        self.assertFalse(validate(c))
        edge["relation"] = "prerequisite"
        with self.assertRaises(ValueError):
            validate(c)
        edge.update(to="unknown", relation="extends")
        with self.assertRaises(ValueError):
            validate(c)
        c = fixture("theory-exam")
        c["units"][0]["chapter"] = "甲"
        c["units"][1]["chapter"] = "乙"
        c["units"].append(dict(c["units"][0], id="final", title="综合"))
        c["graph"].append(dict(relation="prerequisite", **{"from": "weighted", "to": "final"}))
        c["challenges"].append(dict(c["challenges"][1], id="final-test", prompt="综合题",
                                    unitId="final", stage="milestone"))
        validate(c)
        page = build_pdf.build_html(c)
        self.assertLess(page.index('id="t-weighted"'), page.index('id="t-final"'))
        self.assertEqual(page.count('id="q-final-test"'), 1)
        self.assertLess(page.index('id="t-final"'), page.index('id="q-final-test"'))

    def test_payload_and_unsafe_template_fail(self):
        for key in ["../bad.py", ".vscode/tasks.json", "sub/../../bad.py", "D:/a", "CON", "a//b"]:
            c = deepcopy(self.lab)
            c["units"][0]["payload"]["starterFiles"][key] = "TODO"
            with self.assertRaises(ValueError):
                validate(c)
        del self.lab["units"][0]["payload"]["fault_injection"]
        with self.assertRaises(ValueError):
            validate(self.lab)
        self.theory["challenges"][0]["answer"] = [True]
        with self.assertRaises(ValueError):
            validate(self.theory)

    def test_incremental_history_and_template_identity(self):
        before = pack.export_pack(self.lab, self.root)
        prior = before.read_bytes()
        new = deepcopy(self.lab)
        new["challenges"][0]["prompt"] += " 新增条件"
        with self.assertRaises(ValueError):
            changes(self.lab, new)
        self.lab["units"][0]["payload"]["starterFiles"]["stock.py"] += "\n# change"
        with self.assertRaises(ValueError):
            pack.export_pack(self.lab, self.root)
        self.assertEqual(prior, before.read_bytes())
        v1 = load_course(ROOT / "examples/probability.json")
        self.assertEqual([q["id"] for q in v1["questions"]],
                         [q["id"] for q in load_course(pack.export_pack(v1, self.root))["challenges"]])

    def test_markup_safe_math_code_and_table(self):
        hostile = "<script>document.write(1)</script>\n```python\nif n < 3:  # 小于\n    pass\n```"
        result = study_markup.compile_markup(hostile, {})
        self.assertNotIn("<script>", result)
        self.assertIn('class="keyword"', result)
        self.assertIn('class="comment"', result)
        self.assertIn('n &lt; <span class="number">3</span>', result)
        self.assertIn('role="table"', build_pdf.build_html(self.lab))
        if shutil.which("node"):
            self.assertIn("<mfrac>", build_pdf.build_html(self.theory))
        with patch.object(study_markup.shutil, "which", return_value=None):
            self.assertIn(r"\frac", build_pdf.build_html(self.theory))

    def test_extract_code_and_lines(self):
        material = self.root / "src"
        material.mkdir()
        (material / "stock.py").write_text("raise Exception('never execute')\n" + "\n"*119 + "    value = 2\n", "utf-8")
        (material / "main.rs").write_text("fn main() {}\n", "utf-8")
        report = self.root / "extraction.json"
        subprocess.run([sys.executable, "-B", str(ROOT / "scripts/extract_documents.py"), str(material),
                        "-o", str(report)], check=True, capture_output=True)
        files = {f["path"]: f for f in read_json(report)["files"]}
        self.assertEqual(files["stock.py"]["sections"][-1]["text"], "    value = 2")
        self.assertEqual(files["main.rs"]["sections"][0]["kind"], "line")
        self.lab["sources"][0].update(kind="local", path="stock.py")
        ref = self.lab["units"][0]["refs"][0]
        ref["location"] = "L120–L121"
        verify_sources(self.lab, material, report)
        ref["location"] = "第 120–122 行"
        with self.assertRaises(ValueError):
            verify_sources(self.lab, material, report)

    def test_v2_feedback_and_missing_prerequisite(self):
        a = dict(id="1", courseId="theory-exam", unitId="weighted", challengeId="vary", at=1,
                 level=1, correct=False, errorTags=["计算失误"], hintUsed=True, note="secret")
        log = {"schemaVersion":2, "attempts":[a, a, dict(a, id="2", at=2)]}
        report = feedback.diagnose(log, self.theory)
        weak = report["units"][0]
        self.assertEqual(weak["errors"], 2)
        self.assertTrue(weak["needsBreakdown"])
        self.assertEqual(weak["missingPrerequisites"], ["total"])
        self.assertNotIn("secret", str(report))
        file = self.root / "log.json"
        write_json(file, log)
        booklet = feedback.mistake_course(self.theory, file)
        self.assertEqual([q["id"] for q in booklet["questions"]], ["vary"])
        markup = build_pdf.build_html(booklet)
        self.assertIn('id="q-vary"', markup)
        self.assertNotIn('href="#t-total"', markup)
        with self.assertRaises(ValueError):
            feedback.mistake_course(self.lab, file)

    def test_legacy_backups_and_favorites(self):
        old = {"version":1,"courses":{"theory-exam":{"attempts":[],"questions":{"sum":{"wrong":True}}}}}
        report = feedback.diagnose(old, self.theory)
        self.assertEqual(old["courses"]["theory-exam"]["attempts"], [])
        self.assertTrue(report["snapshotOnly"])
        self.assertIsNone(report["units"][0]["attempts"])
        self.assertFalse(report["units"][0]["needsBreakdown"])
        log = self.root / "old.json"
        write_json(log, {"schemaVersion":2, "courseId":"theory-exam","attempts":[], "favorites":["sum"]})
        self.assertEqual(feedback.mistake_course(self.theory, log)["questions"][0]["id"], "sum")

    def test_review_contract_is_independent(self):
        (self.root / "stock.py").write_text("# simulated output for tests\n", "utf-8")
        bundle = self.root / "review"
        manifest = review.create(self.lab, self.root, ["stock.py"], bundle)
        self.assertEqual(len(manifest["files"]), 6)
        out = {k: manifest[k] for k in review.KEYS}
        out["results"] = [dict(id=r["id"], status="通过", reason="测试", fix="无",
                                evidence="stock.py 第 1 行", recheck="检查") for r in self.lab["review"]["criteria"]]
        self.assertEqual(review.assess(bundle, out)["conclusion"], "通过")
        out["results"][0]["status"] = "证据不足"
        self.assertEqual(review.assess(bundle, out)["conclusion"], "待补证")
        out["results"][1]["status"] = "失败"
        self.assertEqual(review.assess(bundle, out)["conclusion"], "需整改")
        with self.assertRaises(ValueError):
            review.assess(bundle, dict(out, snapshotId="old"))
        with self.assertRaises(ValueError):
            review.assess(bundle, dict(out, results=[out["results"][0]] * 2))
        write_json(bundle / "manifest.json", dict(manifest, specVersion="2.0"))
        with self.assertRaises(ValueError):
            review.assess(bundle, dict(out, specVersion="2.0"))
        write_json(bundle / "manifest.json", manifest)
        (bundle / "evidence/stock.py").write_text("changed", "utf-8")
        with self.assertRaises(ValueError):
            review.assess(bundle, out)
        (self.root / "sample.txt").write_text("password='placeholder'", "utf-8")
        with self.assertRaises(ValueError):
            review.create(self.lab, self.root, ["sample.txt"], self.root / "other")

    @unittest.skipUnless(os.environ.get("COURSE_REVIEW_TEST_PDF") == "1", "Use COURSE_REVIEW_TEST_PDF=1")
    def test_real_prints(self):
        for kind in pack.DOMAINS:
            self.build(kind, "--print")
            data = (self.root / kind / "review-a4.pdf").read_bytes()
            self.assertIn(b"/Outlines", data)
            self.assertIn(b"/Dest /a-", data)
        log = self.root / "feedback-log.json"
        write_json(log, {"schemaVersion":2, "courseId":"theory-exam","attempts":[], "favorites":["vary"]})
        self.build("theory-exam", "--mobile", "--export-mistakes-pdf", str(log))
        data = (self.root / "theory-exam" / "mistakes-mobile.pdf").read_bytes()
        self.assertIn(b"/Dest /a-vary", data)
        self.assertNotIn(b"/Dest /q-sum", data)


if __name__ == "__main__":
    unittest.main()
