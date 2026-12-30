"""Compile a standalone course, a portable pack, or a follow-up mistake booklet."""
import argparse
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import manage_profile as profile
from course_core import load_course, require, verify_bundle, validate


def choose_format(request="auto", *, urgent=False, mobile=False, offline=False,
                  printing=False, joint=False, preference="auto"):
    if request != "auto":
        return request
    if mobile or urgent or offline or printing:
        return "pdf"
    if joint:
        return "web"
    return "pdf" if preference == "pdf" else "web"


def doctor():
    import inspect_materials
    from build_pdf import find_chrome
    print(json.dumps({"python": sys.version.split()[0], "web": True, "workbench_pack": True,
                      "offline_mathml": bool(shutil.which("node")),
                      "chromium_for_pdf": bool(find_chrome()), **inspect_materials.tools()}, indent=2))


def deliver(args):
    require(args.courses, "请提供课程 JSON")
    require(not (args.printing and args.mobile), "一次请选择手机或 A4 版式")
    require(len(args.courses) == 1 or args.joint, "先确认是否联合复习，确认后加 --joint")
    require(not args.joint or len(args.courses) > 1, "联合复习需要多门课")
    if args.export_mistakes_pdf:
        from diagnose_feedback import feedback_source
        courses = [feedback_source(path) for path in args.courses]
    else:
        courses = [load_course(path) for path in args.courses]
        verify_bundle(courses)
        for c in courses:
            for warning in validate(c):
                print(f"{c['title']} · {warning}", file=sys.stderr)
    p = profile.read() if not args.private else profile.default()
    if args.deadline:
        date.fromisoformat(args.deadline)
    fmt = choose_format(args.format, urgent=args.urgent, mobile=args.mobile, offline=args.offline,
                        printing=args.printing, joint=args.joint, preference=p["preferences"].get("format"))
    require(not args.joint or fmt == "web", "联合复习使用 --format web。若要单科 PDF，请指定一门课")
    if args.export_mistakes_pdf:
        require(not args.joint and args.format in ("auto", "pdf"), "错题速查只支持单科 PDF")
        fmt = "pdf"
    if fmt == "workbench-pack":
        from learning_pack import export_pack
        result = export_pack(courses[0], args.directory)
    elif fmt == "pdf":
        layout = "mobile" if args.mobile else "a4"
        lesson = courses[0]
        if args.export_mistakes_pdf:
            from diagnose_feedback import mistake_course
            lesson = mistake_course(lesson, args.export_mistakes_pdf)
        name = "mistakes-" if args.export_mistakes_pdf else "review-"
        dest = args.directory / (name + layout + ".pdf")
        if dest.exists():
            i = 2
            while (candidate := dest.with_name(f"{dest.stem}-{i}.pdf")).exists():
                i += 1
            dest = candidate
        from build_pdf import render
        result = render(lesson, dest, layout, args.urgent or lesson["mode"] in ("quick", "sprint"))
    else:
        from build_web import render
        target = args.directory / "index.html"
        if target.exists():
            marker = r'<script id="course-data" type="application/json">(.*?)</script>'
            data = re.search(marker, target.read_text(encoding="utf-8"))
            require(data is not None and not target.is_symlink(), "目标已有其他网页，请用独立的课程输出目录")
            previous = json.loads(data[1]).get("courses", [])
            require({c["id"] for c in courses} == {c["id"] for c in previous},
                    "输出目录属于其他课程，请换用独立目录")
            from course_core import changes
            for c in courses:
                delta = changes(next(old for old in previous if old["id"] == c["id"]), c)
                require(not any(delta[k]["retired"] for k in ("topics","questions")),
                        "原课程有旧 ID 未保留，请补回历史条目或先导出进度并使用独立目录")
        result = render(courses, target, joint=args.joint,
                        title=args.title, materials_root=args.materials_root)
    if not args.private and not args.export_mistakes_pdf:
        try:
            if args.joint:
                members = sorted(c["id"] for c in courses)
                p["groups"]["+".join(members)] = {
                    "title": args.title or "联合复习", "courses": members, "output": str(result),
                    "updated": date.today().isoformat()}
            else:
                profile.register(p, courses[0], args.courses[0], output=result, deadline=args.deadline)
            profile.save(p)
        except (ValueError, OSError) as exc:
            print(f"文件已生成，未能更新本机需求表 · {exc}", file=sys.stderr)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("courses", nargs="*", type=Path)
    cli.add_argument("-d", "--directory", type=Path, default=Path("dist"))
    cli.add_argument("--format", choices=("web", "pdf", "workbench-pack", "auto"), default="auto")
    cli.add_argument("--export-mistakes-pdf", type=Path, metavar="FEEDBACK_LOG")
    cli.add_argument("--doctor", action="store_true")
    cli.add_argument("--urgent", action="store_true")
    cli.add_argument("--offline", action="store_true")
    cli.add_argument("--mobile", action="store_true")
    cli.add_argument("--print", action="store_true", dest="printing")
    cli.add_argument("--joint", action="store_true")
    cli.add_argument("--title", help="网页标题")
    cli.add_argument("--materials-root", type=Path)
    cli.add_argument("--deadline", help="单科考试日期 YYYY-MM-DD")
    cli.add_argument("--private", action="store_true", help="本次不读写全局需求表")
    args = cli.parse_args()
    if args.doctor:
        doctor()
    else:
        print(deliver(args))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc))
