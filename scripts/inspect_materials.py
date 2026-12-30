"""Inventory an explicitly selected, local course directory without opening its documents."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

PICTURES = {"png", "jpg", "jpeg", "bmp", "tif", "tiff", "webp"}
CODE = {"py", "rs", "js", "ts", "c", "cpp", "h", "java", "go", "sql"}
FORMATS = PICTURES | CODE | {
    "txt", "md", "markdown", "htm", "html", "xhtml", "epub",
    "doc", "docx", "docm", "ppt", "pptx", "pptm", "ppsx", "pdf",
}
PRIVATE = re.compile(
    r"(^|[._\s-])(passwords?|passwd|api[_ -]?keys?|secrets?|credentials?|tokens?|"
    r"private[_ -]?key|profile|cookies?|id_rsa)([._\s-]|$)|密码|密钥|口令|令牌", re.I
)
OMIT = {"node_modules", "__pycache__", "venv", "env", "site-packages"}
LIMIT = 512 * 1024 ** 2


def libreoffice():
    for name in ("soffice", "libreoffice"):
        path = shutil.which(name)
        if path:
            return Path(path)
    for root in (os.getenv("ProgramFiles"), os.getenv("ProgramFiles(x86)")):
        if root:
            path = Path(root) / "LibreOffice/program/soffice.exe"
            if path.is_file():
                return path
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    return mac if mac.is_file() else None


def windows_ocr(*args, timeout=90):
    # Use the system executable and normal execution policy. No interpolated command text.
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).resolve().with_name("windows_ocr.ps1")
    return subprocess.run(
        [str(shell), "-NoProfile", "-NonInteractive", "-File", str(script), *map(str, args)],
        capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def windows_languages():
    if os.name != "nt" or not os.getenv("SystemRoot"):
        return []
    try:
        result = windows_ocr("-List", timeout=15)
        if result.returncode == 0:
            return [tag for tag in result.stdout.decode("utf-8").splitlines()
                    if re.fullmatch(r"[a-zA-Z]+(?:-[a-zA-Z0-9]+)*", tag)]
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        pass
    return []


def tools():
    found = {name: bool(shutil.which(name)) for name in
             ("pdftotext", "pdfinfo", "pdftoppm", "tesseract")}
    found["pypdf"] = importlib.util.find_spec("pypdf") is not None
    found["libreoffice"] = bool(libreoffice())
    found["windows_ocr_languages"] = windows_languages()
    found["windows_ocr"] = bool(found["windows_ocr_languages"])
    return found


def omitted(path):
    # Do not follow links, Windows junctions or hidden/configuration directories.
    if path.name.startswith((".", "~$")) or path.name.casefold() in OMIT or PRIVATE.search(path.stem):
        return True
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def inputs(root, errors):
    if root.is_file():
        yield root
        return
    for folder, dirs, files in os.walk(root, onerror=errors.append, followlinks=False):
        safe = []
        for name in sorted(dirs, key=str.casefold):
            try:
                if not omitted(Path(folder) / name):
                    safe.append(name)
            except OSError as exc:
                errors.append(exc)
        dirs[:] = safe
        for name in sorted(files, key=str.casefold):
            yield Path(folder) / name


def inventory(source: Path, output=None):
    source = source.absolute()
    if not (source.is_dir() or source.is_file()) or omitted(source):
        raise ValueError("请选择普通课程目录或文件，不要选择链接、隐藏目录或敏感配置。")
    base = source if source.is_dir() else source.parent
    found, seen, errors = [], {}, []
    for path in inputs(source, errors):
        try:
            if path == output or omitted(path) or not path.is_file():
                continue
            ext = path.suffix.lower().lstrip(".")
            item = dict(path=path.relative_to(base).as_posix(), format=ext,
                        size=path.stat().st_size, id=None, status="ready", warnings=[])
            found.append(item)
            if ext not in FORMATS or item["size"] > LIMIT:
                item["status"] = "skipped"
                item["warnings"].append("未支持此格式" if ext not in FORMATS else "文件超过 512 MiB，请先拆分。")
                continue
            digest = hashlib.sha256()
            try:
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
            except OSError:
                item.update(status="error", warnings=["无法读取文件，请核对权限和本地同步状态。"])
                continue
            uid = item["id"] = "src-" + digest.hexdigest()
            if uid in seen:
                item.update(status="duplicate", duplicate_of=seen[uid])
            else:
                seen[uid] = item["path"]
        except OSError as exc:
            errors.append(exc)
    return dict(version=1, mode="inventory", files=found, tools=tools(),
                counts=dict(Counter(f["status"] for f in found)),
                warnings=[f"有 {len(errors)} 处路径不可访问，请检查权限。"] if errors else [])


def parser(description):
    cli = argparse.ArgumentParser(description=description)
    cli.add_argument("source", type=Path, help="本地课程目录或单个文件")
    cli.add_argument("-o", "--output", type=Path, required=True, help="写入私有 JSON 清单")
    return cli


def write_report(output, report):
    if output.suffix.lower() != ".json" or output.is_symlink():
        raise ValueError("请指定独立的 .json 输出文件。")
    if output.exists():
        try:
            old = json.loads(output.read_text(encoding="utf-8"))
            if not (isinstance(old, dict) and old.get("version") == 1
                    and old.get("mode") == report["mode"] and isinstance(old.get("files"), list)
                    and "tools" in old and "counts" in old):
                raise ValueError
        except (ValueError, OSError):
            raise ValueError("已有同名文件不是同类型的课程清单，请更换输出路径。") from None
    output.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=output.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(handle.name, output)
    finally:
        Path(handle.name).unlink(missing_ok=True)
    print(json.dumps(report["counts"], sort_keys=True))


def run(cli, extract=None):
    args = cli.parse_args()
    try:
        source, output = args.source.absolute(), args.output.absolute()
        if source.resolve() == output.resolve():
            raise ValueError("输出路径不能指向输入原件。")
        report = inventory(source, output)
        if extract:
            extract(report, source, args)
        write_report(output, report)
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    run(parser("清点本地复习资料，按文件内容去重。"))
