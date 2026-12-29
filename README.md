# 一键成艺 · 演示系统源码

## R2 源码与许可

[应用基线 e36185c](https://github.com/zmxcv294/yijianchengyi-demo/commit/e36185c1b2bba1ad7db85270519c68e2604b0891) 支持海报、公众号配图和多页演示。默认使用本地规则处理文案与模拟配图，开发验证码只在页面显示。新注册使用邮箱。可下载 PNG、JPG、PDF 和每页为一张图片的 PPTX。正式使用前请人工核对标题、时间和地点。

项目原创程序代码采用 [MIT 许可证](LICENSE)。[署名和第三方许可](NOTICE.md) 随源码保留。仓库不提供账号密钥、个人数据、模型权重或甲方交付文件。

本机可用 Docker Compose 在项目根目录执行 `docker compose -f compose.yaml up -d --build`，然后访问 http://127.0.0.1:8000/ 。本机配置使用开发验证码，仅供本机试用。源码校验可运行 `python scripts/check_snapshot.py`。下方各阶段的复现记录和测试数据保留原有版本标注。

## 分阶段记录

> **单页海报分析修复任务** · [任务分工、复现样例和验收步骤](docs/poster-analysis/README.md)
>
> 复现提交为 [`f6f440c`](https://github.com/zmxcv294/yijianchengyi-demo/commit/f6f440cac9b6ac2302c19c3686262b06e7ea9fde)。开发从最新 `origin/main` 建分支。下方 12 月 19 日的双人调试说明保留作历史记录。

> **2026-12-19 交付候选版**　[开始调试与创建个人分支](00-开始调试.txt) · [01 模板社区与工作台](01-模板社区与工作台-Agent.txt) · [02 高级编辑与导出](02-高级编辑与导出-Agent.txt)
>
> 共同代码基线为 [`980f60c`](https://github.com/zmxcv294/yijianchengyi-demo/commit/980f60c2e74e97b348fc2066e64ed6c7e793daa4)，调试说明在后续提交中补入。默认使用 Mock。[查看本机 2B 实测、单页恢复步骤与限制](docs/CPU2-REVIEW.md)。下文保留此前各版本记录。

把活动文字、模板和图片整理成海报或公众号配图。前端使用 Vue 3、TypeScript 和 Vite，后端使用 FastAPI、SQLite、Pillow 与 Chromium 排版。

本仓库由独立源码快照持续开发，保留来源署名。本轮在 [`d9c4250`](https://github.com/zmxcv294/yijianchengyi-demo/commit/d9c42502de2f74cc11f072f033e1436e1f49f782)基线上进行合并后的Mock集成验证（2026-12-10）：PR #22、#24、#23已合入，#21尚未合并。各人负责范围、证据和下一步见 [成员任务与进度公示](docs/PROGRESS.md)。

演示入口：[公网演示](https://113.44.46.58/)。2026-12-09 的健康检查报告 `mock`；该历史检查不能证明当前线上版本。本轮没有切换公网，GitHub 最新代码与现网版本需分别确认。

## 默认 Mock，哪些是真实实现

Mock 指用本地规则和占位素材演示处理流程：文字按规则提取并检查字段，图片生成抽象占位图或简单颜色变体，开发验证码直接显示在页面。默认不需要 API Key，不发送真实邮件或短信，也不调用真实大模型。

数据库保存、账号密码散列、图片解码与裁剪、事实确认、任务队列、服务端排版以及 PNG/JPG/PDF 文件下载均为实际实现。系统提供海报、公众号配图两类共 **12 个当前版本模板**，每类包含六种风格；文件中同时保留旧模板版本。

完整功能和限制见 [功能说明](docs/FEATURES.md)。新用户仅可通过[邮箱验证码注册](docs/ACCOUNT-VERIFICATION.md)。已有手机号账号可以继续用密码登录。生产环境未开通邮件验证时暂停注册，仍允许已有账号登录和匿名创作。

[模板社区历史需求原型](docs/community-proposal/README.md)保留早期离线讨论，与已合入的真实社区分别说明。

**当前先采用纯Mock演示**，无需Mac、本地模型或SSH隧道，也不用等待真实调用失败。课堂操作、本地启动和公网候选升级要求见 [Mock演示指南](docs/MOCK-DEMO.md)。可选的文字模型自动回退另见 [配置说明](docs/MODEL-FALLBACK.md)；源码更新不代表现网已切换。

## 2026-12-10 当前进展

- PR #22、#24、#23已合入 `main`。本轮完整后端522项、前端88项、浏览器3项回归通过，前端typecheck、lint、build通过；新增纯Mock单页PNG及六页PPTX检查的模型端点调用数为0。完整范围见 [合并后Mock集成验证](docs/acceptance/integrated-mock-20261210/README.md)。最新代码尚未在本轮部署到公网，健康接口的模式不能代替源码SHA。
- 自动回退开发轮的后端520项、前端82项，以及受控HTTP503后的浏览器结果，保留为[历史验证](docs/acceptance/model-fallback-20261210/README.md)，不作为本轮合并后结果。

- PR #13–17 已合入：整套规划、事实确认、从确认计划批量建页、图片式 PPTX，以及真实规划 Provider 的服务接线已有实现。
- 新建 `article_image` 计划未指定风格时，默认使用 `modern` / `article-image-modern-v2`；显式其他风格仍保留，已有计划不自动迁移。
- 上轮演示前收尾实跑 **后端完整475项、前端75项通过**。空正文测试已对齐并保留规划/建页两层拦截；下载会话过期缓存已修补。历史结果与范围见 [收尾验证](docs/acceptance/hardening-20261209/README.md)。
- **整套创作向导已接通**：首页或顶栏“多页演示”→输入资料/主题/页数→大纲与事实确认→批量生成→PPTX/PDF下载。本分支已完成实际浏览器与Mock后端闭环；真实模型及新版公网仍待复验，见 [向导说明](docs/WIZARD.md)。
- 图片式 PPTX 每页是一张图片，文字不可在 PowerPoint/WPS 中分别编辑；修改内容需回网站重新生成。

详见 [功能边界](docs/FEATURES.md)、[规划服务](docs/PLAN.md)、[建页与导出](docs/DECK.md) 和 [历史检查证据](docs/acceptance/status-20261209-ba39d13/README.md)。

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

历史核验见 [验证记录](docs/VALIDATION.md)及对应验收目录，结果均绑定各自代码与环境。本轮执行合并后的Mock集成检查，不沿用旧测试数；2026-11-20的依赖审计仍为历史记录。默认启动脚本显式使用Mock，真实服务配置与实际推理需另行复验。

- [成员任务与进度公示](docs/PROGRESS.md)
- [功能与原需求剩余差距](docs/FEATURES.md)
- [开发、测试与故障排查](docs/DEVELOPMENT.md)
- [API 说明](docs/API.md)
- [部署准备、外部服务与数据备份](docs/DEPLOYMENT.md)
- [纯Mock课堂演示与升级准备](docs/MOCK-DEMO.md)
- [文字模型自动回退 Mock](docs/MODEL-FALLBACK.md)
- [来源署名](NOTICE.md) 与 [源文件快照清单](PUBLICATION.json)

本仓库的原创程序代码按 [MIT 许可证](LICENSE) 开放，适用范围和第三方声明见 [NOTICE.md](NOTICE.md)。中文字体的 [OFL 许可](assets/fonts/OFL.txt) 和 [上游来源](assets/fonts/SOURCE.md) 随文件保留。
