// MAGANTY check-in: UI strings (en / fr / darija), voice helpers and spoken-answer matching.
// Pure helpers (t, speechLocale, normalizeSpeech, matchSpokenChoice) have no browser dependency, so
// tests/test_voice.py can run them with node. Audio is never recorded or sent to the app server:
// the browser's own speech engines do the work and only the final text answer reaches the API.

export const LANGS = [['en', 'English'], ['fr', 'Français'], ['darija', 'الدارجة']];

const UI = {
  en: {
    in_progress: 'Check-in in progress', question_of: 'Question {n} of up to {max}',
    intro: 'Choose what feels closest. We’ll use your answer to decide the next step.',
    describe: 'Or describe how you feel', placeholder: 'Type a short answer', send: 'Send answer',
    stop: 'Stop check-in', urgent: 'I need urgent help', language: 'Language',
    listen: 'Listen', read_aloud: 'Read questions aloud', speak: 'Speak your answer', listening: 'Listening… speak now',
    heard: 'I heard:', will_choose: 'This will choose: {c}', will_send: 'This will be sent as your answer.',
    confirm_send: 'Send this answer', retry: 'Try again', not_heard: 'Sorry, I did not catch that. Try again or tap an answer.',
    mic_blocked: 'Microphone not available. Tap an answer or type instead.',
    respond_in: 'Respond in {s}s', next_in: '{s}s until the next step', call_in: 'Emergency call in {s}s · you can still cancel',
    next_step: 'YOUR NEXT STEP', tell_circle: 'Let your care circle know.',
    reason_default: 'Your answers suggest a caregiver should check on you.',
    uncertain: 'Some information is uncertain. ', not_notified: 'No caregiver has been notified yet. Choose below to send the alert.',
    notify: 'Notify my caregivers', not_now: 'Not now', cancel_esc: 'Cancel escalation', back: 'Back to overview',
    esc_pending: 'Emergency escalation pending', on_its_way: 'Your alert is on its way.', confirmed: 'Your caregiver confirmed.',
    cancelled: 'Check-in cancelled', stop_confirm: 'Stop this check-in? Stopping does not mean the reading is normal.',
  },
  fr: {
    in_progress: 'Vérification en cours', question_of: 'Question {n} sur {max} maximum',
    intro: 'Choisissez ce qui vous correspond le mieux. Votre réponse guide la prochaine étape.',
    describe: 'Ou décrivez ce que vous ressentez', placeholder: 'Écrivez une réponse courte', send: 'Envoyer la réponse',
    stop: 'Arrêter la vérification', urgent: 'J’ai besoin d’aide urgente', language: 'Langue',
    listen: 'Écouter', read_aloud: 'Lire les questions à voix haute', speak: 'Répondre à voix haute', listening: 'J’écoute… parlez maintenant',
    heard: 'J’ai entendu :', will_choose: 'Réponse choisie : {c}', will_send: 'Ce texte sera envoyé comme réponse.',
    confirm_send: 'Envoyer cette réponse', retry: 'Réessayer', not_heard: 'Je n’ai pas compris. Réessayez ou touchez une réponse.',
    mic_blocked: 'Micro indisponible. Touchez une réponse ou écrivez-la.',
    respond_in: 'Répondez dans {s} s', next_in: 'Prochaine étape dans {s} s', call_in: 'Appel d’urgence dans {s} s · vous pouvez encore annuler',
    next_step: 'PROCHAINE ÉTAPE', tell_circle: 'Prévenez vos proches.',
    reason_default: 'Vos réponses suggèrent qu’un proche devrait prendre de vos nouvelles.',
    uncertain: 'Certaines informations sont incertaines. ', not_notified: 'Aucun proche n’a encore été prévenu. Choisissez ci-dessous pour envoyer l’alerte.',
    notify: 'Prévenir mes proches', not_now: 'Pas maintenant', cancel_esc: 'Annuler l’escalade', back: 'Retour à l’accueil',
    esc_pending: 'Escalade d’urgence en attente', on_its_way: 'Votre alerte est envoyée.', confirmed: 'Votre proche a confirmé.',
    cancelled: 'Vérification annulée', stop_confirm: 'Arrêter cette vérification ? Cela ne veut pas dire que la mesure est normale.',
  },
  darija: {
    in_progress: 'الفحص خدام', question_of: 'السؤال {n} من {max}',
    intro: 'ختار اللي قريب ليك. الجواب ديالك غادي يعاونا نعرفو الخطوة الجاية.',
    describe: 'ولا كتب كيفاش حاس', placeholder: 'كتب جواب قصير', send: 'صيفط الجواب',
    stop: 'وقف الفحص', urgent: 'محتاج مساعدة دابا', language: 'اللغة',
    listen: 'سمع', read_aloud: 'قرا الأسئلة بالصوت', speak: 'جاوب بالصوت', listening: 'كنسمع… هضر دابا',
    heard: 'سمعت:', will_choose: 'غادي نختار: {c}', will_send: 'غادي يتصيفط هادشي كجواب.',
    confirm_send: 'صيفط هاد الجواب', retry: 'عاود', not_heard: 'ما فهمتش. عاود ولا ورك على جواب.',
    mic_blocked: 'الميكرو ما خدامش. ورك على جواب ولا كتبو.',
    respond_in: 'جاوب فـ {s} ثانية', next_in: 'الخطوة الجاية فـ {s} ثانية', call_in: 'مكالمة الإسعاف فـ {s} ثانية · مازال تقدر تلغي',
    next_step: 'الخطوة الجاية', tell_circle: 'علم المقربين ديالك.',
    reason_default: 'الأجوبة ديالك كتبين بلي خاص شي واحد من المقربين يشوف كيداير.',
    uncertain: 'كاين شي معلومات ماشي مأكدة. ', not_notified: 'حتى واحد ما تعلم مازال. ختار لتحت باش تصيفط التنبيه.',
    notify: 'علم المقربين ديالي', not_now: 'ماشي دابا', cancel_esc: 'لغي التنبيه', back: 'رجع للصفحة الرئيسية',
    esc_pending: 'تنبيه الاستعجال كيتسنى', on_its_way: 'التنبيه ديالك تصيفط.', confirmed: 'المقرب ديالك أكد.',
    cancelled: 'الفحص تلغى', stop_confirm: 'توقف الفحص؟ هادشي ماكيعنيش بلي القياس عادي.',
  },
};

/** Translate a check-in UI key; `{name}` placeholders are filled from `vars`. Unknown language → English. */
export function t(lang, key, vars = {}) {
  const s = (UI[lang] || UI.en)[key] ?? UI.en[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? '');
}

/** BCP-47 locale for speech synthesis/recognition. Darija uses ar-MA (callers fall back to ar-SA / any ar-*). */
export function speechLocale(lang) {
  return { en: 'en-US', fr: 'fr-FR', darija: 'ar-MA' }[lang] || 'en-US';
}

/** Lower-case, drop accents/Arabic diacritics, apostrophes and punctuation, collapse spaces. */
export function normalizeSpeech(text) {
  return String(text ?? '').normalize('NFD').replace(/[̀-ًͯ-ٰٟ]/g, '')
    .toLowerCase().replace(/[’'`]/g, '').replace(/[^\p{L}\p{N}\s]/gu, ' ').replace(/\s+/g, ' ').trim();
}

// Extra spoken forms per choice value, in the three languages (choice labels themselves always count too).
const SYNONYMS = {
  yes: ['yes', 'yeah', 'yep', 'yup', 'oui', 'ouais', 'إيه', 'ايه', 'اه', 'آه', 'نعم', 'واه'],
  no: ['no', 'nope', 'nah', 'non', 'لا', 'لالا', 'لا لا', 'والو'],
  not_sure: ['not sure', 'im not sure', 'i dont know', 'dont know', 'maybe', 'je ne sais pas', 'je sais pas', 'sais pas',
    'pas sur', 'peut etre', 'ما عرفتش', 'معرفتش', 'ماعرفتش', 'ما عارفش', 'معرفش', 'يمكن'],
  fine: ['fine', 'i feel fine', 'im fine', 'good', 'ok', 'okay', 'bien', 'ca va', 'je vais bien', 'مزيان', 'لاباس', 'بخير'],
  need_help: ['help', 'i need help', 'aide', 'au secours', 'jai besoin daide', 'عتقوني', 'بغيت المساعدة', 'عاونوني'],
};

/**
 * Map recognised speech to one of the question's choices, or null to send it as free text.
 * Rules (deliberately conservative so a misheard phrase is never silently turned into a choice):
 *  1. The phrases for a choice are its label in every language it was given, plus SYNONYMS[value].
 *  2. The utterance matches a choice if, after normalizeSpeech, it equals one of those phrases, or it is
 *     short (≤ 5 words) and contains the phrase as whole words.
 *  3. If exactly one choice matches, return it; zero or several matches (e.g. "yes … no") → null.
 * @param {string} text  recognised speech
 * @param {{value:string,label:string,labels?:string[]}[]} choices  the current question's choices
 * @returns {{value:string,label:string}|null}
 */
export function matchSpokenChoice(text, choices) {
  const said = normalizeSpeech(text);
  if (!said || !Array.isArray(choices)) return null;
  const short = said.split(' ').length <= 5;
  const padded = ` ${said} `;
  const hits = choices.filter(c => {
    const phrases = [c.label, ...(c.labels || []), ...(SYNONYMS[c.value] || [])].map(normalizeSpeech).filter(Boolean);
    return phrases.some(p => said === p || (short && padded.includes(` ${p} `)));
  });
  return hits.length === 1 ? { value: hits[0].value, label: hits[0].label } : null;
}

// ---------- Browser-only speech wrappers (feature-detected; every caller keeps a text fallback) ----------
const g = typeof window !== 'undefined' ? window : {};
export const canSpeak = () => !!(g.speechSynthesis && g.SpeechSynthesisUtterance);
const Recognition = () => g.SpeechRecognition || g.webkitSpeechRecognition;
export const canListen = () => !!Recognition();

function pickVoice(locale) {
  const voices = g.speechSynthesis.getVoices() || [];
  const norm = v => (v.lang || '').replace('_', '-').toLowerCase();
  const want = locale.toLowerCase();
  return voices.find(v => norm(v) === want)
    || (want.startsWith('ar') && (voices.find(v => norm(v) === 'ar-sa') || voices.find(v => norm(v).startsWith('ar'))))
    || voices.find(v => norm(v).startsWith(want.slice(0, 2))) || null;
}

export function speak(text, lang) {
  if (!canSpeak() || !text) return;
  try {
    g.speechSynthesis.cancel();
    const u = new g.SpeechSynthesisUtterance(text);
    u.lang = speechLocale(lang);
    const v = pickVoice(u.lang);
    if (v) { u.voice = v; u.lang = v.lang; }
    u.rate = 0.95;
    g.speechSynthesis.speak(u);
  } catch { /* speech is optional */ }
}
export function stopSpeaking() { try { if (canSpeak()) g.speechSynthesis.cancel(); } catch { } }
if (canSpeak()) { try { g.speechSynthesis.getVoices(); } catch { } } // warm the voice list (Chrome loads it lazily)

let active = null;
/** Listen once. Calls onResult(text) or onError(code). Darija retries with ar-SA if ar-MA is unsupported. */
export function listen(lang, onResult, onError, locale = speechLocale(lang)) {
  const R = Recognition();
  if (!R) return onError('unsupported');
  stopListening();
  stopSpeaking();
  let done = false;
  const rec = new R();
  rec.lang = locale; rec.interimResults = false; rec.maxAlternatives = 1; rec.continuous = false;
  rec.onresult = e => { done = true; onResult(e.results?.[0]?.[0]?.transcript || ''); };
  rec.onerror = e => {
    done = true;
    if (e.error === 'language-not-supported' && locale === 'ar-MA') return listen(lang, onResult, onError, 'ar-SA');
    onError(e.error || 'error');
  };
  rec.onend = () => { if (active === rec) active = null; if (!done) onError('no-speech'); };
  active = rec;
  try { rec.start(); } catch { active = null; onError('error'); }
}
export function stopListening() { try { active?.abort(); } catch { } active = null; }
