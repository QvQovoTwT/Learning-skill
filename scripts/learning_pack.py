"""Learning-skill v2 authoring, validation, reader adapter and portable course packs."""
from copy import deepcopy
from pathlib import Path
import ntpath
import re

from course_core import (changes, check, indexed, load_course, require, safe_relative,
                         schema, validate, validate_reader, write_json)


# A label belongs to its domain. Missing sections are never filled with sample prose.
DOMAINS = {
    "theory-exam": ("理论应试", {
        "assumptions": "适用前提", "derivation_steps": "推导步骤",
        "worked_example": "例题与检验", "counter_examples": "反例"}),
    "engineering-project": ("工程实战", {
        "architecture_flow": "数据流与接口", "env_deps": "运行前提",
        "minimal_runnable": "最小实践目标", "fault_injection": "故障与变式"}),
    "literature-research": ("文献精读", {
        "research_question": "研究问题", "core_claims": "核心论点",
        "methodology": "方法与基线", "evidence_and_metrics": "证据与指标",
        "limitations": "局限性"}),
    "skill-practice": ("技能训练", {
        "context_triggers": "适用情境", "principle": "原则",
        "good_vs_bad_cases": "正反案例", "action_checklist": "行动清单"}),
}
KINDS = {
    "single": "单选", "multiple": "多选", "short": "简答",
    "cloze_proof": "推导填空", "rubric_problem": "分步解题",
    "code_task": "编程任务", "debug_diagnosis": "故障定位", "design_tradeoff": "方案取舍",
    "claim_evidence_audit": "证据核查", "cross_paper_matrix": "文献对比",
    "reproduction_proposal": "复现设计", "scenario_simulation": "情境模拟",
    "self_critique_rubric": "行为自评", "real_world_mission": "实践任务",
}
MODES = {"systematic": "系统学习", "diagnostic": "诊断补弱", "sprint": "考前速记",
         "milestone-driven": "项目推进", "comparative-synthesis": "对比综合"}
LINKS = {"prerequisite": ("下一步", "先修"), "extends": ("延伸", "基础"),
         "contrasts-with": ("对照", "对照"), "applies-to": ("应用", "用到")}
STAGES = {"unit": "单元练习", "diagnostic": "前置诊断",
          "milestone": "里程碑", "spaced-variant": "间隔变式"}


def ordered_units(c):
    """Stable topological order, independent of non-prerequisite reference cycles."""
    units = indexed(c["units"], "单元")
    deps = {key: set() for key in units}
    seen = set()
    for e in c["graph"]:
        a, b, rel = e["from"], e["to"], e["relation"]
        require(a in units and b in units and a != b, f"错误的关联 {a} → {b}")
        require((a, b, rel) not in seen, f"重复的关联 {a} → {b}")
        seen.add((a, b, rel))
        if rel == "prerequisite":
            deps[b].add(a)
    out = []
    while deps:
        available = [k for k, parents in deps.items() if not parents]
        require(available, "前置依赖存在环")
        for key in available:
            out.append(units[key])
            del deps[key]
        for parents in deps.values():
            parents.difference_update(available)
    return out


def _reserved(path):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(path)
    from pathlib import PureWindowsPath
    return PureWindowsPath(path).is_reserved()


def _starter(path):
    parts = path.split("/")
    return (safe_relative(path) and not re.search(r"[\x00-\x1f]", path)
            and all(s and not s.startswith(".") and not s.endswith((".", " "))
                    and not _reserved(s) for s in parts))


def validate_pack(c):
    check(c, schema("v2.schema.json"), "pack")
    require(not _reserved(c["id"]), "课程 ID 不能用系统设备名")
    units = indexed(ordered_units(c), "单元")
    challenges = indexed(c["challenges"], "练习")
    expected = DOMAINS[c["archetype"]][1]
    practised = set()
    for key, unit in units.items():
        p = unit["payload"]
        require(all(link["course"] != c["id"] for link in unit.get("related", [])),
                f"{key} 同课程关系请使用 graph")
        for field in expected:
            require(isinstance(p.get(field), (str, list)), f"{key} 缺少领域字段 {field}")
        for field, value in p.items():
            require(field == "starterFiles" or isinstance(value, (str, list)),
                    f"{key}.{field} 需要文本或文本数组")
        files = p.get("starterFiles", {})
        require(isinstance(files, dict) and all(_starter(path) for path in files),
                f"{key} 练习路径需为安全的项目内相对路径")
        require(len(files) == len(set(path.casefold() for path in files)), f"{key} 练习路径大小写冲突")
    for key, task in challenges.items():
        unit = units.get(task["unitId"])
        require(unit, f"{key} 缺少对应单元")
        practised.add(task["unitId"])
        if task["type"] not in ("single", "multiple"):
            require(task.get("rubric"), f"{key} 需要可执行的评分要点")
        if "file" in task or task["type"] == "code_task":
            require(task.get("file") in unit["payload"].get("starterFiles", {}),
                    f"{key} 练习必须指向本单元已有的 starterFiles")
        if "variantOf" in task:
            origin = challenges.get(task["variantOf"])
            require(origin and origin["unitId"] == task["unitId"] and origin is not task,
                    f"{key} 缺少原始题目或归属不一致")
    require(practised == units.keys(), "每个精修单元需至少一项可验收练习")
    if "review" in c:
        rules = c["review"]
        require(set(rules["units"]) <= units.keys(), "验收范围含未知单元")
        indexed(rules["criteria"], "验收标准")
        indexed(rules["cases"], "验收案例")
        require(any(row["required"] for row in rules["criteria"]), "验收至少需一项必过标准")
    return validate_reader(reader_view(c))


def reader_view(c):
    """Reuse the v1 shell, controls, storage IDs and bookmarks for all domains."""
    domain, fields = DOMAINS[c["archetype"]]
    result = {k: c[k] for k in ("id", "title", "mode", "sources", "archetype")}
    result.update(subject=c.get("subject", domain), scope=c.get("scope", c["title"]),
                  overview=c.get("overview", c["title"]), topics=[], questions=[])
    links = {u["id"]: [] for u in c["units"]}
    for e in c["graph"]:
        a, b = e["from"], e["to"]
        forward, backward = LINKS[e["relation"]]
        links[a].append({"topic": b, "label": forward})
        links[b].append({"topic": a, "label": backward})
    for u in ordered_units(c):
        payload = u["payload"]
        blocks = []
        if "skip" in u:
            blocks.append({"label": "本次暂缓", "text": u["skip"]})
        for field in dict.fromkeys([*fields, *payload]):
            if field == "starterFiles":
                continue
            value = payload[field]
            blocks.append({"label": fields.get(field, field), "text":
                          value if isinstance(value, str) else "\n".join(f"{i}. {s}" for i, s in enumerate(value, 1))})
        result["topics"].append(dict(
            id=u["id"], title=u["title"], chapter=u.get("chapter", domain),
            aliases=u.get("aliases", []), priority=u["priority"], reason=u.get("reason", u["why_it_matters"]),
            intro=u["core_model"], why=u["why_it_matters"], explanation="", steps=[], blocks=blocks,
            example={"prompt": "", "steps": [], "answer": ""}, starterFiles=payload.get("starterFiles", {}),
            pitfalls=u["pitfalls"], related=links[u["id"]] + u.get("related", []), refs=u["refs"]))
    for q in c["challenges"]:
        kind = q["type"]
        phase = q.get("stage", "unit")
        result["questions"].append({
            **{k: q[k] for k in ("id", "prompt", "answer", "explanation", "rubric", "ref", "options", "file") if k in q},
            "origin": q.get("origin", "original"), "type": kind if kind in ("single", "multiple") else "short",
            "hints": [q["hint"]], "topic": q["unitId"], "kind": kind, "label": STAGES[phase] + " · " + KINDS[kind],
            "stage": "chapter" if phase == "milestone" else "topic"})
    result["quick"] = c.get("quick") or [t["intro"] for t in result["topics"]]
    result["coverage"] = c.get("coverage") or [
        {"label": s.get("path", s["title"]), "status": "自编" if s["kind"] == "original" else "已列来源",
         "note": s["title"]} for s in c["sources"]]
    return result


def from_v1(c):
    """Preserve v1 examples and answers when packaging an older theory course."""
    if c.get("schemaVersion") == 2:
        return deepcopy(c)
    pack = {k: deepcopy(c[k]) for k in ("id", "title", "subject", "scope", "overview", "sources", "quick", "coverage")}
    pack.update(schemaVersion=2, archetype="theory-exam", units=[], challenges=[], graph=[],
                mode={"system": "systematic", "exam": "diagnostic", "quick": "sprint"}[c["mode"]])
    for t in c["topics"]:
        example = t["example"]
        pack["units"].append({
            **{k: t[k] for k in ("id", "title", "chapter", "aliases", "priority", "reason", "pitfalls", "refs")},
            "why_it_matters": t["why"], "core_model": t["intro"],
            "payload": {"assumptions": t["explanation"], "derivation_steps": t["steps"] or [t["explanation"]],
                        "worked_example": [example["prompt"], *example["steps"], example["answer"]],
                        "counter_examples": t["pitfalls"]}})
        for link in t["related"]:
            edge = {"from": t["id"], "to": link["topic"], "relation": "extends"}
            if link.get("course", c["id"]) == c["id"] and edge not in pack["graph"]:
                pack["graph"].append(edge)
            elif link.get("course", c["id"]) != c["id"]:
                pack["units"][-1].setdefault("related", []).append(deepcopy(link))
    for q in c["questions"]:
        pack["challenges"].append({
            **{k: v for k, v in q.items() if k not in ("topic", "stage", "hints")},
            "unitId": q["topic"], "stage": "milestone" if q["stage"] == "chapter" else "unit",
            "hint": "\n".join(q["hints"])})
    return pack


def export_pack(c, directory):
    pack = from_v1(c)
    validate(pack)
    require(len(pack["id"]) <= 64, "工作台课程 ID 最长 64 个字符")
    base = Path(directory).expanduser().resolve()
    target = base / pack["id"] / "pack.json"
    require(target.resolve() == target and not target.is_symlink(), "课程包输出不能通过链接重定向")
    if target.exists():
        previous = load_course(target)
        require(previous.get("schemaVersion") == 2, "目标已有其他格式，请换用新目录")
        diff = changes(previous, pack)
        require(not any(delta["retired"] for delta in diff.values()), "增量包缺少旧 ID，请从上一版继续更新")
        old = indexed(previous["units"], "单元")
        for unit in pack["units"]:
            before = old.get(unit["id"], {}).get("payload", {}).get("starterFiles", {})
            require(before.items() <= unit["payload"].get("starterFiles", {}).items(),
                    "已有模板发生变更，请为新练习分配独立文件")
    pack["units"] = ordered_units(pack)
    import json
    require(len(json.dumps(pack, indent=2, ensure_ascii=False).encode()) < 12 * 1024 * 1024,
            "课程包超过 12 MiB，请外置原件并按主题分包")
    write_json(target, pack)
    return target
