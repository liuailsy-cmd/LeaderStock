'use strict';
function webAddress(value){
 try{
  const link=new URL(value);
  if(!/^https?:$/.test(link.protocol)||link.username||link.password)return null;
  return link;
 }catch{return null}
}
function previewAllowed(link){
 return link?.protocol==='https:'&&/^[a-z0-9.-]+\.[a-z]{2,}$/.test(link.hostname)&&
  !/\.(local|localhost|internal|lan)$/.test(link.hostname)&&!link.port;
}
function sourceList(turn){
 const all=turn.sources||turn.activity?.calls?.flatMap(c=>c.references||[])||[];
 const index=new Map();
 for(const item of all){
  if(!Number.isSafeInteger(item.id)||item.id<1||index.has(item.id))continue;
  const url=webAddress(item.url);
  if(!url&&!item.dataset)continue;
  index.set(item.id,{id:item.id,title:url?item.title:readable(item.dataset),
   turnId:item.turnId,daily:item.daily===true,url:url?.href,date:item.date,summary:item.summary||'暂无摘要'});
 }
 return [...index.values()].sort((a,b)=>a.id-b.id);
}
function evidenceLabel(key){
 const labels={day:'日期',n:'数量',rows:'记录数',codes:'股票代码',down:'下跌家数',mean:'平均值',median:'中位数',
  min:'最小值',max:'最大值',source:'来源',title:'标题',published:'发布时间',summary:'摘要',url:'原文链接'};
 return Object.hasOwn(labels,key)?labels[key]:readable(key,true);
}
function evidenceValue(value){
 return value==null?'—':typeof value==='object'?JSON.stringify(value):String(value);
}
function evidencePreview(groups){
 let text='';
 for(const group of groups){
  for(const row of group.rows){
   text+=(text?'\n':'')+Object.entries(row).map(([key,v])=>evidenceLabel(key)+'：'+evidenceValue(v)).join('　');
   if(text.length>=200&&Array.from(text).length>200)return Array.from(text).slice(0,200).join('')+'…';
  }
 }
 return text;
}
function evidenceTable(group,index){
 const keys=[...new Set(group.rows.flatMap(row=>Object.keys(row)))];
 const rows=group.rows.map(row=>'<tr>'+keys.map(k=>'<td>'+esc(evidenceValue(row[k]))+'</td>').join('')+'</tr>').join('');
 const range=group.total>group.rows.length?' · 匹配 '+group.total+' 条，本次返回第 '+(group.offset+1)+'–'+(group.offset+group.rows.length)+' 条':'';
 return '<section><strong>第 '+(index+1)+' 组 · '+group.rows.length+' 条'+esc(range)+'</strong>'+
  (group.params?'<p>'+esc(displayParams(group.params))+'</p>':'')+
  '<div class="evidenceScroll" tabindex="0"><table><thead><tr>'+keys.map(k=>'<th>'+esc(evidenceLabel(k))+'</th>').join('')+
  '</tr></thead><tbody>'+rows+'</tbody></table></div></section>';
}
function citation(s){
 return '<sup><button type="button" class="citation" aria-haspopup="dialog" aria-label="查看来源 '+s.id+' '+esc(s.title)+
  '" data-reference="'+esc(JSON.stringify(s))+'">['+s.id+']</button></sup>';
}
function sourceCard(s){
 const site=webAddress(s.url);
 const badge=previewAllowed(site)?'<img loading="lazy" referrerpolicy="no-referrer" alt="" src="'+esc(site.origin)+'/favicon.ico">':'';
 const content='<span class="siteMark">'+(site?'↗':'▤')+badge+'</span><span><b>['+s.id+'] '+esc(s.title)+'</b><small>'+
  esc(site?site.hostname+(s.date?' · '+s.date:''):'本地数据库')+'</small><span class="excerpt">'+esc(s.summary)+'</span></span>';
 return site?'<a class="sourceCard" target="_blank" rel="noopener noreferrer" href="'+esc(s.url)+'">'+content+'</a>':
  '<button type="button" class="sourceCard" data-reference="'+esc(JSON.stringify(s))+'">'+content+'</button>';
}
function sourceShelf(sources){
 if(!sources.length)return '';
 return '<details class="sourceShelf"><summary>参考来源 · '+sources.length+' 份</summary><div class="sourceGrid">'+sources.map(sourceCard).join('')+'</div></details>';
}
if(typeof document!=='undefined'){
 const dialog=$('sourceInfo');
 const data=$('sourceData');
 let version=0;
 $('sourceClose').onclick=()=>dialog.close();
 dialog.onclose=()=>{version++;data.replaceChildren();dialog.classList.remove('wide')};
 async function loadData(s,site){
  const token=++version;
  data.textContent='正在读取引用数据…';
  dialog.classList.remove('wide');
  try{
   const valid=Number.isSafeInteger(s.turnId)&&s.turnId>0;
   const path=s.daily?'daily/'+s.turnId+'/sources/'+s.id:'sources/'+s.turnId+'/'+s.id;
   const {groups}=valid?await personal(path):{groups:[]};
   if(token!==version||!dialog.open)return;
   if(!groups.length){
    data.textContent=site?'':'这份历史引用没有保存可用明细。';
    return;
   }
   if(site)$('sourceSummary').textContent='检索时保存的网页资料';
   const count=groups.reduce((n,g)=>n+g.rows.length,0);
   data.innerHTML='<small>'+groups.length+' 组资料 · 共返回 '+count+' 条</small><p class="dataSnippet">'+
    esc(evidencePreview(groups))+'</p><details><summary>展开完整数据</summary><div></div></details>';
   const details=data.querySelector('details');
   details.ontoggle=()=>{
    if(token!==version)return;
    dialog.classList.toggle('wide',details.open);
    data.querySelector('.dataSnippet').hidden=details.open;
    details.querySelector('summary').textContent=details.open?'收起完整数据':'展开完整数据';
    if(details.open&&!details.lastElementChild.childElementCount)
     details.lastElementChild.innerHTML=groups.map(evidenceTable).join('');
   };
  }catch{
   if(token===version)data.textContent='暂时无法读取引用数据，请重新打开。';
  }
 }
 document.addEventListener('click',e=>{
  const el=e.target.closest('[data-reference]');
  if(!el)return;
  const s=JSON.parse(el.dataset.reference),site=webAddress(s.url);
  $('sourceHeading').textContent='['+s.id+'] '+s.title;
  $('sourceDomain').textContent=site?[site.hostname,s.date].filter(Boolean).join(' · '):'本地数据库';
  $('sourceSummary').textContent=Array.from(s.summary).slice(0,200).join('');
  $('sourceLink').hidden=!site;
  $('sourceLink').href=site?.href||'';
  $('sourceLink').textContent=site?.href||'';
  dialog.showModal();dialog.scrollTop=0;loadData(s,site);
 });
 document.addEventListener('error',e=>{if(e.target.matches?.('.siteMark img'))e.target.remove()},true);
 // A sandboxed, read-only preview is created only on deliberate hover or keyboard focus.
 const tip=$('sourcePreview');
 let timer,owner;
 function hide(){
  clearTimeout(timer);owner=null;
  if(tip.matches(':popover-open'))tip.hidePopover();
  tip.replaceChildren();
 }
 function preview(e){
  const card=e.target.closest('a.sourceCard');
  if(!card||owner===card||!tip.showPopover)return;
  hide();owner=card;
  timer=setTimeout(()=>{
   if(!card.isConnected)return hide();
   const site=webAddress(card.href);
   const rect=card.getBoundingClientRect();
   tip.style.left=Math.max(8,Math.min(rect.left,innerWidth-362))+'px';
   tip.style.top=rect.bottom+290<innerHeight?rect.bottom+6+'px':Math.max(6,rect.top-285)+'px';
   const caption=document.createElement('strong');
   caption.textContent=site.hostname+' · 网页预览';
   const abstract=document.createElement('p');
   abstract.textContent=card.querySelector('.excerpt').textContent;
   tip.append(caption,abstract);
   if(previewAllowed(site)){
    const frame=document.createElement('iframe');
    frame.setAttribute('sandbox','');frame.referrerPolicy='no-referrer';
    frame.title='来源网页预览';frame.tabIndex=-1;frame.src=site.href;
    tip.append(frame);
   }
   tip.showPopover();
  },450);
 }
 for(const event of ['pointerover','focusin'])document.addEventListener(event,preview);
 for(const event of ['pointerout','focusout'])document.addEventListener(event,e=>{
  if(owner&&owner.contains(e.target)&&!owner.contains(e.relatedTarget))hide();
 });
 document.addEventListener('scroll',hide,true);
 document.addEventListener('keydown',e=>{if(e.key==='Escape')hide()});
}
