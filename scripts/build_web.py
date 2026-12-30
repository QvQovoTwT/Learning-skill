"""Compile a self-contained study site. Local links are opt-in."""
import argparse
import html
import json
import os
from copy import deepcopy
from pathlib import Path
from urllib.parse import quote

from course_core import ROOT, atomic_text, for_reading, load_course, require, verify_bundle
from inspect_materials import CODE
from study_markup import CSS, render_map
from validate_course import material

TEMPLATES = ROOT / "assets" / "web-template"
DOCUMENTS = {"." + suffix for suffix in CODE} | {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".md", ".epub",
             ".png", ".webp", ".jpg", ".jpeg", ".tiff", ".bmp"}


def render(courses, output, *, joint=False, title=None, materials_root=None):
    dest = Path(output).expanduser().absolute()
    require(dest.suffix.lower() == ".html", "网页输出文件名需以 .html 结尾")
    require(len(courses) == 1 or joint, "多门课程须先确认联合复习，再用 --joint")
    verify_bundle(courses)
    data = [deepcopy(for_reading(c)) for c in courses]
    if materials_root:
        for course in data:
            for s in course["sources"]:
                if s["kind"] == "local":
                    item = material(materials_root, s)
                    if item.suffix.lower() in DOCUMENTS:
                        rel = os.path.relpath(item, dest.parent.resolve())
                        s["href"] = quote(Path(rel).as_posix(), safe="/")
    heading = title or (courses[0]["title"] if len(data) == 1 else "联合复习")
    payload = json.dumps({"title": heading, "courses": data, "markup": render_map(data)},
                         ensure_ascii=False, separators=(",", ":"))
    for char in "<>&":
        payload = payload.replace(char, "\\u%04x" % ord(char))

    def template(filename):
        return (TEMPLATES / filename).read_text(encoding="utf-8")

    page = template("index.html").replace("<title>课程复习资料</title>", "<title>" + html.escape(heading) + "</title>")
    for marker, content in [
        ("STYLE", "<style>" + template("style.css") + CSS + "</style>"),
        ("APP", "<script>" + template("app.js") + "</script>"),
        ("DATA", '<script id="course-data" type="application/json">' + payload + "</script>"),
    ]:
        token = f"<!--COURSE_{marker}-->"
        require(page.count(token) == 1, f"模板标记缺失或重复 · {token}")
        page = page.replace(token, content)
    atomic_text(dest, page)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("courses", nargs="+")
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--joint", action="store_true")
    parser.add_argument("--title")
    parser.add_argument("--materials-root", type=Path)
    args = parser.parse_args()
    print(render([load_course(p) for p in args.courses], args.output, joint=args.joint,
                 title=args.title, materials_root=args.materials_root))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
