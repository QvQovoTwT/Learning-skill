"""Small, non-HTML Markdown subset for the web and PDF, compiled offline."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import re
import shutil
import subprocess

from course_core import ROOT

KATEX = ROOT / "assets" / "katex" / "katex.min.js"
MATHTEXT = re.compile(r"\$\$(.+?)\$\$|\$([^\n$]+?)\$")
INLINE = re.compile(r"`([^`\n]+)`|\*\*([^*\n]+)\*\*|\$\$(.+?)\$\$|\$([^\n$]+?)\$")
FENCE = re.compile(r"^```([\w+#.-]*)\s*\n(.*?)^```[ \t]*$", re.M | re.S)
TOKEN = re.compile(
    r'''(?P<comment>#[^\n]*|//[^\n]*)|(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')'''
    r"|\b(?P<keyword>def|fn|func|let|mut|int|for|in|return|if|else|elif|import|from|as|assert|class|"
    r"while|with|try|except|raise|function|const|true|false|True|False|None|self|pub|match|use|"
    r"async|await|struct|void|new|break|continue)\b|\b(?P<number>\d+(?:\.\d+)?)\b")
CSS = """
.study-code{white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4;padding:1em;background:#f4f6f7;
  border-radius:5px;color:#213949;font-family:Consolas,monospace;font-size:.92em;line-height:1.55}
.study-code .keyword{color:#713098;font-weight:600}.study-code .number{color:#985314}
.study-code .comment{color:#526a5b}.study-code .string{color:#055f83}
.study-inline{background:#edf1f1;color:#254658;padding:0 .2em;font-family:Consolas,monospace}
.study-table{display:table;width:100%;border-collapse:collapse;white-space:normal;margin:.6em 0}
.study-table>span{display:table-row}.study-table>span:first-child{background:#edf1f1;font-weight:bold}
.study-table>span>span{display:table-cell;padding:.35em;border:1px solid #dfe4ea;overflow-wrap:anywhere}
.katex math{font-family:"Cambria Math",math;font-size:1.05em}.katex math[display=block]{margin:.6em 0}
@media print{.study-code{font-size:.84em}.study-table>span{break-inside:avoid}.katex{break-inside:avoid}}
"""


def mathml(entries):
    """No client scripts, no external fonts. KaTeX only sees the JSON from stdin."""
    if not entries or not KATEX.exists() or not shutil.which("node"):
        return {}
    action = """
    const katex = require(process.argv[1]);
    const input = JSON.parse(require("fs").readFileSync(0,'utf-8'));
    process.stdout.write(JSON.stringify(input.map(([formula,displayMode]) => {
      try { return katex.renderToString(formula, {displayMode,output:"mathml",trust:false,
        throwOnError:true,strict:"error",maxExpand:250,maxSize:20}); }
      catch { return null; }
    })));
    """
    try:
        proc = subprocess.run([shutil.which("node"), "-e", action, str(KATEX)], timeout=15,
                              input=json.dumps(entries).encode(), capture_output=True, check=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        values = json.loads(proc.stdout.decode("utf-8"))
        return dict(zip(entries, values))
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def code(text, lang):
    parts = []
    offset = 0
    if lang not in ("text", "ascii", ""):
        for m in TOKEN.finditer(text):
            parts.append(escape(text[offset:m.start()]))
            parts.append(f'<span class="{m.lastgroup}">{escape(m[0])}</span>')
            offset = m.end()
    parts.append(escape(text[offset:]))
    return '<span class="study-code" style="display:block">' + "".join(parts) + "</span>"


def compile_markup(text, formulas):
    def inline(row):
        out, cursor = [], 0
        for match in INLINE.finditer(row):
            out.append(escape(row[cursor:match.start()]))
            if match[1]:
                out.append('<code class="study-inline">' + escape(match[1]) + '</code>')
            elif match[2]:
                out.append("<strong>" + escape(match[2]) + "</strong>")
            else:
                key = (match[3] or match[4], bool(match[3]))
                out.append(formulas.get(key) or '<code class="study-inline">' + escape(match[0]) + "</code>")
            cursor = match.end()
        out.append(escape(row[cursor:]))
        return "".join(out)

    def cells(row):
        return [s.strip() for s in row.strip().strip("|").split("|")]

    def body(value):
        out = []
        rows = value.split("\n")
        i = 0
        while i < len(rows):
            line = rows[i]
            if ("|" in line and i + 1 < len(rows) and "|" in rows[i + 1]
                    and len(cells(line)) == len(cells(rows[i+1]))
                    and all(re.fullmatch(r":?-{3,}:?", s) for s in cells(rows[i+1]))):
                table = [line]
                i += 2
                while i < len(rows) and "|" in rows[i] and len(cells(line)) == len(cells(rows[i])):
                    table.append(rows[i])
                    i += 1
                out.append('<span role="table" class="study-table">' + "".join(
                    '<span role="row">' + "".join('<span role="cell">' + inline(s) + '</span>'
                    for s in cells(r)) + '</span>' for r in table) + '</span>')
            else:
                out.append(inline(line))
                i += 1
        return "<br>".join(out)

    parts, offset = [], 0
    for m in FENCE.finditer(text):
        parts.extend([body(text[offset:m.start()]), code(m[2].rstrip("\n"), m[1])])
        offset = m.end()
    parts.append(body(text[offset:]))
    return "".join(parts)


def render_map(data):
    texts = set()

    def gather(obj):
        if isinstance(obj, dict):
            for value in obj.values():
                gather(value)
        elif isinstance(obj, list):
            for value in obj:
                gather(value)
        elif isinstance(obj, str) and any(x in obj for x in ("$", "`", "**", "|")):
            texts.add(obj)

    gather(data)
    formulas = mathml(sorted({(m[1] or m[2], bool(m[1])) for text in texts
                              for m in MATHTEXT.finditer(FENCE.sub("", text))
                              if len(m[0]) <= 4096}))
    return {text: compile_markup(text, formulas) for text in sorted(texts)}
