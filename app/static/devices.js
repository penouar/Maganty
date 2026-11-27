// Maganty devices: one renderer for the watch, the patient phone and the caregiver phone.
// Used by demo.html (all three side by side) and by the standalone patient / caregiver / simulator pages.
// The backend is the source of truth; this file only draws its state and sends the user's taps.

const PK = 'maganty_token_patient', CK = 'maganty_token_caregiver';

/* ------------------------------------------------------------------ copy */
const COPY = {
en:{and:' and ',yourCg:'your caregivers',mon:'Monitoring on',pausedT:'Monitoring paused',idle:'All calm',idleS:'Your heart is steady.',
 unusual:'Unusual reading',unusualS:'We are keeping an eye on it.',dont:"I don’t feel well",pause:'Pause monitoring',pauseShort:'⏸ Pause',resume:'Resume',
 pausedS:'Alerts are off until you resume.',sos:'Emergency 15',stopQ:"Stop, I’m OK",qn:'Question {n} of {m}',
 ask:'Tell {c}?',askS:'They get your location right away.',yes:'Yes, tell them',no:'Not now',
 wait:'Message sent to {c}',waitS:'No answer? 15 is called in',emg:'Calling 15 in',emgS:'Tap stop to cancel.',stop:'Stop',
 calling:'Calling 15…',callingS:'Stay where you are.',come:'{c} is coming',comeMany:'{c} are coming',comeS:'Stay seated and breathe slowly.',
 called:'15 has been called',calledS:'Stay seated. Your caregivers have your location.',callFail:'Couldn’t reach 15',callFailS:'Your caregivers got an SMS with your location.',
 fine:'You’re okay',fineS:'Nobody was notified.',stopped:'Check-in stopped',cancelled:'Alert cancelled',cancelledS:'Logged as a false alarm.',
 doc:'Nothing urgent',docS:'Mention it to your doctor next time.',declined:'OK, nobody was told',declinedS:'Tap “I don’t feel well” if you need help.',okb:'OK',
 cIdle:'{p} is calm',cOdd:'Unusual reading for {p}',cOddS:'Maganty is checking in with {p}.',cIdleS:'Heart rate steady.',cPaused:'{p} paused monitoring',cPausedS:'No alerts until it is resumed.',cAl:'{p} needs you',
 wt:'Why you’re alerted',loc:'Location',openMap:'Open in Maps ↗',noLoc:'Location not shared',med:'Medical',cd:'Not confirmed? 15 is called in',
 cGo:'I’m coming',cCallP:'Call {p}',cCome:'You’re on your way',cComeS:'{p} has been told.',cCalled:'15 was called for {p}',cCalling:'Calling 15 for {p}…',
 cCancel:'{p} stopped the alert',cCancelS:'No help needed.',cClosed:'Alert closed',cOther:'Another caregiver is on the way',
 wHigh:'High heart rate: {n} bpm',wLow:'Low heart rate: {n} bpm',wO2:'Low oxygen: {n}%',wManual:'{p} tapped “I don’t feel well”',
 wSos:'{p} pressed Emergency',wNoAns:'{p} did not answer',wUnsure:'Unclear situation',wLate:'Nobody confirmed in time',
 a_chest:'Chest discomfort',a_dizzy:'Dizzy',a_cant_breathe:'Trouble breathing',a_need_help:'Asked for help',a_not_sure:'Not sure how they feel',a_fine:'Feels fine',
 ex_yes:'Just made an effort',ex_no:'No recent effort',rest_yes:'Still there at rest',rest_no:'Settled with rest',med_yes:'Medicine taken today',med_no:'Medicine not taken today',
 pReading:'⌚ Watch reading',pManual:'✋ I don’t feel well',pReset:'↺ Reset',pResetC:'Erase all? Tap again',pSkip:'⏩ Skip wait',pMsgs:'✉ Messages',
 hr:'Heart rate (bpm)',ox:'Oxygen (%)',send:'Send',hint:'Abnormal: above 120 or below 40 bpm, or oxygen below 92%.',
 errHr:'Heart rate must be 20–250.',errOx:'Oxygen must be 50–100.',normal:'{h} bpm, {o}%: normal. No check-in.',pausedToast:'Monitoring is paused: no check-in.',
 resetDone:'Fresh demo ready.',noMsgs:'Nothing sent yet.',lWatch:'Watch',lPhone:'{p}’s phone',sound:'Sound',lang:'Language',noReading:'No reading yet',signOut:'Sign out'},
fr:{and:' et ',yourCg:'vos proches',mon:'Suivi actif',pausedT:'Suivi en pause',idle:'Tout est calme',idleS:'Votre cœur est stable.',
 unusual:'Mesure inhabituelle',unusualS:'Nous restons attentifs.',dont:'Je ne me sens pas bien',pause:'Mettre le suivi en pause',pauseShort:'⏸ Pause',resume:'Reprendre',
 pausedS:'Les alertes sont coupées jusqu’à la reprise.',sos:'Urgence 15',stopQ:'Stop, ça va',qn:'Question {n} sur {m}',
 ask:'Prévenir {c} ?',askS:'Ils reçoivent votre position tout de suite.',yes:'Oui, prévenir',no:'Pas maintenant',
 wait:'Message envoyé à {c}',waitS:'Sans réponse, appel au 15 dans',emg:'Appel au 15 dans',emgS:'Appuyez sur stop pour annuler.',stop:'Stop',
 calling:'Appel du 15…',callingS:'Restez où vous êtes.',come:'{c} arrive',comeMany:'{c} arrivent',comeS:'Restez assise, respirez lentement.',
 called:'Le 15 a été appelé',calledS:'Restez assise. Vos proches ont votre position.',callFail:'Impossible de joindre le 15',callFailS:'Vos proches ont reçu un SMS avec votre position.',
 fine:'Ça va',fineS:'Personne n’a été prévenu.',stopped:'Vérification arrêtée',cancelled:'Alerte annulée',cancelledS:'Enregistrée comme fausse alerte.',
 doc:'Rien d’urgent',docS:'Parlez-en à votre médecin.',declined:'D’accord, personne n’est prévenu',declinedS:'Appuyez sur « Je ne me sens pas bien » si besoin.',okb:'OK',
 cIdle:'{p} est calme',cOdd:'Mesure inhabituelle pour {p}',cOddS:'Maganty vérifie auprès de {p}.',cIdleS:'Rythme stable.',cPaused:'{p} a mis le suivi en pause',cPausedS:'Pas d’alerte jusqu’à la reprise.',cAl:'{p} a besoin de vous',
 wt:'Pourquoi cette alerte',loc:'Position',openMap:'Ouvrir dans Maps ↗',noLoc:'Position non partagée',med:'Médical',cd:'Sans confirmation, appel au 15 dans',
 cGo:'J’arrive',cCallP:'Appeler {p}',cCome:'Vous êtes en route',cComeS:'{p} a été prévenue.',cCalled:'Le 15 a été appelé pour {p}',cCalling:'Appel du 15 pour {p}…',
 cCancel:'{p} a arrêté l’alerte',cCancelS:'Pas besoin d’aide.',cClosed:'Alerte terminée',cOther:'Un autre proche est en route',
 wHigh:'Rythme élevé : {n} bpm',wLow:'Rythme lent : {n} bpm',wO2:'Oxygène bas : {n} %',wManual:'{p} ne se sent pas bien',
 wSos:'{p} a appuyé sur Urgence',wNoAns:'{p} n’a pas répondu',wUnsure:'Situation incertaine',wLate:'Personne n’a confirmé à temps',
 a_chest:'Gêne dans la poitrine',a_dizzy:'Vertiges',a_cant_breathe:'Respire difficilement',a_need_help:'A demandé de l’aide',a_not_sure:'Ne sait pas',a_fine:'Se sent bien',
 ex_yes:'Vient de faire un effort',ex_no:'Pas d’effort récent',rest_yes:'Persiste au repos',rest_no:'Passe au repos',med_yes:'Médicament pris aujourd’hui',med_no:'Médicament non pris aujourd’hui',
 pReading:'⌚ Lecture montre',pManual:'✋ Je ne me sens pas bien',pReset:'↺ Réinitialiser',pResetC:'Tout effacer ? Appuyez encore',pSkip:'⏩ Passer l’attente',pMsgs:'✉ Messages',
 hr:'Rythme (bpm)',ox:'Oxygène (%)',send:'Envoyer',hint:'Anormal : plus de 120 ou moins de 40 bpm, ou oxygène sous 92 %.',
 errHr:'Le rythme doit être entre 20 et 250.',errOx:'L’oxygène doit être entre 50 et 100.',normal:'{h} bpm, {o} % : normal. Pas de vérification.',pausedToast:'Suivi en pause : pas de vérification.',
 resetDone:'Nouvelle démo prête.',noMsgs:'Rien n’a été envoyé.',lWatch:'Montre',lPhone:'Téléphone de {p}',sound:'Son',lang:'Langue',noReading:'Pas encore de mesure',signOut:'Se déconnecter'},
darija:{and:' و ',yourCg:'المقربين',mon:'المراقبة خدامة',pausedT:'المراقبة موقوفة',idle:'كلشي هادي',idleS:'قلبك مستقر.',
 unusual:'قراية ماشي عادية',unusualS:'كنتبعو الحالة.',dont:'ما حاسش براسي مزيان',pause:'وقف المراقبة',pauseShort:'⏸ وقف',resume:'رجع المراقبة',
 pausedS:'التنبيهات موقوفة حتى ترجعها.',sos:'طوارئ 15',stopQ:'وقف، أنا لاباس',qn:'سؤال {n} من {m}',
 ask:'نعلمو {c}؟',askS:'غادي توصلهم بلاصتك دابا.',yes:'إيه، علمهم',no:'ماشي دابا',
 wait:'تصيفط الميساج لـ {c}',waitS:'إلا ما جاوبوش، كنعيطو للـ15 فـ',emg:'كنعيطو للـ15 فـ',emgS:'كليكي على وقف باش تلغي.',stop:'وقف',
 calling:'كنعيطو للـ15…',callingS:'بقا فبلاصتك.',come:'{c} فالطريق عندك',comeMany:'{c} فالطريق عندك',comeS:'بقاي جالسة وتنفسي بشوية.',
 called:'تعيط للـ15',calledS:'بقاي جالسة. المقربين عندهم بلاصتك.',callFail:'ما قدرناش نعيطو للـ15',callFailS:'المقربين وصلهم SMS فيه بلاصتك.',
 fine:'الحمد لله، لاباس',fineS:'ما تعلم حتى واحد.',stopped:'تحبس الفحص',cancelled:'تلغى التنبيه',cancelledS:'تسجل كإنذار خاطئ.',
 doc:'ماكاين والو مستعجل',docS:'المرة الجاية قولها للطبيب.',declined:'واخا، ما تعلم حتى واحد',declinedS:'كليكي على «ما حاسش براسي مزيان» إلا احتجتي.',okb:'واخا',
 cIdle:'كلشي هادي عند {p}',cOdd:'قراية ماشي عادية عند {p}',cOddS:'Maganty كيتواصل مع {p} دابا.',cIdleS:'دقات القلب مستقرة.',cPaused:'المراقبة ديال {p} موقوفة',cPausedS:'ما كاين تنبيهات حتى ترجع.',cAl:'{p} محتاجاك',
 wt:'علاش توصلتي بالتنبيه',loc:'الموقع',openMap:'حل فالخريطة ↗',noLoc:'الموقع ما متشاركش',med:'طبي',cd:'إلا ما أكدتيش، كنعيطو للـ15 فـ',
 cGo:'غادي نجي دابا',cCallP:'عيط لـ {p}',cCome:'راك فالطريق',cComeS:'وصل الخبر لـ {p}.',cCalled:'تعيط للـ15 على {p}',cCalling:'كنعيطو للـ15 على {p}…',
 cCancel:'التنبيه تحبس من طرف {p}',cCancelS:'ما محتاجينش مساعدة.',cClosed:'التنبيه سالا',cOther:'واحد آخر من المقربين فالطريق',
 wHigh:'دقات القلب طالعة: {n}',wLow:'دقات القلب نازلة: {n}',wO2:'الأوكسجين ناقص: {n}%',wManual:'«ما حاسش براسي مزيان» من {p}',
 wSos:'الطوارئ من {p}',wNoAns:'ما كاينش جواب من {p}',wUnsure:'الحالة ماشي واضحة',wLate:'حتى واحد ما أكد فالوقت',
 a_chest:'ألم فالصدر',a_dizzy:'دوخة',a_cant_breathe:'صعوبة فالتنفس',a_need_help:'طلب المساعدة',a_not_sure:'الجواب: ما عرفتش',a_fine:'لاباس',
 ex_yes:'كان مجهود قبل شوية',ex_no:'ما كانش مجهود',rest_yes:'مازال كاين فالراحة',rest_no:'مشا مع الراحة',med_yes:'الدوا تاخد اليوم',med_no:'الدوا ما تاخدش اليوم',
 pReading:'⌚ قراية الساعة',pManual:'✋ ما حاسش براسي مزيان',pReset:'↺ عاود',pResetC:'نمسحو كلشي؟ كليكي مرة أخرى',pSkip:'⏩ دوز الانتظار',pMsgs:'✉ الميساجات',
 hr:'دقات القلب (bpm)',ox:'الأوكسجين (%)',send:'صيفط',hint:'ماشي عادي: فوق 120 ولا تحت 40، ولا أوكسجين تحت 92%.',
 errHr:'دقات القلب خاصها تكون بين 20 و 250.',errOx:'الأوكسجين خاصو يكون بين 50 و 100.',normal:'{h} bpm، {o}%: عادي. ما كاين فحص.',pausedToast:'المراقبة موقوفة: ما كاين فحص.',
 resetDone:'ديمو جديد واجد.',noMsgs:'ما تصيفط والو.',lWatch:'الساعة',lPhone:'تيليفون {p}',sound:'الصوت',lang:'اللغة',noReading:'ما كاينش قراية بعد',signOut:'خروج'}};

const UI = {
  lang: store('maganty_lang') || 'darija',
  sound: store('maganty_sound') !== 'off',
  dismissed: new Set(JSON.parse(store('maganty_dismissed') || '[]')),
};
function tr(k, o = {}) { const s = (COPY[UI.lang] || COPY.en)[k] ?? COPY.en[k] ?? k; return s.replace(/\{(\w+)\}/g, (_, x) => o[x] ?? ''); }
function names(list) {
  if (!list || !list.length) return tr('yourCg');
  return list.length === 1 ? list[0] : list.slice(0, -1).join(', ') + tr('and') + list[list.length - 1];
}
function setLang(l) {
  UI.lang = l; store('maganty_lang', l);
  document.documentElement.lang = l === 'darija' ? 'ar' : l;
  window.OFFLINE_TEXT = { en: "Can't reach the server. Retrying…", fr: 'Serveur injoignable. Nouvel essai…', darija: 'السيرفر ما كيجاوبش. كنعاودو…' }[l];
}
function dismiss(key) { UI.dismissed.add(key); store('maganty_dismissed', JSON.stringify([...UI.dismissed].slice(-50))); }
setLang(UI.lang);

/* ------------------------------------------------------------------ heart graph (shared) */
const HEART = { hist: Array(40).fill(72), target: 72, value: null, paused: false };
function heartFrom(reading, paused) {
  HEART.paused = !!paused;
  if (reading) { HEART.value = reading.heart_rate; HEART.target = reading.heart_rate; }
}
setInterval(() => {
  if (HEART.paused) return drawHeart();
  const l = HEART.hist[HEART.hist.length - 1];
  HEART.hist.push(l + (HEART.target - l) * .25 + (Math.random() * 4 - 2)); HEART.hist.shift(); drawHeart();
}, 1000);
function drawHeart() {
  const y = v => (58 - (Math.min(170, Math.max(30, v)) - 30) / 140 * 54).toFixed(1);
  const d = HEART.hist.map((v, i) => (i ? 'L' : 'M') + (i / (HEART.hist.length - 1) * 200).toFixed(1) + ' ' + y(v)).join('');
  document.querySelectorAll('.gl').forEach(e => e.setAttribute('d', HEART.paused ? 'M0 50L200 50' : d));
  document.querySelectorAll('.ga').forEach(e => e.setAttribute('d', HEART.paused ? '' : d + 'L200 60L0 60Z'));
  document.querySelectorAll('.hrn').forEach(e => { e.textContent = HEART.paused || HEART.value == null ? '--' : HEART.value; });
}

/* ------------------------------------------------------------------ countdowns */
const CD = {};
function cdSet(key, secs) {
  if (secs == null) return;
  const c = CD[key], deadline = Date.now() + secs * 1000;
  CD[key] = { deadline, total: c ? Math.max(c.total, secs, 1) : Math.max(secs, 1) };
}
function cdTick() {
  document.querySelectorAll('[data-cd]').forEach(e => {
    const c = CD[e.dataset.cd]; if (!c) return;
    const s = Math.max(0, Math.ceil((c.deadline - Date.now()) / 1000));
    if (e.classList.contains('tbar')) e.firstElementChild.style.width = Math.min(100, s / c.total * 100) + '%';
    else e.textContent = s + (e.dataset.unit || '');
  });
}
setInterval(cdTick, 250);

/* ------------------------------------------------------------------ small html helpers */
const B = (cls, label, act, arg = '', extra = '') =>
  `<button type="button" class="dbtn ${cls}" data-act="${act}" data-arg="${esc(arg)}" ${extra}>${label}</button>`;
const SOS = () => `<button type="button" class="sos" data-act="sos">${tr('sos')}</button>`;
const G = () => '<svg class="g" viewBox="0 0 200 60" preserveAspectRatio="none" aria-hidden="true"><path class="ga"/><path class="gl"/></svg>';
const NUM = c => `<div class="num ${c || ''}" dir="ltr" role="img" aria-label="heart rate"><span class="hrn">--</span><small>bpm</small></div>`;
const TB = key => `<div class="tbar" data-cd="${key}" aria-hidden="true"><i style="width:100%"></i></div>`;
const CDN = (key, unit = '') => `<span data-cd="${key}" data-unit="${unit}"></span>`;
const MAP = () => '<svg viewBox="0 0 280 90" width="100%" style="border-radius:12px;display:block" aria-hidden="true"><rect width="280" height="90" fill="#dbe7f1"/><path d="M0 55H280M0 20H280M60 0V90M165 0V90M235 0V90M0 86L280 6" stroke="#fff" stroke-width="7" fill="none"/><circle cx="165" cy="55" r="22" fill="rgba(229,72,77,.22)"/><circle cx="165" cy="55" r="8" fill="#e5484d" stroke="#fff" stroke-width="3"/></svg>';
function paint(el, html, bad) {
  el.dir = UI.lang === 'darija' ? 'rtl' : 'ltr';
  el.classList.toggle('bad', !!bad);
  if (el._html !== html) { el.innerHTML = html; el._html = html; drawHeart(); cdTick(); }
}

/* ------------------------------------------------------------------ patient model */
function patientView(S) {
  const a = S && S.alert;
  if (!S) return { kind: 'loading' };
  if (!a || (a.state === 'closed' && UI.dismissed.has('p' + a.alert_id))) return { kind: 'idle' };
  if (a.state === 'asking' && a.question) return { kind: 'asking', a, q: a.question };
  if (a.state === 'awaiting_approval') return { kind: 'approve', a };
  if (a.state === 'awaiting_caregiver') return { kind: 'waiting', a };
  if (a.state === 'cancel_window') return { kind: 'cancel', a };
  if (a.state === 'calling') return { kind: 'calling', a };
  const acts = a.actions || [], call = acts.find(x => x.tool === 'place_call'), cg = acts.find(x => x.tool === 'send_caregiver_alert');
  let r = 'msg';
  if (a.acknowledged_by && a.acknowledged_by.length) r = 'come';
  else if (a.outcome === 'emergency') r = call && call.status === 'sent' ? 'called' : call && call.status === 'failed' ? 'callFail' : 'msg';
  else if (a.outcome === 'false_alarm') r = a.stop_reason === 'patient_stopped' ? 'stopped' : acts.some(x => x.status === 'cancelled') ? 'cancelled' : 'fine';
  else if (a.outcome === 'need_doctor') r = 'doc';
  else if (cg && cg.status === 'declined') r = 'declined';
  return { kind: 'result', a, r };
}
const ALERTING = { asking: 1, approve: 1, waiting: 1, cancel: 1, calling: 1 };
function resultText(v, S) {
  const a = v.a;
  switch (v.r) {
    case 'come': return [tr(a.acknowledged_by.length > 1 ? 'comeMany' : 'come', { c: names(a.acknowledged_by) }), tr('comeS')];
    case 'called': return [tr('called'), tr('calledS')];
    case 'callFail': return [tr('callFail'), tr('callFailS')];
    case 'stopped': return [tr('stopped'), tr('fineS')];
    case 'cancelled': return [tr('cancelled'), tr('cancelledS')];
    case 'fine': return [tr('fine'), tr('fineS')];
    case 'doc': return [tr('doc'), tr('docS')];
    case 'declined': return [tr('declined'), tr('declinedS')];
    default: return [a.message || tr('idle'), ''];
  }
}
function choicesHtml(q, watch) {
  const btns = q.choices.map(c => B('', esc(c.label), 'answer', c.value)).join('');
  return q.choices.length > 3 || watch ? `<div class="row2">${btns}</div>` : btns;
}
function renderPatient(el, S) {
  const v = patientView(S), p = esc((S && S.patient_name) || 'Aalia');
  if (v.kind === 'loading') return paint(el, '<div class="skel"></div>');
  const top = `<div class="top"><b>${p}</b><span>${S.paused ? tr('pausedT') : tr('mon')}</span></div>`;
  let mid = '', bot = '';
  const key = v.a ? 'a' + v.a.alert_id + v.kind : '';
  if (v.a && v.a.seconds_left != null) cdSet(key, v.a.seconds_left);
  if (v.kind === 'idle') {
    const odd = S.color === 'orange' && !S.paused;
    mid = NUM() + G() + `<div class="q m">${S.paused ? tr('pausedT') : odd ? tr('unusual') : tr('idle')}</div>
          <div class="sub">${S.paused ? tr('pausedS') : odd ? tr('unusualS') : S.latest_reading ? tr('idleS') : tr('noReading')}</div>`;
    bot = S.paused ? B('pri', tr('resume'), 'pause', 'false') : B('pri', tr('dont'), 'manual') + `<button type="button" class="lnk" data-act="pause" data-arg="true">${tr('pause')}</button>`;
  } else if (v.kind === 'asking') {
    mid = NUM('s') + `<div class="q" dir="auto">${esc(v.q.text)}</div><span class="sr-only">${tr('qn', { n: v.q.number, m: S.max_questions })}</span>` + TB(key);
    bot = choicesHtml(v.q) + SOS() + `<button type="button" class="lnk" data-act="stopQ">${tr('stopQ')}</button>`;
  } else if (v.kind === 'approve') {
    mid = NUM('s') + `<div class="q">${esc(tr('ask', { c: names(S.caregivers) }))}</div><div class="sub">${tr('askS')}</div>` + TB(key);
    bot = B('pri', tr('yes'), 'approve', 'true') + B('', tr('no'), 'approve', 'false') + SOS();
  } else if (v.kind === 'waiting') {
    mid = NUM('s') + `<div class="q">${esc(tr('wait', { c: names(S.caregivers) }))}</div><div class="sub">${tr('waitS')}</div>
          <div class="num" style="color:var(--d-bad)"><span style="font-size:44px;font-weight:700">${CDN(key)}</span></div>` + TB(key);
    bot = SOS();
  } else if (v.kind === 'cancel') {
    mid = `<div class="q">${tr('emg')}</div><div class="big">${CDN(key)}</div><div class="sub">${tr('emgS')}</div>`;
    bot = B('pri', tr('stop'), 'cancel');
  } else if (v.kind === 'calling') {
    mid = `<div class="q">${tr('calling')}</div><div class="sub">${tr('callingS')}</div>`;
  } else {
    const [t1, t2] = resultText(v, S);
    mid = (['fine', 'stopped', 'cancelled'].includes(v.r) ? NUM() + G() : '') + `<div class="q" dir="auto">${esc(t1)}</div>${t2 ? `<div class="sub">${esc(t2)}</div>` : ''}`;
    bot = B('pri', tr('okb'), 'dismiss');
  }
  paint(el, top + `<div class="mid">${mid}</div><div class="bot">${bot}</div>`, ALERTING[v.kind] || (v.kind === 'result' && ['called', 'callFail'].includes(v.r)));
  return v;
}
function renderWatch(el, S) {
  const v = patientView(S);
  if (v.kind === 'loading') return paint(el, '');
  const key = v.a ? 'a' + v.a.alert_id + v.kind : '';
  const vo = UI.sound && ALERTING[v.kind] ? '<div class="wv" aria-hidden="true"><i></i><i></i><i></i><i></i></div>' : '';
  let h;
  if (v.kind === 'idle') h = NUM() + G() + (S.paused ? B('pri', tr('resume'), 'pause', 'false') : `<button type="button" class="lnk" data-act="pause" data-arg="true">${tr('pauseShort')}</button>`);
  else if (v.kind === 'asking') h = `<div class="q" dir="auto">${esc(v.q.text)}</div>${vo}<div class="tm">${CDN(key, 's')}</div>` + choicesHtml(v.q, true) + SOS();
  else if (v.kind === 'approve') h = `<div class="q">${esc(tr('ask', { c: names(S.caregivers) }))}</div>${vo}<div class="tm">${CDN(key, 's')}</div><div class="row2">${B('pri', tr('okb'), 'approve', 'true')}${B('', tr('no'), 'approve', 'false')}</div>` + SOS();
  else if (v.kind === 'waiting') h = `<div class="q">${esc(tr('wait', { c: names(S.caregivers) }))}</div>${vo}<div class="tm">${CDN(key, 's')}</div>` + SOS();
  else if (v.kind === 'cancel') h = `<div class="q">${tr('emg')}</div><div class="big">${CDN(key)}</div>` + B('pri', tr('stop'), 'cancel');
  else if (v.kind === 'calling') h = `<div class="q">${tr('calling')}</div>${vo}`;
  else h = `<div class="q" dir="auto">${esc(resultText(v, S)[0])}</div>` + B('pri', tr('okb'), 'dismiss');
  paint(el, h, ALERTING[v.kind] || (v.kind === 'result' && ['called', 'callFail'].includes(v.r)));
}

/* ------------------------------------------------------------------ patient controller */
const Patient = {
  S: null, busy: false, spoken: '', views: [],
  attach(el, kind) { this.views.push({ el, kind }); el.addEventListener('click', e => { const b = e.target.closest('[data-act]'); if (b) this.act(b.dataset.act, b.dataset.arg, b); }); },
  render() {
    let v;
    this.views.forEach(x => { if (x.kind === 'watch') renderWatch(x.el, this.S); else v = renderPatient(x.el, this.S); });
    if (this.S) heartFrom(this.S.latest_reading, this.S.paused);
    this.say(v || patientView(this.S));
    if (this.onRender) this.onRender(this.S);
  },
  say(v) {
    if (!v || !this.S || !window.speechSynthesis) return;
    const S = this.S;
    const text = v.kind === 'asking' ? v.q.text : v.kind === 'approve' ? tr('ask', { c: names(S.caregivers) }) : v.kind === 'waiting' ? tr('wait', { c: names(S.caregivers) })
      : v.kind === 'cancel' ? tr('emg') : v.kind === 'calling' ? tr('calling') : v.kind === 'result' ? resultText(v, S)[0] : '';
    const key = UI.lang + '|' + text;
    if (!text || key === this.spoken) { if (!text) this.spoken = ''; return; }
    this.spoken = key;
    if (!UI.sound) return;
    const u = new SpeechSynthesisUtterance(text); u.lang = { en: 'en-US', fr: 'fr-FR', darija: 'ar-MA' }[UI.lang];
    speechSynthesis.cancel(); speechSynthesis.speak(u);
  },
  async poll() {
    if (!store(PK) || this.busy) return;
    try { this.S = await api('/alerts/state', {}, PK); this.render(); }
    catch (e) { if (e.message === 'auth' && this.onAuth) this.onAuth(); }
  },
  async act(name, arg, btn) {
    if (this.busy) return;
    const a = this.S && this.S.alert;
    if (name === 'dismiss') { if (a) dismiss('p' + a.alert_id); return this.render(); }
    this.busy = true;
    this.views.forEach(x => x.el.querySelectorAll('button').forEach(b => { b.disabled = true; }));
    try {
      let r;
      if (name === 'answer') r = await api(`/alerts/${a.alert_id}/answer`, { method: 'POST', body: { qa_id: a.question.qa_id, answer: arg } }, PK);
      else if (name === 'stopQ') r = await api(`/alerts/${a.alert_id}/stop`, { method: 'POST' }, PK);
      else if (name === 'approve') r = await api(`/alerts/${a.alert_id}/approve`, { method: 'POST', body: { approve: arg === 'true' } }, PK);
      else if (name === 'cancel') r = await api(`/alerts/${a.alert_id}/cancel`, { method: 'POST' }, PK);
      else if (name === 'sos') r = await this.ensureReading(() => api('/alerts/sos', { method: 'POST' }, PK));
      else if (name === 'manual') await this.ensureReading(() => api('/alerts/manual', { method: 'POST' }, PK));
      else if (name === 'pause') await api('/me/monitoring', { method: 'PUT', body: { paused: arg === 'true' } }, PK);
      if (r && r.language) this.S = r;
    } catch (e) {
      if (e.message === 'auth') { if (this.onAuth) this.onAuth(); }
      else if (e.message !== 'offline') toast(e.message, 'error');
    }
    this.busy = false;
    this.views.forEach(x => { x.el._html = null; });
    await this.poll();
  },
  async ensureReading(fn) {
    try { return await fn(); }
    catch (e) {
      if (!/No reading/.test(e.message)) throw e;
      await api('/simulator/reading', { method: 'POST', body: { heart_rate: 72, oxygen: 97, latitude: 33.5731, longitude: -7.5898 } }, PK);
      return await fn();
    }
  },
};

/* ------------------------------------------------------------------ caregiver model + controller */
function whyBullets(d) {
  const p = d.patient.name, out = [], hr = d.readings.heart_rate, o2 = d.readings.oxygen;
  if (d.trigger_source === 'sos') out.push(tr('wSos', { p }));
  else if (d.trigger_source === 'manual') out.push(tr('wManual', { p }));
  if (o2 < 92) out.push(tr('wO2', { n: o2 }));
  if (hr > 120) out.push(tr('wHigh', { n: hr })); else if (hr < 40) out.push(tr('wLow', { n: hr }));
  const map = { how_feel: 'a_', exertion: 'ex_', persists_at_rest: 'rest_', medicine: 'med_' };
  d.symptoms.forEach(s => {
    const k = (map[s.key] || '') + s.answer;
    out.push(map[s.key] && COPY.en[k] ? tr(k) : `“${s.answer}”`);
  });
  if (d.stop_reason === 'no_answer') out.push(tr('wNoAns', { p }));
  if (d.uncertain) out.push(tr('wUnsure'));
  if (d.escalated && d.trigger_source !== 'sos') out.push(tr('wLate'));
  return out;
}
function renderCaregiver(el, C) {
  if (!C.loaded) return paint(el, '<div class="skel"></div>');
  const me = esc(C.me || ''), P = C.patient, d = C.detail;
  const p = esc((d && d.patient.name) || (P && P.name) || '');
  const top = `<div class="top"><b>${me}</b><span>${P && P.paused ? tr('pausedT') : ''}</span></div>`;
  let mid, bot = '', bad = false, scroll = false;
  const why = () => `<div class="box"><b>${tr('wt')}</b>${whyBullets(d).map(x => `<div>• ${esc(x)}</div>`).join('')}${d.medical_context && d.medical_context.length ? `<div class="sub" style="font-size:13px">${tr('med')}: ${d.medical_context.map(m => esc(m.item)).join(' · ')}</div>` : ''}</div>`;
  const loc = () => d.location ? `<div class="box"><b>${tr('loc')}</b>${MAP()}<a href="${esc(d.location.map_url)}" target="_blank" rel="noopener">${tr('openMap')}</a></div>` : `<div class="box"><b>${tr('loc')}</b><span class="sub">${tr('noLoc')}</span></div>`;
  const callBtn = () => `<a class="dbtn" href="tel:${esc(d.patient.phone)}">${esc(tr('cCallP', { p: d.patient.name }))}</a>`;
  if (!d) {
    const r = P && P.latest_reading, odd = r && !P.paused && (r.heart_rate > 120 || r.heart_rate < 40 || r.oxygen < 92);
    const pn = (P && P.name) || '';
    bad = !!odd;
    mid = NUM() + G() + `<div class="q m">${esc(P && P.paused ? tr('cPaused', { p: pn }) : odd ? tr('cOdd', { p: pn }) : tr('cIdle', { p: pn }))}</div>
          <div class="sub">${esc(P && P.paused ? tr('cPausedS') : odd ? tr('cOddS', { p: pn }) : r ? tr('cIdleS') : tr('noReading'))}</div>`;
  } else {
    const st = d.status || {}, mine = st.acknowledged_by_me, key = 'c' + d.alert_id;
    if (d.seconds_left != null) cdSet(key, d.seconds_left);
    if (mine) { mid = NUM() + G() + `<div class="q">${tr('cCome')}</div><div class="sub">${esc(tr('cComeS', { p: d.patient.name }))}</div>`; bot = callBtn() + (d.state === 'closed' ? B('', tr('okb'), 'dismiss') : ''); }
    else if (d.state !== 'closed') {
      bad = true; scroll = true;
      const head = d.state === 'calling' ? tr('cCalling', { p: d.patient.name }) : tr('cAl', { p: d.patient.name });
      mid = `<div class="q m">${esc(head)}</div>` + why() + loc() + (d.seconds_left != null ? `<div class="tm">${tr('cd')} ${CDN(key, 's')}</div>` : '');
      bot = (d.status ? B('pri', tr('cGo'), 'confirm') : '') + callBtn();
    } else if (d.call_status === 'sent' || d.call_status === 'failed') {
      bad = true; scroll = true;
      mid = `<div class="q m">${esc(tr('cCalled', { p: d.patient.name }))}</div>` + why() + loc(); bot = callBtn() + B('', tr('okb'), 'dismiss');
    } else if (d.outcome === 'false_alarm') { mid = NUM() + G() + `<div class="q m">${esc(tr('cCancel', { p: d.patient.name }))}</div><div class="sub">${tr('cCancelS')}</div>`; bot = B('', tr('okb'), 'dismiss'); }
    else if (st.value === 'acknowledged') { mid = `<div class="q m">${tr('cOther')}</div>` + why(); bot = callBtn() + B('', tr('okb'), 'dismiss'); scroll = true; }
    else { mid = `<div class="q m">${tr('cClosed')}</div>` + why(); bot = B('', tr('okb'), 'dismiss'); scroll = true; }
  }
  paint(el, top + `<div class="mid${scroll ? ' scroll' : ''}">${mid}</div><div class="bot">${bot}</div>`, bad);
}
const Caregiver = {
  C: { loaded: false }, known: null, el: null, busy: false, n: 0,
  attach(el) { this.el = el; el.addEventListener('click', e => { const b = e.target.closest('[data-act]'); if (b) this.act(b.dataset.act, b); }); },
  render() { if (this.el) renderCaregiver(this.el, this.C); if (this.useHeart && this.C.patient) heartFrom(this.C.patient.latest_reading, this.C.patient.paused); },
  async poll() {
    if (!store(CK) || this.busy) return;
    try {
      if (!this.C.me) { const m = await api('/auth/me', {}, CK); this.C.me = m.name; }
      { const ps = await api('/caregiver/patients', {}, CK); this.C.patient = ps[0] || null; }
      const list = await api('/caregiver/alerts', {}, CK);
      const ids = list.map(i => i.alert_id + ':' + i.category);
      if (this.known && ids.some(i => !this.known.includes(i))) beep();
      this.known = ids;
      const top = list[0];
      const recent = top && (top.state !== 'closed' || (Date.now() - new Date(top.time).getTime() < 15 * 60 * 1000)) && !UI.dismissed.has('c' + top.alert_id);
      this.C.detail = recent ? await api('/caregiver/alerts/' + top.alert_id, {}, CK) : null;
      this.C.loaded = true; this.render();
    } catch (e) { if (e.message === 'auth' && this.onAuth) this.onAuth(); }
  },
  async act(name, btn) {
    const d = this.C.detail; if (!d) return;
    if (name === 'dismiss') { dismiss('c' + d.alert_id); this.C.detail = null; this.el._html = null; return this.render(); }
    if (name !== 'confirm' || this.busy) return;
    this.busy = true; btn.disabled = true;
    try { this.C.detail = await api(`/caregiver/alerts/${d.alert_id}/confirm`, { method: 'POST' }, CK); }
    catch (e) { if (e.message !== 'offline') toast(e.message, 'error'); }
    this.busy = false; this.el._html = null; this.render(); if (Patient.views.length) Patient.poll();
  },
};

/* ------------------------------------------------------------------ demo tools (watch reading form, reset, messages) */
async function sendReading(h, o) {
  let r = await api('/simulator/reading', { method: 'POST', body: { heart_rate: h, oxygen: o, fast_forward: true, latitude: 33.5731, longitude: -7.5898 } }, PK);
  if (!r.triggered && r.abnormal_reason && !r.paused) {
    const st = await api('/alerts/state', {}, PK);
    if (!(st.alert && st.alert.state !== 'closed')) {   // 5-min cool-down after a false alarm (FR6): skip it in the demo
      await api('/simulator/skip?seconds=301', { method: 'POST' }, PK);
      r = await api('/simulator/reading', { method: 'POST', body: { heart_rate: h, oxygen: o, fast_forward: true, latitude: 33.5731, longitude: -7.5898 } }, PK);
    } else r.triggered = true;
  }
  return r;
}
async function ensureDemoLogin(key, email, role) {
  if (store(key)) {
    try { const me = await api('/auth/me', {}, key); if (me.role === role) return; } catch (e) { if (e.message === 'offline') return; }
    store(key, null);
  }
  try { await login(email, 'demo1234', key, role); } catch (e) { /* the page shows its sign-in form */ }
}
function msgsHtml(o) {
  return o.length ? o.slice().reverse().map(m => `<div class="m"><b>${m.type === 'call' ? '📞' : '✉'} ${esc(m.to)}</b>${m.error ? ' · ' + esc(m.error) : ''}<div>${esc(m.body)}</div></div>`).join('') : `<div class="m">${tr('noMsgs')}</div>`;
}
