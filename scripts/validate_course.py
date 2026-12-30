"""Cross-check portable references against the user's private source manifest."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from course_core import changes, for_reading, load_course, read_json, require, validate

_LOC = re.compile(r"(?:^|[\s·，,])(?:第\s*)?(\d+)(?:\s*[-–—至~]\s*(\d+))?\s*(页|张|段|行|章)")
_KINDS = {"页": ("page", "slide"), "张": ("slide",), "段": ("paragraph",), "行": ("line",), "章": ("chapter",)}


def material(root, source):
    parent = Path(root).resolve(strict=True)
    item = (parent / source["path"]).resolve(strict=True)
    require(parent.is_dir() and item.is_relative_to(parent) and item.is_file(),
            f"{source['id']} 资料路径越界或文件缺失")
    return item


def verify_sources(c, root=None, extracted=None):
    c = for_reading(c)
    warnings = []
    local = {s["id"]: s for s in c["sources"] if s["kind"] == "local"}
    if root:
        for src in local.values():
            material(root, src)
    if not extracted:
        if local:
            warnings.append("未传提取结果，请对照原件核对页码与内容")
        return warnings
    report = read_json(extracted)
    require(report.get("mode") == "extraction", "请提供 extract_documents.py 的输出")
    files = {item["path"]: item for item in report["files"]}
    if root:
        for src in local.values():
            path = material(root, src)
            entry = files.get(src["path"])
            require(entry is not None, f"提取报告中没有 {src['path']}")
            if entry.get("id"):
                digest = hashlib.sha256()
                with path.open("rb") as file:
                    for chunk in iter(lambda: file.read(1024 * 1024), b""):
                        digest.update(chunk)
                require(entry["id"] == "src-" + digest.hexdigest(),
                        f"{src['path']} 内容已变更，请重新提取并核对引用范围")
    coverage = " ".join(row["label"] for row in c["coverage"])
    for path, file in files.items():
        if path not in coverage:
            warnings.append(f"覆盖表中未找到 {path} · {file['status']}")
    refs = [r for t in c["topics"] for r in t["refs"]]
    refs.extend(q["ref"] for q in c["questions"] if "ref" in q)
    for ref in refs:
        if ref["source"] not in local:
            continue
        path = local[ref["source"]]["path"]
        require(path in files, f"提取结果无 {path}")
        file = files[path]
        if file["status"] == "duplicate":
            file = files[file["duplicate_of"]]
        if file["status"] != "ok":
            warnings.append(f"{path} 提取状态 {file['status']}，需人工核对")
        loc = re.sub(r"\bL(\d+)(?:[-–]L?(\d+))?", lambda m:
                     "第" + m[1] + ("-" + m[2] if m[2] else "") + "行", ref["location"])
        found = False
        for start, end, unit in _LOC.findall(loc):
            first, last = int(start), int(end or start)
            sections = [s for s in file["sections"] if s["kind"] in _KINDS[unit]]
            if not sections:
                continue
            cursor = first
            for section in sorted(sections, key=lambda s: s["start"]):
                if section["start"] <= cursor <= section["end"]:
                    cursor = section["end"] + 1
            require(0 < first <= last < cursor, f"{path} 未提取所引位置 {loc}")
            found = True
        if not found:
            warnings.append(f"需人工核对定位 · {path} · {loc}")
    return list(dict.fromkeys(warnings))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("course")
    cli.add_argument("--materials-root", type=Path)
    cli.add_argument("--extracted", type=Path)
    cli.add_argument("--previous", type=Path)
    cli.add_argument("--strict", action="store_true", help="把核对提醒视为错误")
    args = cli.parse_args()
    c = read_json(args.course)
    warnings = validate(c) + verify_sources(c, args.materials_root, args.extracted)
    if args.previous:
        print(json.dumps(changes(load_course(args.previous), c), ensure_ascii=False, indent=2))
    for warning in warnings:
        print("提醒 ·", warning)
    require(not (args.strict and warnings), "严格模式下仍有待核对项")
    c = for_reading(c)
    print(f"{c['title']} · {len(c['topics'])} 个知识点 · {len(c['questions'])} 道练习 · 结构校验通过")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc))
