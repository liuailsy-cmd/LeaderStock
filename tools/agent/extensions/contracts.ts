import { Type as T } from "@earendil-works/pi-ai";

export const date = T.String({pattern:"^\\d{4}-\\d{2}-\\d{2}$"});
const optional = T.Optional;
const text = T.String({minLength:1});
const columns = T.Array(text,{minItems:1,uniqueItems:true});
const codes = T.Array(T.String({pattern:"^([034689][0-9]{5}|sh000001|sz399001|sz399006|sh000300)$"}),{minItems:1});
const range = {start:optional(date),end:optional(date)};
const offset = optional(T.Integer({minimum:0,description:"从0开始，下一页传 page.next"}));
const dataset = T.String({description:"用 get_data_catalog 查数据集和列名，不支持 SQL"});
const expression = T.String({maxLength:512,description:"数值列名、数字、括号、+ - * /、比较、and/or，不支持函数或代码"});
const predicates = T.Array(T.Object({
 field:text,op:T.String({description:"= != > >= < <= in not_in contains is_null not_null"}),
 value:optional(T.Union([T.String(),T.Number(),T.Boolean(),T.Array(T.Union([T.String(),T.Number()]))]))
}));
const aggregate = T.Array(T.Object({field:text,alias:optional(text),
 op:T.String({description:"sum mean min max count distinct median std first last period_return drawdown。后两项为百分数，按日期升序"})}));
const query = {
 ...range,codes:optional(codes),offset,fields:optional(columns),
 report:optional(T.String({pattern:"^[0-9]{8}$"})),
 filters:optional(predicates),group_by:optional(columns),aggregate:optional(aggregate),
 joins:optional(T.Array(T.Object({dataset,how:optional(T.String({description:"left / inner / anti"})),fields:optional(columns)}))),
 expression:optional(expression),alias:optional(text),rank_by:optional(text),having:optional(predicates),
 order_by:optional(T.Array(T.Object({field:text,direction:optional(T.Union([T.Literal("asc"),T.Literal("desc")]))}))),
 distinct:optional(T.Boolean())
};
const values = T.Array(T.Number(),{minItems:1});
export const tools = [
 ["get_data_catalog","查本地数据集、字段及截至 day 的可用日期。指定 dataset 查看逐日覆盖和字段含义。",{dataset:optional(dataset),...range}],
 ["get_trading_calendar","查交易日、上一交易日、最新收盘快照日和每日证券数。",{...range,offset}],
 ["search_securities","按关键词匹配本地股票名称、代码、行业，可用 codes 精确查。",{keyword:optional(text),codes:optional(codes),offset}],
 ["query_data","按 day 或 start 至 end 查公开数据，缺省取截止日前最近快照。先同日同代码关联（sectors 按行业，右列加数据集名前缀），再 filters、分组聚合、公式、排名、having、排序、fields、去重及分页。",{dataset,...query}],
 ["calculate_statistics","传 values 计算统计及排名，可传 other 计算相关性；或指定 dataset 和 aggregate，按 group_by 计算区间收益与回撤等。",{...query,dataset:optional(dataset),values:optional(values),other:optional(values)}],
 ["calculate_indicators","按证券算均线、MACD、RSI、布林带等，默认 quotes 收盘价，bars 才提供 ATR 和量价指标。windows 自定义均线周期，结果按日期倒序。",
  {...range,codes,dataset:optional(T.Union([T.Literal("quotes"),T.Literal("bars"),T.Literal("indices")])),offset,fields:optional(columns),
   period:optional(T.Union([T.Literal("day"),T.Literal("week"),T.Literal("month")])),windows:optional(T.Array(T.Integer({minimum:1,maximum:730})))}],
 ["calculate_expression","传 variables 键值对计算一个公式，或传 dataset 对列或聚合结果逐行计算，输出 alias 默认 result。",{...query,expression,dataset:optional(dataset),variables:optional(T.Record(T.String(),T.Number()))}],
 ["run_backtest","完整日线回测。用 signal 自定义收盘信号如 close > ma5 and ma5 > ma20，或选 strategy。下一交易日开盘买入，持有 hold_days 天后开盘卖出。",
  {codes,start:optional(date),signal:optional(expression),hold_days:optional(T.Integer({minimum:1,maximum:250})),
   strategy:optional(T.Union([T.Literal("breakout"),T.Literal("first_limit"),T.Literal("macd")])),cost_bps:optional(T.Number({minimum:0,exclusiveMaximum:10000}))}],
 ["search_metaso","公开关键词检索，先查秘塔缓存再按需联网。仅搜索公开信息，不发送个人数据。",{query:T.String({minLength:1,maxLength:180})}],
] as const;
