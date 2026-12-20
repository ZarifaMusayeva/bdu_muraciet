"""LMS ilə əlaqə: mock CSV (data/lms_students.csv) və ya real BDU LMS API-si (LMS_API_URL verilibsə).

Real inteqrasiya üçün (.env):
  LMS_API_URL=https://lms.bsu.edu.az/api/students      # GET ?email=... → bir tələbənin JSON qeydi (və ya {"data": {...}})
  LMS_API_TOKEN=...                                    # "Authorization: Bearer ..." başlığı
  LMS_FIELD_MAP=ad:first_name,soyad:last_name,...      # LMS-in sahə adları bizimkindən fərqlidirsə
Qayıdan qeyddə bu sahələr gözlənilir: lms_id, ad, soyad, fakulte, ixtisas, tehsil_seviyyesi, tehsil_formasi,
tedris_dili, odenis_formasi, kurs_texmini, bsu_email, sexsi_email. Başqa heç bir şəxsi məlumat (FİN, ünvan, telefon) saxlanmır.

LMS_MODE=mock        → tələbə şəxsi və ya BSU e-poçtu ilə qeydiyyatdan keçə bilər (demo)
LMS_MODE=production  → yalnız @bsu.edu.az e-poçtu qəbul olunur
Bildirişlər həmişə tələbənin ŞƏXSİ e-poçtuna gedir (varsa).
"""
import csv
import os

LMS_MODE = os.environ.get("LMS_MODE", "mock").strip().lower()
LMS_FILE = os.environ.get("LMS_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lms_students.csv"))
BSU_DOMAIN = "bsu.edu.az"
LMS_API_URL = os.environ.get("LMS_API_URL", "").strip()
LMS_API_TOKEN = os.environ.get("LMS_API_TOKEN", "").strip()
FIELDS = ["lms_id", "ad", "soyad", "fakulte", "ixtisas", "tehsil_seviyyesi", "tehsil_formasi", "tedris_dili",
          "odenis_formasi", "kurs_texmini", "bsu_email", "sexsi_email"]
FIELD_MAP = dict(p.split(":", 1) for p in os.environ.get("LMS_FIELD_MAP", "").split(",") if ":" in p)
_API_CACHE = {}     # e-poçt → (vaxt, qeyd): eyni tələbə üçün LMS-ə hər dəqiqə sorğu getməsin

_BY_EMAIL = {}
DEMO_STUDENT_IDS = ["S00130", "S00018", "S00050", "S00052"]   # komanda üzvləri üçün yerlər

# Tələbə e-poçtu Azərbaycan hərfləri ilə yaza bilər ("zərifə.əliyeva@bsu.edu.az"), LMS-də isə latın hərfləridir
_AZ = str.maketrans({"ə": "e", "ü": "u", "ö": "o", "ğ": "g", "ı": "i", "İ": "i", "Ə": "e", "Ü": "u", "Ö": "o", "Ğ": "g"})


def norm_email(email):
    e = (email or "").strip().replace("İ", "i").lower().translate(_AZ)
    return e.replace("ş", "sh").replace("ç", "ch").replace(" ", "")


def _read_text(path):
    """CSV-ni oxuyur. Excel/Notepad faylı UTF-8 yox, Windows kodlaşdırması ilə saxlaya bilər: onu da qəbul edirik."""
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1254", "cp1252"):
        try:
            text = raw.decode(enc)
            if enc != "utf-8-sig":
                print(f"[LMS] {os.path.basename(path)} UTF-8 deyil ({enc} kimi oxundu). "
                      "Faylı UTF-8 kimi saxlayın, yoxsa 'ə' kimi hərflər xarab ola bilər.", flush=True)
            return text
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _load():
    _BY_EMAIL.clear()
    try:
        text = _read_text(LMS_FILE)
    except OSError:
        print(f"[LMS] {LMS_FILE} tapılmadı: tələbə qeydiyyatı işləməyəcək", flush=True)
        return
    sample = text.splitlines()[0] if text else ""
    delim = ";" if sample.count(";") > sample.count(",") else ","   # Excel bəzən ";" ilə saxlayır
    try:
        for r in csv.DictReader(text.splitlines(), delimiter=delim):
            if not r.get("lms_id"):
                continue
            # Komandanın real e-poçtları repo-da saxlanmır: .env-də DEMO_STUDENT_EMAIL=birinci@gmail.com,ikinci@gmail.com
            # 1-ci → S00130 (Zərifə Aslanova, Fizika), 2-ci → S00018 (Zərifə Nəbiyeva, Jurnalistika), ...
            demo = [e.strip() for e in os.environ.get("DEMO_STUDENT_EMAIL", "").split(",") if e.strip()]
            for sid, em in zip(DEMO_STUDENT_IDS, demo):
                if r["lms_id"] == sid:
                    r["sexsi_email"] = em
            for col in ("bsu_email", "sexsi_email"):
                e = (r.get(col) or "").strip().lower()
                if e:
                    _BY_EMAIL[e] = r
    except csv.Error as e:  # pozulmuş fayl serveri yıxmasın
        print(f"[LMS] {LMS_FILE} oxunmadı: {e}", flush=True)
    print(f"[LMS] {len({r['lms_id'] for r in _BY_EMAIL.values()})} tələbə yükləndi", flush=True)
    broken = [r["lms_id"] for r in _BY_EMAIL.values() if "?" in (r.get("ad", "") + r.get("soyad", "") + r.get("ixtisas", ""))]
    if broken:
        print(f"[LMS] DİQQƏT: {len(set(broken))} qeyddə 'ə' və s. hərflər '?' olub (fayl ANSI ilə saxlanıb). "
              f"{LMS_FILE} faylını UTF-8 ilə yenidən saxlayın və ya orijinalı qaytarın.", flush=True)


def find_by_id(lms_id):
    """lms_id üzrə qeyd (mock CSV). Real API rejimində None: profil qeydiyyatda götürülüb."""
    if LMS_API_URL:
        return None
    return next((r for r in _BY_EMAIL.values() if r.get("lms_id") == lms_id), None)


_load()


def allowed_email(email):
    """Bu rejimdə bu e-poçtla qeydiyyata icazə varmı (yalnız format/domen yoxlaması)."""
    return LMS_MODE != "production" or email.endswith("@" + BSU_DOMAIN)


def _from_api(email):
    """Real LMS API: tələbəni e-poçta görə tapır. Xəta və ya tapılmasa None (qeydiyyat dayanır, sistem çökmür)."""
    import time
    import requests
    hit = _API_CACHE.get(email)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    try:
        r = requests.get(LMS_API_URL, params={"email": email}, timeout=8,
                         headers={"Authorization": f"Bearer {LMS_API_TOKEN}"} if LMS_API_TOKEN else {})
        if r.status_code == 404:
            rec = None
        else:
            r.raise_for_status()
            data = r.json()
            data = data.get("data", data) if isinstance(data, dict) else (data[0] if data else None)
            rec = {f: str(data.get(FIELD_MAP.get(f, f)) or "").strip() for f in FIELDS} if data else None
            if rec and not rec["lms_id"]:
                rec = None
    except Exception as e:
        print(f"[LMS API XƏTA] {e}", flush=True)
        return None
    _API_CACHE[email] = (time.time(), rec)
    return rec


def find_student(email):
    """E-poçta görə LMS qeydi. Production rejimində yalnız BSU e-poçtu ilə axtarılır."""
    email = norm_email(email)
    r = _from_api(email) if LMS_API_URL else _BY_EMAIL.get(email)
    if not r:
        return None
    if LMS_MODE == "production" and norm_email(r.get("bsu_email")) != email:
        return None
    return r


def profile(r):
    """Müraciət sistemində saxlanılan sahələr (LMS-dən gəlir, tələbə doldurmur)."""
    return {
        "lms_id": r["lms_id"],
        "full_name": f'{r["ad"]} {r["soyad"]}'.strip(),
        "faculty": r["fakulte"],
        "specialty": r["ixtisas"],
        "level": r["tehsil_seviyyesi"],
        "study_form": r["tehsil_formasi"],
        "study_lang": r["tedris_dili"],
        "pay_form": r["odenis_formasi"],
        "course": int(r["kurs_texmini"]) if r.get("kurs_texmini") else None,
        "notify_email": (r.get("sexsi_email") or r.get("bsu_email") or "").lower(),
    }