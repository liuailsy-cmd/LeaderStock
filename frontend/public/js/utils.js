'use strict';
const $ = id => document.getElementById(id);
const esc = x => String(x ?? '—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = x => x == null?'—':Number(x).toFixed(2);
const pct = x => x == null?'—':fmt(x*100)+'%';
const color = x => x>0?'up':x<0?'down':'';
const move = x => x==null?'—':'<b class="'+color(x)+'">'+(x>0?'+':'')+fmt(x)+'%</b>';
const pre = x => '<pre>'+esc(JSON.stringify(x,null,2))+'</pre>';
