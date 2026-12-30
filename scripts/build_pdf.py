#!/usr/bin/env python3
"""Create one offline, bookmarked PDF using a temporary, isolated Chromium profile."""
from __future__ import annotations

import argparse
from collections import defaultdict
from html import escape
from itertools import groupby
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from contextvars import ContextVar
from course_core import for_reading, load_course
from learning_pack import MODES as V2_MODES
from study_markup import CSS, render_map

MARKUP = ContextVar("markup", default={})

STYLE_FILE = Path(__file__).resolve().parents[1] / "assets" / "pdf-template" / "print.css"
PRIORITY = {"core": "核心掌握", "normal": "建议掌握", "extra": "按需了解"}
MODES = {"system": "系统复习", "exam": "考试复习", "quick": "考前速记"}
MODES.update(V2_MODES)
ORIGINS = {"original": "自编题", "excerpt": "原题节选", "adapted": "改编题"}
TYPES = {"single": "单选题", "multiple": "多选题", "short": "简答题"}


def plain(text):
    return MARKUP.get().get(text) or "<br>".join(escape(line) for line in text.splitlines())


def listing(items, tag="ol"):
    return f"<{tag}>" + "".join(f"<li>{plain(item)}</li>" for item in items) + f"</{tag}>"


def reference(ref, sources):
    source = sources[ref["source"]]
    return (f'<a href="#src-{source["id"]}">{plain(source["title"])}</a>'
            f' · {plain(ref["location"])}<br>{plain(ref["note"])}')


def source_entry(src):
    fields = [src["title"], src.get("edition"), src.get("path")]
    if src.get("accessed"):
        fields.append("访问 " + src["accessed"])
    line = " · ".join(plain(x) for x in fields if x)
    if src["kind"] == "web" and src.get("url", "").startswith(("http://", "https://")):
        url = escape(src["url"])
        line += f'<br><a href="{url}">{url}</a>'
    return f'<li id="src-{src["id"]}">{line}</li>'


def choice(i, text):
    label = chr(65 + i) if i < 26 else str(i + 1)
    return f"<strong>{label}</strong> {plain(text)}"


def render_question(q, number, sources, topics):
    options = q.get("options", [])
    if options:
        choices = "".join(f"<li>{choice(i, x)}</li>" for i, x in enumerate(options))
        choices = f'<ul class="options">{choices}</ul>'
        answer = "；".join(choice(i, options[i]) for i in q["answer"])
    else:
        choices, answer = "", plain(q["answer"])
    hints = "<br>".join(plain(h) for h in q["hints"])
    rubric = ("<p><b>自查</b> " + " · ".join(map(plain, q["rubric"])) + "</p>"
              if q.get("rubric") else "")
    citation = f'<p class="small">出处　{reference(q["ref"], sources)}</p>' if "ref" in q else ""
    topic = topics[q["topic"]]
    label = q.get("label", TYPES[q["type"]])
    task_file = f'<p>练习文件　{escape(q["file"])}</p>' if "file" in q else ""
    return f"""
    <article class="question" id="q-{q['id']}">
      <div class="kicker">练习 {number:02d}　{escape(label)} · {ORIGINS[q['origin']]}
        <a class="back" href="#t-{topic['id']}">复习 {plain(topic['title'])}</a></div>
      <p class="prompt">{plain(q['prompt'])}</p>{task_file}{choices}
      <p class="small"><b>提示</b> {hints}　<a href="#a-{q['id']}">核对答案</a></p>
      <div class="answer" id="a-{q['id']}"><p><a class="return" href="#q-{q['id']}">回看题干</a><b>参考答案</b> {answer}</p>
        <p><b>解析</b> {plain(q['explanation'])}</p>{rubric}</div>{citation}
    </article>"""


def render_topic(t, number, course_id, sources, topics):
    aliases = " · ".join(map(plain, t["aliases"]))
    related = []
    for r in t["related"]:
        label = plain(r["label"])
        if r.get("course", course_id) == course_id:
            dest = topics[r["topic"]]
            title = plain(dest["title"])
            caption = label if title in label else f"{label} · {title}"
            related.append(f'<a href="#t-{dest["id"]}">{caption}</a>')
        else:
            related.append(f'{label}（{escape(r["course"])} / {escape(r["topic"])}）')
    links = '<p class="small"><b>关联阅读</b> ' + "　".join(related) + "</p>" if related else ""
    refs = "<br>".join(reference(r, sources) for r in t["refs"])
    steps = '<h4>解题思路</h4>' + listing(t["steps"]) if t["steps"] else ""
    example = t["example"]
    if "blocks" in t:
        body = "".join(f'<h4>{escape(b["label"])}</h4><div>{plain(b["text"])}</div>'
                       for b in t["blocks"])
        for path, snippet in t["starterFiles"].items():
            body += f'<h4>{escape(path)}</h4><pre class="study-code">{escape(snippet)}</pre>'
    else:
        body = f"""<p>{plain(t['explanation'])}</p>{steps}
            <div class="example"><h4>典型例题</h4><p>{plain(example['prompt'])}</p>
            {listing(example['steps'])}<p><b>结论</b> {plain(example['answer'])}</p></div>"""
    return f"""
    <section class="topic" id="t-{t['id']}">
      <div class="kicker">知识点 {number:02d}　{PRIORITY[t['priority']]}
        <a class="back" href="#contents">返回目录</a></div>
      <h3>{plain(t['title'])}</h3>
      {f'<p class="small">{aliases}</p>' if aliases else ''}
      <p class="intro">{plain(t['intro'])}</p>
      <p><b>用在哪里</b> {plain(t['why'])}</p>
      {body}
      <div class="pitfalls"><h4>易错点</h4>{listing(t['pitfalls'], 'ul')}</div>
      {links}<p class="small"><b>资料定位</b> {refs}</p>
    </section>"""


def build_html(course, layout="a4", compact=False):
    data = for_reading(course)
    token = MARKUP.set(render_map(data))
    try:
        return _build_html(data, layout, compact)
    finally:
        MARKUP.reset(token)


def _build_html(course, layout, compact):
    sources = {s["id"]: s for s in course["sources"]}
    topics = {t["id"]: t for t in course["topics"]}
    chapters, exercises, tests = defaultdict(list), defaultdict(list), defaultdict(list)
    for t in topics.values():
        chapters[t["chapter"]].append(t)
    for q in course["questions"]:
        if q["stage"] == "topic":
            exercises[q["topic"]].append(q)
        else:
            tests[topics[q["topic"]]["chapter"]].append(q)

    title = plain(course["title"])
    toc, content = [], []
    topic_no = question_no = 0
    # In native v2 a prerequisite can cross a chapter boundary and return.
    # Preserve its authored order, keeping chapter tests at their last appearance.
    runs = ([(ch, list(items)) for ch, items in groupby(topics.values(), key=lambda t: t["chapter"])]
            if "archetype" in course else list(chapters.items()))
    for index, (chapter, group) in enumerate(runs, 1):
        toc.append(f'<p class="chapter-label"><a href="#ch-{index}">{plain(chapter)}</a></p>')
        content.append(f'<h2 class="chapter" id="ch-{index}">{plain(chapter)}</h2>')
        if len(group) > 1:
            route = " → ".join(f'<a href="#t-{t["id"]}">{plain(t["title"])}</a>' for t in group)
            content.append(f'<p class="route">本章路线　{route}</p>')
        for t in group:
            topic_no += 1
            toc.append(f'<div class="entry"><a href="#t-{t["id"]}">{topic_no:02d}　'
                       f'{plain(t["title"])}</a><b class="{t["priority"]}">{PRIORITY[t["priority"]]}</b>'
                       f'<div class="small">{plain(t["reason"])}</div></div>')
            content.append(render_topic(t, topic_no, course["id"], sources, topics))
            for q in exercises[t["id"]]:
                question_no += 1
                content.append(render_question(q, question_no, sources, topics))
        if tests[chapter] and group[-1] is chapters[chapter][-1]:
            toc.append(f'<a class="test-link" href="#test-{index}">章节自测 · {len(tests[chapter])} 题</a>')
            content.append(f'<h3 class="test" id="test-{index}">章节自测 · {plain(chapter)}</h3>')
            for q in tests[chapter]:
                question_no += 1
                content.append(render_question(q, question_no, sources, topics))

    rows = "".join(f'<tr><td>{plain(row["label"])}</td><td>{plain(row["status"])}</td>'
                   f'<td>{plain(row["note"])}</td></tr>' for row in course["coverage"])
    style = STYLE_FILE.read_text(encoding="utf-8") + CSS
    page = "mobile" if layout == "mobile" else "a4"
    return f"""<!doctype html>
    <html lang="zh-CN"><head><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>{escape(course['title'])}</title><style>{style}</style></head>
    <body class="{page}{' compact' if compact else ''}">
      <header><div class="kicker">Learning-skill　/　{plain(course['subject'])} · {MODES[course['mode']]}</div>
        <h1>{title}</h1><p>{plain(course['overview'])}</p>
        <p class="scope"><b>复习范围</b> {plain(course['scope'])}</p>
        <div class="small">{len(chapters)} 章　 /　 {topic_no} 个知识点　 /　 {question_no} 道练习</div>
      </header>
      <nav id="contents"><h2>目录与复习优先级</h2>{''.join(toc)}
        <p class="appendix"><a href="#quick">考前速查</a>　<a href="#coverage">覆盖说明</a>　
        <a href="#sources">来源索引</a></p></nav>
      {''.join(content)}
      <section class="review"><h2 id="quick">考前速查</h2>{listing(course['quick'])}
      <h2 id="coverage">覆盖说明</h2>
      <table><thead><tr><th>范围</th><th>状态</th><th>说明</th></tr></thead><tbody>{rows}</tbody></table>
      <h2 id="sources">来源索引</h2><ol>{''.join(map(source_entry, sources.values()))}</ol></section>
    </body></html>"""


def find_chrome():
    configured = os.environ.get("COURSE_REVIEW_CHROME")
    if configured:
        return shutil.which(configured)
    browsers = ["google-chrome", "chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge"]
    for name in ("Google Chrome", "Chromium", "Microsoft Edge"):
        browsers.append(f"/Applications/{name}.app/Contents/MacOS/{name}")
    for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if key in os.environ:
            for exe in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
                browsers.append(str(Path(os.environ[key]) / exe))
    return next((path for item in browsers if (path := shutil.which(item))), None)


def render(course, output, layout="a4", compact=False):
    """Verify a fresh print before atomically replacing the requested file."""
    if layout not in {"a4", "mobile"}:
        raise ValueError("layout 需为 a4 或 mobile")
    destination = Path(output).expanduser().absolute()
    if destination.suffix.lower() != ".pdf":
        raise ValueError("请指定 .pdf 输出路径")
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("未找到 Chrome/Chromium/Edge。请设置 COURSE_REVIEW_CHROME 为浏览器可执行文件路径。")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="learning-skill-pdf-") as temp:
        folder = Path(temp)
        html_path, draft = folder / "review.html", folder / "review.pdf"
        html_path.write_text(build_html(course, layout, compact), encoding="utf-8")
        command = [
            chrome, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions",
            "--disable-background-networking", "--disable-sync",
            "--no-pdf-header-footer", "--generate-pdf-document-outline",
            f"--user-data-dir={folder / 'profile'}", f"--print-to-pdf={draft}", html_path.as_uri(),
        ]
        try:
            proc = subprocess.run(command, capture_output=True, timeout=120, encoding="utf-8",
                                  errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("PDF 渲染超时，请检查浏览器或缩小单次课程范围。") from exc
        if proc.returncode or not draft.is_file():
            raise RuntimeError(f"PDF 生成失败（退出码 {proc.returncode}）{proc.stderr[-600:]}")
        data = draft.read_bytes()
        if not (data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
                and b"/Outlines" in data and b"/Dest /t-" in data and b"file:///" not in data):
            raise RuntimeError("PDF 缺少书签、内部目录或包含临时路径。请使用支持 PDF 书签的新版 Chrome。")
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
            tmp = Path(handle.name)
        try:
            tmp.write_bytes(data)
            os.replace(tmp, destination)
        finally:
            tmp.unlink(missing_ok=True)
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description="从课程 JSON 生成单一离线复习 PDF")
    parser.add_argument("course", type=Path, help="课程 JSON 文件")
    parser.add_argument("-o", "--output", required=True, type=Path, help="PDF 输出路径")
    parser.add_argument("--layout", choices=("a4", "mobile"), default="a4")
    parser.add_argument("--compact", action="store_true", help="缩减排版留白，适合考前速记")
    args = parser.parse_args(argv)
    try:
        result = render(load_course(args.course), args.output, args.layout, args.compact)
    except (ValueError, RuntimeError, OSError) as exc:
        parser.error(str(exc))
    print(f"已生成 {result}")


if __name__ == "__main__":
    main()
