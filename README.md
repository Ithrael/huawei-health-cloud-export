# 华为运动健康 Web API

连接一个本人中国大陆华为账号，通过 API Key 按已绑定手机号读取活动、睡眠、心率等健康数据。

- 查询接口 `POST https://api.anyongtech.cn/huawei-health/api/v1/health`
- 服务状态 [healthz](https://api.anyongtech.cn/huawei-health/healthz)
- [本机 Web 使用说明](web/README.md) · [原 Skill README](skill/README.md) · [Skill 入口](skill/SKILL.md)

## 首次登录

在有桌面浏览器的本机操作。登录表单由本机 Web 服务提供，官方华为窗口负责身份验证。Kubernetes 需要拿到成功登录后的会话和 API Key 哈希。

在仓库根目录运行：

```sh
npm ci --prefix web
HH_SETUP_DIR="$(mktemp -d)"
python3 web/server.py --state-dir "$HH_SETUP_DIR" --browser-channel chrome
```

已安装 Chrome 时可以直接运行。使用 Playwright Chromium 时先执行 `(cd web && npx playwright install chromium)`，启动时省略 `--browser-channel chrome`。

1. 打开 [本机登录页](http://127.0.0.1:8765/)，填写本人华为账号手机号和密码。华为要求短信验证时，在弹出的官方窗口核对手机号并获取短信，再填写本次验证码。
2. 登录成功后复制 Web 页面显示的 API Key，保存到自己的密码管理器。按 Ctrl+C 停止本机服务。
3. 在同一终端把会话通过标准输入导入集群。命令返回脱敏的账号状态。

```sh
kubectl --context anyong -n default exec -i deploy/huawei-health -- \
  python web/manage.py import-session < "$HH_SETUP_DIR/session.json"
```

集群在健康接口访问令牌到期前约两分钟续期，华为拒绝续期时需要本人重新登录。重新登录后重复上述步骤，集群会保留原 API Key。同一部署的会话固定绑定同一手机号和华为 UID。

查看会话或重新签发 Key：

```sh
kubectl --context anyong -n default exec deploy/huawei-health -- python web/manage.py status
kubectl --context anyong -n default exec deploy/huawei-health -- python web/manage.py rotate-key
```

重新签发会立即使原 Key 失效，新 Key 只在本次命令输出中显示。

## 查询数据

```sh
curl --fail-with-body --max-time 300 \
  'https://api.anyongtech.cn/huawei-health/api/v1/health' \
  -H 'Authorization: Bearer <你的 API Key>' \
  -H 'Content-Type: application/json' \
  --data '{"phone":"13800000000","days":7,"types":[7,9,500044]}'
```

请使用上述 HTTPS 地址发送 Key 和手机号。将示例手机号替换为登录时绑定的号码，支持 `+86` 前缀。示例读取最近 7 天的心率、睡眠分期和 HRV，以及常规汇总。省略 `days` 时读取最近 30 天，范围是 1 至 90 天。省略 `types` 时尝试全部已接入的数据类型。

响应含 `manifest`、`datasets`、`activity` 和 `interfaces`。请检查 `manifest.status` 和各数据集的 `complete`。HTTP 401 表示 Key 无效，404 表示手机号未绑定，503 的具体原因见响应的 `error` 字段。查询超时时可缩短 `days` 并指定 `types`。

## 部署

[集群清单](web/k8s)使用 `anyong` 集群的 `default` 命名空间和现有 Gateway。单副本使用 PVC 保存私密会话。公网路由提供健康检查及带 Key 的查询。管理命令经 Kubernetes exec 访问 Pod 回环地址。

```sh
kubectl --context anyong apply -f web/k8s/
kubectl --context anyong -n default rollout status deploy/huawei-health
```

构建新版本时，在仓库根目录执行：

```sh
HH_IMAGE=registry.cn-hangzhou.aliyuncs.com/ithrael/huawei-health-web
HH_TAG="$(date +%Y%m%d-%H%M%S)"
docker buildx build --platform linux/amd64 -f web/Dockerfile --push -t "$HH_IMAGE:$HH_TAG" .
docker buildx imagetools inspect "$HH_IMAGE:$HH_TAG"
```

用输出的镜像摘要更新 [Deployment](web/k8s/app.yaml)，再执行上面的部署命令。

## 使用 Skill

原 README、脚本、参考资料和离线大屏都在 [skill/](skill/README.md)。安装时链接或复制整个 `skill/` 目录，入口是 [skill/SKILL.md](skill/SKILL.md)。

离线回归测试从仓库根目录运行 `python3 -m unittest discover -s tests`。
