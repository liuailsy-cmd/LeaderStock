'use strict';
const researchCheck=(()=>{
 const dialog=$('researchCheck'),input=$('checkAnswer'),yes=$('checkAccept'),no=$('checkDecline');
 let current;
 function close(){
  current=null;
  if(dialog.open)dialog.close();
 }
 function show(event){
  const clarify=event.kind==='clarify';
  current=event;
  $('checkTitle').textContent=clarify?'补充研究需求':event.kind==='search'?'申请本轮联网权限':'申请扩大研究范围';
  $('checkPrompt').textContent=event.prompt;
  $('checkHint').textContent=(clarify?'请勿填写密码、密钥等隐私信息。':'仅对本轮申请的范围有效。')+event.seconds+' 秒内未答复将按原范围继续。';
  $('checkError').textContent='';
  input.value='';
  input.hidden=!clarify;
  yes.disabled=no.disabled=false;
  yes.textContent=clarify?'补充并继续':'允许';
  no.textContent=clarify?'跳过':'不允许';
  dialog.showModal();
  (clarify?input:no).focus();
 }
 async function reply(allow){
  const item=current;
  if(!item||yes.disabled)return;
  const answer=allow&&!input.hidden?input.value.trim():'';
  if(allow&&!input.hidden&&!answer){input.focus();return}
  yes.disabled=no.disabled=true;
  try{
   await personal('interaction/'+item.session+'/'+item.requestId,{allow,answer});
   if(item===current)close();
  }catch{
   if(item!==current)return;
   yes.disabled=no.disabled=false;
   $('checkError').textContent='未能提交，请重试。';
  }
 }
 $('checkForm').onsubmit=e=>{e.preventDefault();reply(true)};
 no.onclick=()=>reply(false);
 dialog.oncancel=e=>{e.preventDefault();reply(false)};
 return {show,close};
})();
