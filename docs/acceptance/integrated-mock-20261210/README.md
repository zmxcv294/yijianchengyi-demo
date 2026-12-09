# 三分支合入后的 Mock 集成验证

基线：`d9c42502de2f74cc11f072f033e1436e1f49f782`，包含已合入的PR #22、#24、#23；#21未合入。本轮在隔离副本核对全部256个GitHub文件后实施小修，不修改原GitLab工作区、用户数据库或现网。

## 调整

- 多页恢复共用同一Promise，避免并发恢复产生重复详情请求与轮询；新增回归修前5通过/1失败，修后6通过。
- 补齐“已有项目→列表加载失败→保留旧列表→重试恢复”测试，原HistoryPage业务已符合此行为，无需重写。
- 验真fixture、自建后端和客户端脚本显式要求关闭Mock回退；未来缺失时间复测只接受准确的time缺项与追问。历史time+body结果保留，并标为待解决问题；未据此声称Provider已修复或真实模型新复测通过。
- 新增`compose.mock.yaml`，只覆盖文字Mock、图片Mock及关闭回退，不改基础配置的项目名、数据卷、端口或账号服务配置。纯Mock演示、模型故障回退与严格验真分别说明。
- 更新合并后的公示、源码摘要及[Mock演示指南](../../MOCK-DEMO.md)。

## 实际结果

完整后端 **522通过，0失败、0跳过**，248.31秒；完整前端 **88通过**，typecheck、lint和build通过。浏览器 **3项通过**，105.38秒。摘要见[checks.json](checks.json)，代码及测试摘要见[tested-source.json](tested-source.json)，浏览器结果见[browser-summary.json](browser-summary.json)。

浏览器使用真实本机FastAPI、SQLite、Chromium和合成资料：

- **纯Mock**：单页PNG、六页PPTX、事实勾选、编辑、刷新通过；模型测试端点请求数为**0**，无需模型电脑或SSH隧道。
- **受控503**：真实模式请求本机故障服务后转Mock，单页和整套流程完成，警告持续可见；不连接外部真实模型。
- **普通Mock向导**：修改使确认失效、缺资料不能确认、丢失建页响应后幂等恢复、PPTX/PDF下载、编辑器/工作区往返、移动端无横向溢出通过。

Mock排版、数据库与导出实际执行；图片式PPTX每页一张图片。测试通过不代表真实模型语义质量、PowerPoint/WPS人工检查、容量或公网验收完成。

## 复现

安装Python3.12、Node22及锁定依赖后：

```sh
cd backend
uv sync --frozen
uv run --frozen python -m playwright install chromium
uv run --frozen pytest -q
cd ../frontend
npm ci
npm run test:unit -- --run
npm run typecheck
npm run lint
npm run build
cd ../backend
uv run --frozen pytest -q ../tests/e2e/test_model_fallback_browser.py ../tests/e2e/test_wizard_browser.py
uv run --frozen ruff check tests/test_plan_provider_recovery.py ../docs/acceptance/plan-real-a697-20261210/planning_http_smoke.py ../docs/acceptance/plan-real-a697-20261210/recovery_smoke.py ../docs/acceptance/plan-real-a697-20261210/stale_real_smoke.py ../tests/e2e/test_model_fallback_browser.py ../tests/e2e/test_wizard_browser.py
uv run --frozen python ../scripts/check_contracts.py --strict
uv run --frozen python ../scripts/check_snapshot.py
```

本轮Windows使用现有锁定Python3.12环境及隔离目录的3项PPTX依赖，通过进程PYTHONPATH加载，未宣称干净uv冻结安装成功。前端按现有锁文件离线安装，既有engine/deprecated及Starlette/httpx弃用警告保留，没有新增依赖、修改锁文件或新的依赖审计。Compose仅作YAML结构检查，未实际运行Linux Docker。

原始日志、JUnit、合成截图及下载文件保存在本轮本地目录；公开摘要不含Cookie、业务数据库或本机绝对路径。历史PR23结果JSON和日志未改写。未连接实际模型，未执行公网切换、旧数据恢复或其他成员独立验收。

AI用途：合并核对、小修、测试、纯Mock流程验证与文档维护。实际人工参与：用户完成三分支合并并提出Mock优先要求；模型unknown，耗时null。未代填成员贡献或GitLab台账。
