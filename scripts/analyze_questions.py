"""Aggregate annotated source questions, keeping duplicate copies out of the denominator."""
import argparse
import json
import math
from collections import Counter, defaultdict

from course_core import indexed, norm, read_json, require, write_json


def analyze(data):
    topics = indexed(data["topics"], "统计知识点")
    require(topics, "请先列出知识点")
    papers = defaultdict(dict)
    warnings, repeated = [], []
    for paper in data["papers"]:
        pid = paper["id"]
        require(pid and isinstance(pid, str) and paper["questions"], "请给有题目的试卷标识")
        for q in paper["questions"]:
            text = norm(q["prompt"])
            key = q.get("key") or text
            main = q["main"]
            aux = set(q.get("aux", []))
            points = q.get("points")
            require(text and main in topics and aux <= topics.keys() and main not in aux,
                    f"{pid} 题干或主辅标签无效")
            require(points is None or type(points) in (float, int) and math.isfinite(points) and points >= 0,
                    f"{pid} 无效分值")
            if key in papers[pid]:
                old = papers[pid][key]
                require(old["main"] == main and (old["points"] is None or points in (None, old["points"])),
                        f"{pid} 的重复题标注冲突，请核对或为不同小问指定不同 key")
                old["aux"].update(aux)
                if old["points"] is None:
                    old["points"] = points
                repeated.append({"paper": pid, "question": q.get("number", key)})
                continue
            papers[pid][key] = {"main": main, "aux": aux, "points": points}

    # A shared paper ID is authoritative. Equal content across IDs may be a real re-test.
    signatures, accepted, duplicates = {}, {}, {}
    for pid, questions in papers.items():
        signature = frozenset(questions)
        if signature in signatures and pid not in data.get("distinct", []):
            original = signatures[signature]
            duplicates[pid] = original
            for key, item in questions.items():
                old = accepted[original][key]
                require(old["main"] == item["main"] and (old["points"] is None or
                        item["points"] in (None, old["points"])), f"{pid} 与 {original} 内容相同但标注有冲突，请核实")
                if old["points"] is None:
                    old["points"] = item["points"]
                old["aux"].update(item["aux"])
        else:
            signatures.setdefault(signature, pid)
            accepted[pid] = questions
    if duplicates:
        warnings.append("题集完全相同的卷已折叠。若核实为独立考试，请在 distinct 列出被折叠的 ID")
    n = len(accepted)
    if n < 3:
        warnings.append("样本不足 3 套，统计仅描述已读资料，不推断命题概率")
    primary, supporting = defaultdict(set), defaultdict(set)
    count, score, unknown = Counter(), Counter(), Counter()
    for pid, questions in accepted.items():
        for q in questions.values():
            t = q["main"]
            primary[t].add(pid)
            count[t] += 1
            if q["points"] is None:
                unknown[t] += 1
            else:
                score[t] += q["points"]
            for other in q["aux"]:
                supporting[other].add(pid)

    rows, outside = [], []
    for t, spec in topics.items():
        weight = spec.get("importance", 0)
        require(type(weight) is int and 0 <= weight <= 3, f"{t} importance 范围 0–3")
        focused = bool(spec.get("focus"))
        included = spec.get("included", True)
        require(not focused or included, f"{t} 同时标为范围外与指定重点，请先澄清")
        hits = len(primary[t])
        basis = [f"主考点涉及 {hits}/{n} 套，计 {count[t]} 题" if n else "无试卷样本"]
        if count[t]:
            basis.append(f"已知合计 {score[t]:g} 分，{unknown[t]} 题分值未知")
        if supporting[t]:
            basis.append(f"另作辅助考点涉及 {len(supporting[t])} 套，不分摊分数")
        if focused:
            basis.insert(0, "指定重点")
        if not included:
            basis.insert(0, "范围外")
        if spec.get("reason"):
            basis.append(spec["reason"])
        row = dict(id=t, focus=focused, papers=sorted(primary[t]), hits=hits,
                   questions=count[t], known_points=score[t], unknown_points=unknown[t],
                   auxiliary_papers=sorted(supporting[t]), importance=weight, reason="；".join(basis))
        (rows if included else outside).append(row)
    rows.sort(key=lambda r: (r["focus"], r["hits"], r["known_points"], r["questions"],
                             len(r["auxiliary_papers"]), r["importance"]), reverse=True)
    return dict(sample_size=n, papers=list(accepted), duplicate_papers=duplicates,
                duplicate_questions=repeated, ranking=rows, outside=outside, warnings=warnings)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("annotated")
    cli.add_argument("-o", "--output")
    args = cli.parse_args()
    try:
        result = analyze(read_json(args.annotated))
        if args.output:
            write_json(args.output, result)
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise SystemExit(f"请检查试题标注 · {exc}")
