# 邮箱注册与账号找回

账号页位于 `/account`。**新账号只接受邮箱注册。** 不需要开通短信服务。已有手机号账号可以继续使用原密码登录，作品和账号归属不变。短信仅用于已配置该服务的旧账号找回密码，启用短信也不会开放手机号注册。

## 选择运行方式

| 环境 | 设置 | 用户看到的结果 |
| --- | --- | --- |
| 本机开发 | `APP_ENV=development`、`VERIFICATION_MODE=development` | 用邮箱演练注册，页面展示开发验证码，未实际发送 |
| 公网未配置 | `APP_ENV=production`，没有可用通道 | 暂停注册及找回密码，显示提示，保留登录入口 |
| 公网已配置 | `APP_ENV=production`、`VERIFICATION_MODE=live`（兼容原有 `smtp`） | 邮件配置完整且邮件限额大于零时开放邮箱注册。仅配置短信时暂停注册。页面不回显验证码 |

模型的 Mock 开关与账号验证独立。生产模式拒绝开发验证码。测试数据库应与公网数据库分开。

## 配置发件邮箱

1. 选择可发信的邮箱，按邮箱服务商说明开启 SMTP，获取服务器地址、加密方式、端口及授权码。使用服务商允许的发件地址。
2. 将以下设置写入应用实际读取的后端私有环境。空值需要按服务商配置补齐。不要将授权码写入仓库、前端、截图、命令行参数或聊天。已有环境只修改需要的条目，保留其他配置。

```dotenv
VERIFICATION_MODE=live
SMTP_HOST=
SMTP_PORT=465
SMTP_SECURITY=auto
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
VERIFICATION_EMAIL_DAILY_LIMIT=100
```

`SMTP_USER` 为登录名，`SMTP_PASSWORD` 填服务商签发的授权码或专用密码。`SMTP_FROM` 为单个纯邮箱地址，留空时使用邮箱格式的登录名。`auto` 在 587 端口先升级 STARTTLS，其他端口使用 TLS 直连。可按服务商要求显式选择 `starttls` 或 `ssl`。升级失败会终止发送。参见 [Python SMTP 客户端文档](https://docs.python.org/3/library/smtplib.html)。

## 可选的旧手机号账号密码找回

没有旧手机号账号可跳过本节，保留 `SMS_PROVIDER=disabled`。如需支持旧账号找回，按[华为云接口说明](https://support.huaweicloud.com/api-msgsms/sms_05_0001.html)准备短信应用、已通过审核的签名通道和密码重置验证码模板。模板须能接收一个六位数字参数。如注明有效期，请与应用的 10 分钟一致。按[鉴权说明](https://support.huaweicloud.com/api-msgsms/sms_05_0046.html)使用短信应用自身的凭据，并确保服务器时钟准确。

```dotenv
VERIFICATION_MODE=live
SMS_PROVIDER=huawei
HUAWEI_SMS_ENDPOINT=
HUAWEI_SMS_APP_KEY=
HUAWEI_SMS_APP_SECRET=
HUAWEI_SMS_SENDER=
HUAWEI_SMS_TEMPLATE_ID=
HUAWEI_SMS_SIGNATURE=
VERIFICATION_SMS_DAILY_LIMIT=30
```

- `HUAWEI_SMS_ENDPOINT` 填控制台显示的应用接入地址。本版支持 HTTPS、443 端口和 `*.myhuaweicloud.com` 主机，自动补齐 `/sms/batchSendSms/v1`。
- `APP_KEY`、`APP_SECRET` 对应短信应用的凭据。填写上面带 `HUAWEI_SMS_` 前缀的变量。不要使用云主账号密码。
- `HUAWEI_SMS_SENDER` 填签名通道号，`HUAWEI_SMS_TEMPLATE_ID` 填对应模板 ID。通用模板还需在 `HUAWEI_SMS_SIGNATURE` 填审核通过的签名名称，其他模板留空。
- 用户输入 11 位中国大陆手机号，允许加 `+86`。发给服务商时使用带国家码的号码。请求获受理后仍需实际收件确认。
- 尚未开通时保持 `SMS_PROVIDER=disabled`。短信可能计费，先在供应商侧设置消费限制，按需降低应用发送限额。

## 部署与检查

新建环境参考 [生产部署](DEPLOYMENT.md) 与 [生产变量样例](../deploy/production.env.example)。现有实例要核对生效的 Compose 文件、环境覆盖和数据卷。仅编辑未被容器读取的文件不会生效。默认开发用 `compose.yaml` 和本机启动脚本会指定开发验证码。不要把这些开发配置直接用于公网。

升级前先备份原数据。在隔离环境构建并验证新版本，再用原项目、原卷和更新后的配置重建应用容器。首次运行会自动添加发送记录表和索引，不删除用户及作品。升级前已签发的验证码可能需要重新获取。不要删除卷。

1. 打开账号页的注册标签，确认只有邮箱输入框。建立会话后，`GET /api/v2/auth/me` 的 `verificationChannels.email` 反映邮箱通道配置，`sms` 仅用于旧账号找回。通道配置不能证明实际收件。
2. 输入手机号时应无法获取注册验证码。直接用手机号请求注册验证码或提交注册，服务端均应返回 HTTP 422。升级前签发的手机号验证码也不能用于注册。
3. 用自己控制的邮箱收件。真实注册验证码请求返回 `challengeId`、`expiresIn` 和 `mode=smtp`，不应出现 `developmentCode`。不要分享会话、验证码或凭据。
4. 用收到的码注册，退出再登录。满 60 秒后发起找回密码，确认新密码可登录、旧密码失效。已有手机号账号可用原密码登录。不要向第三方地址发送测试消息。

## 故障定位

| 现象 | 检查项 |
| --- | --- |
| 验证方式未开通 | 核对运行中的后端配置和模式、凭据是否填全、限额是否为零。不要粘贴完整环境变量 |
| 邮件发送失败 | 核对 SMTP 开关、发件地址、授权码、端口、TLS 方式和服务器出站连接 |
| 短信发送失败 | 核对应用接入地址、签名通道与模板对应关系、时钟、服务余额和发送限制 |
| 已受理但未收到 | 查看垃圾邮件、短信拦截或供应商侧送达记录 |
| 请求过于频繁 | 同一地址注册与找回共用 60 秒间隔。真实发送按滚动 24 小时计数，每地址最多 10 次，默认全站邮件 100 次、短信 30 次。失败的服务商请求也计数 |
| 验证码无效 | 核对地址和用途。验证码 10 分钟有效，最多验证 5 次。重发成功会替代同用途旧码，发送失败保留上一条未过期的有效码 |

## 本地复验

在仓库根目录运行以下命令。测试使用临时数据库和模拟服务商，无需真实凭据。

```sh
cd backend
uv run --frozen pytest -q tests/test_accounts_v2.py tests/test_verification_channels.py tests/test_operations_v2.py
cd ../frontend
npm ci
npm run test:unit -- --run tests/account-verification.spec.ts
npm run typecheck
npm run build
```
