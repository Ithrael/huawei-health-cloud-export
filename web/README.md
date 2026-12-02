# 华为运动健康 Web

在本机连接一个本人中国大陆华为账号。登录名使用账号手机号，API Key 只授权查询该手机号对应的健康数据。

## 本机部署

需要 macOS 或 Linux、Python 3.10+、Node.js 20+、npm 和可打开窗口的桌面环境。在仓库根目录安装 Web 依赖：

```sh
npm ci --prefix web
```

已安装 Google Chrome 时，直接使用 Chrome（★推荐）：

```sh
python3 web/server.py --browser-channel chrome
```

也可以安装 Playwright Chromium 后使用默认启动方式：

```sh
(cd web && npx playwright install chromium)
python3 web/server.py
```

服务默认监听 `127.0.0.1:8765`，按 Ctrl+C 停止。端口占用时，可以在启动命令追加 `--port 8766`，并在浏览器和 API 请求中使用对应端口。可用 `--check-browser` 检查浏览器启动，已安装 Chrome 时同时传入 `--browser-channel chrome`。

## 首次登录

1. 打开 [本机登录页](http://127.0.0.1:8765/)，填写本人华为账号的手机号和密码。
2. 华为要求验证时，在弹出的官方窗口核对掩码手机号并获取短信。收到短信后，可回到本机页面填写验证码。图形验证、验证方式选择和设备验证在官方窗口完成。
3. 登录成功后复制页面上的 API Key。Key 只在签发时显示，重新签发会立即使旧 Key 失效。

服务运行期间会在健康接口访问令牌到期前约两分钟续期。华为拒绝续期时，页面会提示重新登录，同一账号可继续使用原 Key。电脑休眠或服务退出期间暂停续期。

默认状态目录为 `~/.huawei-health-web`。可通过 `--state-dir` 指定其他目录，重启时使用同一目录以继续使用已有会话及 Key。会话文件权限为 `0600`，API Key 只保存哈希。密码和短信验证码只在登录流程中通过内存和私密管道传递。

## 查询 API

将示例中的 Key 和手机号替换为登录后签发的 Key 及绑定的手机号。

```sh
curl --fail-with-body --max-time 300 \
  'http://127.0.0.1:8765/api/v1/health' \
  -H 'Authorization: Bearer <API Key>' \
  -H 'Content-Type: application/json' \
  --data '{"phone":"13800000000","days":7,"types":[7,9,500044]}'
```

- `phone` 必填，支持 `+86` 前缀，必须匹配登录时绑定的手机号。
- `days` 默认为 30，范围为 1 至 90 个自然日，按 Asia/Shanghai 计算。
- `types` 可选，接受[类型字典](../skill/references/type-mapping.json)及原导出器的核心类型。示例查询心率、睡眠分期和 HRV，常规汇总随请求返回。
- HTTP 200 返回 `manifest`、`datasets`、`activity` 和 `interfaces`。使用 `manifest.status`、`issues` 和各数据集的 `complete` 检查覆盖范围。
- HTTP 401 表示 Key 无效，404 表示手机号未绑定。503 的原因见响应中的 `error` 字段。全量查询可能需要数分钟，可缩短 `days` 并指定 `types`。

## 接口来源

Web 查询复用 [Python 导出器](../skill/scripts/export.py) 和[既有接口清单](../skill/references/api-catalog.json)，沿用 APK 17.0.10.300 的[来源与实测记录](../skill/references/apk-provenance.json)。
