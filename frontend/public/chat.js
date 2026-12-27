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
let chats=[],active,busy=false,forceReport=false;
let ready=false;
async function personal(path,body){
 const r=await fetch('/api/v3/'+path,{headers:profileHeaders(),...(body?{method:'POST',body:JSON.stringify(body)}:{})});
 if(!r.ok)throw Error('个人数据读取失败，请重试');
 return r.json();
}
function renderSkills(me){
 $('owner').textContent=me.user+' · '+me.skills.length+' 个已启用技能 · 仅用于当前用户的分析';
 $('skillList').innerHTML=me.skills.map(s=>'<details open><summary>'+esc(s.name)+'　v'+esc(s.version)+' · 已启用</summary><div class="plain">'+rich(s.body.replace(/^---[\s\S]*?---\s*/,''))+'</div></details>').join('')||'暂无已启用技能';
 $('skills').title=me.user+' 的选股技能';
}
async function loadUser(){
 const users=await personal('users');
 const index=users.indexOf(sessionStorage.getItem('lederstock.user'));
 profile=String(Math.max(0,index));
 $('account').replaceChildren(...users.map((name,i)=>new Option(name,String(i))));
 $('account').value=profile;
 const me=await personal('me');
 $('who').textContent=me.user;
 renderSkills(me);
 $('legacy').hidden=!localStorage.getItem(storageKey);
 $('importChats').textContent='导入旧对话到 '+me.user;
 chats=me.chats;selectChat(chats[0]);ready=true;$('account').disabled=false;$('send').disabled=false;
 $('tools').disabled=$('overview').disabled=false;
}
$('account').onchange=()=>{
 if(busy||!ready)return;
 sessionStorage.setItem('lederstock.user',$('account').selectedOptions[0].text);
 window.location.reload();
};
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
 $('messages').innerHTML=active.turns.map(t=>'<div class="exchange"><div class="userText">'+esc(t.question)+'</div><div class="author">'+icon('pulse')+' LederStock <small>'+esc(t.day||'')+'</small></div>'+
 activityView(t)+(t.error?'<p class="failure">'+esc(t.error)+'</p><button data-retry>重新编辑</button>':t.answer? (t.report?reportView(t):'<div class="plain">'+rich(t.answer)+'</div>'):'')+'</div>').join('');
}
function selectChat(c){
 active=c||{title:'新对话',turns:[]};
 if(c?.turns.at(-1)?.day)$('day').value=c.turns.at(-1).day;
 $('shell').classList.remove('open');$('question').value='';mode(false);draw();
 $('messages').lastElementChild?.scrollIntoView({block:'start'});
}
function mode(on){forceReport=on;$('reportMode').setAttribute('aria-pressed',String(on))}
$('reportMode').onclick=()=>mode(!forceReport);
$('menu').onclick=()=>$('shell').classList.toggle('open');
$('shade').onclick=()=>$('shell').classList.remove('open');
$('newChat').onclick=()=>{if(!busy){selectChat();$('question').focus()}};
$('threads').onclick=e=>{const btn=e.target.closest('button');if(btn&&!busy)selectChat(chats[+btn.dataset.index])};
$('suggestions').onclick=e=>{const btn=e.target.closest('button');if(btn){$('question').value=btn.dataset.ask;mode(true);$('question').focus()}};
$('overview').onclick=()=>{
 $('shell').classList.remove('open');$('market').showModal();
 if(!dashboard||dashboard.data.day!==$('day').value||dashboard.offline!==base().offline)refresh();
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
$('ask').onsubmit=async e=>{
 e.preventDefault();const question=$('question').value.trim();if(!question||busy||!ready)return;
 const wantsReport=forceReport||/龙头|主线|连板|选股|复盘|研究报告|潜力榜/.test(question)&&!/什么是|是什么意思|解释一下/.test(question);
 $('account').disabled=true;
 const t={question,wantsReport,day:$('day').value||null,activity:{steps:[],calls:[],elapsed:0,stage:'连接 Agent'}};
 if(!active.turns.length){active.title=question.slice(0,32);chats.unshift(active)}
 active.turns.push(t);
 busy=true;$('send').disabled=true;$('newChat').disabled=true;$('alert').textContent='';$('question').value='';mode(false);draw();
 $('scroll').scrollTop=$('scroll').scrollHeight;
 try{
  const r=await runWithActivity(t,{question,session:active.id,report:wantsReport,search:$('search').checked});
  if(!r.data)throw Error('模型没有返回内容，请重试');
  t.answer=r.data;t.report=r.report;
 }catch(err){t.error=err.message}
 finally{
  const expanded=$('messages').lastElementChild.querySelector('.activity').open;
  busy=false;$('account').disabled=false;$('send').disabled=false;$('newChat').disabled=false;draw();
  const last=$('messages').lastElementChild;
  last.querySelector('.activity').open=expanded;
  last.scrollIntoView({block:'start'});$('question').focus({preventScroll:true});
 }
};
$('tools').disabled=$('overview').disabled=$('send').disabled=true;
loadUser().then(()=>api()).then(info=>{
 $('dates').innerHTML=info.days.map(d=>'<option value="'+esc(d)+'"></option>').join('');
 if(!$('day').value)$('day').value=info.days[0]||'';
 $('provider').textContent=(info.siliconflow?'硅基流动 · '+info.model.split('/').at(-1):'pi 默认模型')+' · '+(info.metaso?'秘塔已配置':'秘塔未配置')+' · 模型及搜索按服务商计费';
 $('search').disabled=!info.metaso;
 if(!info.pi)$('alert').textContent='未检测到 pi 或 Node，请检查本机环境。';
}).catch(e=>$('alert').textContent=e.message);
