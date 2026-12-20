"""BDU rəsmi məlumatları üzrə sadə axtarış (data/bilgi.json). AI qaralamalarını faktlara bağlamaq üçün.

Embedding yoxdur: söz kökləri (ilk 5 hərf) üst-üstə düşməsi + kateqoriyaya uyğun sənədə üstünlük.
"""
import json
import os
import re

from llm import _fold

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bilgi.json")
SITE_PATH = os.environ.get("SITE_CACHE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                                                       "site_cache.json"))


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


DOC_CHUNKS = _load(PATH)               # rəsmi sənədlər (sabit)
SITE_CHUNKS = _load(SITE_PATH)         # site_scraper.py: BDU saytından dövri yenilənən hissələr
CHUNKS = DOC_CHUNKS + SITE_CHUNKS

# Kateqoriya → hansı rəsmi sənəd ona aiddir
CAT_SOURCES = {
    "yataqxana": ["yataqxana", "telebe_heyati"], "kitabxana": ["kitabxana"],
    "teqaud_odenis": ["maliyye_ve_odenisler"], "tehsil_senedleri": ["diplom_ve_senedler"],
    "arayis_sened": ["diplom_ve_senedler", "poliklinika"], "ders_davamiyyet": ["poliklinika"],
    "psixoloji_yardim": ["psixoloji_destek"], "karyera": ["karyera_ve_mezunlar"],
    "beynelxalq": ["beynelxalq_emekdasliq_mubadile_tecrube"],
    "gencler_siyaseti": ["telebe_heyati"], "medeniyyet": ["telebe_heyati"], "idman": ["telebe_heyati"],
    "hemkarlar": ["telebe_heyati"], "imtahan_qiymet": ["maliyye_ve_odenisler"], "diger": ["qebul_ve_qeydiyyat"],
}
STOP = {"universitet", "telebe", "telebeler", "bakidovlet", "dovlet", "uzre", "ucun", "olan", "olunur", "edilir",
        "bilerem", "lazimdir", "necə", "nece", "salam", "haqqinda", "zaman", "sonra", "kimi", "butun"}


def _stems(text):
    return {w[:5] for w in re.findall(r"[a-zа-я0-9]+", _fold(text)) if len(w) >= 4 and w not in STOP}


_INDEX = [(c, _stems(c["title"] + " " + c["text"])) for c in CHUNKS]

# Vəzifə/rəhbərlik sualları: cavab yalnız saytdadır, sayt hissəsinə üstünlük verilir
ROLE_WORDS = ["rektor", "prorektor", "dekan", "rehber", "rector", "dean", "leadership", "ректор", "декан",
              "руковод", "elaqe", "telefon", "unvan", "contact", "адрес"]


def reload():
    """Sayt keşi yeniləndikdən sonra indeksi yenidən qurur (server dayanmadan)."""
    global SITE_CHUNKS, CHUNKS, _INDEX
    SITE_CHUNKS = _load(SITE_PATH)
    CHUNKS = DOC_CHUNKS + SITE_CHUNKS
    _INDEX = [(c, _stems(c["title"] + " " + c["text"])) for c in CHUNKS]
    return len(SITE_CHUNKS)


def site_info():
    dates = sorted({c.get("date", "") for c in SITE_CHUNKS if c.get("date")})
    return {"chunks": len(SITE_CHUNKS), "pages": len({c.get("url") for c in SITE_CHUNKS}),
            "date": dates[-1] if dates else None}


def search(text, category=None, k=3, min_score=2):
    """Ən uyğun rəsmi parçalar: [{id, source, title, text, score}]"""
    q = _stems(text)
    if not q:
        return []
    allowed = set(CAT_SOURCES.get(category, []))
    if category and not allowed:
        return []   # bu mövzu üçün rəsmi sənəd yoxdur: başqa mövzunun sənədini qarışdırmırıq
    role = any(w in _fold(text) or w in text.lower() for w in ROLE_WORDS)
    scored = []
    for c, stems in _INDEX:
        if allowed and c["source"] not in allowed:
            continue    # yalnız müraciətin öz mövzusuna aid sənədlər (məs. "tələbə portalı" ≠ portal.edu.az)
        overlap = len(q & stems)
        if overlap >= 1:
            if role and c["source"] == "bdu_sayt":
                overlap += 2        # "rektor kimdir": rəsmi sənəddə yox, saytın rəhbərlik səhifəsində
            scored.append((overlap, c))
    scored.sort(key=lambda x: -x[0])
    return [dict(c, score=s) for s, c in scored[:k]]
