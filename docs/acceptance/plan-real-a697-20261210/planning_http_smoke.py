import json
import os
import time
from pathlib import Path

import httpx

# This client cannot reconfigure the running backend. Both terminals must use
# the strict-mode environment documented in README.md.
if os.environ.get("LLM_FALLBACK_TO_MOCK", "").strip().lower() != "false":
    raise SystemExit("验真要求显式设置 LLM_FALLBACK_TO_MOCK=false；启动测试后端时也须设置。")

raw = "标题：校园科学讲座。时间：2027年3月12日14:00。地点：图书馆报告厅。主办方：校园科学社。正文：介绍本次讲座的背景与目标，分享科学阅读方法，展示三项校园实践，讨论学习中的常见问题，邀请同学交流，最后说明参与方式并感谢大家。"
cases = [("完整资料", raw), ("缺失时间", raw.replace("时间：2027年3月12日14:00。", ""))]
results = []
with httpx.Client(base_url="http://127.0.0.1:18768", trust_env=False, timeout=440) as c:
    c.post("/api/session").raise_for_status()
    for name, text in cases:
        r = c.post(
            "/api/v2/plans",
            json={"rawText": text, "scenario": "poster", "style": "fresh", "pageCount": 6},
        )
        r.raise_for_status()
        created = r.json()
        start = time.monotonic()
        r = c.post(
            "/api/v2/plans/" + created["id"] + "/generate",
            json={"expectedRevision": created["revision"]},
        )
        elapsed = round(time.monotonic() - start, 2)
        data = r.json()
        issues = []
        if r.status_code != 200:
            issues.append("生成失败")
        else:
            if data["analysisMode"] != "real" or len(data["plan"]["pages"]) != 6:
                issues.append("非真实模式或页数不符")
            expected_missing = [] if name == "完整资料" else ["time"]
            if data["missing"] != expected_missing:
                issues.append("缺失清单与场景不一致：不接受额外的 body 或其他必填追问")
            question_fields = [question["field"] for question in data["questions"]]
            if sorted(question_fields) != expected_missing:
                issues.append("追问字段与预期缺失清单不一致")
            if name == "完整资料" and (data["status"] != "needs_confirmation" or data["missing"]):
                issues.append("完整资料未进入待确认")
            if name == "缺失时间" and (
                data["status"] != "needs_input" or data["missing"] != ["time"]
            ):
                issues.append("缺失时间场景未准确提示唯一必填项 time")
        results.append(
            {
                "case": name,
                "seconds": elapsed,
                "http": r.status_code,
                "response": data,
                "issues": issues,
            }
        )
        (Path(os.environ["YCY_TEST_OUTPUT_DIR"]) / "integration-live-results.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8"
        )
        print(
            json.dumps(
                {
                    "case": name,
                    "seconds": elapsed,
                    "http": r.status_code,
                    "status": data.get("status"),
                    "mode": data.get("analysisMode"),
                    "missing": data.get("missing"),
                    "error": data.get("error"),
                    "issues": issues,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        if issues:
            raise SystemExit(1)
