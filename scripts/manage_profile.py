"""Local-only profile in the JSON subset of YAML 1.2."""
from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path

from course_core import ROOT, for_reading, load_course, norm, read_json, require, write_json


def location():
    return Path(os.environ.get("COURSE_REVIEW_HOME", "~/.course-review")).expanduser() / "profile.yaml"


def default():
    return read_json(ROOT / "assets" / "profile.example.yaml")


def read():
    path = location()
    if not path.exists():
        return default()
    try:
        p = read_json(path)
    except ValueError:
        try:
            import yaml
        except ImportError:
            raise ValueError("手写 YAML 请安装 PyYAML，或保持示例的 JSON 格式")
        try:
            p = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        except yaml.YAMLError as exc:
            raise ValueError("无法读取个人偏好，请修正 YAML 后重试") from exc
    require(isinstance(p, dict) and p.get("version") == 1 and
            all(isinstance(p.get(k), dict) for k in ("preferences", "courses", "groups")),
            "需求表格式或版本不符，未覆盖原件")
    return p


def save(p):
    path = location()
    require(not path.resolve().is_relative_to(ROOT), "请把真实需求表保存在技能工程之外")
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    write_json(path, p)


def update_preferences(p, updates):
    allowed = default()["preferences"]
    for key, val in updates.items():
        require(key in allowed, f"未知长期偏好 {key}")
        if key == "minutes_per_day":
            require(val is None or type(val) is int and 0 < val <= 1440, "每日时间请输入分钟数")
        elif key == "subjects":
            require(isinstance(val, list) and all(isinstance(v, str) for v in val), "学科应为字符串数组")
        else:
            require(type(val) is str, f"{key} 请使用文本")
        if key == "format":
            require(val in ("auto", "web", "pdf"), "格式须为 auto/web/pdf")
        if key == "mode":
            from course_core import schema
            modes = schema("v2.schema.json")["properties"]["mode"]["enum"]
            require(val in ["system", "quick", "exam", *modes], "未知课程模式")
    p["preferences"].update(updates)


def related(p, keywords):
    terms = set(norm(k) for k in keywords if k.strip())
    result = []
    for key, course in p["courses"].items():
        index = [course["title"], course["subject"], *course["keywords"]]
        hits = [t for t in index if any(w in norm(t) or norm(t) in w for w in terms)]
        if hits:
            result.append({"id": key, "title": course["title"], "matched": hits})
    return result


def register(p, c, path, *, output=None, deadline=None, status=None):
    c = for_reading(c)
    if deadline:
        date.fromisoformat(deadline)
    existing = p["courses"].get(c["id"], {})
    p["courses"][c["id"]] = {
        **existing,
        "title": c["title"], "subject": c["subject"], "file": str(Path(path).resolve()),
        "updated": date.today().isoformat(), "mode": c["mode"], "scope": c["scope"],
        "status": status or existing.get("status", "reviewing"),
        "deadline": deadline if deadline is not None else existing.get("deadline"),
        "keywords": sorted({x for t in c["topics"] for x in [t["title"], *t["aliases"]]}),
        "relations": [{"from": t["id"], **r} for t in c["topics"] for r in t["related"]],
    }
    if output:
        p["courses"][c["id"]]["output"] = str(Path(output).resolve())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("init")
    commands.add_parser("summary")
    commands.add_parser("related").add_argument("keywords", nargs="+")
    commands.add_parser("preferences").add_argument("json_file", help="只提供要长期更新的偏好字段")
    reg = commands.add_parser("register")
    reg.add_argument("course")
    reg.add_argument("--deadline")
    reg.add_argument("--status")
    commands.add_parser("lookup").add_argument("id")
    args = cli.parse_args()
    p = read()
    if args.action == "init":
        if not location().exists():
            save(p)
        print("全局需求表已就绪")
        return
    if args.action == "preferences":
        updates = read_json(args.json_file)
        require(isinstance(updates, dict), "偏好须为 JSON 对象")
        update_preferences(p, updates)
        save(p)
    elif args.action == "register":
        register(p, load_course(args.course), args.course, deadline=args.deadline, status=args.status)
        save(p)
    if args.action == "related":
        result = related(p, args.keywords)
    elif args.action == "lookup":
        result = p["courses"].get(args.id)
    else:
        result = {"preferences": p["preferences"], "courses": {
            k: {f: v.get(f) for f in ("title", "subject", "status", "deadline")}
            for k, v in p["courses"].items()}, "groups": list(p["groups"])}
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
