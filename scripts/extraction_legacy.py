"""Optional conversion with a fresh, private LibreOffice instance. Never bind to a user's Office session."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

from extraction_markup import Unavailable, office_or_epub
from inspect_materials import libreoffice

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def convert(office, source, output):
    # Require an explicit UNO bridge so macro and document-link updates can be
    # disabled per import. Unattended --convert-to alone doesn't control both.
    import uno
    from com.sun.star.beans import PropertyValue
    from com.sun.star.document.MacroExecMode import NEVER_EXECUTE
    from com.sun.star.document.UpdateDocMode import NO_UPDATE

    def props(**items):
        result = []
        for name, value in items.items():
            p = PropertyValue()
            p.Name, p.Value = name, value
            result.append(p)
        return tuple(result)

    profile = source.parent / "lo-user"
    address = "pipe,name=learning_skill_" + secrets.token_hex(16) + ";urp;"
    proc = subprocess.Popen([
        str(office), "-env:UserInstallation=" + profile.as_uri(), "--headless",
        "--norestore", "--nodefault", "--nofirststartwizard", "--accept=" + address,
    ], cwd=source.parent, creationflags=HIDDEN, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    desktop = doc = None
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
        for _ in range(70):
            try:
                ctx = resolver.resolve("uno:" + address + "StarOffice.ComponentContext")
                break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("LibreOffice did not start")
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        doc = desktop.loadComponentFromURL(source.as_uri(), "_blank", 0, props(
            Hidden=True, ReadOnly=True, Silent=True, MacroExecutionMode=NEVER_EXECUTE, UpdateDocMode=NO_UPDATE))
        if doc is None:
            raise RuntimeError("Conversion unavailable")
        filter_name = "Office Open XML Text" if output.suffix == ".docx" else "Impress MS PowerPoint 2007 XML"
        doc.storeToURL(output.as_uri(), props(FilterName=filter_name, Overwrite=False))
    finally:
        try:
            if doc is not None:
                doc.dispose()
        finally:
            if desktop is not None:
                desktop.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)


def legacy(path, fmt, enabled):
    kind = "docx" if fmt == "doc" else "pptx"
    advice = f"请另存为 {kind.upper()} 或 PDF 后重新提取。"
    if not enabled:
        raise Unavailable("旧版 Office 文档仅对可信来源显式使用 --legacy-convert，或" + advice)
    office = libreoffice()
    if not office:
        raise Unavailable("未找到 LibreOffice。" + advice)
    candidates = [office.parent / name for name in ("python.exe", "python", "../Resources/python")]
    candidates.extend([Path(sys.executable), Path("/usr/bin/python3")])
    with tempfile.TemporaryDirectory(prefix="review-legacy-") as temp:
        work = Path(temp)
        old, new = work / ("source." + fmt), work / ("result." + kind)
        shutil.copyfile(path, old)
        for interpreter in dict.fromkeys(candidates):
            if not interpreter.is_file():
                continue
            result = subprocess.run(
                [str(interpreter), "-B", str(Path(__file__).resolve()), str(office), str(old), str(new)],
                cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=HIDDEN, timeout=75)
            if result.returncode == 0 and new.is_file():
                yield from office_or_epub(new, kind)
                return
            if result.returncode != 42:
                break
        raise Unavailable("需要兼容 Python 3.10+ 的 LibreOffice UNO，或文档无法安全转换。" + advice)


if __name__ == "__main__":
    try:
        convert(*map(Path, sys.argv[1:]))
    except ImportError:
        sys.exit(42)
