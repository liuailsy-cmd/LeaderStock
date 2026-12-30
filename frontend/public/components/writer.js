'use strict';
// Pace only public answer text. The server saves the canonical answer independently.
function reportWriter(t,box){
 const output=box.parentElement.querySelector('.answerSlot'),view=$('scroll');
 let text='',visible=0,tick=0,previous=0,ended=false,instant=false,body,sources,resolve;
 const finished=new Promise(done=>{resolve=done});
 function start(){
  if(body)return;
  sources=sourceList(t);
  t.writing=true;
  box.classList.remove('live');
  refreshActivity(box,t);
  setExpanded(box,t,processMode()==='open');
  output.innerHTML='<div class="writingLine"><span>正在生成回答</span><button type="button">跳过打字动画</button></div>'+
   sourceShelf(sources)+'<div class="plain writing" aria-busy="true"></div>';
  body=output.querySelector('.writing');
  output.querySelector('button').onclick=()=>{instant=true;paint()};
  $('progressStatus').textContent='开始生成回答';
 }
 function paint(){
  clearTimeout(tick);
  if(!body)return;
  const now=performance.now(),wasNearEnd=view.scrollHeight-view.scrollTop-view.clientHeight<95;
  const fast=instant||document.hidden||matchMedia('(prefers-reduced-motion: reduce)').matches;
  if(!fast&&previous&&now-previous<24&&visible<text.length){
   tick=setTimeout(paint,Math.ceil(24-(now-previous)));return;
  }
  const count=fast?text.length:Math.max(1,Math.floor((now-(previous||now))*.042));
  previous=now;
  visible=Math.min(text.length,visible+count);
  if(visible<text.length&&/[\uD800-\uDBFF]/.test(text[visible-1]))visible++;
  if(ended&&visible>=text.length){
   const expanded=output.querySelector('.sourceShelf')?.open;
   output.innerHTML=answerView(t);
   const shelf=output.querySelector('.sourceShelf');
   if(expanded&&shelf)shelf.open=true;
   $('progressStatus').textContent='回答已完成';
   body=null;resolve();
  }else{
   const fragment=document.createElement('template');
   fragment.innerHTML=rich(text.slice(0,visible),null,true,sources);
   // Keep completed blocks stable so readers can still select text or inspect references.
   const blocks=[...fragment.content.children];
   blocks.forEach((node,i)=>{
    const old=body.children[i];
    if(!old)body.append(node);
    else if(!old.isEqualNode(node))old.replaceWith(node);
   });
   while(body.children.length>blocks.length)body.lastElementChild.remove();
   if(visible<text.length)tick=setTimeout(paint,75);
   else tick=0;
  }
  if(wasNearEnd)requestAnimationFrame(()=>{view.scrollTop=view.scrollHeight});
 }
 function reset(){
  clearTimeout(tick);
  tick=previous=visible=0;text='';body=null;output.replaceChildren();t.writing=false;
  box.classList.add('live');
  setExpanded(box,t,processMode()!=='hide');
 }
 return {
  push(delta){start();text+=delta;if(!tick)paint()},
  reset,
  async finish(result){
   t.answer=result.data;t.metrics=result.metrics;
   start();ended=true;text=t.answer;
   $('cancelRun').hidden=true;
   paint();
   await finished;
  },
  abort(){clearTimeout(tick);output.replaceChildren();body=null}
 };
}
