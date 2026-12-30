'use strict';
const form=document.getElementById('login'), fields=form.elements;
const error=document.getElementById('error'), toggle=document.getElementById('toggle');
toggle.onclick=()=>{
 const setup=fields.code.disabled;
 document.getElementById('activation').hidden=!setup;
 fields.code.disabled=!setup;
 fields.code.required=setup;
 fields.password.autocomplete=setup?'new-password':'current-password';
 fields.password.placeholder=setup?'至少 10 个字符':'输入密码';
 fields.password.value='';
 document.getElementById('title').textContent=setup?'设置登录密码':'登录研究账号';
 document.getElementById('passwordLabel').textContent=setup?'新密码':'密码';
 fields.submitLogin.textContent=setup?'激活并登录':'登录';
 toggle.textContent=setup?'已有密码？返回登录':'首次使用？设置密码';
 error.textContent='';
};
form.onsubmit=async e=>{
 e.preventDefault();
 fields.submitLogin.disabled=toggle.disabled=true;
 error.textContent='';
 try{
  const res=await fetch('/api/v3/login',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify(Object.fromEntries(new FormData(form)))});
  const data=await res.json();
  if(res.ok){form.reset();location.replace('/');return}
  error.textContent=typeof data.detail==='string'?data.detail:'请检查登录信息';
 }catch{error.textContent='连接失败，请检查本地服务。'}
 finally{fields.submitLogin.disabled=toggle.disabled=false}
};
