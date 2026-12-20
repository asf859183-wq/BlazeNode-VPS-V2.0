let mode="signup",ME=null;
async function refresh(){try{ME=await api("/me")}catch(e){ME={user:null}}nav()}
function nav(){const u=ME.user;$("navRight").innerHTML=u?`<a class="btn btn-p" href="dashboard.html">Dashboard</a>`+(u.isAdmin?`<a class="btn" href="admin.html">Admin</a>`:""):`<button class="btn" data-signin>Sign in</button><button class="btn btn-p" data-start>Get started</button>`;
  document.querySelectorAll("[data-start]").forEach(b=>b.onclick=()=>u?location.href="dashboard.html":openAuth("signup"));
  document.querySelectorAll("[data-signin]").forEach(b=>b.onclick=()=>openAuth("signin"))}
function openAuth(m){mode=m;const s=m==="signup";$("aTitle").textContent=s?"Create your account":"Welcome back";$("aSub").textContent=s?"Get the keys to your own server.":"Sign in to your dashboard.";
  $("aBtn").textContent=s?"Create account":"Sign in";$("aPass").minLength=s?8:1;
  $("aSwitch").innerHTML=s?'<span class="sub">Already have an account? <a style="color:var(--acc2);cursor:pointer">Sign in</a></span>':'<span class="sub">New here? <a style="color:var(--acc2);cursor:pointer">Create an account</a></span>';
  $("aSwitch").querySelector("a").onclick=()=>openAuth(s?"signin":"signup");$("aErr").classList.add("hidden");$("authModal").classList.remove("hidden");$("aEmail").focus()}
$("authForm").onsubmit=async e=>{e.preventDefault();$("aBtn").disabled=true;
  try{await api(mode==="signup"?"/signup":"/login","POST",{email:$("aEmail").value,password:$("aPass").value});location.href="dashboard.html"}
  catch(x){$("aErr").textContent=x.message;$("aErr").classList.remove("hidden")}$("aBtn").disabled=false};
document.querySelectorAll("[data-close]").forEach(b=>b.onclick=()=>b.closest(".mb").classList.add("hidden"));
document.querySelectorAll(".qa button").forEach(b=>b.onclick=()=>b.parentElement.classList.toggle("open"));
icons();loadBrand().then(b=>{$("tag").textContent=b.tagline||$("tag").textContent;$("pc").textContent=b.specs.vcpus;$("pr").textContent=b.specs.ramGb+" GB";$("pd").textContent=b.specs.diskGb+" GB"});refresh();