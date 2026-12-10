import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

# Check operator intent before writing test data; this does not change the
# already-running backend's configuration.
if os.environ.get("LLM_FALLBACK_TO_MOCK", "").strip().lower() != "false":
    raise SystemExit("验真要求显式设置 LLM_FALLBACK_TO_MOCK=false；启动测试后端时也须设置。")

raw = "标题：校园科学讲座。时间：2027年3月12日14:00。地点：图书馆报告厅。主办方：校园科学社。正文：介绍本次讲座的背景与目标，分享科学阅读方法，展示三项校园实践，讨论学习中的常见问题，邀请同学交流，最后说明参与方式并感谢大家。"
with httpx.Client(base_url="http://127.0.0.1:18768", trust_env=False, timeout=440) as c:
    c.post("/api/session").raise_for_status()
    r = c.post(
        "/api/v2/plans",
        json={"rawText": raw, "scenario": "poster", "style": "fresh", "pageCount": 6},
    )
    r.raise_for_status()
    plan = r.json()
    path = "/api/v2/plans/" + plan["id"]
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            c.post, path + "/generate", json={"expectedRevision": plan["revision"]}
        )
        time.sleep(3)
        changed = c.patch(path, json={"expectedRevision": plan["revision"], "pageCount": 4})
        changed.raise_for_status()
        result = future.result(timeout=440)
    elapsed = round(time.monotonic() - start, 2)
    current = c.get(path).json()
    error = result.json()
    assert result.status_code == 409 and error["error"]["code"] == "PLAN_REVISION_CONFLICT", error
    assert elapsed > 10, "未能证明生成曾进入长时间调用"
    assert (
        current["pageCount"] == 4
        and current["revision"] == 2
        and current["plan"] is None
        and current["rawText"] == raw
    ), current
    out = {
        "generate_http": result.status_code,
        "error_code": error["error"]["code"],
        "elapsed_seconds": elapsed,
        "updated_page_count": current["pageCount"],
        "revision": current["revision"],
        "draft_preserved": True,
        "plan_not_overwritten": True,
    }
    (Path(os.environ["YCY_TEST_OUTPUT_DIR"]) / "stale-real-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(json.dumps(out, ensure_ascii=False), flush=True)
