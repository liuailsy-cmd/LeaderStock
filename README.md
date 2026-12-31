# LeaderStock

基于本地 [pi-main](pi-main/) 源码的 A 股研究应用。支持全市场行情扫描、龙头研究、工具查询、策略回测和会话研究。仅供研究，不执行交易。

## 启动 Web 服务

Windows 可直接双击根目录的 [restart.cmd](restart.cmd)，或在 PowerShell 中运行 `.\restart.cmd`。脚本在后台启动或重启 [LeaderStock](http://127.0.0.1:8774/)，并检查登录页。若检测到研究或采集正在运行，按回车取消，输入 Y 继续。服务日志保存在 `database/data/logs/server.log`。脚本只管理本项目虚拟环境启动的默认端口服务。

在仓库根目录打开 PowerShell。已安装依赖时，直接使用根目录的 Python 解释器，无需激活虚拟环境或运行 PowerShell 脚本。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m tools.server.main
```

打开 [http://127.0.0.1:8774](http://127.0.0.1:8774/)。前台运行时按 Ctrl+C 停止。端口被占用时可在命令末尾加 `--port 8775`。

## 开发与发布

本地在 `dev` 开发，正式版跟随 `main`。先按下文的首次安装步骤准备 Windows 环境，复制 database/.env.example 到 database/.env 并填写本地密钥。默认是开发模式，采集和日报都不会自动运行。手动调试仍可能产生费用。

| 本地命令 | 用途 |
|---|---|
| `.\restart.cmd` | 启动或重启本地实例 |
| `.\sync_data.cmd` | 仅将服务器 market.sqlite 的在线快照下载到本地，校验 SHA-256 和完整性后更新。原行情保存在本地 database/data/backups |
| `.\deploy.cmd` | 从无未提交修改的 dev 发布，验收通过后快进 main，原子推送两个分支，上传同版本 Git 包并部署 |

先用 `git add` 和 `git commit` 提交要发布的文件。脚本依赖已配置的 GitHub 和 SSH 别名 tx-jianmu-01。遇到分支分叉、测试失败或服务器有任务运行时会停止，排除原因后重新执行。GitHub 更新早于服务器切换，部署失败不会回退 GitHub。发布不上传本地 .env 和业务数据库。

| 配置项 | 本地 database/.env | 服务器 LeaderStock-config/.env |
|---|---|---|
| LEADER_ENV | development | production |
| LEADER_DATA_DIR | database/data | /home/ubuntu/project/LeaderStock-data |
| LEADER_SCHEDULER | false | true |
| LEADER_DAILY | false | true |
| LEADER_PORT | 8774 | 8774 |

操作系统环境变量优先。可用 LEADER_CONFIG_FILE 指向其他配置。生产数据路径必须在代码目录之外。共享技能随 Git 更新，用户自定义和已进化技能不会被覆盖。后端 Profile.save_evolved_skill 按期望版本写入，旧版本进入相应用户库的 skill_revisions，仅在首次写入进化技能时建表。

## Ubuntu 正式环境

服务器使用 ubuntu 账号，项目父目录为 /home/ubuntu/project。LeaderStock 指向 LeaderStock-releases 中的当前 Git 版本，LeaderStock-previous 指向上一版。各版本隔离安装 Python、Node 和 pi 依赖。服务使用 systemd，监听 127.0.0.1:8774。LeaderStock-data 存放数据库、激活码和业务日志，LeaderStock-config 存放正式配置，LeaderStock-backups 存放每日北京时间 03:15 和发布切换前的私有快照。备份排除已登录会话。旧版本和备份保留在同一服务器，需关注剩余空间并另做异机备份。

发布脚本针对现有服务器，首次执行时迁移原部署。每次发布先在新目录构建和离线验收，再检查任务、停止旧服务、备份、切换、启动和检查登录与鉴权。健康检查失败会尝试恢复旧代码。回退不会覆盖数据库，涉及不向后兼容的表结构变更需另行评估数据恢复。

```bash
cd /home/ubuntu/project/LeaderStock
systemctl status leaderstock leaderstock-backup.timer
journalctl -u leaderstock -f
sudo systemctl restart leaderstock
# 以下为按需操作
.venv/bin/python -m testscript.backup
sh testscript/rerun_daily.sh 2026-12-29
bash testscript/rollback.sh
```

在本地另开终端保持 SSH 隧道运行，浏览器访问 http://127.0.0.1:18774/login 。

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18774:127.0.0.1:8774 tx-jianmu-01
```

## 模型运行配置

统一编辑 [tools/agent/runtime.json](tools/agent/runtime.json)。保存后运行 `.\.venv\Scripts\python.exe -X utf8 -m tools.agent.runtime` 检查字段、类型和取值。Web 服务重启后加载新配置，单独启动的日报、补录或命令行进程在下次启动时读取。运行中的任务继续使用启动时的设置。密钥、服务地址和模型名称沿用 `database/.env`。

| 字段 | 默认值 | 作用 |
|---|---|---|
| `analysis_timeout_seconds` | 300 | 网页对话和日报的整轮时限，包含模型思考、工具和回答，排除等待用户确认的时间。日报中断判定为此时限的两倍 |
| `tool_timeout_seconds` | 180 | 单次工具子进程时限，也用于市场概览查询 |
| `permission_timeout_seconds` | 120 | 每次等待补充需求或授权的秒数 |
| `thinking_level` | medium | 硅基流动 SDK 和 CLI 共用思考强度。可选 off、minimal、low、medium、high、xhigh、max，实际支持取决于模型。DeepSeek V4 使用 off 时同步关闭深度思考 |
| `context_window_tokens` / `max_output_tokens` | 1024000 / 102400 | 向 pi 声明硅基流动模型的上下文窗口及输出上限。输出上限必须小于窗口，实际额度仍受模型服务限制 |
| `backend` / `backfill_backend` | sdk / cli | 网页和定时日报的默认运行方式、独立历史补录方式。普通运行可用环境变量 LEADER_AGENT 临时覆盖。CLI 不支持网页交互弹窗 |
| `max_concurrent_sessions` | 4 | 网页会话并发数。系统日报独立串行执行 |
| `sdk_startup_seconds` / `sdk_shutdown_seconds` | 20 / 2 | SDK 进程就绪与退出的等待时间 |
| `sdk_idle_seconds` / `daily_idle_seconds` | 600 / 1 | 网页、日报的空闲进程保留时间 |
| `sdk_retry_enabled` | false | pi SDK 的自动重试开关，独立于行情补采计划 |

例如，将整轮分析延长至 15 分钟，只需把 `analysis_timeout_seconds` 改成 `900`。这不会改变模型单次输出上限或工具超时。全部时长均以秒为单位，使用正整数。未配置硅基流动时，模型和思考参数沿用本机 pi 的配置。

## 终端账号管理

在项目根目录运行，先用 list 核对环境及认证库路径。Windows 本地使用 `.\.venv\Scripts\python.exe -X utf8 -m testscript.manage_users list`。管理生产账号时先执行 `ssh tx-jianmu-01`，再运行下列命令，按需选择其中一项。

```bash
cd /home/ubuntu/project/LeaderStock
.venv/bin/python -m testscript.manage_users list
.venv/bin/python -m testscript.manage_users create zhangsan
.venv/bin/python -m testscript.manage_users passwd zhangsan
.venv/bin/python -m testscript.manage_users disable zhangsan
.venv/bin/python -m testscript.manage_users enable zhangsan
```

新密码通过终端隐藏输入两次，长度 10–256 个字符。新账号直接登录，首次访问时建立独立用户库。改密、禁用均注销该账号的现有登录会话，不删除对话或技能。改密不会自动启用被禁用的账号。正在执行的请求不会因此强行终止。以上操作不需要重启，禁止操作 system。公网无注册或账号管理接口。命令只操作当前环境，发布和行情同步都不会复制账号信息。

## 用户登录

首次运行后打开 [登录页](http://127.0.0.1:8774/login)，点击「首次使用？设置密码」。输入账号 local 或 tester，并使用本机 `database/data/activation/` 下对应的同名 .txt 文件中的一次性激活码。设置至少 10 个字符的密码，成功后激活码作废并移除。日常登录仅需账号与密码。连续输错 5 次暂停 5 分钟。登录有效期 12 小时，侧栏可退出登录。

系统账号 system 用于定时任务和历史日报补录。请限制其他人对项目文件和数据库的直接访问，网页登录无法保护本地文件。

## 首次安装

准备 Python 3.12、Node.js 24 或更高版本和 pnpm。项目自带 pi 源码，运行依赖由 [锁文件](testscript/pnpm-lock.yaml) 固定。允许执行 PowerShell 脚本的环境可运行 `.\testscript\build.ps1` 完成安装和离线验收。若系统禁止执行脚本，可逐行运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r testscript\requirements.txt
pnpm.cmd --dir testscript install --frozen-lockfile --ignore-scripts --node-linker=hoisted --modules-dir=../pi-main/node_modules
$target = "pi-main/packages/ai/src/providers/data"
New-Item -ItemType Directory -Force -Path $target | Out-Null
Get-ChildItem pi-main/node_modules/@earendil-works/pi-ai/dist/providers/data -Force -File | Copy-Item -Destination $target -Force
node pi-main/packages/ai/scripts/check-model-data.ts
if (!(Test-Path database/.env)) { Copy-Item database/.env.example database/.env }
```

在 `database/.env` 配置硅基流动的 `SILICONFLOW_API_KEY` 和 `SILICONFLOW_MODEL`。未配置时对话依赖本机 pi 的模型配置。秘塔搜索按需填写 `METASO_API_KEY`。模型和搜索可能联网并产生费用。行情采集无需模型密钥。

## 研究工作区

Agent 使用 [9 个研究工具](tools/data/README.md)，关闭秘塔后可用 8 个。市场概览支持只读查看个股财报、行业成分和数据来源。

研究工作区仅在后端使用。Agent 从当前账号、当前对话已落库的工具事件重建查询范围、关键数据和缺口，超时、取消和重启后仍可复用。前端只展示对话和执行进度。

SDK 在每次工具执行后更新下一轮模型可见的工作区，CLI 兼容模式在每次提问时读取。工作区只辅助复用证据，不会拦截工具调用。项目已移除对工具文本的单次和累计字节裁剪，模型上下文窗口、原生压缩、接口分页和运行超时仍然生效。

## 研究报告

直接在对话里描述研究目标。所有用户共用[研究报告](skills/research-report/SKILL.md)、[龙头分析](skills/leader-analysis/SKILL.md)和[实战经验总结](skills/practical-experience/SKILL.md)，报告使用中文，依次写结论、分析、数据完整性和风险。模型按问题决定工具、范围、篇幅和证据。修改该文件后，下一轮请求会加载新版。个人规则仍按用户隔离。旧报告附图可在原对话中展开查看。

## 对话中的需求确认与授权

网页的流式 SDK 对话使用 [研究钩子](tools/agent/hooks.mjs)。研究条件不明确且会改变判断时，模型可以在本轮提问。龙头报告和上涨评分使用已有默认值。需要扩大研究范围时，弹窗显示具体提议。补充需求不代表同意额外权限。

- 相关的公开检索默认可用。输入“只使用本地数据”可禁用本轮秘塔搜索，输入“联网前先问我”会在首次调用秘塔前申请本轮许可，包括读取秘塔缓存。限制只针对搜索，模型本身仍可能通过网络服务运行。
- “只分析600519”这类明确限定六位代码的请求，对其他代码的直接查询、等值或列表筛选、搜索关键词会触发范围确认。总体市场统计、公司别名及其他自然语言范围由模型结合指令判断，不构成数据库访问控制。
- [后端](tools/agent/hooks.py)按账号、会话和一次性请求编号校验回复。默认 120 秒未答复按未授权处理，等待时间不计入模型运行时限。取消本轮后请求立即失效。许可不跨轮次，也不能突破研究截止日或开放账户操作。
- 系统日报不弹窗。非流式请求和命令行回退无法接收弹窗答复，需要事先确认的秘塔调用会关闭。更新后端后需重启服务并刷新页面。

## 补录历史真龙日报

在 [backfill_daily.py](testscript/backfill_daily.py) 底部设置起止日期，运行 `.\.venv\Scripts\python.exe -X utf8 testscript\backfill_daily.py`。此脚本调用所配置的模型及按需搜索，可能产生费用。可关闭网页，保持电脑和脚本运行。

按自然日升序生成，休市日沿用当时最近行情。只对 system 补录，跳过已成功或仍在运行的日期，保留失败尝试。默认第一轮结束后重试遗漏日期一次，连续失败三次则停止。可重复运行，进度见 `database/data/backfill_daily.log`。数据库中 `turns.research_day` 是报告所属日期，`turns.day` 是实际生成日期，`body.daily.backfill` 标识事后补录。评估实盘前瞻效果时应将补录和当日原始报告分开。

## 定时任务与本地查询

启动 Web 服务后，从侧栏打开「定时任务」，可查看当日数据采集和最近 7 份系统真龙日报。浏览器可关闭，行情采集需要 Web 服务运行。

- 每天北京时间 17:00 开始检查当日采集完整度。达标条件为通过项数占总项数至少 80%，18 项中至少通过 15 项。每轮采集结束立即检查，采集期间也读取已提交进度。22:00 仍未达标或缺少记录则按现有资料执行。已确认休市时 17:00 使用最近行情。独立账号 system 使用当时的技能和配置的模型寻找真龙。秘塔已配置时可按需使用，模型与搜索可能计费。
- 每天一个新会话，按日期在 SQLite 写事务内认领。中断或失败只保留诊断记录，当天不再重跑。仅在 17:00 至 22:00 的执行窗口内启动，不跨日补历史。只有 completed 且有回答的记录可用于后续对比。当前仅归档，不自动修改技能。
- 本机另设 Windows 计划任务 LeaderStock-DailyDragon，当前用户登录时执行同一入口 `python -m tools.server.services.daily`，与服务共享去重逻辑。迁移电脑后可直接保持 Web 服务运行。两种方式都需要电脑开机。

- 每天北京时间 16:30 检查交易日，休市跳过。当天晚启动会补跑。状态保存在行情库的 `daily_collection` 表。
- 任务采集全市场收盘、四个指数近五日、涨停池、炸板池、财报、业绩预告、龙虎榜、机构交易、北向历史、财经快讯、微博热点、政策新闻、概念板块、个股日线和主力资金。
- 完整率按通过校验的数据项数计算。个股日线和主力资金先取当日批量数据，缺项或跨日时按代码查询腾讯历史日线、东方财富历史资金。按目标日期和收盘价复核，逐只提交，已入库的有效记录跳过。已核实全天停牌的缺项从应采数中扣除，无法确认的保留缺项。历史资金仅能获取上游仍提供的日期。
- 每轮结束 30 分钟后仅重试缺项，首次执行之外最多五次。重启后继续处理到期的重试。日线每秒最多发起 4 次请求，历史资金每秒最多 1 次。出现限流时该来源仍按独立冷却时间暂停。详细错误见 `database/data/logs/collection.log`，日志按 8 MB 轮转，保留 6 份备份。页面仅展示状态和覆盖统计。
- 市场概览、研究工具和 Agent 的行情查询只使用本地数据。日线和资金从采集日开始积累，历史缺口、单股公告、个股新闻和概念成分等未采集资料会提示未更新。手动扫描历史快照不会补齐这些资料。
- 秘塔搜索按用户、规范化关键词与截止日匹配缓存，30 分钟内复用结果，缺失或过期时才联网。配置密钥后，后端默认向对话和日报开放秘塔，由模型按需搜索。
- 「真龙日报」可按日期查看已完成的系统日报。页面每 30 秒检查更新，回到页面时也会检查。关闭提醒或查看后，后端在 accounts.daily_seen 记录当前账号已确认的版本。

公共库按日期保存行情。通过 [数据库说明](database/README.md) 中的 daily_coverage 视图可以核对各日行情、K 线、资金与接口快照。

## 采集行情

首次使用可联网初始化最近五个已收盘交易日的全市场快照和四个指数。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m tools.market
```

按交易日逐日补齐行情，修改 [backfill_market.py](testscript/backfill_market.py) 末尾的 `start_date`、`end_date` 和各项开关。包含首尾日期，跳过未收盘日期和已入库数据。默认补收盘快照、指数、涨停池、炸板池、龙虎榜、机构交易、个股日线和主力资金。仅支持当日采集的资料不会写入历史日期。

```powershell
.\.venv\Scripts\python.exe -X utf8 testscript\backfill_market.py
```

每次按日期升序执行，个股按代码查缺，断点重跑保留已提交记录。历史接口限流或数据不可用时会列出未完成日期，错误见 `database/data/logs/collection.log`。脚本不改动定时任务的重试次数。

只需收盘快照时，修改 [scan_market.py](testscript/scan_market.py) 末尾的 `start_date`、`end_date`，使用 `YYYY-MM-DD` 格式。设置 `check_only = True` 可只读校验。

```powershell
.\.venv\Scripts\python.exe -X utf8 testscript\scan_market.py
```

范围包含首尾交易日。脚本逐日提交，重跑时跳过已通过校验的日期。快照包含证券代码、名称、行业、交易所、收盘价和涨跌幅。逐股 K 线、财报及资金数据按工具需求另行获取。

## 项目目录

| 目录 | 用途 |
| --- | --- |
| [pi-main](pi-main/) | pi 框架源码及运行依赖 |
| [frontend](frontend/) | 静态页面、用户输入和结果展示 |
| [database](database/) | 表结构、数据库访问、本地配置和数据 |
| [skills](skills/) | 项目内置的龙头研究技能与全用户共享的报告技能 |
| [tools](tools/) | 金融工具、行情源、[Web 服务](tools/server/)、[Agent 执行与研究记忆](tools/agent/) |
| [testscript](testscript/) | 构建、启动、采集及验收脚本 |

备份时保留 `database/data/market.sqlite` 和 `database/data/users/`，单独妥善保管 `database/.env`。同时备份 `database/data/auth.sqlite`，服务仅监听回环地址。

## 验收

```powershell
.\.venv\Scripts\python.exe -X utf8 testscript\verify.py offline
```

默认离线验收使用合成行情和本地模拟模型。将 `offline` 改为 `history` 可检查指定历史样本，需预先准备完整缓存。改为 `live` 会联网采集到临时库，不更新正式行情库。
