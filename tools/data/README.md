# Agent 研究工具

[Python 注册表](../registry.py) 的 TOOLS 和 [Pi 参数定义](../agent/extensions/contracts.ts) 共同定义模型能调用的工具。市场概览保留只读详情接口。Agent 不能执行任意 Python 或 SQL。

| 工具 | 能力 |
| --- | --- |
| get_data_catalog | 列出 20 个数据集，指定 dataset 可查每日原始行数和字段单位。覆盖数在披露日期过滤前统计 |
| get_trading_calendar | 查看交易日、前一交易日、快照日期和证券数 |
| search_securities | keyword 匹配名称、行业或代码，codes 精确匹配 |
| query_data | 查询、关联、筛选、分组、计算、排序、投影及分页 |
| calculate_statistics | 传 values 计算均值、样本标准差和排名，加 other 计算相关性。也可传 dataset 和 aggregate |
| calculate_expression | 传 variables 做标量计算，或传 dataset 对列计算。支持数字、标识符、四则运算、比较和 and/or |
| calculate_indicators | quotes 支持均线、MACD、RSI、布林带，bars 和 indices 可计算量比和 ATR14。windows 可增设均线周期 |
| run_backtest | 完整日线回测。signal 与 strategy 二选一，默认 breakout。次日开盘买入，hold_days 个交易日后开盘卖出，双边成本 cost_bps 默认 20 基点 |
| search_metaso | 开启搜索后可用。按用户、关键词和截止日缓存 30 分钟，未命中或过期后联网，可能计费 |

## 公开数据

基础表包括 quotes、sectors、bars、indices、money_flow。快照数据包括 limit_up、limit_broken、limit_down、financial、forecasts、concepts、concept_members、north_flow、dragon_tiger、institutions、news、policies、social、announcements、stock_news。目录中出现的数据集可能尚未采集。用 get_data_catalog 核对本地覆盖，实际查询以 rows、sources、errors、warnings 和 missing 为准。

query_data 默认取研究截止日前最近的可用快照。指定 day 后只查当天，区间用 start 和 end，包含首尾，单次最多跨 730 天。财报使用 report 选择报告期。交易日和快照日可能不同。证券代码保留前导零，指数用 sh000001、sh000300、sz399001、sz399006。

## 调用示例

以下为 query_data 参数。日期为示例，按本地覆盖调整。

查询行业内涨幅超过 3% 的证券数量，按数量降序排列。

```json
{
  "dataset": "quotes",
  "filters": [{"field":"pct","op":">","value":3}],
  "group_by": ["sector"],
  "aggregate": [{"field":"code","op":"count","alias":"n"}],
  "order_by": [{"field":"n","direction":"desc"}],
  "limit": 10
}
```

对区间内各证券首末有效收盘记录计算未复权涨幅和最大回撤。两者以百分数表示，回撤为非正值。用 count 核对观测数，样本起止日期可能有缺口。回测结果中的收益与回撤使用小数。

```json
{
  "dataset":"quotes", "start":"2026-12-21", "end":"2026-12-28",
  "group_by":["code"],
  "aggregate":[
    {"field":"price","op":"period_return","alias":"ret"},
    {"field":"price","op":"drawdown","alias":"dd"},
    {"field":"day","op":"count","alias":"n"}
  ],
  "expression":"ret + dd", "alias":"score",
  "rank_by":"score", "order_by":[{"field":"rank","direction":"asc"}]
}
```

提取涨停股的行业、连板数和换手率。

```json
{
  "dataset":"quotes",
  "joins":[{"dataset":"limit_up","how":"inner","fields":["连板数","换手率"]}],
  "fields":["day","code","name","sector","limit_up_连板数","limit_up_换手率"]
}
```

按同日同代码关联，右表 sectors 按同日同行业关联。left 和 inner 要求右表键唯一，anti 排除匹配行，右侧缺日期时拒绝排除。先执行 filters，再聚合、公式、排名和 having，最后排序、选列、去重和分页。limit 默认 20，最大 600，下一页将 page.next 传给 offset。

在项目根目录执行 `.venv\Scripts\python.exe -X utf8 testscript/test_tools.py` 检查本地副本，参数集中在脚本末尾，默认跳过付费搜索。
