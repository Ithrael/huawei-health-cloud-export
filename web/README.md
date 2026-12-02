# 华为运动健康 Web

在本机连接一个中国大陆华为账号。登录名使用该账号的本人手机号，API Key 只授权读取这个手机号对应的健康数据。

## 启动

需要 Python 3.10+、Node.js 20+、npm 和桌面浏览器。在本目录运行：

```sh
npm ci
npx playwright install chromium
python3 server.py
```

已安装 Google Chrome 时，可用 `python3 server.py --browser-channel chrome` 启动并省略 Chromium 的安装。用 `--check-browser` 检查浏览器和登录 helper 能否加载。依赖检查只打开空白页。

1. 打开 [本地服务](http://127.0.0.1:8765/)，填写本人华为账号的手机号和密码。
2. 华为要求验证时，在弹出的官方浏览器窗口核对掩码手机号并获取短信。华为显示短信表单后，可在 Web 页面填验证码。图形验证、验证方式选择和非短信设备验证在华为窗口完成。
3. 登录成功后复制 API Key。它只在签发时显示，丢失时可重新签发并使原 Key 失效。

服务在运行期间会在访问令牌到期前约两分钟续期，发生临时网络错误时稍后重试。续期针对健康接口令牌。华为拒绝续期时，页面提示重新登录，原 API Key 可继续使用。电脑休眠或服务退出期间暂停续期。网页登录 Cookie 由华为管理，refresh token 的长期有效期未验证。

状态默认放在 `~/.huawei-health-web`，可用 `--state-dir` 指定专用目录。会话保存在权限为 `0600` 的文件中，API Key 只保存哈希。密码、短信验证码只在登录流程中通过内存和私密子进程管道传递。查询期间生成的临时文件会在请求结束时清理。

## 查询 API

```http
POST /api/v1/health
Host: 127.0.0.1:8765
Authorization: Bearer <API Key>
Content-Type: application/json

{"phone":"13800000000","days":7,"types":[7,9,500044]}
```

- `phone` 必填，支持 `+86` 前缀，必须匹配登录时绑定的手机号。
- `days` 默认为 30，范围为 1 至 90 个自然日，按 Asia/Shanghai 计算。
- `types` 可选，支持[类型字典](../skill/references/type-mapping.json)及原导出器核心类型。示例读取心率、睡眠分期和 HRV 的按版本数据，常规汇总随请求一并返回。
- HTTP 200 返回 `manifest`、`datasets`、`activity` 和 `interfaces`。检查 `manifest.status`、每类数据的分页字段 `complete` 和 `issues`。全量查询可能数分钟，同一时刻最多进行一次查询。
- HTTP 401 表示 Key 无效，404 表示手机号未绑定，503 表示正在查询或续期、暂时无法访问华为，或需要重新登录。具体原因在响应的 `error` 字段。

服务监听 `127.0.0.1`。需要从其他机器调用时，由 HTTPS 反向代理只转发 `POST /api/v1/health`，上游 Host 设为服务的本地地址及端口。登录和签发 Key 在本机页面完成。

## 接口来源和验证

Web 查询复用 [Python 导出器](../skill/scripts/export.py) 和[既有接口清单](../skill/references/api-catalog.json)，沿用 APK 17.0.10.300 的[来源与实测记录](../skill/references/apk-provenance.json)。Web 路由、首次登录流程及自动续期使用离线模拟验证。
