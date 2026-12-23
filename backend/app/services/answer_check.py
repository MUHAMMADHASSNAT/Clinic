"""Checks whether a patient's answer actually answers the question.

Used for every question (the clinic's base questions, Codi's triage questions and the specialist's
questions). If an answer is empty, "don't know", gibberish or the wrong kind (a word when the age
was asked, "yes" when "where?" was asked), the question is asked again ONCE, rephrased with a hint.
A second unclear answer is accepted as it is and marked `unclear`, so the patient is never stuck
in a loop and no question is asked more than twice.

Deterministic on purpose: fast, free, works offline and in Roman Urdu / Urdu.
"""
from __future__ import annotations

import re

from .language import DEFAULT_QUESTIONS_UR, has_urdu_script, is_no, is_yes, pick, to_ascii_digits, ui

MAX_REASK = 1

UNSURE = re.compile(
    r"^\s*(i\s*)?(don'?t|do not|dont)\s*know|^\s*(not sure|no idea|idk|dunno|can'?t say|maybe)\s*[.!?]*\s*$|"
    r"pata\s*(nahi|nahin|nai)|maloo?m\s*(nahi|nahin|nai)|ilm\s*(nahi|nahin)|^\s*[?.!-]+\s*$|معلوم نہیں|پتا نہیں|پتہ نہیں",
    re.I,
)
TIME_WORDS = re.compile(
    r"\b(sec|second|minute|min|hour|hr|day|days|week|weeks|month|months|year|years|yr|since|yesterday|today|tonight|"
    r"morning|evening|night|ago|long|while|recently|always|fortnight|"
    r"din|dino|dinon|hafta|haftay|hafte|haftey|mahina|mahinay|mahine|maheena|saal|sal|ghanta|ghantay|ghante|kal|aaj|"
    r"subah|subha|shaam|raat|parson|abhi|arsa|arse|pehle|pichle|hamesha)\b|دن|ہفت|مہین|سال|گھنٹ|کل|آج|رات",
    re.I,
)
SEVERITY_WORDS = re.compile(
    r"\b(mild|moderate|severe|bad|worst|terrible|unbearable|light|little|slight|very|halka|halki|thora|thori|thoda|"
    r"darmiyana|darmiyani|zyada|ziada|bohat|bahut|shadeed|tez|sakht|bardasht)\b|ہلکا|زیادہ|بہت|شدید",
    re.I,
)
NUMBER_WORDS = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|"
    r"ek|aik|do|teen|char|chaar|panch|paanch|chay|chhe|che|saat|aath|nau|das|gyarah|barah|bees|tees|chalees|pachas|"
    r"pachaas|saath|sattar|assi|nabbe|sau)\b",
    re.I,
)
KEYBOARD_MASH = re.compile(r"(qwert|asdf|zxcv|hjkl|jkl;|sdfg|dfgh|fghj|ghjk|xcvb|cvbn|vbnm|wert|erty|uiop|poiu|lkjh|mnbv)", re.I)
OPEN_QUESTION = re.compile(r"^\s*(where|what|which|how(?! long| old| many| often| severe| bad| high)|describe|tell me|kahan|kya|kaisa|kaisi|kis)\b", re.I)
YESNO_QUESTION = re.compile(r"^\s*(do|does|did|is|are|was|were|have|has|had|can|could|will|would|any|kya)\b", re.I)


def question_kind(question_en: str) -> str:
    q = question_en.lower()
    if "how old" in q or re.search(r"\bage\b", q):
        return "age"
    if "weight" in q or "kilogram" in q:
        return "weight"
    if YESNO_QUESTION.match(q):  # "Do you have a fever? If yes, for how long?" -> "No" is a full answer
        return "yesno"
    if "scale" in q or "1 to 10" in q or "1-10" in q or "how severe" in q or "how bad" in q:
        return "scale"
    if "how long" in q or "how many days" in q or "since when" in q or "for how long" in q:
        return "duration"
    return "text"


def _gibberish(a: str) -> bool:
    if has_urdu_script(a):
        return False
    letters = re.sub(r"[^a-z]", "", a.lower())
    if not letters and not re.search(r"\d", a):
        return True
    words = re.findall(r"[a-z]+", a.lower())
    if not words:
        return False
    if KEYBOARD_MASH.search(letters) and len(words) <= 2:
        return True
    if re.search(r"(.)\1{4,}", letters):  # "aaaaaa"
        return True
    long_no_vowel = [w for w in words if len(w) >= 5 and not re.search(r"[aeiouy]", w)]
    return len(long_no_vowel) == len(words)


def _has_number(a: str) -> bool:
    return bool(re.search(r"\d", a)) or bool(NUMBER_WORDS.search(a))


def check_answer(question_en: str, answer: str) -> tuple[bool, str]:
    """Returns (ok, hint_key). hint_key names a language.UI hint used when re-asking."""
    a = to_ascii_digits((answer or "").strip())
    kind = question_kind(question_en)
    if len(a) < 1 or not re.search(r"[\w؀-ۿ]", a):
        return False, "hint_detail"
    if a.lower() in ("skip", "pass", "chhor do", "chor do", "rehne do"):
        return True, ""  # the patient chose not to answer: respect it
    if UNSURE.search(a) and len(a.split()) <= 6:
        return False, "hint_unsure"
    if _gibberish(a):
        return False, {"age": "hint_number_age", "weight": "hint_number_weight", "scale": "hint_scale",
                       "duration": "hint_duration", "yesno": "hint_yesno"}.get(kind, "hint_detail")
    if kind == "age":
        return (True, "") if _has_number(a) or re.search(r"month|mahin|saal|year|baby|newborn", a, re.I) else (False, "hint_number_age")
    if kind == "weight":
        return (True, "") if _has_number(a) else (False, "hint_number_weight")
    if kind == "scale":
        m = re.search(r"\b(\d{1,2})\b", a)
        if m and 0 <= int(m.group(1)) <= 10:
            return True, ""
        return (True, "") if SEVERITY_WORDS.search(a) or NUMBER_WORDS.search(a) else (False, "hint_scale")
    if kind == "duration":
        return (True, "") if _has_number(a) or TIME_WORDS.search(a) or is_no(a) else (False, "hint_duration")
    if kind == "yesno":
        return True, ""  # yes / no / a detail ("penicillin") all answer it; gibberish was caught above
    # open question ("where is the pain?") answered only with yes / no
    if OPEN_QUESTION.match(question_en) and (is_yes(a) or is_no(a)) and len(a.split()) <= 2:
        return False, "hint_detail"
    return True, ""


def reask_text(question_shown: str, hint_key: str, lang: str | None) -> str:
    """Rephrased re-ask: apology + hint + the question again."""
    return f"{ui('reask_prefix', lang)} {ui(hint_key or 'hint_detail', lang)} {question_shown}"


def base_verdict(question: dict, answer: str, attempt: int, lang: str | None) -> dict:
    """Verdict for an answer to one of the clinic's questions: {ok, accept, question}.
    `accept` is true when the answer is fine, or when the question was already re-asked once."""
    ok, hint = check_answer(question["text"], answer)
    if ok:
        return {"ok": True, "accept": True, "question": None}
    if attempt >= MAX_REASK:
        return {"ok": False, "accept": True, "question": None}
    shown = pick(lang, question["text"], question.get("text_ur") or DEFAULT_QUESTIONS_UR.get(question["text"]))
    return {"ok": False, "accept": False, "question": reask_text(shown, hint, lang)}
