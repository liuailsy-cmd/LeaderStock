'use strict';
const paths={
 plus:'M12 5v14M5 12h14',chart:'M3 3v18h18M7 16l4-5 4 2 6-8',
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 settings:'M4 6h4m4 0h8M4 12h9m4 0h3M4 18h3m4 0h9M8 4v4m8 2v4m-8 2v4',
 menu:'M3 6h18M3 12h18M3 18h18',send:'M12 20V4m-7 7 7-7 7 7',
 report:'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6M9 16h4',
 pulse:'M2 12h5l3-9 5 18 3-9h4',msg:'M3 4h18v13H9l-6 4z',print:'M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6z'
};
const icon=name=>'<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.75"><path d="'+paths[name]+'"/></svg>';
document.querySelectorAll('[data-icon]').forEach(i=>i.innerHTML=icon(i.dataset.icon));
const storageKey='lederstock.chat.v3';
window.history.scrollRestoration='manual';
let chats=[],active,busy=false;
let ready=false;
async function loadUser(){
 const me=await personal('me');
 $('who').textContent=me.user;
 renderSkills(me);
 try{$('legacy').hidden=!localStorage.getItem(storageKey)}catch{$('legacy').hidden=true}
 $('importChats').textContent='导入旧对话到 '+me.user;
 chats=me.chats;selectChat(chats[0]);ready=true;$('logout').disabled=false;$('send').disabled=false;

}
$('logout').onclick=async()=>{
 try{await personal('logout',{});location.replace('/login')}
 catch{$('alert').textContent='退出失败，请重试'}
};
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
$('skills').onclick=$('who').onclick=()=>{if(ready){$('shell').classList.remove('open');$('library').showModal()}};
$('closeSkills').onclick=()=>$('library').close();
$('importChats').onclick=async()=>{
 if(busy)return;
 $('importChats').disabled=true;
 try{
  const old=localStorage.getItem(storageKey);
  await personal('import',{chats:JSON.parse(old)});
  if(localStorage.getItem(storageKey)===old)localStorage.removeItem(storageKey);
  location.reload();
 }catch{$('importChats').textContent='导入失败，旧记录仍保留';$('importChats').disabled=false}
};
function navigation(){
 $('threads').innerHTML=chats.map((c,i)=>'<button data-index="'+i+'" class="'+(active===c?'current':'')+'">'+icon('msg')+'<span>'+esc(c.title)+'</span></button>').join('')||'<small>暂时没有对话</small>';
 $('topic').textContent=active.title;
}
function draw(){
 navigation();
 $('welcome').hidden=!!active.turns.length;
 $('messages').innerHTML=active.turns.map((t,index)=>'<div class="exchange" data-turn="'+index+'"><div class="userText">'+esc(t.question)+'</div><div class="author">'+icon('pulse')+' LeaderStock <small>'+esc(t.day||'')+'</small></div>'+
 activityView(t)+'<div class="answerSlot">'+(t.error?'<p class="failure">'+esc(t.error)+'</p><button data-retry>重新编辑</button>':t.answer? answerView(t):'')+'</div></div>').join('');
}
function selectChat(c){
 active=c||{title:'新对话',turns:[]};
 if(!c)selectDay();
 $('shell').classList.remove('open');$('question').value='';draw();
 $('messages').lastElementChild?.scrollIntoView({block:'start'});
}
$('menu').onclick=()=>$('shell').classList.toggle('open');
$('shade').onclick=()=>$('shell').classList.remove('open');
$('newChat').onclick=()=>{if(!busy){selectChat();$('question').focus()}};
$('threads').onclick=e=>{const btn=e.target.closest('button');if(btn&&!busy)selectChat(chats[+btn.dataset.index])};
$('suggestions').onclick=e=>{const btn=e.target.closest('button');if(btn){$('question').value=btn.querySelector('strong').textContent;$('question').focus()}};
$('overview').onclick=()=>{
 $('shell').classList.remove('open');$('market').showModal();
 if(!dashboard||dashboard.data.day!==$('day').value)refresh();
};
$('market').addEventListener('click',e=>{if(e.target===$('market')&&e.clientX<$('market').getBoundingClientRect().left)$('market').close()});
$('exitMarket').onclick=()=>$('market').close();
$('question').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('ask').requestSubmit()}};
$('messages').onclick=e=>{
 const exchange=e.target.closest('.exchange');if(!exchange)return;
 if(e.target.closest('[data-print]')){
  exchange.classList.add('printing');window.print();exchange.classList.remove('printing');
 }
 if(e.target.closest('[data-retry]')){$('question').value=exchange.querySelector('.userText').textContent;$('question').focus()}
};
$('cancelRun').onclick=async()=>{
 const button=$('cancelRun');
 button.disabled=true;
 try{await personal('cancel/'+active.id,{})}
 catch{$('alert').textContent='取消请求失败，请重试';button.disabled=false}
};
$('ask').onsubmit=async e=>{
 e.preventDefault();const question=$('question').value;if(!question.trim()||busy||!ready)return;
 $('logout').disabled=true;
 const t={question,day:$('day').value||null,activity:{steps:[],calls:[],elapsed:0,stage:'连接 Agent'}};
 if(!active.turns.length){active.title=question.slice(0,32);chats.unshift(active)}
 active.turns.push(t);
 busy=true;$('send').disabled=true;$('newChat').disabled=true;$('alert').textContent='';$('question').value='';draw();
 $('scroll').scrollTop=$('scroll').scrollHeight;
 try{
  const r=await runWithActivity(t,{question,session:active.id,day:followToday?null:t.day});
  if(!r.data)throw Error('模型没有返回内容，请重试');
  t.answer=r.data;t.metrics=r.metrics;
 }catch(err){t.error=err.message}
 finally{
  $('cancelRun').hidden=true;busy=false;$('logout').disabled=false;$('send').disabled=false;$('newChat').disabled=false;
  if(t.error){draw();$('progressStatus').textContent=t.error}
  if(document.activeElement===document.body)$('question').focus({preventScroll:true});
 }
};
$('overview').disabled=$('send').disabled=true;
async function loadStatus(){
 const info=await api();
 for(const [name,value] of Object.entries(info.weights))$('weights').elements[name].value=value;
 $('overview').disabled=false;
 $('dates').innerHTML=info.days.map(d=>'<option value="'+esc(d)+'"></option>').join('');
 $('provider').textContent=(info.siliconflow?'硅基流动 · '+info.model.split('/').at(-1):'pi 默认模型')+' · '+(info.metaso?'秘塔按需联网':'秘塔未配置')+' · 模型和搜索按服务商计费';

 if(!info.pi)$('alert').textContent='未检测到 pi 或 Node，请检查本机环境。';
}
async function initializePanel(load,key){
 let delay=1500;
 for(;;){
  try{
   await load();
   $(key).textContent='';
   return;
  }catch{
   $(key).textContent=(key==='userNotice'?'对话':'服务状态')+'暂时无法加载，正在重试';
   await new Promise(resolve=>setTimeout(resolve,delay));
   delay=Math.min(delay*2,15000);
  }
 }
}
initializePanel(loadUser,'userNotice');
initializePanel(loadStatus,'statusNotice');
