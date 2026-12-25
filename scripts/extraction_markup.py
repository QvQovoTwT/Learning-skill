"""Read source locations from text and ZIP-based lecture formats. No active content is rendered."""
from __future__ import annotations

import codecs
from html.parser import HTMLParser
from pathlib import PurePosixPath
import posixpath
import re
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
import zipfile


class Unavailable(Exception):
    """A missing dependency or opt-in prevents accurate conversion."""


def section(kind, n, text, title="", end=None, warnings=()):
    notices = list(warnings)
    clean = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\u200b\u202a-\u202e\u2066-\u2069\ufeff]", "", text)
    if clean != text:
        notices.append("已去除不可见控制字符，请核对原件。")
    if not clean.strip():
        notices.append("未提取到可读正文，可能是空页、图片或扫描件。")
    if "\ufffd" in clean or "(cid:" in clean:
        notices.append("检测到字符缺失，请对照原件。")
    if re.search(r"[∑∫√∂∇∏]|\\(?:frac|sum|begin|sqrt)\b", clean):
        notices.append("公式按原始文本提取，请核对符号与上下标。")
    return dict(kind=kind, start=n, end=end or n, title=title[:160],
                text=clean.strip(), warnings=list(dict.fromkeys(notices)))


def decode(data):
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("gb18030")
    if "\x00" in text:
        raise ValueError("文件含二进制内容或未知编码，请另存为 UTF-8。")
    return text


HEADING = re.compile(r"^\s*(?:#{1,6}\s+|第[一二三四五六七八九十百〇零0-9]+[篇章节]|chapter\s+\d+)", re.I)


def plain(text):
    lines = text.splitlines()
    start, title, fence = 0, "", False
    for index, line in enumerate(lines):
        if line.lstrip().startswith(("~~~", chr(96) * 3)):
            fence = not fence
        if not fence and (HEADING.search(line) or index - start >= 160):
            if index > start and any(s.strip() for s in lines[start:index]):
                yield section("line", start + 1, "\n".join(lines[start:index]), title, index)
            start = index
            if HEADING.search(line):
                title = line.strip("# \t")
    if start < len(lines) and any(s.strip() for s in lines[start:]):
        yield section("line", start + 1, "\n".join(lines[start:]), title, len(lines))


class Markup(HTMLParser):
    ignore = {"head", "script", "style", "iframe", "svg", "object", "noscript", "template", "canvas"}
    blocks = {"p", "br", "li", "ul", "pre", "div", "section", "tr", "article", "dt", "dd"}

    def __init__(self):
        super().__init__()
        self.groups = []
        self.skip = None
        self.start = 1
        self.buffer = []
        self.notes = set()

    def flush(self, end):
        text = re.sub(r"\n[ \t\r\n]*\n", "\n", "".join(self.buffer)).strip()
        if text or self.notes:
            title = text.split("\n", 1)[0]
            self.groups.append(section("line", self.start, text, title, max(self.start, end), sorted(self.notes)))
        self.buffer = []
        self.notes = set()

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        if tag in self.ignore:
            if tag in {"svg", "canvas", "object"}:
                self.notes.add("图形或嵌入对象需对照原件。")
            self.skip = tag
        elif re.fullmatch("h[1-6]", tag):
            line = self.getpos()[0]
            self.flush(line - 1)
            self.start = line
        elif tag in self.blocks:
            self.buffer.append("\n")
        elif tag in ("th", "td"):
            self.buffer.append("\t")
        elif tag in ("img", "image", "math"):
            self.notes.add("插图或数学标记需对照原件。")
            self.buffer.append(dict(attrs).get("alt") or "")

    def handle_endtag(self, tag):
        if tag == self.skip:
            self.skip = None
        elif not self.skip and (tag in self.blocks or re.fullmatch("h[1-6]", tag)):
            self.buffer.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.buffer.append(data)


def markup(text):
    html = Markup()
    html.feed(text)
    html.close()
    html.flush(max(1, len(text.splitlines())))
    return html.groups


def tag(node):
    return node.tag.rsplit("}", 1)[-1]


def target(base, ref):
    parts = urlsplit(ref)
    if parts.scheme or parts.netloc:
        raise ValueError("不读取外部资源。")
    path = unquote(parts.path)
    name = posixpath.normpath(posixpath.join(posixpath.dirname(base), path.lstrip("/")) if not path.startswith("/") else path[1:])
    if name.startswith(("../", "/")) or "\\" in name or name == "..":
        raise ValueError("资料包中的路径不符合内部引用规则。")
    return name


class Archive:
    def __init__(self, archive):
        self.archive = archive
        self.remaining = 128 * 1024 ** 2
        if len(archive.infolist()) > 25000:
            raise ValueError("资料包文件数量过多，请拆分。")

    def read(self, name):
        entry = self.archive.getinfo(name)
        if entry.flag_bits & 1:
            raise Unavailable("文件有密码，请提供可读取的副本。")
        if entry.file_size > min(self.remaining, 32 * 1024 ** 2):
            raise ValueError("资料包的正文过大，请拆分。")
        self.remaining -= entry.file_size
        return self.archive.read(entry)

    def xml(self, name):
        data = self.read(name)
        if re.search(br"<!\s*(?:ENTITY|DOCTYPE)\b", data.replace(b"\0", b""), re.I):
            raise ValueError("不解析含自定义实体或外部声明的 XML。")
        return ET.fromstring(data)


def risks(node):
    kinds = {tag(n) for n in node.iter()}
    notes = []
    if kinds & {"drawing", "blip", "pic", "pict", "object", "graphicFrame", "chart", "oleObj", "altChunk"}:
        notes.append("含图表或嵌入对象，仅提取可读文字，请核对原件。")
    if kinds & {"oMath", "oMathPara", "vertAlign"}:
        notes.append("含公式或上下标，纯文本可能丢失排版。")
    return notes


def paragraph(node):
    tokens = {"tab": "\t", "br": "\n", "cr": "\n"}
    return "".join((n.text or "") if tag(n) == "t" else tokens.get(tag(n), "") for n in node.iter()).strip()


def docx(book):
    doc = book.xml("word/document.xml")
    body = next(x for x in doc if tag(x) == "body")
    title, index = "", 0
    for block in body:
        if tag(block) == "tbl":
            first = index + 1
            rows = []
            for row in block:
                if tag(row) == "tr":
                    cells = []
                    for cell in row:
                        if tag(cell) == "tc":
                            paras = [p for p in cell.iter() if tag(p) == "p"]
                            index += len(paras)
                            cells.append(" ".join(paragraph(p) for p in paras))
                    rows.append("\t".join(cells))
            if index >= first:
                yield section("paragraph", first, "\n".join(rows), title, index, risks(block))
            continue
        for para in (x for x in block.iter() if tag(x) == "p"):
            index += 1
            text, notes = paragraph(para), risks(para)
            style = next((s for s in para.iter() if tag(s) == "pStyle"), None)
            if (style is not None and re.search("heading|标题", " ".join(style.attrib.values()), re.I)) or HEADING.match(text):
                title = text
            if text or notes:
                yield section("paragraph", index, text, title, warnings=notes)


def pptx(book):
    root = "ppt/presentation.xml"
    rel = book.xml("ppt/_rels/presentation.xml.rels")
    refs = {r.get("Id"): r.get("Target") for r in rel if r.get("TargetMode") != "External"}
    order = [n for n in book.xml(root).iter() if tag(n) == "sldId"]
    for number, slide in enumerate(order, 1):
        try:
            rid = next(v for k, v in slide.attrib.items() if k.endswith("}id"))
            page = book.xml(target(root, refs[rid]))
        except (KeyError, StopIteration, ET.ParseError, ValueError):
            yield section("slide", number, "", warnings=["幻灯片引用丢失或损坏。"])
            continue
        rows = [paragraph(p) for p in page.iter() if tag(p) == "p"]
        rows = [line for line in rows if line]
        result = section("slide", number, "\n".join(rows), rows[0] if rows else "", warnings=risks(page))
        if page.get("show") in ("0", "false"):
            result["warnings"].append("源文件中此页被隐藏。")
        yield result


def epub(book):
    container = book.xml("META-INF/container.xml")
    opf = next(n.get("full-path") for n in container.iter() if tag(n) == "rootfile")
    doc = book.xml(opf)
    refs = {n.get("id"): n.get("href") for n in doc.iter() if tag(n) == "item"}
    spine = [n.get("idref") for n in doc.iter() if tag(n) == "itemref"]
    for number, key in enumerate(spine, 1):
        try:
            member = target(opf, refs[key])
            pages = markup(decode(book.read(member)))
        except (ValueError, KeyError, TypeError):
            yield section("chapter", number, "", warnings=["章节丢失、编码不支持或引用外部内容。"])
            continue
        text = "\n".join(p["text"] for p in pages)
        notes = [n for p in pages for n in p["warnings"]]
        part = section("chapter", number, text, pages[0]["title"] if pages else "", warnings=notes)
        part["member"] = PurePosixPath(member).as_posix()
        yield part


def office_or_epub(path, fmt):
    with zipfile.ZipFile(path) as archive:
        book = Archive(archive)
        reader = epub if fmt == "epub" else (docx if fmt in ("docx", "docm") else pptx)
        yield from reader(book)
