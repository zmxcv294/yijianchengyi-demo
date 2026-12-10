"""Isolated real-backend browser regression; default and only mode is Mock."""

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

SOURCE = Path(__file__).resolve().parents[2]


def test_wizard_browser(tmp_path):
    OUT = tmp_path / "evidence"
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    BASE = f"http://127.0.0.1:{port}"
    assert not OUT.exists(), (
        "Preserve previous browser evidence; choose a new output directory"
    )
    OUT.mkdir()
    data = tmp_path / "runtime"
    assert not data.exists(), "Use new isolated data"
    data.mkdir()
    env = os.environ.copy()
    env.update(
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        LLM_MODE="mock",
        LLM_FALLBACK_TO_MOCK="false",
        IMAGE_MODE="mock",
        APP_ENV="test",
        COOKIE_SECURE="false",
        VERIFICATION_MODE="development",
        JOB_CONCURRENCY="1",
        DATA_DIR=str(data),
        DATABASE_PATH=str(data / "app.db"),
        APP_ALLOWED_ORIGINS=BASE,
    )
    env["PYTHONPATH"] = str(SOURCE / "backend") + os.pathsep + env.get("PYTHONPATH", "")
    report = {
        "scope": "Actual browser + actual local backend; isolated synthetic data; all model calls Mock",
        "basisCommit": "d9c42502de2f74cc11f072f033e1436e1f49f782",
        "checks": [],
        "passed": False,
    }
    log = (OUT / "server.txt").open("w", encoding="utf-8")
    process = subprocess.Popen(
        [
            sys.executable,
            "-B",
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=SOURCE / "backend",
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(60):
            if process.poll() is not None:
                raise RuntimeError("Owned local server exited")
            try:
                with opener.open(BASE + "/api/health", timeout=1) as response:
                    assert json.load(response)["mode"] == "mock"
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("Local server did not become ready")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1360, "height": 900}, accept_downloads=True
            )
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            from_plan = []
            page.on(
                "request",
                lambda req: (
                    from_plan.append(req.post_data)
                    if req.method == "POST"
                    and req.url.endswith("/api/v2/projects/from-plan")
                    else None
                ),
            )
            try:
                page.goto(BASE + "/", wait_until="networkidle")
                page.get_by_role("link", name="多页演示", exact=True).first.click()
                expect(page).to_have_url(re.compile("/wizard$"))
                expect(page.get_by_text("Mock 演示", exact=True)).to_be_visible()
                page.get_by_role("button", name="填入演示样例", exact=True).click()
                page.screenshot(
                    path=str(OUT / "01-material-desktop.png"), full_page=True
                )
                page.get_by_role("button", name="生成整套大纲", exact=True).click()
                expect(
                    page.get_by_role("heading", name="先把内容确认清楚。")
                ).to_be_visible(timeout=20000)
                plan_url = page.url
                assert "/wizard/" in plan_url
                expect(page.locator(".wizard-outline-page")).to_have_count(6)
                confirm = page.get_by_role(
                    "button", name="确认本版大纲与事实", exact=True
                )
                expect(confirm).to_be_disabled()
                facts = page.locator(".wizard-fact input")
                assert facts.count() >= 3
                for item in facts.all():
                    item.check()
                expect(confirm).to_be_enabled()
                page.locator("#outline-title-1").fill("资料与制作步骤")
                expect(confirm).to_be_disabled()
                assert not any(item.is_checked() for item in facts.all())
                page.get_by_role(
                    "button", name="保存修改并重新规划", exact=True
                ).click()
                expect(confirm).to_be_disabled()
                expect(
                    page.get_by_text(
                        "规划已保存。请核对大纲与事实，再集中确认。", exact=True
                    )
                ).to_be_visible()
                for item in page.locator(".wizard-fact input").all():
                    item.check()
                expect(confirm).to_be_enabled()
                page.screenshot(
                    path=str(OUT / "02-outline-desktop.png"), full_page=True
                )
                confirm.click()
                generate = page.get_by_role(
                    "button", name="生成全部页面 / 恢复项目", exact=True
                )
                expect(generate).to_be_visible()
                lost_response = {}

                def lose_first_from_plan(route):
                    if not lost_response:
                        response = route.fetch()
                        assert response.status == 201
                        lost_response.update(response.json())
                        route.abort()
                    else:
                        route.continue_()

                page.route("**/api/v2/projects/from-plan", lose_first_from_plan)
                generate.click()
                expect(page.get_by_role("alert")).to_contain_text(
                    "连接失败", timeout=15000
                )
                expect(generate).to_be_enabled()
                generate.click()
                expect(page).to_have_url(re.compile(r"\?project="), timeout=20000)
                project_url = page.url
                page.reload(wait_until="domcontentloaded")
                expect(
                    page.get_by_role("heading", name="带走这份演示。")
                ).to_be_visible(timeout=15000)
                download = page.get_by_role("button", name="下载 PPTX", exact=True)
                expect(download).to_be_enabled(timeout=120000)
                expect(page.locator(".wizard-preview-card")).to_have_count(6)
                expect(page.locator(".wizard-preview-image img")).to_have_count(6)
                assert len(from_plan) == 2, from_plan
                listing = page.request.get(BASE + "/api/v2/projects").json()["items"]
                assert (
                    len(listing) == 1
                    and listing[0]["id"] == lost_response["project"]["id"]
                ), listing
                page.screenshot(
                    path=str(OUT / "03-results-desktop.png"), full_page=True
                )
                with page.expect_download() as event:
                    download.click()
                result = event.value
                result.save_as(OUT / "six-pages.pptx")
                with zipfile.ZipFile(OUT / "six-pages.pptx") as archive:
                    assert archive.testzip() is None
                    slides = [
                        name
                        for name in archive.namelist()
                        if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
                    ]
                    assert len(slides) == 6, slides
                with page.expect_download() as event:
                    page.get_by_role("button", name="下载 PDF", exact=True).click()
                event.value.save_as(OUT / "six-pages.pdf")
                assert (OUT / "six-pages.pdf").read_bytes().startswith(b"%PDF")
                page.get_by_role("link", name="编辑排版", exact=True).first.click()
                expect(page).to_have_url(re.compile("/projects/.+/pages/"))
                expect(
                    page.get_by_role("link", name="返回项目", exact=True)
                ).to_be_visible(timeout=15000)
                page.goto(project_url, wait_until="networkidle")
                expect(download).to_be_enabled(timeout=15000)
                page.get_by_role("link", name="进入多页工作区", exact=True).click()
                expect(
                    page.get_by_role("link", name="返回整套创作", exact=False)
                ).to_be_visible(timeout=10000)
                page.get_by_role("link", name="返回整套创作", exact=False).click()
                expect(page).to_have_url(re.compile("/wizard/"))
                expect(download).to_be_enabled()
                page.set_viewport_size({"width": 390, "height": 844})
                page.screenshot(path=str(OUT / "04-results-mobile.png"), full_page=True)
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= window.innerWidth"
                ), "Mobile horizontal overflow"
                report["checks"].append(
                    {
                        "name": "six-page-browser-flow",
                        "passed": True,
                        "pages": 6,
                        "fromPlanPosts": len(from_plan),
                        "factsRequireExplicitChecks": True,
                        "outlineEditInvalidatesChecks": True,
                        "reloadRestoresProject": True,
                        "lostWriteResponseRetryCreatesOnlyOneProject": True,
                        "pptxAndPdfDownloads": True,
                        "editorAndWorkspaceHandoff": True,
                        "mobileNoOverflow": True,
                    }
                )
                # A new private browser context verifies missing-input and initial unsaved-draft recovery.
                missing_context = browser.new_context(
                    viewport={"width": 1360, "height": 900}
                )
                missing = missing_context.new_page()
                missing.goto(BASE + "/wizard", wait_until="networkidle")
                missing.locator("#wizard-material").fill(
                    "标题：校园交流会。正文：介绍活动背景。分享创作方法。讨论团队协作。展示同学作品。交流制作经验。最后总结活动。"
                )
                missing.reload(wait_until="networkidle")
                expect(missing.locator("#wizard-material")).to_have_value(
                    re.compile("校园交流会")
                )
                missing.get_by_role("button", name="生成整套大纲", exact=True).click()
                expect(
                    missing.get_by_text("还需要补充这些信息", exact=True)
                ).to_be_visible(timeout=15000)
                expect(
                    missing.get_by_role("button", name="确认本版大纲与事实", exact=True)
                ).to_be_disabled()
                missing.screenshot(
                    path=str(OUT / "05-missing-information.png"), full_page=True
                )
                report["checks"].append(
                    {
                        "name": "missing-information-and-session-draft",
                        "passed": True,
                        "refreshRetainsUnsavedInput": True,
                        "missingCannotConfirm": True,
                    }
                )
                missing_context.close()
                assert not errors, errors
                report["pageErrors"] = errors
                report["passed"] = True
            except Exception:
                page.screenshot(path=str(OUT / "failure.png"), full_page=True)
                report["failurePageText"] = page.locator("body").inner_text()[:12000]
                report["pageErrors"] = errors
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
        log.close()
        if (OUT / "six-pages.pptx").exists():
            report["pptxSha256"] = hashlib.sha256(
                (OUT / "six-pages.pptx").read_bytes()
            ).hexdigest()
        (OUT / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8"
        )
    print("WIZARD_BROWSER_PASSED", json.dumps(report, ensure_ascii=True))
