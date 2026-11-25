function store(key, val){try{if(val===undefined)return localStorage.getItem(key);if(val===null)localStorage.removeItem(key);else localStorage.setItem(key,val)}catch(e){window.__mem=window.__mem||{};if(val===undefined)return window.__mem[key]||null;window.__mem[key]=val}}
async function api(path, opts={}, key){
  const token = store(key);
  const r = await fetch(path, {method:opts.method||'GET', headers:{'Content-Type':'application/json', ...(token?{Authorization:'Bearer '+token}:{})}, body: opts.body?JSON.stringify(opts.body):undefined});
  if(r.status===401){store(key,null); throw new Error('auth')}
  const data = r.status===204 ? null : await r.json().catch(()=>null);
  if(!r.ok) throw new Error((data&&(data.detail&&data.detail.toString()))||('HTTP '+r.status));
  return data;
}
async function login(email, password, key){
  const r = await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password})});
  const d = await r.json(); if(!r.ok) throw new Error(d.detail||'Login failed'); store(key,d.access_token); return d;
}
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
let _ac; function beep(){try{_ac=_ac||new (window.AudioContext||window.webkitAudioContext)();for(let i=0;i<3;i++){const o=_ac.createOscillator(),g=_ac.createGain();o.connect(g);g.connect(_ac.destination);o.frequency.value=880;g.gain.value=.15;o.start(_ac.currentTime+i*.35);o.stop(_ac.currentTime+i*.35+.2)}}catch(e){}}
