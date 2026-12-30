'use strict';
const activityNames={...actions,get_data_catalog:'检查有哪些可用数据',get_trading_calendar:'核对交易日期',
 search_securities:'查找股票',query_data:'查询行情和公开资料',calculate_statistics:'汇总统计',
 calculate_expression:'按公式计算',calculate_indicators:'计算技术指标',search_metaso:'检索公开报道'};
const readerTerms={...activityNames,'research-report':'研究报告','leader-analysis':'龙头分析','practical-experience':'实战经验总结','personal-rules':'个人规则',
 beta:'相对市场的波动敏感度',quote:'收盘行情',quotes:'收盘行情',bars:'个股日线',indices:'指数行情',sectors:'行业汇总',money_flow:'主力资金',
 limit_up:'涨停股票',limit_broken:'盘中涨停但收盘未封住的股票',limit_down:'跌停股票',financial:'财务报表',
 forecasts:'业绩预告',concepts:'概念板块',concept_members:'概念板块成分股',north_flow:'北向资金',
 dragon_tiger:'龙虎榜',institutions:'机构交易',news:'财经快讯',policies:'政策消息',social:'社交平台热点',
 announcements:'公司公告',stock_news:'个股新闻',pct:'涨跌幅',period_return:'区间涨跌幅',drawdown:'最大回撤',
 day:'截止日',start:'起始日',end:'结束日',on_day:'当日记录',limit:'最多返回条数',offset:'跳过条数',query:'搜索内容',
 dataset:'资料类型',codes:'股票代码',code:'证券代码',name:'名称',sector:'行业',fields:'查看项目',report:'报告期',
 keyword:'关键词',exchange:'交易所',price:'收盘价',open:'开盘价',high:'最高价',low:'最低价',close:'收盘价',
 volume:'成交量',amount:'金额',main_pct:'主力资金占比',mean_pct:'平均涨跌幅',members:'成分股数',up:'上涨家数',
 group_by:'分组依据',aggregate:'统计方式',filters:'筛选条件',order_by:'排序依据',joins:'对照资料',having:'汇总后筛选',
 distinct:'去重',field:'项目',op:'方式',value:'数值',direction:'顺序',asc:'从低到高',desc:'从高到低',
 kind:'分类方式',industry:'行业',concept:'概念',min_roe:'最低净资产收益率',weights:'各项权重',
 technical:'技术走势',flow:'资金流动',week:'周线',month:'月线',breakout:'突破策略',first_limit:'首次涨停',
 macd:'指数平滑异同移动平均线',result:'计算结果',rank:'排名',roe:'净资产收益率',
 alias:'简称',expression:'计算公式',rank_by:'排名依据',period:'周期',windows:'计算周期',signal:'触发条件',
 strategy:'策略',cost_bps:'交易成本（基点）',hold_days:'持有天数',variables:'计算参数',values:'样本值',other:'对比样本',
 mean:'平均值',sum:'合计',count:'数量',median:'中位数',min:'最低值',max:'最高值',std:'标准差',first:'首项',last:'末项',
 how:'匹配方式',left:'保留全部原始记录',inner:'只看匹配记录',anti:'只看未匹配记录',in:'属于',not_in:'不属于',
 is_null:'为空',not_null:'有记录',contains:'包含',errors:'错误',warnings:'提示',missing:'缺失项',sources:'数据来源',
 source:'来源',offline:'仅查本地',stock_zt_pool_em:'涨停股票',stock_zt_pool_zbgc_em:'炸板股票',stock_yjbb_em:'财务报表'};
function readable(value,parameter=false){
 return String(value??'').replace(/\b[a-zA-Z][\w]*(?:-[a-zA-Z][\w]*)*\b/g,word=>{
  const key=word.toLowerCase();
  if(!parameter&&['in','left','open','close','high','low','first','last','up','name','day','start','end','how','other','value','source','mean','sum','min','max','count','inner','contains'].includes(key))return word;
  return Object.hasOwn(readerTerms,key)?readerTerms[key]:word;
 }).replace(/(主力资金|个股日线|收盘行情|行业汇总|概念板块|公司公告|财务报表|业绩预告)\s+\1/g,'$1');
}
function displayParams(value){
 if(Array.isArray(value))return value.map(displayParams).join('、');
 if(value&&typeof value==='object')return Object.entries(value).map(([k,v])=>{
  const label=Object.hasOwn(readerTerms,k)?readerTerms[k]:'自定义项';
  const body=k==='period'&&v==='day'?'日线':displayParams(v);
  return label+'：'+(typeof v==='object'&&v&&!Array.isArray(v)?'（'+body+'）':body);
 }).join('　');
 if(typeof value==='boolean')return value?'是':'否';
 return readable(value,true);
}
