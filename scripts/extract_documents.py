"""Produce local, provenance-preserving review sections. Raw output belongs outside version control."""
from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET
import zipfile
import zlib

from extraction_legacy import legacy
from extraction_markup import Unavailable, decode, markup, office_or_epub, plain, section
from inspect_materials import CODE, PICTURES, parser, run, windows_ocr


def invoke(name, *args, timeout=90):
    binary = shutil.which(name)
    if not binary:
        raise Unavailable(f"未找到 {name}，请使用带文字层的副本或补齐本地工具。")
    result = subprocess.run([binary, *map(str, args)], capture_output=True, stdin=subprocess.DEVNULL,
                            timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        if name == "tesseract":
            raise Unavailable("OCR 未成功，请核对 Tesseract 语言包和图片格式。")
        raise ValueError(f"{name} 返回错误，请检查原件是否损坏或受密码保护。")
    return result.stdout.decode("utf-8", errors="replace")


def windows_language(lang, available):
    # Windows selects a single recognizer. Respect request order, never guess a different language.
    aliases = {"chi_sim": "zh-hans", "chi_tra": "zh-hant", "eng": "en", "jpn": "ja",
               "kor": "ko", "fra": "fr", "deu": "de", "ita": "it", "spa": "es",
               "por": "pt", "rus": "ru", "ara": "ar"}
    for token in lang.lower().split("+"):
        prefix = aliases.get(token, token.replace("_", "-"))
        for tag in available:
            if tag.lower() == prefix or tag.lower().startswith(prefix + "-"):
                return tag
    return None


def recognize(path, args):
    # Tesseract can also consume *lists* of input paths. Only pass actual raster
    # images, never a text file that happens to be named "*.png".
    with path.open("rb") as image:
        head = image.read(16)
    if not (head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"BM", b"II*\0", b"MM\0*"))
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")):
        raise ValueError("图片文件头不匹配，请重新导出 PNG 或 JPEG。")
    if args.tools["tesseract"]:
        return invoke("tesseract", path, "stdout", "-l", args.ocr_lang, "--dpi", "200"), "Tesseract OCR"
    tag = windows_language(args.ocr_lang, args.tools["windows_ocr_languages"])
    if not tag:
        raise Unavailable("未找到 Tesseract 或匹配的 Windows OCR，请核对本地语言包及工具清单。")
    result = windows_ocr("-ImagePath", path.absolute(), "-Language", tag)
    if result.returncode == 3:
        raise ValueError("图片超过 Windows OCR 尺寸上限或 3600 万像素，请缩小图片或分块。")
    if result.returncode:
        raise Unavailable("Windows OCR 无法识别，请核对语言包、图片格式及本机脚本运行限制。")
    text = result.stdout.decode("utf-8", errors="replace")
    # The Chinese recognizer separates individual Han characters with spaces.
    if tag.lower().startswith("zh"):
        text = re.sub(r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])", "", text)
    return text, f"Windows OCR（{tag}）"


def scan_pdf(path, number, args):
    with tempfile.TemporaryDirectory(prefix="review-page-") as temp:
        out = Path(temp) / "page"
        invoke("pdftoppm", "-f", number, "-l", number, "-singlefile", "-scale-to", "2400", "-png", path, out)
        return recognize(out.with_suffix(".png"), args)


def pdf_pages(path, interval):
    first, last = interval or (1, None)
    if shutil.which("pdftotext"):
        span = ["-f", first, "-l", last] if last else []
        raw = invoke("pdftotext", "-layout", "-enc", "UTF-8", *span, path, "-", timeout=180)
        pages = raw.split("\f")
        if pages and not pages[-1].strip() and "\f" in raw:
            pages.pop()
        yield from enumerate(pages, first)
        return
    try:
        from pypdf import PdfReader
    except ImportError:
        if shutil.which("pdfinfo"):
            count = re.search(r"^Pages:\s*(\d+)", invoke("pdfinfo", path), re.MULTILINE)
            if count:
                for i in range(first, min(last or int(count[1]), int(count[1])) + 1):
                    yield i, ""
                return
        raise Unavailable("需 Poppler 的 pdftotext 或可选 Python 包 pypdf。") from None
    try:
        reader = PdfReader(path)
        for i in range(first - 1, min(last or len(reader.pages), len(reader.pages))):
            yield i + 1, reader.pages[i].extract_text() or ""
    except Exception as exc:
        raise ValueError("pypdf 无法读取这份 PDF，请检查文件或导出可读副本。") from exc


def pdf(path, args):
    for number, raw in pdf_pages(path, args.pages):
        notices = []
        if len("".join(raw.split())) < 10 or "\ufffd" in raw or "(cid:" in raw:
            if args.ocr:
                try:
                    recognized, engine = scan_pdf(path, number, args)
                    if len(recognized.strip()) > len(raw.strip()) or "\ufffd" in raw or "(cid:" in raw:
                        if recognized.strip():
                            raw = recognized
                            notices.append(f"使用 {engine}，请核对原图中的数字、公式与专有名词。")
                    if not notices:
                        notices.append(f"{engine} 未改善短文本，请对照原页。")
                except (Unavailable, OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    notices.append(str(exc) if isinstance(exc, (Unavailable, ValueError)) else "OCR 失败，请核对原页。")
            else:
                notices.append("文字较少或识别异常，检查原页，必要时启用 --ocr。")
        first = next((line.strip() for line in raw.splitlines() if line.strip()), "")
        yield section("page", number, raw, first, warnings=notices)


def sections(path, fmt, args):
    if fmt == "pdf":
        yield from pdf(path, args)
    elif fmt in PICTURES:
        if not args.ocr:
            raise Unavailable("图片需逐张核对，或使用 --ocr 启用本地 OCR。")
        text, engine = recognize(path, args)
        yield section("image", 1, text, warnings=[f"{engine} 结果需与原图核对。"])
    elif fmt in {"doc", "ppt"} and not zipfile.is_zipfile(path):
        yield from legacy(path, fmt, args.legacy_convert)
    elif fmt in CODE:
        if path.stat().st_size > 32 * 1024 ** 2:
            raise ValueError("单份源码超过 32 MiB，请按模块拆分。")
        lines = decode(path.read_bytes()).splitlines()
        for start in range(0, len(lines), 120):
            block = lines[start:start+120]
            row = section("line", start + 1, "\n".join(block), end=start + len(block))
            # Preserve alignment and indentation, even at a block boundary.
            row["text"] = "\n".join(block).replace("\x00", "")
            yield row
    elif fmt in {"txt", "md", "markdown", "html", "htm", "xhtml"}:
        if path.stat().st_size > 32 * 1024 ** 2:
            raise ValueError("单份纯文本超过 32 MiB，请按章节拆分。")
        text = decode(path.read_bytes())
        if fmt in {"txt", "md", "markdown"}:
            yield from plain(text)
        else:
            yield from markup(text)
    else:
        yield from office_or_epub(path, {"doc": "docx", "ppt": "pptx"}.get(fmt, fmt))


def extract(report, source, args):
    root = source if source.is_dir() else source.parent
    if not re.fullmatch(r"[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+)*", args.ocr_lang):
        raise ValueError("OCR 语言应为语言包名，例如 chi_sim+eng。")
    if args.pages:
        match = re.fullmatch(r"([1-9]\d*)-([1-9]\d*)", args.pages)
        if not match or int(match[1]) > int(match[2]) or not source.is_file() or source.suffix.lower() != ".pdf":
            raise ValueError("--pages 仅适用于单份 PDF，请用 1-12 这样的页段。")
        args.pages = tuple(map(int, match.groups()))
        report["warnings"].append(f"仅处理指定的 PDF 第 {args.pages[0]}–{args.pages[1]} 页。")
    report["mode"] = "extraction"
    args.tools = report["tools"]
    for item in report["files"]:
        parts = item["sections"] = []
        if item["status"] != "ready":
            continue
        path = root / item["path"]
        notices = item["warnings"]
        if item["format"] == "pdf" and not (report["tools"]["pdftotext"] or report["tools"]["pypdf"]):
            notices.append("缺少 PDF 文字层读取工具，请核对原文，或用 --ocr 尝试逐页识别。")
        if item["format"] in {"ppt", "doc"}:
            notices.append("旧格式的提取位置按转换后顺序计，请对照原件。")
        if item["format"] in {"pptm", "docm"}:
            notices.append("仅解析正文 XML，未读取宏。")
        try:
            parts.extend(sections(path, item["format"], args))
            if not parts:
                item["status"] = "error"
                notices.append("原件没有可定位的正文，需人工检查。")
            elif notices or any(part["warnings"] for part in parts):
                item["status"] = "partial"
            else:
                item["status"] = "ok"
            if args.pages and len(parts) != args.pages[1] - args.pages[0] + 1:
                notices.append("提取页数与请求范围不同，请核对 PDF 页数。")
                item["status"] = "partial" if parts else "error"
        except Unavailable as exc:
            item["status"] = "partial" if parts else "unavailable"
            notices.append(str(exc))
        except subprocess.TimeoutExpired:
            item["status"] = "partial" if parts else "error"
            notices.append("转换超时，请拆分或另存后重试。")
        except (UnicodeError, KeyError, zipfile.BadZipFile, zlib.error, ET.ParseError, RuntimeError,
                TypeError, NotImplementedError, OSError, EOFError, AssertionError) as exc:
            item["status"] = "partial" if parts else "error"
            notices.append(f"解析失败（{type(exc).__name__}），请检查编码、文档结构或密码保护。")
        except ValueError as exc:
            item["status"] = "partial" if parts else "error"
            notices.append(str(exc))
    report["counts"] = dict(Counter(f["status"] for f in report["files"]))


if __name__ == "__main__":
    cli = parser("读取课程资料并按原文位置生成复习片段。")
    cli.add_argument("--pages", help="仅限单个 PDF，按实际页序指定范围，例如 4-16")
    cli.add_argument("--ocr", action="store_true", help="图片与短文本 PDF 页优先用本地 Tesseract，缺失时用 Windows OCR")
    cli.add_argument("--ocr-lang", default="chi_sim+eng", help="已安装的 OCR 语言包")
    cli.add_argument("--legacy-convert", action="store_true",
                     help="仅对可信的旧版 DOC/PPT 启用单独的本地 LibreOffice UNO 转换")
    run(cli, extract)
