"""Patient-facing text. Darija (Arabic script) is the default; fr/en for NFR5.
NOTE: the Darija strings are a first draft and need review by a native speaker."""

LANGS = ("darija", "fr", "en")

# Question catalog used by the mock model (a real LLM may write its own text).
QUESTIONS: dict[str, dict] = {
    "how_feel": {
        "text": {
            "darija": "كيفاش كتحس دابا؟",
            "fr": "Comment vous sentez-vous maintenant ?",
            "en": "How do you feel right now?",
        },
        "choices": [
            ("fine", {"darija": "مزيان", "fr": "Bien", "en": "I feel fine"}),
            ("chest", {"darija": "ألم فالصدر", "fr": "Gêne dans la poitrine", "en": "Chest discomfort"}),
            ("dizzy", {"darija": "دوخة", "fr": "Étourdi(e)", "en": "Dizzy"}),
            ("not_sure", {"darija": "ما عرفتش", "fr": "Je ne sais pas", "en": "I'm not sure"}),
            ("cant_breathe", {"darija": "ما قادرش نتنفس", "fr": "Je ne peux pas respirer", "en": "I can't breathe"}),
            ("need_help", {"darija": "بغيت المساعدة", "fr": "J'ai besoin d'aide", "en": "I need help"}),
        ],
    },
    "exertion": {
        "text": {
            "darija": "واش دّرتي مجهود دابا؟ (رياضة، طلعتي الدرج...)",
            "fr": "Venez-vous de faire un effort ? (sport, escaliers...)",
            "en": "Did you just exert yourself? (sport, stairs...)",
        },
        "choices": [
            ("yes", {"darija": "إيه", "fr": "Oui", "en": "Yes"}),
            ("no", {"darija": "لا", "fr": "Non", "en": "No"}),
            ("not_sure", {"darija": "ما عرفتش", "fr": "Je ne sais pas", "en": "Not sure"}),
        ],
    },
    "persists_at_rest": {
        "text": {
            "darija": "واش هاد الإحساس مازال كاين وانت كتّرتاح؟",
            "fr": "Cette sensation continue-t-elle au repos ?",
            "en": "Does this feeling continue while you rest?",
        },
        "choices": [
            ("yes", {"darija": "إيه", "fr": "Oui", "en": "Yes"}),
            ("no", {"darija": "لا", "fr": "Non", "en": "No"}),
            ("not_sure", {"darija": "ما عرفتش", "fr": "Je ne sais pas", "en": "Not sure"}),
        ],
    },
    "medicine": {
        "text": {
            "darija": "واش خديتي الدوا ديالك اليوم؟",
            "fr": "Avez-vous pris vos médicaments aujourd'hui ?",
            "en": "Did you take your medicine today?",
        },
        "choices": [
            ("yes", {"darija": "إيه", "fr": "Oui", "en": "Yes"}),
            ("no", {"darija": "لا", "fr": "Non", "en": "No"}),
            ("not_sure", {"darija": "ما عرفتش", "fr": "Je ne sais pas", "en": "Not sure"}),
        ],
    },
}

MESSAGES: dict[str, dict[str, str]] = {
    "idle_ok": {"darija": "كلشي مزيان", "fr": "Tout va bien", "en": "All good"},
    "idle_careful": {"darija": "انتبه، قراءة غير عادية", "fr": "Attention, mesure inhabituelle", "en": "Careful, unusual reading"},
    "recorded": {"darija": "تسجل الجواب ✓", "fr": "Réponse enregistrée ✓", "en": "Answer recorded ✓"},
    "false_alarm": {
        "darija": "سالينا التحقق. كمل المراقبة. ما تخبر حتى واحد.",
        "fr": "Vérification terminée. Continuez la surveillance. Aucun proche prévenu.",
        "en": "Check-in complete. Continue monitoring. No caregiver was notified.",
    },
    "stopped": {"darija": "تحبس الفحص. شكرا.", "fr": "Vérification arrêtée. Merci.", "en": "Check-in stopped. Thank you."},
    "need_doctor": {
        "darija": "ما كاين والو مستعجل. المرة الجاية سير عند الطبيب.",
        "fr": "Consultez votre médecin au sujet de cette mesure. Demandez une aide urgente si les symptômes empirent.",
        "en": "Arrange a medical consultation about this reading. Seek urgent help if symptoms worsen.",
    },
    "ask_caregiver": {
        "darija": "واش نخبرو الأشخاص اللي كيتقلقو عليك؟",
        "fr": "Dois-je prévenir vos proches ?",
        "en": "Shall I tell your caregivers?",
    },
    "declined": {
        "darija": "مزيان، ما غنخبرو حتى واحد. ملي تحتاج، عاود ضغط.",
        "fr": "D'accord, je ne préviens personne. Si besoin, appuyez à nouveau.",
        "en": "OK, I will not notify anyone. Press again if you need help.",
    },
    "emergency_cancel": {
        "darija": "غادي نتصل بالإسعاف دابا. بغيتي توقف؟",
        "fr": "J'appelle les secours dans quelques secondes. Annuler ?",
        "en": "Calling for help in a few seconds. Cancel?",
    },
    "cancelled": {
        "darija": "تلغى النداء. تسجل كإنذار خاطئ.",
        "fr": "Appel annulé. Enregistré comme fausse alerte.",
        "en": "Cancelled. Logged as a false alarm.",
    },
    "waiting_caregiver": {
        "darija": "تصيفط التنبيه. كنتسناو شي واحد يأكد.",
        "fr": "Alerte envoyée. J'attends qu'un proche confirme.",
        "en": "Alert sent. Waiting for a caregiver to confirm.",
    },
    "caregiver_confirmed": {
        "darija": "واحد من المقربين توصل بالتنبيه.",
        "fr": "Un proche a reçu l'alerte.",
        "en": "A caregiver received the notification.",
    },
    "calling": {
        "darija": "كنتصلو بالإسعاف (15). بقا هنا.",
        "fr": "J'appelle les secours (15). Restez calme.",
        "en": "Calling emergency services (15). Stay calm.",
    },
    "call_placed": {
        "darija": "تم الاتصال بالإسعاف. هادشي ماكيعنيش بلي وصلو، بقا هنا.",
        "fr": "Appel passé. Cela ne confirme pas que les secours arrivent.",
        "en": "Call placed. This does not confirm that help is on the way.",
    },
    "call_failed": {
        "darija": "ما قدرناش نتصلو. صيفطنا SMS للمقربين.",
        "fr": "Appel impossible. SMS envoyé à vos proches.",
        "en": "Could not place the call. SMS sent to your contacts.",
    },
    "no_answer": {
        "darija": "ما جاوبتيش، كنتعاملو معاها كحالة استعجال.",
        "fr": "Pas de réponse : je traite cela comme une urgence.",
        "en": "No answer: I am treating this as an emergency.",
    },
    "limit": {
        "darija": "ما قدرتش نكمل الفحص. غادي نخبر المقربين ديالك.",
        "fr": "Je n'ai pas pu finir la vérification. Je préviens vos proches.",
        "en": "I could not finish checking. I am telling your caregivers.",
    },
    "no_setup": {
        "darija": "ما كاين حتى واحد مسجل باش نخبروه. عيط للإسعاف (15) بوحدك.",
        "fr": "Aucun proche ni consentement d'urgence configuré. Appelez le 15 vous-même.",
        "en": "No emergency consent or caregivers are set up. Please call 15 yourself.",
    },
    "unsure": {
        "darija": "ما متأكدش. كنفضل نخبرو المقربين.",
        "fr": "Je ne suis pas sûr. Je préfère prévenir vos proches.",
        "en": "I am not sure. To be safe, I will tell your caregivers.",
    },
}


# Delivery status shown to the patient. Honest wording: never imply help arrived without confirmation.
ACTION_LABELS: dict[str, dict[str, str]] = {
    "pending": {"darija": "كنتسناو", "fr": "En attente", "en": "Waiting"},
    "sent": {"darija": "تصيفط (ما تأكدش الوصول)", "fr": "Envoyé (réception non confirmée)", "en": "Sent (delivery not confirmed)"},
    "delivered": {"darija": "وصل (مازال ما تشافش)", "fr": "Reçu (pas encore lu)", "en": "Delivered (not yet seen)"},
    "seen": {"darija": "تشاف (مازال ما تأكدش)", "fr": "Lu (pas encore confirmé)", "en": "Seen (not yet acknowledged)"},
    "acknowledged": {"darija": "واحد من المقربين أكد", "fr": "Confirmé par un proche", "en": "Acknowledged by a caregiver"},
    "declined": {"darija": "مرفوض", "fr": "Refusé", "en": "Declined"},
    "cancelled": {"darija": "تلغى", "fr": "Annulé", "en": "Cancelled"},
    "failed": {"darija": "ما خدمش", "fr": "Échec", "en": "Failed"},
    "call_sent": {"darija": "تم الاتصال (ماكيعنيش بلي الإسعاف جاي)", "fr": "Appel passé (ne confirme pas l'arrivée des secours)",
                  "en": "Call placed (this does not confirm help is on the way)"},
    "call_failed": {"darija": "الاتصال ما خدمش من بعد بزاف د المحاولات", "fr": "Appel échoué après plusieurs essais",
                    "en": "Call failed after several tries"},
}


def action_label(key: str, lang: str) -> str:
    d = ACTION_LABELS[key]
    return d.get(lang) or d["en"]


def relocalize(text: str | None, lang: str) -> str | None:
    """Patient messages are stored as text in the language active when they were written (sometimes two
    messages joined). Swap every known message into `lang`, so a language change applies to an alert
    that is already running. Unknown text (e.g. written by an LLM) is left as it is."""
    if not text:
        return text
    variants = sorted(((v, d.get(lang) or d["en"]) for d in MESSAGES.values() for v in d.values()),
                      key=lambda p: -len(p[0]))
    out, parts = text, []
    while out:
        for src, dst in variants:
            if out.startswith(src):
                parts.append(dst); out = out[len(src):].lstrip(); break
        else:
            return text  # contains text we don't know: keep the original untouched
    return " ".join(parts)


def t(key: str, lang: str) -> str:
    d = MESSAGES[key]
    return d.get(lang) or d["en"]


def question_text(key: str, lang: str) -> str:
    q = QUESTIONS[key]["text"]
    return q.get(lang) or q["en"]


def question_choices(key: str, lang: str) -> list[dict]:
    return [{"value": v, "label": lab.get(lang) or lab["en"]} for v, lab in QUESTIONS[key]["choices"]]
