'use strict';
function renderSkills(me){
 $('owner').textContent=me.user+' · '+me.skills.length+' 个已启用技能';
 $('skillList').innerHTML=me.skills.map(s=>'<details open><summary>'+esc(readable(s.name))+'　v'+esc(s.version)+(s.shared?' · 全部用户共享':'')+' · 已启用</summary><div class="plain">'+rich(s.body.replace(/^---[\s\S]*?---\s*/,''),null,false)+'</div></details>').join('')||'暂无已启用技能';
 $('skills').title=me.user+' 的选股技能';
}
