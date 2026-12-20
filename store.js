/* BlazeNodes shared client helpers */
async function api(path,method="GET",data){
  const r=await fetch("/api"+path,{method,headers:data?{"Content-Type":"application/json"}:{},body:data?JSON.stringify(data):undefined,credentials:"same-origin"});
  let j={};try{j=await r.json()}catch(e){}
  if(!r.ok)throw new Error(j.error||"Something went wrong.");return j}
function toast(m){let t=document.getElementById("toast");if(!t){t=document.createElement("div");t.id="toast";t.className="toast";document.body.appendChild(t)}
  t.textContent=m;t.classList.add("show");clearTimeout(window._tt);window._tt=setTimeout(()=>t.classList.remove("show"),2800)}
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const $=id=>document.getElementById(id);
const I=(p)=>`<svg viewBox="0 0 24 24">${p}</svg>`;
const ICON={cpu:I('<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>'),
 ram:I('<rect x="2" y="7" width="20" height="9" rx="1.5"/><path d="M6 16v3M10 16v3M14 16v3M18 16v3"/>'),disk:I('<path d="M22 12H2"/><path d="M5.5 5h13l3.5 7v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z"/>'),
 server:I('<rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01"/>'),term:I('<path d="m4 17 6-6-6-6M12 19h8"/>'),
 check:I('<path d="m5 12.5 4.5 4.5L19 7.5"/>'),bolt:I('<path d="M13 2 3 14h7l-1 8 10-12h-7z"/>'),shield:I('<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>'),
 user:I('<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>'),users:I('<circle cx="9" cy="8" r="3.5"/><path d="M2 20c0-3.5 3-5.5 7-5.5s7 2 7 5.5M17 4.5a3.5 3.5 0 0 1 0 7M22 20c0-2.5-1.5-4-4-5"/>'),
 node:I('<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="2" y="16" width="6" height="5" rx="1"/><rect x="16" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M5 16v-4h14v4"/>'),
 cog:I('<circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.4 2.6a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.6 2 3.4 2.4-1c.6.5 1.3.9 2 1.2L10 21h4l.4-2.6c.7-.3 1.4-.7 2-1.2l2.4 1 2-3.4-2-1.6c.1-.4.2-.8.2-1.2z"/>'),
 plus:I('<path d="M12 5v14M5 12h14"/>'),grid:I('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'),
 out:I('<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>'),dl:I('<path d="M12 3v12m0 0-4-4m4 4 4-4M4 21h16"/>'),copy:I('<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>'),
 chev:I('<path d="m6 9 6 6 6-6"/>'),eye:I('<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>')};
const icons=(r=document)=>r.querySelectorAll("[data-icon]").forEach(e=>e.innerHTML=ICON[e.dataset.icon]||"");
const copy=(t,m="Copied")=>navigator.clipboard.writeText(t).then(()=>toast(m),()=>toast("Copy failed"));
const ago=t=>{if(!t)return"never";const s=Math.floor(Date.now()/1000-t);return s<60?s+"s ago":s<3600?Math.floor(s/60)+"m ago":s<86400?Math.floor(s/3600)+"h ago":Math.floor(s/86400)+"d ago"};
const fmtRam=mb=>mb>=1024?(mb/1024).toFixed(mb%1024?1:0)+" GB":mb+" MB";
let BRAND={company:"BlazeNodes VPS",logo:""};
async function loadBrand(page){
  try{BRAND=await api("/branding")}catch(e){}
  document.querySelectorAll(".brand-name").forEach(e=>e.textContent=BRAND.company);
  document.querySelectorAll(".brand-mark").forEach(e=>e.innerHTML=BRAND.logo?`<img alt="" src="${BRAND.logo}">`:esc(BRAND.company.trim()[0]||"B"));
  document.title=(page?page+" — ":"")+BRAND.company;
  if(BRAND.logo){let l=document.querySelector("link[rel=icon]")||document.head.appendChild(Object.assign(document.createElement("link"),{rel:"icon"}));l.href=BRAND.logo}
  return BRAND}
const brandHTML=()=>`<a class="brand" href="index.html"><span class="brand-mark"></span><span class="brand-name"></span></a>`;
