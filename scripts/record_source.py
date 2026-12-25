"""Record an actually read public source. Does not fetch a page or infer access."""
import argparse
from datetime import date
from pathlib import Path

from course_core import read_json, require, validate_url, write_json


def record(output, key, title, url, scope, edition=None):
    today = date.today().isoformat()
    source = {"id": key, "title": title, "kind": "web", "url": url, "accessed": today}
    if edition:
        source["edition"] = edition
    validate_url(source)
    require(title.strip() and scope.strip(), "标题和已读范围不能为空")
    require(output.suffix.lower() == ".json", "来源记录须为独立 JSON 文件")
    log = read_json(output) if output.exists() else {"version":1, "readings":[]}
    require(isinstance(log, dict) and log.get("version") == 1 and type(log.get("readings")) is list,
            "已有文件不是阅读记录")
    item = {"source": source, "location": scope}
    for old in log["readings"]:
        if old["source"]["id"] == key:
            require(old["source"]["url"] == url, "同一 ID 对应了不同的链接，请更换 ID")
    if item not in log["readings"]:
        log["readings"].append(item)
        write_json(output, log)
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--read", required=True, help="实际已读的章节、页段、时间段或目录")
    parser.add_argument("--edition")
    parser.add_argument("-o", "--output", type=Path, default=Path("work/readings.json"))
    args = parser.parse_args()
    try:
        print(record(args.output, args.id, args.title, args.url, args.read, args.edition)["accessed"])
    except (KeyError, OSError, ValueError) as exc:
        raise SystemExit(str(exc))
