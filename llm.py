"""AI hissəsi: müraciətin təhlili və cavab qaralaması.

Sıra: Gemini → OpenRouter (Gemma, pulsuz) → açar söz qaydaları (internet/API olmasa belə işləyir).
"""
import json
import os
import re

import requests

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
GEMINI_MODELS = ["gemini-3.5-flash", "gemini-flash-latest", "gemini-3.1-flash-lite"]
OPENROUTER_MODELS = ["google/gemma-4-31b-it:free"]

# Kateqoriyalar (açar → təsvir). Şöbəyə bağlanma bazadakı "routing" cədvəlindədir.
CATEGORIES = {
    "teqaud_odenis": "Təqaüd, təhsil haqqı, ödəniş, borc, maliyyə məsələləri",
    "arayis_sened": "Arayış, sənəd, transkript, tələbə bileti, diplom",
    "ders_davamiyyet": "Dərs cədvəli, davamiyyət, qayıb, müəllimlə bağlı məsələlər",
    "imtahan_qiymet": "İmtahan, qiymət, kəsr, apellyasiya, sessiya, bal",
    "yataqxana": "Yataqxana, yerləşmə, otaq, yataqxana şəraiti",
    "kitabxana": "Kitabxana, kitab, elektron resurslar",
    "texniki": "Tələbə portalı, SMS sistemi, e-poçt, parol, Wi-Fi, kompüter",
    "diger": "Digər və ya aydın deyil",
}

KEYWORDS = {
    "teqaud_odenis": ["təqaüd", "teqaud", "ödəniş", "odenis", "pul", "borc", "təhsil haqqı", "maaş", "kart"],
    "arayis_sened": ["arayış", "arayis", "sənəd", "sened", "transkript", "bilet", "diplom", "spravka"],
    "ders_davamiyyet": ["cədvəl", "cedvel", "dərs", "ders", "qayıb", "qayib", "davamiyyət", "müəllim", "muellim"],
    "imtahan_qiymet": ["imtahan", "qiymət", "qiymet", "kəsr", "kesr", "apellyasiya", "sessiya", "bal", "nəticə"],
    "yataqxana": ["yataqxana", "otaq", "yerləşmə", "obşejitie"],
    "kitabxana": ["kitabxana", "kitab"],
    "texniki": ["portal", "sms", "parol", "şifrə", "sifre", "wifi", "wi-fi", "e-poçt", "mail", "sistem", "giriş"],
}
URGENT = ["təcili", "tecili", "bu gün", "sabah", "son gün", "gecikir", "cərimə", "xaric", "kəsilib", "gəlmədi"]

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
Qaydalar: müraciət bir neçə dildə və ya səhvlərlə yazıla bilər. "yüksək" prioritet: son tarix, pul itkisi, xaric olunma riski.
missing_info-nu yalnız həqiqətən vacib olanda soruş (məsələn: hansı ayın təqaüdü, hansı fənnin imtahanı).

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
                timeout=60,
            )
            if r.status_code != 200:
                continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip(), model
        except Exception:
            continue
    return None, None


def _openrouter(prompt, json_mode):
    for model in OPENROUTER_MODELS:
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
                json={"model": model, "temperature": 0.1, "messages": [{"role": "user", "content": prompt}]},
                timeout=90,
            )
            if r.status_code != 200:
                continue
            return (r.json()["choices"][0]["message"]["content"] or "").strip(), model
        except Exception:
            continue
    return None, None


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


# ---------------- Açar söz qaydaları (ehtiyat) ----------------
def keyword_analyze(text):
    t = text.lower()
    scores = {c: sum(t.count(k) for k in kws) for c, kws in KEYWORDS.items()}
    best = max(scores, key=scores.get)
    found = scores[best] > 0
    return {
        "category": best if found else "diger",
        "priority": "yüksək" if any(u in t for u in URGENT) else "orta",
        "summary": "Siz bu müraciəti göndərmək istəyirsiniz: " + (text[:160] + ("..." if len(text) > 160 else "")),
        "missing_info": "",
        "confidence": 0.7 if found else 0.3,
        "engine": "açar sözlər",
    }


# ---------------- İctimai funksiyalar ----------------
def analyze(text):
    prompt = ANALYZE_PROMPT.format(
        cats=", ".join(CATEGORIES), desc="\n".join(f"- {k}: {v}" for k, v in CATEGORIES.items()), text=text
    )
    out, model = ask(prompt, json_mode=True)
    data = _parse_json(out) if out else None
    if not data:
        return keyword_analyze(text)
    cat = data.get("category") if data.get("category") in CATEGORIES else "diger"
    prio = data.get("priority") if data.get("priority") in ("aşağı", "orta", "yüksək") else "orta"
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
    out, _ = ask(DRAFT_PROMPT.format(dept=dept, text=text, summary=summary))
    return out or (
        "Hörmətli tələbə, müraciətiniz qəbul edilib və araşdırılır. "
        "Nəticə barədə [...] tarixinədək sizə məlumat veriləcək. Hörmətlə, " + dept + "."
    )
