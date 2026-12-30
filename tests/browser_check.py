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
        # Exercise the same packaged template with all four native v2 examples.
        examples = [load_course(path) for path in sorted((ROOT / "examples/v2").glob("*.json"))]
        theory = next(c for c in examples if c["id"] == "theory-exam")
        theory["units"][0]["related"] = [
            {"course":"literature-research", "topic":"evidence", "label":"核对分母"}]
        render(examples, html, joint=True)
        call("Page.reload", ignoreCache=True)
        time.sleep(0.5)
        loaded()
        assert js("document.querySelectorAll('#course-switcher a').length===4")

        def open_topic(cid, uid):
            js(f"location.hash='{cid}/topic/{uid}'")
            for _ in range(80):
                if js(f"!!document.querySelector('#theory') && "
                      f"document.querySelector('h1.topic-title')?.textContent === "
                      f"JSON.parse(document.querySelector('#course-data').textContent).courses"
                      f".find(c=>c.id==='{cid}').topics.find(t=>t.id==='{uid}').title"):
                    return
                time.sleep(0.05)
            raise AssertionError(f"Topic missing: {cid}/{uid}")

        open_topic("theory-exam", "total")
        assert js("!!document.querySelector('math') || document.querySelector('.lead').textContent.includes('S=n')")
        assert js("!!document.querySelector('[href=\"#theory-exam/topic/weighted\"]')")
        assert js("!!document.querySelector('[href=\"#literature-research/topic/evidence\"]')")
        open_topic("literature-research", "evidence")
        assert js("document.querySelector('#theory .study-table').innerText.includes('84')")
        open_topic("skill-practice", "handoff")
        assert js("document.querySelector('#theory').innerText.includes('经理说')")
        open_topic("engineering-project", "stock")
        shot("v2-engineering.png")
        assert js("!!document.querySelector('[data-starter]') && !!document.querySelector('#theory .study-table')")
        log = js("""(async () => {
          const $ = s => document.querySelector(s);
          const type = (s,v) => { $(s).value=v; $(s).dispatchEvent(new Event('input',{bubbles:true})); };
          const click = s => $(s).click();
          const original = HTMLAnchorElement.prototype.click;
          async function download(s, name) {
            let result;
            HTMLAnchorElement.prototype.click = function() {
              if(this.download !== name) throw Error('Unexpected download: ' + this.download);
              result = fetch(this.href).then(r=>r.text());
            };
            try { click(s); return await result; } finally { HTMLAnchorElement.prototype.click = original; }
          }
          const starter = await download('[data-starter]', 'stock.py');
          if (!starter.includes('NotImplementedError')) throw Error('Unexpected starter');
          click('[data-action=submit]');
          if ($('.answer-box')) throw Error('Blank attempt revealed answer');
          type('#note', 'private note');
          type('.short-input', 'private answer');
          click('[data-action=submit]');
          click('[data-check="0"]');
          click('[data-action=self]');
          click('[data-error="边界遗漏"]');
          click('[data-action=self]');
          click('[data-action=favorite]');
          if (!$('.answer-box .study-code')) throw Error('Missing code explanation');
          return JSON.parse(await download('[data-action=feedback]', 'feedback-log.json'));
        })()""")
        assert "private" not in json.dumps(log)
        assert log["courseId"] == "engineering-project" and log["favorites"] == ["build"]
        assert len(log["attempts"]) == 1
        attempt = log["attempts"][0]
        assert attempt["level"] == 1 and attempt["errorTags"] == ["边界遗漏"]
        assert attempt["elapsedMs"] >= 0 and attempt["challengeId"] == "build"
        call("Page.reload", ignoreCache=True)
        time.sleep(0.5)
        loaded()
        assert js("document.querySelector('[data-error=\"边界遗漏\"]').checked")
        assert js("document.querySelector('#note').value==='private note'")
        print("Four v2 course types, starter, grading history, private feedback and reload OK")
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
