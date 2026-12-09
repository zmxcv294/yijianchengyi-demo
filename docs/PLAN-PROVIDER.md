# 真实整套规划 Provider

## 接口

`await RealPlanProvider().generate(data, settings)` 接收服务端构造的 `rawText`、`scenario`、`style`、`pageCount`、`candidateTemplates` 和 `outline`，返回 `{plan, missing, questions}`。候选模板提供 `id`、`scenario`、`style`、`titleMaxChars`、`bodyMaxChars`；客户端不能指定候选。

Provider 不修改数据库。PR #17 已将其接入规划服务：事务外异步调用、返回后复查 revision、保存结果及 `analysisMode=real`。新建横版计划未指定风格时使用 modern v2；显式其他风格和旧计划按现有数据处理。当前接线测试使用注入的假Provider，实际模型HTTP、网页及服务器联调仍待复验，见 [当前核验](acceptance/status-20261209-ba39d13/README.md)。

单次请求返回结构化 JSON，后端检查页数、顺序、同一候选模板、类型、容量、原文事实和大纲。为降低编造风险，每页正文片段必须可在原文逐字定位；无法定位时拒绝，不自动截断。此规则较保守，可能拒绝合理润色；标题及无法可靠识别的事实仍需人工确认。

缺失必填信息时返回 `missing/questions`；Provider 本身在不可达、超时、响应截断或校验失败时抛出 `PLAN_GENERATION_FAILED`。规划服务默认保留此错误；显式启用 `LLM_FALLBACK_TO_MOCK=true` 后，可对受支持的模型失败或等待超时改用本地规则，保存 `analysisMode=mock` 和可见警告。Provider 直接调用不包含这层回退。事实冲突、容量及版本错误继续拦截，见 [自动回退说明](MODEL-FALLBACK.md)。

## 本机模型测试

仅在明确需要真实模型时执行；默认自动测试仍使用模拟传输。启动本机 Ollama 并安装 `qwen3.5:9b-q4_K_M`，在 `backend/` 目录执行：

```sh
export LLM_MODE=real LLM_LOCAL_STRUCTURED=true
export LLM_BASE_URL=http://127.0.0.1:11434/v1
export LLM_API_KEY=ollama LLM_MODEL=qwen3.5:9b-q4_K_M
export LLM_PLAN_TIMEOUT_SECONDS=420 LLM_PLAN_MAX_RETRIES=0 LLM_PLAN_MAX_TOKENS=2048
PYTHONPATH=. uv run --frozen python ../scripts/plan_model_smoke.py
PYTHONPATH=. uv run --frozen python ../scripts/plan_model_smoke.py --missing-time
```

`ollama` 是本机服务占位值，不提供鉴权。默认规划超时为 120 秒，重试 0 次，输出上限 4096 token；上述 420 秒是历史测试配置，不是性能保证。通过规划服务调用并启用自动回退时，真实尝试另受 `LLM_FALLBACK_TIMEOUT_SECONDS` 的总等待上限约束（默认且最多60秒）；直接运行 Provider 测试不经过此包装。本地回环地址只指当前后端所在网络命名空间；服务器联调须由部署负责人配置受保护通道。

## 自动测试

```sh
cd backend
uv run --frozen pytest -q tests/test_plan_provider.py tests/test_analysis_provider.py tests/test_fact_preservation.py tests/test_plans_v2.py
uv run --frozen ruff check app/providers/plan.py app/config.py tests/test_plan_provider.py ../scripts/plan_model_smoke.py
```

本次测试详情及限制见 `docs/acceptance/plan-provider-20261209/README.md`。
