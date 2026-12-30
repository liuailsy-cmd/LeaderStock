'use strict';
const actions = {get_realtime_quotes:'收盘行情',get_history_kline:'历史 K 线',get_sector_stocks:'板块与成分股',
 calculate_ta_indicators:'技术指标',get_financial_metrics:'财务指标',get_money_flow:'资金流向',
 track_market_hotspots:'热点与政策',search_metaso:'秘塔搜索',analyze_limit_up:'涨停分析',multi_factor_screening:'多因子筛选',
 run_backtest:'历史回测',risk_filter:'风险过滤'};
let dashboard,tab='ranking';
const beijingDate = new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai',dateStyle:'short'});
const today = () => beijingDate.format(new Date());
let followToday = true;
function selectDay(day){
 const current=today();
 followToday=!day||day===current;
 $('day').value=day||current;
 dashboard=null;
}
function syncDay(){
 if(!followToday||$('day').value===today())return;
 selectDay();
 if($('market').open)refresh();

}
selectDay();
$('day').addEventListener('change',()=>selectDay($('day').value));
window.addEventListener('focus',syncDay);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncDay()});
function scheduleMidnight(){
 const now=Date.now();
 const untilMidnight=86400000-(now+8*3600000)%86400000;
 setTimeout(()=>{syncDay();scheduleMidnight()},untilMidnight+50);
}
scheduleMidnight();
const base = () => ({day:$('day').value||today()});

const weights = () => Object.fromEntries([...new FormData($('weights'))].map(([k,v])=>[k,Number(v)]));
