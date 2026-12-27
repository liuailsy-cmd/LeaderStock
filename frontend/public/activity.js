'use strict';
const duration=ms=>ms<1000?Math.round(ms)+' ms':(ms/1000).toFixed(1)+' 秒';
function activityHeader(t){
 const a=t.activity;
 const running=a.calls.filter(c=>c.ms==null);
 const failed=a.calls.filter(c=>c.failed).length;
 const label=t.error?'分析中断':t.answer?'分析过程':running.length?'正在调用 '+(actions[running[0].name]||running[0].name):a.stage;
 return '<span class="stateDot"></span><strong>'+esc(label)+'</strong><small>'+a.calls.length+' 次调用'+(failed?' · '+failed+' 次失败':'')+' · <time>'+duration(a.elapsed)+'</time></small><span class="arrow">⌄</span>';
}
function activityBody(t){
 const m=t.memory;
 const info=m?'<li class="milestone"><span>'+esc(`记忆载入 · 近期 ${m.recent} 轮 · 摘要 ${m.recalled}/${m.summarized} · 偏好 ${m.preferences} 项 · 复盘 ${m.reviews} 条 · ${m.skills.join(" / ")} · 资料 ${m.bytes} B`)+'</span></li>':'';
 return info+t.activity.steps.map(s=>{
  if(s.title)return '<li class="milestone"><span>'+esc(s.title)+'</span><time>'+duration(s.elapsed)+'</time></li>';
  const c=t.activity.calls.find(x=>x.id===s.id);
  const status=c.failed?'失败':c.ms!=null?'完成':t.error?'已中断':'执行中';
  const params=Object.entries(c.params).map(([k,v])=>k+' = '+(Array.isArray(v)?v.join(', '):typeof v==='object'?JSON.stringify(v):v)).join('　');
  return '<li class="call '+(c.failed?'bad':c.ms!=null?'ok':'waiting')+'"><div class="callTitle"><b>'+esc(actions[c.name]||c.name)+'</b>'+
   '<span>'+status+(c.ms!=null?' · '+duration(c.ms):'')+'</span></div>'+
   '<div class="purpose">'+esc(c.purpose)+'</div><code>'+esc(c.name)+(params?'　'+esc(params):'')+'</code>'+
   (c.note?'<div class="outcome">'+esc(c.note)+'</div>':'')+'</li>';
 }).join('');
}
function activityView(t){
 if(!t.activity)return '';
 const pending=!t.answer&&!t.error;
 return '<details class="activity '+(pending?'live':t.error?'interrupted':'')+'"><summary>'+activityHeader(t)+'</summary>'+
  '<ol>'+activityBody(t)+'</ol></details>';
}
async function runWithActivity(t,params){
 const box=$('messages').lastElementChild.querySelector('.activity');
 const list=box.querySelector('ol'),head=box.querySelector('summary');
 const a=t.activity;
 const started=performance.now();
 const timer=setInterval(()=>{
  const elapsed=performance.now()-started;
  head.querySelector('time').textContent=duration(elapsed);
 },500);
 try{
  const res=await fetch('/api/v3/run',{method:'POST',headers:profileHeaders(),
   body:JSON.stringify({...base(),action:'pi',stream:true,...params})});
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
    if(event.memory)t.memory=event.memory;
    if(event.session)active.id=event.session;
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
    const atEnd=list.scrollHeight-list.scrollTop-list.clientHeight<32;
    head.innerHTML=activityHeader(t);
    list.innerHTML=activityBody(t);
    if(atEnd)list.scrollTop=list.scrollHeight;
   }
  }
  if(!result)throw Error('连接已中断，未收到最终结果');
  return result;
 }finally{
  clearInterval(timer);
  if(!a.elapsed)a.elapsed=Math.round(performance.now()-started);
 }
}
