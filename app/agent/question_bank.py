"""Question bank for the rich mock model (phase E).

64 questions in 17 topics, each with tags (when it is relevant), a choice set, a safety level, answer weights and
2 paraphrases in Darija (Arabic script), Arabic, French and English, every one under 15 words.

PENDING CLINICAL REVIEW: which questions exist, their order and every weight below are placeholders written by the
development team, not medical rules. They only steer what the MOCK asks and proposes; the guardrails
(guardrails.enforce) still have the last word (emergency answers / no answer -> emergency, unclear answers never end
in reassurance, low oxygen never dismissed). The Darija and Arabic texts are drafts for a native speaker.

Weights: an int is added to the concern score; "EMERGENCY" (a red flag) makes the mock propose an emergency at once;
"EXPLAINS" means the answer gives an everyday cause for the reading (it lowers the score by EXPLAIN_WEIGHT)."""
from dataclasses import dataclass, field

LANGS = ("darija", "ar", "fr", "en")
EMERGENCY = "EMERGENCY"
EXPLAINS = "EXPLAINS"
CONTRADICTION = "CONTRADICTION"  # a symptom after saying "fine": the mock stops and notifies, marked "not sure"
EXPLAIN_WEIGHT = -2  # pending clinical review

# ------------------------------------------------------------------ choice sets (value -> label per language)
L = dict  # readability
_YES = L(darija="إيه", ar="نعم", fr="Oui", en="Yes")
_NO = L(darija="لا", ar="لا", fr="Non", en="No")
_NOT_SURE = L(darija="ما عرفتش", ar="لست متأكدًا", fr="Je ne sais pas", en="I'm not sure")
_HELP = L(darija="بغيت المساعدة", ar="أحتاج إلى مساعدة", fr="J'ai besoin d'aide", en="I need help")

CHOICE_SETS: dict[str, list[tuple[str, dict]]] = {
    "yn": [("yes", _YES), ("no", _NO), ("not_sure", _NOT_SURE), ("need_help", _HELP)],
    "feel": [
        ("fine", L(darija="مزيان", ar="أنا بخير", fr="Bien", en="I feel fine")),
        ("chest", L(darija="ألم فالصدر", ar="انزعاج في الصدر", fr="Gêne dans la poitrine", en="Chest discomfort")),
        ("dizzy", L(darija="دوخة", ar="دوخة", fr="Étourdi(e)", en="Dizzy")),
        ("breathless", L(darija="ضيق فالنفس", ar="ضيق في التنفس", fr="Essoufflé(e)", en="Short of breath")),
        ("palpitations", L(darija="قلبي كيضرب بزربة", ar="قلبي يخفق بسرعة", fr="Cœur qui s'emballe", en="Heart racing")),
        ("tired", L(darija="عيان بزاف", ar="متعب جدًا", fr="Très fatigué(e)", en="Very tired")),
        ("not_sure", _NOT_SURE),
        ("cant_breathe", L(darija="ما قادرش نتنفس", ar="لا أستطيع التنفس", fr="Je ne peux pas respirer", en="I can't breathe")),
        ("need_help", _HELP),
    ],
    "where": [
        ("chest_center", L(darija="وسط الصدر", ar="وسط الصدر", fr="Au milieu de la poitrine", en="Middle of my chest")),
        ("arm_jaw_back", L(darija="الدراع، الحنك ولا الظهر", ar="الذراع أو الفك أو الظهر", fr="Bras, mâchoire ou dos", en="Arm, jaw or back")),
        ("elsewhere", L(darija="بلاصة أخرى", ar="مكان آخر", fr="Ailleurs", en="Somewhere else")),
        ("not_sure", _NOT_SURE), ("need_help", _HELP),
    ],
    "stress": [
        ("calm", L(darija="هاني", ar="هادئ", fr="Calme", en="Calm")),
        ("stressed", L(darija="متقلق شوية", ar="متوتر قليلًا", fr="Un peu stressé(e)", en="A bit stressed")),
        ("very_stressed", L(darija="متقلق بزاف", ar="متوتر جدًا", fr="Très stressé(e)", en="Very stressed")),
        ("not_sure", _NOT_SURE), ("need_help", _HELP),
    ],
    "food": [
        ("nothing", L(darija="والو", ar="لا شيء خاص", fr="Rien de spécial", en="Nothing special")),
        ("coffee_tea", L(darija="قهوة ولا أتاي", ar="قهوة أو شاي", fr="Café ou thé", en="Coffee or tea")),
        ("big_meal", L(darija="ماكلة كبيرة", ar="وجبة كبيرة", fr="Un gros repas", en="A big meal")),
        ("alcohol", L(darija="الشراب", ar="كحول", fr="De l'alcool", en="Alcohol")),
        ("not_sure", _NOT_SURE), ("need_help", _HELP),
    ],
    "stand": [
        ("can_stand", L(darija="نقدر نوقف", ar="أستطيع الوقوف", fr="Je peux me lever", en="I can stand up")),
        ("cant_stand", L(darija="ما نقدرش نوقف", ar="لا أستطيع الوقوف", fr="Je ne peux pas me lever", en="I can't stand up")),
        ("not_sure", _NOT_SURE), ("need_help", _HELP),
    ],
    "fall_kind": [
        ("tripped", L(darija="تعثرت", ar="تعثرت", fr="J'ai trébuché", en="I tripped")),
        ("no_warning", L(darija="طحت بلا ما نحس", ar="سقطت دون إنذار", fr="Sans prévenir", en="Without warning")),
        ("not_sure", _NOT_SURE), ("need_help", _HELP),
    ],
}

# the "reassuring" and "concerning" answers per choice set (used by the dev tool "Answer for me" and the tests)
FEEL_SYMPTOMS = {"chest", "dizzy", "breathless", "palpitations", "tired"}


@dataclass
class BankQuestion:
    qid: str
    topic: str
    choices: str
    safety: str  # red_flag | symptom | context
    needs: frozenset  # every flag must hold for the question to be asked
    prio: int  # higher = asked first (among eligible questions)
    weights: dict  # answer value -> int | EMERGENCY | EXPLAINS
    text: dict  # lang -> [paraphrase, paraphrase]
    boost: dict = field(default_factory=dict)  # flag -> extra priority (profile data makes it more relevant)

    def numeric(self, value: str) -> int:
        """Each answer as a number: EXPLAINS is reassuring, red flags / contradictions are the worst."""
        w = self.weights.get(value, 0)
        return EXPLAIN_WEIGHT if w == EXPLAINS else 100 if w in (EMERGENCY, CONTRADICTION) else int(w)

    def _options(self) -> list[str]:
        return [v for v, _ in CHOICE_SETS[self.choices] if v not in ("not_sure", "need_help", "cant_breathe")]

    @property
    def reassuring(self) -> str:
        if self.choices == "feel":
            return "fine"
        return min(self._options(), key=self.numeric)

    @property
    def concerning(self) -> str:
        """The most worrying answer that is NOT a red flag (leads to 'tell the caregivers', not to an emergency)."""
        if self.choices == "feel":
            return "chest"
        ok = [v for v in self._options() if self.numeric(v) < 100]
        return max(ok, key=self.numeric) if ok else self.reassuring


def _q(qid, topic, choices, safety, needs, prio, weights, en, fr, darija, ar, boost=None) -> BankQuestion:
    return BankQuestion(qid, topic, choices, safety, frozenset(needs), prio, weights,
                        {"en": en, "fr": fr, "darija": darija, "ar": ar}, boost or {})


E, X = EMERGENCY, EXPLAINS
FEEL_W = {"fine": -2, "chest": 3, "dizzy": 2, "breathless": 3, "palpitations": 2, "tired": 1}

BANK: list[BankQuestion] = [
    # ---------------------------------------------------------------- feel (always first)
    _q("feel_now", "feel", "feel", "symptom", {"first"}, 50, FEEL_W,
       ["How do you feel right now?", "Tell me how you feel at this moment."],
       ["Comment vous sentez-vous maintenant ?", "Dites-moi comment vous vous sentez en ce moment."],
       ["كيفاش كتحس دابا؟", "قول ليا كيفاش راك حاس هاد الساعة."],
       ["كيف تشعر الآن؟", "أخبرني كيف تشعر في هذه اللحظة."]),
    _q("feel_watch", "feel", "feel", "symptom", {"first", "watch"}, 51, FEEL_W,
       ["Your watch saw an unusual reading. How do you feel?", "Your heart reading looks unusual. How are you?"],
       ["Votre montre a vu une mesure inhabituelle. Comment allez-vous ?", "Votre mesure semble inhabituelle. Comment vous sentez-vous ?"],
       ["الساعة شافت قياس ماشي عادي. كيفاش كتحس؟", "القياس ديال قلبك باين غريب. كيداير؟"],
       ["رصدت ساعتك قراءة غير عادية. كيف تشعر؟", "قراءة قلبك تبدو غير عادية. كيف حالك؟"]),
    _q("feel_unwell", "feel", "feel", "symptom", {"first", "manual"}, 52, FEEL_W,
       ["What bothers you most right now?", "You asked for help. What do you feel?"],
       ["Qu'est-ce qui vous gêne le plus maintenant ?", "Vous avez demandé de l'aide. Que ressentez-vous ?"],
       ["شنو اللي مقلقك كثر دابا؟", "طلبتي المساعدة. شنو كتحس؟"],
       ["ما الذي يزعجك أكثر الآن؟", "طلبت المساعدة. بماذا تشعر؟"]),
    _q("feel_night", "feel", "feel", "symptom", {"first", "night"}, 53, FEEL_W,
       ["Sorry to disturb you at night. How do you feel?", "It is night-time. How are you feeling?"],
       ["Désolé de vous déranger la nuit. Comment allez-vous ?", "Il fait nuit. Comment vous sentez-vous ?"],
       ["سمح ليا نقلقك فالليل. كيفاش كتحس؟", "راه الليل. كيفاش حاس براسك؟"],
       ["آسف لإزعاجك ليلًا. كيف تشعر؟", "إنه الليل. كيف تشعر؟"]),
    # ---------------------------------------------------------------- chest
    _q("chest_spread", "chest", "yn", "red_flag", {"chest"}, 30, {"yes": E, "no": 0},
       ["Does the pain spread to your arm, jaw or back?", "Is the pain going into your arm, jaw or back?"],
       ["La douleur va-t-elle vers le bras, la mâchoire ou le dos ?", "La douleur descend-elle dans le bras, la mâchoire ou le dos ?"],
       ["واش الألم كيمشي للدراع، الحنك ولا الظهر؟", "واش كيوصلك الألم للدراع ولا الحنك ولا الظهر؟"],
       ["هل ينتشر الألم إلى الذراع أو الفك أو الظهر؟", "هل يمتد الألم إلى ذراعك أو فكك أو ظهرك؟"]),
    _q("chest_rest", "rest", "yn", "symptom", {"chest"}, 20, {"yes": 2, "no": -1},
       ["Is the chest discomfort still there while you rest?", "Does the chest feeling continue when you sit still?"],
       ["La gêne dans la poitrine continue-t-elle au repos ?", "La sensation persiste-t-elle quand vous restez assis(e) ?"],
       ["واش الألم فالصدر مازال وانت مرتاح؟", "واش الإحساس فالصدر باقي ملي كتجلس؟"],
       ["هل يستمر انزعاج الصدر وأنت مرتاح؟", "هل يبقى الإحساس في الصدر عندما تجلس بهدوء؟"]),
    _q("chest_pressure", "chest", "yn", "symptom", {"chest"}, 14, {"yes": 1, "no": 0},
       ["Does your chest feel tight or heavy, like pressure?", "Is there a squeezing or heavy feeling in your chest?"],
       ["Votre poitrine est-elle serrée ou lourde ?", "Sentez-vous une pression ou un poids dans la poitrine ?"],
       ["واش صدرك مزير ولا تقيل؟", "واش كتحس بشي ضغط ولا ثقل فالصدر؟"],
       ["هل تشعر بضيق أو ثقل في صدرك؟", "هل هناك إحساس بالضغط أو الثقل في صدرك؟"]),
    _q("chest_sweat", "chest", "yn", "symptom", {"chest"}, 12, {"yes": 3, "no": 0},
       ["Are you sweating or feeling sick with the pain?", "Do you feel sweaty or nauseous right now?"],
       ["Transpirez-vous ou avez-vous la nausée avec la douleur ?", "Êtes-vous en sueur ou nauséeux(se) ?"],
       ["واش كتعرق ولا بغيتي ترد مع الألم؟", "واش فيك العرق ولا الغثيان دابا؟"],
       ["هل تتعرق أو تشعر بالغثيان مع الألم؟", "هل تشعر بالتعرق أو الغثيان الآن؟"]),
    # safety check on the "fine" path: asked right after the first cause question when nothing explained the reading
    _q("chest_any", "chest", "yn", "symptom", {"fine", "unexplained"}, 15, {"yes": CONTRADICTION, "no": 0},
       ["Any pain or pressure in your chest?", "Do you feel anything in your chest?"],
       ["Avez-vous une douleur ou une pression dans la poitrine ?", "Sentez-vous quelque chose dans la poitrine ?"],
       ["واش كتحس بشي ألم ولا ضغط فالصدر؟", "واش كاين شي حاجة فصدرك؟"],
       ["هل تشعر بألم أو ضغط في صدرك؟", "هل تشعر بأي شيء في صدرك؟"]),
    # ---------------------------------------------------------------- breathing
    _q("breath_speak", "breathing", "yn", "red_flag", {"breathless"}, 30, {"yes": -1, "no": E},
       ["Can you say a full sentence without stopping for breath?", "Can you talk normally without gasping?"],
       ["Pouvez-vous dire une phrase entière sans reprendre votre souffle ?", "Pouvez-vous parler normalement sans haleter ?"],
       ["واش تقدر تقول جملة كاملة بلا ما تحبس باش تتنفس؟", "واش تقدر تهضر عادي بلا ما تلهث؟"],
       ["هل تستطيع قول جملة كاملة دون التوقف للتنفس؟", "هل تستطيع الكلام بشكل طبيعي دون لهاث؟"]),
    _q("breath_short", "breathing", "yn", "symptom", {"spo2_low"}, 22, {"yes": 2, "no": 0},
       ["Are you short of breath right now?", "Is it harder than usual to breathe?"],
       ["Êtes-vous essoufflé(e) en ce moment ?", "Respirer est-il plus difficile que d'habitude ?"],
       ["واش عندك ضيق فالنفس دابا؟", "واش التنفس صعيب عليك كثر من العادة؟"],
       ["هل تعاني من ضيق في التنفس الآن؟", "هل التنفس أصعب من المعتاد؟"]),
    _q("breath_lying", "breathing", "yn", "symptom", {"breathless"}, 12, {"yes": 1, "no": 0},
       ["Is breathing harder when you lie down?", "Do you breathe worse when lying flat?"],
       ["Respirez-vous plus mal en position allongée ?", "Est-ce plus dur de respirer couché(e) ?"],
       ["واش التنفس كيصعاب ملي كتنعس على ظهرك؟", "واش كتنفس خايب ملي كتكون ممدود؟"],
       ["هل يصبح التنفس أصعب عند الاستلقاء؟", "هل تتنفس بصعوبة أكبر وأنت مستلقٍ؟"]),
    _q("breath_watch_fit", "breathing", "yn", "context", {"spo2_low"}, 10, {"yes": 0, "no": 0},
       ["Is your watch snug on your wrist right now?", "Is the watch sitting tight against your skin?"],
       ["Votre montre est-elle bien serrée au poignet ?", "La montre est-elle bien posée contre la peau ?"],
       ["واش الساعة مزيرة مزيان على يدك؟", "واش الساعة لاصقة مزيان مع الجلد؟"],
       ["هل الساعة مثبتة جيدًا على معصمك؟", "هل الساعة ملامسة لجلدك بإحكام؟"]),
    # ---------------------------------------------------------------- dizziness
    _q("dizzy_faint", "dizziness", "yn", "red_flag", {"dizzy"}, 30, {"yes": E, "no": 0},
       ["Did you faint or almost faint?", "Did you black out, even for a moment?"],
       ["Vous êtes-vous évanoui(e) ou presque ?", "Avez-vous perdu connaissance, même un instant ?"],
       ["واش طاح ليك القلب ولا قربتي تطيح؟", "واش غبتي على راسك ولو شوية؟"],
       ["هل أغمي عليك أو كدت؟", "هل فقدت الوعي ولو للحظة؟"]),
    _q("dizzy_standing", "dizziness", "yn", "context", {"dizzy"}, 16, {"yes": X, "no": 1},
       ["Did the dizziness start when you stood up?", "Did you feel dizzy just after getting up?"],
       ["Le vertige a-t-il commencé en vous levant ?", "Avez-vous eu la tête qui tourne en vous levant ?"],
       ["واش الدوخة بدات ملي نضتي واقف؟", "واش دختي غير نضتي؟"],
       ["هل بدأت الدوخة عندما وقفت؟", "هل شعرت بالدوخة بعد النهوض مباشرة؟"]),
    _q("dizzy_safe", "dizziness", "yn", "symptom", {"dizzy"}, 20, {"yes": -1, "no": 2},
       ["Are you sitting or lying down safely now?", "Are you somewhere safe, sitting or lying down?"],
       ["Êtes-vous assis(e) ou allongé(e) en sécurité ?", "Êtes-vous en sécurité, assis(e) ou allongé(e) ?"],
       ["واش راك جالس ولا ممدود فبلاصة آمنة؟", "واش راك فبلاصة مزيانة، جالس ولا ناعس؟"],
       ["هل أنت جالس أو مستلقٍ بأمان الآن؟", "هل أنت في مكان آمن، جالسًا أو مستلقيًا؟"]),
    _q("dizzy_water", "food_drink", "yn", "context", {"dizzy"}, 8, {"yes": 0, "no": X},
       ["Have you drunk enough water today?", "Did you drink much water today?"],
       ["Avez-vous assez bu d'eau aujourd'hui ?", "Avez-vous bu beaucoup d'eau aujourd'hui ?"],
       ["واش شربتي الما بزاف اليوم؟", "واش شربتي الما كافي اليوم؟"],
       ["هل شربت ما يكفي من الماء اليوم؟", "هل شربت كثيرًا من الماء اليوم؟"]),
    # ---------------------------------------------------------------- pain location
    _q("where_pain", "pain_location", "where", "symptom", {"chest"}, 13, {"chest_center": 1, "arm_jaw_back": 2, "elsewhere": -1},
       ["Where exactly do you feel the discomfort?", "Show me where it hurts the most."],
       ["Où sentez-vous la gêne exactement ?", "Où avez-vous le plus mal ?"],
       ["فين بالضبط كتحس بالألم؟", "فين كيوجعك كثر؟"],
       ["أين تشعر بالانزعاج بالضبط؟", "أين يؤلمك أكثر؟"]),
    _q("where_breath_in", "pain_location", "yn", "symptom", {"chest"}, 7, {"yes": 1, "no": 0},
       ["Does the pain get sharper when you breathe in?", "Does breathing in make the pain worse?"],
       ["La douleur augmente-t-elle quand vous inspirez ?", "Inspirer rend-il la douleur plus forte ?"],
       ["واش الألم كيزيد ملي كتنفس؟", "واش ملي كتجبد النفس كيزيد الوجع؟"],
       ["هل يزداد الألم عند الشهيق؟", "هل يجعل التنفس العميق الألم أسوأ؟"]),
    _q("where_press", "pain_location", "yn", "context", {"chest"}, 6, {"yes": 0, "no": 0},
       ["Does it hurt more when you press on the spot?", "Is the spot sore when you touch it?"],
       ["Est-ce plus douloureux quand vous appuyez dessus ?", "L'endroit est-il sensible au toucher ?"],
       ["واش كيوجعك كثر ملي كتضغط عليه؟", "واش البلاصة كتوجع ملي كتقيسها؟"],
       ["هل يزداد الألم عند الضغط على المكان؟", "هل المكان مؤلم عند لمسه؟"]),
    # ---------------------------------------------------------------- exertion
    _q("exert_now", "exertion", "yn", "context", {"unexplained", "hr_high"}, 18, {"yes": X, "no": 1},
       ["Were you active just now, like walking fast or stairs?", "Did you just walk fast or climb stairs?"],
       ["Étiez-vous actif(ve) à l'instant, marche rapide ou escaliers ?", "Venez-vous de marcher vite ou de monter des escaliers ?"],
       ["واش كنتي كتحرك دابا، تمشي بزربة ولا تطلع الدروج؟", "واش غير مشيتي بزربة ولا طلعتي الدروج؟"],
       ["هل كنت نشيطًا للتو، كالمشي السريع أو الدرج؟", "هل مشيت بسرعة أو صعدت الدرج للتو؟"]),
    _q("exert_sport", "exertion", "yn", "context", {"unexplained", "hr_high"}, 17, {"yes": X, "no": 1},
       ["Were you exercising or doing sport?", "Have you just done some sport or training?"],
       ["Faisiez-vous du sport ?", "Venez-vous de faire du sport ou un entraînement ?"],
       ["واش كنتي كدير الرياضة؟", "واش غير ساليتي شي رياضة ولا تمرين؟"],
       ["هل كنت تمارس الرياضة؟", "هل أنهيت تمرينًا رياضيًا للتو؟"], boost={"athlete": 3}),
    _q("exert_carry", "exertion", "yn", "context", {"unexplained", "hr_high"}, 16, {"yes": X, "no": 1},
       ["Did you just carry something heavy?", "Were you lifting or carrying a heavy load?"],
       ["Venez-vous de porter quelque chose de lourd ?", "Souleviez-vous une charge lourde ?"],
       ["واش هزيتي شي حاجة تقيلة دابا؟", "واش كنتي كتهز شي حاجة تقيلة؟"],
       ["هل حملت شيئًا ثقيلًا للتو؟", "هل كنت ترفع أو تحمل حملًا ثقيلًا؟"]),
    _q("exert_restricted", "exertion", "yn", "context", {"unexplained", "hr_high", "restrict_exercise"}, 19, {"yes": X, "no": 1},
       ["Your plan says to avoid heavy effort. Were you making one?", "Were you doing heavy effort, which your plan advises against?"],
       ["Votre plan déconseille les gros efforts. En faisiez-vous un ?", "Faisiez-vous un gros effort, déconseillé par votre plan ?"],
       ["الخطة ديالك كتقول بلا مجهود كبير. واش كنتي كدير شي مجهود؟", "واش كنتي كدير مجهود كبير، اللي ماشي مزيان ليك؟"],
       ["خطتك تنصح بتجنب المجهود الكبير. هل كنت تبذل مجهودًا؟", "هل كنت تبذل مجهودًا كبيرًا لا تنصح به خطتك؟"]),
    # ---------------------------------------------------------------- rest
    _q("rest_settle", "rest", "yn", "symptom", {"fine", "explained"}, 6, {"yes": -1, "no": 1},
       ["Is your heart calming down now that you rest?", "Does your heartbeat slow down when you sit?"],
       ["Votre cœur se calme-t-il maintenant que vous vous reposez ?", "Votre cœur ralentit-il quand vous vous asseyez ?"],
       ["واش قلبك كيهدن ملي كترتاح؟", "واش دقات قلبك كيتقصو ملي كتجلس؟"],
       ["هل يهدأ قلبك الآن وأنت ترتاح؟", "هل تتباطأ نبضات قلبك عندما تجلس؟"]),
    _q("rest_started", "rest", "yn", "context", {"unexplained"}, 11, {"yes": 1, "no": 0},
       ["Were you sitting or resting when this started?", "Did this begin while you were at rest?"],
       ["Étiez-vous assis(e) ou au repos quand cela a commencé ?", "Cela a-t-il commencé au repos ?"],
       ["واش كنتي جالس ولا مرتاح ملي بدا هادشي؟", "واش هادشي بدا وانت مرتاح؟"],
       ["هل كنت جالسًا أو مرتاحًا عندما بدأ هذا؟", "هل بدأ هذا وأنت في راحة؟"]),
    _q("rest_long", "rest", "yn", "symptom", {"symptomatic"}, 10, {"yes": 1, "no": 0},
       ["Has this lasted more than ten minutes?", "Has it been going on for over ten minutes?"],
       ["Cela dure-t-il depuis plus de dix minutes ?", "Est-ce que ça dure depuis plus de dix minutes ?"],
       ["واش هادشي فايت عشر دقايق؟", "واش هادي كثر من عشر دقايق وهو كاين؟"],
       ["هل استمر هذا أكثر من عشر دقائق؟", "هل مضى على هذا أكثر من عشر دقائق؟"]),
    # ---------------------------------------------------------------- medicine taken
    _q("med_today", "medicine", "yn", "context", {"has_med"}, 9, {"yes": 0, "no": 1},
       ["Did you take your heart medicine today?", "Have you taken today's medicine?"],
       ["Avez-vous pris votre médicament pour le cœur aujourd'hui ?", "Avez-vous pris vos médicaments du jour ?"],
       ["واش خديتي دوا القلب اليوم؟", "واش خديتي الدوا ديال اليوم؟"],
       ["هل تناولت دواء القلب اليوم؟", "هل تناولت دواء اليوم؟"], boost={"missed_med": 6}),
    _q("med_morning", "medicine", "yn", "context", {"has_med", "morning_med"}, 10, {"yes": 0, "no": 1},
       ["Did you take your morning medicine?", "Was this morning's medicine taken?"],
       ["Avez-vous pris votre médicament du matin ?", "Le médicament du matin a-t-il été pris ?"],
       ["واش خديتي دوا الصباح؟", "واش دوا الصباح تاخذ؟"],
       ["هل تناولت دواء الصباح؟", "هل أُخذ دواء هذا الصباح؟"], boost={"missed_med": 6}),
    _q("med_evening", "medicine", "yn", "context", {"has_med", "evening_med"}, 10, {"yes": 0, "no": 1},
       ["Did you take your evening medicine yesterday?", "Was last night's medicine taken?"],
       ["Avez-vous pris votre médicament du soir hier ?", "Le médicament d'hier soir a-t-il été pris ?"],
       ["واش خديتي دوا العشية البارح؟", "واش دوا الليلة اللي فاتت تاخذ؟"],
       ["هل تناولت دواء المساء أمس؟", "هل أُخذ دواء الليلة الماضية؟"], boost={"missed_med": 6}),
    _q("med_new", "medicine", "yn", "context", {"has_med", "symptomatic"}, 5, {"yes": 1, "no": 0},
       ["Did you start a new medicine recently?", "Have you changed any medicine lately?"],
       ["Avez-vous commencé un nouveau médicament récemment ?", "Avez-vous changé de médicament dernièrement ?"],
       ["واش بديتي شي دوا جديد مؤخرا؟", "واش بدلتي شي دوا هاد الأيام؟"],
       ["هل بدأت دواءً جديدًا مؤخرًا؟", "هل غيرت أي دواء مؤخرًا؟"]),
    # ---------------------------------------------------------------- missed doses
    _q("missed_week", "missed_doses", "yn", "context", {"has_med", "missed_med"}, 9, {"yes": 1, "no": 0},
       ["Did you miss any medicine doses this week?", "Have you forgotten any pills this week?"],
       ["Avez-vous oublié des prises cette semaine ?", "Avez-vous sauté des comprimés cette semaine ?"],
       ["واش نسيتي شي دوا هاد السيمانة؟", "واش فاتك شي حبة هاد السيمانة؟"],
       ["هل فاتتك أي جرعة هذا الأسبوع؟", "هل نسيت أي حبوب هذا الأسبوع؟"]),
    _q("missed_double", "missed_doses", "yn", "context", {"has_med", "symptomatic"}, 4, {"yes": 1, "no": 0},
       ["Did you take an extra dose by mistake?", "Could the pills have been taken twice by mistake?"],
       ["Avez-vous pris une dose en trop par erreur ?", "Auriez-vous pris vos comprimés deux fois ?"],
       ["واش خديتي دوا زايد بالغلط؟", "واش يمكن خديتي الدوا جوج مرات؟"],
       ["هل تناولت جرعة إضافية بالخطأ؟", "هل يمكن أنك تناولت الحبوب مرتين؟"]),
    # ---------------------------------------------------------------- food and drink
    _q("food_coffee", "food_drink", "yn", "context", {"unexplained", "hr_high"}, 13, {"yes": X, "no": 0},
       ["Did you drink coffee, tea or an energy drink recently?", "Have you had strong coffee or tea just now?"],
       ["Avez-vous bu du café, du thé ou une boisson énergisante ?", "Venez-vous de boire un café ou un thé fort ?"],
       ["واش شربتي قهوة، أتاي ولا شي مشروب طاقة؟", "واش غير شربتي قهوة ولا أتاي قوي؟"],
       ["هل شربت قهوة أو شايًا أو مشروب طاقة مؤخرًا؟", "هل شربت قهوة أو شايًا قويًا للتو؟"], boost={"restrict_coffee": 6}),
    _q("food_meal", "food_drink", "yn", "context", {"unexplained"}, 8, {"yes": X, "no": 0},
       ["Did you just eat a big meal?", "Have you eaten a large meal in the last hour?"],
       ["Venez-vous de faire un gros repas ?", "Avez-vous mangé copieusement dans l'heure ?"],
       ["واش غير كليتي ماكلة كبيرة؟", "واش كليتي بزاف فهاد الساعة؟"],
       ["هل تناولت وجبة كبيرة للتو؟", "هل أكلت وجبة كبيرة في الساعة الأخيرة؟"]),
    _q("food_what", "food_drink", "food", "context", {"unexplained", "hr_high"}, 12, {"coffee_tea": X, "big_meal": X, "alcohol": 0, "nothing": 0},
       ["Anything special to eat or drink just now?", "What did you last eat or drink?"],
       ["Avez-vous mangé ou bu quelque chose de particulier ?", "Qu'avez-vous mangé ou bu en dernier ?"],
       ["واش كليتي ولا شربتي شي حاجة خاصة؟", "شنو آخر حاجة كليتي ولا شربتي؟"],
       ["هل أكلت أو شربت شيئًا مميزًا؟", "ما آخر شيء أكلته أو شربته؟"]),
    _q("food_alcohol", "food_drink", "yn", "context", {"palpitations"}, 7, {"yes": 1, "no": 0},
       ["Did you drink alcohol today?", "Have you had any alcohol today?"],
       ["Avez-vous bu de l'alcool aujourd'hui ?", "Avez-vous pris de l'alcool aujourd'hui ?"],
       ["واش شربتي الشراب اليوم؟", "واش شربتي شي كحول اليوم؟"],
       ["هل شربت كحولًا اليوم؟", "هل تناولت أي كحول اليوم؟"]),
    # ---------------------------------------------------------------- sleep
    _q("sleep_woke", "sleep", "yn", "context", {"night"}, 14, {"yes": 0, "no": 0},
       ["Did you just wake up suddenly?", "Did something wake you up just now?"],
       ["Venez-vous de vous réveiller brusquement ?", "Quelque chose vient-il de vous réveiller ?"],
       ["واش غير فقتي فجأة؟", "واش شي حاجة فيقاتك دابا؟"],
       ["هل استيقظت فجأة للتو؟", "هل أيقظك شيء ما للتو؟"]),
    _q("sleep_bad", "sleep", "yn", "context", {"tired"}, 12, {"yes": X, "no": 1},
       ["Did you sleep badly last night?", "Was your sleep poor last night?"],
       ["Avez-vous mal dormi la nuit dernière ?", "Votre sommeil a-t-il été mauvais cette nuit ?"],
       ["واش نعستي خايب البارح؟", "واش النعاس ديالك كان قليل البارح؟"],
       ["هل نمت بشكل سيئ الليلة الماضية؟", "هل كان نومك سيئًا الليلة الماضية؟"], boost={"insomnia": 6}),
    _q("sleep_dream", "sleep", "yn", "context", {"night", "unexplained"}, 13, {"yes": X, "no": 0},
       ["Did a bad dream or a noise wake you?", "Were you woken by a nightmare or a sound?"],
       ["Un cauchemar ou un bruit vous a-t-il réveillé(e) ?", "Avez-vous été réveillé(e) par un rêve ou un bruit ?"],
       ["واش فيقك شي حلم خايب ولا صداع؟", "واش فقتي بسباب كابوس ولا حس؟"],
       ["هل أيقظك حلم سيئ أو ضجيج؟", "هل استيقظت بسبب كابوس أو صوت؟"]),
    # ---------------------------------------------------------------- stress
    _q("stress_now", "stress", "stress", "context", {"unexplained"}, 12, {"calm": 1, "stressed": X, "very_stressed": X},
       ["Are you feeling stressed or upset right now?", "How calm do you feel right now?"],
       ["Êtes-vous stressé(e) ou contrarié(e) en ce moment ?", "À quel point vous sentez-vous calme ?"],
       ["واش راك متقلق ولا متوتر دابا؟", "قداش راك هاني دابا؟"],
       ["هل تشعر بالتوتر أو الانزعاج الآن؟", "ما مدى شعورك بالهدوء الآن؟"], boost={"anxious": 8}),
    _q("stress_event", "stress", "yn", "context", {"unexplained"}, 9, {"yes": X, "no": 0},
       ["Did something worrying just happen?", "Did you just get upsetting news?"],
       ["Quelque chose d'inquiétant vient-il d'arriver ?", "Venez-vous d'apprendre une mauvaise nouvelle ?"],
       ["واش وقعت شي حاجة قلقاتك دابا؟", "واش جاك شي خبر خايب؟"],
       ["هل حدث شيء مقلق للتو؟", "هل تلقيت خبرًا مزعجًا للتو؟"], boost={"anxious": 4}),
    _q("stress_usual", "stress", "yn", "context", {"anxious"}, 15, {"yes": X, "no": 1},
       ["Does this feel like the worry you often have?", "Is this the same nervous feeling you know well?"],
       ["Est-ce comme l'inquiétude que vous ressentez souvent ?", "Est-ce la même nervosité que vous connaissez bien ?"],
       ["واش هادشي بحال القلق اللي كيجيك ديما؟", "واش هادي نفس التوتر اللي كتعرف مزيان؟"],
       ["هل يشبه هذا القلق الذي تشعر به غالبًا؟", "هل هذا الشعور بالتوتر نفسه الذي تعرفه جيدًا؟"]),
    # ---------------------------------------------------------------- appointments
    _q("appt_recent", "appointments", "yn", "context", {"decide_doctor"}, 3, {"yes": 0, "no": 0},
       ["Have you seen your doctor in the last month?", "Did you visit your doctor recently?"],
       ["Avez-vous vu votre médecin le mois dernier ?", "Êtes-vous allé(e) chez le médecin récemment ?"],
       ["واش شفتي الطبيب ديالك هاد الشهر؟", "واش مشيتي عند الطبيب مؤخرا؟"],
       ["هل رأيت طبيبك خلال الشهر الماضي؟", "هل زرت طبيبك مؤخرًا؟"]),
    _q("appt_planned", "appointments", "yn", "context", {"decide_doctor", "has_med"}, 2, {"yes": 0, "no": 0},
       ["Is a doctor's appointment planned soon?", "Is a visit to your doctor already booked?"],
       ["Avez-vous un rendez-vous médical prévu bientôt ?", "Une visite chez le médecin est-elle déjà prévue ?"],
       ["واش عندك موعد مع الطبيب قريب؟", "واش عندك شي زيارة للطبيب محجوزة؟"],
       ["هل لديك موعد طبي قريب؟", "هل زيارة الطبيب محجوزة بالفعل؟"]),
    # ---------------------------------------------------------------- previous alerts
    _q("prev_same", "previous_alerts", "yn", "context", {"recent_alert", "symptomatic"}, 11, {"yes": 0, "no": 1},
       ["Does this feel like your last alert?", "Is this similar to what happened last time?"],
       ["Est-ce comme lors de votre dernière alerte ?", "Est-ce semblable à la dernière fois ?"],
       ["واش هادشي بحال التنبيه اللي فات؟", "واش هادي بحال المرة اللي فاتت؟"],
       ["هل يشبه هذا تنبيهك السابق؟", "هل هذا مشابه لما حدث المرة الماضية؟"]),
    _q("prev_worse", "previous_alerts", "yn", "symptom", {"recent_alert", "symptomatic"}, 15, {"yes": 2, "no": 0},
       ["Is this worse than last time?", "Does it feel stronger than your last alert?"],
       ["Est-ce pire que la dernière fois ?", "Est-ce plus fort que lors de votre dernière alerte ?"],
       ["واش هادشي كثر من المرة اللي فاتت؟", "واش هاد المرة أقوى من التنبيه اللي فات؟"],
       ["هل هذا أسوأ من المرة الماضية؟", "هل هو أقوى من تنبيهك السابق؟"], boost={"recent_emergency": 6}),
    _q("prev_again", "previous_alerts", "yn", "context", {"recent_emergency"}, 12, {"yes": 1, "no": 0},
       ["Since your recent emergency, did you feel this way again?", "Have you felt like this since your recent emergency?"],
       ["Depuis votre récente urgence, avez-vous ressenti cela à nouveau ?", "Avez-vous ressenti cela depuis votre urgence récente ?"],
       ["من بعد الطوارئ اللي فاتت، واش حسيتي بهادشي عاوتاني؟", "واش حسيتي بحال هادشي من بعد الطوارئ الأخيرة؟"],
       ["منذ حالتك الطارئة الأخيرة، هل شعرت بهذا مجددًا؟", "هل شعرت بهذا منذ حالتك الطارئة الأخيرة؟"]),
    # ---------------------------------------------------------------- time of day
    _q("tod_morning", "time_of_day", "yn", "context", {"morning", "dizzy"}, 9, {"yes": X, "no": 0},
       ["Did this start right after getting out of bed?", "Did it begin as you got up this morning?"],
       ["Cela a-t-il commencé en sortant du lit ?", "Cela a-t-il commencé au lever ce matin ?"],
       ["واش بدا هادشي غير نضتي من الفراش؟", "واش بدا ملي نضتي هاد الصباح؟"],
       ["هل بدأ هذا بعد النهوض من السرير مباشرة؟", "هل بدأ عندما نهضت هذا الصباح؟"]),
    _q("tod_asleep", "time_of_day", "yn", "context", {"night", "hr_low"}, 14, {"yes": X, "no": 1},
       ["Were you asleep when this started?", "Was this while you were sleeping?"],
       ["Dormiez-vous quand cela a commencé ?", "Était-ce pendant votre sommeil ?"],
       ["واش كنتي ناعس ملي بدا هادشي؟", "واش هادشي كان وانت ناعس؟"],
       ["هل كنت نائمًا عندما بدأ هذا؟", "هل كان ذلك أثناء نومك؟"]),
    _q("tod_evening", "time_of_day", "yn", "context", {"evening", "unexplained"}, 7, {"yes": X, "no": 0},
       ["Has it been a long, busy day for you?", "Are you worn out after a busy day?"],
       ["Avez-vous eu une longue journée chargée ?", "Êtes-vous épuisé(e) après une journée chargée ?"],
       ["واش كان نهار طويل وعامر بالخدمة؟", "واش راك عيان من بعد نهار عامر؟"],
       ["هل كان يومك طويلًا ومزدحمًا؟", "هل أنت مرهق بعد يوم مزدحم؟"]),
    # ---------------------------------------------------------------- fall
    _q("fall_head", "fall", "yn", "red_flag", {"fall"}, 40, {"yes": E, "no": 0},
       ["Did you hit your head when you fell?", "Did your head hit something in the fall?"],
       ["Vous êtes-vous cogné la tête en tombant ?", "Votre tête a-t-elle heurté quelque chose ?"],
       ["واش ضربتي راسك ملي طحتي؟", "واش راسك تضرب فشي حاجة ملي طحتي؟"],
       ["هل ارتطم رأسك عندما سقطت؟", "هل اصطدم رأسك بشيء أثناء السقوط؟"]),
    _q("fall_stand", "fall", "stand", "symptom", {"fall"}, 25, {"can_stand": 0, "cant_stand": 3},
       ["Can you stand up on your own?", "Are you able to get up by yourself?"],
       ["Pouvez-vous vous relever seul(e) ?", "Arrivez-vous à vous lever tout(e) seul(e) ?"],
       ["واش تقدر توقف بوحدك؟", "واش تقدر تنوض بوحدك؟"],
       ["هل تستطيع الوقوف بمفردك؟", "هل يمكنك النهوض وحدك؟"]),
    _q("fall_kind", "fall", "fall_kind", "symptom", {"fall"}, 20, {"tripped": X, "no_warning": 2},
       ["Did you trip, or fall without any warning?", "Was it a trip, or did you just collapse?"],
       ["Avez-vous trébuché, ou êtes-vous tombé(e) sans prévenir ?", "Avez-vous trébuché ou vous êtes-vous effondré(e) ?"],
       ["واش تعثرتي، ولا طحتي بلا ما تحس؟", "واش تعثرتي ولا غير طحتي بوحدك؟"],
       ["هل تعثرت أم سقطت دون أي إنذار؟", "هل كان تعثرًا أم انهرت فجأة؟"]),
    _q("fall_hurt", "fall", "yn", "symptom", {"fall"}, 15, {"yes": 1, "no": 0},
       ["Does anything hurt after the fall?", "Are you in pain anywhere after falling?"],
       ["Avez-vous mal quelque part après la chute ?", "Ressentez-vous une douleur après la chute ?"],
       ["واش كيوجعك شي بلاصة من بعد الطيحة؟", "واش فيك شي وجع من بعد ما طحتي؟"],
       ["هل يؤلمك شيء بعد السقوط؟", "هل تشعر بألم في أي مكان بعد السقوط؟"]),
    # ---------------------------------------------------------------- palpitations
    _q("palp_racing", "palpitations", "yn", "symptom", {"hr_high", "unexplained"}, 10, {"yes": 1, "no": 0},
       ["Does your heart feel like it is racing or pounding?", "Can you feel your heart beating hard?"],
       ["Sentez-vous votre cœur battre très vite ou très fort ?", "Sentez-vous votre cœur cogner fort ?"],
       ["واش كتحس قلبك كيضرب بزربة ولا بقوة؟", "واش كتحس بقلبك كيدق بجهد؟"],
       ["هل تشعر أن قلبك يتسارع أو يخفق بقوة؟", "هل تشعر بنبضات قلبك القوية؟"]),
    _q("palp_irregular", "palpitations", "yn", "symptom", {"palpitations"}, 20, {"yes": 2, "no": 0},
       ["Does your heartbeat feel irregular or skipping?", "Does your heart seem to skip or stumble?"],
       ["Vos battements semblent-ils irréguliers ou sauter ?", "Votre cœur semble-t-il sauter des battements ?"],
       ["واش دقات قلبك ماشي منتظمة ولا كتطيح؟", "واش قلبك كيبان كيتلف شي دقات؟"],
       ["هل تبدو نبضات قلبك غير منتظمة أو متقطعة؟", "هل يبدو أن قلبك يتخطى نبضات؟"]),
    _q("palp_before", "palpitations", "yn", "context", {"palpitations"}, 14, {"yes": -1, "no": 1},
       ["Have you felt this racing before?", "Is this racing heart something you know?"],
       ["Avez-vous déjà ressenti ces palpitations ?", "Connaissez-vous déjà ce cœur qui s'emballe ?"],
       ["واش حسيتي بهاد الخفقان قبل؟", "واش هاد الدقان كتعرفو من قبل؟"],
       ["هل شعرت بهذا الخفقان من قبل؟", "هل تعرف هذا الخفقان من قبل؟"], boost={"palp_history": 6}),
    _q("palp_sudden", "palpitations", "yn", "symptom", {"palpitations"}, 12, {"yes": 1, "no": 0},
       ["Did the racing start suddenly?", "Did your heart start racing all at once?"],
       ["Les palpitations ont-elles commencé brusquement ?", "Votre cœur s'est-il emballé d'un coup ?"],
       ["واش الخفقان بدا فجأة؟", "واش قلبك بدا كيضرب بزربة دقة وحدة؟"],
       ["هل بدأ الخفقان فجأة؟", "هل بدأ قلبك يتسارع دفعة واحدة؟"]),
    # ---------------------------------------------------------------- fatigue
    _q("tired_weak", "fatigue", "yn", "red_flag", {"tired"}, 30, {"yes": E, "no": 0},
       ["Do you feel so weak you might collapse?", "Do you feel close to collapsing?"],
       ["Vous sentez-vous si faible que vous pourriez tomber ?", "Avez-vous l'impression d'être près de vous effondrer ?"],
       ["واش راك ضعيف حتى غادي تطيح؟", "واش كتحس قريب تطيح؟"],
       ["هل تشعر بضعف شديد قد يجعلك تنهار؟", "هل تشعر أنك على وشك الانهيار؟"]),
    _q("tired_unusual", "fatigue", "yn", "symptom", {"tired"}, 15, {"yes": 1, "no": -1},
       ["Are you more tired than usual today?", "Is your tiredness unusual for you?"],
       ["Êtes-vous plus fatigué(e) que d'habitude ?", "Cette fatigue est-elle inhabituelle pour vous ?"],
       ["واش راك عيان كثر من العادة اليوم؟", "واش هاد العيا ماشي عادي عندك؟"],
       ["هل أنت متعب أكثر من المعتاد اليوم؟", "هل هذا التعب غير معتاد بالنسبة لك؟"]),
    _q("tired_slow_usual", "fatigue", "yn", "context", {"hr_low"}, 16, {"yes": X, "no": 2},
       ["Is a slow heartbeat normal for you, like after training?", "Do you usually have a slow pulse at rest?"],
       ["Un cœur lent est-il habituel pour vous, comme après l'entraînement ?", "Avez-vous d'habitude un pouls lent au repos ?"],
       ["واش القلب البطيء عادي عندك، بحال من بعد التمرين؟", "واش ديما النبض ديالك بطيء وانت مرتاح؟"],
       ["هل النبض البطيء طبيعي لديك، كما بعد التدريب؟", "هل نبضك بطيء عادة في الراحة؟"], boost={"athlete": 8, "low_baseline": 8}),
    _q("tired_days", "fatigue", "yn", "context", {"tired"}, 10, {"yes": 1, "no": 0},
       ["Have you been tired for several days?", "Has this tiredness lasted a few days?"],
       ["Êtes-vous fatigué(e) depuis plusieurs jours ?", "Cette fatigue dure-t-elle depuis quelques jours ?"],
       ["واش عندك العيا شحال هادي أيام؟", "واش هاد العيا فيك من شي أيام؟"],
       ["هل أنت متعب منذ عدة أيام؟", "هل استمر هذا التعب بضعة أيام؟"]),
    _q("hr_low_dizzy", "dizziness", "yn", "symptom", {"hr_low", "unexplained"}, 15, {"yes": 2, "no": -1},
       ["Do you feel light-headed or faint at all?", "Is your head spinning, even a little?"],
       ["Avez-vous la tête légère ou envie de vous évanouir ?", "La tête vous tourne-t-elle, même un peu ?"],
       ["واش كتحس راسك خفيف ولا غادي يغمى عليك؟", "واش راسك كيدور، ولو شوية؟"],
       ["هل تشعر بخفة في الرأس أو بالإغماء؟", "هل يدور رأسك ولو قليلًا؟"]),
]

BY_ID: dict[str, BankQuestion] = {q.qid: q for q in BANK}


def _check_bank() -> None:
    for q in BANK:
        assert q.choices in CHOICE_SETS, q.qid
        counts = {len(q.text[l]) for l in LANGS}
        assert counts == {2}, f"{q.qid}: every language needs exactly 2 paraphrases"
        for lang in LANGS:
            for t in q.text[lang]:
                assert 0 < len(t.split()) < 15, f"{q.qid}/{lang}: '{t}' must be under 15 words"


_check_bank()


# ------------------------------------------------------------------ keys stored on questions: "b.<qid>.<paraphrase>"
def make_key(qid: str, paraphrase: int) -> str:
    return f"b.{qid}.{paraphrase}"


def parse_key(key: str | None) -> tuple[BankQuestion, int] | None:
    if not key or not key.startswith("b."):
        return None
    try:
        _, qid, p = key.split(".")
        return BY_ID[qid], int(p)
    except (ValueError, KeyError):
        return None


def text(key: str, lang: str) -> str:
    q, p = parse_key(key)
    return q.text.get(lang, q.text["en"])[p]


def choices(key: str, lang: str) -> list[dict]:
    q, _ = parse_key(key)
    return [{"value": v, "label": lab.get(lang) or lab["en"]} for v, lab in CHOICE_SETS[q.choices]]


def label(key: str, value: str, lang: str) -> str | None:
    """The label of an answer value in `lang` (None for free text)."""
    q, _ = parse_key(key)
    for v, lab in CHOICE_SETS[q.choices]:
        if v == value:
            return lab.get(lang) or lab["en"]
    return None
