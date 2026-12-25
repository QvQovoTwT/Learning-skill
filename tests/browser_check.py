"""Optional, isolated browser smoke test. Requires websocket-client and modern Chromium."""
import argparse
import base64
import copy
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_pdf import find_chrome
from build_web import render
from course_core import load_course


def check(folder, screenshots, sample=None):
    html = folder / "index.html"
    course = load_course(ROOT / "examples/probability.json")
    if sample:
        html.write_bytes(sample.read_bytes())
    else:
        render([course], html)
    chrome = find_chrome()
    if not chrome:
        raise SystemExit("Chromium required")
    profile = folder / "profile"
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-background-networking",
                             "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                             "--disable-sync", "--window-size=1440,990", "--remote-debugging-port=0",
                             f"--user-data-dir={profile}", html.as_uri()],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    ws = None
    try:
        for _ in range(120):
            try:
                port = int((profile / "DevToolsActivePort").read_text().splitlines()[0])
                endpoint = f"http://127.0.0.1:{port}/json/list"
                with urllib.request.urlopen(endpoint, timeout=2) as r:
                    pages = json.load(r)
                page = next(p for p in pages if p["type"] == "page" and p["url"] == html.as_uri())
                ws = websocket.create_connection(page["webSocketDebuggerUrl"], suppress_origin=True, timeout=20)
                break
            except (StopIteration, IndexError, OSError, ValueError):
                time.sleep(0.1)
        if ws is None:
            raise RuntimeError("Browser failed to open isolated sample")

        def call(method, **params):
            ws.send(json.dumps(dict(id=1, method=method, params=params)))
            while True:
                message = json.loads(ws.recv())
                if message.get("id") == 1:
                    if "error" in message:
                        raise RuntimeError(message["error"])
                    return message["result"]

        def js(expr):
            v = call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
            if v.get("exceptionDetails"):
                raise AssertionError(v["exceptionDetails"])
            return v["result"].get("value")

        def loaded():
            for _ in range(100):
                if js("document.readyState === 'complete' && !!document.querySelector('#app h1')"):
                    return
                time.sleep(0.05)
            raise AssertionError("Missing app")

        def shot(name):
            if screenshots:
                screenshots.mkdir(exist_ok=True, parents=True)
                image = call("Page.captureScreenshot", format="png")
                (screenshots / name).write_bytes(base64.b64decode(image["data"]))

        loaded()
        shot("home.png")
        if sample:
            js("document.querySelector('.priority-row').click()")
            time.sleep(0.35)
            shot("topic.png")
            assert js("!!document.querySelector('#refs') && !!document.querySelector('#note')")
            js("document.querySelector('#note').value = 'smoke';document.querySelector('#note').dispatchEvent(new Event('input',{bubbles:true}))")
            call("Page.reload")
            time.sleep(0.35)
            loaded()
            assert js("document.querySelector('#note').value === 'smoke'")
            print("Navigation and persistent notes OK")
            ws.send(json.dumps({"id":2, "method":"Browser.close"}))
            proc.wait(timeout=10)
            return
        js("location.hash='probability/topic/conditional'")
        time.sleep(0.35)
        shot("topic.png")
        js("location.hash='probability/home'")
        time.sleep(0.3)
        result = js((ROOT / "tests/web_interaction.js").read_text(encoding="utf-8"))
        assert result["ok"], result
        print(json.dumps(result, ensure_ascii=False))
        # Preserve the course identity but add new material at the same file location.
        new_topic = dict(course["topics"][-1], id="extra", title="新主题", priority="extra")
        course["topics"].append(new_topic)
        other = copy.deepcopy(course)
        other.update(id="stats", subject="统计")
        course["topics"][0]["related"].append({"course":"stats", "topic":"conditional", "label":"跨课"})
        render([course, other], html, joint=True)
        call("Page.reload", ignoreCache=True)
        time.sleep(0.5)
        loaded()
        assert js("document.querySelectorAll('#course-switcher a').length===2")
        js("location.hash='probability/topic/conditional'")
        time.sleep(0.3)
        assert js("document.querySelector('#note').value.includes('只看雨天')")
        assert js("!!document.querySelector('[href=\"#probability/topic/extra\"]')")
        js("document.querySelector('[href=\"#stats/topic/conditional\"]').click()")
        time.sleep(0.3)
        assert js("location.hash === '#stats/topic/conditional' && document.querySelector('#note').value === ''")
        print("Incremental update and joint course isolation OK")
        ws.send(json.dumps({"id":2, "method":"Browser.close"}))
        proc.wait(timeout=10)
    finally:
        if ws:
            ws.close()
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--sample", type=Path, help="Smoke test a trusted local Learning-skill HTML instead")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="review-web-") as tmp:
        check(Path(tmp), args.screenshots, args.sample)
