"""Real local HTTP failure -> visible Mock -> actual render/download, no external model."""

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

SOURCE = Path(__file__).resolve().parents[2]
NOTICE = "真实模型暂不可用，已自动回退 Mock："


@pytest.mark.parametrize("model_mode", ["real", "mock"])
def test_model_fallback_browser(tmp_path, model_mode):
    output = tmp_path / "evidence"
    output.mkdir()
    calls = []

    class UnavailableModel(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            calls.append(self.path)
            body = b'{"error":"synthetic-upstream-detail-must-stay-private"}'
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), UnavailableModel)
    thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    data = tmp_path / "runtime"
    data.mkdir()
    env = os.environ.copy()
    env.update(
        PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", APP_ENV="test",
        LLM_MODE=model_mode, LLM_LOCAL_STRUCTURED="true", LLM_API_KEY="synthetic-test-only",
        LLM_BASE_URL=f"http://127.0.0.1:{upstream.server_port}/v1",
        LLM_MODEL="synthetic-unavailable-model", LLM_MAX_RETRIES="0",
        LLM_PLAN_MAX_RETRIES="0", LLM_FALLBACK_TO_MOCK=str(model_mode == "real").lower(),
        LLM_FALLBACK_TIMEOUT_SECONDS="2", IMAGE_MODE="mock", COOKIE_SECURE="false",
        VERIFICATION_MODE="development", JOB_CONCURRENCY="1", DATA_DIR=str(data),
        DATABASE_PATH=str(data / "app.db"), APP_ALLOWED_ORIGINS=base,
    )
    env["PYTHONPATH"] = str(SOURCE / "backend") + os.pathsep + env.get("PYTHONPATH", "")
    report = {"scope": "Local browser + actual backend + synthetic local HTTP 503; no external model",
              "configuredMode": model_mode,
              "checks": [], "passed": False}

    def assert_notice(page):
        banner = page.locator(".model-fallback-notice")
        if model_mode == "real":
            expect(banner).to_contain_text(NOTICE)
        else:
            expect(banner).to_have_count(0)

    log = (output / "server.txt").open("w", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-B", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(port)], cwd=SOURCE / "backend", env=env, stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(80):
            assert process.poll() is None, "Owned local backend exited"
            try:
                with opener.open(base + "/api/health", timeout=1) as response:
                    assert json.load(response)["mode"] == model_mode
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise AssertionError("Owned local backend did not become ready")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1360, "height": 900},
                                          accept_downloads=True)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            try:
                page.goto(base + "/wizard", wait_until="networkidle")
                page.get_by_role("button", name="填入演示样例", exact=True).click()
                page.get_by_role("button", name="生成整套大纲", exact=True).click()
                expect(page.get_by_role("heading", name="先把内容确认清楚。")).to_be_visible(
                    timeout=20000)
                assert_notice(page)
                expect(page.get_by_text("Mock 演示", exact=True)).to_be_visible()
                assert "synthetic-upstream-detail" not in page.locator("body").inner_text()
                assert bool(calls) == (model_mode == "real")
                expect(page.locator(".wizard-outline-page")).to_have_count(6)
                confirm = page.get_by_role("button", name="确认本版大纲与事实", exact=True)
                expect(confirm).to_be_disabled()
                for fact in page.locator(".wizard-fact input").all():
                    fact.check()
                confirm.click()
                page.get_by_role("button", name="生成全部页面 / 恢复项目", exact=True).click()
                download = page.get_by_role("button", name="下载 PPTX", exact=True)
                expect(download).to_be_enabled(timeout=120000)
                assert_notice(page)
                page.reload(wait_until="domcontentloaded")
                expect(download).to_be_enabled(timeout=15000)
                assert_notice(page)
                page.wait_for_function("""() => {
                    const images = [...document.querySelectorAll('.wizard-preview-image img')];
                    return images.length === 6 && images.every(image => image.complete && image.naturalWidth > 0);
                }""", timeout=15000)
                page.screenshot(path=str(output / "01-fallback-deck.png"), full_page=True)
                with page.expect_download() as event:
                    download.click()
                event.value.save_as(output / "fallback-six-pages.pptx")
                with zipfile.ZipFile(output / "fallback-six-pages.pptx") as archive:
                    assert archive.testzip() is None
                    assert len([name for name in archive.namelist()
                                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]) == 6
                page.get_by_role("link", name="编辑排版", exact=True).first.click()
                expect(page.get_by_role("link", name="返回项目", exact=True)).to_be_visible(timeout=15000)
                assert_notice(page)
                page.reload(wait_until="networkidle")
                assert_notice(page)
                report["checks"].append("deck: Mock origin, explicit facts, six-page PPTX, refresh and editor mode")
                before_single = len(calls)
                page.goto(base + "/create", wait_until="networkidle")
                page.get_by_role("button", name="完整活动文案", exact=False).click()
                page.locator(".template-option").first.click()
                page.get_by_role("button", name="处理内容并检查信息", exact=False).click()
                expect(page.get_by_role("heading", name="每个细节，由你确认。")).to_be_visible(
                    timeout=20000)
                assert_notice(page)
                assert (len(calls) > before_single) == (model_mode == "real")
                render = page.get_by_role("button", name="确认并生成作品", exact=False)
                expect(render).to_be_disabled()
                for fact in page.locator(".fact-item input").all():
                    fact.check()
                render.click()
                png = page.get_by_role("button", name="下载 PNG", exact=False)
                expect(png).to_be_enabled(timeout=60000)
                assert_notice(page)
                page.reload(wait_until="networkidle")
                expect(png).to_be_enabled(timeout=15000)
                assert_notice(page)
                page.screenshot(path=str(output / "02-fallback-single.png"), full_page=True)
                with page.expect_download() as event:
                    png.click()
                event.value.save_as(output / "fallback-single.png")
                assert (output / "fallback-single.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
                assert "synthetic-upstream-detail" not in page.locator("body").inner_text()
                report["checks"].append("single: explicit facts, real PNG render and download, correct mode after refresh")
                if model_mode == "mock":
                    assert calls == [], "Pure Mock must never contact the configured model endpoint"
                assert not errors, errors
                report.update(passed=True, pageErrors=errors, syntheticModelRequests=len(calls))
            except Exception:
                page.screenshot(path=str(output / "failure.png"), full_page=True)
                report.update(failurePageText=page.locator("body").inner_text()[:12000],
                              pageErrors=errors, syntheticModelRequests=len(calls))
                raise
            finally:
                context.close()
                browser.close()
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        upstream.shutdown()
        upstream.server_close()
        thread.join(timeout=2)
        log.close()
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)
                                             + "\n", encoding="utf-8")
