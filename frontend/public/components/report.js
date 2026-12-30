'use strict';
function inline(raw,translate=true,sources=[]){
 return raw.split(/(\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>"'\]）。，；)]+)/g).map(s=>{
  const m=s.match(/^\[(.+)\]\((https?:\/\/.+)\)$/);
  if(m||/^https?:\/\//.test(s)){
   const url=m?m[2]:s;
   const ref=sources.find(item=>item.url&&item.url===webAddress(url)?.href);
   const link='<a target="_blank" rel="noopener noreferrer" href="'+esc(url)+'">'+esc(m?m[1]:url)+'</a>';
   return ref?((m&&/^\d+$/.test(m[1]))?'':link)+citation(ref):link;
  }
  return esc(translate?readable(s):s).replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/\x60([^\x60]+)\x60/g,'<code>$1</code>')
   .replace(/<code>.*?<\/code>|\[(\d+)\]/g,(raw,id)=>{
    const source=id&&sources.find(item=>item.id===Number(id));
    return source?citation(source):raw;
   });
 }).join('');
}
function rich(text,breadth=null,translate=true,sources=[]){
 const format=value=>inline(value,translate,sources);
 let plots=0,section=false;
 const strip=value=>value.replaceAll('**','').replaceAll('`','');
 const clean=value=>translate?readable(strip(value)):strip(value);
 const lines=text.trim().split(/\r?\n/),out=[];
 const cells=s=>s.trim().replace(/^\||\|$/g,'').split('|').map(x=>x.trim());
 for(let i=0;i<lines.length;i++){
  const s=lines[i].trim();
  if(!s)continue;
  if(s.startsWith('```')){
   const block=[];
   while(++i<lines.length&&!lines[i].trim().startsWith('```'))block.push(lines[i]);
   out.push('<pre><code>'+esc(block.join('\n'))+'</code></pre>');continue;
  }
  if(/^---+$/.test(s)){out.push('<hr>');continue}
  if(s.startsWith('>')){out.push('<blockquote>'+format(s.slice(1).trim())+'</blockquote>');continue}
  if(s.includes('|')&&/^\|?\s*:?-{3}/.test(lines[i+1]||'')){
   const rows=[];i++;
   while(i+1<lines.length&&lines[i+1].includes('|'))rows.push(cells(lines[++i]));
   const headers=cells(s).map(clean);
   if(translate&&plots<2){
    const chart=comparisonPlot(headers,rows.map(row=>row.map(clean)));
    if(chart){out.push(chart);plots++}
   }
   out.push(table(headers,rows.map(row=>row.map(format))));continue;
  }
  const h=s.match(/^(#{1,6})\s+(.+)/);
  const part=h&&translate&&strip(h[2]).match(/^(?:[一二三四1-4][、.．]\s*)?(结论|分析|数据完整性|风险)\s*$/);
  if(part){
   if(section)out.push('</section>');
   section=true;
   const style={结论:'conclusion',分析:'analysis',数据完整性:'coverage',风险:'risk'}[part[1]];
   out.push('<section class="reportPart '+style+'"><h2>'+part[1]+'</h2>');
   if(style==='analysis'&&breadth){out.push(breadthPlot(breadth));breadth=null}
   continue;
  }
  const tag=h?'h'+h[1].length:'p';
  out.push('<'+tag+'>'+format(h?h[2]:s.replace(/^[-*]\s+/,'• '))+'</'+tag+'>');
 }
 if(section)out.push('</section>');
 if(breadth)out.unshift(breadthPlot(breadth));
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
function answerView(turn){
 const d=turn.report;
 const archive=Array.isArray(d?.groups)&&Array.isArray(d.series)&&Array.isArray(d.sectors)?
  '<details class="report"><summary>历史报告附图 · '+esc(d.day)+'</summary>'+
  '<div class="groups">'+d.groups.map(groupCard).join('')+'</div>'+bars(d)+
  '<small>'+esc(d.scope)+' '+esc((d.warnings||[]).join(' · '))+'</small></details>':'';
 const sources=sourceList(turn);
 return sourceShelf(sources)+'<div class="plain">'+rich(turn.answer,null,true,sources)+'</div>'+archive+
  '<button data-print aria-label="打印回答">'+icon('print')+' 打印</button>';
}
