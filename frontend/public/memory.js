'use strict';
const prefNames=['选股风格','风险限制','关注方向'];
async function previewMemory(){
 const result=await personal('memory',{action:'pi',session:active.id,day:$('day').value||null,
  question:$('question').value.trim()||'复盘'});
 const {layers,stats:m,versions}=result;
 const box=(num,title,count,body)=>'<section><h3><b>'+num+'</b>'+title+'<small>'+esc(count)+'</small></h3>'+body+'</section>';
 const extracts=(list,empty)=>list.map(([title,text])=>'<details><summary>'+esc(title)+'</summary><p>'+esc(text)+'</p></details>').join('')||'<small>'+empty+'</small>';
 $('memOwner').textContent=$('who').textContent+' · '+active.title+' · 预览资料 '+m.bytes.toLocaleString()+' B（不含技能和工具）';
 $('memSections').innerHTML=
  box('01','工作记忆',m.recent+' 轮',extracts(layers['近期对话'].map(t=>[t.question,t.answer]),'新会话暂无上下文'))+
  box('02','会话摘要',m.recalled+' / '+m.summarized+' 条',extracts(layers['会话摘要'].map(([id,text])=>['记录 #'+id+' · '+text.slice(0,36),text]),'对话超过近期预算后自动摘录'))+
  box('03','长期偏好',m.preferences+' 项',prefNames.map((k,i)=>'<label>'+k+'<input id="pref'+i+'" maxlength="250" placeholder="留空清除" value="'+esc(layers['长期偏好'][k]||'')+'"></label>').join(''))+
  box('04','复盘经验',m.reviews+' 条','<small>按输入框问题和研究日期匹配，未输入时预览近期复盘。</small>'+extracts(layers['历史复盘样本，不能推断因果'].map(t=>[t.代码+' · '+t.平仓+' · 净收益 '+t.净收益,'净盈亏 '+t.净盈亏+' 元，标的相对沪深300 '+t.标的相对沪深300+'，执行与费用差异 '+t.执行与费用差异+'。'+t.待验证]),'暂无匹配记录'))+
  box('05','个人 Skills',m.skills.length+' 个启用','<p>'+esc(m.skills.join(' · '))+'</p><label>补充选股规则，清空可停用<textarea id="memRules" maxlength="1500" rows="3" placeholder="例如，先核查成交量与板块联动">'+esc(versions[0]?.body||'')+'</textarea></label>'+
  (versions.length?'<label>读取历史版本，保存后生效<select id="memVersion">'+versions.map((s,i)=>'<option value="'+i+'">v'+s.version+(s.body?'':' · 停用')+'</option>').join('')+'</select></label>':''));
 if($('memVersion'))$('memVersion').onchange=e=>$('memRules').value=versions[e.target.value].body;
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
  await Promise.all(prefNames.map((category,i)=>personal('preference',{category,value:$('pref'+i).value})));
  await personal('rules',{body});
  renderSkills(await personal('me'));
  await previewMemory();
  $('memFeedback').textContent='已保存，下轮对话生效';
 }catch{$('memFeedback').textContent='未全部保存，请重试'}
 finally{$('memSave').disabled=false}
};
