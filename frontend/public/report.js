'use strict';
function inline(raw){
 return raw.split(/(\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>"'\]）。，；)]+)/g).map(s=>{
  const m=s.match(/^\[(.+)\]\((https?:\/\/.+)\)$/);
  if(m||/^https?:\/\//.test(s))return '<a target="_blank" rel="noopener noreferrer" href="'+esc(m?m[2]:s)+'">'+esc(m?m[1]:s)+'</a>';
  return esc(s).replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/\x60([^\x60]+)\x60/g,'<code>$1</code>');
 }).join('');
}
function rich(text){
 const lines=text.trim().split(/\r?\n/),out=[];
 const cells=s=>s.trim().replace(/^\||\|$/g,'').split('|').map(x=>x.trim());
 for(let i=0;i<lines.length;i++){
  const s=lines[i].trim();
  if(!s||/^---+$/.test(s))continue;
  if(s.includes('|')&&/^\|?\s*:?-{3}/.test(lines[i+1]||'')){
   const rows=[];i++;
   while(i+1<lines.length&&lines[i+1].includes('|'))rows.push(cells(lines[++i]).map(inline));
   out.push(table(cells(s).map(x=>x.replaceAll('**','')),rows));continue;
  }
  const h=s.match(/^#{1,6}\s*(.*)/);
  out.push(h?'<h3>'+inline(h[1])+'</h3>':'<p>'+inline(s.replace(/^[-*]\s+/,'• '))+'</p>');
 }
 return out.join('');
}
function bars(d){
 const max=Math.max(1,...d.series.flatMap(s=>[s.sealed,s.broken]));
 const maxPct=Math.max(.01,...d.sectors.map(s=>Math.abs(s.mean||0)));
 return '<div class="plots"><figure><figcaption>封板与炸板（家）<small><b>●</b> 收盘涨停　<i>●</i> 炸板</small></figcaption><div class="bars">'+d.series.map(s=>
  '<div><div class="pair">'+[s.sealed,s.broken].map((n,i)=>'<div title="'+esc(s.day)+' · '+(i?'炸板':'收盘涨停')+' '+(n==null?'暂无数据':esc(n)+' 家')+'" style="height:'+100*(n||0)/max+'%"><span>'+esc(n)+'</span></div>').join('')+'</div><small>'+esc(s.day.slice(5))+'</small></div>'
 ).join('')+'</div><small class="barNote">炸板指盘中触及涨停、收盘未封住的股票。按家数统计，每只股票每天只计一次。</small></figure><figure><figcaption>行业涨幅前五 <small>成分 ≥ 5 家</small></figcaption>'+
 d.sectors.map(s=>'<div class="sector"><span>'+esc(s.sector)+'</span><div><i style="width:'+100*Math.abs(s.mean||0)/maxPct+'%" class="'+color(s.mean)+'"></i></div>'+move(s.mean)+'</div>').join('')+'</figure></div>';
}
function groupCard(g){
 const metric=r=>g.title==='空间龙头'?r.height+' 连板':g.title==='换手人气'?'换手 '+fmt(r.turnover)+'%':g.title==='短线趋势'?'区间 +'+fmt(r.change)+'%':'ROE '+fmt(r.roe)+'%';
 return '<section><h4>'+esc(g.title)+'</h4>'+g.rows.map(r=>'<div class="pick"><span>'+esc(r.name)+' <small>'+esc(r.code)+'</small></span><b>'+esc(metric(r))+'</b></div>').join('')+
 (!g.rows.length?'<p>无符合条件的样本</p>':'')+'<small>'+esc(g.rule)+'</small></section>';
}
function reportParts(turn){
 const d=turn.report;
 const text=turn.answer.trim().replace(/^#{1,6}\s*(核心结论|结论|研究结论)\s*[:：]?\s*/,'');
 const split=text.search(/\n\s*#|\n\s*\n/);
 const end=split>0?split:text.includes('\n')?text.indexOf('\n'):text.length;
 const intro=text.slice(0,end).replace(/^(\*\*)?(?:核心结论|研究结论|结论)[:：]\s*/,'$1');
 const ranks=new Map();
 for(const g of d.groups)g.rows.forEach((r,i)=>{
  if(!ranks.has(r.code))ranks.set(r.code,{name:r.name,items:[]});
  ranks.get(r.code).items.push(g.title+'第'+(i+1));
 });
 const matches=[...ranks.values()].filter(r=>r.items.length>1);
 const fact=matches.map(r=>r.name+'（'+r.items.join('、')+'）').join('，');
 const conflict=fact&&/互不重叠|没有重叠|毫无交集|无任何交集/.test(intro);
 const conclusion=conflict?'当日上涨 '+d.up+' 家、下跌 '+d.down+' 家。跨榜样本仍需结合板块联动、资金和公告核实，暂列观察。':intro;
 return [conclusion+(fact?'\n跨榜观察：'+fact+'。':''),text.slice(end)];
}
function reportView(turn){
 const d=turn.report;
 const [intro,analysis]=reportParts(turn);
 return '<article class="report"><div class="reportHead"><strong>龙头研究报告</strong><small>'+esc(d.day)+' · 收盘</small><button data-print aria-label="打印报告">'+icon('print')+'</button></div>'+
 '<div class="conclusion"><h4>核心结论</h4>'+rich(intro)+'</div>'+
 '<h3>分类观察 <small>全市场样本 · 待风控复核</small></h3><div class="groups">'+d.groups.map(groupCard).join('')+'</div>'+
 '<h3>市场证据</h3><div class="breadth"><span class="up">上涨 '+esc(d.up)+'</span><div class="meter"><i style="background:#df5761;width:'+100*d.up/d.total+'%"></i><i style="background:#0e9b80;width:'+100*d.down/d.total+'%"></i></div><span class="down">下跌 '+esc(d.down)+'</span></div>'+
 bars(d)+'<small>'+esc(d.scope)+' '+esc(d.warnings.join(' · '))+'</small>'+
 rich(analysis)+'<details><summary>查看图表数据与口径</summary>'+table(['交易日','收盘涨停（家）','炸板（家）','最高连板（板）'],d.series.map(s=>[s.day,s.sealed,s.broken,s.height].map(esc)))+
 '<p>数据来自 V3 行情库的东方财富收盘日表、涨停池、炸板池及财报。横线表示数据缺失。</p></details></article>';
}
