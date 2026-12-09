# 一键成艺 · 演示系统源码

把活动文字、模板和图片整理成海报或公众号配图。前端使用 Vue 3、TypeScript 和 Vite，后端使用 FastAPI、SQLite、Pillow 与 Chromium 排版。

本仓库由独立源码快照持续开发，保留来源署名。本轮在 [`a697a0a`](https://github.com/zmxcv294/yijianchengyi-demo/commit/a697a0a23477f33f1c785eb2245faa270465303b)基线上补充可选的文字模型自动回退（2026-12-10）。上轮被测文件摘要见 [收尾验证](docs/acceptance/hardening-20261209/README.md)；该历史结果不替代本轮验证。各人负责范围、证据和下一步见 [成员任务与进度公示](docs/PROGRESS.md)。

演示入口：[公网演示](https://113.44.46.58/)。2026-12-09 的健康检查报告 `mock`；该历史检查不能证明当前线上版本。本轮没有切换公网，GitHub 最新代码与现网版本需分别确认。

## 默认 Mock，哪些是真实实现

Mock 指用本地规则和占位素材演示处理流程：文字按规则提取并检查字段，图片生成抽象占位图或简单颜色变体，开发验证码直接显示在页面。默认不需要 API Key，不发送真实邮件或短信，也不调用真实大模型。

数据库保存、账号密码散列、图片解码与裁剪、事实确认、任务队列、服务端排版以及 PNG/JPG/PDF 文件下载均为实际实现。系统提供海报、公众号配图两类共 **12 个当前版本模板**，每类包含六种风格；文件中同时保留旧模板版本。

完整功能和限制见 [功能说明](docs/FEATURES.md)。[模板社区历史需求原型](docs/community-proposal/README.md)保留早期离线讨论，与已合入的真实社区分别说明。

公网演示可显式启用 `LLM_FALLBACK_TO_MOCK=true`：单页分析和整套规划遇到已识别的模型故障或超过等待上限时，转用本地规则，并保存和显示“已自动回退 Mock”警告。默认等待上限60秒；默认严格报错及真实模式缺配置检查仍保留。配置、范围与复验步骤见 [文字模型自动回退](docs/MODEL-FALLBACK.md)。此项代码更新不代表现网已切换。

## 2026-12-10 当前进展

- 已补充可配置的文字模型自动回退。本轮完整后端 **520项**、前端 **82项**通过；本机浏览器用受控HTTP503跑通回退后的六页PPTX和单页PNG下载，刷新及编辑保留Mock提示。普通Mock向导也重新通过，见[本轮验证](docs/acceptance/model-fallback-20261210/README.md)。尚未进行实际模型、公网切换或独立成员验收。

- PR #13–17 已合入：整套规划、事实确认、从确认计划批量建页、图片式 PPTX，以及真实规划 Provider 的服务接线已有实现。
- 新建 `article_image` 计划未指定风格时，默认使用 `modern` / `article-image-modern-v2`；显式其他风格仍保留，已有计划不自动迁移。
- 上轮演示前收尾实跑 **后端完整475项、前端75项通过**。空正文测试已对齐并保留规划/建页两层拦截；下载会话过期缓存已修补。历史结果与范围见 [收尾验证](docs/acceptance/hardening-20261209/README.md)。
- **整套创作向导已接通**：首页或顶栏“多页演示”→输入资料/主题/页数→大纲与事实确认→批量生成→PPTX/PDF下载。本分支已完成实际浏览器与Mock后端闭环；真实模型及新版公网仍待复验，见 [向导说明](docs/WIZARD.md)。
- 图片式 PPTX 每页是一张图片，文字不可在 PowerPoint/WPS 中分别编辑；修改内容需回网站重新生成。

详见 [功能边界](docs/FEATURES.md)、[规划服务](docs/PLAN.md)、[建页与导出](docs/DECK.md) 和 [本轮证据](docs/acceptance/status-20261209-ba39d13/README.md)。

## Windows 快速启动

准备 Python 3.12、uv、Node.js 22.18 及以上的22系列版本与 npm。首次安装依赖和 Chromium 需要联网。

```powershell
git clone https://github.com/zmxcv294/yijianchengyi-demo.git
cd yijianchengyi-demo
powershell -ExecutionPolicy Bypass -File .\scripts\start_demo.ps1
```

打开 **http://127.0.0.1:8000**。脚本按锁文件安装依赖、构建前端、补齐真实模板缩略图，然后启动本地 Mock 服务；不需要创建 `.env`。保持终端运行，按 Ctrl+C 停止，已有数据保留。

后续启动可跳过依赖安装：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_demo.ps1 -SkipInstall
```

端口已占用时，可加 `-Port 8001`，再打开脚本输出的新地址。Linux 和前后端分别开发的步骤见 [开发与测试](docs/DEVELOPMENT.md)。

## 演示一次完整创作

1. 进入“开始创作”，填写原文或选择完整活动示例，点击“分析需求并推荐模板”。
2. 手动选择模板，处理并检查信息；逐字段对照，补齐时间、地点等内容，确认事实。
3. 可上传 JPG/PNG，或从素材库选择图片；也可调整文字字号、颜色、坐标和图片适配。
4. 确认后生成，放大查看并下载 PNG、JPG 或 PDF。2 倍导出是普通像素放大。
5. 在“我的作品”中继续编辑、重命名、复制或删除。新稿先暂存在当前浏览器，保存或分析后才进入服务端作品列表。

匿名模式即可使用核心流程。注册使用醒目标识的开发验证码；登录时是否导入匿名作品由用户明确选择。模板和公共素材发布需要另一位审核员，管理员通过交互式命令创建，没有默认密码。

## 测试与文档

最新核验与历史结果分列于 [验证记录](docs/VALIDATION.md)。2026-11-20 的依赖审计属于历史记录，本轮没有重新执行 npm 审计、前端构建或浏览器验收。默认启动脚本显式使用 Mock；真实服务配置与实际推理需另行复验。

- [成员任务与进度公示](docs/PROGRESS.md)
- [功能与原需求剩余差距](docs/FEATURES.md)
- [开发、测试与故障排查](docs/DEVELOPMENT.md)
- [API 说明](docs/API.md)
- [部署准备、外部服务与数据备份](docs/DEPLOYMENT.md)
- [文字模型自动回退 Mock](docs/MODEL-FALLBACK.md)
- [来源署名](NOTICE.md) 与 [源文件快照清单](PUBLICATION.json)

本次发布没有新增项目级开源许可证。中文字体的 [OFL 许可](assets/fonts/OFL.txt) 和 [上游来源](assets/fonts/SOURCE.md) 随文件保留。
