# V3 当前设计

## 从提问到报告

```mermaid
flowchart TD
    UI[Web 研究对话] --> API[FastAPI]
    API --> P[(个人 SQLite)]
    P --> C[五层记忆组装]
    C --> PI[每次请求启动 pi CLI]
    PI --> E[leaders.ts 扩展]
    E --> L[硅基流动或本机 pi 模型]
    E --> T[Python 量化工具]
    API --> W[报告预计算与工具箱]
    W --> T
    T --> D[(公共行情 SQLite)]
    T --> S[行情源与可选秘塔搜索]
    PI --> A[阶段与工具事件]
    A --> UI
    A --> P
```

入口是 [serve_v3.py](../frontend/serve_v3.py)。[v3.py](../frontend/v3.py) 处理 /api/v3/run，按 X-Profile 解析固定档案并核对会话归属。普通问题直接交给模型，报告请求还通过 web_worker.py 生成市场宽度、涨停梯队、板块强度和四类候选的图表数据。图表预计算与模型自主调用工具分开统计。

[agent_stream.py](../frontend/agent_stream.py) 将 pi JSON 事件转换为逐行 JSON，页面展示阶段、调用参数摘要、耗时、结果概述和压缩状态。最终回答和报告随会话保存。页面不展示模型内部推理。

## pi 与金融工具

使用 pnpm 锁定的 pi-coding-agent 和 pi-ai 1.12.0。Web 通过 --no-session 启动短生命周期进程，关闭内置工具、MCP 和默认技能发现。命令行由 start.ps1 启动，使用项目模板。Web 的档案、记忆和工具限制仅在 Web 路径生效。

[leaders.ts](../stock-agent-v3/.pi/extensions/leaders.ts) 通过 registerProvider 接入硅基流动，注册窗口 65,536 Tokens、输出上限 4,096 Tokens。before_provider_request 为指定 DeepSeek V4 系列关闭深度思考。before_agent_start 注入启用的个人技能，context 在请求模型前裁剪工具文本。pi 原生压缩只作用于当前进程。

| 工具类别 | 注册名 |
| --- | --- |
| 行情与板块 | get_realtime_quotes、get_history_kline、get_sector_stocks |
| 因子与资金 | calculate_ta_indicators、get_financial_metrics、get_money_flow |
| 热点与情绪 | track_market_hotspots、analyze_limit_up、search_metaso |
| 策略与风控 | multi_factor_screening、run_backtest、risk_filter、trade_review |

工具由 [engine.py](../stock-agent-v3/engine.py) 分派。Web 禁止模型直接写入 trade_review，用户通过工具箱提交已完成交易。秘塔由开关控制。Skill 引导模型核对时点、主线、量价、财报、资金及风险，缺失证据需说明。Skill 不保证模型每次都按固定顺序调用工具。

## 数据与记忆

市场库 data/market.sqlite 保存行情日表、交易日历、K 线和上游缓存。日表校验行数与摘要，K 线按缺口查询。行情适配器和秘塔客户端随 V3 分发。搜索缓存按用户区分键，物理存储仍在市场库。CLI 的复盘默认也在市场库。

Web 为每个档案创建 data/users 下的 SQLite 文件，使用用户名摘要命名。会话原文保留，模型只收到筛选后的上下文。以下预算按 UTF-8 字节计算，不能用来推算账单。

| 层 | 来源与行为 |
| --- | --- |
| 工作记忆 | turns 中最近成功对话最多 6 轮，约 10,000 字节。长文本保留首尾。工具文本另设单条 9,000、合计约 18,000 字节预算，优先最新结果 |
| 会话摘要 | digests 缓存早期原文摘录，保留最早意图并按代码、关键词与新近程度召回，约 5,000 字节 |
| 长期偏好 | preferences 保存用户确认的选股风格、风险限制和关注方向 |
| 复盘经验 | reviews 按股票代码、问题和研究日期过滤，最多 8 条去重样本。排除截止日后平仓的交易 |
| 个人技能 | skills 存储 leader-analysis 与 personal-rules。相同正文不重复发版，清空补充规则即停用，恢复旧正文会创建新版本 |

[research_memory.py](../frontend/research_memory.py) 负责组装。/api/v3/memory 提供预览。复盘日期过滤没有覆盖所有历史对话和个性规则，严格历史实验仍需独立的时点隔离。

## 验证范围

在仓库根目录运行前端测试和两个记忆案例。在 stock-agent-v3 目录运行引擎测试与扩展检查。

~~~powershell
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -X utf8 -m unittest discover -s frontend
& $py -X utf8 frontend/memory_cases.py
Push-Location stock-agent-v3
& $py -X utf8 -m unittest test_engine
node verify.mjs
Pop-Location
~~~

完整测试需要本地 2026-12-21 至 25 日的行情、600519 历史日线和相关因子缓存。首次五日初始化不保证具备这些样本。memory_cases.py 在临时档案中模拟低位首板和趋势突破，检验召回、隔离、版本与模型输入。成交价和模型回答为模拟值，不证明策略有效。
