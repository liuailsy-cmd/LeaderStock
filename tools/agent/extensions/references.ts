// One index per prompt. Only successful tools can add evidence to it.
export function referenceIndex(){
 const numbers=new Map<string,number>();
 const add=(key:string)=>{
  if(!numbers.has(key))numbers.set(key,numbers.size+1);
  return numbers.get(key)!;
 };
 function collect(name:string,params:any,result:any){
  const data=result?.data;
  if(!data||result.success===false)return [];
  if(name==="search_metaso"){
   const docs=[];
   for(const item of data.documents??[]){
    try{
     const url=new URL(item.url);
     if(!["http:","https:"].includes(url.protocol)||url.username||url.password||!item.title)continue;
     docs.push({id:add(url.href),url:url.href,title:String(item.title).slice(0,200),
       date:item.published,summary:String(item.summary||"").slice(0,450)});
    }catch{continue}
   }
   return docs;
  }
  const dataset=data.dataset||params.dataset;
  if(!dataset||!data.rows?.length||name==="get_data_catalog")return [];
  const day=data.day||params.day||params.end||process.env.LEADER_DAY;
  const start=params.start;
  const date=start&&start!==day?start+" 至 "+day:day;
  const period=params.report?" · 报告期 "+params.report:"";
  return [{id:add(JSON.stringify([dataset,date,period])),dataset,date,
    summary:"本地资料 · "+(date||"按查询范围")+period}];
 }
 return {reset:()=>numbers.clear(),collect};
}
