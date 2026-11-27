// Maganty devices: one renderer for the watch, the patient phone and the caregiver phone.
// Used by demo.html (all three side by side) and by the standalone patient / caregiver / simulator pages.
// The backend is the source of truth; this file only draws its state and sends the user's taps.

const PK = 'maganty_token_patient', CK = 'maganty_token_caregiver';

/* ------------------------------------------------------------------ copy */
const COPY = {
en:{and:' and ',
 speak:'Speak your answer',listening:'Listening…',stopListening:'Done',heard:'I heard:',sendV:'Send',retry:'Try again',autoSend:'Sending in',
 noVoice:'Voice answers are not available in this browser. Tap your answer.',noTts:'Questions cannot be read aloud in this browser.',
 voiceDenied:'The microphone is not allowed. Tap your answer.',notCaught:'I did not catch that. Try again or tap your answer.',
 speakPause:'Timer paused while you speak · {n}s of pause left',volume:'Volume',tutBtn:'❓ Tutorial',
 tutTitle:'Quick tour · about 1 minute',next:'Next',skip:'Skip',startUsing:'Start',
 tut1:'Colours',tut1s:'Green: all good. Orange: we are checking with you. Red: emergency.',
 tut2:'Stop',tut2s:'Doing sport? Tap “Stop, I’m OK” to end the questions.',
 tut3:'Yes / No',tut3s:'Answer with one tap. “Not sure” is always there.',
 tut4:'Cancel',tut4s:'Before 15 is called you have 10 seconds to cancel.',
 tut5:'Voice',tut5s:'Tap 🎤 and speak. You see what was understood before it is sent, and can try again.',
 what:'What to do now',gAtt:'Call {p}. If there is no answer, go to them or call 15. Then tap “I’m coming”.',gEm:'Emergency: 15 is being called. Call {p} and go to them if you can.',gLabel:'Guidance pending clinical review',
 nAtt:'{p} needs attention',nEm:'Emergency: {p}',nFail:'Call to 15 failed for {p}',nFailB:'The automatic call failed. Call 15 now.',openAlert:'Open alert',later:'Later',notesT:'Notifications',noNotes:'No notifications yet.',
 live:'Live',reconnecting:'Reconnecting…',back:'← Back',
 r_pressed_emergency:'pressed the emergency button',r_asked_for_help:'said they don’t feel well',r_low_oxygen:'low oxygen',r_unusual_heart_rate:'unusual heart reading',
 r_no_answer:'did not answer',r_not_sure:'unclear how they feel',r_emergency_symptom:'reported an emergency symptom',r_symptoms:'reported symptoms',r_no_caregiver_confirmed:'nobody confirmed in time',
 rs_not_delivered:'Not delivered',rs_delivered:'Delivered, not opened',rs_seen:'Opened, not confirmed',rs_acknowledged:'Confirmed',yourCg:'your caregivers',mon:'Monitoring on',pausedT:'Monitoring paused',idle:'All calm',idleS:'Your heart is steady.',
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
fr:{and:' et ',
 speak:'Répondre à voix haute',listening:'J’écoute…',stopListening:'Terminé',heard:'J’ai compris :',sendV:'Envoyer',retry:'Réessayer',autoSend:'Envoi dans',
 noVoice:'La réponse vocale n’est pas disponible dans ce navigateur. Touchez votre réponse.',noTts:'Les questions ne peuvent pas être lues à voix haute dans ce navigateur.',
 voiceDenied:'Le micro n’est pas autorisé. Touchez votre réponse.',notCaught:'Je n’ai pas compris. Réessayez ou touchez votre réponse.',
 speakPause:'Minuteur en pause pendant que vous parlez · {n} s de pause restantes',volume:'Volume',tutBtn:'❓ Tutoriel',
 tutTitle:'Visite rapide · environ 1 minute',next:'Suivant',skip:'Passer',startUsing:'Commencer',
 tut1:'Couleurs',tut1s:'Vert : tout va bien. Orange : on vérifie avec vous. Rouge : urgence.',
 tut2:'Stop',tut2s:'Vous faites du sport ? Touchez « Stop, ça va » pour arrêter les questions.',
 tut3:'Oui / Non',tut3s:'Répondez d’un seul geste. « Je ne sais pas » est toujours proposé.',
 tut4:'Annuler',tut4s:'Avant l’appel au 15, vous avez 10 secondes pour annuler.',
 tut5:'Voix',tut5s:'Touchez 🎤 et parlez. Vous voyez ce qui a été compris avant l’envoi, et pouvez réessayer.',
 what:'Que faire maintenant',gAtt:'Appelez {p}. Sans réponse, allez sur place ou appelez le 15. Puis appuyez sur « J’arrive ».',gEm:'Urgence : le 15 est appelé. Appelez {p} et allez sur place si possible.',gLabel:'Conseils en attente de validation clinique',
 nAtt:'{p} a besoin d’attention',nEm:'Urgence : {p}',nFail:'Échec de l’appel au 15 pour {p}',nFailB:'L’appel automatique a échoué. Appelez le 15 maintenant.',openAlert:'Ouvrir l’alerte',later:'Plus tard',notesT:'Notifications',noNotes:'Aucune notification.',
 live:'En direct',reconnecting:'Reconnexion…',back:'← Retour',
 r_pressed_emergency:'a appuyé sur Urgence',r_asked_for_help:'ne se sent pas bien',r_low_oxygen:'oxygène bas',r_unusual_heart_rate:'rythme cardiaque inhabituel',
 r_no_answer:'pas de réponse',r_not_sure:'état incertain',r_emergency_symptom:'symptôme d’urgence signalé',r_symptoms:'symptômes signalés',r_no_caregiver_confirmed:'personne n’a confirmé à temps',
 rs_not_delivered:'Non distribué',rs_delivered:'Reçu, pas ouvert',rs_seen:'Ouvert, pas confirmé',rs_acknowledged:'Confirmé',yourCg:'vos proches',mon:'Suivi actif',pausedT:'Suivi en pause',idle:'Tout est calme',idleS:'Votre cœur est stable.',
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
darija:{and:' و ',
 speak:'جاوب بالهضرة',listening:'كنسمع…',stopListening:'صافي',heard:'فهمت:',sendV:'صيفط',retry:'عاود',autoSend:'كيتصيفط من بعد',
 noVoice:'الجواب بالصوت ما خدامش فهاد المتصفح. كليكي على الجواب.',noTts:'هاد المتصفح ما يقدرش يقرا الأسئلة بالصوت.',
 voiceDenied:'الميكروفون ما عندوش الإذن. كليكي على الجواب.',notCaught:'ما فهمتش مزيان. عاود ولا كليكي على الجواب.',
 speakPause:'الوقت واقف حتى تسالي الهضرة · باقي {n} ث',volume:'الصوت',tutBtn:'❓ شرح',
 tutTitle:'شرح سريع · تقريبا دقيقة',next:'التالي',skip:'دوز',startUsing:'بدا',
 tut1:'الألوان',tut1s:'الخضر: كلشي مزيان. البرتقالي: كنسولوك. الحمر: حالة مستعجلة.',
 tut2:'وقف',tut2s:'كدير الرياضة؟ كليكي على «وقف، أنا لاباس» باش توقف الأسئلة.',
 tut3:'إيه / لا',tut3s:'جاوب بكليكة وحدة. «ما عرفتش» ديما كاينة.',
 tut4:'إلغاء',tut4s:'قبل ما نعيطو للـ15 عندك 10 ثواني باش تلغي.',
 tut5:'الصوت',tut5s:'كليكي على 🎤 وهضر. غادي تشوف شنو فهمنا قبل ما يتصيفط، وتقدر تعاود.',
 what:'شنو دير دابا',gAtt:'عيط لـ {p}. إلا ما كاينش جواب، سير للدار ولا عيط للـ15. من بعد كليكي على «غادي نجي دابا».',gEm:'طوارئ: كنعيطو للـ15. عيط لـ {p} وسير إلا قدرتي.',gLabel:'النصائح فانتظار المراجعة الطبية',
 nAtt:'تنبيه: {p}',nEm:'طوارئ: {p}',nFail:'العيطة للـ15 ما خدماتش ({p})',nFailB:'العيطة الأوتوماتيكية ما خدماتش. عيط للـ15 دابا.',openAlert:'حل التنبيه',later:'من بعد',notesT:'الإشعارات',noNotes:'ما كاين حتى إشعار.',
 live:'مباشر',reconnecting:'كنعاودو الاتصال…',back:'← رجوع',
 r_pressed_emergency:'تكليكا على الطوارئ',r_asked_for_help:'«ما حاسش براسي مزيان»',r_low_oxygen:'الأوكسجين ناقص',r_unusual_heart_rate:'دقات القلب ماشي عادية',
 r_no_answer:'ما كاينش جواب',r_not_sure:'الحالة ماشي واضحة',r_emergency_symptom:'عرض خطير',r_symptoms:'أعراض',r_no_caregiver_confirmed:'حتى واحد ما أكد فالوقت',
 rs_not_delivered:'ما وصلش',rs_delivered:'وصل، ما تحلش',rs_seen:'تحل، ما تأكدش',rs_acknowledged:'تأكد',yourCg:'المقربين',mon:'المراقبة خدامة',pausedT:'المراقبة موقوفة',idle:'كلشي هادي',idleS:'قلبك مستقر.',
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
  volume: Math.min(1, Math.max(0, +(store('maganty_volume') ?? 1))),
  tut: null,  // tutorial step (null = closed)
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

/* ------------------------------------------------------------------ speech (swappable)
   Two small interfaces. The Web Speech API is the free default; another provider only has to implement
   the same methods (supported, speak/cancel; supported, start/stop). Audio is never stored or sent. */
const LOCALES = { en: ['en-US'], fr: ['fr-FR'], darija: ['ar-MA', 'ar'] };
const SpeechOut = {
  get supported() { return !!window.speechSynthesis; },
  voiceFor(lang) {
    const vs = window.speechSynthesis ? speechSynthesis.getVoices() : [];
    for (const want of LOCALES[lang] || ['en-US']) {
      const v = vs.find(x => (x.lang || '').toLowerCase().startsWith(want.toLowerCase()));
      if (v) return v;
    }
    return null;
  },
  speak(text, lang, volume) {
    if (!this.supported || !text) return false;
    const u = new SpeechSynthesisUtterance(text), v = this.voiceFor(lang);
    u.lang = v ? v.lang : (LOCALES[lang] || ['en-US'])[0];
    if (v) u.voice = v;
    u.volume = volume;
    speechSynthesis.cancel(); speechSynthesis.speak(u);
    return true;
  },
  cancel() { if (this.supported) speechSynthesis.cancel(); },
};
const SpeechIn = {
  rec: null,
  get supported() { return !!(window.SpeechRecognition || window.webkitSpeechRecognition); },
  // o: {lang, onPartial(text), onFinal(text, confidence|null), onError(code), onEnd()}
  start(o) {
    const R = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!R) return o.onError && o.onError('unsupported');
    const langs = LOCALES[o.lang] || ['en-US'];
    const run = i => {
      const r = new R(); let done = false;
      this.rec = r; r.lang = langs[i]; r.interimResults = true; r.maxAlternatives = 1; r.continuous = false;
      r.onresult = e => {
        let text = '', conf = null, fin = false;
        for (const res of e.results) { text += res[0].transcript; if (res.isFinal) { fin = true; conf = res[0].confidence; } }
        if (fin) { done = true; o.onFinal(text.trim(), conf ? conf : null); } else if (o.onPartial) o.onPartial(text);
      };
      r.onerror = e => {
        if (e.error === 'language-not-supported' && i + 1 < langs.length) { done = true; return run(i + 1); }  // ar-MA -> ar
        if (e.error === 'no-speech' || e.error === 'aborted') return;
        done = true;
        if (o.onError) o.onError(e.error === 'not-allowed' || e.error === 'service-not-allowed' ? 'denied' : e.error);
      };
      r.onend = () => { if (this.rec === r) this.rec = null; if (!done && o.onEnd) o.onEnd(); };
      try { r.start(); } catch (err) { if (o.onError) o.onError('start'); }
    };
    run(0);
  },
  stop() { if (this.rec) { try { this.rec.stop(); } catch (e) { /* already stopped */ } } },
};
window.MAGANTY_SPEECH = { in: SpeechIn, out: SpeechOut };  // swap point
const CONFIRM_SECONDS = 4;  // tap-to-correct window; the server keeps the pause running (within the 30 s cap)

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
    const pauseLine = v.a.speaking ? `<div class="tm paused">⏸ ${tr('speakPause', { n: v.a.pause_left_seconds })}</div>` : TB(key);
    const voiceOn = Patient.voice.phase !== 'idle';  // keep the phone readable: no chip, compact choices (still tappable)
    mid = (voiceOn ? '' : NUM('s')) + `<div class="q${voiceOn ? ' m' : ''}" dir="auto">${esc(v.q.text)}</div><span class="sr-only">${tr('qn', { n: v.q.number, m: S.max_questions })}</span>` + pauseLine;
    bot = voiceHtml() + (voiceOn ? `<div class="compact">${choicesHtml(v.q, true)}</div>` : choicesHtml(v.q)) + SOS() + `<button type="button" class="lnk" data-act="stopQ">${tr('stopQ')}</button>`;
  } else if (v.kind === 'approve') {
    mid = NUM('s') + `<div class="q">${esc(tr('ask', { c: names(S.caregivers) }))}</div><div class="sub">${tr('askS')}</div>` + TB(key);
    bot = B('pri', tr('yes'), 'approve', 'true') + B('', tr('no'), 'approve', 'false') + SOS();
  } else if (v.kind === 'waiting') {
    const cga = (v.a.actions || []).find(x => x.tool === 'send_caregiver_alert');
    const rec = cga && cga.recipients && cga.recipients.length ? `<div class="box">${cga.recipients.map(r =>
      `<div class="rec"><b>${esc(r.name)}</b><span class="chip ${r.status}">${tr('rs_' + r.status)}</span></div>`).join('')}</div>` : '';
    mid = NUM('s') + `<div class="q m">${esc(tr('wait', { c: names(S.caregivers) }))}</div>` + rec
        + `<div class="tm" style="color:var(--d-bad)">${tr('waitS')} ${CDN(key, 's')}</div>` + TB(key);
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
  paint(el, top + `<div class="mid">${mid}</div><div class="bot">${bot}</div>` + tutorialHtml(), ALERTING[v.kind] || (v.kind === 'result' && ['called', 'callFail'].includes(v.r)));
  return v;
}
function voiceHtml() {
  const V = Patient.voice;
  const tts = UI.sound && !SpeechOut.supported ? `<div class="vwarn" role="note">🔇 ${tr('noTts')}</div>` : '';
  if (!SpeechIn.supported) return tts + `<div class="vwarn" role="note">🎤✕ ${tr('noVoice')}</div>`;
  if (V.phase === 'listening') return `<div class="vbox listening" aria-live="polite"><div class="vlab"><span class="rec" aria-hidden="true"></span>${tr('listening')}</div>
    <div class="vtext" dir="auto">${esc(V.text) || '…'}</div>${B('', tr('stopListening'), 'vstop')}</div>`;
  if (V.phase === 'confirm') return `<div class="vbox" aria-live="assertive"><div class="vlab">${tr('heard')}</div>
    <div class="vtext big" dir="auto">“${esc(V.text)}”</div><div class="row2">${B('pri', '✓ ' + tr('sendV'), 'vsend')}${B('', '↺ ' + tr('retry'), 'vretry')}</div>
    <div class="tm">${tr('autoSend')} ${CDN('vc', 's')}</div></div>`;
  return tts + B('mic', '🎤 ' + tr('speak'), 'mic');
}
const TUT = [['🟢🟠🔴', 'tut1'], ['✋', 'tut2'], ['👍👎', 'tut3'], ['⏱️', 'tut4'], ['🎤', 'tut5']];
function tutorialHtml() {
  if (UI.tut == null) return '';
  const [ico, k] = TUT[UI.tut], last = UI.tut === TUT.length - 1;
  const dots = TUT.map((_, i) => `<i class="${i === UI.tut ? 'on' : ''}"></i>`).join('');
  return `<div class="pop tut" role="dialog" aria-modal="true" aria-labelledby="tutT"><div class="pop-card">
    <div class="sub" style="font-size:13px">${tr('tutTitle')}</div><div class="pop-ico" aria-hidden="true">${ico}</div>
    <div class="q m" id="tutT">${tr(k)}</div><div class="sub">${tr(k + 's')}</div><div class="dots" aria-hidden="true">${dots}</div>
    ${B('pri', last ? tr('startUsing') : tr('next'), 'tutNext')}${last ? '' : `<button type="button" class="lnk" data-act="tutSkip">${tr('skip')}</button>`}</div></div>`;
}
function renderWatch(el, S) {
  const v = patientView(S);
  if (v.kind === 'loading') return paint(el, '');
  const key = v.a ? 'a' + v.a.alert_id + v.kind : '';
  const vo = UI.sound && ALERTING[v.kind] ? '<div class="wv" aria-hidden="true"><i></i><i></i><i></i><i></i></div>' : '';
  let h;
  if (v.kind === 'idle') h = NUM() + G() + (S.paused ? B('pri', tr('resume'), 'pause', 'false') : `<button type="button" class="lnk" data-act="pause" data-arg="true">${tr('pauseShort')}</button>`);
  else if (v.kind === 'asking') h = `<div class="q" dir="auto">${esc(v.q.text)}</div>${vo}<div class="tm">${v.a.speaking ? '⏸' : CDN(key, 's')}</div>` + choicesHtml(v.q, true) + SOS();
  else if (v.kind === 'approve') h = `<div class="q">${esc(tr('ask', { c: names(S.caregivers) }))}</div>${vo}<div class="tm">${CDN(key, 's')}</div><div class="row2">${B('pri', tr('okb'), 'approve', 'true')}${B('', tr('no'), 'approve', 'false')}</div>` + SOS();
  else if (v.kind === 'waiting') h = `<div class="q">${esc(tr('wait', { c: names(S.caregivers) }))}</div>${vo}<div class="tm">${CDN(key, 's')}</div>` + SOS();
  else if (v.kind === 'cancel') h = `<div class="q">${tr('emg')}</div><div class="big">${CDN(key)}</div>` + B('pri', tr('stop'), 'cancel');
  else if (v.kind === 'calling') h = `<div class="q">${tr('calling')}</div>${vo}`;
  else h = `<div class="q" dir="auto">${esc(resultText(v, S)[0])}</div>` + B('pri', tr('okb'), 'dismiss');
  paint(el, h, ALERTING[v.kind] || (v.kind === 'result' && ['called', 'callFail'].includes(v.r)));
}

/* ------------------------------------------------------------------ patient controller */
const Patient = {
  S: null, busy: false, spoken: '', views: [], voice: { phase: 'idle', text: '', conf: null, qa: null, timer: null },
  attach(el, kind) { this.views.push({ el, kind }); el.addEventListener('click', e => { const b = e.target.closest('[data-act]'); if (b) this.act(b.dataset.act, b.dataset.arg, b); }); },
  render() {
    const a = this.S && this.S.alert;  // the question changed or was answered elsewhere: drop the voice flow
    if (this.voice.phase !== 'idle' && !(a && a.state === 'asking' && a.question && a.question.qa_id === this.voice.qa)) this.voiceReset(false);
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
    if (!UI.sound || this.voice.phase !== 'idle') return;  // never talk over the microphone
    SpeechOut.speak(text, UI.lang, UI.volume);
  },
  voiceReset(tellServer) {
    const was = this.voice.phase !== 'idle';
    clearTimeout(this.voice.timer); SpeechIn.stop();
    this.voice = { phase: 'idle', text: '', conf: null, qa: null, timer: null };
    delete CD.vc;
    if (tellServer && was) this.speaking(false);
  },
  async speaking(active) {
    const a = this.S && this.S.alert;
    if (!a) return;
    try { const r = await api(`/alerts/${a.alert_id}/speaking`, { method: 'POST', body: { active } }, PK); if (r && r.language) { this.S = r; this.render(); } }
    catch (e) { /* the 15 s rule keeps running on the server either way */ }
  },
  listen() {
    const a = this.S && this.S.alert;
    if (!a || !a.question) return;
    clearTimeout(this.voice.timer); delete CD.vc;
    this.voice = { phase: 'listening', text: '', conf: null, qa: a.question.qa_id, timer: null };
    SpeechOut.cancel(); this.render(); this.speaking(true);
    SpeechIn.start({
      lang: UI.lang,
      onPartial: t => { if (this.voice.phase === 'listening') { this.voice.text = t; this.render(); } },
      onFinal: (t, conf) => {
        if (this.voice.phase !== 'listening') return;
        if (!t) return this.notCaught('notCaught');
        this.voice = { ...this.voice, phase: 'confirm', text: t, conf };
        cdSet('vc', CONFIRM_SECONDS);
        this.voice.timer = setTimeout(() => this.act('vsend'), CONFIRM_SECONDS * 1000);  // tap-to-correct window
        this.render();
      },
      onError: code => { if (this.voice.phase === 'listening') this.notCaught(code === 'denied' ? 'voiceDenied' : 'notCaught'); },
      onEnd: () => { if (this.voice.phase === 'listening') this.notCaught('notCaught'); },
    });
  },
  notCaught(msg) { this.voiceReset(true); toast(tr(msg), 'warn', 4000); this.render(); },
  async poll() {
    if (!store(PK) || this.busy) return;
    try { this.S = await api('/alerts/state', {}, PK); this.render(); }
    catch (e) { if (e.message === 'auth' && this.onAuth) this.onAuth(); }
  },
  async act(name, arg, btn) {
    const a = this.S && this.S.alert;
    if (name === 'tutNext') { UI.tut = UI.tut + 1 < TUT.length ? UI.tut + 1 : null; if (UI.tut == null) store('maganty_tutorial_done', '1'); this.views.forEach(x => { x.el._html = null; }); return this.render(); }
    if (name === 'tutSkip') { UI.tut = null; store('maganty_tutorial_done', '1'); this.views.forEach(x => { x.el._html = null; }); return this.render(); }
    if (name === 'mic' || name === 'vretry') return this.listen();
    if (name === 'vstop') return SpeechIn.stop();  // the recogniser then delivers its final result
    if (this.busy) return;
    if (name === 'dismiss') { if (a) dismiss('p' + a.alert_id); return this.render(); }
    if (name === 'vsend') {
      const V = this.voice;
      if (V.phase !== 'confirm' || !a || !a.question || a.question.qa_id !== V.qa) return;
      clearTimeout(V.timer); this.voice.phase = 'sending';
      arg = V.text;
    } else if (name === 'answer' && this.voice.phase !== 'idle') this.voiceReset(false);  // a tap wins; answering ends the pause
    this.busy = true;
    this.views.forEach(x => x.el.querySelectorAll('button').forEach(b => { b.disabled = true; }));
    try {
      let r;
      if (name === 'answer') r = await api(`/alerts/${a.alert_id}/answer`, { method: 'POST', body: { qa_id: a.question.qa_id, answer: arg, source: 'tap' } }, PK);
      else if (name === 'vsend') {  // spoken text uses the same endpoint; the server maps it cautiously
        r = await api(`/alerts/${a.alert_id}/answer`, { method: 'POST', body: { qa_id: a.question.qa_id, answer: arg, source: 'voice', confidence: this.voice.conf } }, PK);
        this.voiceReset(false);
      }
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
function noteText(n) {
  const d = n.data || {}, p = d.patient || '';
  const title = d.category === 'call_failed' ? tr('nFail', { p }) : d.category === 'emergency' ? tr('nEm', { p }) : tr('nAtt', { p });
  if (d.category === 'call_failed') return [title, tr('nFailB')];
  const body = (d.reasons || []).map(k => tr('r_' + k)).join(', ');
  return [title, body ? body.charAt(0).toUpperCase() + body.slice(1) + '.' : ''];
}
function renderCaregiver(el, C) {
  if (!C.loaded) return paint(el, '<div class="skel"></div>');
  const me = esc(C.me || ''), P = C.patient, d = C.detail;
  const bell = `<button type="button" class="bell" data-act="list" aria-label="${tr('notesT')}${C.unread ? ' (' + C.unread + ')' : ''}">🔔${C.unread ? `<span class="nb">${C.unread}</span>` : ''}</button>`;
  const liveDot = C.live == null ? '' : `<span class="live ${C.live ? 'on' : ''}">● ${C.live ? tr('live') : tr('reconnecting')}</span>`;
  const top = `<div class="top"><b>${me}</b><span class="tr">${P && P.paused ? tr('pausedT') + ' · ' : ''}${liveDot}${bell}</span></div>`;
  let mid, bot = '', bad = false, scroll = false;
  if (C.view === 'list') {
    scroll = true;
    mid = `<div class="q m">${tr('notesT')}</div>` + (C.notes.length ? C.notes.map(n => {
      const [t1, t2] = noteText(n);
      return `<button type="button" class="note ${n.priority} ${n.seen_at ? '' : 'unread'}" data-act="open" data-arg="${n.alert_id || ''}">
        <b>${esc(t1)}</b><span>${esc(t2)}</span><small>${esc(timeAgo(n.created_at))}</small></button>`;
    }).join('') : `<div class="sub">${tr('noNotes')}</div>`);
    bot = B('', tr('back'), 'home');
  } else if (!d) {
    const r = P && P.latest_reading, odd = r && !P.paused && (r.heart_rate > 120 || r.heart_rate < 40 || r.oxygen < 92);
    const pn = (P && P.name) || '';
    bad = !!odd;
    mid = NUM() + G() + `<div class="q m">${esc(P && P.paused ? tr('cPaused', { p: pn }) : odd ? tr('cOdd', { p: pn }) : tr('cIdle', { p: pn }))}</div>
          <div class="sub">${esc(P && P.paused ? tr('cPausedS') : odd ? tr('cOddS', { p: pn }) : r ? tr('cIdleS') : tr('noReading'))}</div>`;
  } else {
    const why = () => `<div class="box"><b>${tr('wt')}</b>${whyBullets(d).map(x => `<div>• ${esc(x)}</div>`).join('')}${d.medical_context && d.medical_context.length ? `<div class="sub" style="font-size:13px">${tr('med')}: ${d.medical_context.map(m => esc(m.item)).join(' · ')}</div>` : ''}</div>`;
    const loc = () => d.location ? `<div class="box"><b>${tr('loc')}</b>${MAP()}<a href="${esc(d.location.map_url)}" target="_blank" rel="noopener">${tr('openMap')}</a></div>` : `<div class="box"><b>${tr('loc')}</b><span class="sub">${tr('noLoc')}</span></div>`;
    const guide = () => `<div class="box"><b>${tr('what')}</b><div>${esc(tr(d.category === 'Emergency' ? 'gEm' : 'gAtt', { p: d.patient.name }))}</div><div class="pending">${tr('gLabel')}</div></div>`;
    const callBtn = () => `<a class="dbtn" href="tel:${esc(d.patient.phone)}">${esc(tr('cCallP', { p: d.patient.name }))}</a>`;
    const st = d.status || {}, mine = st.acknowledged_by_me, key = 'c' + d.alert_id;
    if (d.seconds_left != null) cdSet(key, d.seconds_left);
    if (mine) { mid = NUM() + G() + `<div class="q">${tr('cCome')}</div><div class="sub">${esc(tr('cComeS', { p: d.patient.name }))}</div>`; bot = callBtn() + (d.state === 'closed' ? B('', tr('okb'), 'dismiss') : ''); }
    else if (d.state !== 'closed') {
      bad = true; scroll = true;
      const head = d.state === 'calling' ? tr('cCalling', { p: d.patient.name }) : tr('cAl', { p: d.patient.name });
      mid = `<div class="q m">${esc(head)}</div>` + guide() + why() + loc() + (d.seconds_left != null ? `<div class="tm">${tr('cd')} ${CDN(key, 's')}</div>` : '');
      bot = (d.status ? B('pri', tr('cGo'), 'confirm') : '') + callBtn();
    } else if (d.call_status === 'sent' || d.call_status === 'failed') {
      bad = true; scroll = true;
      mid = `<div class="q m">${esc(tr(d.call_status === 'failed' ? 'nFail' : 'cCalled', { p: d.patient.name }))}</div>` + guide() + why() + loc(); bot = callBtn() + B('', tr('okb'), 'dismiss');
    } else if (d.outcome === 'false_alarm') { mid = NUM() + G() + `<div class="q m">${esc(tr('cCancel', { p: d.patient.name }))}</div><div class="sub">${tr('cCancelS')}</div>`; bot = B('', tr('okb'), 'dismiss'); }
    else if (st.value === 'acknowledged') { mid = `<div class="q m">${tr('cOther')}</div>` + why(); bot = callBtn() + B('', tr('okb'), 'dismiss'); scroll = true; }
    else { mid = `<div class="q m">${tr('cClosed')}</div>` + why(); bot = B('', tr('okb'), 'dismiss'); scroll = true; }
  }
  // pop-up: stays until acted on ("Open alert"); only normal-priority ones can be put off with "Later"
  const n = C.popup, em = !!(n && n.priority === 'emergency');
  let pop = '';
  if (n) {
    const [t1, t2] = noteText(n);
    pop = `<div class="pop ${em ? 'em' : ''}" role="alertdialog" aria-modal="true" aria-labelledby="pop${n.notification_id}">
      <div class="pop-card"><div class="pop-ico" aria-hidden="true">${em ? '🚨' : '🔔'}</div><div class="q m" id="pop${n.notification_id}">${esc(t1)}</div>
      <div class="sub">${esc(t2)}</div>${B('pri', tr('openAlert'), 'open', n.alert_id || '')}${em ? '' : `<button type="button" class="lnk" data-act="later">${tr('later')}</button>`}</div></div>`;
  }
  paint(el, top + `<div class="mid${scroll ? ' scroll' : ''}">${mid}</div><div class="bot">${bot}</div>` + pop, bad || em);
  if (n && el._popFocus !== n.notification_id) {
    el._popFocus = n.notification_id;
    const b = el.querySelector('.pop [data-act=open]'); if (b) b.focus({ preventScroll: true });
  }
}
const Caregiver = {
  C: { loaded: false, notes: [], unread: 0, view: 'home', popup: null, live: null, openId: +(store('maganty_c_open') || 0) || null },
  el: null, busy: false, es: null, acked: new Set(), alarm: null, lastPop: null,
  attach(el) { this.el = el; el.addEventListener('click', e => { const b = e.target.closest('[data-act]'); if (b) this.act(b.dataset.act, b.dataset.arg, b); }); },
  render() {
    if (this.useHeart && this.C.patient) heartFrom(this.C.patient.latest_reading, this.C.patient.paused);
    this.C.popup = this.pickPopup(); this.alarmFor(this.C.popup);
    if (this.el) renderCaregiver(this.el, this.C);
  },
  pickPopup() {
    return this.C.notes.find(n => !n.seen_at && n.alert_id && n.alert_id !== this.C.openId
      && (n.priority === 'emergency' || !UI.dismissed.has('n' + n.notification_id))) || null;
  },
  alarmFor(n) {  // sound + vibration while an emergency pop-up is up; one chime for a normal one
    const id = n ? n.notification_id : null;
    if (id === this.lastPop) return;
    this.lastPop = id; clearInterval(this.alarm); this.alarm = null;
    if (!n) return;
    const ring = () => { if (UI.sound) beep(); if (navigator.vibrate) { try { navigator.vibrate(n.priority === 'emergency' ? [400, 150, 400, 150, 400] : 200); } catch (e) { /* not allowed yet */ } } };
    ring();
    if (n.priority === 'emergency') this.alarm = setInterval(ring, 2500);
  },
  async ack(n) {  // the only proof of delivery: this app received it
    if (n.delivered_at || this.acked.has(n.notification_id)) return;
    this.acked.add(n.notification_id);
    try { await api(`/notifications/${n.notification_id}/delivered`, { method: 'POST' }, CK); } catch (e) { this.acked.delete(n.notification_id); }
  },
  connect() {
    if (this.es || !window.EventSource || !store(CK)) return;
    const es = new EventSource('/notifications/stream?token=' + encodeURIComponent(store(CK)));
    this.es = es;
    es.onopen = () => { this.C.live = true; this.render(); };
    es.addEventListener('notification', e => {
      const n = JSON.parse(e.data); this.ack(n);
      if (!this.C.notes.some(x => x.notification_id === n.notification_id)) { this.C.notes.unshift(n); if (!n.seen_at) this.C.unread++; }
      this.render(); this.poll();
    });
    es.onerror = () => {
      this.C.live = false; this.render();
      if (es.readyState === EventSource.CLOSED) { this.es = null; setTimeout(() => this.connect(), 5000); }
    };
  },
  disconnect() { if (this.es) this.es.close(); this.es = null; clearInterval(this.alarm); this.alarm = null; this.lastPop = null; },
  async poll() {
    if (!store(CK) || this.busy) return;
    try {
      if (!this.C.me) { const m = await api('/auth/me', {}, CK); this.C.me = m.name; }
      const ps = await api('/caregiver/patients', {}, CK); this.C.patient = ps[0] || null;
      const inbox = await api('/notifications', {}, CK);   // fallback when the live stream is down; survives reloads
      this.C.notes = inbox.items; this.C.unread = inbox.unread;
      inbox.items.forEach(n => this.ack(n));
      this.C.detail = this.C.openId ? await api('/caregiver/alerts/' + this.C.openId, {}, CK).catch(() => null) : null;
      if (this.C.openId && !this.C.detail) this.setOpen(null);
      this.C.loaded = true; this.render(); this.connect();
    } catch (e) { if (e.message === 'auth' && this.onAuth) this.onAuth(); }
  },
  setOpen(id) { this.C.openId = id || null; store('maganty_c_open', id ? String(id) : null); },
  async act(name, arg, btn) {
    const d = this.C.detail;
    if (name === 'list') { this.C.view = this.C.view === 'list' ? 'home' : 'list'; return this.render(); }
    if (name === 'home') { this.C.view = 'home'; return this.render(); }
    if (name === 'later') { if (this.C.popup) dismiss('n' + this.C.popup.notification_id); return this.render(); }
    if (name === 'open') {   // opening the details is what marks it "seen"
      if (!arg) return;
      this.setOpen(+arg); this.C.view = 'home'; this.el._html = null;
      return this.poll();
    }
    if (!d) return;
    if (name === 'dismiss') { dismiss('c' + d.alert_id); this.setOpen(null); this.C.detail = null; this.el._html = null; return this.render(); }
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
  if (!o.length) return `<div class="m">${tr('noMsgs')}</div>`;
  return o.slice().reverse().map(m => m.type === 'call'
    ? `<div class="m"><b>📞 ${esc(m.to)}</b>${m.error ? ' · ' + esc(m.error) : ''} <span class="chip">simulated</span><div>${esc(m.body)}</div></div>`
    : `<div class="m"><b>${m.priority === 'emergency' ? '🚨' : '🔔'} ${esc(m.to)}</b> <span class="chip ${m.status}">${tr('rs_' + m.status)}</span><div>${esc(m.body)}</div></div>`).join('');
}
