# 多用户 Web

每位用户使用本人中国大陆华为账号登录，按华为要求完成短信验证，获取自己的查询 API Key。下次打开网站可使用已有 Key 进入查询，`/api/v1/health` 同时校验 Key 和绑定的手机号。每次成功验证登录会签发新 Key 并撤销该账号的旧 Key。数据查询沿用华为健康只读导出器，响应临时整理后返回，数据库保存账号绑定、加密会话、续期时间、Key 哈希和限流计数。

启动后打开 [自助连接与查询](http://127.0.0.1:8080/)。页面可获取和提交验证码、显示或复制查询 Key，并下载返回的 JSON。部署在路径前缀下时，入口 URL 以 `/` 结尾，网关将此前缀下的页面、静态资产和 API 请求转发到对应服务。

## 部署

需要 MySQL 8.0 或更新版本的 InnoDB 数据库，字符集 `utf8mb4`。当前项目的目标库名为 `huawei`。服务默认在认证前要求 TLS，并校验证书及主机名。同一受控 VPC 的 MySQL 内网连接可显式配置 `HH_DB_TLS=disabled`。Unix socket 可用于本机集成测试。

| 环境变量 | 示例或用途 |
| --- | --- |
| `HH_DB_HOST` | MySQL 连接地址，优先使用 VPC 内网地址 |
| `HH_DB_PORT` | `3306` |
| `HH_DB_NAME` | `huawei` |
| `HH_DB_USER` | 数据库账号，例如 `huawei` |
| `HH_DB_PASSWORD_FILE` | 只读挂载的数据库密码文件 |
| `HH_DB_TLS` | 默认 `required`。同一受控 VPC 的内网地址可设为 `disabled`，等效于 JDBC 的 `useSSL=false` |
| `HH_DB_CA_FILE` | TLS 模式下的 RDS CA 证书路径，未设置时使用系统 CA |
| `HH_SESSION_KEY_FILE` | 只读挂载的 32 字节随机密钥文件，使用 64 个十六进制字符编码。所有副本和重启复用同一密钥 |
| `HH_DB_POOL` | 每进程数据库池上限，默认 `12` |
| `HH_TRUSTED_PROXY` | 可信 HTTPS 网关的源 IP，用于接收真实客户端 IP 和协议 |
| `HH_TRUSTED_PROXY_COUNT` | 在 `X-Forwarded-For` 中可信的代理数，默认 `1`。ALB 和 Istio 都追加地址时设为 `2` |

在 Secret 管理器中生成并备份会话加密密钥，限制文件及数据库的访问。迁移与日常服务可使用各自的数据库账号。迁移需要在目标库创建 `hh_accounts` 和 `hh_rate_limits`，日常服务需要这两张表的 `SELECT`、`INSERT`、`UPDATE`、`DELETE` 权限。

```sh
docker build --target multi-user -f web/Dockerfile -t huawei-health-multi-user .
```

为迁移 Job 和 Web 容器注入上述环境与挂载。迁移 Job 将容器参数设为 `--migrate`，完成后启动 Web。也可以在本机从仓库根目录运行以下命令。

```sh
python3 -m pip install -r web/requirements-public.txt
npm ci --prefix web
(cd web && npx playwright install chromium)
python3 web/public.py --migrate
python3 web/public.py --port 8080
```

将公网 HTTPS 路由转发到服务，限制后端端口只接受网关访问。配置网关覆盖客户端可提交的转发头，向后端提供 `X-Forwarded-For` 和 `X-Forwarded-Proto`。把查询路由的超时设为至少 250 秒。`GET /healthz` 用于存活探测，`GET /readyz` 检查数据库和表。现有单账号实例独立运行。其私有会话文件不会自动导入，迁移用户可在新网站重新验证登录。

如果阿里云 ALB 终止 TLS 后通过 HTTP 转发给 Istio，可在两个 ALB 监听器上启用 `X-Forwarded-Port`。将 Istio 的入口端口限制为 ALB 可达。HTTPRoute 只把端口标记为 `443` 的请求转发给应用，同时覆盖 `X-Forwarded-Proto` 为 `https`。端口 `80` 的页面请求可跳转到 HTTPS。后端只允许 Istio 网关 Pod 连接时可以配置 `HH_TRUSTED_PROXY=*`。

## 逐账号自动续期

后台按每个账号的华为访问令牌到期时间安排续期。即使用户关闭页面或一直没有查询，运行中的服务也会用该账号自己的 `refreshToken` 调用华为 `/commonAbility/userAccessToken/refresh`。续期后保存最新令牌和下次续期时间，原查询 API Key 继续有效。服务重启后从 MySQL 恢复续期计划。

网络等临时故障会为该账号安排重试。华为拒绝续期或会话无法校验时，该账号的查询会返回 `reauth_required`，用户需重新完成登录验证。其他账号继续按各自的时间续期。

## 并发与扩容

- `--browsers` 默认允许 6 个同时进行的登录，并对手机号和来源请求限流。短信验证码由本人输入。单个登录最长 10 分钟，最多尝试 3 次验证码。
- `--queries` 默认允许每个进程 12 个并发查询。查询期间每个账号只运行一个查询或续期。超量请求会收到限流或繁忙响应，查询超过时限可缩短天数或指标范围。
- 首次部署可运行一个 `--profile all` 实例。需要扩大查询容量时，把网站和 `/api/auth/*` 路由到 `--profile login` 服务，把 `/api/v1/health` 路由到共享 MySQL 的 `--profile query` 副本。给一个查询副本保留续期任务，其他副本可加 `--no-renewal`。同一账号的数据库租约会阻止多副本交叉覆盖会话。
- 登录中的隔离浏览器保存在接收登录请求的进程内。登录服务保持单副本，或让网关把一次登录的所有动作路由到同一副本。服务重启后，未完成登录须重新发起。已绑定会话和 Key 由 MySQL 持久保存。
- 账号数量与并发配额分开评估。华为接口的响应时间、请求频率和实名验证要求会影响实际吞吐，需使用本次授权的账号单独验证生产容量。

## 自助登录 API

所有请求使用 `Content-Type: application/json`。`start` 成功后保存本次 `attemptToken`，后续登录动作带 `Authorization: Bearer <attemptToken>`。

| POST 路径 | JSON 请求体与结果 |
| --- | --- |
| `/api/auth/start` | `{"phone":"13800000000","password":"<本人密码>"}`，返回 `attemptToken` 和当前 `step` |
| `/api/auth/status` | `{}`，查询当前步骤。`sms` 带掩码号码、`canSend` 和是否已尝试请求短信的 `smsRequested`，`waiting` 时稍后再查 |
| `/api/auth/send` | `{}`，只在 `canSend=true` 时向已核对的本人号码请求一次短信 |
| `/api/auth/verify` | `{"code":"000001"}`，在 `connected` 时保存 `apiKey`。如果返回 `waiting`，使用 `status` 继续 |
| `/api/auth/cancel` | `{}`，释放本次登录浏览器 |
| `/api/v1/health` | `{"phone":"13800000000","days":7,"types":[7,9,500044]}`，使用本人的 `Authorization: Bearer <apiKey>`。范围及响应字段沿用[查询接口说明](README.md#查询-api) |

若服务返回 `verification_required`，先结束本次登录并在华为官方端处理设备或图形验证。登录口令和短信验证码通过进程内存交给浏览器，仅会话令牌加密后落库。

本项目的多用户 API 实现在 [public.py](public.py) 和 [accounts.py](accounts.py)，登录复用 [Playwright 浏览器适配器](browser.cjs)，数据读取沿用 APK 17.0.10.300 的[接口清单](../skill/references/api-catalog.json)。自助流程、租约和用户隔离使用本机模拟数据验证。上线前以获得授权的本人账号验证实网登录、短信和查询容量。
