# 文字模型自动回退：实现与本地验证

基线：`a697a0a23477f33f1c785eb2245faa270465303b`。本轮修改的代码与测试绑定于[tested-source.json](tested-source.json)，结果见[checks.json](checks.json)及[浏览器摘要](browser-summary.json)。这些是实现者的本地验证，不是其他成员的独立验收。

## 行为与边界

单页分析和整套规划默认仍严格报错。显式开启回退后，受支持的模型故障、无效结构化输出或整体真实尝试超时改用Mock；成功时保留real。每份结果持久保存实际模式及安全原因，向导、单页预览和从计划建立的编辑页面显示“已自动回退 Mock”。

真实尝试默认且最多60秒，包含Provider重试；不保证整个排队/生成/下载在60秒完成。缺真实配置仍启动失败，输入、容量、事实、权限和revision校验保留。Mock本身的错误不被吞掉。恢复后下一次请求仍先尝试real。配置见[MODEL-FALLBACK.md](../../MODEL-FALLBACK.md)。

## 实际执行结果

- 完整后端：**520通过，0失败，0跳过**，278.97秒；含45项新增回退测试。既有Starlette/httpx弃用警告1项保留。
- 完整前端：**82通过**，含7项新增模式提示测试；typecheck、lint、build通过。
- 实际Chromium＋本机后端：普通Mock向导回归通过；单独受控HTTP503故障流程通过，包括六页PPTX、单页PNG、明确事实确认、刷新保留提示、进入页面编辑仍显示提示、上游错误正文不进入页面。
- 修改的Python文件Ruff、契约严格检查和源码快照检查通过。契约、锁文件未修改，没有新增依赖。

## 可复现命令

在安装Python3.12、Node22和锁定依赖后：

```sh
cd backend
uv sync --frozen
uv run --frozen python -m playwright install chromium
uv run --frozen pytest -q
uv run --frozen ruff check app/config.py app/providers/fallback.py app/services/analysis.py app/services/plans.py app/services/studio.py app/services/deck.py tests/test_fallback_policy.py tests/test_analysis_fallback.py tests/test_plan_fallback.py ../tests/e2e/test_model_fallback_browser.py
cd ../frontend
npm ci
npm run test:unit -- --run
npm run typecheck
npm run lint
npm run build
cd ../backend
uv run --frozen pytest -q ../tests/e2e/test_model_fallback_browser.py ../tests/e2e/test_wizard_browser.py
uv run --frozen python ../scripts/check_contracts.py --strict
uv run --frozen python ../scripts/check_snapshot.py
```

本次Windows实际使用现有Python3.12锁定环境及独立目录的3项PPTX依赖，通过进程PYTHONPATH加载；不宣称全新uv冻结安装成功。Node22.18.0/npm10.9.3按现有锁文件离线安装成功，既有engine/deprecated警告保留，未升级依赖或执行新的依赖审计。浏览器测试各自使用新临时数据库、回环端口和合成资料，不读写用户业务数据。测试日志、JUnit、合成截图与下载文件留在本地本轮目录，公开摘要不含Cookie、业务数据库或本机绝对路径。

## 尚未验证

未连接刘子熙电脑或其他真实模型，未执行Linux Docker构建、现网切换、旧业务数据迁移/恢复或独立成员验收。上线需将包含本次提交的镜像与前端部署到候选，显式配置回退后复验，再按既有发布流程切换。不得把本机故障服务的503测试写成实际模型联调通过。

AI用途：检查现状、实现回退与提示、回归测试及文档整理。真实人工参与：用户提出并授权自动回退要求；模型unknown，耗时null。未代填成员日志或贡献点，未修改GitLab治理台账。
