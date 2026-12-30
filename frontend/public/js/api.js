'use strict';
// Keep transport self-contained. GET requests carry only the same-origin session cookie.
const leaderHttp = (() => {
 const send=window.fetch.bind(window);
 function expired(){
  location.replace('/login');
  throw Error('登录已过期');
 }
 async function post(path,body){
  const res=await send('/api/v3/'+path,{method:'POST',credentials:'same-origin',
   headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(res.status===401)expired();
  return res;
 }
 async function read(path){
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),15000);
  try{
   const res=await send('/api/v3/'+path,{credentials:'same-origin',cache:'no-store',signal:controller.signal});
   if(res.status===401)expired();
   if(!res.ok)throw Error('读取失败');
   return await res.json();
  }finally{clearTimeout(timeout)}
 }
 return {read,post};
})();
async function api(action,params={}){
 if(!action)return leaderHttp.read('status');
 const response=await leaderHttp.post('run',{action,...base(),...params});
 const data=await response.json();
 if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'请检查日期、代码、数量和价格');
 return data;
}
async function personal(path,body){
 if(body===undefined)return leaderHttp.read(path);
 const r=await leaderHttp.post(path,body);
 if(!r.ok)throw Error('个人数据读取失败，请重试');
 return r.json();
}
