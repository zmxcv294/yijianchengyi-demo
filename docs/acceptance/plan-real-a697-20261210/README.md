# a697a0a 真实规划接口验证

## 被测版本和环境

- 代码：`a697a0a23477f33f1c785eb2245faa270465303b`；测试前全部 234 个受控文件与 GitHub blob SHA 核对一致。
- macOS、Apple M1、16 GB；Python 3.12.16；Ollama 0.40.19；`qwen3.5:9b-q4_K_M`。
- 独立数据目录与 SQLite；本机回环 HTTP；规划超时 420 秒、重试 0 次、输出上限 2048 token。输入均为合成资料。
- 独立环境使用 `uv sync --frozen` 安装锁定依赖。

## 实测结果

| 场景 | 结果 |
| --- | --- |
| 完整资料 → 规划接口 → 真实模型 | HTTP 200、`real`、6 页、`needs_confirmation`；87.70 秒 |
| 缺失时间 → 规划接口 → 真实模型 | HTTP 200、`needs_input`，提示时间缺失；93.72 秒 |
| 模型接口不可达 → 恢复 → 同一原稿重试 | 首次 503 `PLAN_GENERATION_FAILED`、原稿和版本保留；重新连接后 HTTP 200、`real`、6 页，78.95 秒 |
| 模型生成期间将页数从 6 改为 4 | 旧生成请求返回 409 `PLAN_REVISION_CONFLICT`；新版本保留、旧结果未写入，81.71 秒 |
| 规划、单页、多页及模型相关自动测试 | 137 passed，1 条依赖弃用警告；模型使用 Mock |
| 新增服务级原稿恢复及并发保护测试 | 2 passed，1 条依赖弃用警告；模型使用 Mock |

对应输出为 `real-planning-results.json`、`recovery-results.json`、`stale-revision-result.json` 和 `targeted-tests.txt`。后者隐藏了本机绝对路径；原始文件 SHA-256 为 `45c0579eeaa5848fc5134f80966e65ef43cbf7ccacf7cddd3de9c2a22314f0db`。

耗时仅代表本次设备和样例。正文来源检查不能保证标题或所有未识别事实均正确，仍需人工确认；本次未测试网页完整流程、PPTX 导出、服务器、CI 或独立验收。

## 复现

脚本与本次实际执行脚本的业务步骤一致，提交版仅调整输出目录并整理格式；本次的执行证据使用的是整理前脚本。请使用隔离数据目录，确认 18767、18768、18769 端口未被占用。本机模型须已启动。

从项目根目录的 `backend/` 开始：

```sh
uv sync --frozen
export YCY_TEST_OUTPUT_DIR="$(mktemp -d "${TMPDIR:-/tmp}/ycy-plan-check.XXXXXX")"
export LLM_MODE=real LLM_LOCAL_STRUCTURED=true
export LLM_BASE_URL=http://127.0.0.1:11434/v1 LLM_API_KEY=ollama
export LLM_MODEL=qwen3.5:9b-q4_K_M LLM_LOCAL_DISABLE_THINKING=true
export LLM_PLAN_TIMEOUT_SECONDS=420 LLM_PLAN_MAX_RETRIES=0 LLM_PLAN_MAX_TOKENS=2048
export DATA_DIR="$YCY_TEST_OUTPUT_DIR/data" DATABASE_PATH="$YCY_TEST_OUTPUT_DIR/test.db"
uv run --frozen python -m uvicorn app.main:app --host 127.0.0.1 --port 18768
```

保持后端运行，在具有相同 `YCY_TEST_OUTPUT_DIR` 的另一个终端进入 `backend/`，执行：

```sh
PYTHONPATH=. uv run --frozen python ../docs/acceptance/plan-real-a697-20261210/planning_http_smoke.py
PYTHONPATH=. uv run --frozen python ../docs/acceptance/plan-real-a697-20261210/stale_real_smoke.py
PYTHONPATH=. uv run --frozen python ../docs/acceptance/plan-real-a697-20261210/recovery_smoke.py
```

`recovery_smoke.py` 会在隔离目录启动自身的 18769 测试后端，并将 18767 作为不可达模型地址；它不会停止已有 Ollama。输出保存在 `YCY_TEST_OUTPUT_DIR`。完成后在第一个终端用 Ctrl+C 停止测试后端。

自动测试：

```sh
uv run --frozen pytest -q tests/test_plan_provider.py tests/test_plans_v2.py tests/test_deck_v2.py tests/test_analysis_provider.py tests/test_fact_preservation.py tests/test_provider_context.py tests/test_plan_provider_recovery.py
```
