'use strict';
async function previewMemory(){
 const result=await personal('memory',{action:'pi',session:active.id,day:$('day').value||null,
  question:$('question').value});
 const {layers,stats:m,rules}=result;
 const box=(num,title,count,body)=>'<section><h3><b>'+num+'</b>'+title+'<small>'+esc(count)+'</small></h3>'+body+'</section>';
 const extracts=(list,empty)=>list.map(([title,text])=>'<details><summary>'+esc(title)+'</summary><p>'+esc(readable(text))+'</p></details>').join('')||'<small>'+empty+'</small>';
 $('memOwner').textContent=$('who').textContent+' · '+active.title+' · 预览资料 '+m.bytes.toLocaleString()+' B（不含技能和工具）';
 $('memSections').innerHTML=
  box('01','工作记忆',m.recent+' 轮',extracts(layers['近期对话'].map(t=>[t.question,t.answer]),'新会话暂无上下文'))+
  box('02','会话摘要',m.recalled+' / '+m.summarized+' 条',extracts(layers['会话摘要'].map(([id,text])=>['记录 #'+id+' · '+text.slice(0,36),text]),'对话超过近期预算后自动摘录'))+
  box('03','当前技能',m.skills.length+' 个启用','<p>'+esc(readable(m.skills.join(' · ')))+'</p><label>补充选股规则，清空可停用<textarea id="memRules" maxlength="1500" rows="3" placeholder="例如，先核查成交量与板块联动">'+esc(rules)+'</textarea></label>');
}
$('memClose').onclick=()=>$('memPanel').close();
$('memOpen').onclick=async()=>{
 if(!ready||busy)return;
 $('shell').classList.remove('open');
 $('memFeedback').textContent='';
 try{await previewMemory();$('memPanel').showModal()}catch(e){$('alert').textContent=e.message}
};
$('memSave').onclick=async()=>{
 $('memSave').disabled=true;
 try{
  const body=$('memRules').value;
  await personal('rules',{body});
  renderSkills(await personal('me'));
  await previewMemory();
  $('memFeedback').textContent='已保存，下轮对话生效';
 }catch{$('memFeedback').textContent='保存失败，请重试'}
 finally{$('memSave').disabled=false}
};
