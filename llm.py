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
    "beynelxalq": "BDU tələbəsinin xaricə getməsi: mübadilə, Erasmus, akademik mobillik, ikili diplom, yay məktəbi, viza üçün dəstək məktubu",
    "psixoloji_yardim": "Stress, imtahan qorxusu, narahatlıq, psixoloji dəstək (məxfi)",
    "elm_innovasiya": "Elmi iş, konfrans və tezis, tələbə elmi cəmiyyəti, qrant, elmi məqalə, patent, startap, doktorantura",
    "xarici_telebe": "BDU-da oxuyan ƏCNƏBİ tələbə: yaşayış icazəsi, təhsil kartı, tibbi sığorta, nostrifikasiya, hökumətlərarası təqaüd, adaptasiya",
    "gencler_siyaseti": "Tələbə təşkilatları və klubları, könüllülük, tələbə tədbirləri, disput və müsabiqələr, sosial layihələr",
    "medeniyyet": "Rəqs, xor, ansambl, dram və rəsm dərnəkləri, festival, konsert, Tələbə baharı, sərgi",
    "idman": "İdman komandaları, məşq, idman zalı, hovuz, stadion, turnirlər, idman zədəsi",
    "diger": "Ərizə, şikayət, təklif, arxiv arayışı, və ya hansı şöbəyə aid olduğu aydın deyil",
}

KEYWORDS = {
    "teqaud_odenis": ["təqaüd", "teqaud", "ödəniş", "odenis", "pulum", "pulu ", "məbləğ", "mebleg", "geri ödəniş", "borc", "təhsil haqqı", "maaş", "kart", "tehsil haqqi", "qəbz", "kredit", "stipendiya", "стипендия", "taksit", "hesab nömrəsi", "köçürmə"],
    "arayis_sened": ["arayış", "arayis", "sened", "transkript", "bilet", "diplom", "spravka", "справка", "tələbə bileti", "telebe bileti", "vəsiqə", "senedler", "surət", "hərbi qeydiyyat"],
    "ders_davamiyyet": ["cədvəl", "cedvel", "qayıb", "qayib", "davamiyyət", "müəllim", "muellim", "dərs cədvəli", "davamiyyet", "qrup dəyişmək", "fənn seçimi", "xəstəlik arayışı", "buraxılmamışam", "расписание", "пропуски"],
    "imtahan_qiymet": ["imtahan bal", "buraxılış siyahısı", "buraxilis siyahisi", "imtahan", "qiymət", "qiymet", "kəsr", "kesr", "apellyasiya", "sessiya", "apelyasiya", "kollekvium", "imtahan cədvəli", "neticeler", "ekzamen", "экзамен", "serbest iş", "yay semestri", "dövlət attestasiyası", "akademik məzuniyyət", "köçürülmə", "bərpa", "xaric olunma", "təcrübə", "tədris planı"],
    "yataqxana": ["общежит", "yataqxanada", "yataqxana", "otaq", "yerləşmə", "obşejitie", "yataxana", "ordər", "order", "komendant", "otaq yoldaşı", "isti su", "общежитие", "комната", "qonaq", "yataqxana haqqı", "çıxış"],
    "kitabxana": ["kitabxana", "kitab", "dərslik", "derslik", "oxucu bileti", "elektron kitabxana", "cərimə", "qaytarmaq", "oxu zalı", "jurnal", "məqalə", "pdf", "книга", "библиотека"],
    "texniki": ["почт", "зайти", "hesabıma", "hesabima", "hesabımdan çıxdı", "daxil ola bilmirəm", "profil", "portal", "sms", "parol", "şifrə", "sifre", "wifi", "wi-fi", "e-poçt", "пароль", "email", "moodle", "kod gəlmir", "sıfırlama", "sayt açılmır", "office"],
    "beynelxalq": ["tanınmayıb", "taninmayib", "xaricdə oxuduğum", "xaricde oxudugum", "приглашение", "kreditlərin tanınması", "kreditler taninacaq", "bir semestr", "1 semestr", "erasmus", "mübadilə", "mubadile", "xaricdə təhsil", "viza", "виза", "ikili diplom", "dəstək məktubu", "akademik mobillik", "birgə diplom", "xarici universitet", "tərəfdaş universitet", "yay məktəbi", "ingilis dili sertifikatı", "kreditlərin tanınması", "обмен"],
    "psixoloji_yardim": ["yaşamaq istəmirəm", "yasamaq istemirem", "özümə zərər", "ozume zerer", "stress", "stres", "imtahan qorxusu", "narahatlıq", "psixoloq", "psixoloji", "yata bilmirəm", "motivasiya", "tək hiss", "həyəcan", "konsentrasiya", "məxfi", "психолог"],
    "elm_innovasiya": ["elmi iş", "elmi konfrans", "konfrans", "tezis", "tələbə elmi cəmiyyəti", "elmi dərnək", "qrant", "elmi məqalə", "scopus", "web of science", "patent", "doktorantura", "inkubasiya", "gənc alimlər şurası", "innovasiya", "startap", "tədqiqat", "tedqiqat", "elmi rəhbər"],
    "xarici_telebe": ["nostrifikasiya", "tibbi sığorta", "tibbi sigorta", "təhsil kartı", "tehsil kart", "azərbaycan dilini bilmirəm", "azerbaycan dilini bilmirem", "xarici tələbə", "əcnəbi tələbə", "yaşayış icazəsi", "müvəqqəti yaşayış icazəsi", "təhsil kartı", "nostrifikasiya", "tibbi sığorta", "hökumətlərarası təqaüd", "məlumat günü", "adaptasiya", "иностранный студент", "foreign student", "residence permit", "əcnəbi magistrant", "əcnəbi doktorant", "international student", "əcnəbi", "ecnebi", "xarici telebe", "xarici tələbə", "yasayis icazesi"],
    "gencler_siyaseti": ["tədbir keçir", "tedbir kecir", "layihə", "layihe", "дебат", "debat", "dəyirmi masa", "dayirmi masa", "tələbə təşkilatı", "telebe teskilati", "tələbə klubu", "könüllü", "konullu", "gənclər siyasəti", "müsabiqə", "disput", "dəyirmi masa", "sosial layihə", "vətənpərvərlik", "sağlam həyat tərzi", "волонтер"],
    "medeniyyet": ["dernay", "dərnəy", "dernek", "videocarx", "bdu tv", "ansambl", "xor", "rəqs", "reqs", "dram dərnəyi", "rəsm dərnəyi", "instrumental", "özfəaliyyət", "festival", "tələbə baharı", "konsert", "tamaşa", "ədəbi-bədii gecə", "yaradıcılıq", "istedad", "sərgi", "sergi", "выставк", "рису"],
    "idman": ["плаван", "бассейн", "turnir", "üzgüçü", "uzguc", "idman", "məşq", "futbol", "voleybol", "basketbol", "həndbol", "şahmat", "badminton", "tennis", "üzgüçülük", "hovuz", "stadion", "turnir", "idman zalı", "zal", "zədə", "zede"],
    "diger": ["huşunu itir", "husunu itir", "özünə gəlmir", "şikayət", "sikayet", "təklif", "teklif", "arxiv", "жалоба", "vətəndaş qəbulu"],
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
SAFETY = ["qaz iyi", "qaz gelir", "yangin", "tustu", "elektrik vurur", "naqil", "su basib", "su otaga dolur",
          "partla", "qigilcim", "yaniq iyi", "husunu itir", "ozune gelmir", "yaralan", "tehluke", "doyul",
          "zorak", "ozume zerer", "yasamaq istemirem", "intihar", "запах газа", "пожар", "дым",
          "basqasi daxil olub", "hesabima basqasi", "hesabim ogur", "взлом"]
# Vaxt təzyiqi: "sabah" tək başına təcili deyil, problemlə birlikdə olanda təcilidir
TIME = ["tecili", "son tarix", "son gun", "sabah", "bu gun", "bugun", "qalib", "qalir", "bitmesine",
        "baglanir", "vaxt gedir", "son iki saat", "gunortaya qeder", "sonuna qeder", "itirecem",
        "сегодня", "завтра", "срочно", "заканчивается"]
PROBLEM = ["yoxdur", "islemir", "xeta", "acilmir", "qebul elemir", "gelmeyib", "gondermeyib", "sehv",
           "silindi", "dondu", "cixdi", "daxil ola bilmirem", "buraxilmayacam", "verilmeyib", "itirecem",
           "не отправили", "не работает", "не могу"]
# Tələbənin pulu və ya imtahanı itirmək üzrədirsə, vaxt sözü olmasa da təcilidir
SERIOUS = ["kesil", "kesr", "buraxilmamis", "xaric olun", "xaric edil", "borc", "odemisem",
           "kocurulmeyib", "odenilmeyib", "uc defe cixildi", "iki defe cixildi", "gec qalmis",
           "teqaudum gelmeyib", "teqaud gelmeyib", "teqaudu gelmeyib", "yasayis icaze", "не пришла",
           "apelyasiya", "cavablarim silindi", "sistem dondu", "residence permit", "вид на жительство"]
QUESTION = ["nece", "ne vaxt", "hardan", "harada", "harda", "haradan", "hansi", "mumkundur", "olar",
            "var mi", "varmi", "lazimdir?", "pulsuzdu", "minimum", "maksimum", "saat"]
LOW = ["nece alinir", "varmi", "var mi", "olarmi", "mumkundur", "ne qeder", "nece vaxta", "uzv olmaq",
       "melumat", "nece muraciet edilir", "nece yukleyim", "pulsuz", "minimum", "maksimum", "saat nece",
       "hansi sehife", "hardan baxa"]


def is_safety(text):
    t = _fold(text)
    return any(k in t for k in SAFETY)


def rule_priority(text):
    t = _fold(text)
    has = lambda ws: any(w in t for w in ws)
    if is_safety(text) or has(SERIOUS):
        return "yüksək"
    problem = has(PROBLEM)
    if has(TIME) and problem:
        return "yüksək"
    # Sadə məlumat sualı ("sabah kitabxana saat neçədə açılır?") — vaxt sözü olsa belə aşağı
    if not problem and (has(LOW) or ("?" in t and has(QUESTION))):
        return "aşağı"
    if has(TIME) and not t.rstrip().endswith("?"):
        return "yüksək"
    if len(t.split()) <= 1:
        return "aşağı"
    return "orta"


# ə/ı/ş olmadan yazılan mətnlər də tutulsun; uzun ifadə (məs. "ikili diplom") tək sözdən güclüdür
_KW = {c: [(_fold(k), len(k.split())) for k in kws] for c, kws in KEYWORDS.items()}
FOREIGN_MARKERS = ["xarici telebe", "ecnebi", "иностран", "international student", "foreign student",
                   "вид на жительство", "residence permit"]


def keyword_analyze(text):
    t = _fold(text)
    scores = {c: sum(t.count(k) * w for k, w in kws) for c, kws in _KW.items()}
    # Əcnəbi tələbə özünü belə təqdim edirsə, onun bütün məsələləri xarici tələbələr şöbəsinə gedir
    if any(m in t for m in FOREIGN_MARKERS):
        scores["xarici_telebe"] += 5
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