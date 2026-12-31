'use strict';
{
 const panel=$('dailyPanel'),notice=$('dailyNotice'),dates=$('dailyDates');
 const status=$('dailyStatus'),article=$('dailyBody'),snapshot=$('dailySnapshot');
 let current=null,checking=false,confirmed=null,revision=0;

 async function showReport(){
  const token=++revision;
  article.textContent=snapshot.textContent='';
  status.textContent='正在读取日报…';
  try{
   const report=await personal('daily/'+dates.value);
   if(token!==revision)return;
   const sources=sourceList(report);
   article.innerHTML=sourceShelf(sources)+rich(report.answer,report.breadth,true,sources);
   snapshot.textContent='行情日期 · '+(report.snapshot||'未更新');
   status.textContent='';
   panel.scrollTop=0;
  }catch{
   if(token===revision)status.textContent='暂时无法读取日报，请重新打开。';
  }
 }
 async function openArchive(id){
  const token=++revision;
  $('shell').classList.remove('open');
  if(!panel.open)panel.showModal();
  dates.hidden=true;
  article.textContent=snapshot.textContent='';
  status.textContent='正在读取日报…';
  try{
   const {reports}=await personal('daily?archive=true');
   if(token!==revision)return;
   if(!reports.length){status.textContent='暂无已发布的日报，生成后会在这里显示。';return}
   const counts=new Map();
   for(const r of reports)counts.set(r.day,(counts.get(r.day)||0)+1);
   dates.replaceChildren(...reports.map(r=>new Option(counts.get(r.day)>1?r.day+' · 报告 #'+r.id:r.day,r.id)));
   if(reports.some(r=>r.id===id))dates.value=String(id);
   dates.hidden=false;
   await showReport();
  }catch{
   if(token===revision)status.textContent='暂时无法读取日报，请重新打开。';
  }
 }
 async function checkPublication(){
  if(document.hidden||checking||current||$('researchCheck').open)return;
  checking=true;
  try{
   const {notice:update}=await personal('daily');
   if(!update||document.hidden||update.version===confirmed||$('researchCheck').open)return;
   $('dailyDescription').textContent=update.day+' 的研究报告已生成，可在「真龙日报」中随时查看。';
   notice.returnValue='';
   notice.showModal();
   current=update;
  }catch{/* Retry on the next poll without interrupting the conversation. */}
  finally{checking=false}
 }
 notice.onclose=()=>{
  const update=current;
  current=null;
  confirmed=update.version;
  personal('daily/seen',{version:confirmed}).catch(()=>{confirmed=null});
  if(notice.returnValue==='open')openArchive(update.id);
 };
 $('dailyOpen').onclick=()=>openArchive();
 $('dailyClose').onclick=()=>panel.close();
 dates.onchange=showReport;
 document.addEventListener('visibilitychange',checkPublication);
 setInterval(checkPublication,30000);
 checkPublication();
}
