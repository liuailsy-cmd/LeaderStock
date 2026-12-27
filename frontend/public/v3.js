'use strict';
const $ = id => document.getElementById(id);
const esc = x => String(x ?? '—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = x => x == null?'—':Number(x).toFixed(2);
const pct = x => x == null?'—':fmt(x*100)+'%';
const color = x => x>0?'up':x<0?'down':'';
const move = x => x==null?'—':'<b class="'+color(x)+'">'+(x>0?'+':'')+fmt(x)+'%</b>';
const pre = x => '<pre>'+esc(JSON.stringify(x,null,2))+'</pre>';
const actions = {get_realtime_quotes:'实时与收盘行情',get_history_kline:'历史 K 线',get_sector_stocks:'板块与成分股',
 calculate_ta_indicators:'技术指标',get_financial_metrics:'财务指标',get_money_flow:'资金流向',
 track_market_hotspots:'热点与政策',search_metaso:'秘塔网页搜索',analyze_limit_up:'涨停分析',multi_factor_screening:'多因子筛选',
 run_backtest:'历史回测',risk_filter:'风险过滤',trade_review:'交易复盘'};
const fields = {day:'日期',open:'开盘',close:'收盘',high:'最高',low:'最低',volume:'成交量',name:'名称',code:'代码',
 price:'最新价',pct:'涨跌幅%',turnover:'换手率%',roe:'ROE%',growth:'净利增长%',revenue:'营收',published:'公告时间',
 score:'评分',sector:'行业',ma5:'MA5',ma10:'MA10',ma20:'MA20',ma60:'MA60',count:'家数',mean_pct:'平均涨幅%'};
let dashboard,tab='ranking';
const base = () => ({offline:!$('online').checked,day:$('day').value||null});
let profile='0';
const profileHeaders=()=>({'Content-Type':'application/json','X-Profile':profile});
const weights = () => Object.fromEntries(['technical','financial','flow'].map((k,i)=>[k,Number($('weights').querySelectorAll('input')[i].value)]));
async function api(action,params={}) {
 const response=await fetch(action?'/api/v3/run':'/api/v3/status',action?{method:'POST',headers:profileHeaders(),body:JSON.stringify({action,...base(),...params})}:{});
 const data=await response.json();
 if(!response.ok) throw Error(typeof data.detail==='string'?data.detail:'请检查日期、代码、数量和价格');
 return data;
}
function table(headers,rows) {
 if(!rows.length)return '<p style="padding:16px">当前范围无可用记录</p>';
 return '<div class="scroll"><table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function indexCard({name,bars,code}) {
 const lines=bars.map(x=>x.close),last=lines.at(-1),previous=lines.at(-2);
 const change=previous?(last/previous-1)*100:null;
 const lo=Math.min(...lines),span=Math.max(...lines)-lo||1;
 const points=lines.map((x,i)=>[i*100/Math.max(1,lines.length-1),38-35*(x-lo)/span].join(',')).join(' ');
 return '<article><b>'+esc(name)+'</b><strong>'+fmt(last)+'</strong>'+move(change)+
 '<svg viewBox="0 0 100 46" class="'+color(change)+'" aria-label="区间收盘走势"><defs><linearGradient id="'+code+'" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".18"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs><polygon points="0,46 '+points+' 100,46" fill="url(#'+code+')"/><polyline points="'+points+'" stroke="currentColor" stroke-width="2" fill="none"/></svg></article>';
}
function render() {
 const d=dashboard.data,b=d.board||{},r=d.ranking;
 const stock=(code,name)=>'<button class="link" data-code="'+esc(code)+'">'+esc(name)+'<small>'+esc(code)+'</small></button>';
 for(const el of document.querySelectorAll('[data-tab]'))el.classList.toggle('active',el.dataset.tab===tab);
 $('config').hidden=tab!=='ranking';
 if(tab!=='ranking')$('weights').hidden=true;
 if(tab==='ranking'){
  $('summary').textContent=r?'覆盖 '+r.eligible+' / '+r.universe+' 家 · 技术 / 财务 / 资金权重 '+[r.weights.technical,r.weights.financial,r.weights.flow].join(' / ')+(r.warning?' · 资金缺失，已重新加权':'')+' · 待风控复核':'缺少筛选数据';
  $('list').innerHTML=table(['证券','行业','收盘价','涨跌幅','ROE','综合分'],(r?.rows||[]).map(x=>[stock(x.code,x.name),esc(x.sector),fmt(x.price),move(x.pct),x.roe==null?'—':fmt(x.roe)+'%','<span class="score">'+fmt(x.score)+'</span>']));
 } else if(tab==='board'){
  $('summary').textContent='按连板高度、换手率降序排列';
  $('list').innerHTML=table(['证券','行业','连板','涨跌幅','换手率','炸板次数'],(b.leaders||[]).map(x=>[stock(x.代码,x.名称),esc(x.所属行业),esc(x.连板数),move(x.涨跌幅),fmt(x.换手率)+'%',esc(x.炸板次数)]));
 } else {
  $('summary').textContent='按行业成分股平均涨幅排序，点击行业查看成分';
  $('list').innerHTML=table(['行业','成分数量','平均涨跌幅'],(d.sectors?.rows||[]).map(x=>['<button class="link" data-sector="'+esc(x.sector)+'">'+esc(x.sector)+'</button>',x.count,move(x.mean_pct)]));
 }
}
async function refresh(){
 if($('refresh').disabled)return;
 $('refresh').disabled=true;$('notice').textContent='正在读取行情与计算排名…';
 try{
  dashboard=await api('dashboard',{weights:weights()});
  dashboard.offline=base().offline;
  const d=dashboard.data,b=d.board||{};
  $('day').value=d.day;
  $('dateText').textContent=d.day+' 收盘 · 沪深北 '+d.total+' 家 · 指数近五日走势';
  $('indices').innerHTML=d.indices.map(indexCard).join('');
  $('mood').innerHTML='<div class="meter"><i style="background:#dc5261;width:'+100*d.up/d.total+'%"></i><i style="background:#16a184;width:'+100*d.down/d.total+'%"></i></div><div class="row"><b class="up">涨 '+d.up+'</b><small>平 '+d.flat+'</small><b class="down">跌 '+d.down+'</b></div><div class="stats">'+
   [['涨停家数',b.sealed],['炸板家数',b.broken],['最高连板',b.height?b.height+' 板':null],['封板率',pct(b.seal_rate)]].map(([k,v])=>'<div><small>'+k+'</small><strong>'+esc(v)+'</strong></div>').join('')+'</div>';
  $('notice').textContent=[...d.warnings,...(b.errors||[])].join(' · ');
  render();
 }catch(e){$('notice').textContent=e.message;if(dashboard)$('day').value=dashboard.data.day}
 finally{$('refresh').disabled=false}
}
$('refresh').onclick=refresh;
$('config').onclick=()=>$('weights').hidden=!$('weights').hidden;
$('weights').onsubmit=e=>{e.preventDefault();refresh()};
document.querySelectorAll('[data-tab]').forEach(el=>el.onclick=()=>{tab=el.dataset.tab;if(dashboard)render()});
$('action').innerHTML=Object.entries(actions).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('');
function configure(){
 const a=$('action').value;
 const history=['get_history_kline','calculate_ta_indicators','run_backtest'].includes(a);
 $('fromLabel').hidden=!history;$('periodLabel').hidden=!history||a==='run_backtest';
 $('sectorLabel').hidden=a!=='get_sector_stocks';$('strategyLabel').hidden=a!=='run_backtest';
 $('tradeLabel').hidden=a!=='trade_review';
 $('searchLabel').hidden=a!=='search_metaso';
 $('codeLabel').hidden=['get_sector_stocks','track_market_hotspots','analyze_limit_up','search_metaso'].includes(a);
 if(a==='search_metaso'){
  $('context').textContent=($('search').checked?'允许秘塔联网搜索':'只查秘塔缓存')+' · '+$('day').value;
  $('result').replaceChildren();return;
 }
 $('context').textContent=($('online').checked?'允许联网补数':'仅本地缓存')+' · '+(a==='track_market_hotspots'||(a==='get_realtime_quotes'&&$('online').checked)?'最新可用数据':$('day').value)+' · '+a;
 $('result').replaceChildren();
}
function openTool(a='get_realtime_quotes',code='',sector=''){
 $('drawerTitle').textContent='V3 工具箱';$('query').hidden=false;$('codes').value=code;
 $('action').value=a;$('sector').value=sector;$('kind').value='industry';configure();$('drawer').showModal();
}
$('tools').onclick=()=>openTool();$('action').onchange=configure;
$('close').onclick=()=>$('drawer').close();
$('sources').onclick=()=>{if(!dashboard)return;$('drawerTitle').textContent='数据来源与缓存';$('query').hidden=true;$('result').innerHTML=pre(dashboard.sources);$('drawer').showModal()};
$('list').onclick=e=>{
 const btn=e.target.closest('button');if(!btn)return;
 if(btn.dataset.code)openTool('get_financial_metrics',btn.dataset.code);
 else openTool('get_sector_stocks','',btn.dataset.sector);
 $('query').requestSubmit();
};
$('query').onsubmit=async e=>{
 e.preventDefault();
 const a=$('action').value,btn=e.target.querySelector('button');
 const p={codes:$('codeLabel').hidden?[]:$('codes').value.split(/[\s,，]+/).filter(Boolean)};
 if(!$('fromLabel').hidden)p.start=$('from').value||null;
 if(!$('periodLabel').hidden)p.period=$('period').value;
 if(a==='run_backtest')Object.assign(p,{strategy:$('strategy').value,cost_bps:+$('cost').value});
 if(a==='get_sector_stocks')Object.assign(p,{sector:$('sector').value||null,kind:$('kind').value});
 if(a==='multi_factor_screening')p.weights=weights();
 if(a==='search_metaso')Object.assign(p,{query:$('keywords').value,search:$('search').checked});
 if(a==='trade_review')p.trades=[{code:p.codes[0],buy_day:$('buyDay').value,sell_day:$('sellDay').value,buy:+$('buy').value,sell:+$('sell').value,qty:+$('qty').value,fees:+$('fees').value}];
 btn.disabled=true;$('result').textContent='正在执行…';
 try{
  const {data,sources}=await api(a,p);
  if(a!==$('action').value||$('query').hidden)return;
  const rows=data.rows||data.leaders||data[p.codes[0]];
  const keys=Array.isArray(rows)&&rows.length?Object.keys(rows[0]):[];
  let grid=keys.length?table(keys.map(k=>fields[k]||k),rows.map(x=>keys.map(k=>esc(typeof x[k]==='number'&&!Number.isInteger(x[k])?fmt(x[k]):x[k])))):'';
  if(a==='run_backtest'){
   grid=table(['标的','样本','胜率','盈亏比','最大回撤','累计收益'],Object.entries(data).map(([code,r])=>
    [esc(code),r.sample,pct(r.win_rate),fmt(r.payoff),pct(r.max_drawdown),pct(r.total_return)]))+
    '<p>'+esc(Object.values(data)[0]?.assumptions)+'</p>';
  }
  if(a==='risk_filter')grid=table(['代码','风控结果','命中项'],Object.entries(data.results).map(([code,r])=>
   [esc(code),({pass:'通过',veto:'否决',unknown:'待核实'})[r.status],esc(r.flags.join('、')||'—')]));
  if(a==='trade_review')grid=table(['代码','盈亏（元）','净收益','市场','相对收益','执行与费用'],data.results.map(r=>
   [esc(r.code),fmt(r.pnl),pct(r.net),pct(r.market),pct(r.relative),pct(r.execution_and_fees)]));
  if(data.warning)grid='<p>'+esc(data.warning)+'</p>'+grid;
  if(a==='search_metaso')grid=data.documents.map(doc=>
   '<p><a href="'+esc(doc.url)+'" target="_blank" rel="noopener noreferrer">'+esc(doc.title)+' ↗</a><br><small>'+esc(doc.source)+' · '+esc(doc.published)+'</small></p><p>'+esc(doc.summary)+'</p>'
  ).join('')||'<p>没有符合日期要求的网页。</p>';
  if(data.errors?.length)grid='<p>'+esc(data.errors.join(' · '))+'</p>'+grid;
  $('result').innerHTML=(sources.some(s=>s.expired)?'<p>含已过期缓存，请核实日期。</p>':'')+grid+
    (grid?'<details><summary>完整结果</summary>'+pre(data)+'</details>':pre(data))+'<details><summary>数据来源</summary>'+pre(sources)+'</details>';
 }catch(err){$('result').textContent=err.message}finally{btn.disabled=false}
};
