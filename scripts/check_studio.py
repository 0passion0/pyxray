"""Local browser acceptance run. Exposes only the disposable target to the test browser."""

import argparse
import json
import math
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pyxray.discovery.procfs import scan_all_processes
from pyxray.discovery.service_finder import discover_all_services
from pyxray.report.generator import save_payload
from pyxray.report.library import DEMOS, demo
from pyxray.server import create_app


def benchmark(folder, page):
    data = json.loads(json.dumps(demo(DEMOS[0])))
    data["threads"] = [
        dict(pid=20411, tid=i, name=f"Thread-{i}", key=f"20411:{i}", isMain=i == 0) for i in range(128)
    ]
    data["diagnostics"]["findings"] = []
    data["memory"] = {}
    first = data["snapshots"][12]
    data["snapshots"] = [
        {
            **first,
            "t": i * 500,
            "ts": 1700000000000 + i * 500,
            "th": {t["key"]: [(i + j) % 6, list(range(12)), 0] for j, t in enumerate(data["threads"])},
        }
        for i in range(600)
    ]
    data["meta"].update(totalSnapshots=600, totalThreadCount=128, durationSec=299.5)
    out = folder / "large.html"
    save_payload(data, out)
    page.goto(out.as_uri())
    page.wait_for_selector("#swimlaneCanvas")
    # Pointer event to completed paint, including the rendering of linked panes.
    bounds = page.locator("#swimlaneCanvas").bounding_box()
    page.evaluate("""() => {
      window.latencies=[];
      const c=document.querySelector('canvas');
      c.addEventListener('pointermove', e => {
        if(!e.buttons) return;
        const start=performance.now();
        requestAnimationFrame(()=>requestAnimationFrame(()=>window.latencies.push(performance.now()-start)));
      });
    }""")
    page.mouse.move(bounds["x"] + 155, bounds["y"] + 7)
    page.mouse.down()
    for i in range(65):
        page.mouse.move(bounds["x"] + 155 + (i * 137) % (bounds["width"] - 170), bounds["y"] + 7)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))")
    page.mouse.up()
    times = page.evaluate("window.latencies.slice(5)")
    assert len(times) >= 55 and int(page.locator(".transport input").input_value()) > 0
    p95 = sorted(times)[math.ceil(len(times) * 0.95) - 1]
    print(f"600 x 128 x 12    scrub P95 {p95:.1f} ms", flush=True)
    assert p95 < 100


def check(pw, base, folder, channel, screens):
    browser = pw.chromium.launch(channel=channel, headless=True)
    ctx = browser.new_context(
        viewport={"width": 1440, "height": 900}, locale="zh-CN", accept_downloads=True
    )
    page = ctx.new_page()
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    def shot(name):
        if screens:
            page.wait_for_timeout(180)
            page.screenshot(path=str(screens / (name + ".png")))

    def click(text):
        page.get_by_text(text, exact=True).first.click()

    def tab(i):
        page.locator(".tabs button").nth(i).click()

    page.goto(base)
    page.wait_for_selector(".svc")
    click("启动实时监控")
    page.wait_for_selector(".hitline")
    expect(page.locator(".tabs small")).to_have_text(re.compile(r"/ (?:[3-9]|[1-9]\d+)$"))
    print("PASS live samples + source", flush=True)
    observer = ctx.new_page()
    observer.set_default_timeout(10000)
    observer.goto(base)
    observer.get_by_text("实时监控", exact=True).first.click()
    observer.wait_for_selector(".hitline")
    observer.reload()
    observer.get_by_text("实时监控", exact=True).first.click()
    observer.wait_for_selector(".hitline")
    observer.close()
    print("PASS joining and rejoining an active session", flush=True)
    click("保存现场")
    page.get_by_text("确认包含敏感信息").click()
    page.wait_for_selector(".toast.ok")
    click("定时录制")
    page.locator("dialog input").fill("2")
    click("脱敏副本")
    page.wait_for_selector("text=查看录制")
    page.get_by_title("停止监控").click()
    click("报告库")
    page.wait_for_selector(".libRow")
    assert page.locator(".libRow").count() == 2
    for i in range(2):
        page.locator(".libRow").nth(i).get_by_text("JSON").click()
        with page.expect_download() as download:
            click("确认包含敏感信息")
        payload = Path(download.value.path()).read_text(encoding="utf-8")
        assert ("TEST_ARGUMENT_36" in payload) == (i == 1)
        assert bool(json.loads(payload)["sources"]) == (i == 1)
    page.locator(".libRow").last.get_by_text("HTML").click()
    with page.expect_download() as download:
        click("确认包含敏感信息")
    download.value.save_as(folder / "real.html")
    page.locator(".libRow").first.get_by_title("删除").click()
    page.locator("dialog button.danger").click()
    expect(page.locator(".libRow")).to_have_count(1)
    page.locator('input[type="file"]').set_input_files(
        {"name": "import.json", "mimeType": "application/json", "buffer": payload.encode()}
    )
    page.wait_for_selector(".hitline")
    print("PASS save, timed recording, redaction, download, delete, import", flush=True)
    click("示例")
    page.locator(".samples button").first.click()
    page.wait_for_selector(".hitline")
    shot("studio")
    page.locator(".event").nth(2).click()
    assert "order_repo.py" in page.locator(".path").inner_text()
    page.locator(".event").first.click()
    assert "orders.py" in page.locator(".path").inner_text()
    page.get_by_title("放大").click()
    page.get_by_title("全部时间").click()
    canvas = page.locator("#swimlaneCanvas").bounding_box()
    page.mouse.move(canvas["x"] + 165, canvas["y"] + 8)
    page.keyboard.down("Shift")
    page.mouse.down()
    page.mouse.move(canvas["x"] + 320, canvas["y"] + 8, steps=6)
    page.mouse.up()
    page.keyboard.up("Shift")
    assert int(page.locator(".transport input").get_attribute("max")) < 119
    page.get_by_title("全部时间").click()
    tab(1)
    page.wait_for_selector('[data-testid="topology-section"] svg')
    page.locator(".event").first.click()
    tab(1)
    page.wait_for_selector('[data-testid="topology-section"] svg')
    shot("topology")
    tab(2)
    page.wait_for_selector(".detail svg g")
    shot("flame")
    tab(3)
    page.locator(".trend").click()
    shot("memory")
    tab(4)
    page.wait_for_selector(".diagnostics")
    click("EN")
    page.get_by_text("Findings", exact=True).first.wait_for()
    print("PASS evidence, topology, flame, memory, language", flush=True)
    net = []
    page.on(
        "request", lambda r: net.append(r.url.split(":")[0]) if r.url.startswith(("http", "ws")) else None
    )
    ctx.set_offline(True)
    page.goto((folder / "real.html").as_uri())
    page.wait_for_selector(".hitline")
    assert not page.evaluate("window.injected || false")
    assert len(page.locator(".codeview .codeline").all()) >= 3
    page.goto((folder / "demo.html").as_uri())
    page.wait_for_selector(".hitline")
    for i in (1, 2, 3, 4, 0):
        tab(i)
    page.locator(".event").nth(2).click()
    page.locator(".source input").fill("query")
    assert "query" in page.locator(".codeline.found").first.inner_text()
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".frame").first.click()
    page.wait_for_selector(".right.drawer")
    page.locator(".shade").click(position={"x": 3, "y": 15})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot("mobile")
    page.set_viewport_size({"width": 1440, "height": 900})
    print("PASS offline report, linked source, mobile drawer", flush=True)
    benchmark(folder, page)
    assert not net, net
    assert not errors, errors
    print("PASS no network requests from file reports and no page errors", flush=True)
    browser.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel")
    parser.add_argument("--screens", type=Path)
    args = parser.parse_args()
    if args.screens:
        args.screens.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        target = folder / "sample_orders.py"
        target.write_text(
            "import time\n# </script><script>window.injected=true</script>\nwhile True:\n    time.sleep(.1)\n"
        )
        child = subprocess.Popen([sys._base_executable, str(target), "TEST_ARGUMENT_36"])
        try:
            save_payload(demo(DEMOS[0]), folder / "demo.html")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            app = create_app(folder / "reports", [folder], port)
            server = uvicorn.Server(
                uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
            )

            def services():
                return discover_all_services(all_procs=scan_all_processes(child.pid))

            with patch("pyxray.server.discover_all_services", services):
                thread = threading.Thread(target=server.run, daemon=True)
                thread.start()
                try:
                    for _ in range(150):
                        if server.started:
                            break
                        time.sleep(0.02)
                    with sync_playwright() as pw:
                        check(pw, f"http://127.0.0.1:{port}", folder, args.channel, args.screens)
                    assert child.poll() is None
                finally:
                    server.should_exit = True
                    thread.join(10)
        finally:
            child.terminate()
            child.wait(timeout=5)


if __name__ == "__main__":
    main()
