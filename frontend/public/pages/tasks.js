'use strict';
{
 const panel=$('tasks'), result=$('taskResult');
 const labels={running:'采集中',closed:'非交易日，已跳过',done:'已完成',retry:'待补采',failed:'已达重试上限'};
 const stamp=t=>new Date(t*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false});
 let timer,reading=false;
 const calendar=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'});
 function task(key,title,status,body){
  const head='<span>'+esc(title)+'</span><span class="taskState">'+esc(status)+'</span>';
  return body?'<details data-task="'+esc(key)+'"><summary>'+head+'</summary>'+body+'</details>':
   '<div class="taskWaiting">'+head+'</div>';
 }
 function showRun(run,title){
  if(!run)return task('',title,'等待执行');
  const percent=run.total?Math.round(100*run.complete/run.total):0;
  const count=run.total?' · 完整度 '+percent+'%':'';
  const rows=Object.entries(run.items).map(([label,item])=>
    '<li><span>'+esc(label)+'</span><span class="'+(item.ok?'ready':'pending')+'">'+
    (item.ok?'已更新':item.stored?'部分更新':'未更新')+'</span><span>'+esc(item.detail)+'</span></li>').join('');
  return task('market-'+run.day,title,(labels[run.state]||run.state)+count,
   '<p>最后更新 '+stamp(run.updated)+' · 已重试 '+run.retries+'/5 次'+
   (run.total?' · 已完成 '+run.complete+'/'+run.total+' 项':'')+'</p>'+
   (run.total?'<progress aria-label="数据完整性" max="'+run.total+'" value="'+run.complete+'"></progress>':'')+
   (run.retry_at?'<p>下次补采 '+stamp(run.retry_at)+'</p>':'')+
   (run.items['全市场收盘']?.ok?'<button data-market-day="'+esc(run.day)+'">查看当日行情</button>':'')+
   '<ul>'+rows+'</ul>');
 }
 function showDaily(r,title,progress){
  if(!r)return task('',title,progress?progress.state+(progress.total?' · '+progress.complete+'/'+progress.total+' 项':''):'等待执行');
  const states={running:'研究中',completed:'已完成',cancelled:'已取消',failed:'失败',interrupted:'已中断'};
  return task('report-'+r.day,title,states[r.state]||r.state,
   '<p>系统账号 · 行情日期 '+esc(r.snapshot||'未更新')+'</p><p>'+esc(r.question)+'</p>'+
   '<div class="plain">'+rich(r.answer||(r.state==='running'?'研究中':'暂无完整报告'),null,true,sourceList(r))+'</div>');
 }
 function renderTasks(data){
  const today=calendar.format(new Date());
  const reports=data.daily?.runs||[];
  const history=[...new Set([...data.runs,...reports].map(r=>r.day))].filter(day=>day<today).sort().reverse();
  const rows=history.map(day=>{
   const market=data.runs.find(r=>r.day===day),report=reports.find(r=>r.day===day);
   return (market?showRun(market,day+' · 数据采集'):'')+(report?showDaily(report,day+' · 真龙日报'):'');
  }).join('');
  return '<h2>今日任务 · '+today+'</h2>'+
   showRun(data.runs.find(r=>r.day===today),data.start+'　当日数据采集')+
   (data.daily?showDaily(reports.find(r=>r.day===today),data.daily.start+'–'+data.daily.end+'　真龙日报',data.daily.progress)+
    '<p>采集完整度达到 '+data.daily.threshold+'% 即执行，未达标时等到 '+data.daily.end+'。休市日 '+data.daily.start+' 执行。</p>':'')+
   '<h2>历史任务</h2>'+(rows||'<p>暂无历史记录</p>');
 }
 async function readTasks(){
  if(reading)return;
  reading=true;
  try{
   const data=await personal('tasks');
   const html=renderTasks(data);
   $('taskNotice').textContent='';
   if(result.dataset.last!==html){
    const expanded=new Set([...result.querySelectorAll('details[open]')].map(el=>el.dataset.task));
    result.innerHTML=html;result.dataset.last=html;
    for(const el of result.querySelectorAll('details'))el.open=expanded.has(el.dataset.task);
   }
  }catch{
   if(!result.dataset.last)result.textContent='';
   $('taskNotice').textContent=result.dataset.last?'更新中断，保留上次结果，10 秒后重试':'暂时无法读取任务，10 秒后重试';
  }finally{
   reading=false;
   if(panel.open)timer=setTimeout(readTasks,10000);
  }
 }
 $('tasksOpen').onclick=()=>{$('shell').classList.remove('open');panel.showModal();readTasks()};
 result.onclick=e=>{
  const day=e.target.dataset.marketDay;
  if(!day)return;
  panel.close();selectDay(day);$('overview').click();
 };
 $('tasksClose').onclick=()=>panel.close();
 panel.addEventListener('close',()=>clearTimeout(timer));
}
