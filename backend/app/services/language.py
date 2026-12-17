"""Language support: English, Roman Urdu and Urdu script.

Patients may answer in English, Roman Urdu ("sar mein dard hai") or Urdu script ("سر میں درد").
The clinical engines (routing, red flags, condition scoring) work on English keywords, so
`with_glosses()` appends the English meaning of every Urdu / Roman Urdu term it recognises.
The original answer is always stored unchanged; glosses are only used for matching.

Roman Urdu spelling varies a lot (dard / dared, pait / pet / payt), so patterns allow common variants.
"""
from __future__ import annotations

import re

LANGS = ("en", "ur")

URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# (pattern, English gloss). Patterns are matched on lower-cased text with word-ish boundaries.
_LEX: list[tuple[str, str]] = [
    # --- emergencies (checked by detect_red_flags through the glosses) ---
    (r"(seen[ae]|sine|sinay|chhati|chati|chhaati)(\s+\S+){0,4}?\s*(dard|dared|takleef|dabao|bhaari|bhari|jakr|jakar)", "chest pain"),
    (r"(dil|heart)\s*(ka|ki)?\s*(dora|daura|attack)", "heart attack"),
    (r"saa?ns\s*(nahi|nahin|nai|na)\s*(aa?|a)\s*(rah[ia]|rhi|raha)|saa?ns\s*(lene|leny)\s*(m[ae]i?n|me)\s*(takleef|mushkil|dushwari)|saa?ns\s*(phool|phul|ruk)|dam\s*ghut", "shortness of breath"),
    (r"behosh|be hosh|hosh\s*(kho|nahi|nahin|nai)|ghash", "unconscious"),
    (r"daur[ae]\s*(par|pad|pare)|mirgi", "seizure"),
    (r"khudkushi|khud\s*kushi|apn[ae]\s*(aap|ap)\s*ko\s*(maar|mar|khatam|nuqsan|nuksan)|mar(na)?\s*(jana|chahta|chahti)|zindagi\s*(khatam|bekar)", "suicidal thoughts, want to end my life"),
    (r"khoon\s*(ki)?\s*(ulti|ultee|qai)", "vomiting blood"),
    (r"(khansi|khaansi)\s*(m[ae]i?n|me)\s*khoon", "coughing blood"),
    (r"khoon\s*(bohat|bahut|zyada|ziada)\s*(beh|bah|nikal)|khoon\s*(ruk)\s*(nahi|nahin|nai)", "heavy bleeding"),
    (r"(chehra|chehre|munh|muh)\s*(tedha|terha|latak)|zuban\s*(larkhara|larkhar)|aadh[ae]\s*jism", "stroke, face droop, slurred speech"),
    # --- body parts and symptoms ---
    (r"(sar|sir|sarr)(?![a-z])(\s+\S+){0,4}?\s*(dard|dared|dukh|phat)|sardard|sir\s*dard", "headache"),
    (r"aadh[ae]\s*(sar|sir)|ek\s*taraf|aik\s*taraf|ek\s*side", "one side"),
    (r"dono\s*taraf|poor[ae]\s*(sar|sir)|dono\s*side", "both sides"),
    (r"chakk?ar|chakra|sar\s*ghoom|ghoomta", "dizziness, dizzy"),
    (r"roshni|light\s*(se|say)|dhoop", "light"),
    (r"(tedh[ia]|terh[ia]|teri)\s*(medhi|lakeer|lakeerein|lakeeren|lines)|chamak|jhilmil|sitare", "flashing, zig-zag, aura"),
    (r"shor\b|awaz\s*(se|say)", "noise"),
    (r"(ji|jee|dil)\s*(matla|machla|kharab|ghabra)|matli|mitli|ubkai", "nausea"),
    (r"ulti|ultee|qai|vomit", "vomiting"),
    (r"bukh?aa?r|bukhar|garam\s*(hai|ho|jism)|jism\s*garam", "fever"),
    (r"khaa?nsi|khansee|kahansi", "cough"),
    (r"balgham|bulgham|kaf\b|bal?gam", "phlegm"),
    (r"seeti|siti|sheeti", "wheeze"),
    (r"dam(a|aa)\b|asthma", "asthma"),
    (r"zukaa?m|nazla|nazlah|naak\s*(beh|bah|band)|band\s*naak", "cold, runny nose, blocked nose"),
    (r"chheenk|cheenk|chhink|chhenk", "sneezing"),
    (r"gal[ae]\s*(m[ae]i?n|me)?\s*(dard|kharash|kharaash|kharab|sozish)|gala\s*kharab|galay", "sore throat, throat"),
    (r"(nigal|nigalne|nigalnay)", "swallow"),
    (r"kaa?n\s*(m[ae]i?n|me|ka|se|say)?\s*(dard|pani|peep|beh|sunai)", "ear pain"),
    (r"sunai\s*(nahi|nahin|kam)|ooncha\s*sun", "hearing loss"),
    (r"(pai?t|payt|pet|maid[ae])(?![a-z])(\s+\S+){0,4}?\s*(dard|dared|marod|jalan|kharab)|pait\s*dard", "stomach pain, abdominal pain"),
    (r"(oopar|upar|uper)\s*(wal[ae]\s*)?(pai?t|pet)", "upper stomach"),
    (r"(teza?a?b|tezabiyat|acidity|seene\s*m[ae]i?n\s*jalan|jalan)", "acidity, heartburn, burning"),
    (r"badhazmi|bad\s*hazmi|hazm\s*(nahi|nahin)", "indigestion"),
    (r"khana\s*khane\s*(ke|k)\s*baad|khane\s*k\s*baad", "after food"),
    (r"dast\b|daast|patla\s*pakhana|loose\s*motion|pait\s*chal", "diarrhea, loose motion"),
    (r"qabz|kabz|qabzi|kabzi", "constipation"),
    (r"kamar(\s+\S+){0,4}?\s*(dard|dared)|kamar\s*dard|kamr", "back pain, lower back"),
    (r"ghutn[ae]|ghutnay|ghutno", "knee, joint pain"),
    (r"jor\b|joron|jodon|jodo\b", "joint pain"),
    (r"akr[ae]?n|akdan|jakran|sakht\s*pan", "stiffness"),
    (r"mo?ch\b|mor\s*gaya|murr?\s*gaya", "sprain, twisted"),
    (r"takhn[ae]|takhnay|ankle", "ankle"),
    (r"soo?jan|sooj\s*gaya|sujan", "swelling"),
    (r"chot\b|gir\s*gaya|gir\s*gayi|gir\s*gai", "injury, fall"),
    (r"wazan\s*(utha|uthaya)|bhari\s*cheez", "lifting"),
    (r"kharish|kharash|khujli|khaarish", "itch, itchy"),
    (r"daan[ae]|daney|danay|daaney|phunsi|dhabb?[ae]|nishaan", "rash"),
    (r"surkh|laal|lal\b", "red"),
    (r"daad|chambal|gol\s*(daag|nishan)", "ring, ringworm, fungal"),
    (r"khushk|khushki|rookhi|rukhi", "dry, scaly, flaky"),
    (r"(dil|dhadkan)\s*(tez|zor|bhaag|ghabra)|dhak\s*dhak|dhadkan", "palpitations, racing heart"),
    (r"(bp|blood\s*pressure|fishar)\s*(high|zyada|ziada|barh|tez)|high\s*bp|fishar\s*e?\s*khoon", "high blood pressure"),
    (r"pyaa?s|piyas|pyas", "thirst, thirsty"),
    (r"peshaa?b|peshab|pishab", "urination"),
    (r"(sugar|shakar|shugar|cheeni)\s*(ki\s*)?(bimari|bemari|hai|high|zyada)|diabetes|ziabetes|ziyabetes", "diabetes, sugar"),
    (r"thyroid|gala\s*phool", "thyroid"),
    (r"wazan\s*(barh|badh|zyada|ziada)", "weight gain"),
    (r"wazan\s*(kam|ghat|gir)", "weight loss"),
    (r"baal\s*(gir|jhar)", "hair fall"),
    (r"thakk?an|thakawat|thaka\s*hua|thaki\s*hui|kamzori|kamzor|nidhal|susti", "tired, fatigue, weakness"),
    (r"jism\s*(m[ae]i?n|me)\s*dard|badan\s*dard", "body ache"),
    (r"neend\s*(nahi|nahin|nai|kam|na)|be\s*khwabi|soya\s*nahi", "can't sleep, insomnia"),
    (r"udaas|udas|mayoos|mayus|dil\s*(nahi|nahin)\s*lagta|ghamgeen", "sad, depressed, hopeless, no interest"),
    (r"ghabrahat|ghabraahat|pareshan|pareshani|fikar|fikr|bechaini|wehem|khauf|dar\s*lagta", "anxiety, anxious, worried, fear, panic"),
    (r"raat\s*(ko|mein|me)\s*pasee?n?a|raat\s*ko\s*paseena", "night sweats"),
    (r"paseen?a", "sweating"),
    (r"(baazu|bazu)\s*(m[ae]i?n|me)?\s*(dard)|left\s*arm|baayan\s*baazu", "left arm"),
    (r"jabr[ae]|jabray", "jaw"),
    (r"(sun|sunn|sun\s*ho)\s*(ho|hona|pan)|jhunjhunahat|chubhan|suiyan", "numbness, tingling"),
    (r"(dard|takleef)\s*(tez|shadeed|bohat|bahut|zyada|ziada)", "severe"),
    (r"halka|thora|kam\s*dard", "mild"),
    (r"achanak|ek\s*dam|aik\s*dam|yak\s*dam", "sudden"),
    (r"aahista|ahista|dheere|dheer[ae]|aaram\s*se", "gradually, slowly"),
    (r"phail\s*(raha|rahi|gaya)|barh\s*(raha|rahi)", "spreading, getting worse"),
    (r"pehl[ae]\s*se\s*(behtar|acha|achi)|kam\s*ho\s*(raha|rahi|gaya)", "getting better"),
    (r"saabun|sabun|krim|cream", "new soap, cream"),
    (r"pregnant|hamila|umeed\s*se", "pregnant"),
]
_COMPILED = [(re.compile(rf"(?<![a-z؀-ۿ]){p}", re.I), g) for p, g in _LEX]

# Urdu script terms -> English
_URDU: list[tuple[str, str]] = [
    ("سینے میں درد", "chest pain"), ("سینے", "chest"), ("دل کا دورہ", "heart attack"),
    ("سانس نہیں", "shortness of breath"), ("سانس لینے میں", "shortness of breath"), ("سانس پھول", "shortness of breath"),
    ("بے ہوش", "unconscious"), ("بیہوش", "unconscious"), ("دورہ", "seizure"), ("مرگی", "seizure"),
    ("خودکشی", "suicidal thoughts"), ("خود کشی", "suicidal thoughts"), ("خون کی الٹی", "vomiting blood"),
    ("سر میں درد", "headache"), ("سر درد", "headache"), ("درد", "pain"), ("بخار", "fever"), ("کھانسی", "cough"),
    ("بلغم", "phlegm"), ("زکام", "cold, runny nose"), ("نزلہ", "cold, runny nose"), ("چھینک", "sneezing"),
    ("گلے", "sore throat, throat"), ("گلا", "sore throat, throat"), ("کان", "ear pain"),
    ("پیٹ", "stomach pain, abdominal pain"), ("معدے", "stomach pain"), ("تیزابیت", "acidity, heartburn"), ("جلن", "burning"),
    ("الٹی", "vomiting"), ("قے", "vomiting"), ("متلی", "nausea"), ("دست", "diarrhea, loose motion"), ("قبض", "constipation"),
    ("کمر", "back pain, lower back"), ("گھٹنے", "knee, joint pain"), ("جوڑوں", "joint pain"), ("سوجن", "swelling"),
    ("موچ", "sprain"), ("چوٹ", "injury"), ("خارش", "itch, itchy"), ("دانے", "rash"), ("داد", "ringworm, fungal"),
    ("دھڑکن", "palpitations, racing heart"), ("بلڈ پریشر", "blood pressure"), ("شوگر", "diabetes, sugar"),
    ("پیاس", "thirst, thirsty"), ("پیشاب", "urination"), ("تھکاوٹ", "tired, fatigue"), ("کمزوری", "weakness"),
    ("نیند", "sleep"), ("اداس", "sad, depressed"), ("گھبراہٹ", "anxiety, panic"), ("پریشان", "worried"),
    ("چکر", "dizziness, dizzy"), ("ایک طرف", "one side"), ("دونوں طرف", "both sides"), ("روشنی", "light"),
    ("حاملہ", "pregnant"), ("نہیں", "no"), ("ہاں", "yes"), ("جی", "yes"), ("سال", "years"), ("کلو", "kg"),
    ("دن", "days"), ("ہفتے", "weeks"), ("ہفتہ", "week"), ("مہینے", "months"),
]

_FILLER = re.compile(r"(?<![a-z])(bohat|bahut|buhat|boht|bht|zyada|ziada|zyda|thora|thoda|sakht|kaafi|kafi|hi|bhi|hai|ho|raha|rahi|reha|very|so|really|bad|badly)(?![a-z])")

YES = re.compile(r"^\s*(yes|yeah|yep|yup|y|haan|han|haa|ha|ji|jee|ji haan|g|bilkul|zaroor|sahi|theek|ہاں|جی)\b", re.I)
NO = re.compile(r"^\s*(no|nope|nah|n|nahi|nahin|nai|na|ji nahi|bilkul nahi|koi nahi|kuch nahi|never|kabhi nahi|نہیں)\b", re.I)


def to_ascii_digits(text: str) -> str:
    return (text or "").translate(URDU_DIGITS)


def glosses(text: str) -> str:
    """English meanings of the Roman Urdu / Urdu terms found in `text` (empty if none)."""
    t = to_ascii_digits(text or "").lower()
    # "sar mein bohat dard" -> also try "sar mein dard" (intensifiers sit between body part and symptom)
    stripped = re.sub(r"\s+", " ", _FILLER.sub(" ", t))
    found = [g for rx, g in _COMPILED if rx.search(t) or rx.search(stripped)]
    found += [g for u, g in _URDU if u in t]
    return ", ".join(dict.fromkeys(found))


def with_glosses(text: str) -> str:
    """Original text plus English glosses, for keyword matching only."""
    t = to_ascii_digits(text or "")
    g = glosses(t)
    return f"{t} ({g})" if g else t


def has_urdu_script(text: str) -> bool:
    return bool(re.search(r"[؀-ۿ]", text or ""))


def is_yes(text: str) -> bool:
    return bool(YES.match(text or "")) and not bool(NO.match(text or ""))


def is_no(text: str) -> bool:
    return bool(NO.match(text or ""))


def pick(lang: str | None, en: str, ur: str | None) -> str:
    return ur if lang == "ur" and ur else en


# Built-in Roman Urdu versions of the clinic's default questions (doctors can also type their own
# Roman Urdu text for any question on the Questions page).
DEFAULT_QUESTIONS_UR = {
    "What is your full name and age?": "Aap ka poora naam aur umar kya hai?",
    "What is the main problem that brings you here today?": "Aaj aap ko sab se bari takleef kya hai?",
    "How long have you had this problem?": "Yeh takleef kitne arse se hai?",
    "On a scale of 1 to 10, how severe is it?": "1 se 10 tak, yeh takleef kitni shadeed hai? (1 = bohat halki, 10 = bardasht se bahar)",
    "Do you have a fever? If yes, how high and for how long?": "Kya aap ko bukhar hai? Agar haan, to kitna aur kitne din se?",
    "Do you have any existing medical conditions, like diabetes or high blood pressure?": "Kya aap ko pehle se koi bimari hai, jaise sugar ya blood pressure?",
    "Are you taking any medications right now?": "Kya aap aaj kal koi dawai le rahe hain?",
    "Do you have any allergies to medicines or food?": "Kya aap ko kisi dawai ya khane se allergy hai?",
}

UI = {
    "reask_prefix": {"en": "Sorry, I didn't quite get that.", "ur": "Maaf kijiye, mujhe theek se samajh nahi aaya."},
    "hint_number_age": {"en": "Please tell me the age as a number, for example 35.", "ur": "Barah-e-karam umar number mein batayein, jaise 35."},
    "hint_number_weight": {"en": "Please tell me the weight in kilograms, for example 20.", "ur": "Barah-e-karam wazan kilo mein batayein, jaise 20."},
    "hint_scale": {"en": "Please give a number from 1 to 10, or say mild, moderate or severe.",
                   "ur": "Barah-e-karam 1 se 10 tak number batayein, ya kahein halka, darmiyana ya shadeed."},
    "hint_duration": {"en": "Please tell me how long, for example 2 days or 1 week.", "ur": "Barah-e-karam batayein kitne arse se, jaise 2 din ya 1 hafta."},
    "hint_yesno": {"en": "You can just say yes or no, and add a little detail if you like.",
                   "ur": "Aap sirf haan ya nahi keh sakte hain, chahein to thori tafseel bhi batayein."},
    "hint_detail": {"en": "Could you describe it in a few words?", "ur": "Kya aap thore alfaaz mein bata sakte hain?"},
    "hint_unsure": {"en": "That's okay. If you can, give your best guess.", "ur": "Koi baat nahi. Andaza hi bata dein, agar ho sake."},
}


def ui(key: str, lang: str | None) -> str:
    entry = UI[key]
    return entry.get(lang or "en") or entry["en"]
