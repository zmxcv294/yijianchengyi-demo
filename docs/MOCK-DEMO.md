# 纯 Mock 演示与升级准备

本轮以已合并 PR [#22](https://github.com/zmxcv294/yijianchengyi-demo/pull/22)、[#24](https://github.com/zmxcv294/yijianchengyi-demo/pull/24)、[#23](https://github.com/zmxcv294/yijianchengyi-demo/pull/23)后的 `main` 基线 `d9c42502de2f74cc11f072f033e1436e1f49f782` 做集成检查。PR [#21](https://github.com/zmxcv294/yijianchengyi-demo/pull/21)尚未合并。测试数量以本轮实际命令输出为准，历史通过数不转记到本轮。

本轮完整后端522项、前端88项、浏览器3项及前端typecheck/lint/build通过；新增纯Mock单页PNG与六页PPTX检查中模型端点调用数为0。完整范围见 [集成验证](acceptance/integrated-mock-20261210/README.md)。这些本机结果不替代公网、PowerPoint/WPS人工打开或独立成员验收。

这次演示直接使用文字、图片 Mock，不等待本地大模型、Mac开机或SSH隧道。原文提取和大纲由本地规则处理；数据库、事实确认、图片解码、服务端排版和下载实际执行。它能演示创作流程，不能作为真实模型语义能力的证明。

## 本地启动

准备 Python 3.12、uv、Node.js 22及npm；首次安装依赖和Chromium需要联网。从仓库根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_demo.ps1
```

脚本强制使用 `LLM_MODE=mock`、`IMAGE_MODE=mock` 和开发验证码，不需要模型密钥或`.env`。打开 http://127.0.0.1:8000，保持终端运行。后续可加 `-SkipInstall`；端口占用时加 `-Port 8001` 并使用新地址。按Ctrl+C停止服务，已有本地数据保留。Linux手动启动见[开发说明](DEVELOPMENT.md)。

## 课堂演示顺序

演示前先用同一份资料完整操作一次，并提前下载文件作为展示备份。确认页面显示Mock标识，不在演示时切换到真实模式。

1. **单页海报：** 进入“开始创作”，点击“完整活动文案”，再点“分析需求并推荐模板”；选择模板，逐项核对原文和字段。缺失时间、地点、主办方或正文时先补齐，不跳过校验。
2. **事实与排版：** 确认重要事实；可上传JPG/PNG或采用无图布局，调整文字字号、颜色、坐标或图片适配。修改后重新核对并确认，生成预览。
3. **单页下载：** 放大查看结果，下载PNG与PDF，实际打开核对文字和排版。PNG为实际渲染图片，PDF为栅格封装；2倍导出是像素放大。
4. **六页演示：** 从顶栏“多页演示”进入向导，点击“填入演示样例”，保留现代主题、6页，点“生成整套大纲”。自己的资料应包含足够正文，推荐使用明确的`标题：`、`时间：`、`地点：`、`主办方：`标签。
5. **集中确认：** 检查六页标题和正文、缺失提示与事实列表，补齐后重新规划，点击“确认本版大纲与事实”。改资料、大纲、主题或页数会使原确认失效，需重新规划与确认。
6. **生成与放映：** 点击“生成全部页面 / 恢复项目”，等待各页预览完成；下载PPTX与PDF并实际打开。图片式PPTX每页是一张图片，能放映，不能在PowerPoint/WPS中分别编辑文字和图片。修改内容应回网站再生成。

有错误时使用页面的重试、刷新进度或单页重试入口；保留错误信息和请求编号。资料不够或模板容量不足时先修正输入，不能把出现按钮或生成空页当作完成。

## Mock范围与账号

| 范围 | 本次行为 |
| --- | --- |
| 文字 | 本地规则提取、分段和检查，不调用真实模型，也不等待自动回退 |
| 图片生成/变体 | 有标识的占位图或简单颜色变化；上传图片仍真实解码与适配 |
| 匿名创作 | 可走核心单页及多页流程，无需先注册 |
| 本机账号 | 启动脚本用开发验证码，页面显示验证码，不发送邮件或短信 |
| 公网账号 | 保留原有生产验证码、邮件、Cookie和权限配置；文字/图片Mock覆盖不改变这些设置 |

## Docker本地独立测试

以下仅用于**本地新建测试项目**，不是现网升级命令。示例选择8001端口，先确认其空闲；`-p ycy-mock-local`使用独立项目及数据卷。

```sh
export DEMO_PORT=8001
docker compose -p ycy-mock-local -f compose.yaml -f compose.mock.yaml build
docker compose -p ycy-mock-local -f compose.yaml -f compose.mock.yaml run --rm --no-deps app python -m app.rendering --missing --directory /app/data/template-previews
docker compose -p ycy-mock-local -f compose.yaml -f compose.mock.yaml up -d --wait
```

打开 http://127.0.0.1:8001。`compose.mock.yaml`只覆盖app的三个变量：`LLM_MODE=mock`、`IMAGE_MODE=mock`、`LLM_FALLBACK_TO_MOCK=false`；它本身没有镜像、端口或数据卷，不能单独运行。Windows Docker用户可在PowerShell用 `$env:DEMO_PORT='8001'` 设置端口，后续命令相同。

## 公网升级前提与配置

最新源码尚未完成本轮公网部署。健康接口返回`mock`只证明当时的配置模式，不能证明运行的源码SHA、镜像或全部功能。当前协作环境没有可用服务器SSH凭据，部署负责人在华为云终端执行。

升级前先核对现有容器的Compose项目名、全部基础/覆盖文件、镜像ID、挂载数据卷、端口、环境文件、TLS及账号配置，保存数据库与图片备份并验证可恢复。先在独立端口和新测试卷完成候选镜像及网页检查，再安排实际切换。

现网要叠加Mock覆盖，必须沿用**实际部署的同一套基础Compose和项目名**，保留原命令中的全部`-f`、`-p`、`--env-file`等参数，最后追加`-f compose.mock.yaml`。以下只有配置校验示意，全部占位符先按已核对的原部署替换：

```sh
docker compose -p EXISTING_PROJECT -f /absolute/path/to/VERIFIED_BASE.yaml -f /absolute/path/to/compose.mock.yaml config --quiet
```

若原部署还使用其他覆盖文件，仍须按原顺序保留。不要直接换成仓库的`compose.production.yaml`：它的项目名和卷名可能与现网不同，造成进入另一套空数据。Mock覆盖不负责迁移数据，也不会更新旧镜像中的代码。

完成候选验证、备份恢复和其他成员复验后，使用确认过的部署方案切换，记录完整源码SHA、镜像ID、数据卷、配置模式和公网复验结果。不运行`down -v`或删除数据目录来升级。通用生产配置说明见[部署文档](DEPLOYMENT.md)；真实模型接入和自动回退可在本次Mock演示后另行验真。
