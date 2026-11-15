# 环境检测与按需安装

Agent 在执行任务前检测；已有可用依赖直接复用，缺失时自动安装本次需要的依赖，无需再次询问是否安装。先告知将安装的项目。安装只准备运行环境，不登录、不发短信、不读取旧会话。遇到系统权限、网络或工具策略阻止时报告具体原因，不反复安装。

文中 `SKILL_DIR` 是技能绝对路径，`WORK_DIR` 是技能目录之外的本次工作目录；先确定这些路径。命令中的 `python3`、`node` 和 `npm` 应替换为检测到的可执行路径，或在本次进程中补齐包管理器的 PATH；不同终端调用需沿用同一组路径。

## 1. Python：所有模式必需

依次检查 `python3`、`python`（Windows 也可检查 `py -3`）及已知虚拟环境，实际运行版本检查，确认至少 3.10。记录可用解释器的绝对路径，后续导出、大屏和测试沿用它；不强制把它改名为 `python3`。

```sh
python3 -c 'import sys; assert sys.version_info >= (3, 10); print(sys.executable)'
```

已有可用 Python 时不安装、不升级。缺失或版本过低时，优先使用现有包管理器：有 `uv` 时执行 `uv python install 3.12`，再用 `uv python find 3.12` 取得路径；macOS 已有 Homebrew 时可用 `brew install python@3.12`；Windows 已有 winget 时可用 `winget install --id Python.Python.3.12 --exact`。Linux 使用发行版包管理器安装满足版本的 Python。没有包管理器时使用 [uv 官方安装方式](https://docs.astral.sh/uv/getting-started/installation/)，再安装用户目录中的 Python。安装后重新检查，避免继续使用旧解释器。

Python 导出、大屏生成和离线测试只用标准库，无需 `pip install`。模拟/已有数据任务到此即可运行；仅预览 HTML 时也可复用普通浏览器工具，无需安装 Playwright。

## 2. Playwright：读取新的云端数据时必需

先发现已连接的 Playwright 浏览器工具，检查是否能执行 `async (page) => …`、在多次调用间保持同一 `page`、创建隔离 context，以及通过隐藏 stdin 导入会话。用 `about:blank` 做不含凭据的检查；已有可用工具就直接使用，不因本地 `import playwright` 或 `require('playwright')` 失败而重复安装。

没有可用工具时，使用本项目的本地入口 `scripts/browser_local.py`。它通过 Node.js Playwright 执行同一个 `browser_step.js`，持续持有隔离页面；Python 负责隐藏输入及私密会话导入。**只安装 Python 的 `playwright` 包不能执行这个 JavaScript helper。**

1. 检查 Node.js 和 npm；已有运行时能通过下文 `--check` 时直接复用。缺失时用现有包管理器安装符合 [Playwright 系统要求](https://playwright.dev/docs/intro#system-requirements) 的 Node.js LTS，例如 macOS `brew install node@24`、Windows `winget install --id OpenJS.NodeJS.LTS --exact`；Linux 使用适配发行版的官方安装方式。不要升级已经可用的运行时。
2. 用 `node -p 'require.resolve("playwright")'` 检查当前环境，或复用已知工具运行时中的 Playwright 绝对模块路径。若模块存在，先运行下面的 `--check`；默认 Chromium 不可用但机器已有 Chrome 时，加 `--channel chrome` 检查并沿用该参数。
3. 仅在模块缺失时，在**技能目录之外**安装 Playwright Library；不初始化测试项目，不改 Agent 全局配置。以下路径仅为示例，实际执行使用本次确定的绝对路径：

```sh
HH_BROWSER_DIR="$WORK_DIR/.local/browser"
npm install --prefix "$HH_BROWSER_DIR" playwright
```

4. 将 `--playwright-module` 设为实际可用的模块名/路径。若无可用 Chromium 或 Chrome，仅补装 Chromium；Linux 缺少浏览器系统库时才补装相应依赖（需要系统权限时按环境实际处理）。[Playwright Library 安装说明](https://playwright.dev/docs/library)。

```sh
node "$HH_BROWSER_DIR/node_modules/playwright/cli.js" install chromium
python3 "$SKILL_DIR/scripts/browser_local.py" --check \
  --playwright-module "$HH_BROWSER_DIR/node_modules/playwright"
```

`--check` 只打开 `about:blank`，验证浏览器启动、页面内脚本、页面状态及 helper 加载，不登录、不访问健康接口。成功输出 `browserReady` 和 `helperReady`；检查失败不代表需要重新安装所有依赖，先区分模块、浏览器和系统库问题。安装可能联网，离线测试本身不安装或下载依赖。

## 3. 本地入口的登录交互

仅当用户要求新的云端数据时，在带隐藏输入的持久终端启动；命令中只有路径，无凭据。传入检测成功时的同一模块、Node 和 browser channel（如有）。

```sh
python3 "$SKILL_DIR/scripts/browser_local.py" \
  --playwright-module "$HH_BROWSER_DIR/node_modules/playwright" \
  --session "$WORK_DIR/.secrets/huawei-health/session-本次时间.json"
```

看到 `BROWSER_JSON>` 才通过工具的私密 `write_stdin` 发送一行 JSON。所有步骤保持同一个终端进程；禁止把输入拼进 shell 参数、环境变量、文件或日志。命令结构为：

- `{"action":"start"}`：打开官方授权页。
- `{"action":"credentials","account":<本次账号>,"password":<本次密码>}`：内存提交一次；从用户本次输入构造。
- `{"action":"status"}`：只返回脱敏页面正文和安全状态。
- `{"action":"click","text":<官方页面上的精确按钮文字或掩码号码>}`：按登录说明选择验证方式、请求一次短信、选择“不信任”；不猜测号码。
- `{"action":"verify","code":<本人刚提交的验证码>}`：仅在本人回复后发送。
- `{"action":"exchange"}`：仅在授权码就绪时交换一次。
- `{"action":"import-session"}`：在子进程管道内取得令牌，直接保存到指定私密缓存；只打印 `sessionSaved`，然后关闭浏览器。无需单独执行 `health.py import-session`。
- `{"action":"close"}`：结束并关闭隔离浏览器，不保存会话。

可用 `--headed` 打开可见窗口供本人填写或处理图形验证。仍需遵循 [网页登录流程](browser-login.md) 中的等待验证码、单次提交及私密传输要求。本地入口不为账号、密码或验证码提供 CLI 参数。未配合真实账号逐平台验证时，如实说明兼容性范围。
