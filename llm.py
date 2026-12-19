"""AI hissəsi: müraciətin təhlili və cavab qaralaması.

Sıra: Gemini → OpenRouter (Gemma, pulsuz) → açar söz qaydaları (internet/API olmasa belə işləyir).
"""
import json
import os
import re

import requests

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
GEMINI_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"]  # ən sürətlisi birinci
OPENROUTER_MODELS = ["google/gemma-4-31b-it:free"]

# Kateqoriyalar (açar → təsvir). Şöbəyə bağlanma bazadakı "routing" cədvəlindədir.
CATEGORIES = {
    "teqaud_odenis": "Təqaüd, təhsil haqqı, ödəniş, borc, maliyyə məsələləri",
    "arayis_sened": "Arayış, sənəd, transkript, tələbə bileti, diplom",
    "ders_davamiyyet": "Dərs cədvəli, davamiyyət, qayıb, müəllimlə bağlı məsələlər",
    "imtahan_qiymet": "İmtahan, qiymət, kəsr, apellyasiya, sessiya, akademik məzuniyyət, köçürülmə, bərpa, xaric olunma, təcrübə, tədris planı",
    "yataqxana": "Yataqxana, yerləşmə, otaq, yataqxana şəraiti",
    "kitabxana": "Kitabxana, kitab, elektron resurslar",
    "texniki": "Tələbə portalı, SMS sistemi, e-poçt, parol, Wi-Fi, Moodle, kompüter",
    "beynelxalq": "Mübadilə, Erasmus, xaricdə təhsil, viza, xarici tələbə məsələləri",
    "psixoloji_yardim": "Stress, imtahan qorxusu, narahatlıq, psixoloji dəstək (məxfi)",
    "elm_innovasiya": "Elmi iş, konfrans və tezis, tələbə elmi cəmiyyəti, qrant, elmi məqalə, patent, startap, doktorantura",
    "diger": "Digər və ya aydın deyil",
}

KEYWORDS = {
    "teqaud_odenis": ["təqaüd", "teqaud", "ödəniş", "odenis", "pul", "borc", "təhsil haqqı", "maaş", "kart", "tehsil haqqi", "qəbz", "kredit", "stipendiya", "стипендия", "taksit", "hesab nömrəsi", "köçürmə"],
    "arayis_sened": ["arayış", "arayis", "sened", "transkript", "bilet", "diplom", "spravka", "справка", "tələbə bileti", "telebe bileti", "vəsiqə", "senedler", "surət", "hərbi qeydiyyat"],
    "ders_davamiyyet": ["cədvəl", "cedvel", "qayıb", "qayib", "davamiyyət", "müəllim", "muellim", "dərs cədvəli", "davamiyyet", "qrup dəyişmək", "fənn seçimi", "xəstəlik arayışı", "buraxılmamışam", "расписание", "пропуски"],
    "imtahan_qiymet": ["imtahan", "qiymət", "qiymet", "kəsr", "kesr", "apellyasiya", "sessiya", "apelyasiya", "kollekvium", "imtahan cədvəli", "neticeler", "ekzamen", "экзамен", "serbest iş", "yay semestri", "dövlət attestasiyası", "akademik məzuniyyət", "köçürülmə", "bərpa", "xaric olunma", "təcrübə", "tədris planı"],
    "yataqxana": ["yataqxana", "otaq", "yerləşmə", "obşejitie", "yataxana", "ordər", "order", "komendant", "otaq yoldaşı", "isti su", "общежитие", "комната", "qonaq", "yataqxana haqqı", "çıxış"],
    "kitabxana": ["kitabxana", "kitab", "dərslik", "derslik", "oxucu bileti", "elektron kitabxana", "cərimə", "qaytarmaq", "oxu zalı", "jurnal", "məqalə", "pdf", "книга", "библиотека"],
    "texniki": ["portal", "sms", "parol", "şifrə", "sifre", "wifi", "wi-fi", "e-poçt", "пароль", "email", "moodle", "kod gəlmir", "sıfırlama", "sayt açılmır", "office"],
    "beynelxalq": ["erasmus", "mübadilə", "mubadile", "xaricdə təhsil", "viza", "виза", "ikili diplom", "xarici tələbə", "yaşayış icazəsi", "dəstək məktubu", "yay məktəbi", "ingilis dili sertifikatı", "kreditlərin tanınması", "обмен"],
    "psixoloji_yardim": ["yaşamaq istəmirəm", "yasamaq istemirem", "özümə zərər", "ozume zerer", "stress", "stres", "imtahan qorxusu", "narahatlıq", "psixoloq", "psixoloji", "yata bilmirəm", "motivasiya", "tək hiss", "həyəcan", "konsentrasiya", "məxfi", "психолог"],
    "elm_innovasiya": ["elmi iş", "elmi konfrans", "konfrans", "tezis", "tələbə elmi cəmiyyəti", "elmi dərnək", "qrant", "elmi məqalə", "scopus", "web of science", "patent", "doktorantura", "inkubasiya", "gənc alimlər şurası", "innovasiya", "startap", "tədqiqat", "tedqiqat", "elmi rəhbər"],
}

ANALYZE_PROMPT = """Sən Bakı Dövlət Universitetinin tələbə müraciətləri sisteminin köməkçisisən.
Tələbənin müraciətini oxu və YALNIZ JSON qaytar:
{{
  "category": "<bunlardan biri: {cats}>",
  "priority": "<aşağı | orta | yüksək>",
  "summary": "<tələbəyə müraciət edərək 1-2 cümləlik xülasə, 'Siz ...' ilə başlasın>",
  "missing_info": "<şöbənin işləməsi üçün MÜTLƏQ lazım olan, amma yazılmayan məlumat üçün bir qısa sual; yoxdursa boş sətir>",
  "confidence": <0 ilə 1 arasında ədəd: kateqoriyadan nə qədər əminsən>
}}
Kateqoriyaların təsviri:
{desc}
Qaydalar: müraciət bir neçə dildə və ya səhvlərlə yazıla bilər. "yüksək" prioritet: təhlükəsizlik (qaz iyi, yanğın, elektrik, zorakılıq, özünə zərər), son tarix (sabah, bu gün), pul itkisi (təqaüd gəlməyib, ödəniş görünmür), imtahan/xaric olunma riski. "aşağı": sadəcə məlumat sualı (necə alınır, varmı, saat neçədə).
missing_info-nu yalnız həqiqətən vacib olanda soruş (məsələn: hansı ayın təqaüdü, hansı fənnin imtahanı).
Tələbə sistemə daxil olub: onun adı, fakültəsi, kursu, tələbə bileti və əlaqə məlumatları artıq məlumdur.
Bunları və heç bir şəxsi məlumatı (FIN, telefon, kart, tələbə bileti nömrəsi) HEÇ VAXT soruşma.
Yalnız problemin özü haqqında soruş. Bir sual ver, iki məsələni birləşdirmə.
Müraciətdə bir neçə məsələ varsa, kateqoriyanı ƏSAS (tələbənin həll olunmasını istədiyi) məsələyə görə seç.

Müraciət:
\"\"\"{text}\"\"\""""

DRAFT_PROMPT = """Sən BDU-nun "{dept}" əməkdaşının köməkçisisən. Tələbənin müraciətinə nəzakətli, qısa (3-5 cümlə),
konkret cavab qaralaması yaz. Bilmədiyin faktları (tarix, məbləğ) uydurma: onların yerinə [...] qoy.
Yalnız cavab mətnini qaytar.

Müraciət: {text}
Xülasə: {summary}"""


# ---------------- LLM çağırışları ----------------
def _gemini(prompt, json_mode):
    for model in GEMINI_MODELS:
        try:
            cfg = {"temperature": 0.1}
            if json_mode:
                cfg["responseMimeType"] = "application/json"
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg},
                timeout=20,
            )
            if r.status_code != 200:
                print(f"[AI] {model}: {r.status_code} {r.text[:150]}")
                continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip(), model
        except Exception as e:
            print(f"[AI] {model}: {e}")
            continue
    return None, None


def _openrouter(prompt, json_mode):
    for model in OPENROUTER_MODELS:
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
                json={"model": model, "temperature": 0.1, "messages": [{"role": "user", "content": prompt}]},
                timeout=30,
            )
            if r.status_code != 200:
                print(f"[AI] {model}: {r.status_code} {r.text[:150]}")
                continue
            return (r.json()["choices"][0]["message"]["content"] or "").strip(), model
        except Exception as e:
            print(f"[AI] {model}: {e}")
            continue
    return None, None


# ---------------- Şəxsi məlumatların maskalanması ----------------
# AI-a göndərilməzdən əvvəl FIN, telefon, e-poçt və kart nömrəsi gizlədilir. Bazada orijinal mətn qalır.
_PII = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[E-POÇT]"),
    (re.compile(r"\b(?:\d[ -]?){15}\d\b"), "[KART]"),
    (re.compile(r"(?:\+?994|\b0)[\s-]?\(?\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b"), "[TELEFON]"),
    (re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{7}\b"), "[FIN]"),
]


def mask_pii(text):
    for rx, tag in _PII:
        text = rx.sub(tag, text)
    return text


def ask(prompt, json_mode=False):
    """Sırayla Gemini → OpenRouter. Heç biri yoxdursa (None, None)."""
    if GEMINI_KEY:
        out, model = _gemini(prompt, json_mode)
        if out:
            return out, model
    if OPENROUTER_KEY:
        out, model = _openrouter(prompt, json_mode)
        if out:
            return out, model
    return None, None


def _parse_json(text):
    m = re.search(r"\{.*\}", text or "", flags=re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


# ---------------- Prioritet qaydaları ----------------
_FOLD = str.maketrans("əışçğöüİ", "eiscgoui")

def _fold(s):
    return s.lower().translate(_FOLD)

# Təhlükəsizlik: AI nə desə də həmişə "yüksək"
SAFETY = ["qaz iyi", "qaz gelir", "yangin", "tustu", "elektrik vurur", "naqil", "su basib", "partla",
          "yaralan", "tehluke", "doyul", "zorak", "ozume zerer", "yasamaq istemirem", "intihar",
          "запах газа", "пожар"]
URGENT = ["tecili", "son tarix", "son gun", "sabah", "bu gun", "gecikir", "xaric olun", "xaric edil", "kesil", "odenilmeyib", "kesr",
          "buraxilmamis", "apelyasiya", "borc", "odemisem", "qebz", "gelmeyib", "gelmedi", "kocurulmeyib",
          "silindi", "dondu", "gec qalmis", "yasayis icaze", "не пришла", "срочно", "завтра"]
LOW = ["nece alinir", "varmi", "var mi", "olar?", "olarmi", "mumkundur", "harda", "haradan", "ne qeder",
       "nece vaxta", "saat", "uzv olmaq", "qosul", "melumat", "nece muraciet edilir", "nece yukleyim"]

def is_safety(text):
    t = _fold(text)
    return any(k in t for k in SAFETY)

def rule_priority(text):
    t = _fold(text)
    if is_safety(text) or any(k in t for k in URGENT):
        return "yüksək"
    if any(k in t for k in LOW) or len(t.split()) <= 1:
        return "aşağı"
    return "orta"


# ---------------- Açar söz qaydaları (ehtiyat) ----------------
def keyword_analyze(text):
    t = text.lower()
    scores = {c: sum(t.count(k) for k in kws) for c, kws in KEYWORDS.items()}
    best = max(scores, key=scores.get)
    found = scores[best] > 0
    return {
        "category": best if found else "diger",
        "priority": rule_priority(text),
        "summary": "Siz bu müraciəti göndərmək istəyirsiniz: " + (text[:160] + ("..." if len(text) > 160 else "")),
        "missing_info": "",
        "confidence": 0.7 if found else 0.3,
        "engine": "açar sözlər",
    }


# ---------------- İctimai funksiyalar ----------------
def analyze(text):
    prompt = ANALYZE_PROMPT.format(
        cats=", ".join(CATEGORIES), desc="\n".join(f"- {k}: {v}" for k, v in CATEGORIES.items()), text=mask_pii(text)
    )
    out, model = ask(prompt, json_mode=True)
    data = _parse_json(out) if out else None
    if not data:
        return keyword_analyze(text)
    cat = data.get("category") if data.get("category") in CATEGORIES else "diger"
    prio = data.get("priority") if data.get("priority") in ("aşağı", "orta", "yüksək") else rule_priority(text)
    if is_safety(text):  # təhlükəsizlik halında AI-ya etibar etmirik
        prio = "yüksək"
    try:
        conf = max(0.0, min(1.0, float(data.get("confidence", 0.5))))
    except (TypeError, ValueError):
        conf = 0.5
    return {
        "category": cat,
        "priority": prio,
        "summary": str(data.get("summary") or "").strip() or keyword_analyze(text)["summary"],
        "missing_info": str(data.get("missing_info") or "").strip(),
        "confidence": conf,
        "engine": model,
    }


def draft_answer(text, summary, dept):
    out, _ = ask(DRAFT_PROMPT.format(dept=dept, text=mask_pii(text), summary=mask_pii(summary)))
    return out or (
        "Hörmətli tələbə, müraciətiniz qəbul edilib və araşdırılır. "
        "Nəticə barədə [...] tarixinədək sizə məlumat veriləcək. Hörmətlə, " + dept + "."
    )
