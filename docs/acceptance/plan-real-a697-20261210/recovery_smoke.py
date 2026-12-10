import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

base = Path(os.environ["YCY_TEST_OUTPUT_DIR"]).resolve()
raw = "标题：校园科学讲座。时间：2027年3月12日14:00。地点：图书馆报告厅。主办方：校园科学社。正文：介绍本次讲座的背景与目标，分享科学阅读方法，展示三项校园实践，讨论学习中的常见问题，邀请同学交流，最后说明参与方式并感谢大家。"
env = os.environ.copy()
for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    env.pop(key, None)
env.update(
    {
        "PYTHONDONTWRITEBYTECODE": "1",
        "LLM_MODE": "real",
        "LLM_FALLBACK_TO_MOCK": "false",
        "LLM_LOCAL_STRUCTURED": "true",
        "LLM_LOCAL_DISABLE_THINKING": "true",
        "LLM_PLAN_TIMEOUT_SECONDS": "420",
        "LLM_PLAN_MAX_TOKENS": "2048",
        "LLM_PLAN_MAX_RETRIES": "0",
        "LLM_API_KEY": "ollama",
        "LLM_MODEL": "qwen3.5:9b-q4_K_M",
        "DATA_DIR": str(base / "recovery-data"),
        "DATABASE_PATH": str(base / "recovery.db"),
    }
)
process = None


def start(model_url):
    global process
    env["LLM_BASE_URL"] = model_url
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "18769",
            "--no-access-log",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("测试后端启动失败")
        try:
            if client.get("/api/health").status_code == 200:
                return
        except httpx.RequestError:
            pass
        time.sleep(0.1)
    raise RuntimeError("测试后端启动超时")


def stop():
    global process
    if process and process.poll() is None:
        process.terminate()
        process.wait(timeout=20)
    process = None


with httpx.Client(base_url="http://127.0.0.1:18769", trust_env=False, timeout=440) as client:
    try:
        start("http://127.0.0.1:18767/v1")
        client.post("/api/session").raise_for_status()
        r = client.post(
            "/api/v2/plans",
            json={"rawText": raw, "scenario": "poster", "style": "fresh", "pageCount": 6},
        )
        r.raise_for_status()
        plan = r.json()
        path = "/api/v2/plans/" + plan["id"]
        failed = client.post(path + "/generate", json={"expectedRevision": plan["revision"]})
        failure = failed.json()
        preserved = client.get(path).json()
        assert failed.status_code == 503 and failure["error"]["code"] == "PLAN_GENERATION_FAILED", (
            failure
        )
        assert (
            preserved["rawText"] == raw
            and preserved["revision"] == plan["revision"]
            and preserved["plan"] is None
        ), preserved
        stop()
        start("http://127.0.0.1:11434/v1")
        started = time.monotonic()
        retried = client.post(path + "/generate", json={"expectedRevision": plan["revision"]})
        elapsed = round(time.monotonic() - started, 2)
        recovered = retried.json()
        assert (
            retried.status_code == 200
            and recovered["analysisMode"] == "real"
            and len(recovered["plan"]["pages"]) == 6
        ), recovered
        assert recovered["rawText"] == raw and recovered["revision"] == plan["revision"] + 1, (
            recovered
        )
        out = {
            "failure_http": failed.status_code,
            "failure_code": failure["error"]["code"],
            "draft_preserved": True,
            "retry_http": retried.status_code,
            "retry_mode": recovered["analysisMode"],
            "retry_status": recovered["status"],
            "pages": len(recovered["plan"]["pages"]),
            "seconds": elapsed,
            "retry_result": recovered,
        }
        (base / "recovery-results.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=2), encoding="utf8"
        )
        print(
            json.dumps({k: v for k, v in out.items() if k != "retry_result"}, ensure_ascii=False),
            flush=True,
        )
    finally:
        stop()
