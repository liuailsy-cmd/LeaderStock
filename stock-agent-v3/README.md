# V3 龙头研究

## 硅基流动与秘塔

配置位于本目录私有的 .env，变量名见 .env.example，系统环境变量优先。密钥只交给后端，禁止提交 .env。start.ps1 和前端共用 leader_providers.py。配置 SILICONFLOW_API_KEY 和 SILICONFLOW_MODEL 后由 pi 加载硅基流动模型，未配置密钥则沿用 pi 原有模型。模型注册中的成本占位值为零，实际费用以服务商账单为准。

网页勾选“允许秘塔搜索”后，模型可按需调用 search_metaso，也可在工具箱直接搜索。CLI 在配置密钥时可直接检索。每次最多返回三条，按关键词与截止日缓存 30 分钟。指定日期时过滤缺日期或晚于截止日的结果。模型和搜索各自计费。

在 stock-agent-v3 目录运行。Node 24、pnpm、Python 3.12，默认使用上级目录的 .venv，可用 LEADER_PYTHON 指向其他解释器。运行时用 pnpm 锁定同版本的 @earendil-works/pi-coding-agent 1.12.0。

~~~powershell
# 新环境安装，当前工作区已安装
pnpm.cmd install --frozen-lockfile --ignore-scripts
$py = '..\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt

# 最近五个已收盘交易日，优先本地，缺失再联网
& $py -X utf8 market.py
.\start.ps1
~~~

启动脚本显式加载 V3 扩展及 Skill，关闭其他扩展自动发现。模型沿用本机 pi 配置，首次使用可在 pi 中 /login。也可从 V3 目录启动已安装的 pi 并在信任本地项目后自动发现 .pi。扩展在 before_agent_start 传入分析流程。

示例请求

- /skill:leader-analysis 离线分析 2026-12-21 到 25 日指数、行业强度、市场宽度和连板梯队，列出无法验证的证据。
- 按 40% 技术、30% 财务和 30% 资金筛选全市场，逐个复核前五名的风控和板块联动。
- 用 600519 最近一年日线回测 MACD 金叉，成本合计 20 基点，说明样本偏差。

## 不调用模型的验证

~~~powershell
$py = '..\.venv\Scripts\python.exe'
'{"offline":true,"day":"2026-12-25","limit":3}' | & $py -X utf8 engine.py multi_factor_screening
'{"offline":true,"codes":["600519"],"day":"2026-12-25","strategy":"macd"}' | & $py -X utf8 engine.py run_backtest
& $py -X utf8 -m unittest -v
node verify.mjs
~~~

测试使用本机 2026-12-21 至 25 日缓存及 600519 一年日线，复盘写入测试在内存库进行。工具参数定义见 .pi/extensions/leaders.ts，研究流程见 .pi/skills/leader-analysis/SKILL.md。

## 数据与边界

data/market.sqlite 保存 snapshots、quotes、sessions、bars、feeds、reviews。daily_market 视图按交易日与带交易所的代码合并日表和不复权 OHLCV，重叠时收盘取日表。未采集的开高低、量和换手为空。全市场日表按日期校验摘要，可选的 data/seed.sqlite 仅用于读取同结构的日表和交易日历。指数与个股日线按缺口补抓，周月按查询范围内实际交易日聚合，首尾周期可能不完整。初始化仅补最近五个交易日及四指数，涨停池等按需采集。

feeds 按来源和规范参数缓存 JSON，fetched 为 Unix 秒。实时报价 30 秒，资金榜 5 分钟，财报和涨停池 24 小时。离线不发网络请求，过期数据保留 expired 标记。限流时全市场报价回退至收盘快照，资金榜缺失时在 warning 中提示并重算权重。指定池报价使用腾讯，指定池资金使用逐股历史。个股百分位相对于实际筛选池，单股排名无比较价值。热点覆盖财联社、中国政府网和微博热股。风险检查以公告标题和业绩预告为线索，可能误报或漏报。

回测按标的独立计算，无法模拟组合资金分配、盘中撮合、分红除权或连续无法退出。行情与财报可能修订。复盘使用已平仓交易，fees 为人民币合计费用，净收益按买入金额计算，新闻限于可获取的近期条目。交易和复盘会保存在本机数据库，进入模型上下文的内容受所用模型服务约束。历史复盘用于生成下一轮可检验假设，不自动修改权重或下单。
