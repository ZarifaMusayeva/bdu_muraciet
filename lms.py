"""LMS ilə əlaqə. Hələlik mock CSV (data/lms_students.csv), sonra BDU LMS API-si ilə əvəz olunacaq.

LMS_MODE=mock        → tələbə şəxsi və ya BSU e-poçtu ilə qeydiyyatdan keçə bilər (demo)
LMS_MODE=production  → yalnız @bsu.edu.az e-poçtu qəbul olunur
Bildirişlər həmişə tələbənin ŞƏXSİ e-poçtuna gedir (varsa).
"""
import csv
import os

LMS_MODE = os.environ.get("LMS_MODE", "mock").strip().lower()
LMS_FILE = os.environ.get("LMS_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lms_students.csv"))
BSU_DOMAIN = "bsu.edu.az"

_BY_EMAIL = {}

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
            for col in ("bsu_email", "sexsi_email"):
                e = (r.get(col) or "").strip().lower()
                if e:
                    _BY_EMAIL[e] = r
    except csv.Error as e:  # pozulmuş fayl serveri yıxmasın
        print(f"[LMS] {LMS_FILE} oxunmadı: {e}", flush=True)
    print(f"[LMS] {len({r['lms_id'] for r in _BY_EMAIL.values()})} tələbə yükləndi", flush=True)


_load()


def allowed_email(email):
    """Bu rejimdə bu e-poçtla qeydiyyata icazə varmı (yalnız format/domen yoxlaması)."""
    return LMS_MODE != "production" or email.endswith("@" + BSU_DOMAIN)


def find_student(email):
    """E-poçta görə LMS qeydi. Production rejimində yalnız BSU e-poçtu ilə axtarılır."""
    email = norm_email(email)
    r = _BY_EMAIL.get(email)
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
