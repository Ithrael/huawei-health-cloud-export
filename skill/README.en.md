# Huawei Health Cloud Export Skill

[简体中文](README.md) | English

A standalone Codex skill and Python project for exporting your own Huawei Health data through read-only requests. Sign in with your own Huawei account, password, and an SMS verification code you provide to export activity, sleep, HRV, heart rate, stress, and emotion data. The project also includes fitness capability endpoints whose request parameters have been verified.

## Quickstart for AI agents (★ Recommended)

Send this prompt to an agent with local file access and terminal execution to try the simulated dashboard:

```text
Use https://github.com/Ithrael/huawei-health-cloud-export.
Use the existing complete local checkout, or obtain the full repository, including scripts, references, and assets.
Read SKILL.md first and check the tools and dependencies required for this task.
Generate an offline dashboard with simulated data in a separate workspace outside the skill directory.
This task is demo-only: no account, login, SMS code, or previous session is needed.
Check the result and provide the HTML file's absolute path. Open a preview if browser tooling is available.
```

For existing data, give the agent your export directory and request a dashboard. Only an explicit request for fresh cloud data should start the workflow in `SKILL.md` and the [login instructions](references/browser-login.md), including your own login and any required SMS verification. The agent must wait for you to provide a requested code. On completion, report absolute artifact paths; for actual exports, also report the coverage status from `manifest.json`. Identify simulated output as demo data.

## Workflow

```mermaid
flowchart TD
    A[User request] --> B[Check Python and required tools]
    B --> C{Dependencies available?}
    C -->|Yes| D{Task}
    C -->|No| E[Install missing dependencies and verify]
    E --> D
    D -->|Demo| F[Generate fictional data]
    D -->|Existing export| G[Read local manifest and JSON]
    D -->|Fresh cloud data| H[Playwright opens official Huawei login]
    H --> I[Sign in with own account]
    I --> J{Verification required?}
    J -->|Yes| K[Request one code and wait for user]
    K --> L[Validate authorization and privately save session]
    J -->|No| L
    L --> M[Python read-only export with 7-day windows and version pagination]
    M --> N[Save JSON, mappings, coverage report and ZIP]
    N --> G
    F --> O[Generate standalone offline HTML]
    G --> O
    O --> P[Overview → All metrics → Data archive]
```

The agent reuses working dependencies and automatically installs only missing ones, following [environment setup](references/environment-setup.md). Demo and existing-export modes need Python only; fresh cloud exports also need Playwright. Environment setup does not log in or send SMS. The dashboard is a snapshot; updating it requires another export and generation.

## Dashboard preview

These are actual screenshots of the built-in `--demo` mode, using fictional data rather than personal health records. The dashboard UI is currently in Chinese.

![Health overview with custom activity rings, heart rate, HRV, sleep, activity trends, and stress (simulated data)](docs/images/dashboard-overview.png)

<details>
<summary>View all metrics, the data archive, and the mobile layout</summary>

**All metrics**: browse health topics by category and select fields, sources, and date ranges.

![All metrics with field and data source selectors (simulated data)](docs/images/dashboard-metrics.png)

**Data archive**: search complete records, expand fields, and download a complete JSON display copy of the selected file.

![Data archive showing file navigation, record filters, and expanded fields (simulated data)](docs/images/dashboard-archive.png)

**Mobile viewport**: responsive cards and bottom navigation for switching between the three views.

<img src="docs/images/dashboard-mobile.png" alt="Mobile health overview and bottom navigation (simulated data)" width="320">

</details>

[Try the simulated dashboard](#offline-health-dashboard) · [Dashboard controls](#dashboard-controls)

## API provenance and coverage

API source: **Huawei Health for Android, `com.huawei.health` 17.0.10.300 / versionCode 1700010300**, analyzed and tested on November 13, 2026. APK SHA-256: `27e6c6dbaa96e09e1314a1b40d00db4e87e73e8c8c8cbb54bcd495cf386c3119`. Download details, certificate fingerprints, and verification procedures are documented in [APK provenance](references/apk-provenance.json). Decompiled sources are not distributed with this repository (copyright and size); `api-catalog.json` records evidence locations as in-APK `sourcePath` entries that can be reproduced from the same SHA-256 APK, and does not promise locally openable files. This repository does not include the APK, decompiled sources, personal health data, or login credentials.

The catalog contains **26 native API endpoints and 127 types from the newer data dictionary**, plus 11 ArkUI-X candidates. Of the 21 native endpoints tested, 20 succeeded with at least one set of parameters: 9 returned business data, 10 succeeded with empty results, and 1 provided synchronization metadata. The tested parameters for `getSampleSequenceLatest` failed. Other endpoints remain unverified; the exporter does not guess authentication schemes or trigger calculations.

## Capabilities and compatibility

Every mode needs the complete repository, local file access, and Python 3.10+ execution. The Python scripts require no third-party packages.

| Task | Input and additional tools | Network and user interaction |
| --- | --- | --- |
| Simulated dashboard | Built-in demo data; no login browser needed | Generation is offline; no account required |
| Dashboard from an export | Local export directory containing `manifest.json` | Generation is offline; no new login required |
| Fresh cloud export | Tools that retain a Playwright `page`, run the browser helper, handle authentication results in memory, and import tokens through private stdin | Connects to Huawei's official login and health endpoints; waits for your verification code when required |
| Ongoing renewal (only when requested) | A confirmed session belonging to you; a system that supports `fcntl` | Calls normal refresh and account-context endpoints without automatically logging in again |

The workflow has been verified in the macOS Codex / Playwright tool environment. `functions`, `store/load`, and `tools.*` in the login instructions are examples for that environment. Other agents must map them to equivalent capabilities and actual tool names; compatibility has not been tested individually. Check and prepare dependencies first; if permissions, network access, or private transfer capabilities still block execution, report the specific step.

Without connected Playwright tools, `scripts/browser_local.py` provides a persistent local entry point using Node.js Playwright and the same login helper, with hidden command input and direct private session import. Reuse installed dependencies; install missing ones automatically. Report specific permission or network blockers. Installing the Python Playwright package alone does not run the JavaScript helper.

Shell examples below use macOS / Linux POSIX shell syntax; `open` is a macOS command. The renewal script depends on `fcntl` and cannot run in native Windows Python. Other workflows have not been verified on native Windows. Viewing the dashboard requires a browser with `DecompressionStream`; generating the HTML does not require browser tooling.

## Use the skill (★ Recommended)

The agent checks Python 3.10+ and, for fresh cloud exports, Playwright before running. It reuses existing tools and installs missing dependencies as described in [environment setup](references/environment-setup.md). Python scripts use the standard library only.

This directory’s [SKILL.md](SKILL.md) is the execution entry point. Keep it together with `scripts/`, `references/`, and `assets/`. If you do not already have the repository, run this in your chosen code directory:

```sh
git clone https://github.com/Ithrael/huawei-health-cloud-export.git
cd huawei-health-cloud-export/skill
```

Link or copy this `skill/` directory to `~/.codex/skills/huawei-health-cloud-export`, then invoke the skill. If a skill with the same name already exists, preserve the previous version before replacing it. You can also ask the assistant to use this project's `SKILL.md` directly.

```text
$huawei-health-cloud-export --username "your-huawei-account" --password "your-password"
$huawei-health-cloud-export "your-huawei-account" "your-password" --days 30
```

These are **skill arguments passed to the assistant**, not terminal commands. The password is used only in memory during browser interaction; you can also enter it yourself on the official login page. After requesting one verification code, the assistant waits for you to provide it. It does not retrieve SMS messages automatically.

Exports default to the most recent 30 calendar days in UTC+8. New credentials start a new isolated login. A cached session may be reused only when the account has been confirmed and you explicitly request reuse. Access tokens are refreshed normally as they approach expiration; the long-term validity of refresh tokens has not been confirmed.

## Export with Python

The skill handles browser login and SMS verification; the Python CLI does not accept a password argument. Initialize these paths from the `skill/` directory, keeping personal data outside the skill directory and generating a new run ID for every export:

```sh
HH_SKILL_DIR="$(pwd)"
HH_WORK_DIR="$HOME/HuaweiHealth"
HH_RUN_ID="$(date +%Y%m%d-%H%M%S)"
HH_SESSION="$HH_WORK_DIR/.secrets/huawei-health/session-$HH_RUN_ID.json"
HH_OUTPUT="$HH_WORK_DIR/exports/$HH_RUN_ID"
```

For an installed skill, set `HH_SKILL_DIR` to its actual absolute path; adjust `HH_WORK_DIR` as needed. These variables contain only paths and a run ID. Follow the [browser login instructions](references/browser-login.md) to import this login's tokens through hidden stdin into the cache at `HH_SESSION`, then run:

Shell variables only persist in the current terminal. If an agent's terminal calls use separate shells, retain the same run's paths and set them again in each call, or use absolute paths directly. Do not regenerate the run ID after importing tokens and accidentally select a different cache.

```sh
python3 "$HH_SKILL_DIR/scripts/health.py" export \
  --session "$HH_SESSION" --output "$HH_OUTPUT" --days 30
```

To restrict version-based reads, append `--types 500044,7,9,700013` to the export command; regular statistics endpoints are still queried. Generate a new run ID for each export. The output directory must be empty; do not clear or mix existing data.

With exit code **0** or **2** and a readable `manifest.json` in the output, you can generate the dashboard below. **2** means partial coverage: chaining export and dashboard commands with `&&` would skip the partial results. For exit code **1**, address the reported error first.

```sh
python3 "$HH_SKILL_DIR/scripts/dashboard.py" \
  --input "$HH_OUTPUT" --output "$HH_OUTPUT/dashboard.html"
```

Inspect the selected cache's status or run offline tests:

```sh
python3 "$HH_SKILL_DIR/scripts/health.py" status --session "$HH_SESSION"
python3 -m unittest discover -s "$HH_SKILL_DIR/../tests"
```

An export may take several minutes, depending on the selected types, data volume, and pagination. Use a fresh output directory for each run; do not mix accounts. Network exports use normal API requests to read your own data. Creating the skill or running offline tests does not log in or send SMS messages.

Live progress goes to stderr: session validation, numbered requests and outcomes, normalization, and ZIP packaging. Stdout remains the final JSON summary, with a human-readable message explaining that files were generated with partial coverage and can be used for a dashboard. Authentication/rate-limit stops and request failures are called out separately. Exit code 2 retains its partial-coverage meaning.

## Token renewal

The project exchanges a `refreshToken` for a new `accessToken` to maintain health API access. After a normal initial login, the private session cache stores `uid`, `accessToken`, `refreshToken`, and the millisecond expiry timestamp `accessTokenExpireTime`. It does not store passwords or verification codes. Directories use mode `0700` and files use `0600`.

| Use case | Renewal behavior |
| --- | --- |
| Occasional exports (★ Recommended) | Validate the session at export startup; check expiry before every data request and refresh when 120 seconds or less remain. No separate observer is needed. |
| Renewal while idle | Run `scripts/keepalive.py` only when explicitly requested. It schedules refreshes using the cached expiry time and observes for 24 hours by default. |

The implementation is in [health.py](scripts/health.py) and [keepalive.py](scripts/keepalive.py):

1. Send the cached `refreshToken` and `appId=10414141` to `https://healthsession.things.dbankcloud.cn/commonAbility/userAccessToken/refresh`.
2. Require a successful response with an access token and expiry time. If a `uid` is returned, it must match the cached account. Save a new `refreshToken` when returned; otherwise retain the existing one. Replace the cache atomically through a temporary file.
3. At export startup and after each observer renewal, verify the account and China region through `/commonAbility/userAccessToken/query` on the same host. The observer also requires the new expiry to advance beyond the renewal margin to avoid repeated refreshes.

### Observe ongoing renewal

Reuse the path variables above and the confirmed session. Set the paths again in a new terminal; do not start a new login:

```sh
python3 "$HH_SKILL_DIR/scripts/keepalive.py" --session "$HH_SESSION" \
  --state "$HH_WORK_DIR/.local/keepalive/status.json" --hours 24
```

By default, the observer calls the normal refresh endpoint 120 seconds before the access token expires, then verifies the account context. While waiting, it reloads the cache at intervals of at most 60 seconds. It does not read health data, log in, or send SMS messages. Set `--hours 0` to run until manually stopped; stop it with SIGTERM or Ctrl+C.

The status file and standard output include `phase`, `refreshCount`, expiry/next-refresh times, and token rotation flags without exposing tokens or account details. `phase=waiting` means it is waiting, `refreshed` records a completed renewal, and `failed` means it has stopped. Waiting does not establish long-term validity. To inspect the cache:

```sh
python3 "$HH_SKILL_DIR/scripts/health.py" status --session "$HH_SESSION"
```

`status` reads only the local cache and does not validate it online. A positive remaining lifetime does not establish that the server still accepts the token.

### Known limitations

- Only one observer may use a session at a time, but the lock currently covers observers only; exports and manual refreshes do not share it. Stop the observer before exporting with the same cache, then restart it afterward. Do not concurrently export, manually refresh, or re-import the same cache: competing writers may overwrite newer credentials or race during refresh.
- A network, refresh, or account-verification failure stops the observer. There is no automatic retry, login, or SMS fallback. Inspect the redacted status and resolve the cause; use normal account-owner login if reauthentication is necessary.
- Renewal applies to health API access tokens, not official website login cookies. The refresh token's long-term validity, revocation policy, and ability to support indefinite renewal remain unconfirmed. Short-term success does not establish permanent validity.
- The observer depends on a running local process, network connectivity, and the computer remaining awake. It does not execute while the process is stopped or the computer sleeps, and does not install a startup task by default.

Offline renewal tests use a simulated client to verify scheduling, failure stops, and the single-observer lock. They do not establish long-term renewal with real tokens.

## Output

| Path | Contents |
| --- | --- |
| `interfaces/` | One JSON file per endpoint, including business parameters, status, and raw responses |
| `datasets/` | Data normalized by type, with timestamps, sources, and pagination coverage |
| `activity/` | Separate outputs for steps, distance, floors climbed, and active calories |
| `mapping.json` | Field names, meanings, units, verified enumerations, and unknowns |
| `type-mapping.json` | The 127 newer dictionary types, legacy core types, and cloud mappings |
| `provenance.json` | APK version, hash, source, and verification details |
| `manifest.json` | Endpoint results, reasons for skipped calls, and coverage limitations |
| `huawei-health-data.zip` | An archive of the files above, excluding session credentials |

`recordCount` counts records in responses or datasets, rather than days of measurement. Daily statistics from different sources are kept separate. Synchronized records may contain updates to events from earlier dates; normalized results are filtered by event time. Records without a confirmed event time are retained in `undatedRecords`. Binary `detailData` is preserved, and HRV RMSSD is handled separately from raw RR intervals.

Coverage of the entire app has not been verified, so exports default to `manifest.status=partial` and CLI exit code **2**, while successfully retrieved results are still delivered. Exit code 1 indicates a session, input, or execution error. A partial export should not trigger another login, another SMS request, or substitution of missing data with zeroes.

## Offline health dashboard

### 1. Generate and open a simulated dashboard (★ Recommended)

With Python 3.10+ installed, run these commands from the project root. No account or third-party Python packages are required:

```sh
python3 scripts/dashboard.py --demo --output "$HOME/HuaweiHealth/exports/demo/dashboard.html"
open "$HOME/HuaweiHealth/exports/demo/dashboard.html"
```

The `open` command is for macOS. On other platforms, double-click the generated `dashboard.html` in your file manager and open it in a browser that supports `DecompressionStream`. The top-right badge says **Simulated data demo** (模拟数据演示). This mode does not log in or call health APIs.

You can also send this prompt to your assistant:

```text
Use $huawei-health-cloud-export to show the offline health dashboard with simulated data.
```

### 2. Use your own existing export

To retrieve fresh data, first follow **Use the skill** above to sign in and export your own records. If you already have an export directory, run:

```sh
HH_EXPORT_DIR="/absolute/path/to/your/export"
python3 scripts/dashboard.py --input "$HH_EXPORT_DIR" --output "$HH_EXPORT_DIR/dashboard.html"
open "$HH_EXPORT_DIR/dashboard.html"
```

Set `HH_EXPORT_DIR` to the actual absolute path of an existing export, containing `manifest.json` and its exported files. Run these commands from the `skill/` directory; for an installed skill, use the script's absolute path instead. Dashboard generation only reads local files and makes no network requests; partial exports can also display the data already retrieved. The page is an offline snapshot. To update it, export again, regenerate the HTML, and reload the page.

The dashboard uses a Huawei watch-inspired design with an AMOLED black background, rounded cards, colorful charts, and large numbers. It displays custom activity rings, heart rate, HRV, activity trends, sleep stages, and stress records. Controls support dates, 7- and 30-day ranges, trend metrics, per-metric data sources, daily goals, previous/next-day navigation, jumps to card details, fullscreen, and pausing animations. The layout adapts to mobile screens and respects the system's reduced-motion preference. Data, styles, and scripts are embedded in a single HTML file that works offline. You can also ask the skill to “generate a health dashboard from this export directory” or “show the dashboard using simulated data.”

Use the top navigation on desktop or the bottom pill navigation on mobile to switch between **Health overview** (健康总览), **All metrics** (全部指标), and **Data archive** (数据档案). All metrics adds topics such as resting heart rate, emotion, altitude, floors climbed, active-hour markers, basal metabolism, activity segments, extended sleep fields, and achievements. Each topic supports field and source selection. Data archive includes every dataset, endpoint result, activity statistic, and field/coverage reference from the export. It supports search, status and date filters, pagination, expansion of all unknown fields, and downloads of complete JSON display copies. Undated records, deletion markers, and undecoded sequences are also accessible.

### Dashboard controls

| Task | How to do it |
| --- | --- |
| Switch views | Use **Health overview** (健康总览), **All metrics** (全部指标), or **Data archive** (数据档案) in the top navigation on desktop or bottom navigation on mobile. |
| Select a day or trend range | Use the date picker or left/right arrows to change the day. Select **Last 7 days / Last 30 days** (近 7 天 / 近 30 天) to change the trend window. |
| Explore activity trends | Select **Steps / Calories / Distance** (步数 / 热量 / 距离) in the trend card. Click a bar to select that day. |
| Set activity goals | Click **Adjust goals** (调整目标) in the daily activity card, enter steps, calories, and distance, then save. Goals affect the view only and are saved in this browser across reloads. |
| Select metrics and sources | In All metrics, choose a category and use each card's field and source selectors. Choose **All exported dates** (全部导出日期) or the selected 7/30-day window. Overview sources can be selected in **Data and sources** (数据与来源). |
| Inspect complete records | Click **View all records and fields** (查看全部记录与字段) on a metric card, or select a file in Data archive. Filter by file category, status, record source, date, or field values. |
| Expand unknown fields and special records | Expand a record's fields in the archive. The collection selector also offers any undated records, deletion markers, and requests/responses present in that file, plus **Complete file and all fields** (完整文件与所有字段). |
| Download JSON | Click **Download complete JSON** (下载完整 JSON) to save a complete display copy of the selected file, including records outside the active filters. Authentication fields are hidden and large integers are preserved as strings. |
| Check coverage and control the display | Open **Data and sources** (数据与来源) to inspect export status and sources. Use the top-right fullscreen button and the footer's animation toggle. |

Archive files are embedded individually with gzip compression and decompressed on demand in the browser, which must support `DecompressionStream`. Dense charts explicitly label the number of sampled points; the complete records are not truncated. Display copies hide authentication fields and convert large integers to strings to preserve precision. The original export files on disk are not modified. Unknown units, enumerations, and binary payloads are not interpreted as health measurements.

Simulated pages always identify their data as fictional. Pages generated from real exports retain coverage limitations, leave missing values empty, and keep data from different devices separate. Only recognized fields are rendered as measurements: undecoded sleep details and summaries with unconfirmed units are not used to infer durations. Goals and overview/metric source and field selections are saved per HTML path in this browser across reloads. Moving the file or switching browsers may require setting them again. If browser storage is unavailable, settings apply only to the current page and a notice is shown. Only view preferences are stored. HTML generated from real records contains health data and should be kept alongside JSON files in your personal data workspace; the repository's `exports/` directory is also Git-ignored. Generated files are not uploaded automatically or added automatically to the existing data ZIP.

For request parameter differences, failure cases, authentication schemes, and code locations, see the [interface notes](references/interfaces.md), [API catalog](references/api-catalog.json), and [type mappings](references/type-mapping.json). Regions outside mainland China have not been verified. When updating the supported app version, update provenance and verification records as well as request headers.

The dashboard's three rings represent custom goals for steps, active calories, and distance. Huawei's official Activity Rings represent active calories, exercise duration, and active hours. Fields whose mappings are unconfirmed are not forced into the official ring definitions.
