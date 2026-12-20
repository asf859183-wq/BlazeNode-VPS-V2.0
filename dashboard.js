let ME=null,MS=[],view="servers",pollT=null,KIND="kvm";
const modal=h=>{$("mbody").innerHTML=`<button class="x" onclick="closeM()">×</button>`+h;$("modal").classList.remove("hidden");icons($("mbody"))};
const closeM=()=>$("modal").classList.add("hidden");$("modal").onclick=e=>{if(e.target.id==="modal")closeM()};
$("out").onclick=async()=>{await api("/logout","POST");location.href="index.html"};
document.querySelectorAll("[data-v]").forEach(b=>b.onclick=()=>{if(b.dataset.v==="terminal")return window.open("terminal.html","bn_term","width=1100,height=700");view=b.dataset.v;
  document.querySelectorAll("[data-v]").forEach(x=>x.classList.toggle("on",x===b));render()});
async function boot(){await loadBrand("Dashboard");try{ME=await api("/me")}catch(e){}
  if(!ME||!ME.user)return location.href="index.html";$("me").textContent=ME.user.email;$("adm").classList.toggle("hidden",!ME.user.isAdmin);icons();await load()}
async function load(){clearTimeout(pollT);try{MS=(await api("/machines/mine")).machines}catch(e){MS=[]}render();
  if(MS.some(m=>m.status==="provisioning"))pollT=setTimeout(load,4000)}
const kindName=m=>m.virt==="lxc"?"LXC container":m.virt==="manual"?"Dedicated":"KVM virtual machine";
function card(m){
  const st=m.status==="provisioning"?'<span class="pill p-warn">Provisioning</span>':m.status==="error"?'<span class="pill p-bad">Failed</span>':'<span class="pill p-ok">Online</span>';
  const sp=`<div class="specs"><div><small><span data-icon="cpu"></span>CPU</small><b>${m.vcpus} vCPU</b></div><div><small><span data-icon="ram"></span>RAM</small><b>${fmtRam(m.ramMb)}</b></div><div><small><span data-icon="disk"></span>Disk</small><b>${m.diskGb} GB</b></div></div>`;
  const head=`<div class="srv-h"><div><div class="srv-n">${esc(m.name)}</div><div class="srv-i">${esc(m.publicId||"")}</div></div><div style="text-align:right;display:grid;gap:6px;justify-items:end">${st}<span class="pill np">${kindName(m)}</span></div></div>`;
  if(m.status==="provisioning")return `<div class="card srv">${head}${sp}<div class="term-mini"><span class="g">$</span> provisioning your server…<br><span style="opacity:.6"># usually one to two minutes</span></div></div>`;
  if(m.status==="error")return `<div class="card srv">${head}<div class="err" style="margin:0">${esc(m.error||"Provisioning failed.")}</div><div class="acts"><button class="btn btn-sm btn-d" data-del="${m.id}">Remove</button></div></div>`;
  const ssh=m.ssh?`ssh ${m.port&&m.port!==22?"-p "+m.port+" ":""}${m.user}@${m.ip}`:null;
  return `<div class="card srv">${head}${sp}
   <div class="term-mini"><span class="g">ID</span> ${esc(m.publicId)} &nbsp; <span class="g">PASS</span> <span data-pw="${m.id}">••••••••••••</span>${ssh?`<br><span class="g">$</span> ${esc(ssh)}`:""}</div>
   <div class="acts"><button class="btn btn-p btn-sm" data-term="${m.publicId}"><span data-icon="term"></span>Open terminal</button><button class="btn btn-sm" data-show="${m.id}"><span data-icon="eye"></span>Show</button>
   <button class="btn btn-sm" data-cp="${m.id}"><span data-icon="copy"></span>Copy login</button>${m.virt==="lxc"?`<button class="btn btn-sm" data-pw2="${m.id}|restart">Restart</button>`:""}${m.kind!=="manual"?`<button class="btn btn-sm btn-d" data-del="${m.id}">Destroy</button>`:""}</div></div>`}
function render(){const v=$("view");const lim=ME.limit,n=MS.length;
  if(view==="account"){v.innerHTML=`<div class="top"><div><h1>Account</h1><p class="sub">Your profile and plan.</p></div></div><div class="card" style="max-width:520px"><div class="cred"><span>Email</span><b>${esc(ME.user.email)}</b></div><div class="cred"><span>Server limit</span><b>${lim}</b></div><div class="cred"><span>Servers in use</span><b>${n}</b></div><div class="cred"><span>Free plan</span><b>${ME.specs.vcpus} vCPU · ${ME.specs.ramGb} GB · ${ME.specs.diskGb} GB</b></div></div>`;return}
  const ready=MS.filter(m=>m.status==="ready").length,cpu=MS.reduce((a,m)=>a+m.vcpus,0),ram=MS.reduce((a,m)=>a+m.ramMb,0),dk=MS.reduce((a,m)=>a+m.diskGb,0);
  v.innerHTML=`<div class="top"><div><h1>My servers</h1><p class="sub">${n} of ${lim} server${lim>1?"s":""} used${ME.demo?" · DEMO MODE (fake servers)":""}</p></div>
   <button class="btn btn-p" id="newBtn" ${n>=lim||(!ME.autoProvision&&!ME.available)?"disabled":""}><span data-icon="plus"></span>${ME.autoProvision?"Create server":"Claim a server"}</button></div>
   <div class="stats"><div class="stat"><span>Servers online</span><b>${ready}</b><small>of ${n}</small></div><div class="stat"><span>Total vCPU</span><b>${cpu}</b><small>cores</small></div><div class="stat"><span>Total RAM</span><b>${fmtRam(ram)}</b><small>allocated</small></div><div class="stat"><span>Total disk</span><b>${dk} GB</b><small>allocated</small></div></div>
   <div class="grid">${n?MS.map(card).join(""):`<div class="card empty" style="grid-column:1/-1"><b>No servers yet</b>Create your first free server in one click.</div>`}</div>`;
  icons(v);$("newBtn").onclick=openCreate;
  v.querySelectorAll("[data-term]").forEach(b=>b.onclick=()=>window.open("terminal.html?id="+b.dataset.term,"bn_term_"+b.dataset.term,"width=1100,height=700"));
  v.querySelectorAll("[data-show]").forEach(b=>b.onclick=()=>{const m=MS.find(x=>String(x.id)===b.dataset.show),e=v.querySelector(`[data-pw="${m.id}"]`);e.textContent=e.textContent.includes("•")?m.password:"••••••••••••"});
  v.querySelectorAll("[data-cp]").forEach(b=>b.onclick=()=>{const m=MS.find(x=>String(x.id)===b.dataset.cp);copy(`Server ID: ${m.publicId}\nPassword: ${m.password}`+(m.ssh?`\nSSH: ssh ${m.port&&m.port!==22?"-p "+m.port+" ":""}${m.user}@${m.ip}`:""),"Login copied")});
  v.querySelectorAll("[data-pw2]").forEach(b=>b.onclick=async()=>{const[i,a]=b.dataset.pw2.split("|");try{await api(`/machines/${i}/power`,"POST",{action:a});toast("Done")}catch(e){toast(e.message)}});
  v.querySelectorAll("[data-del]").forEach(b=>b.onclick=async()=>{if(!confirm("Destroy this server? All its data will be deleted."))return;try{await api("/machines/"+b.dataset.del,"DELETE");toast("Server destroyed");load()}catch(e){toast(e.message)}})}
function openCreate(){
  if(!ME.autoProvision){return doClaim()}
  const ks=ME.kinds.length?ME.kinds:["kvm"];if(!ks.includes(KIND))KIND=ks[0];
  const K=(k,t,d)=>`<label class="kind ${KIND===k?"on":""} ${ks.includes(k)?"":"dis"}" data-k="${k}"><b>${t}</b><span>${ks.includes(k)?d:"Unavailable right now"}</span></label>`;
  modal(`<h3>Create a server</h3><p>${ME.specs.vcpus} vCPU · ${ME.specs.ramGb} GB RAM · ${ME.specs.diskGb} GB disk — free.</p><div class="kinds">${K("kvm","KVM virtual machine","Full VM, own kernel")}${K("lxc","LXC container","Lightweight and fast")}</div><button class="btn btn-p full" id="go">Create server</button>`);
  document.querySelectorAll("[data-k]").forEach(l=>l.onclick=()=>{if(l.classList.contains("dis"))return;KIND=l.dataset.k;document.querySelectorAll("[data-k]").forEach(x=>x.classList.toggle("on",x===l))});
  $("go").onclick=()=>doClaim(KIND)}
async function doClaim(k){const b=$("go");if(b)b.disabled=true;try{const r=await api("/claim","POST",{kind:k});closeM();ME=await api("/me");await load();
  if(r.machine.status==="ready")showCred(r.machine);else toast("Provisioning your server…")}catch(e){toast(e.message);if(b)b.disabled=false}}
function showCred(m){modal(`<h3>Your server is ready</h3><p>Use these details to sign in to the web terminal.</p><div class="cred"><span>Server ID</span><b>${esc(m.publicId)}</b></div><div class="cred"><span>Password</span><b>${esc(m.password)}</b></div><br><button class="btn btn-p full" id="cc">Copy login</button>`);
  $("cc").onclick=()=>copy(`Server ID: ${m.publicId}\nPassword: ${m.password}`)}
boot();