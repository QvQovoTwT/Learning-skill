"""Summarise local attempts. Keep responses, notes and source files private by default."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import json
from math import ceil
from pathlib import Path

from course_core import check, for_reading, indexed, read_json, require, schema, validate, write_json


def feedback_source(path):
    """Whitelisted read-only projection of an archived workbench pack. Never republish it."""
    data = read_json(path)
    if not isinstance(data, dict) or data.get("compat") != "study-desk-v1":
        validate(data)
        return data
    require(data.get("schemaVersion") == 2, "迁移包版本需要为 2")
    rules = schema("v2.schema.json")["properties"]
    for key in ("id", "title", "mode", "graph"):
        check(data.get(key), rules[key], key)
    # Keep only verified reading fields. Existing legacy URLs lack a verified access date.
    # Preserve the title as a citation, never claim that a web source was visited.
    sources = []
    source_rule = deepcopy(schema("course.schema.json")["properties"]["sources"]["items"])
    source_rule["properties"]["id"] = rules["units"]["items"]["properties"]["id"]
    ref_rule = deepcopy(rules["units"]["items"]["properties"]["refs"]["items"])
    ref_rule["properties"]["source"] = source_rule["properties"]["id"]
    for src in data["sources"]:
        check(src, source_rule, "source")
        sources.append({k: src[k] for k in ("id", "title", "kind", "path", "edition") if k in src})
    known = indexed(sources, "来源")
    topics, questions = [], []
    for unit in data["units"]:
        for field in ("id", "title", "priority", "why_it_matters", "core_model"):
            check(unit[field], rules["units"]["items"]["properties"][field], field)
        for ref in unit["refs"]:
            check(ref, ref_rule, "ref")
            require(ref["source"] in known, "缺少迁移资料")
        pitfalls = unit["pitfalls"] or [unit["core_model"]]
        check(pitfalls, rules["units"]["items"]["properties"]["pitfalls"], "pitfalls")
        topics.append(dict(id=unit["id"], title=unit["title"], chapter=data["title"], priority=unit["priority"],
                           aliases=[], reason=unit["why_it_matters"], why=unit["why_it_matters"],
                           intro=unit["core_model"], blocks=[], example={}, starterFiles={}, steps=[],
                           refs=unit["refs"], pitfalls=pitfalls, related=[]))
    ids = indexed(topics, "单元")
    for q in data["challenges"]:
        qr = rules["challenges"]["items"]["properties"]
        for key in ("id", "unitId", "prompt", "type", "answer"):
            check(q.get(key), qr[key], key)
        require(q["unitId"] in ids, "迁移练习未关联到单元")
        if q["type"] == "single":
            check(q["options"], qr["options"], "options")
            require(isinstance(q["answer"], list) and max(q["answer"]) < len(q["options"]), "无效选项")
        else:
            require(isinstance(q["answer"], str), "缺少参考文本")
        targets = q.get("readingIds", [q["unitId"]])
        require(isinstance(targets, list) and all(t in ids for t in targets), "未知阅读主题")
        questions.append(dict(id=q["id"], prompt=q["prompt"], answer=q["answer"], topic=q["unitId"],
                              stage="topic", origin="original", type="single" if q.get("options") else "short",
                              options=q.get("options", []), explanation=str(q.get("explanation", "")),
                              hints=[str(q.get("hint", ""))], rubric=[str(x) for x in q.get("rubric", [])],
                              readingIds=targets))
    return dict(id=data["id"], title=data["title"], subject=data["title"], mode=data["mode"],
                sources=sources, graph=data["graph"], topics=topics, questions=questions,
                coverage=[dict(label=data["title"], status="迁移原题", note="按记录选题，网页出处未重新访问。")])


def observations(log, course=None):
    """Normalise v2 history and v1 final-answer snapshots without inventing timestamps."""
    require(isinstance(log, dict), "反馈需为对象")
    wanted = course["id"] if course else None
    questions = indexed(for_reading(course)["questions"], "练习") if course else {}
    units = indexed(for_reading(course)["topics"], "单元") if course else {}
    legacy = log.get("version") == 1
    favorites = set()
    if legacy:
        require(course and isinstance(log.get("courses"), dict), "v1 进度需提供对应 --course")
        state = log["courses"].get(wanted)
        require(isinstance(state, dict) and isinstance(state.get("questions"), dict), "旧进度无对应课程")
        # Recent v1 backups may also contain a full attempt history.
        source = state.get("attempts", [])
        require(isinstance(source, list), "历史记录格式无效")
        source = source.copy()
        legacy = not source
        for key, q in state["questions"].items():
            if key not in questions:
                continue
            require(isinstance(q, dict), "旧版作答格式无效")
            if q.get("favorite"):
                favorites.add(key)
            if legacy and (q.get("submitted") or q.get("wrong") or q.get("hint")):
                grade = False if q.get("wrong") else q.get("grade")
                source.append({"courseId": wanted, "unitId": questions[key]["topic"], "challengeId": key,
                               "correct": grade, "hintUsed": bool(q.get("hint"))})
    else:
        require(log.get("schemaVersion") == 2 and isinstance(log.get("attempts"), list), "需要 v2 诊断日志")
        source = log["attempts"]
        if wanted and log.get("courseId"):
            require(log["courseId"] == wanted, "反馈日志属于其他课程")
        if wanted and log.get("courseId") == wanted:
            fav = log.get("favorites", [])
            require(isinstance(fav, list) and all(isinstance(k, str) for k in fav), "收藏格式无效")
            favorites.update(k for k in fav if k in questions)
    records, seen = [], set()
    for a in source:
        require(isinstance(a, dict), "尝试记录格式无效")
        cid, unit, qid = a.get("courseId"), a.get("unitId"), a.get("challengeId")
        require(all(isinstance(x, str) and x for x in (cid, unit)), "反馈缺少课程或单元")
        if wanted and wanted != cid:
            continue
        if not legacy:
            key = a.get("id")
            require(isinstance(key, str) and key and type(a.get("at")) is int and a["at"] >= 0,
                    "反馈缺少尝试 ID 或时间")
            if (cid, key) in seen:
                continue
            seen.add((cid, key))
        require(qid is None or isinstance(qid, str), "题目 ID 无效")
        if wanted:
            require(unit in units, f"反馈包含本课程未知单元 {unit}，请核对课程版本")
            if qid:
                require(qid in questions and unit in questions[qid].get("readingIds", [questions[qid]["topic"]]),
                        f"练习 {qid} 与当前课程版本不匹配")
                if a.get("favorite"):
                    favorites.add(qid)
        level, grade = a.get("level"), a.get("correct")
        require(level is None or type(level) is int and 1 <= level <= 3, "掌握度无效")
        require(grade is None or type(grade) is bool, "作答状态无效")
        tags = a.get("errorTags", [])
        require(isinstance(tags, list) and all(isinstance(x, str) for x in tags), "错因标签无效")
        elapsed = a.get("elapsedMs")
        require(elapsed is None or type(elapsed) is int and elapsed >= 0, "用时无效")
        records.append(dict(courseId=cid, unitId=unit, challengeId=qid, level=level,
                            correct=grade, hintUsed=a.get("hintUsed") is True,
                            answerViewed=a.get("answerViewed") is True, errorTags=tags,
                            elapsedMs=elapsed if not legacy else None, at=a.get("at") if not legacy else None))
    require(records or favorites or not source, "日志未包含本课程记录")
    return sorted(records, key=lambda a: a["at"] or 0), favorites, legacy


def diagnose(log, course=None):
    rows, favorites, legacy = observations(log, course)
    groups = defaultdict(list)
    by_task = defaultdict(list)
    dependencies = defaultdict(list)
    for edge in (course or {}).get("graph", []):
        if edge["relation"] == "prerequisite":
            dependencies[edge["to"]].append(edge["from"])
    for row in rows:
        key = row["courseId"], row["unitId"]
        groups[key].append(row)
        if row["level"] is not None:
            by_task[key, row["challengeId"]].append(row["level"])
    summaries = []
    for (cid, uid), entries in groups.items():
        wrong = sum(r["correct"] is False for r in entries)
        graded = sum(r["correct"] is not None for r in entries)
        assisted = sum(r["hintUsed"] or r["level"] == 2 for r in entries)
        missing = [k for k in dependencies[uid] if (cid, k) not in groups]
        timed = [r["elapsedMs"] for r in entries if r["elapsedMs"] is not None]
        needs_split = any(by_task[(cid, uid), r["challengeId"]][-2:] == [1, 1] for r in entries)
        tags = Counter(tag for r in entries for tag in r["errorTags"])
        summaries.append(dict(courseId=cid, unitId=uid, attempts=None if legacy else len(entries),
                              graded=graded, errors=wrong, errorRate=round(wrong/graded, 4) if graded else None,
                              assisted=assisted, answerViews=None if legacy else sum(r["answerViewed"] for r in entries),
                              elapsedMs=sum(timed) if timed else None, lastLevel=entries[-1]["level"], needsBreakdown=needs_split,
                              missingPrerequisites=missing, errorTags=dict(tags.most_common())))
    summaries.sort(key=lambda t: (t["needsBreakdown"], t["lastLevel"] == 1, t["errorRate"] or 0,
                                  t["assisted"], t["errors"]), reverse=True)
    return dict(schemaVersion=2, snapshotOnly=legacy,
                limitations=["v1 仅含末次状态。次数、耗时、连续失败均不可推断。"] if legacy else [],
                units=summaries, favorites=sorted(favorites))


def mistake_course(course, feedback):
    """Select mistakes and favorites plus the weakest fifth of practised units."""
    log = read_json(feedback)
    report = diagnose(log, course)
    rows, favorites, _ = observations(log, course)
    c = deepcopy(for_reading(course))
    keys = favorites | {e["challengeId"] for e in rows if e["correct"] is False or e["level"] == 1}
    weak = [t for t in report["units"] if t["lastLevel"] in (1, 2) or t["errors"] or t["assisted"]]
    weak_ids = {t["unitId"] for t in weak[:ceil(len(report["units"])/5)]}
    weak_ids.update(e["unitId"] for e in rows if not e["challengeId"] and e["level"] == 1)
    c["questions"] = [q for q in c["questions"] if q["id"] in keys or
                      set(q.get("readingIds", [q["topic"]])) & weak_ids]
    require(c["questions"], "尚无错题、收藏或需补强的练习，未生成空 PDF")
    selected = {q["topic"] for q in c["questions"]}
    selected.update(uid for q in c["questions"] for uid in q.get("readingIds", []) if uid in weak_ids)
    c["topics"] = [t for t in c["topics"] if t["id"] in selected]
    for t in c["topics"]:
        t["related"] = [r for r in t["related"] if r["topic"] in selected]
    source_ids = {r["source"] for t in c["topics"] for r in t["refs"]}
    source_ids.update(q["ref"]["source"] for q in c["questions"] if "ref" in q)
    c["sources"] = [s for s in c["sources"] if s["id"] in source_ids]
    c["coverage"] = [dict(label=t["title"], status="复习", note=t["reason"]) for t in c["topics"]]
    c["title"] += " · 个人错题速查"
    c["scope"] = "错题、收藏题与按本课日志选出的薄弱单元"
    c["overview"] = "先独立作答，再核对题后的解析和自查点。"
    c["quick"] = [t["title"] + " · " + t["pitfalls"][0] for t in c["topics"]]
    return c


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feedback", type=Path)
    parser.add_argument("--course", type=Path, help="指定课程可检查前置依赖并筛选工作台日志")
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    result = diagnose(read_json(args.feedback), feedback_source(args.course) if args.course else None)
    if args.output:
        require(not args.output.exists(), "输出已存在，请选择新文件")
        write_json(args.output, result)
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(str(exc))
