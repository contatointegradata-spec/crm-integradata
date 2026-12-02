(function(){
var C=__CONFIG__,f=document.getElementById('crm-form'),err=document.getElementById('crm-err');
var q=new URLSearchParams(location.search);
function size(){parent!==window&&parent.postMessage({type:'crm-form:height',slug:C.slug,height:document.documentElement.scrollHeight},'*')}
window.addEventListener('load',size);new ResizeObserver(size).observe(document.body);
f.addEventListener('submit',function(ev){
ev.preventDefault();err.hidden=true;
if(!f.reportValidity())return;
var b=f.querySelector('button');b.disabled=true;
var d=Object.fromEntries(new FormData(f).entries());
['utm_source','utm_medium','utm_campaign','utm_term','utm_content','page','referrer'].forEach(function(k){if(q.get(k))d[k]=q.get(k)});
if(!d.page)d.page=document.referrer||'';
d._id=(crypto.randomUUID&&crypto.randomUUID())||String(Date.now())+Math.random();
fetch(C.submit,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)})
.then(function(r){return r.json().then(function(j){return [r.ok,j]})})
.then(function(x){var ok=x[0],j=x[1];
if(!ok){throw new Error(j.message||'Não foi possível enviar. Tente novamente.')}
if(j.redirect_url){if(parent!==window){parent.postMessage({type:'crm-form:redirect',slug:C.slug,url:j.redirect_url},'*')}else{location.href=j.redirect_url}return}
var p=document.createElement('p');p.className='ok';p.setAttribute('role','status');p.textContent=j.message;f.replaceWith(p);size();
if(parent!==window)parent.postMessage({type:'crm-form:submitted',slug:C.slug},'*');
})
.catch(function(e){err.textContent=e.message;err.hidden=false;b.disabled=false;size()});
});
})();
