'use strict';
function indexCard({name,bars,code}) {
 const lines=bars.map(x=>x.close),last=lines.at(-1),previous=lines.at(-2);
 const change=previous?(last/previous-1)*100:null;
 const lo=Math.min(...lines),span=Math.max(...lines)-lo||1;
 const points=lines.map((x,i)=>[i*100/Math.max(1,lines.length-1),38-35*(x-lo)/span].join(',')).join(' ');
 return '<article><b>'+esc(name)+'</b><strong>'+fmt(last)+'</strong>'+move(change)+
 '<svg viewBox="0 0 100 46" class="'+color(change)+'" aria-label="区间收盘走势"><defs><linearGradient id="'+code+'" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".18"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs><polygon points="0,46 '+points+' 100,46" fill="url(#'+code+')"/><polyline points="'+points+'" stroke="currentColor" stroke-width="2" fill="none"/></svg></article>';
}
