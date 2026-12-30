'use strict';
const duration=ms=>ms<1000?Math.round(ms)+' 毫秒':(ms/1000).toFixed(1)+' 秒';
const processMode=()=>$('processMode').value;
const pageSteps=32;
function activityHeader(t){
 const a=t.activity,sources=sourceList(t),failed=a.calls.filter(c=>c.failed).length;
 const count=sources.length?sources.length+' 份来源':a.calls.length+' 次查询或计算';
 const pending=a.calls.find(c=>c.ms==null);
 const done=t.answer||t.writing;
 const label=t.error?'分析中断':done?'已完成分析 · '+count:pending?'正在'+(activityNames[pending.name]||'查询资料'):
  a.stage==='请求模型分析'||a.stage==='连接 Agent'?'正在理解问题':a.stage==='汇总查询结果'?'正在核对资料':a.stage;
 return '<span class="processMark" aria-hidden="true">'+(t.error?'!':done?'✓':'')+'</span><strong>'+esc(label)+'</strong>'+
  (failed?'<small>'+failed+' 项未获取</small>':'')+'<time>'+duration(a.elapsed||0)+'</time>';
}
function activityBody(t,limit=pageSteps){
 const a=t.activity,closed=t.answer||t.writing||t.error;
 const calls=new Map(a.calls.map(c=>[c.id,c]));
 const ended=new Map(a.steps.filter(s=>s.phase==='thought').map(s=>[s.number,s.ms]));
 const steps=a.steps.filter(s=>s.phase!=='thought'&&s.title!=='请求模型分析');
 const more=steps.length>limit?'<li><button class="olderSteps">查看更早的 '+(steps.length-limit)+' 个步骤</button></li>':'';
 const milestones={'分析研究问题':'确定研究目标和范围','核对工具结果':'核对已取得的资料','整理回答':'整理结论与依据','SDK 启动失败，切换 CLI':'会话服务暂不可用，已切换备用方式'};
 return more+steps.slice(-limit).map(s=>{
  if(s.phase==='thinking'){
   const ms=ended.get(s.number),running=ms==null&&!closed&&s===a.steps.at(-1);
   return '<li class="milestone '+(running?'waiting':'')+'"><span>第 '+esc(s.number)+' 轮分析</span><time'+(running?' data-thinking':'')+'>'+
    (ms!=null?duration(ms):running?'进行中':'已结束')+'</time></li>';
  }
  if(s.title)return '<li class="milestone"><span>'+esc(milestones[s.title]||s.title)+'</span><time>'+duration(s.elapsed||0)+'</time></li>';
  const c=calls.get(s.id);
  if(!c)return '';
  const failed=c.failed||(closed&&c.ms==null),live=c.ms==null&&!failed;
  const status=failed?'未取得资料':live?'获取中':'完成';
  const name=Object.hasOwn(activityNames,c.name)?activityNames[c.name]:'查询资料';
  const params=displayParams(c.params||{});
  const sources=sourceList({sources:c.references||[]});
  return '<li data-step="'+esc(c.id)+'" class="call '+(failed?'warn':live?'waiting':'ok')+'"><div class="callTitle"><b>'+esc(name)+'</b>'+
    '<span><i aria-hidden="true">'+(failed?'⚠':live?'':'✓')+'</i> '+status+(c.ms!=null?' · '+duration(c.ms):'')+'</span></div>'+
    '<div class="purpose">'+esc(readable(c.purpose))+'</div>'+
    (failed?'<div class="caution">这次未取得可用资料，不能作为判断依据。</div>':c.note?'<div class="outcome">'+esc(readable(c.note))+'</div>':'')+
    (params?'<details class="criteria"><summary>查询条件</summary>'+esc(params)+'</details>':'')+
    (sources.length?'<div class="sourceGrid">'+sources.map(sourceCard).join('')+'</div>':'')+'</li>';
 }).join('');
}
function activityView(t){
 if(!t.activity)return '';
 const pending=!t.answer&&!t.error;
 const expanded=processMode()==='open'||(processMode()==='auto'&&pending);
 return '<section '+(processMode()==='hide'?'hidden ':'')+'aria-label="思考过程" class="activity '+(pending?'live':t.error?'interrupted':'')+'">'+
  '<button type="button" class="processToggle" aria-expanded="'+expanded+'"><span class="processSummary">'+activityHeader(t)+'</span>'+
  '<span class="processAction">'+(expanded?'收起思考过程':'查看思考过程')+'</span></button>'+
  '<div class="stepPanel" '+(expanded?'':'inert')+'><div><ol tabindex="0" aria-label="研究步骤和资料" data-limit="'+pageSteps+'">'+
  (expanded?activityBody(t):'')+'</ol></div></div></section>';
}
function updateSteps(box,t){
 const list=box.querySelector('ol');
 const follow=list.scrollHeight-list.scrollTop-list.clientHeight<40;
 const open=[...list.querySelectorAll('details[open]')].map(el=>el.parentElement.dataset.step);
 list.innerHTML=activityBody(t,Number(list.dataset.limit));
 for(const el of list.querySelectorAll('details'))el.open=open.includes(el.parentElement.dataset.step);
 if(follow)list.scrollTop=list.scrollHeight;
}
function setExpanded(box,t,open){
 const toggle=box.querySelector('.processToggle');
 toggle.setAttribute('aria-expanded',String(open));
 box.querySelector('.processAction').textContent=open?'收起思考过程':'查看思考过程';
 box.querySelector('.stepPanel').inert=!open;
 if(open)updateSteps(box,t);
}
function refreshActivity(box,t){
 box.querySelector('.processSummary').innerHTML=activityHeader(t);
 if(box.querySelector('.processToggle').getAttribute('aria-expanded')==='true')updateSteps(box,t);
}
if(typeof document!=='undefined'){
 const setting=$('processMode');
 try{
  const value=localStorage.getItem('leaderstock.processMode');
  if(['auto','open','hide'].includes(value))setting.value=value;
 }catch{}
 const owner=box=>active.turns[Number(box.closest('.exchange').dataset.turn)];
 setting.onchange=()=>{
  try{localStorage.setItem('leaderstock.processMode',setting.value)}catch{}
  for(const box of $('messages').querySelectorAll('.activity')){
   box.hidden=setting.value==='hide';
   setExpanded(box,owner(box),setting.value==='open'||(setting.value==='auto'&&box.classList.contains('live')));
  }
 };
 $('messages').addEventListener('click',e=>{
  const toggle=e.target.closest('.processToggle'),more=e.target.closest('.olderSteps');
  if(!toggle&&!more)return;
  const box=e.target.closest('.activity'),t=owner(box);
  if(toggle)setExpanded(box,t,toggle.getAttribute('aria-expanded')!=='true');
  else{
   const list=box.querySelector('ol');
   list.dataset.limit=Number(list.dataset.limit)+pageSteps;
   updateSteps(box,t);list.scrollTop=0;
  }
 });
}
async function runWithActivity(t,params){
 const box=$('messages').lastElementChild.querySelector('.activity');
 const head=box.querySelector('.processSummary'),writer=reportWriter(t,box);
 const a=t.activity;
 const started=performance.now();
 const timer=setInterval(()=>{
  if(t.writing)return;
  const elapsed=performance.now()-started;
  head.querySelector('time').textContent=duration(elapsed);
  const clock=box.querySelector('[data-thinking]');
  if(clock)clock.textContent=duration(Math.max(0,elapsed-a.steps.at(-1).elapsed));
 },500);
 try{
  const res=await leaderHttp.post('run',{action:'pi',stream:true,...params});
  if(!res.ok){
   const error=await res.json();
   throw Error(typeof error.detail==='string'?error.detail:'请求失败，请检查输入和研究日期');
  }
  const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer='',result;
  while(true){
   const {value,done}=await reader.read();
   if(done)break;
   buffer+=value;
   const lines=buffer.split('\n');buffer=lines.pop();
   for(const line of lines){
    if(!line.trim())continue;
    const event=JSON.parse(line);
    if(event.type==='delta'){a.elapsed=event.elapsed??(performance.now()-started);writer.push(event.text);continue}
    if(event.type==='reset_text'){writer.reset();continue}
    if(event.memory)t.memory=event.memory;
    if(event.metrics)t.metrics=event.metrics;
    if(event.session){
     active.id=event.session;
     if($('cancelRun').hidden){$('cancelRun').hidden=false;$('cancelRun').disabled=false}
    }
    if(event.type==='interaction'){
     researchCheck.show(event);
     continue;
    }
    if(event.type==='stage'||event.type==='done'||event.type==='error')researchCheck.close();
    a.elapsed=event.elapsed;
    if(event.type==='done'){result=event;continue}
    if(event.type==='error')throw Error(event.message);
    if(event.type==='stage'){
     a.stage=event.title;a.steps.push(event);
    }else if(event.type==='start'){
     a.calls.push(event);a.steps.push({id:event.id});
    }else if(event.type==='end'){
     const call=a.calls.find(c=>c.id===event.id);
     if(call)Object.assign(call,event);
     a.stage='汇总查询结果';
    }
    refreshActivity(box,t);
    $('progressStatus').textContent=event.type==='end'?readable(event.note):head.querySelector('strong').textContent;
   }
  }
  if(!result?.data)throw Error('连接已中断，未收到最终结果');
  await writer.finish(result);
  return result;
 }catch(error){
  writer.abort();
  throw error;
 }finally{
  researchCheck.close();
  clearInterval(timer);
  t.writing=false;
  box.classList.remove('live');
  refreshActivity(box,t);
 }
}
