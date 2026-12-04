// Shared helpers for every Maganty screen.
function store(key, val){
  try{
    if(val===undefined) return localStorage.getItem(key);
    if(val===null) localStorage.removeItem(key); else localStorage.setItem(key,val);
  }catch(e){
    window.__mem=window.__mem||{};
    if(val===undefined) return window.__mem[key]||null;
    if(val===null) delete window.__mem[key]; else window.__mem[key]=val;
  }
}

// Turn any server/network failure into one plain sentence.
function errorText(data, status){
  const d=data&&data.detail;
  if(Array.isArray(d)) return d.map(x=>(x.loc?x.loc[x.loc.length-1]+': ':'')+x.msg).join('. ');
  if(d) return String(d);
  if(status>=500) return 'The server had a problem. Please try again in a moment.';
  if(status===403) return 'This account is not allowed to do that.';
  if(status===404) return 'That item no longer exists.';
  return 'Something went wrong (error '+status+'). Please try again.';
}

let _offline=false;
async function api(path, opts={}, key){
  const token=store(key);
  let r;
  try{
    r=await fetch(path,{method:opts.method||'GET',
      headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},
      body:opts.body?JSON.stringify(opts.body):undefined});
  }catch(e){ setOffline(true); throw new Error('offline'); }
  setOffline(false);
  if(r.status===401){ store(key,null); throw new Error('auth'); }
  const data=r.status===204?null:await r.json().catch(()=>null);
  if(!r.ok) throw new Error(errorText(data,r.status));
  return data;
}

async function login(email, password, key, expectedRole){
  let r;
  try{
    r=await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password})});
  }catch(e){ throw new Error("Can't reach the server. Check that Maganty is running, then try again."); }
  const d=await r.json().catch(()=>null);
  if(!r.ok) throw new Error(r.status===401?'Wrong email or password. Check both and try again.':errorText(d,r.status));
  if(expectedRole && d.role!==expectedRole){
    throw new Error(`This is a ${d.role} account. Use a ${expectedRole} account here (see the demo accounts on the home page).`);
  }
  store(key,d.access_token); store(key+'_name',d.name);
  return d;
}

function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}

// Connection banner (system status is always visible)
function setOffline(on){
  if(on===_offline) return; _offline=on;
  let el=document.getElementById('offline');
  if(!el){
    el=document.createElement('div'); el.id='offline'; el.className='banner banner-warn'; el.setAttribute('role','status');
    el.style.cssText='border-radius:0;border-width:0 0 1px;justify-content:center';
    el.innerHTML='<span class="ico" aria-hidden="true">⚠</span><span>'+(window.OFFLINE_TEXT||"Can't reach the server. Retrying automatically…")+'</span>';
    document.body.prepend(el);
  }
  el.hidden=!on;
}

// Toasts: short feedback that does not block the screen
function toast(msg, kind='info', ms=5000){
  let region=document.getElementById('toasts');
  if(!region){ region=document.createElement('div'); region.id='toasts'; region.className='toast-region'; region.setAttribute('aria-live','polite'); document.body.append(region); }
  const icons={info:'ℹ',ok:'✓',warn:'⚠',error:'✕'};
  const el=document.createElement('div');
  el.className='banner banner-'+kind; el.setAttribute('role',kind==='error'?'alert':'status');
  el.innerHTML=`<span class="ico" aria-hidden="true">${icons[kind]}</span><span class="grow">${esc(msg)}</span>`;
  region.append(el);
  setTimeout(()=>el.remove(),ms);
}

// Button loading state: disables the button and shows a spinner while `fn` runs.
async function withBusy(btn, fn){
  if(btn){ if(btn.disabled) return; btn.disabled=true; btn.classList.add('is-loading'); btn.setAttribute('aria-busy','true'); }
  try{ return await fn(); }
  finally{ if(btn&&btn.isConnected){ btn.disabled=false; btn.classList.remove('is-loading'); btn.removeAttribute('aria-busy'); } }
}

function showFieldError(input, errEl, msg){
  if(msg){ input.setAttribute('aria-invalid','true'); errEl.textContent=msg; errEl.hidden=false; }
  else{ input.removeAttribute('aria-invalid'); errEl.textContent=''; errEl.hidden=true; }
}

function timeAgo(iso){
  const s=Math.round((Date.now()-new Date(iso).getTime())/1000);
  if(s<45) return 'just now';
  const m=Math.round(s/60); if(m<60) return m+' min ago';
  const h=Math.round(m/60); if(h<24) return h+' h ago';
  return new Date(iso).toLocaleDateString();
}

let _ac;
function beep(){try{_ac=_ac||new (window.AudioContext||window.webkitAudioContext)();for(let i=0;i<3;i++){const o=_ac.createOscillator(),g=_ac.createGain();o.connect(g);g.connect(_ac.destination);o.frequency.value=880;g.gain.value=.15;o.start(_ac.currentTime+i*.35);o.stop(_ac.currentTime+i*.35+.2)}}catch(e){}}
