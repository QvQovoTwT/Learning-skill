"""Read a portable UTF-8 course. Standard-library checks also run on fresh machines."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import tempfile
import unicodedata
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"无法读取 {path} · {exc}") from exc


def atomic_text(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, encoding="utf-8",
                                     mode="w", newline="\n") as draft:
        tmp = Path(draft.name)
        draft.write(content)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_json(path, data):
    atomic_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@lru_cache(maxsize=8)
def schema(name):
    return read_json(ROOT / "schemas" / name)


def check(value, rule, name):
    """The small set of JSON Schema keywords used by the shipped schemas."""
    if "$ref" in rule:
        document, _, fragment = rule["$ref"].partition("#")
        target = schema(document)
        for component in fragment.split("/")[1:]:
            target = target[component]
        return check(value, target, name)
    if "const" in rule:
        require(type(value) is type(rule["const"]) and value == rule["const"], f"{name} 版本不支持")
        return
    if "enum" in rule:
        require(value in rule["enum"], f"{name} 选项应为 {rule['enum']}")
        return
    if "oneOf" in rule:
        matches = 0
        for branch in rule["oneOf"]:
            try:
                check(value, branch, name)
                matches += 1
            except ValueError:
                pass
        require(matches == 1, f"{name} 类型或内容无效")
        return
    kind = rule["type"]
    expected = {"array": list, "object": dict, "string": str, "integer": int, "boolean": bool}[kind]
    require(type(value) is expected, f"{name} 需要 {kind}")
    if kind == "object":
        require(len(value) >= rule.get("minProperties", 0), f"{name} 不能是空对象")
        for key in rule.get("required", []):
            require(key in value, f"{name} 缺少 {key}")
        for key, item in value.items():
            prop = rule.get("properties", {}).get(key, rule.get("additionalProperties"))
            require(prop, f"{name} 未知字段 {key}")
            check(item, prop, f"{name}.{key}")
    elif kind == "array":
        require(len(value) >= rule.get("minItems", 0), f"{name} 条目不足")
        for index, item in enumerate(value):
            check(item, rule["items"], f"{name}[{index}]")
        if rule.get("uniqueItems"):
            require(len(value) == len(set(value)), f"{name} 不允许重复")
    elif kind == "string":
        require(value.strip() and "\0" not in value and re.search(rule.get("pattern", "."), value),
                f"{name} 文本为空或格式错误")
    elif kind == "integer":
        require(value >= rule["minimum"], f"{name} 数值越界")


def indexed(items, name):
    result = {row["id"]: row for row in items}
    require(len(result) == len(items), f"{name} ID 重复")
    return result


def safe_relative(text):
    # Keep local paths portable. Never accept an input-supplied link scheme.
    path = PureWindowsPath(text)
    return (not path.anchor and not any(x.startswith(".") for x in path.parts)
            and bool(path.parts) and not re.search(r'[:*?"<>|\\\x00-\x1f]', text))


def validate_url(src):
    key = src["id"]
    check(src, schema("course.schema.json")["properties"]["sources"]["items"], "source")
    parts = urlsplit(src.get("url", ""))
    host = (parts.hostname or "").lower().rstrip(".")
    require(host and not parts.username and not parts.password and
            not re.search(r"[\s\\\x00-\x1f]", src.get("url", "")), f"{key} 需要公开网页地址")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        require("." in host and not host.endswith((".local", ".localhost", ".internal"))
                and not host.replace(".", "").isdigit(), f"{key} 非公开网址")
    else:
        require(address.is_global, f"{key} 非公开地址")
    require("accessed" in src, f"{key} 缺访问日期")
    date.fromisoformat(src["accessed"])


def for_reading(c):
    """Keep the saved course intact, adapt only the reader-facing copy."""
    if c.get("schemaVersion") == 2:
        from learning_pack import reader_view
        return reader_view(c)
    return c


def validate(c):
    require(isinstance(c, dict), "课程必须是 JSON 对象")
    if "schemaVersion" in c:
        from learning_pack import validate_pack
        return validate_pack(c)
    check(c, schema("course.schema.json"), "course")
    return validate_reader(c)


def validate_reader(c):
    topics = indexed(c["topics"], "知识点")
    sources = indexed(c["sources"], "来源")
    indexed(c["questions"], "题目")
    for key, src in sources.items():
        if src["kind"] == "web":
            validate_url(src)
        else:
            require("url" not in src and "accessed" not in src, f"{key} 网络来源请标记为 web")
        if src["kind"] == "local":
            require(safe_relative(src.get("path", "")), f"{key} 需要资料根目录下的相对路径，用 / 分隔")
        else:
            require("path" not in src, f"{key} 仅本地来源可指定文件")
    for key, topic in topics.items():
        for r in topic["refs"]:
            require(r["source"] in sources, f"{key} 缺来源 {r['source']}")
        for link in topic["related"]:
            if link.get("course", c["id"]) == c["id"]:
                require(link["topic"] in topics and link["topic"] != key, f"{key} 知识链接无效")
    seen = set()
    practice, chapters = Counter(), set()
    for q in c["questions"]:
        key, dest = q["id"], q["topic"]
        require(dest in topics, f"{key} 关联知识点不存在")
        fingerprint = (norm(q["prompt"]), tuple(sorted(norm(v) for v in q.get("options", []))))
        require(fingerprint not in seen, f"{key} 重复练习")
        seen.add(fingerprint)
        if q["origin"] != "original":
            require("ref" in q, f"{key} 应注明原题出处")
        if "ref" in q:
            source = sources.get(q["ref"]["source"])
            require(source and (q["origin"] == "original" or source["kind"] != "original"),
                    f"{key} 原题或改编题需要真实来源")
        if q["stage"] == "topic":
            practice[dest] += 1
        else:
            chapters.add(topics[dest]["chapter"])
        if q["type"] == "short":
            require(isinstance(q["answer"], str) and "rubric" in q and "options" not in q,
                    f"{key} 需要参考答案和自评要点")
        else:
            options = q.get("options", [])
            require(isinstance(q["answer"], list) and max(q["answer"]) < len(options),
                    f"{key} 正确选项应为从零起的下标数组")
            require((len(q["answer"]) == 1) == (q["type"] == "single"), f"{key} 答案数与题型不符")
            require(len(set(map(norm, options))) == len(options), f"{key} 重复选项")
    if c.get("archetype"):
        return []
    warnings = []
    for key, topic in topics.items():
        if topic["priority"] == "core":
            require(practice[key], f"{key} 缺随堂练习")
        target = 2 if topic["priority"] == "core" and c["mode"] != "quick" else 1
        if practice[key] < target:
            warnings.append(f"{key} 随堂题少于建议数量 {target}")
    for chapter in dict.fromkeys(t["chapter"] for t in c["topics"]):
        if chapter not in chapters:
            warnings.append(f"{chapter} 缺章节自测")
    return warnings


def load_course(path):
    course = read_json(path)
    validate(course)
    return course


def verify_bundle(courses):
    courses = [for_reading(c) for c in courses]
    by_course = indexed(courses, "课程")
    known = {key: indexed(c["topics"], "知识点") for key, c in by_course.items()}
    for c in courses:
        for t in c["topics"]:
            for r in t["related"]:
                target = r.get("course", c["id"])
                if target in known:
                    require(r["topic"] in known[target], f"{target} 无 {r['topic']} 主题")


def changes(previous, current):
    previous, current = for_reading(previous), for_reading(current)
    require(previous["id"] == current["id"], "更新时请保留原课程 ID")
    report = {}
    for field in ("topics", "questions", "sources"):
        before = indexed(previous[field], field)
        after = indexed(current[field], field)
        report[field] = {
            "added": sorted(after.keys() - before.keys()),
            "retired": sorted(before.keys() - after.keys()),
            "changed": sorted(k for k in after.keys() & before.keys() if after[k] != before[k])
        }
        if field == "questions":
            for k in after.keys() & before.keys():
                require(all(before[k].get(f) == after[k].get(f) for f in ("type","options","answer","topic","prompt"))
                        and before[k].get("kind", before[k]["type"]) == after[k].get("kind", after[k]["type"]),
                        f"题目 {k} 已改题干、归属或答案，请分配新 ID 以免错配答题记录")
    return report
