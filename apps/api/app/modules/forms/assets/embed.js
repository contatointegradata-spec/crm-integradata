(function(){
var C=__CONFIG__;
var hosts=document.querySelectorAll('[data-crm-form="'+C.slug+'"]');
if(!hosts.length)return;
var src=new URL(location.href).searchParams,p=new URLSearchParams();
['utm_source','utm_medium','utm_campaign','utm_term','utm_content'].forEach(function(k){if(src.get(k))p.set(k,src.get(k))});
p.set('page',location.href.split('#')[0]);if(document.referrer)p.set('referrer',document.referrer);
hosts.forEach(function(h){
if(h.dataset.crmLoaded)return;h.dataset.crmLoaded='1';
var i=document.createElement('iframe');
i.src=C.page+'?'+p.toString();i.title='Formulário de contato';i.loading='lazy';
i.style.cssText='width:100%;border:0;min-height:420px;display:block;background:transparent';
h.appendChild(i);
});
window.addEventListener('message',function(ev){
var d=ev.data||{};if(d.slug!==C.slug||ev.origin!==new URL(C.page).origin)return;
document.querySelectorAll('[data-crm-form="'+C.slug+'"] iframe').forEach(function(i){
if(i.contentWindow!==ev.source)return;
if(d.type==='crm-form:height')i.style.height=d.height+'px';
if(d.type==='crm-form:redirect'&&/^https?:/.test(d.url))location.href=d.url;
if(d.type==='crm-form:submitted')window.dispatchEvent(new CustomEvent('crm-form:submitted',{detail:{slug:C.slug}}));
});
});
})();
