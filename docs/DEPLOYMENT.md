# 部署准备与运行数据

已有公网演示，入口由 [首页](../README.md) 提供。2026-12-09的历史HTTPS健康检查返回200、`mode=mock`；该结果不能证明当前源码SHA。最新合并基线 `d9c42502de2f74cc11f072f033e1436e1f49f782`尚未完成本轮公网部署。当前协作环境没有可用服务器SSH凭据，部署负责人在华为云终端执行候选升级与复验。

本轮先采用纯Mock：用独立端口和新测试卷验证候选镜像及单页、六页网页流程，再核验旧账号/作品、数据库与图片备份恢复及回退，最后切换并记录完整SHA、镜像ID、实际数据卷和模式。真实模型验真另行推进，无需等待Mac或SSH隧道。具体操作见 [Mock演示指南](MOCK-DEMO.md)；健康接口的通用版本号不能代替源码追溯。

## 本机演示

Windows 从仓库根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_demo.ps1
```

打开 http://127.0.0.1:8000。后续可加 `-SkipInstall`，端口冲突可加 `-Port 8001`。脚本显式设置文字 Mock、图片 Mock 和开发验证码，不需要密钥。Linux 手动启动见 [开发说明](DEVELOPMENT.md)。

启动前会由 Chromium 生成缺失模板的真实缩略图，已有缓存不覆盖。数据库、图片解码、裁剪、排版、导出和密码散列均实际执行；Mock 仅替代尚未配置的外部处理。开发验证码显示在页面，未发送邮件或短信。

## Docker Compose 本机准备

仓库保留Dockerfile、基础开发/生产Compose与`compose.mock.yaml`覆盖文件。以下仅为本地独立测试示例，不是现网升级；先确认8001端口空闲。

```sh
export DEMO_PORT=8001
docker compose -p ycy-mock-local -f compose.yaml -f compose.mock.yaml build
docker compose -p ycy-mock-local -f compose.yaml -f compose.mock.yaml run --rm --no-deps app python -m app.rendering --missing --directory /app/data/template-previews
docker compose -p ycy-mock-local -f compose.yaml -f compose.mock.yaml up -d --wait
```

打开http://127.0.0.1:8001。本机配置只将端口绑定到`127.0.0.1`，`-p`指定独立项目与测试卷。缩略图来自真实模板和固定试填文字，不涉及模型调用。避免用`docker compose down -v`或删除数据目录作为升级方式。

`compose.mock.yaml`只覆盖app环境中的`LLM_MODE=mock`、`IMAGE_MODE=mock`、`LLM_FALLBACK_TO_MOCK=false`。它不修改项目名、卷、端口、账号或邮件配置，必须与实际部署的同一套基础Compose叠加。现网先核对原有全部`-f`、`-p`、`--env-file`及挂载，再追加覆盖文件。不得为套用示例盲切`compose.production.yaml`，否则可能换项目和数据卷；配置校验示意与升级前提见 [Mock演示指南](MOCK-DEMO.md)。

## 生产单机配置

以下用于**新建生产环境**。已有公网实例必须沿用核实过的项目名、基础Compose、数据卷和入口，完成备份与独立候选验证后再升级，不能直接照搬本节启动命令替换现网。

1. 准备 Linux 主机、域名、TLS 证书和 Docker Compose。当前使用 SQLite 与本地文件，应用只运行一个进程；进程内部默认两个生成 worker，不能把增加 Uvicorn worker 视为容量已达标。
2. 将 `deploy/production.env.example` 复制到根目录 `.env.production`，在服务器本地填写实际配置。密钥只留在后端环境变量，禁止放入 `VITE_*`、前端、截图或仓库。
3. `APP_ALLOWED_ORIGINS` 填实际 HTTPS 完整 origin，不带路径。生产 Cookie 使用 Secure、HttpOnly、SameSite=Lax。生产禁止开发验证码。新用户注册需按[账号验证配置](ACCOUNT-VERIFICATION.md)启用邮箱验证，无需短信服务。
4. 审阅 Compose 配置，再构建、补缩略图、启动：

   ```sh
   docker compose -f compose.production.yaml config --quiet
   docker compose -f compose.production.yaml build
   docker compose -f compose.production.yaml run --rm --no-deps app python -m app.rendering --missing --directory /app/data/template-previews
   docker compose -f compose.production.yaml up -d
   ```

5. 按 `deploy/nginx.conf.example` 替换域名和证书路径，使用 TLS 反向代理。先运行 `nginx -t`，确认配置正确后再加载。
6. 配置真实服务后，实际验证注册、找回密码、用户隔离、上传、生成、导出、任务失败、断网恢复、服务重启及备份恢复。配置已填写不等于供应商调用已成功。

## 外部服务的真实边界

| 服务 | 配置与当前边界 |
| --- | --- |
| 文字模型 | 后端 HTTPS Chat Completions 兼容 JSON 接口；需 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` |
| 真实文生图 | HTTPS `/images/generations` 的 `b64_json` 返回；拒绝远程图片 URL，实际解码后进入图库 |
| 真实图生图 | 供应商协议尚未确定，当前 real 调用明确报配置错误 |
| 邮箱验证码 | `VERIFICATION_MODE=live`（兼容旧值 `smtp`）及 `SMTP_*`。支持 TLS 直连和 STARTTLS |
| 已有手机号账号找回密码 | 仅在需要兼容旧账号时配置 `SMS_PROVIDER=huawei` 及应用、通道和模板。默认关闭。仅开启短信无法注册新账号 |

默认 `LLM_MODE=mock`、`IMAGE_MODE=mock`。本次演示使用Mock覆盖并关闭自动回退，不依赖模型配置；公网账号仍保留原有生产验证码、邮件和Cookie设置。以后切真实模式时，缺配置仍会报错；可显式设置 `LLM_FALLBACK_TO_MOCK=true`，对受支持的文字模型失败或等待超时回退并标注，等待上限默认且最多60秒。生产示例的回退开关不等于现网已生效，详见 [文字模型自动回退](MODEL-FALLBACK.md)。

已有适配器测试使用模拟传输和失败响应，不能替代真实供应商验证。管理员运行模式切换只改变当前进程配置，要求队列空闲，重启后恢复环境变量设置。升级代码和环境变量需更新镜像及重新创建容器；仅重载Nginx不能启用本次功能。

## 管理员与审核

没有默认管理员账号或密码。服务首次运行并初始化数据库后，在 `backend/` 的另一个终端执行：

```sh
uv run --frozen python ../scripts/create_admin.py
```

按交互提示输入账号地址和两次密码，密码不回显。命令默认使用“系统管理员”昵称，如需指定可加 `--nickname`。普通注册不会提权；公共素材和模板必须由另一位审核员或管理员审核，作者不能自审。

## 备份与恢复

本机数据库及图片位于 `data/`，生产配置使用持久卷。只备份数据库文件可能得到不一致状态，仓库提供 SQLite backup API 与引用图片复制工具。

从 `backend/` 运行，使用一个尚不存在的唯一目标目录：

```sh
uv run --frozen python ../scripts/backup_data.py --output ../backups/first-backup
```

工具复制快照实际引用的不可变图片，记录 SHA-256；缺图或路径越界会失败，未完成备份的 manifest 标记为 `incomplete`。备份包含私有作品、账号信息和密码散列，应限制访问。保留旧版本及配置，恢复先在独立数据目录验证 manifest 和文件完整性，再切换服务路径。

单机账号跨会话保存不等于云存储或异地备份。容量、响应时间、真实浏览器兼容和完整原需求差距见 [功能说明](FEATURES.md)。
