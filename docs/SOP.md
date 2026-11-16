---
topics: [sop, workflow]
doc_kind: note
created: 2026-11-16
updated: 2026-11-16
---

# Standard Operating Procedure

本文件只写**本仓库真实可执行**的规则。上一版是从 TypeScript 项目拷来的模板（Biome / pnpm / 200 行上限），本项目没有 `package.json`，照它执行必然失败。

## 提交前必须通过（3 条）

| # | 检查 | 命令 |
|---|------|------|
| 1 | 离线单测（含文档与证据链检查） | `python3 -m unittest discover -s tests` |
| 2 | 语法编译 | `python3 -m compileall -q scripts tests` |
| 3 | 无凭据/数据入库 | `git status --porcelain` 不得出现 `.secrets/`、`exports/`、`session-*.json`、`.playwright-mcp/` |

CI（`.github/workflows/test.yml`）在 Python 3.10 / 3.12 上执行同样三条；本地绿不等于可以跳过 CI。

## 不可破坏的约定

1. **证据链口径**：`api-catalog.json` 用 `sourcePath`（APK 内部路径）记录证据，仓库**不分发**反编译源码；`apk-provenance.json` 的 `sha256` 是重现证据的唯一锚点。任何文档都不得承诺本地可点开盘源码。
2. **partial 语义**：`manifest.status` 默认 `partial`，退出码 2 表示"已交付部分范围"。不得为"看起来成功"改成 complete。
3. **凭据边界**：密码/验证码只在浏览器内存；令牌只进 `0600` 缓存。日志、截图、测试、commit message 均不得出现令牌片段。
4. **失败不伪装**：401/403/429 停止后续请求并保留已取数据；不换 tokenType、不伪造签名、不重复登录绕过。

## 修改代码时的固定动作

- Bug 先复现再修：例如 `in_range` 的脏时间戳，先写失败用例，再改实现。
- 新增容器/字段：同步更新 `export.MEASUREMENT_CONTAINERS` 或 `export.STRUCTURAL_KEYS`；否则 `coverageWarnings` 会命中——这是设计内的告警，不是噪音，不要静音处理。
- 新增接口：先补 `references/api-catalog.json` 的 `runtimeStatus` 与 `sourcePath`，否则 `health.read_paths()` 不会放行该请求。

## 尚未完成（不要假装已有）

- `dashboard.css/js` 与 `dashboard_all.css/js` 仍是两份近重复模板，待合并为单模板参数化。
- LICENSE 未定：反编译证据的版权口径需仓库所有者拍板。
- Windows 仅验证大屏与模拟路径；`keepalive` 依赖 `fcntl`，原生 Windows 不可用。