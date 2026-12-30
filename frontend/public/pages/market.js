'use strict';
function render() {
 const d=dashboard.data,b=d.board||{},r=d.ranking;
 const stock=(code,name)=>'<button class="link" data-code="'+esc(code)+'">'+esc(name)+'<small>'+esc(code)+'</small></button>';
 for(const el of document.querySelectorAll('[data-tab]'))el.classList.toggle('active',el.dataset.tab===tab);
 $('config').hidden=tab!=='ranking';
 if(tab!=='ranking')$('weights').hidden=true;
 if(tab==='ranking'){
  $('summary').textContent=r?'覆盖 '+r.eligible+' / '+r.universe+' 家 · 技术 / 财务 / 资金权重 '+[r.weights.technical,r.weights.financial,r.weights.flow].join(' / ')+(r.warning?' · '+r.warning:'')+' · 待风控复核':'筛选数据未更新';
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
 const requestedDay=base().day;
 $('refresh').disabled=true;$('notice').textContent='正在读取行情与计算排名…';
 try{
  const response=await api('dashboard',{weights:weights()});
  if(requestedDay!==base().day)return;
  dashboard=response;
  const d=dashboard.data,b=d.board||{};
  $('dateText').textContent=d.day+' 收盘 · 沪深北 '+d.total+' 家 · 指数近五日走势';
  $('indices').innerHTML=d.indices.map(indexCard).join('');
  $('mood').innerHTML='<div class="meter"><i style="background:#dc5261;width:'+100*d.up/d.total+'%"></i><i style="background:#16a184;width:'+100*d.down/d.total+'%"></i></div><div class="row"><b class="up">涨 '+d.up+'</b><small>平 '+d.flat+'</small><b class="down">跌 '+d.down+'</b></div><div class="stats">'+
   [['涨停家数',b.sealed],['炸板家数',b.broken],['最高连板',b.height?b.height+' 板':null],['封板率',pct(b.seal_rate)]].map(([k,v])=>'<div><small>'+k+'</small><strong>'+esc(v)+'</strong></div>').join('')+'</div>';
  $('notice').textContent=[...d.warnings,...(b.errors||[])].join(' · ');
  render();
 }catch(e){$('notice').textContent=e.message;dashboard=null;for(const id of ['dateText','indices','mood','list','summary'])$(id).replaceChildren()}
 finally{$('refresh').disabled=false;if(requestedDay!==base().day&&$('market').open)refresh()}
}
$('refresh').onclick=refresh;
$('config').onclick=()=>$('weights').hidden=!$('weights').hidden;
$('weights').onsubmit=e=>{e.preventDefault();refresh()};
document.querySelectorAll('[data-tab]').forEach(el=>el.onclick=()=>{tab=el.dataset.tab;if(dashboard)render()});

$('close').onclick=()=>$('drawer').close();
$('sources').onclick=()=>{
 if(!dashboard)return;
 $('drawerTitle').textContent='数据来源与缓存';
 $('result').innerHTML=pre(dashboard.sources);
 $('drawer').showModal();
};
$('list').onclick=async e=>{
 const btn=e.target.closest('button');
 if(!btn||!dashboard)return;
 const {code,sector}=btn.dataset;
 const day=dashboard.data.day;
 $('drawerTitle').textContent=code?code+' · 财报指标':sector+' · 行业成分';
 $('result').textContent='读取中…';
 $('drawer').showModal();
 try{
  const {data}=await api(code?'get_financial_metrics':'get_sector_stocks',code?{codes:[code],day}:{sector,day,limit:100});
  $('result').innerHTML=code?table(['代码','公告日','ROE (%)','利润增长 (%)','营收'],data.rows.map(r=>
   [esc(r.code),esc(r.published),fmt(r.roe),fmt(r.growth),fmt(r.revenue)])):
   table(['代码','名称','收盘价','涨跌幅'],data.rows.map(r=>[esc(r.code),esc(r.name),fmt(r.price),move(r.pct)]));
 }catch(err){$('result').textContent=err.message}
};
