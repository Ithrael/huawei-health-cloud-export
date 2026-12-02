# 华为运动健康云端导出 Skill

简体中文 | [English](README.en.md)

独立的 Codex Skill 与 Python 只读导出项目。支持本人用户名、密码、本人短信验证码登录，导出活动、睡眠、HRV、心率、压力、情绪等健康数据，并覆盖已经确认参数的运动能力读取接口。

也可运行 [本地 Web 服务](../web/README.md)，在页面完成一次本人登录，持续续期健康接口会话，并用 API Key 按绑定手机号查询数据。

## 给 AI Agent 的快速开始（★推荐）

将下面这段话发给具备本地文件读写和终端执行能力的 Agent，即可先体验模拟大屏：

```text
使用 https://github.com/Ithrael/huawei-health-cloud-export。
本地已有完整仓库时直接使用；否则获取完整仓库，保留 skill/ 下的 scripts、references 和 assets。
先读取 skill/SKILL.md，确认本次任务需要的工具和依赖。
在技能目录之外的独立工作目录中，用模拟数据生成离线健康大屏。
本次仅运行模拟模式，无需账号、登录、短信验证码或历史会话。
检查生成结果，提供 HTML 的绝对路径；有浏览器工具时打开预览。
```

已有导出时，向 Agent 提供导出目录并要求生成大屏；只有明确要求读取新的云端数据时，才按 `SKILL.md` 读取 [登录说明](references/browser-login.md)，完成本人登录和必要的短信验证。需要验证码时等待本人提交。任务完成后提供产物的绝对路径；使用实际导出数据时同时报告 `manifest.json` 的覆盖状态，模拟模式明确标注模拟数据。

## 整体链路

```mermaid
flowchart TD
    A[用户提出任务] --> B[Agent 检测 Python 与所需工具]
    B --> C{依赖是否可用}
    C -->|已有| D{本次任务}
    C -->|缺失| E[自动安装缺失依赖并验证]
    E --> D
    D -->|模拟演示| F[生成虚构数据]
    D -->|已有导出| G[读取本地 manifest 与 JSON]
    D -->|新的云端数据| H[Playwright 打开华为官方登录页]
    H --> I[本人账号密码登录]
    I --> J{是否需要验证}
    J -->|需要| K[发送一次验证码并等待本人提交]
    K --> L[校验授权并私密保存会话]
    J -->|无需| L
    L --> M[Python 只读导出：7 天分段与版本分页]
    M --> N[保存 JSON、字段说明、覆盖报告和 ZIP]
    N --> G
    F --> O[生成单文件离线 HTML]
    G --> O
    O --> P[健康总览 → 全部指标 → 数据档案]
```

模拟和已有导出只需要 Python；新的云端导出还需要 Playwright。Agent 优先复用现有依赖，缺失时按 [Skill 环境准备](references/environment-setup.md) 自动安装并验证。准备环境不会触发登录或短信。大屏是导出时的离线快照；更新需重新导出并生成。

## 大屏预览

以下为项目自带 `--demo` 模拟数据的实际页面截图，不含个人健康数据。先看健康总览，再按需切换到全部指标和数据档案。

![健康总览：自定义活动三环、心率、HRV、睡眠、活动趋势与压力（模拟数据）](docs/images/dashboard-overview.png)

<details>
<summary>查看全部指标、数据档案与手机端截图</summary>

**全部指标**：按分类浏览健康主题，切换字段、来源和时间范围。

![全部指标页面，可选择字段与数据来源（模拟数据）](docs/images/dashboard-metrics.png)

**数据档案**：检索完整记录，展开字段并下载当前文件的完整 JSON 展示副本。

![数据档案页面，展示文件列表、记录筛选与字段详情（模拟数据）](docs/images/dashboard-archive.png)

**手机端首屏**：卡片自适应排列，底部胶囊导航切换三个页面。

<img src="docs/images/dashboard-mobile.png" alt="手机端健康总览与底部导航（模拟数据）" width="320">

</details>

[立即体验模拟大屏](#离线健康大屏) · [大屏操作指南](#大屏操作指南)

## 接口来源与覆盖

接口来源：**华为运动健康 Android `com.huawei.health` 17.0.10.300 / versionCode 1700010300**，2026-11-13 分析和实测。APK SHA-256：`27e6c6dbaa96e09e1314a1b40d00db4e87e73e8c8c8cbb54bcd495cf386c3119`。下载地址、证书指纹、核验方式见 [provenance](references/apk-provenance.json)。反编译源码不随仓库分发（版权与体积原因）；`api-catalog.json` 以 APK 内部 `sourcePath` 记录证据位置，可用同一 SHA-256 的 APK 重现，不承诺本地可直接点开。本项目不附 APK、反编译源码、个人健康数据或登录凭据。

当前整理了 **26 条原生相关接口、127 个新版字典类型**，另附 ArkUI-X 的 11 条候选。实测 21 条原生接口，20 条至少一组参数成功：9 条有业务数据、10 条成功但为空、1 条同步辅助接口。`getSampleSequenceLatest` 的已测参数失败。其余接口保持未验证状态，不自动猜测鉴权或发起计算。

## 能力要求与兼容性

所有模式均需完整仓库、本地文件读写与 Python 3.10+ 执行能力；Python 脚本无第三方包依赖。

| 任务 | 输入及额外工具 | 网络与本人交互 |
| --- | --- | --- |
| 模拟大屏 | 自带模拟数据；无需登录浏览器 | 生成过程不联网，无需账号 |
| 已有导出生成大屏 | 含 `manifest.json` 的本地导出目录 | 生成过程不联网，无需重新登录 |
| 新的云端导出 | 能保留 Playwright `page`、执行浏览器 helper、在内存处理认证结果及通过私密 stdin 导入令牌的工具 | 连接华为官方登录页及健康接口；需要时等待本人提供验证码 |
| 持续续期（仅在明确要求时） | 已确认属于本人的缓存；系统支持 `fcntl` | 连接正常 refresh / 账号校验接口，不自动重登 |

当前已在 macOS 的 Codex / Playwright 工具环境验证。登录说明中的 `functions`、`store/load`、`tools.*` 是该环境的适配示例；其他 Agent 应使用等价能力及实际工具名，尚未逐一验证兼容。没有可用 Playwright 工具时可使用本地 `scripts/browser_local.py`，通过 Node.js Playwright 复用同一登录 helper，支持隐藏输入和会话直接导入。依赖已有则复用，缺失则自动补齐；系统权限、网络或私密传输能力阻止继续时说明具体阻塞。

下文 Shell 示例使用 macOS / Linux 的 POSIX Shell 语法，`open` 为 macOS 命令。续期脚本依赖 `fcntl`，不能在原生 Windows Python 中运行；其他流程在原生 Windows 上尚未验证。查看大屏需要浏览器支持 `DecompressionStream`，生成 HTML 本身不需要浏览器工具。

## 使用 Skill（★推荐）

本目录的 [SKILL.md](SKILL.md) 是完整技能入口，应与 `scripts/`、`references/`、`assets/` 一起保留。本地尚无仓库时，在选定的代码目录执行：

```sh
git clone https://github.com/Ithrael/huawei-health-cloud-export.git
cd huawei-health-cloud-export/skill
```

将此 `skill/` 目录链接或复制到 `~/.codex/skills/huawei-health-cloud-export` 后调用；已有同名技能时先保留旧版，勿直接覆盖不明来源的内容。读取当前项目也可以直接让助手使用本项目的 `SKILL.md`。

进入 `skill/` 后执行以下命令可创建链接；已有同名路径时保留现状：

```sh
mkdir -p "$HOME/.codex/skills"
HH_SKILL_LINK="$HOME/.codex/skills/huawei-health-cloud-export"
if [ -e "$HH_SKILL_LINK" ] || [ -L "$HH_SKILL_LINK" ]; then
  printf '%s\n' "已存在，保留：$HH_SKILL_LINK"
else
  ln -s "$(pwd)" "$HH_SKILL_LINK"
fi
```

调用后 Agent 会先检测 Python 3.10+，云端导出还会检测 Playwright。只有缺失时才安装；无需手动安装 Python 第三方包。详细检测、安装及本地浏览器入口见 [环境准备](references/environment-setup.md)。

```text
$huawei-health-cloud-export --username "你的华为账号" --password "你的密码"
$huawei-health-cloud-export "你的华为账号" "你的密码" --days 30
```

这些是 **助手的 Skill 参数**，不是终端命令。密码只在浏览器交互内存中使用；也可让本人在官方页填写密码。助手发送一次验证码后等待本人提交，不会自动获取手机短信。

导出默认最近 30 个自然日、UTC+8。新凭据使用新的隔离登录；已确认同一账号且用户要求沿用时可复用缓存。访问令牌会在将过期时正常刷新；刷新令牌的长期有效期未确认。

## Python 导出

网页登录和短信流程由 Skill 驱动浏览器；Python CLI 不接收密码参数。进入 `skill/` 后初始化路径，个人数据放在技能目录之外，每次导出生成新的运行编号：

```sh
HH_SKILL_DIR="$(pwd)"
HH_WORK_DIR="$HOME/HuaweiHealth"
HH_RUN_ID="$(date +%Y%m%d-%H%M%S)"
HH_SESSION="$HH_WORK_DIR/.secrets/huawei-health/session-$HH_RUN_ID.json"
HH_OUTPUT="$HH_WORK_DIR/exports/$HH_RUN_ID"
```

已安装为 Skill 时，把 `HH_SKILL_DIR` 设为实际技能绝对路径；可调整 `HH_WORK_DIR`。这些变量只保存路径和运行编号。按 [登录说明](references/browser-login.md) 将本次令牌通过隐藏 stdin 导入 `HH_SESSION` 对应的缓存文件，再执行：

Shell 变量只在当前终端有效。Agent 的多次终端调用若不共享 Shell，应保留同次运行的路径，在每次调用中重新设置这些路径或直接使用绝对路径；不要在导入令牌后重新生成运行编号而改用另一个缓存。

```sh
python3 "$HH_SKILL_DIR/scripts/health.py" export \
  --session "$HH_SESSION" --output "$HH_OUTPUT" --days 30
```

限制按版本读取的类型时，在上面的 `export` 命令末尾加 `--types 500044,7,9,700013`；统计等普通接口仍会查询。每次重新导出都重新生成运行编号，输出目录须为空；勿清空或混合已有数据。

退出码 **0** 或 **2** 且输出中有可读 `manifest.json` 时，可继续生成大屏。**2** 表示部分覆盖，不要把导出和大屏命令用 `&&` 串联而跳过部分结果；退出码 **1** 时先处理报告的错误。

```sh
python3 "$HH_SKILL_DIR/scripts/dashboard.py" \
  --input "$HH_OUTPUT" --output "$HH_OUTPUT/dashboard.html"
```

查看所选缓存状态或运行离线测试：

```sh
python3 "$HH_SKILL_DIR/scripts/health.py" status --session "$HH_SESSION"
python3 -m unittest discover -s "$HH_SKILL_DIR/../tests"
```

一次导出可能需要数分钟，取决于类型、数据量和分页。输出目录须为本次新目录，不能混合不同账号。网络导出会按正常接口读取本人数据；生成 Skill 和离线测试不登录、不发短信。

执行过程中 stderr 实时显示会话校验、请求编号与结果、数据整理和 ZIP 打包进度，stdout 保留最终 JSON 汇总。结束提示「导出文件已生成，部分范围未覆盖，可继续生成大屏」；认证/限流停止或请求失败会另行说明。退出码 2 仍表示部分覆盖，已保存的结果可继续查看。

## Token 续期方案

项目通过 `refreshToken` 换取新的 `accessToken`，维持健康接口访问。首次正常登录后，私密会话缓存保存 `uid`、`accessToken`、`refreshToken` 和毫秒时间戳 `accessTokenExpireTime`；不保存密码或验证码，目录权限为 `0700`、文件权限为 `0600`。

| 使用场景 | 续期方式 |
| --- | --- |
| 偶尔导出（★推荐） | 导出开始时校验会话；每次数据请求前检查过期时间，剩余不超过 120 秒时自动刷新。无需额外保活进程。 |
| 空闲期间持续续期 | 仅在用户明确要求时运行 `scripts/keepalive.py`，按缓存中的到期时间安排刷新；默认观察 24 小时。 |

续期实现见 [health.py](scripts/health.py) 和 [keepalive.py](scripts/keepalive.py)：

1. 向 `https://healthsession.things.dbankcloud.cn/commonAbility/userAccessToken/refresh` 提交缓存中的 `refreshToken` 和 `appId=10414141`。
2. 校验响应成功、包含访问令牌和过期时间，若返回 `uid` 则必须与缓存账号一致；服务端返回新 `refreshToken` 时一并保存，未返回时沿用原值。缓存通过临时文件原子替换。
3. 导出开始时，以及观察器每次续期后，通过同域名的 `/commonAbility/userAccessToken/query` 校验账号一致且属于中国区。观察器还检查新的过期时间确实延长、超出续期提前量，避免持续刷新。

### 持续续期观察

沿用上文已设置的路径变量及本次确认的缓存；新终端需重新设置路径，不新建登录：

```sh
python3 "$HH_SKILL_DIR/scripts/keepalive.py" --session "$HH_SESSION" \
  --state "$HH_WORK_DIR/.local/keepalive/status.json" --hours 24
```

默认在访问令牌到期前 120 秒调用正常 refresh，再校验账号上下文；等待期间最多每 60 秒重读缓存，不读取健康数据、不登录、不发短信。`--hours 0` 表示持续运行到手动停止，SIGTERM/Ctrl+C 可停止。

状态文件和标准输出包含 `phase`、`refreshCount`、到期/计划刷新时间及令牌是否轮换，不包含令牌或账号。`phase=waiting` 只表示等待，`refreshed` 表示完成一次续期，`failed` 表示已停止；等待状态不等于完成长期验证。查看缓存状态可运行：

```sh
python3 "$HH_SKILL_DIR/scripts/health.py" status --session "$HH_SESSION"
```

`status` 只读取本地缓存，不联网验证；剩余时间为正不代表服务端仍接受该令牌。

### 已知限制

- 同一会话只允许一个观察器，但当前锁仅覆盖观察器之间，导出或手动刷新没有共用此锁。使用同一缓存导出前先停止观察器，导出结束再启动；不要并行导出、手动刷新或重新导入同一缓存，以免旧令牌覆盖新缓存或发生刷新竞争。
- 观察器遇到断网、刷新失败或账号校验失败即停止，没有自动重试、重登或短信回退。先查看脱敏状态并处理原因，确需重新认证时由本人正常登录。
- 续期的是健康接口访问令牌，不能续期官方网页登录 Cookie。刷新令牌的长期有效期、撤销策略及能否永久续期尚未确认；短期成功不能证明永久有效。
- 观察器依赖本机进程、联网与唤醒状态；进程退出或电脑休眠期间不执行，默认不安装开机任务。

离线续期测试使用模拟客户端，只验证调度、失败停止和单观察器锁，不证明真实令牌能长期续期。

## 输出

| 路径 | 内容 |
| --- | --- |
| `interfaces/` | 每条接口一个 JSON，含业务参数、状态、原始响应 |
| `datasets/` | 按数据类型清洗，标明时间、来源、分页覆盖 |
| `activity/` | 步数、距离、爬楼、活动热量分别输出 |
| `mapping.json` | 字段名称、含义、单位、已验证枚举与未知项 |
| `type-mapping.json` | 新字典 127 类型与旧核心类型、云端映射 |
| `provenance.json` | APK 版本、哈希、来源和核验方式 |
| `manifest.json` | 各接口结果、未调用原因和覆盖限制 |
| `huawei-health-data.zip` | 以上文件打包，不含会话凭据 |

`recordCount` 是响应/数据集的记录数，不等于测量天数；日统计不同来源不相加。原始同步记录可能修改自更早日期，清洗后按事件时间过滤；无法确认事件时间的放入 `undatedRecords`。`detailData` 二进制保留，HRV RMSSD 与原始 RR 间期分别处理。

完整 App 覆盖仍未验证，所以默认 `manifest.status=partial`，CLI 退出码 **2**，已成功结果照常交付。退出码 1 才表示会话、输入或执行错误。不要因为 partial 再次登录、重发验证码或将空数据补成零。

## 离线健康大屏

### 1. 生成并打开模拟大屏（★推荐）

安装 Python 3.10+ 后，在 `skill/` 目录运行以下命令，无需账号和第三方 Python 依赖：

```sh
python3 scripts/dashboard.py --demo --output "$HOME/HuaweiHealth/exports/demo/dashboard.html"
open "$HOME/HuaweiHealth/exports/demo/dashboard.html"
```

`open` 适用于 macOS；其他系统可在文件管理器中双击生成的 `dashboard.html`，用支持 `DecompressionStream` 的浏览器打开。页面右上角显示「模拟数据演示」，不会登录或请求健康接口。

使用 Skill 时，也可以直接向助手发送：

```text
使用 $huawei-health-cloud-export，用模拟数据展示离线健康大屏。
```

### 2. 使用自己的已有导出

需要读取新数据时，先按上文「使用 Skill」完成本人登录与导出。已有导出目录时，直接运行：

```sh
HH_EXPORT_DIR="/实际导出目录"
python3 scripts/dashboard.py --input "$HH_EXPORT_DIR" --output "$HH_EXPORT_DIR/dashboard.html"
open "$HH_EXPORT_DIR/dashboard.html"
```

先将 `HH_EXPORT_DIR` 设为已有导出的实际绝对路径；该目录应包含 `manifest.json` 及本次导出文件。上面的命令在 `skill/` 目录运行；已安装为 Skill 时可用技能目录下脚本的绝对路径。生成大屏只读取本地文件，不发起网络请求，`partial` 导出也能展示已取得的数据。打开后是导出时的离线快照；更新数据需重新导出、生成并刷新页面。

采用华为手表界面风格的 AMOLED 黑底、圆角卡片、彩色数据图和大字号数字，包含自定义活动三环、心率、HRV、活动趋势、睡眠分期和压力记录。支持日期、近7/30天、趋势指标、按指标选择数据来源、每日目标、前后日期切换、卡片详情定位、全屏和暂停动效；适配手机并遵循系统减弱动态偏好。单个 HTML 内嵌数据、样式和脚本，可离线打开。也可以直接对 Skill 说「把这个导出目录生成健康大屏」或「用模拟数据展示大屏」。

桌面顶部、手机底部胶囊导航可切换「健康总览」「全部指标」「数据档案」。全部指标补充静息心率、情绪、海拔、爬楼、活动小时、基础代谢、运动片段、睡眠扩展字段和成就等主题，每个主题可切换字段与来源。数据档案包含本次导出的全部数据集、接口结果、活动统计和字段/覆盖说明，支持搜索、状态及日期筛选、分页、全部未知字段展开和完整 JSON 展示副本下载；无日期记录、删除标记与未解码序列也有入口。

### 大屏操作指南

| 想做什么 | 操作方法 |
| --- | --- |
| 切换页面 | 点击桌面顶部或手机底部的「健康总览」「全部指标」「数据档案」。 |
| 查看某天及近期趋势 | 用日期框或左右箭头切换日期；点击「近 7 天 / 近 30 天」调整趋势窗口。 |
| 查看活动趋势 | 在趋势卡片切换「步数 / 热量 / 距离」；点击柱形可切换到当天。 |
| 调整活动目标 | 点击「每日活动」卡片右上角「调整目标」，填写步数、热量和距离并保存；仅影响展示，保存在本浏览器，刷新后保留。 |
| 查看指标和来源 | 在「全部指标」选择分类，用卡片下拉框切换字段与来源；时间范围可选「全部导出日期」或「所选 7 / 30 天」。总览的来源选择在「数据与来源」中。 |
| 查看完整记录 | 点击指标卡片的「查看全部记录与字段」，或进入「数据档案」选择文件；可按文件类别、状态、记录来源、日期及字段值筛选。 |
| 展开未知字段及特殊记录 | 在档案中展开「全部字段」；记录集合中可选择该文件包含的无日期记录、删除标记、请求与响应，或「完整文件与所有字段」。 |
| 下载 JSON | 点击档案右上角「下载完整 JSON」，保存当前文件的完整展示副本，包含筛选范围外的记录；认证字段隐藏、大整数以字符串保留。 |
| 查看覆盖范围与控制展示 | 点击「数据与来源」检查导出状态与来源；右上角按钮进入全屏，页脚按钮暂停或开启动效。 |

档案逐文件 gzip 内嵌并在浏览器按需解压，需要支持 `DecompressionStream` 的浏览器。图表的密集采样会明确标出抽样点数，完整记录不截断。展示副本隐藏认证字段、大整数转成字符串保留精度，磁盘上的原始导出不修改。未知单位、枚举和二进制不推测成健康测量。

模拟页面始终标明虚构数据；真实页面保留覆盖限制，不把缺失补为0，不合并不同设备。仅渲染已识别字段：尚未解码的睡眠详情和单位未确认的汇总不推测时长。目标、总览来源及全部指标的字段/来源选择按当前 HTML 路径保存在本浏览器，刷新后保留；移动文件或更换浏览器可能需重新设置。禁用本地存储时会提示仅本次有效，仅保存展示设置。真实 HTML 含健康数据，与 JSON 一样应保存在个人数据工作目录；仓库内的 `exports/` 也已忽略提交。生成结果不会自动上传，也不自动加入原有数据 ZIP。

接口参数差异、失败类型、不同鉴权和代码位置见 [接口说明](references/interfaces.md)、[接口清单](references/api-catalog.json)、[类型映射](references/type-mapping.json)。中国区以外尚未验证。更新版本时应同步来源和验证记录，而非只修改请求头。

页面三环为步数、活动热量、距离的自定义目标；华为官方活力三环为活动热量、锻炼时长、活动小时数，当前未将未确认的字段强行映射为官方三环。
