"""BDU tələbə müraciətləri: backend (FastAPI + SQLite).

İşə salmaq:  uvicorn app:app --reload   →  http://127.0.0.1:8000
"""
import datetime as dt
import hashlib
import json
import requests
import os
import re
from email.message import EmailMessage
import ssl
import smtplib
import secrets
import time
import sqlite3
from typing import Literal, Optional


def _load_env(path=".env"):
    """.env faylından açarları oxuyur (GEMINI_API_KEY=..., OPENROUTER_API_KEY=...)."""
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

from fastapi import Depends, FastAPI, Header, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from typing import Annotated  # noqa: E402
from pydantic import BaseModel, Field, StringConstraints  # noqa: E402

import llm
import lms  # noqa: E402

DB = os.environ.get("DB_PATH", "bdu.db")
STATUSES = ["Qəbul edildi", "Yönləndirildi", "İcrada", "Cavablandı", "Bağlandı"]
OPEN_STATUSES = ("Qəbul edildi", "Yönləndirildi", "İcrada")
SESSION_DAYS = 7             # giriş bu qədər gün etibarlıdır
CODE_TTL_MIN = 10            # təsdiq kodu bu qədər dəqiqə etibarlıdır
CODE_MAX_TRIES = 5           # bir koda ən çox bu qədər yanlış cəhd
CODE_RESEND_SEC = 60         # eyni e-poçta kod göndərmə arasındakı minimum fasilə
CODE_PER_HOUR = 5            # eyni e-poçta saatda ən çox bu qədər kod
# Poçt serveri (.env). SMTP_HOST boşdursa, məktub göndərilmir: kod server konsoluna yazılır,
# mock rejimində isə ekranda da göstərilir (yalnız demo üçün).
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587") or 587)
SMTP_SECURITY = os.environ.get("SMTP_SECURITY", "starttls").strip().lower()   # starttls | ssl | none
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", "").strip() or SMTP_USER
# Pulsuz hostinglər (məs. Render Free) SMTP portlarını (25/465/587) bağlayır: orada poçt HTTPS API ilə göndərilir.
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "").strip()
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
MAIL_FROM = os.environ.get("MAIL_FROM", "").strip() or SMTP_FROM          # təsdiqlənmiş göndərən ünvan
MAIL_FROM_NAME = os.environ.get("MAIL_FROM_NAME", "Lumen · BDU").strip()
MAIL_ENABLED = bool((BREVO_API_KEY or RESEND_API_KEY) and MAIL_FROM) or bool(SMTP_HOST)
NOTIFY_STATUS = os.environ.get("NOTIFY_STATUS", "1") != "0"               # status dəyişəndə tələbəyə məktub
# Demo hesablarının parolu. Mock rejimində verilməyibsə "1234"; production-da verilməyibsə hər hesaba təsadüfi parol.
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "").strip()
DEFAULT_DEMO_PW = "Lumen2026!"     # mock rejimində standart parol (köhnə "1234" avtomatik bununla əvəz olunur)
# Demo hesablarının giriş e-poçtları bu domendədir. Bu ünvanlara HEÇ VAXT məktub göndərilmir (send_email bloklayır).
DEMO_MAIL_DOMAIN = os.environ.get("DEMO_MAIL_DOMAIN", "lumen-demo.az").strip().lower()
# Qeydiyyat kodunu ekranda göstərmək (yalnız poçt qurulmayan lokal demo üçün). İnternetdəki saytda 0 qoyun.
SHOW_DEMO_CODES = os.environ.get("SHOW_DEMO_CODES", "1" if not os.environ.get("RENDER") else "0") == "1"

SLA_DAYS = 3                 # bu qədər gün cavabsız qalan müraciət "gecikən" sayılır
MAX_DELAYS = 2               # şöbə müddəti ən çox 2 dəfə uzada bilər
MAX_EXTEND_DAYS = 14         # ...və ilkin müddətdən ən çox 14 gün sonraya
MIN_CONFIDENCE = 0.6         # AI bundan az əmindirsə, müraciət ümumi qəbula düşür
GENERAL_DEPT = "Sənədlər və Müraciətlərlə iş şöbəsi"

DEPARTMENTS = [
    (GENERAL_DEPT, "Ərizə, şikayət, təklif, arxiv arayışı; AI-ın əmin olmadığı müraciətləri əl ilə yönləndirir"),
    ("Maliyyə şöbəsi", "Təqaüd, ödənişlər, təhsil haqqı"),
    ("Dekanlıq", "Arayışlar, sənədlər, dərs cədvəli, davamiyyət"),
    ("Tədrisin təşkili və idarə olunması Mərkəzi", "İmtahan sessiyası, qiymətlər, akademik məzuniyyət, köçürülmə və bərpa, təcrübə"),
    ("Tələbə şəhərciyi", "Yataqxana: yerləşmə, otaq, kommunal problemlər, yataqxana qaydaları"),
    ("Elmi Kitabxana", "Kitab və elektron resurslar"),
    ("İnformasiya Texnologiyaları Mərkəzi", "Portal, parol, e-poçt, internet"),
    ("Beynəlxalq əlaqələr şöbəsi", "Mübadilə proqramları, Erasmus, ikili diplom, yay məktəbləri"),
    ("Psixoloji yardım sektoru", "Stress, imtahan qorxusu, psixoloji dəstək (məxfi)"),
    ("Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi", "Tələbə elmi cəmiyyəti, konfranslar, qrantlar, elmi məqalə, patent, startap"),
    ("Xarici tələbələrlə iş şöbəsi", "Əcnəbi tələbələr: yaşayış icazəsi, təhsil kartı, tibbi sığorta, adaptasiya"),
    ("Humanitar məsələlər və gənclər siyasəti şöbəsi", "Tələbə təşkilatları, könüllülük, tədbirlər, müsabiqələr"),
    ("Mədəniyyət-yaradıcılıq Mərkəzi", "Rəqs, xor, ansambl, dram və rəsm dərnəkləri, festivallar"),
    ("İdman-sağlamlıq mərkəzi", "İdman komandaları, idman zalı, hovuz, turnirlər"),
    ("Təhsil sənədləri və elektron məlumatlar şöbəsi", "Diplom, diplom əlavəsi, rəsmi transkript, dublikat"),
    ("Karyera və Məzunlarla İş Mərkəzi", "Vakansiya, CV, iş təcrübəsi proqramları, məzunlar"),
    ("Tələbə Həmkarlar İttifaqı Komitəsi", "Maddi yardım, sosial dəstək, endirim kartları"),
    # Kateqoriyası olmayan, amma müraciətin ötürülə biləcəyi real struktur bölmələri (Excel: Şəxslərin şöbələri)
    ("Magistratura şöbəsi", "Magistratura təhsili ilə bağlı məsələlər"),
    ("Doktorantura şöbəsi", "Doktorantura, dissertasiya"),
    ("Qiyabi və Əlavə təhsil şöbəsi", "Qiyabi və əlavə təhsil"),
    ("Mühasibat uçotu və hesabatı şöbəsi", "Ödənişlərin uçotu, hesablaşmalar"),
    ("Hərbi səfərbərlik şöbəsi", "Hərbi qeydiyyat, hərbi xidmətə çağırışdan möhlət"),
    ("Təsərrüfat şöbəsi", "Binaların təsərrüfat işləri, inventar"),
    ("Təmir-tikinti işləri sektoru", "Auditoriya və binalarda təmir"),
    ("Etika komissiyası (məxfi şikayətlər)", "Müəllim/əməkdaşdan rüşvət, təhqir, təcavüz şikayətləri: məzmunu yalnız komissiya görür"),
    ("Abadlıq və təmizlik işləri sektoru", "Təmizlik, ərazinin abadlığı"),
    ("Hüquq klinikası", "Tələbələrə pulsuz hüquqi məsləhət"),
]
# Fakültə dekanlıqları: davamiyyət və arayış müraciətləri tələbənin ÖZ fakültəsinə gedir
FACULTIES = ["Biologiya", "Coğrafiya", "Ekologiya və torpaqşünaslıq", "Filologiya", "Fizika", "Geologiya", "Hüquq",
             "İnformasiya və sənəd menecmenti", "Jurnalistika", "Kimya", "Beynəlxalq münasibətlər və iqtisadiyyat",
             "Sosial elmlər və psixologiya", "Şərqşünaslıq", "Tarix", "Tətbiqi riyaziyyat və kibernetika"]
DEAN = "{} fakültəsi (dekanlıq)"
DEPARTMENTS += [(DEAN.format(f), f"{f} fakültəsinin dekanlığı: arayış, davamiyyət, dərs cədvəli") for f in FACULTIES]
FACULTY_ROUTED = ("arayis_sened", "ders_davamiyyet")
ROUTING = {
    "teqaud_odenis": "Maliyyə şöbəsi", "arayis_sened": "Dekanlıq", "ders_davamiyyet": "Dekanlıq",
    "imtahan_qiymet": "Tədrisin təşkili və idarə olunması Mərkəzi", "yataqxana": "Tələbə şəhərciyi", "kitabxana": "Elmi Kitabxana",
    "texniki": "İnformasiya Texnologiyaları Mərkəzi", "beynelxalq": "Beynəlxalq əlaqələr şöbəsi",
    "psixoloji_yardim": "Psixoloji yardım sektoru", "elm_innovasiya": "Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi",
    "xarici_telebe": "Xarici tələbələrlə iş şöbəsi",
    "gencler_siyaseti": "Humanitar məsələlər və gənclər siyasəti şöbəsi",
    "medeniyyet": "Mədəniyyət-yaradıcılıq Mərkəzi", "idman": "İdman-sağlamlıq mərkəzi",
    "tehsil_senedleri": "Təhsil sənədləri və elektron məlumatlar şöbəsi",
    "karyera": "Karyera və Məzunlarla İş Mərkəzi",
    "hemkarlar": "Tələbə Həmkarlar İttifaqı Komitəsi", "herbi": "Hərbi səfərbərlik şöbəsi",
    "bina_temir": "Təmir-tikinti işləri sektoru",
    "diger": GENERAL_DEPT,
}
# (istifadəçi adı, parol, ad soyad, rol, şöbə, fakültə)
USERS = [
    ("telebe", "1234", "Aysel Məmmədova", "student", None, "Tətbiqi riyaziyyat və kibernetika"),
    ("telebe2", "1234", "Murad Həsənov", "student", None, "Fizika"),
    ("maliyye", "1234", "Nigar Əliyeva", "staff", "Maliyyə şöbəsi", None),
    ("dekanliq", "1234", "Rauf Quliyev", "staff", "Dekanlıq", None),
    ("tedris", "1234", "Leyla Kərimova", "staff", "Tədrisin təşkili və idarə olunması Mərkəzi", None),
    ("psixoloq", "1234", "Günay Rəhimova", "staff", "Psixoloji yardım sektoru", None),
    ("it", "1234", "Tural Nəsirov", "staff", "İnformasiya Texnologiyaları Mərkəzi", None),
    ("yataqxana", "1234", "Səbinə Hüseynova", "staff", "Tələbə şəhərciyi", None),
    ("kitabxana", "1234", "Fidan Qasımova", "staff", "Elmi Kitabxana", None),
    ("beynelxalq", "1234", "Kamran Əhmədov", "staff", "Beynəlxalq əlaqələr şöbəsi", None),
    ("xarici", "1234", "Aytən Rzayeva", "staff", "Xarici tələbələrlə iş şöbəsi", None),
    ("elm", "1234", "Orxan Məlikov", "staff", "Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi", None),
    ("gencler", "1234", "Nərmin Abbasova", "staff", "Humanitar məsələlər və gənclər siyasəti şöbəsi", None),
    ("medeniyyet", "1234", "Lalə Səfərova", "staff", "Mədəniyyət-yaradıcılıq Mərkəzi", None),
    ("idman", "1234", "Elçin Vəliyev", "staff", "İdman-sağlamlıq mərkəzi", None),
    ("senedler", "1234", "Samir Cəfərov", "staff", "Təhsil sənədləri və elektron məlumatlar şöbəsi", None),
    ("karyera", "1234", "Aynur İsmayılova", "staff", "Karyera və Məzunlarla İş Mərkəzi", None),
    ("hemkarlar", "1234", "Vüsal Ağayev", "staff", "Tələbə Həmkarlar İttifaqı Komitəsi", None),
    # Admin = Sənədlər və Müraciətlərlə iş şöbəsi: ümumi nəzarət + AI-ın əmin olmadığı müraciətləri yönləndirir
    ("admin", "1234", "Elvin Babayev", "admin", GENERAL_DEPT, None),
    ("magistratura", "1234", "Aynurə Talıbova", "staff", "Magistratura şöbəsi", None),
    ("doktorantura", "1234", "Rəşad Əsgərov", "staff", "Doktorantura şöbəsi", None),
    ("qiyabi", "1234", "Könül Bağırova", "staff", "Qiyabi və Əlavə təhsil şöbəsi", None),
    ("muhasibat", "1234", "Elnur Səmədli", "staff", "Mühasibat uçotu və hesabatı şöbəsi", None),
    ("herbi", "1234", "Fərhad Nəbiyev", "staff", "Hərbi səfərbərlik şöbəsi", None),
    ("teserrufat", "1234", "Ülviyyə Cəfərli", "staff", "Təsərrüfat şöbəsi", None),
    ("temir", "1234", "Ceyhun Mirzəyev", "staff", "Təmir-tikinti işləri sektoru", None),
    ("abadliq", "1234", "Lamiyə Qocayeva", "staff", "Abadlıq və təmizlik işləri sektoru", None),
    ("huquq_klinika", "1234", "Zaur Həsənli", "staff", "Hüquq klinikası", None),
    ("etika", "1234", "Rövşən Kərimli", "staff", "Etika komissiyası (məxfi şikayətlər)", None),
]


def _slug(s):
    s = s.lower().translate(str.maketrans("əöüğışçİ", "eougiscı")).replace("ı", "i")
    return re.sub(r"[^a-z]", "", s.split()[0])


DEAN_NAMES = ['Gülnar Abbaslı', 'Ramil Şükürov', 'Nailə Kazımova', 'Tofiq Əlizadə', 'Sevda Paşayeva', 'İlkin Sadıqlı', 'Mətanət Rüstəmova', 'Anar Bədəlov', 'Xanım Vəliyeva', 'Rüfət Nağıyev', 'Şəbnəm Quliyeva', 'Emin Hacıyev', 'Təranə Salmanova', 'Vüqar Əlibəyli', 'Səadət Hümbətova']   # uydurma demo adları (real əməkdaş adları istifadə olunmur)
USERS += [(f"dek_{_slug(f)}", "1234", DEAN_NAMES[i], "staff", DEAN.format(f), None) for i, f in enumerate(FACULTIES)]

# Giriş e-poçtları: hər şöbənin öz qutusu (məs. maliyye@lumen-demo.az). Köhnə istifadəçi adları da işləyir.
_EMAIL_LOCAL = {"admin": "muracietler", "telebe": "aysel.memmedova", "telebe2": "murad.hasanov", "it": "itm",
                "senedler": "tehsil.senedleri"}


def demo_email(username):
    if username.startswith("dek_"):
        local = username[4:] + ".dekanliq"
    else:
        local = _EMAIL_LOCAL.get(username, username.replace("_", "."))
    return f"{local}@{DEMO_MAIL_DOMAIN}"


def show_demo_accounts():
    """Hesab siyahısı + parol yalnız lokal demoda görünür. İnternetdə (Render) gizlidir: SHOW_DEMO_ACCOUNTS=1 ilə açılır."""
    default = "0" if os.environ.get("RENDER") else "1"
    return lms.LMS_MODE == "mock" and not DEMO_PASSWORD and os.environ.get("SHOW_DEMO_ACCOUNTS", default) == "1"


def demo_pw():
    return DEMO_PASSWORD or DEFAULT_DEMO_PW


# Şöbənin "Əlaqə" adı: həmin şöbənin demo hesabı (uydurma ad). Real əməkdaş adları sistemdə saxlanmır.
DEPT_CONTACT = {}
for _u, _p, _fn, _role, _d, _fac in USERS:
    if _role in ("staff", "admin") and _d and _d not in DEPT_CONTACT:
        DEPT_CONTACT[_d] = _fn


# ---------------- Baza ----------------
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def now(days_ago=0, hours_ago=0):
    t = dt.datetime.now() - dt.timedelta(days=days_ago, hours=hours_ago)
    return t.isoformat(timespec="seconds")


def hash_pw(pw, salt=None):
    """PBKDF2, hər istifadəçiyə ayrıca salt. Saxlanılan format: pbkdf2$<salt>$<hash>."""
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
    return f"pbkdf2${salt}${h}"


def check_pw(pw, stored):
    if stored and "$" not in stored:   # köhnə bazadakı format (bdu.db silinməyibsə)
        legacy = hashlib.pbkdf2_hmac("sha256", pw.encode(), b"bdu-hackathon", 100_000).hex()
        return secrets.compare_digest(legacy, stored)
    try:
        _, salt, _h = stored.split("$")
    except (ValueError, AttributeError):
        return False
    return secrets.compare_digest(hash_pw(pw, salt), stored)


def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS departments (id INTEGER PRIMARY KEY, name TEXT UNIQUE, description TEXT);
    CREATE TABLE IF NOT EXISTS routing (category TEXT PRIMARY KEY, department_id INTEGER);
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT,
        full_name TEXT, role TEXT, department_id INTEGER, faculty TEXT);
    CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER);
    CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY, student_id INTEGER, text TEXT, summary TEXT,
        category TEXT, priority TEXT, confidence REAL, department_id INTEGER, status TEXT, answer TEXT,
        engine TEXT, created_at TEXT, updated_at TEXT, answered_at TEXT);
    CREATE TABLE IF NOT EXISTS email_codes (email TEXT PRIMARY KEY, salt TEXT, code_hash TEXT, expires_at TEXT,
        tries INTEGER DEFAULT 0, created_at TEXT);
    CREATE TABLE IF NOT EXISTS faq_feedback (id INTEGER PRIMARY KEY, faq_id INTEGER, helped INTEGER, at TEXT);
    CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, request_id INTEGER, status TEXT, note TEXT,
        actor TEXT, at TEXT);
    CREATE TABLE IF NOT EXISTS request_views (id INTEGER PRIMARY KEY, request_id INTEGER, user_id INTEGER, at TEXT);
    CREATE TABLE IF NOT EXISTS chat (id INTEGER PRIMARY KEY, request_id INTEGER, dept_id INTEGER, sender TEXT, author TEXT,
                                     text TEXT, at TEXT);
    CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY, request_id INTEGER, kind TEXT, text TEXT,
        new_due TEXT, actor TEXT, at TEXT);   -- rəhbərlik xatırlatması və gecikmə səbəbi: tələbə görmür
    CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY, request_id INTEGER, name TEXT, mime TEXT, size INTEGER,
        data BLOB, uploader TEXT, at TEXT);
    """)
    for sql in ("ALTER TABLE users ADD COLUMN email TEXT", "ALTER TABLE users ADD COLUMN course INTEGER",
                "ALTER TABLE users ADD COLUMN created_at TEXT", "ALTER TABLE sessions ADD COLUMN created_at TEXT",
                "ALTER TABLE requests ADD COLUMN sla_from TEXT",
                "ALTER TABLE users ADD COLUMN lms_id TEXT", "ALTER TABLE users ADD COLUMN specialty TEXT",
                "ALTER TABLE users ADD COLUMN level TEXT", "ALTER TABLE users ADD COLUMN study_form TEXT",
                "ALTER TABLE users ADD COLUMN study_lang TEXT", "ALTER TABLE users ADD COLUMN pay_form TEXT",
                "ALTER TABLE users ADD COLUMN notify_email TEXT", "ALTER TABLE requests ADD COLUMN lang TEXT",
                "ALTER TABLE requests ADD COLUMN summary_user TEXT", "ALTER TABLE requests ADD COLUMN rating INTEGER",
                "ALTER TABLE requests ADD COLUMN rating_comment TEXT", "ALTER TABLE requests ADD COLUMN ai_category TEXT",
                "ALTER TABLE requests ADD COLUMN pending_dept_id INTEGER", "ALTER TABLE requests ADD COLUMN pending_note TEXT",
                "ALTER TABLE requests ADD COLUMN due_override TEXT", "ALTER TABLE requests ADD COLUMN overdue_mailed INTEGER",
                "ALTER TABLE departments ADD COLUMN email TEXT",
                "ALTER TABLE requests ADD COLUMN chat_forced INTEGER", "ALTER TABLE requests ADD COLUMN chat_seen_student INTEGER",
                "ALTER TABLE requests ADD COLUMN chat_seen_staff INTEGER",
                "ALTER TABLE history ADD COLUMN staff_note TEXT", "ALTER TABLE chat ADD COLUMN sensitive INTEGER",
                "ALTER TABLE users ADD COLUMN pw_changed INTEGER"):
        try:
            con.execute(sql)
        except sqlite3.OperationalError:
            pass  # sütun artıq var
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users(email)")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_lms ON users(lms_id)")
    if con.execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 0:
        seed(con)
    sync_structure(con)
    con.commit()
    con.close()


def sync_structure(con):
    """Köhnə bazada da yeni/adı dəyişən şöbələr, marşrutlar və hesablar olsun (bdu.db silinmədən)."""
    renames = {"Yataqxana idarəsi": "Tələbə şəhərciyi", "Təhsil sənədləri ilə iş şöbəsi": "Təhsil sənədləri və elektron məlumatlar şöbəsi",
               "İdman-Sağlamlıq Mərkəzi": "İdman-sağlamlıq mərkəzi"}
    for old, new in renames.items():
        if not con.execute("SELECT 1 FROM departments WHERE name=?", (new,)).fetchone():
            con.execute("UPDATE departments SET name=? WHERE name=?", (new, old))
    for name, desc in DEPARTMENTS:
        con.execute("INSERT OR IGNORE INTO departments(name, description) VALUES (?,?)", (name, desc))
    for cat, dname in ROUTING.items():
        con.execute("INSERT OR REPLACE INTO routing VALUES (?,?)", (cat, dept_id(con, dname)))
    for u, p, fn, role, dname, fac in USERS:
        row = con.execute("SELECT id FROM users WHERE username=?", (u,)).fetchone()
        if row:
            con.execute("UPDATE users SET full_name=? WHERE id=? AND role IN ('staff','admin')", (fn, row["id"]))
            if DEMO_PASSWORD:     # bazanı silmədən demo parolu; istifadəçi parolunu özü dəyişibsə toxunulmur
                con.execute("UPDATE users SET password=? WHERE id=? AND COALESCE(pw_changed,0)=0",
                            (hash_pw(DEMO_PASSWORD), row["id"]))
            elif lms.LMS_MODE == "mock":
                old = con.execute("SELECT password FROM users WHERE id=?", (row["id"],)).fetchone()["password"]
                if check_pw("1234", old):     # köhnə zəif demo parolu → yeni standart parol (dəyişdirilmiş parol 1234 ola bilməz)
                    con.execute("UPDATE users SET password=? WHERE id=?", (hash_pw(DEFAULT_DEMO_PW), row["id"]))
        else:
            pw = DEMO_PASSWORD or (secrets.token_urlsafe(9) if lms.LMS_MODE == "production" else DEFAULT_DEMO_PW)
            con.execute("INSERT INTO users(username,password,full_name,role,department_id,faculty) VALUES (?,?,?,?,?,?)",
                        (u, hash_pw(pw), fn, role, dept_id(con, dname) if dname else None, fac))
        con.execute("UPDATE users SET email=? WHERE username=? AND (email IS NULL OR email='')", (demo_email(u), u))


PSY_DEPT = "Psixoloji yardım sektoru"
ETHICS_DEPT = "Etika komissiyası (məxfi şikayətlər)"
CONFIDENTIAL_DEPTS = (PSY_DEPT, ETHICS_DEPT)


def category_for_dept(dname, current):
    """Ötürüləndə mövzu da yeni şöbəyə uyğunlaşır (statistika və AI qaralaması düz mövzuya əsaslansın).
    AI-ın ilkin seçimi ai_category sütununda qalır."""
    if dname == PSY_DEPT:
        return "psixoloji_yardim"
    if dname.endswith("(dekanlıq)"):
        cands = list(FACULTY_ROUTED)
    else:
        cands = [c for c, d in ROUTING.items() if d == dname and c not in CONFIDENTIAL]
    if current in cands or dname == ETHICS_DEPT:
        return current if current not in CONFIDENTIAL else "diger"
    return cands[0] if cands else "diger"


def is_conf(r):
    """Məxfi müraciət: psixoloji mövzu və ya psixoloq/etika komissiyasındadır. Admin məzmunu görmür."""
    return r.get("category") in CONFIDENTIAL or r.get("department") in CONFIDENTIAL_DEPTS


def _fold_name(s):
    return re.sub(r"\s+", " ", (s or "").replace("İ", "i").lower()).strip()


def route_dept(category, faculty=None):
    """Kateqoriya → şöbə. Arayış və davamiyyət tələbənin öz fakültəsinin dekanlığına gedir (varsa)."""
    if category in FACULTY_ROUTED and faculty:
        f = _fold_name(faculty).replace(" fakültəsi", "")
        for fac in FACULTIES:
            if _fold_name(fac) == f:
                return DEAN.format(fac)
    return ROUTING.get(category, GENERAL_DEPT)


def dept_id(con, name):
    return con.execute("SELECT id FROM departments WHERE name=?", (name,)).fetchone()["id"]


def seed(con):
    for name, desc in DEPARTMENTS:
        con.execute("INSERT INTO departments(name, description) VALUES (?,?)", (name, desc))
    for cat, dname in ROUTING.items():
        con.execute("INSERT INTO routing VALUES (?,?)", (cat, dept_id(con, dname)))
    for u, p, fn, role, dname, fac in USERS:
        if DEMO_PASSWORD:
            p = DEMO_PASSWORD
        elif lms.LMS_MODE == "mock":
            p = DEFAULT_DEMO_PW
        elif lms.LMS_MODE == "production":
            p = secrets.token_urlsafe(9)    # real rejimdə "1234" olmaz: parol bir dəfə loga yazılır
            print(f"[HESAB] {u}: {p}", flush=True)
        con.execute("INSERT INTO users(username,password,full_name,role,department_id,faculty) VALUES (?,?,?,?,?,?)",
                    (u, hash_pw(p), fn, role, dept_id(con, dname) if dname else None, fac))
    # Dashboard boş görünməsin deyə bir neçə köhnə nümunə müraciət
    demo = [
        ("telebe2", "Təqaüdüm bu ay kartıma köçürülməyib, səbəbini öyrənmək istəyirəm.",
         "Siz bu ayın təqaüdünün niyə köçürülmədiyini öyrənmək istəyirsiniz.", "teqaud_odenis", "yüksək", "İcrada", 5),
        ("telebe2", "Hərbi komissarlıq üçün arayış lazımdır.",
         "Siz hərbi komissarlığa təqdim etmək üçün arayış istəyirsiniz.", "arayis_sened", "orta", "Cavablandı", 4),
        ("telebe", "Riyazi analiz imtahanında qiymətim sistemə səhv düşüb, 78 əvəzinə 58 yazılıb.",
         "Siz riyazi analiz imtahanından qiymətinizin sistemə səhv daxil edildiyini bildirirsiniz.",
         "imtahan_qiymet", "yüksək", "Yönləndirildi", 4),
        ("telebe2", "Yataqxanada otağımın pəncərəsi sınıb, otaq çox soyuqdur.",
         "Siz yataqxana otağınızdakı sınıq pəncərənin təmirini istəyirsiniz.", "yataqxana", "yüksək", "Cavablandı", 2),
        ("telebe", "Portala daxil ola bilmirəm, parolu bərpa etmək lazımdır.",
         "Siz tələbə portalına giriş üçün parolunuzun bərpasını istəyirsiniz.", "texniki", "orta", "Bağlandı", 6),
    ]
    # Problem radarı üçün: son saatlarda eyni problemi yazan bir neçə tələbə
    portal = ["Portala girə bilmirəm", "Salam, portala girə bilmirəm!", "Portala gire bilmirem",
              "Bu gün portala girə bilmirəm"]
    for i, text in enumerate(portal):
        demo.append(("telebe2" if i % 2 else "telebe", text, "Siz tələbə portalına daxil ola bilmirsiniz.",
                     "texniki", "orta", "Yönləndirildi", 0))
    SEED_STAFF = {'Siz bu ayın təqaüdünün niyə köçürülmədiyini öyrənmək istəyirsiniz.': 'Tələbə bu ayın təqaüdünün niyə köçürülmədiyini öyrənmək istəyir.', 'Siz hərbi komissarlığa təqdim etmək üçün arayış istəyirsiniz.': 'Tələbə hərbi komissarlığa təqdim etmək üçün arayış istəyir.', 'Siz riyazi analiz imtahanından qiymətinizin sistemə səhv daxil edildiyini bildirirsiniz.': 'Tələbə riyazi analiz imtahanından qiymətinin sistemə səhv daxil edildiyini bildirir.', 'Siz yataqxana otağınızdakı sınıq pəncərənin təmirini istəyirsiniz.': 'Tələbə yataqxana otağındakı sınıq pəncərənin təmirini istəyir.', 'Siz tələbə portalına giriş üçün parolunuzun bərpasını istəyirsiniz.': 'Tələbə portala giriş üçün parolunun bərpasını istəyir.', 'Siz tələbə portalına daxil ola bilmirsiniz.': 'Tələbə portala daxil ola bilmir.'}
    for uname, text, summ, cat, prio, status, days in demo:
        sid = con.execute("SELECT id FROM users WHERE username=?", (uname,)).fetchone()["id"]
        did = con.execute("SELECT department_id FROM routing WHERE category=?", (cat,)).fetchone()[0]
        created = now(days_ago=days) if days else now(hours_ago=1)
        answered = now(days_ago=days - 1) if status in ("Cavablandı", "Bağlandı") else None
        answer = "Müraciətiniz həll olundu. Əlavə sualınız olarsa, bizə yazın." if answered else None
        cur = con.execute(
            "INSERT INTO requests(student_id,text,summary,category,priority,confidence,department_id,status,answer,"
            "engine,created_at,updated_at,answered_at,summary_user) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, text, SEED_STAFF.get(summ, summ), cat, prio, 0.9, did, status, answer, "demo", created,
             answered or created, answered, summ))
        rid = cur.lastrowid
        con.execute("INSERT INTO history(request_id,status,note,actor,at) VALUES (?,?,?,?,?)",
                    (rid, "Qəbul edildi", "Müraciət göndərildi", "Tələbə", created))
        con.execute("INSERT INTO history(request_id,status,note,actor,at) VALUES (?,?,?,?,?)",
                    (rid, "Yönləndirildi", "AI tərəfindən avtomatik yönləndirildi", "Sistem", created))
        if status != "Yönləndirildi":
            con.execute("INSERT INTO history(request_id,status,note,actor,at) VALUES (?,?,?,?,?)",
                        (rid, status, "", "Şöbə", answered or created))


# ---------------- Tətbiq və autentifikasiya ----------------
app = FastAPI(title="BDU Müraciətlər")
init_db()

# Zeynəbin Next.js frontend-i (port 3000) bu API-yə müraciət edə bilsin
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])


DEPT_SEEN = {}   # şöbə id → son fəaliyyət vaxtı (yaddaşda, bazaya yazılmır)


def current_user(authorization: str = Header(None)):
    token = (authorization or "").replace("Bearer ", "")
    con = db()
    row = con.execute("""SELECT u.*, s.created_at AS session_at FROM sessions s JOIN users u ON u.id=s.user_id
                         WHERE s.token=?""", (token,)).fetchone()
    if row and row["session_at"] and row["session_at"] < now(days_ago=SESSION_DAYS):
        con.execute("DELETE FROM sessions WHERE token=?", (token,))
        con.commit()
        row = None
    con.close()
    if not row:
        raise HTTPException(401, "Giriş tələb olunur")
    if row["role"] == "staff" and row["department_id"]:
        DEPT_SEEN[row["department_id"]] = time.time()   # canlı söhbət: "şöbə onlayndır" göstəricisi
    return dict(row, _token=token)


def need(*roles):
    def dep(user=Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "Bu əməliyyat üçün icazəniz yoxdur")
        return user
    return dep


def add_history(con, rid, status, note, actor, staff_note=None):
    """note: hamı görür (tələbə də). staff_note: yalnız əməkdaşlar (ötürmə səbəbi, köhnə cavab və s.)."""
    con.execute("INSERT INTO history(request_id,status,note,actor,at,staff_note) VALUES (?,?,?,?,?,?)",
                (rid, status, note, actor, now(), staff_note))


def request_row(con, rid):
    r = con.execute("""SELECT r.*, d.name AS department, u.full_name AS student, u.faculty,
                       u.specialty, u.course, u.level, u.study_form, u.pay_form,
                       u.notify_email, u.email AS student_email
                       FROM requests r JOIN departments d ON d.id=r.department_id
                       JOIN users u ON u.id=r.student_id WHERE r.id=?""", (rid,)).fetchone()
    if not r:
        raise HTTPException(404, "Müraciət tapılmadı")
    out = dict(r)
    out["history"] = [dict(h) for h in con.execute(
        "SELECT status, note, actor, at, staff_note FROM history WHERE request_id=? ORDER BY id", (rid,))]
    out["overdue"] = is_overdue(out)
    out["forwards"] = forward_counts(con).get(rid, 0)
    out["due_at"] = due_of(out)        # gözlənilən tamamlanma (şöbə yeni tarix veribsə, o)
    rem = [dict(x) for x in con.execute("SELECT kind, text, new_due, actor, at FROM reminders WHERE request_id=? ORDER BY id",
                                        (rid,))]
    out["reminders"] = rem             # tələbəyə redact() ilə gizlədilir
    out["contact"] = DEPT_CONTACT.get(out["department"])
    if out.get("pending_dept_id"):
        p = con.execute("SELECT name FROM departments WHERE id=?", (out["pending_dept_id"],)).fetchone()
        out["pending_department"] = p["name"] if p else None
    out["files"] = [dict(f) for f in con.execute(
        "SELECT id, name, mime, size, uploader, at FROM files WHERE request_id=? ORDER BY id", (rid,))]
    out["doc_hint"] = llm.doc_hint(out["text"], out.get("category"))
    out["chat"] = chat_info(con, out)
    return out


def forward_counts(con):
    """Hər müraciət neçə dəfə başqa şöbəyə ötürülüb ("ping-pong"). Sistemin ilk yönləndirməsi sayılmır."""
    rows = con.execute("""SELECT request_id, COUNT(*) AS n FROM history
                          WHERE status='Yönləndirildi' AND actor<>'Sistem' GROUP BY request_id""")
    return {r["request_id"]: r["n"] for r in rows}


def due_of(r):
    """Gözlənilən tamamlanma: şöbənin bildirdiyi yeni tarix, yoxdursa yaradılma/yenidən açılma + SLA."""
    if r.get("due_override"):
        return r["due_override"]
    start = dt.datetime.fromisoformat(r.get("sla_from") or r["created_at"])
    return (start + dt.timedelta(days=SLA_DAYS)).isoformat(timespec="minutes")


def is_overdue(r):
    # SLA vaxtı müraciət yaradılanda və ya tələbə onu yenidən açanda başlayır; şöbə yeni tarix verə bilər
    return r["status"] in OPEN_STATUSES and dt.datetime.fromisoformat(due_of(r)) < dt.datetime.now()


def overdue_days(r):
    due = dt.datetime.fromisoformat(due_of(r))
    if due >= dt.datetime.now():
        return 0
    return max(1, (dt.date.today() - due.date()).days)     # təqvim günü: müddət 18-i, bu gün 20-si → 2 gün


CONFIDENTIAL = {"psixoloji_yardim"}
# Böhran halında tələbəyə göstərilən əlaqələr (mənbə: BDU Psixoloji Yardım Sektoru, psixoloji_destek.docx)
CRISIS_CONTACTS = {"emergency": "112", "psy_phone": "+994 70 304 24 48", "psy_email": "pys@bsu.edu.az",
                   "psy_hours": "həftəiçi 08:30–17:00"}   # mətni yalnız tələbənin özü və aidiyyəti şöbə görür
HIDDEN = "🔒 Məxfi müraciət: rəhbərlik və digər şöbələr məzmunu görmür"


_DEPT_IDS = {}


def _dept_id_cached(name):
    if name not in _DEPT_IDS:
        con = db()
        row = con.execute("SELECT id FROM departments WHERE name=?", (name,)).fetchone()
        con.close()
        _DEPT_IDS[name] = row["id"] if row else None
    return _DEPT_IDS[name]


def redact(user, r):
    """Rəhbərlik məxfi müraciətin yalnız statusunu və vaxtlarını görür, məzmununu yox."""
    r["confidential"] = is_conf(r)
    r.pop("notify_email", None)   # tələbənin e-poçtu yalnız bildiriş üçündür, ekranda göstərilmir
    if user["role"] == "student":
        r.pop("reminders", None)      # rəhbərlik xatırlatmaları və gecikmə səbəbləri tələbəyə görünmür
        r.pop("remind_state", None)
        r.pop("views", None)
        r.pop("pending_note", None)
        if "history" in r:            # daxili qeydlər (ötürmə səbəbi və s.) tələbəyə getmir
            r["history"] = [{k: v for k, v in h.items() if k != "staff_note"} for h in r["history"]]
    r.pop("student_email", None)
    # Ödəniş forması yalnız işi üçün lazım olanlara görünür: Maliyyə şöbəsi, admin və tələbənin özü
    if user["role"] == "staff" and user["department_id"] != _dept_id_cached("Maliyyə şöbəsi"):
        r["pay_form"] = None
    if r["confidential"] and user["role"] == "admin":
        r.update(text=HIDDEN, summary="Məxfi müraciət", summary_user=None, files=[], rating_comment=None,
                 answer=None, student="Məxfi", faculty=None,
                 specialty=None, course=None, level=None, study_form=None, pay_form=None)
        if "history" in r:
            r["history"] = [dict(h, note="", staff_note=None, actor=h["actor"] if h["actor"] == "Sistem" else "Əməkdaş")
                            for h in r["history"]]
        r["views"] = []
    return r


def deny_admin_foreign(user, r):
    """Admin başqa şöbənin müraciətində cavab/status əməliyyatı etmir: yalnız xatırlatma və ötürmə."""
    if user["role"] == "admin" and r.get("department") != GENERAL_DEPT:
        raise HTTPException(403, "Bu müraciət başqa şöbəyə aiddir: siz yalnız şöbəyə xatırlada və ya ötürə bilərsiniz.")


def deny_admin_on_confidential(user, r):
    if is_conf(r) and user["role"] == "admin":
        raise HTTPException(403, "Məxfi müraciət: yalnız aidiyyəti məxfi bölmə (psixoloq / etika komissiyası) əməliyyat apara bilər")


def can_see(user, r):
    return user["role"] == "admin" or \
        (user["role"] == "student" and r["student_id"] == user["id"]) or \
        (user["role"] == "staff" and r["department_id"] == user["department_id"])


# ---------------- Modellər ----------------
class Login(BaseModel):
    username: str
    password: str


MAX_TEXT = 3000
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=MAX_TEXT)]


class AnalyzeIn(BaseModel):
    text: Text


class CreateIn(BaseModel):
    """Brauzer yalnız mətni və serverin verdiyi təhlil nömrəsini göndərir.
    Kateqoriya, prioritet, əminlik və xülasə HEÇ VAXT brauzerdən qəbul edilmir: serverdə saxlanan nəticə istifadə olunur."""
    text: Text
    analysis_id: Optional[str] = Field(default=None, max_length=64)
    # Tələbə AI-ın seçdiyi şöbə ilə razı deyilsə, siyahıdan kateqoriya seçə bilər (yalnız mövcud kateqoriyalar)
    category_override: Optional[str] = Field(default=None, max_length=40)


class StatusIn(BaseModel):
    status: str
    note: str = Field(default="", max_length=500)


class AnswerIn(BaseModel):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=MAX_TEXT)]


class ForwardIn(BaseModel):
    department_id: int
    note: str = Field(default="", max_length=500)


class ConsentIn(BaseModel):
    accept: bool


class RegStartIn(BaseModel):
    email: str = Field(min_length=6, max_length=120)


class ResetStartIn(BaseModel):
    email: str = Field(min_length=6, max_length=120)


class ResetIn(BaseModel):
    email: str = Field(min_length=6, max_length=120)
    code: str = Field(pattern=r"^\d{6}$")
    password: str = Field(min_length=8, max_length=128)


class RegVerifyIn(BaseModel):
    email: str = Field(min_length=6, max_length=120)
    code: str = Field(pattern=r"^\d{6}$")
    password: str = Field(min_length=8, max_length=128)


class ReopenIn(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]


# ---------------- API ----------------
# ---------------- Giriş və qeydiyyat ----------------
# BDU-nun SSO sistemi qoşulanda yalnız bu bölmə dəyişəcək: authenticate() SSO-dan istifadəçini alacaq,
# tələbə qeydiyyatı isə söndürüləcək. Müraciətlər, rollar və şöbələr olduğu kimi qalır.
FAILED = {}           # istifadəçi adı → uğursuz cəhdlərin vaxtları (yaddaşda)
MAX_FAILS, FAIL_WINDOW = 5, 600


def authenticate(con, login_name, password):
    key = lms.norm_email(login_name) if "@" in login_name else login_name.strip().lower()
    u = con.execute("SELECT * FROM users WHERE lower(username)=? OR lower(email)=?", (key, key)).fetchone()
    email_key = key.split("|")[0]
    if not u and "@" in email_key:
        rec = lms.find_student(email_key)   # şəxsi və BSU e-poçtu eyni tələbəyə aiddir: hər ikisi ilə giriş olar
        if rec:
            u = con.execute("SELECT * FROM users WHERE lms_id=?", (rec["lms_id"],)).fetchone()
    return u if u and check_pw(password, u["password"]) else None


def new_session(con, user_id):
    token = secrets.token_hex(24)
    con.execute("INSERT INTO sessions(token, user_id, created_at) VALUES (?,?,?)", (token, user_id, now()))
    return token


FAILED_ACC = {}
MAX_FAILS_ACCOUNT = 15       # bir hesaba 10 dəqiqədə bütün IP-lərdən cəmi 15 səhv cəhd


def client_ip(request):
    """Render proxy-si real IP-ni X-Forwarded-For-un SONUNA əlavə edir; əvvəlki hissəni müştəri özü yaza bilər."""
    xff = request.headers.get("x-forwarded-for")
    if xff and os.environ.get("RENDER"):
        return xff.split(",")[-1].strip()
    return request.client.host if request.client else ""


def refresh_from_lms(con, u):
    """Tələbə hər girişdə ad/fakültə/kursu LMS-dən yeniləyir (LMS-də dəyişiklik və ya pozulmuş fayl düzələndə)."""
    if u["role"] != "student" or not u["lms_id"]:
        return
    rec = lms.find_by_id(u["lms_id"])
    if not rec:
        return
    p = lms.profile(rec)
    con.execute("""UPDATE users SET full_name=?, faculty=?, specialty=?, course=?, level=?, study_form=?, study_lang=?,
                   pay_form=? WHERE id=?""", (p["full_name"], p["faculty"], p["specialty"], p["course"], p["level"],
                                             p["study_form"], p["study_lang"], p["pay_form"], u["id"]))


@app.post("/api/login")
def login(body: Login, request: Request):
    # Kilid istifadəçi adı + IP üzrədir: kənar adam səhv parollarla admin hesabını hamı üçün bağlaya bilməsin
    ip = client_ip(request)
    account = lms.norm_email(body.username) if "@" in body.username else body.username.strip().lower()
    key = account + "|" + ip
    t = dt.datetime.now().timestamp()
    recent = [x for x in FAILED.get(key, []) if t - x < FAIL_WINDOW]
    acc_recent = [x for x in FAILED_ACC.get(account, []) if t - x < FAIL_WINDOW]
    # IP başlığını dəyişib kilidi aşmaq olmasın: hesab üzrə ümumi limit də var (bütün IP-lər birlikdə)
    # Hesab üzrə ümumi limit yalnız özü səhv cəhd etmiş IP-ləri bağlayır: kənar adam admini hamı üçün bağlaya bilməz
    if len(recent) >= MAX_FAILS or (len(acc_recent) >= MAX_FAILS_ACCOUNT and recent):
        raise HTTPException(429, "Çox sayda uğursuz cəhd. 10 dəqiqə sonra yenidən yoxlayın.")
    con = db()
    u = authenticate(con, body.username, body.password)
    if not u and "@" in key:
        rec = lms.find_student(key)
        if rec and not con.execute("SELECT 1 FROM users WHERE lms_id=?", (rec["lms_id"],)).fetchone():
            con.close()   # LMS tələbəsidir, amma hesabı yoxdur: bunu səhv cəhd kimi saymırıq
            raise HTTPException(404, "Bu e-poçtla hələ hesab açılmayıb. \"Qeydiyyatdan keçin\" bölməsindən hesab yaradın.")
    if not u:
        con.close()
        FAILED[key] = recent + [t]
        FAILED_ACC[account] = acc_recent + [t]
        raise HTTPException(401, "E-poçt (istifadəçi adı) və ya parol səhvdir")
    FAILED.pop(key, None)
    refresh_from_lms(con, u)
    token = new_session(con, u["id"])
    con.commit()
    con.close()
    return {"token": token}


def _send_brevo(to, subject, body):
    r = requests.post("https://api.brevo.com/v3/smtp/email", timeout=10,
                      headers={"api-key": BREVO_API_KEY, "accept": "application/json"},
                      json={"sender": {"name": MAIL_FROM_NAME, "email": MAIL_FROM}, "to": [{"email": to}],
                            "subject": subject, "textContent": body})
    if r.status_code >= 300:
        raise RuntimeError(f"Brevo {r.status_code}: {r.text[:200]}")


def _send_resend(to, subject, body):
    r = requests.post("https://api.resend.com/emails", timeout=10,
                      headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
                      json={"from": f"{MAIL_FROM_NAME} <{MAIL_FROM}>", "to": [to], "subject": subject, "text": body})
    if r.status_code >= 300:
        raise RuntimeError(f"Resend {r.status_code}: {r.text[:200]}")


def _send_smtp(to, subject, body):
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, SMTP_FROM, to
    msg.set_content(body)
    if SMTP_SECURITY == "ssl":
        smtp = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=10, context=ssl.create_default_context())
    else:
        smtp = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10)
        if SMTP_SECURITY == "starttls":
            smtp.starttls(context=ssl.create_default_context())
    with smtp:
        if SMTP_USER:
            smtp.login(SMTP_USER, SMTP_PASSWORD)
        smtp.send_message(msg)


MAIL_ALLOWLIST = {x.strip().lower() for x in os.environ.get("MAIL_ALLOWLIST", "").split(",") if x.strip()}


def _base_addr(addr):
    local, _, dom = addr.strip().lower().partition("@")
    return local.split("+")[0] + "@" + dom


def mail_allowed(to):
    """Demo rejimi: yalnız komandanın ünvanları (MAIL_ALLOWLIST, DEMO_STUDENT_EMAIL, DEPT_MAIL_BASE və onların +variantları)."""
    allowed = set(MAIL_ALLOWLIST)
    for env in ("DEMO_STUDENT_EMAIL", "DEPT_MAIL_BASE"):
        allowed.update(x.strip().lower() for x in os.environ.get(env, "").split(",") if x.strip())
    return _base_addr(to) in {_base_addr(x) for x in allowed}


def send_email(to, subject, body):
    """Məktub göndərir: Brevo API → Resend API → SMTP. Heç biri qurulmayıbsa, konsola yazır (demo). Uğurludursa True."""
    if not to:
        return False
    if to.split("@")[-1].lower() == DEMO_MAIL_DOMAIN:
        print(f"[POÇT] {to}: demo ünvanıdır, göndərilmir", flush=True)
        return False
    if lms.LMS_MODE == "mock" and not mail_allowed(to):
        # Mock tələbələrin uydurma ünvanları təsadüfən real adama aid ola bilər: demo rejimində yalnız icazəli ünvanlar
        print(f"[POÇT] {to}: MAIL_ALLOWLIST-də yoxdur, göndərilmir (demo rejimi)", flush=True)
        LAST_MAIL_ERROR[to.lower()] = "bu ünvan MAIL_ALLOWLIST / DEMO_STUDENT_EMAIL siyahısında yoxdur"
        return False
    senders = []
    if BREVO_API_KEY and MAIL_FROM:
        senders.append(("Brevo", _send_brevo))
    if RESEND_API_KEY and MAIL_FROM:
        senders.append(("Resend", _send_resend))
    if SMTP_HOST:
        senders.append(("SMTP", _send_smtp))
    if not senders:
        print(f"[POÇT DEMO] {to}: {subject}\n{body}", flush=True)
        LAST_MAIL_ERROR[to.lower()] = "poçt xidməti qurulmayıb (.env: BREVO_API_KEY və MAIL_FROM)"
        return False
    errors = []
    for name, fn in senders:
        try:
            fn(to, subject, body)
            print(f"[POÇT] {name}: {to} <- {subject}", flush=True)
            LAST_MAIL_ERROR.pop(to.lower(), None)
            return True
        except Exception as e:  # tələbəyə ətraflı xəta göstərmirik, növbəti üsulu yoxlayırıq
            print(f"[POÇT XƏTA] {name} {to}: {e}", flush=True)
            errors.append(mail_hint(name, str(e)))
    LAST_MAIL_ERROR[to.lower()] = "; ".join(errors)
    return False


LAST_MAIL_ERROR = {}     # ünvan → son göndərmə xətasının qısa izahı (yalnız demo rejimində ekranda göstərilir)


def mail_hint(name, err):
    """Brevo/SMTP xətasını başa düşülən məsləhətə çevirir."""
    e = err.lower()
    if "unrecognised ip" in e or "unrecognized ip" in e or "authorised ips" in e or "authorized ips" in e:
        return (f"{name}: kompüterinizin IP ünvanı tanınmır. Brevo → Security → Authorised IPs bölməsində IP-ni "
                "təsdiqləyin və ya bu yoxlamanı söndürün")
    if "sender" in e and ("not valid" in e or "not verified" in e or "invalid" in e or "validated" in e):
        return f"{name}: göndərən ünvan (MAIL_FROM) Brevo-da təsdiqlənməyib: Senders bölməsində təsdiqləyin"
    if "401" in e or "unauthorized" in e or "key not found" in e or "invalid api key" in e:
        return f"{name}: API açarı səhvdir (BREVO_API_KEY). Yeni açar yaradın: SMTP & API → API Keys"
    if "username and password not accepted" in e or "535" in e:
        return f"{name}: Gmail adi parolu qəbul etmir, 16 simvollu App password lazımdır"
    if "timed out" in e or "connection" in e:
        return f"{name}: serverə qoşulmaq alınmadı (internet və ya port bağlıdır)"
    return f"{name}: {err[:160]}"


def notify_student(r, status, extra=""):
    """Status dəyişəndə tələbənin şəxsi e-poçtuna qısa bildiriş (fon axınında: cavabı ləngitmir)."""
    if not (NOTIFY_STATUS and MAIL_ENABLED):
        return
    to = r.get("notify_email") or r.get("student_email")
    if not to or is_conf(r) and status != "Cavablandı":
        return
    if is_conf(r):
        extra = "Cavabı yalnız sistemə daxil olaraq görə bilərsiniz (məxfi müraciət)."
    name = (r.get("student") or "").split(" ")[0]
    lang = r.get("lang") or "az"
    st = {"en": {"Yönləndirildi": "Routed", "İcrada": "In progress", "Cavablandı": "Answered", "Bağlandı": "Closed"},
          "ru": {"Yönləndirildi": "Направлено", "İcrada": "В работе", "Cavablandı": "Отвечено", "Bağlandı": "Закрыто"}}
    if lang == "en":
        body = (f"Hello, {name}!\n\nYour request №{r['id']} ({r.get('department')}) has a new status: "
                f"{st['en'].get(status, status)}.\n" + (f"\n{extra}\n" if extra else "")
                + "\nDetails: Lumen → My requests.\n\nThis is an automatic message.")
    elif lang == "ru":
        body = (f"Здравствуйте, {name}!\n\nВаше обращение №{r['id']} ({r.get('department')}) на новом этапе: "
                f"{st['ru'].get(status, status)}.\n" + (f"\n{extra}\n" if extra else "")
                + "\nПодробнее: Lumen → Мои обращения.\n\nЭто автоматическое письмо.")
    else:
        body = (f"Salam, {name or 'tələbə'}!\n\n"
                f"Müraciətiniz №{r['id']} ({r.get('department')}) yeni mərhələdədir: {status}.\n"
                + (f"\n{extra}\n" if extra else "")
                + "\nƏtraflı: Lumen → Müraciətlərim.\n\nBu məktub avtomatik göndərilib.")
    import threading
    threading.Thread(target=send_email, args=(to, f"Lumen: müraciət №{r['id']} — {status}", body), daemon=True).start()


def _code_hash(salt, code):
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


SENT = {}   # e-poçt → kod sorğularının vaxtları (yaddaşda)
EMAIL_RX = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@app.get("/api/register-info")
def register_info():
    return {"mode": lms.LMS_MODE, "domain": lms.BSU_DOMAIN if lms.LMS_MODE == "production" else "",
            "code_ttl_min": CODE_TTL_MIN, "resend_sec": CODE_RESEND_SEC, "mail": MAIL_ENABLED,
            "demo_hint": show_demo_accounts(),
            "demo_domain": DEMO_MAIL_DOMAIN if show_demo_accounts() else None,
            "demo_password": DEFAULT_DEMO_PW if show_demo_accounts() else None}


@app.post("/api/register/start")
def register_start(body: RegStartIn):
    """1-ci addım: e-poçt LMS-də yoxlanır və ora 6 rəqəmli kod göndərilir. Yalnız TƏLƏBƏ qeydiyyatı."""
    email = lms.norm_email(body.email)
    if not EMAIL_RX.fullmatch(email):
        raise HTTPException(400, "E-poçt ünvanı düzgün deyil.")
    if not lms.allowed_email(email):
        raise HTTPException(400, f"Qeydiyyat yalnız universitet e-poçtu ilə mümkündür (@{lms.BSU_DOMAIN}).")
    t = dt.datetime.now().timestamp()
    recent = [x for x in SENT.get(email, []) if t - x < 3600]
    if recent and t - recent[-1] < CODE_RESEND_SEC:
        raise HTTPException(429, f"Kodu təkrar göndərmək üçün {int(CODE_RESEND_SEC - (t - recent[-1])) + 1} saniyə gözləyin.")
    if len(recent) >= CODE_PER_HOUR:
        raise HTTPException(429, "Çox sayda kod sorğusu. Bir saat sonra yenidən yoxlayın.")
    SENT[email] = recent + [t]
    rec = lms.find_student(email)
    if not rec:
        raise HTTPException(404, "Bu e-poçt BDU tələbə bazasında tapılmadı. LMS-dəki e-poçtunuzu yazın.")
    con = db()
    # bir tələbə = bir hesab (şəxsi və BSU e-poçtu eyni tələbəyə aiddir)
    if con.execute("SELECT 1 FROM users WHERE lower(email)=? OR lower(username)=? OR lms_id=?",
                   (email, email, rec["lms_id"])).fetchone():
        con.close()
        raise HTTPException(409, "Bu e-poçtla artıq hesab var. Daxil olun.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    salt = secrets.token_hex(8)
    expires = (dt.datetime.now() + dt.timedelta(minutes=CODE_TTL_MIN)).isoformat(timespec="seconds")
    con.execute("INSERT OR REPLACE INTO email_codes(email,salt,code_hash,expires_at,tries,created_at) VALUES (?,?,?,?,0,?)",
                (email, salt, _code_hash(salt, code), expires, now()))
    con.commit()
    con.close()
    sent = send_email(email, "Lumen: təsdiq kodunuz",
                      f"Salam,\n\nLumen-də qeydiyyat üçün təsdiq kodunuz: {code}\n\n"
                      f"Kod {CODE_TTL_MIN} dəqiqə etibarlıdır. Bunu siz istəməmisinizsə, məktubu nəzərə almayın.\n")
    out = {"ok": True, "message": f"E-poçtunuza 6 rəqəmli kod göndərildi (spam qovluğuna da baxın). "
                                  f"Kod {CODE_TTL_MIN} dəqiqə etibarlıdır."}
    if not sent and lms.LMS_MODE == "mock" and SHOW_DEMO_CODES:
        out["demo_code"] = code   # poçt qurulmayıb: yalnız lokal demo rejimində ekranda göstərilir
        out["message"] = ("Demo rejimi: məktub göndərilə bilmədi, kod aşağıda göstərilir." if MAIL_ENABLED
                          else "Demo rejimi: poçt xidməti qurulmayıb, kod aşağıda göstərilir.")
        if LAST_MAIL_ERROR.get(email.lower()):
            out["mail_reason"] = LAST_MAIL_ERROR[email.lower()]   # demo: səbəb görünür ki, düzəltmək asan olsun
    if not sent and not out.get("demo_code"):
        raise HTTPException(503, "Məktub hazırda göndərilə bilmədi. Bir neçə dəqiqə sonra yenidən yoxlayın.")
    return out


def _rate_limit(key):
    t = dt.datetime.now().timestamp()
    recent = [x for x in SENT.get(key, []) if t - x < 3600]
    if recent and t - recent[-1] < CODE_RESEND_SEC:
        raise HTTPException(429, f"Kodu təkrar göndərmək üçün {int(CODE_RESEND_SEC - (t - recent[-1])) + 1} saniyə gözləyin.")
    if len(recent) >= CODE_PER_HOUR:
        raise HTTPException(429, "Çox sayda kod sorğusu. Bir saat sonra yenidən yoxlayın.")
    SENT[key] = recent + [t]


def _check_code(con, key, code):
    """Kod düzgündürsə True. Səhv cəhdləri sayır, vaxtı bitmiş kodu silir."""
    row = con.execute("SELECT * FROM email_codes WHERE email=?", (key,)).fetchone()
    if not row or row["expires_at"] < now() or row["tries"] >= CODE_MAX_TRIES:
        if row:
            con.execute("DELETE FROM email_codes WHERE email=?", (key,))
            con.commit()
        return False
    if not secrets.compare_digest(_code_hash(row["salt"], code), row["code_hash"]):
        con.execute("UPDATE email_codes SET tries=tries+1 WHERE email=?", (key,))
        con.commit()
        return False
    con.execute("DELETE FROM email_codes WHERE email=?", (key,))
    return True


def _student_by_any_email(con, email):
    u = con.execute("SELECT id, email FROM users WHERE lower(email)=? AND role='student'", (email,)).fetchone()
    if not u:
        rec = lms.find_student(email)
        if rec:
            u = con.execute("SELECT id, email FROM users WHERE lms_id=? AND role='student'", (rec["lms_id"],)).fetchone()
    return u


@app.post("/api/password/start")
def password_start(body: ResetStartIn):
    """Parolu unutmuşam: tələbənin e-poçtuna kod göndərilir. Cavab hesabın olub-olmamasından asılı deyil."""
    email = lms.norm_email(body.email)
    if not EMAIL_RX.fullmatch(email):
        raise HTTPException(400, "E-poçt ünvanı düzgün deyil.")
    _rate_limit("reset:" + email)
    out = {"ok": True, "message": "Bu e-poçtla hesab varsa, ora parolu yeniləmək üçün 6 rəqəmli kod göndərildi."}
    if not MAIL_ENABLED:
        # Hesabın olub-olmadığını bildirmədən: poçt yoxdursa, heç kimə kod yaradılmır
        return {"ok": False, "message": "Parol bərpası hazırda poçtla mümkün deyil. Sənədlər və Müraciətlərlə iş "
                                        "şöbəsinə müraciət edin."}
    con = db()
    u = _student_by_any_email(con, email)
    if u:
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(8)
        expires = (dt.datetime.now() + dt.timedelta(minutes=CODE_TTL_MIN)).isoformat(timespec="seconds")
        con.execute("INSERT OR REPLACE INTO email_codes(email,salt,code_hash,expires_at,tries,created_at) VALUES (?,?,?,?,0,?)",
                    ("reset:" + email, salt, _code_hash(salt, code), expires, now()))
        con.commit()
        # Kod HEÇ VAXT API cavabında qaytarılmır: yalnız məktubla gedir
        if not send_email(email, "Lumen: parolun yenilənməsi",
                          f"Salam,\n\nParolunuzu yeniləmək üçün kod: {code}\n\nKod {CODE_TTL_MIN} dəqiqə etibarlıdır. "
                          "Bunu siz istəməmisinizsə, məktubu nəzərə almayın: parolunuz dəyişməyəcək.\n"):
            print(f"[PAROL BƏRPASI] {email}: məktub göndərilmədi", flush=True)
    con.close()
    return out


@app.post("/api/password/reset")
def password_reset(body: ResetIn):
    email = lms.norm_email(body.email)
    pw = body.password
    if len(pw) < 8 or not re.search(r"\d", pw) or not re.search(r"[^\d\W_]", pw):
        raise HTTPException(400, "Parol ən azı 8 simvol olmalı, içində hərf və rəqəm olmalıdır.")
    con = db()
    u = _student_by_any_email(con, email)
    if not u or not _check_code(con, "reset:" + email, body.code):
        con.close()
        raise HTTPException(400, "Kod yanlışdır və ya vaxtı bitib. Yeni kod istəyin.")
    con.execute("UPDATE users SET password=? WHERE id=?", (hash_pw(pw), u["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))   # köhnə girişlər bağlanır
    for k in [k for k in FAILED if k.split("|")[0] == email]:
        FAILED.pop(k, None)
    token = new_session(con, u["id"])
    con.commit()
    con.close()
    return {"token": token}


@app.post("/api/register/verify")
def register_verify(body: RegVerifyIn):
    """2-ci addım: kod düzgündürsə, hesab LMS məlumatları ilə yaradılır. Tələbə heç nə doldurmur."""
    email = lms.norm_email(body.email)
    pw = body.password
    if len(pw) < 8 or not re.search(r"\d", pw) or not re.search(r"[^\d\W_]", pw):
        raise HTTPException(400, "Parol ən azı 8 simvol olmalı, içində hərf və rəqəm olmalıdır.")
    rec = lms.find_student(email)
    bad = HTTPException(400, "Kod yanlışdır və ya vaxtı bitib. Yeni kod istəyin.")
    con = db()
    row = con.execute("SELECT * FROM email_codes WHERE email=?", (email,)).fetchone()
    if not rec or not row or row["expires_at"] < now() or row["tries"] >= CODE_MAX_TRIES:
        if row:
            con.execute("DELETE FROM email_codes WHERE email=?", (email,))
            con.commit()
        con.close()
        raise bad
    if not secrets.compare_digest(_code_hash(row["salt"], body.code), row["code_hash"]):
        con.execute("UPDATE email_codes SET tries=tries+1 WHERE email=?", (email,))
        con.commit()
        con.close()
        raise bad
    p = lms.profile(rec)
    try:
        cur = con.execute("""INSERT INTO users(username,password,full_name,role,department_id,faculty,email,course,
                             created_at,lms_id,specialty,level,study_form,study_lang,pay_form,notify_email)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (email, hash_pw(pw), p["full_name"], "student", None, p["faculty"], email, p["course"],
                           now(), p["lms_id"], p["specialty"], p["level"], p["study_form"], p["study_lang"],
                           p["pay_form"], p["notify_email"]))
    except sqlite3.IntegrityError:
        con.close()
        raise HTTPException(409, "Bu e-poçtla artıq hesab var. Daxil olun.")
    con.execute("DELETE FROM email_codes WHERE email=?", (email,))
    token = new_session(con, cur.lastrowid)
    con.commit()
    con.close()
    return {"token": token, "full_name": p["full_name"]}


@app.post("/api/logout")
def logout(authorization: str = Header(None)):
    token = (authorization or "").replace("Bearer ", "")
    con = db()
    con.execute("DELETE FROM sessions WHERE token=?", (token,))
    con.commit()
    con.close()
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    con = db()
    dname = None
    if user["department_id"]:
        dname = con.execute("SELECT name FROM departments WHERE id=?", (user["department_id"],)).fetchone()["name"]
    con.close()
    return {"id": user["id"], "full_name": user["full_name"], "role": user["role"],
            "department": dname, "faculty": user["faculty"], "course": user.get("course"), "email": user.get("email"),
            "specialty": user.get("specialty"), "level": user.get("level"), "study_form": user.get("study_form"),
            "pay_form": user.get("pay_form"), "from_lms": bool(user.get("lms_id"))}


@app.get("/api/departments")
def departments(user=Depends(current_user)):
    con = db()
    rows = [dict(r) for r in con.execute("SELECT id, name, description FROM departments ORDER BY id")]
    if user["role"] == "admin":
        for r in rows:
            r["email"] = dept_email(con, r["name"])
    con.close()
    return rows


@app.post("/api/requests/analyze")
def analyze(body: AnalyzeIn, user=Depends(need("student")), x_lang: str = Header("az")):
    """Müraciəti AI ilə təhlil edir, amma HƏLƏ saxlamır: tələbə əvvəlcə təsdiq etməlidir."""
    text = body.text.strip()
    if len(text) < 5:
        raise HTTPException(400, "Müraciət çox qısadır")
    if llm.is_offtopic(text):
        # Universitetlə əlaqəsiz mətn: təhlil edilmir, müraciət yaradıla bilmir (analysis_id verilmir)
        return {"offtopic": True, "message": OFFTOPIC[llm.norm_lang(x_lang)]}
    rate_limit(f"analyze:{user['id']}", ANALYZE_PER_MIN)
    res = llm.analyze(text, llm.norm_lang(x_lang), use_ai=ai_allowed(user["id"]))
    con = db()
    if llm.is_ethics(text) and res["category"] not in CONFIDENTIAL:
        res.update(department=ETHICS_DEPT, priority="yüksək", confidential=True, ethics=True)
    elif res["confidence"] < MIN_CONFIDENCE and res["category"] not in CONFIDENTIAL:
        res["department"] = GENERAL_DEPT
    else:
        res["department"] = route_dept(res["category"], user.get("faculty"))
    con.close()
    res["emergency"] = llm.emergency(text)
    res["contact"] = DEPT_CONTACT.get(res["department"])
    res["category_label"] = llm.CATEGORY_NAMES.get(res["category"], res["category"])
    res["also"] = other_topics(res, text)
    if res.get("crisis"):
        res["crisis_contacts"] = CRISIS_CONTACTS
    res["analysis_id"] = remember_analysis(user["id"], text, res)
    return res


# ---------- Təhlil nəticəsi serverdə saxlanır (brauzer onu dəyişə bilməsin) ----------
ANALYSES = {}            # analysis_id → {user, text, res, exp}
AI_CALLS = {}            # istifadəçi → son AI sorğularının vaxtları
AI_LIMIT, AI_WINDOW = int(os.environ.get("AI_LIMIT", "15")), 600    # 10 dəqiqədə ən çox 15 AI təhlili/sualı


RATE = {}


def rate_limit(key, limit, window=60):
    """Sadə sorğu limiti (yaddaşda): həddi keçəndə 429."""
    t = dt.datetime.now().timestamp()
    calls = [x for x in RATE.get(key, []) if t - x < window]
    if len(calls) >= limit:
        raise HTTPException(429, "Çox tez-tez sorğu göndərirsiniz. Bir dəqiqə gözləyib yenidən cəhd edin.")
    RATE[key] = calls + [t]


ANALYZE_PER_MIN = int(os.environ.get("ANALYZE_PER_MIN", "5"))
ASK_PER_MIN = int(os.environ.get("ASK_PER_MIN", "10"))


def ai_allowed(uid):
    """Gemini limiti tez bitməsin: həddi keçəndə AI yox, qaydalar işləyir (sistem dayanmır)."""
    t = dt.datetime.now().timestamp()
    calls = [x for x in AI_CALLS.get(uid, []) if t - x < AI_WINDOW]
    ok = len(calls) < AI_LIMIT
    if ok:
        calls.append(t)
    AI_CALLS[uid] = calls
    return ok
ANALYSIS_TTL = 30 * 60   # saniyə


def remember_analysis(uid, text, res):
    t = dt.datetime.now().timestamp()
    for k in [k for k, v in ANALYSES.items() if v["exp"] < t]:
        ANALYSES.pop(k, None)
    aid = secrets.token_urlsafe(16)
    ANALYSES[aid] = {"user": uid, "text": text.strip(), "exp": t + ANALYSIS_TTL,
                     "res": {k: res.get(k) for k in ("category", "priority", "confidence", "summary", "engine",
                                                     "parts", "doc_hint", "injection", "summary_user", "summary_staff")}}
    return aid


def trusted_analysis(uid, aid, text):
    """Serverdə saxlanan nəticə; tapılmasa (vaxtı keçib, server yenidən başlayıb, mətn dəyişib) — server özü yenidən təhlil edir."""
    v = ANALYSES.pop(aid, None) if aid else None
    if v and v["user"] == uid and v["text"] == text.strip() and v["exp"] >= dt.datetime.now().timestamp():
        return v["res"]
    return llm.analyze(text, use_ai=False)      # ehtiyat: qaydalarla (əlavə AI çağırışı yox)


def other_topics(res, text):
    """Bir mətndə başqa şöbəyə aid ikinci məsələ varmı? Hər hissə ayrıca təsnif olunur."""
    pieces = res.get("parts") or []
    if len(pieces) < 2:
        pieces = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\s+(?:həm də|hem de|üstəlik|ustelik)\s+", text) if len(p.strip()) >= 12]
    main_dept = ROUTING.get(res["category"], GENERAL_DEPT)
    out, seen = [], {main_dept}
    for p in pieces[:4]:
        k = llm.keyword_analyze(p)
        dept = ROUTING.get(k["category"], GENERAL_DEPT)
        if k["category"] in ("diger",) or k["confidence"] < 0.7 or dept in seen or k["category"] in CONFIDENTIAL:
            continue
        seen.add(dept)
        out.append({"text": p, "category": k["category"], "label": llm.CATEGORY_NAMES.get(k["category"]), "department": dept})
    return out


@app.post("/api/requests")
def create(body: CreateIn, user=Depends(need("student")), x_lang: str = Header("az")):
    text = body.text.strip()
    lang = llm.norm_lang(x_lang)
    con0 = db()
    dup = con0.execute("SELECT id FROM requests WHERE student_id=? AND text=? AND created_at>=? ORDER BY id DESC LIMIT 1",
                       (user["id"], text, (dt.datetime.now() - dt.timedelta(minutes=10)).isoformat(timespec="seconds"))).fetchone()
    if dup:      # eyni mətn 10 dəqiqə ərzində ikinci dəfə: yeni müraciət yaratmırıq
        out = request_row(con0, dup["id"])
        con0.close()
        return redact(user, dict(out, duplicate=True))
    con0.close()
    res = trusted_analysis(user["id"], body.analysis_id, text)
    ai_category = res["category"] if res.get("category") in llm.CATEGORIES else "diger"
    category = ai_category
    override = body.category_override if body.category_override in llm.CATEGORIES else None
    if override and override != ai_category and ai_category not in CONFIDENTIAL:
        category = override
        res = dict(res, confidence=1.0)      # tələbə özü seçdi: ümumi qəbula yox, birbaşa seçdiyi şöbəyə
    priority = "yüksək" if llm.is_safety(text) else res.get("priority") or llm.rule_priority(text)
    confidence = float(res.get("confidence") or 0)
    # Şöbə "Tələbə ..." görür, tələbə öz ekranında "Siz ..." (eyni AI cavabının iki sahəsi, əlavə çağırış yox)
    summary = (res.get("summary_staff") or res.get("summary") or text[:160]).strip()
    student_summary = (res.get("summary_user") or res.get("summary") or "").strip()
    if res.get("parts") and len(res["parts"]) > 1:
        summary += "\nBəndlər: " + " ".join(f"{i}) {p}" for i, p in enumerate(res["parts"], 1))
    if res.get("doc_hint"):
        summary += "\nLazım ola biləcək sənəd: " + res["doc_hint"]
    if res.get("injection"):
        summary += "\nQeyd: mətndə AI-ya göstəriş vermə cəhdi aşkarlandı, qərar qaydalarla verildi."
    con = db()
    if category in CONFIDENTIAL:
        did = con.execute("SELECT department_id FROM routing WHERE category=?", (category,)).fetchone()[0]
        note = "Məxfi müraciət birbaşa psixoloji yardım sektoruna göndərildi"
    elif llm.is_ethics(text):
        did = dept_id(con, ETHICS_DEPT)
        priority = "yüksək"
        note = "Əməkdaşla bağlı ciddi şikayət: məxfi qaydada Etika komissiyasına göndərildi (dekanlıq görmür)"
    elif confidence < MIN_CONFIDENCE:
        did = dept_id(con, GENERAL_DEPT)
        note = f"AI əmin deyil ({confidence:.0%}), ümumi qəbula göndərildi"
    else:
        dname = route_dept(category, user.get("faculty"))
        did = dept_id(con, dname)
        note = f"AI tərəfindən avtomatik yönləndirildi (əminlik {confidence:.0%})" + (
            "; tələbənin öz fakültəsinin dekanlığına" if dname.endswith("(dekanlıq)") else "")
        if category != ai_category:
            note = (f"Tələbə şöbəni özü seçdi: {llm.CATEGORY_NAMES.get(category)} "
                    f"(AI təklifi: {llm.CATEGORY_NAMES.get(ai_category)})")
    t = now()
    cur = con.execute(
        "INSERT INTO requests(student_id,text,summary,category,priority,confidence,department_id,status,engine,"
        "created_at,updated_at,lang,summary_user,ai_category) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (user["id"], text, summary[:600], category, priority, confidence, did,
         "Yönləndirildi", (res.get("engine") or "")[:80], t, t, lang, student_summary[:400], ai_category))
    rid = cur.lastrowid
    add_history(con, rid, "Qəbul edildi", "Tələbə müraciəti təsdiqlədi", user["full_name"])
    add_history(con, rid, "Yönləndirildi", note, "Sistem")
    con.commit()
    out = request_row(con, rid)
    con.close()
    notify_student(dict(out), "Yönləndirildi", f"Cavabdeh şöbə: {out['department']}.")
    if out["priority"] == "yüksək":
        notify_dept(out["department"], f"Lumen: yeni yüksək prioritetli müraciət №{rid}",
                    f"Şöbənizə yüksək prioritetli müraciət №{rid} daxil olub.{dept_topic(out)}")
    return redact(user, out)


@app.get("/api/requests")
def list_requests(user=Depends(current_user), status: Optional[str] = None):
    con = db()
    q = """SELECT r.*, d.name AS department, u.full_name AS student FROM requests r
           JOIN departments d ON d.id=r.department_id JOIN users u ON u.id=r.student_id"""
    args, where = [], []
    if user["role"] == "student":
        where.append("r.student_id=?"); args.append(user["id"])
    elif user["role"] == "staff":
        where.append("r.department_id=?"); args.append(user["department_id"])
    if status:
        where.append("r.status=?"); args.append(status)
    if where:
        q += " WHERE " + " AND ".join(where)
    q += " ORDER BY CASE r.priority WHEN 'yüksək' THEN 0 WHEN 'orta' THEN 1 ELSE 2 END, r.created_at DESC"
    rows = []
    rem = {}
    if user["role"] != "student":
        for x in con.execute("SELECT request_id, kind, text, new_due, at FROM reminders ORDER BY id"):
            rem.setdefault(x["request_id"], []).append(dict(x))
    last_msg = {x["request_id"]: x for x in con.execute(
        """SELECT request_id, MAX(id) AS last_id, SUM(sender='student') AS from_student, SUM(sender='staff') AS from_staff
           FROM chat GROUP BY request_id""")}
    for r in con.execute(q, args):
        d = dict(r)
        if user["role"] != "student" and d.get("text"):
            # Tam mətn yalnız müraciət açılanda verilir (və "Kim baxıb"-a yazılır); siyahıda qısa hissə
            d["text"] = d["text"][:60] + ("…" if len(d["text"]) > 60 else "")
        d["chat_unread"] = chat_unread(con, d, user, last_msg.get(d["id"]))
        d["overdue"] = is_overdue(d)
        d["due_at"] = due_of(d)
        d["remind_state"] = remind_state(d, rem.get(d["id"], []))
        rows.append(redact(user, d))
    con.close()
    # Sıra: əvvəl xatırlatma gələnlər və gecikənlər, sonra açıqlar (prioritetə görə), axırda cavablanan və bağlananlar
    pr = {"yüksək": 0, "orta": 1, "aşağı": 2}
    if user["role"] != "student":
        rows.sort(key=lambda d: (0 if d.get("chat_unread") else 1 if (d.get("remind_state") or {}).get("open") else 2 if d["overdue"]
                                 else 3 if d["status"] in OPEN_STATUSES else 4, pr.get(d["priority"], 3)))
    return rows


def remind_state(r, rems):
    """Xatırlatmanın vəziyyəti: açıq (cavab/səbəb gözlənilir), say, son vaxt, səbəb."""
    reminds = [x for x in rems if x["kind"] == "remind"]
    if not reminds:
        return None
    last = reminds[-1]
    reply = [x for x in rems if x["kind"] == "delay" and x["at"] >= last["at"]]
    answered = bool(r.get("answered_at")) and r["answered_at"] >= last["at"]
    return {"count": len(reminds), "last_at": last["at"], "text": last["text"],
            "open": not reply and not answered and r["status"] in OPEN_STATUSES,
            "reason": reply[-1]["text"] if reply else None, "new_due": reply[-1]["new_due"] if reply else None,
            "answered": answered}


@app.get("/api/requests/{rid}")
def get_request(rid: int, user=Depends(current_user)):
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        con.close()
        raise HTTPException(403, "Bu müraciətə baxmaq icazəniz yoxdur")
    if user["role"] != "student":
        # Kim baxıb: əməkdaş/admin hər açılışda qeydə alınır (eyni şəxs 10 dəqiqədə bir dəfə)
        last = con.execute("SELECT at FROM request_views WHERE request_id=? AND user_id=? ORDER BY id DESC LIMIT 1",
                           (rid, user["id"])).fetchone()
        if not last or (dt.datetime.now() - dt.datetime.fromisoformat(last["at"])).total_seconds() > 600:
            con.execute("INSERT INTO request_views(request_id,user_id,at) VALUES (?,?,?)", (rid, user["id"], now()))
            con.commit()
        r["views"] = [dict(v) for v in con.execute(
            """SELECT u.full_name AS who, u.role, d.name AS department, v.at FROM request_views v JOIN users u ON u.id=v.user_id
               LEFT JOIN departments d ON d.id=u.department_id WHERE v.request_id=? ORDER BY v.id DESC LIMIT 20""", (rid,))]
    con.close()
    return redact(user, r)


@app.post("/api/requests/{rid}/status")
def set_status(rid: int, body: StatusIn, user=Depends(need("staff", "admin"))):
    if body.status not in STATUSES:
        raise HTTPException(400, "Naməlum status")
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciət sizin şöbəyə aid deyil")
    deny_admin_on_confidential(user, r)
    deny_admin_foreign(user, r)
    if r["status"] == "Bağlandı":
        con.close()
        raise HTTPException(400, "Bağlanmış müraciətin statusu dəyişmir. Tələbə onu \"Problem həll olunmadı\" ilə yenidən aça bilər.")
    if body.status in ("Qəbul edildi", "Yönləndirildi"):
        con.close()
        raise HTTPException(400, "Bu status əl ilə qoyulmur: \"Yönləndirildi\" üçün \"Ötür\" düyməsindən istifadə edin.")
    if body.status == "Cavablandı" and not r.get("answer"):
        con.close()
        raise HTTPException(400, "Cavablandı statusu üçün əvvəlcə cavab yazın.")
    if body.status == "Bağlandı" and not r.get("answer") and not body.note.strip():
        con.close()
        raise HTTPException(400, "Bağlamazdan əvvəl tələbəyə cavab yazın.")
    con.execute("UPDATE requests SET status=?, updated_at=? WHERE id=?", (body.status, now(), rid))
    add_history(con, rid, body.status, body.note, user["full_name"])
    con.commit()
    out = request_row(con, rid)
    con.close()
    if body.status != r["status"]:
        notify_student(dict(out), body.status)
    return redact(user, out)


@app.post("/api/requests/{rid}/answer")
def answer(rid: int, body: AnswerIn, user=Depends(need("staff", "admin"))):
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciət sizin şöbəyə aid deyil")
    deny_admin_on_confidential(user, r)
    deny_admin_foreign(user, r)
    if r["status"] == "Bağlandı":
        con.close()
        raise HTTPException(400, "Bağlanmış müraciətə cavab yazılmır. Tələbə onu \"Problem həll olunmadı\" ilə yenidən aça bilər.")
    t = now()
    con.execute("UPDATE requests SET status='Cavablandı', answer=?, answered_at=?, updated_at=? WHERE id=?",
                (body.answer.strip(), t, t, rid))
    # Cavab yenilənirsə köhnəsi itmir: daxili qeyd kimi tarixçədə qalır
    add_history(con, rid, "Cavablandı", "Cavab yeniləndi" if r.get("answer") else "Cavab göndərildi", user["full_name"],
                staff_note=("Əvvəlki cavab: " + r["answer"][:1500]) if r.get("answer") else None)
    con.commit()
    out = request_row(con, rid)
    con.close()
    notify_student(dict(out), "Cavablandı", "Cavab: " + body.answer.strip()[:1500])
    return redact(user, out)


@app.post("/api/requests/{rid}/forward")
def forward(rid: int, body: ForwardIn, user=Depends(need("staff", "admin"))):
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciət sizin şöbəyə aid deyil")
    deny_admin_on_confidential(user, r)
    if len(body.note.strip()) < 3:
        con.close()
        raise HTTPException(400, "Ötürmənin qısa səbəbini yazın (məs. \"təqaüd məsələsi Maliyyəyə aiddir\").")
    target = con.execute("SELECT name FROM departments WHERE id=?", (body.department_id,)).fetchone()
    if not target:
        con.close()
        raise HTTPException(400, "Şöbə tapılmadı")
    if target["name"] == r["department"]:
        con.close()
        raise HTTPException(400, "Müraciət artıq bu şöbədədir.")
    secret = is_conf(r)
    if secret and target["name"] != PSY_DEPT:
        # Məxfi mətn yalnız tələbənin açıq razılığı ilə başqa şöbəyə gedir: psixoloq təklif edir, tələbə təsdiqləyir
        con.execute("UPDATE requests SET pending_dept_id=?, pending_note=?, updated_at=? WHERE id=?",
                    (body.department_id, body.note.strip(), now(), rid))
        add_history(con, rid, r["status"], f"Psixoloq müraciəti \"{target['name']}\" şöbəsinə ötürməyi təklif edir. "
                                           "Tələbənin razılığı gözlənilir.", user["full_name"])
        con.commit()
        out = request_row(con, rid)
        con.close()
        return redact(user, dict(out, consent_required=True))
    new_cat = category_for_dept(target["name"], r["category"])
    con.execute("UPDATE requests SET department_id=?, category=?, status='Yönləndirildi', updated_at=? WHERE id=?",
                (body.department_id, new_cat, now(), rid))
    # Tələbə yalnız hara ötürüldüyünü görür; səbəb (şöbənin daxili qeydi) staff_note-da qalır
    add_history(con, rid, "Yönləndirildi", f"{r['department']} → {target['name']}", user["full_name"],
                staff_note=body.note.strip())
    con.commit()
    out = request_row(con, rid)
    con.close()
    return redact(user, out)


class RemindIn(BaseModel):
    text: str = Field(default="", max_length=600)


class DelayIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=600)]
    new_due: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


def nice_day(d):
    m = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avqust", "sentyabr", "oktyabr", "noyabr", "dekabr"]
    return f"{d.day} {m[d.month - 1]}"


def remind_template(r):
    return (f"Müraciət №{r['id']} cavab müddətini {overdue_days(r)} gün keçib. Zəhmət olmasa, bu gün cavablandırın "
            "və ya gecikmənin səbəbini yazın.")


@app.post("/api/requests/{rid}/remind")
def remind(rid: int, body: RemindIn, user=Depends(need("admin"))):
    """Rəhbərlik gecikən müraciət üçün şöbəyə xatırlatma göndərir (gündə ən çox 1). Tələbə bunu görmür."""
    con = db()
    r = request_row(con, rid)
    if not is_overdue(r):
        con.close()
        raise HTTPException(400, "Xatırlatma yalnız gecikən müraciət üçün göndərilir.")
    today = dt.date.today().isoformat()
    if any(x["kind"] == "remind" and x["at"][:10] == today for x in r["reminders"]):
        con.close()
        raise HTTPException(400, "Bu müraciətə bu gün artıq xatırlatma göndərilib.")
    secret = is_conf(r)
    text = remind_template(r) if secret or not body.text.strip() else body.text.strip()   # məxfidə yalnız nömrə və gecikmə
    con.execute("INSERT INTO reminders(request_id,kind,text,actor,at) VALUES (?,?,?,?,?)",
                (rid, "remind", text, user["full_name"], now()))
    con.commit()
    out = request_row(con, rid)
    con.close()
    notify_dept(out["department"], f"Lumen: rəhbərlikdən xatırlatma, müraciət №{rid}",
                f"Müraciət №{rid} cavab müddətini {overdue_days(out)} gün keçib. Rəhbərlik xatırlatma göndərib.")
    return redact(user, out)


@app.post("/api/requests/{rid}/delay")
def report_delay(rid: int, body: DelayIn, user=Depends(need("staff", "admin"))):
    """Şöbə gecikmənin səbəbini və yeni tarixi bildirir. Tələbə yalnız yeni tarixi görür, səbəbi yox."""
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        con.close()
        raise HTTPException(403, "Bu müraciət sizin şöbəyə aid deyil")
    deny_admin_on_confidential(user, r)
    deny_admin_foreign(user, r)
    if r["status"] not in OPEN_STATUSES:
        con.close()
        raise HTTPException(400, "Müraciət artıq cavablandırılıb.")
    try:
        nd = dt.date.fromisoformat(body.new_due)
    except ValueError:
        con.close()
        raise HTTPException(400, "Tarix düzgün deyil")
    # Gecikməni gizlətmək olmasın: ən çox 2 uzatma, cəmi ilkin müddətdən ən çox 14 gün sonra
    n_delays = con.execute("SELECT COUNT(*) FROM reminders WHERE request_id=? AND kind='delay'", (rid,)).fetchone()[0]
    if n_delays >= MAX_DELAYS:
        con.close()
        raise HTTPException(400, f"Müddət artıq {MAX_DELAYS} dəfə uzadılıb. Daha çox uzatma üçün rəhbərliklə (admin) əlaqə saxlayın.")
    base = dt.datetime.fromisoformat(r.get("sla_from") or r["created_at"]).date() + dt.timedelta(days=SLA_DAYS)
    limit = base + dt.timedelta(days=MAX_EXTEND_DAYS)
    if nd < dt.date.today() or nd > limit:
        con.close()
        raise HTTPException(400, f"Yeni tarix bu gündən {nice_day(limit)} tarixinədək ola bilər "
                                 f"(ilkin müddətdən ən çox {MAX_EXTEND_DAYS} gün sonra).")
    due = nd.isoformat() + "T18:00"
    con.execute("INSERT INTO reminders(request_id,kind,text,new_due,actor,at) VALUES (?,?,?,?,?,?)",
                (rid, "delay", body.reason, due, user["full_name"], now()))
    con.execute("UPDATE requests SET due_override=?, overdue_mailed=0, updated_at=? WHERE id=?", (due, now(), rid))
    con.commit()
    out = request_row(con, rid)
    con.close()
    return redact(user, out)


# ---------------- Şöbə e-poçtları (yalnız bildiriş üçün, giriş üçün yox) ----------------
DEPT_MAIL_BASE = os.environ.get("DEPT_MAIL_BASE", "").strip().lower()   # məs. lumen.demo@gmail.com → +maliyye ünvanları
BLOCKED_DOMAINS = ("bsu.edu.az",)    # demo zamanı real BDU ünvanlarına heç nə göndərilmir


def dept_email(con, name):
    row = con.execute("SELECT id, email FROM departments WHERE name=?", (name,)).fetchone()
    if not row:
        return None
    if row["email"]:
        return row["email"]
    if DEPT_MAIL_BASE and "@" in DEPT_MAIL_BASE:
        local, dom = DEPT_MAIL_BASE.split("@", 1)
        return f"{local}+dept{row['id']}@{dom}"
    return None


def notify_dept(dept_name, subject, body):
    """Şöbənin ümumi poçtuna qısa bildiriş: tələbənin adı və mətni YOXDUR. Poçt yoxdursa, səssizcə keçir."""
    if not MAIL_ENABLED:
        return
    con = db()
    to = dept_email(con, dept_name)
    con.close()
    if not to or to.split("@")[-1].lower().endswith(BLOCKED_DOMAINS):
        return
    import threading
    threading.Thread(target=send_email, args=(to, subject, body + "\n\nƏtraflı: Lumen-ə daxil olun.\n"),
                     daemon=True).start()


def dept_topic(r):
    return "" if is_conf(r) else f" Mövzu: {llm.CATEGORY_NAMES.get(r.get('category'), '')}."


class DeptEmailIn(BaseModel):
    email: str = Field(default="", max_length=120)


@app.put("/api/departments/{did}")
def set_dept_email(did: int, body: DeptEmailIn, user=Depends(need("admin"))):
    email = body.email.strip().lower()
    if email and not EMAIL_RX.fullmatch(email):
        raise HTTPException(400, "E-poçt ünvanı düzgün deyil.")
    con = db()
    if not con.execute("SELECT 1 FROM departments WHERE id=?", (did,)).fetchone():
        con.close()
        raise HTTPException(404, "Şöbə tapılmadı")
    con.execute("UPDATE departments SET email=? WHERE id=?", (email or None, did))
    con.commit()
    con.close()
    return {"ok": True, "email": email or None}


def overdue_watch():
    """Fon axını: 10 dəqiqədən bir gecikən müraciətləri tapıb şöbəyə bir dəfə məktub göndərir."""
    import time as _t
    while True:
        try:
            con = db()
            rows = [dict(r) for r in con.execute(
                "SELECT r.*, d.name AS department FROM requests r JOIN departments d ON d.id=r.department_id "
                "WHERE COALESCE(r.overdue_mailed,0)=0")]
            for r in rows:
                if is_overdue(r):
                    con.execute("UPDATE requests SET overdue_mailed=1 WHERE id=?", (r["id"],))
                    notify_dept(r["department"], f"Lumen: müraciət №{r['id']} gecikir",
                                f"Müraciət №{r['id']} cavab müddətini keçib (status: {r['status']}).{dept_topic(r)}")
            con.commit()
            con.close()
        except Exception as e:
            print(f"[GECİKMƏ İZLƏMƏ XƏTA] {e}", flush=True)
        _t.sleep(600)


# ---------------- Kütləvi cavab: oxşar müraciətlərə bir cavab ----------------
class BulkIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=3000)]


@app.post("/api/requests/bulk-answer")
def bulk_answer(body: BulkIn, user=Depends(need("staff", "admin"))):
    """Şöbə oxşar müraciətlərdən seçdiklərinə eyni cavabı göndərir; hər müraciət ayrıca yenilənir. Məxfi heç vaxt."""
    con = db()
    done, skipped = [], []
    t = now()
    for rid in dict.fromkeys(body.ids):
        try:
            r = request_row(con, rid)
        except HTTPException:
            skipped.append(rid); continue
        secret = is_conf(r)
        if secret or not can_see(user, r) or r["status"] not in OPEN_STATUSES or \
                (user["role"] == "admin" and r["department"] != GENERAL_DEPT):
            skipped.append(rid); continue
        con.execute("UPDATE requests SET status='Cavablandı', answer=?, answered_at=?, updated_at=? WHERE id=?",
                    (body.answer, t, t, rid))
        add_history(con, rid, "Cavablandı", "Cavab göndərildi (oxşar müraciətlərə ümumi cavab)", user["full_name"])
        done.append(rid)
    con.commit()
    outs = [request_row(con, rid) for rid in done]
    con.close()
    for o in outs:
        notify_student(dict(o), "Cavablandı", "Cavab: " + body.answer[:1500])
    return {"answered": done, "skipped": skipped}


# ---------------- Canlı söhbət (təcili müraciətlər) ----------------
CHAT_ONLINE_SEC = 180
SENSITIVE_CHAT = ("🔒 Bu mesaj psixoloji və ya məxfi xarakterlidir: şöbəyə göstərilmir. Tələbəyə dəstək əlaqələri "
                  "göstərildi; böhran əlaməti varsa psixoloqa avtomatik siqnal getdi.")


LOST_ID_WORDS = ("itir", "itib", "itmis", "itdi", "ogurla", "tapa bilmir", "tapmiram", "yeni bilet")


def lost_student_id(text):
    """Tələbə bileti/kartı itib və ya oğurlanıb: imtahana, yataqxanaya giriş dərhal lazım ola bilər → təcili söhbət."""
    t = llm._fold(text or "")
    return is_student_id(t) and any(w in t for w in LOST_ID_WORDS)


def chat_enabled(r):
    """Söhbət təcili müraciətlərdə (yüksək prioritet, itən tələbə bileti) və ya şöbə açanda, bağlanana qədər açıqdır."""
    urgent = r.get("priority") == "yüksək" or lost_student_id(r.get("text")) or bool(r.get("chat_forced"))
    return urgent and r.get("status") != "Bağlandı"


def chat_info(con, r):
    n = con.execute("SELECT COUNT(*) FROM chat WHERE request_id=?", (r["id"],)).fetchone()[0]
    seen = DEPT_SEEN.get(r["department_id"])
    return {"enabled": chat_enabled(r), "count": n, "forced": bool(r.get("chat_forced")),
            "dept_online": bool(seen and time.time() - seen < CHAT_ONLINE_SEC)}


def chat_unread(con, r, user, agg):
    if not agg:
        return 0
    if user["role"] == "student":
        return con.execute("SELECT COUNT(*) FROM chat WHERE request_id=? AND sender='staff' AND id>?",
                           (r["id"], r.get("chat_seen_student") or 0)).fetchone()[0] if agg["from_staff"] else 0
    if user["role"] == "admin" and (r.get("department_id") != _dept_id_cached(GENERAL_DEPT)):
        return 0
    return con.execute("SELECT COUNT(*) FROM chat WHERE request_id=? AND dept_id=? AND sender='student' AND id>?",
                       (r["id"], r["department_id"], r.get("chat_seen_staff") or 0)).fetchone()[0] if agg["from_student"] else 0


def chat_access(user, r):
    """Söhbətə yalnız müraciətin sahibi tələbə və cavabdeh şöbə yazır. Admin yalnız ümumi qəbulda (məxfi deyilsə)."""
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciətə baxmaq icazəniz yoxdur")
    if user["role"] == "admin":
        if r.get("department") != GENERAL_DEPT:
            raise HTTPException(403, "Söhbət yalnız cavabdeh şöbə ilə aparılır")
        deny_admin_on_confidential(user, r)


class ChatIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


@app.get("/api/requests/{rid}/chat")
def chat_get(rid: int, after: int = 0, user=Depends(current_user)):
    con = db()
    r = request_row(con, rid)
    chat_access(user, r)
    # Şöbə yalnız ÖZ dövründəki yazışmanı görür: müraciət ötürülübsə, əvvəlki şöbə ilə söhbət yeni şöbəyə görünmür
    if user["role"] == "student":
        msgs = [dict(m) for m in con.execute(
            "SELECT id, sender, author, text, at FROM chat WHERE request_id=? AND id>? ORDER BY id", (rid, after))]
    else:
        msgs = [dict(m) for m in con.execute(
            "SELECT id, sender, author, text, at, sensitive FROM chat WHERE request_id=? AND dept_id=? AND id>? ORDER BY id",
            (rid, r["department_id"], after))]
        if r["department"] not in CONFIDENTIAL_DEPTS:
            for m in msgs:      # psixoloji mesajı şöbə əməkdaşı oxumur: tələbəyə dəstək göstərilib, psixoloqa siqnal gedib
                if m.pop("sensitive", None):
                    m["text"] = SENSITIVE_CHAT
                    m["hidden"] = True
    if msgs:
        col = "chat_seen_student" if user["role"] == "student" else "chat_seen_staff"
        con.execute(f"UPDATE requests SET {col}=MAX(COALESCE({col},0),?) WHERE id=?", (msgs[-1]["id"], rid))
        con.commit()
    info = chat_info(con, r)
    con.close()
    if user["role"] == "student":
        for m in msgs:   # tələbə əməkdaşın adını yox, şöbəni görür (əlaqə kartındakı ad kimi)
            if m["sender"] == "staff":
                m["author"] = r["department"]
    return dict(info, messages=msgs, status=r["status"])


@app.post("/api/requests/{rid}/chat")
def chat_post(rid: int, body: ChatIn, user=Depends(current_user)):
    rate_limit(f"chat:{user['id']}", 20)
    con = db()
    r = request_row(con, rid)
    chat_access(user, r)
    if not chat_enabled(r):
        con.close()
        raise HTTPException(400, "Canlı söhbət yalnız təcili (yüksək prioritetli) və bağlanmamış müraciətlərdə açıqdır.")
    sender = "student" if user["role"] == "student" else "staff"
    at = now()
    sens = sender == "student" and (llm.is_sensitive(body.text) or llm.is_ethics(body.text))
    crisis = sender == "student" and llm.is_crisis(body.text)
    emer = llm.emergency(body.text) if sender == "student" else None
    cur = con.execute("INSERT INTO chat(request_id,dept_id,sender,author,text,at,sensitive) VALUES (?,?,?,?,?,?,?)",
                      (rid, r["department_id"], sender, user["full_name"], body.text, at, 1 if sens else 0))
    alert = None
    if crisis and r["department"] != PSY_DEPT:
        alert = crisis_alert(con, r, body.text, user)
    col = "chat_seen_student" if sender == "student" else "chat_seen_staff"
    con.execute(f"UPDATE requests SET {col}=?, updated_at=? WHERE id=?", (cur.lastrowid, at, rid))
    # Şöbə ilk dəfə yazanda müraciət avtomatik "İcrada" olur (tələbə işin başladığını görür)
    if sender == "staff" and r["status"] == "Yönləndirildi":
        con.execute("UPDATE requests SET status='İcrada' WHERE id=?", (rid,))
        add_history(con, rid, "İcrada", "Şöbə canlı söhbətdə cavab verdi", "Şöbə")
    con.commit()
    con.close()
    out = {"id": cur.lastrowid, "sender": sender, "author": user["full_name"] if sender == "student" else r["department"],
           "text": body.text, "at": at, "sensitive": bool(sens)}
    if sens and not crisis and r["department"] not in CONFIDENTIAL_DEPTS:
        # Tələbəyə açıq deyilir: mesaj şöbəyə göstərilmədi; istəsə (təsdiqlə) məxfi bölməyə göndərə bilər
        out["withheld"] = {"target": "ethics" if llm.is_ethics(body.text) else "psy", "contacts": CRISIS_CONTACTS}
    if crisis:
        out.update(crisis=True, contacts=CRISIS_CONTACTS, psy_alert=alert)
    if emer:
        out["emergency"] = emer
    return out


class EscalateIn(BaseModel):
    target: str = Field(pattern=r"^(psy|ethics)$")


@app.post("/api/chat/{mid}/escalate")
def chat_escalate(mid: int, body: EscalateIn, user=Depends(need("student"))):
    """Tələbə şöbəyə göstərilməyən mesajını özü təsdiqləyib psixoloqa və ya Etika komissiyasına məxfi müraciət kimi göndərir."""
    con = db()
    m = con.execute("""SELECT c.*, r.student_id FROM chat c JOIN requests r ON r.id=c.request_id WHERE c.id=?""",
                    (mid,)).fetchone()
    if not m or m["student_id"] != user["id"] or m["sender"] != "student" or not m["sensitive"]:
        con.close()
        raise HTTPException(404, "Mesaj tapılmadı")
    dname = ETHICS_DEPT if body.target == "ethics" else PSY_DEPT
    cat = "psixoloji_yardim" if body.target == "psy" else "diger"
    t = now()
    cur = con.execute(
        "INSERT INTO requests(student_id,text,summary,category,priority,confidence,department_id,status,engine,"
        "created_at,updated_at,lang,summary_user,ai_category) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (user["id"], m["text"], "Tələbə canlı söhbətdəki mesajını məxfi müraciət kimi göndərdi.", cat,
         "yüksək" if body.target == "ethics" else "orta", 1.0, dept_id(con, dname), "Yönləndirildi", "qaydalar", t, t,
         "az", "Mesajınız məxfi qaydada göndərildi.", cat))
    add_history(con, cur.lastrowid, "Qəbul edildi", "Tələbə mesajı məxfi müraciət kimi göndərməyi təsdiqlədi",
                user["full_name"])
    add_history(con, cur.lastrowid, "Yönləndirildi", f"Məxfi: {dname}", "Sistem")
    con.commit()
    con.close()
    return {"ok": True, "request_id": cur.lastrowid, "department": dname}


def crisis_alert(con, r, text, user):
    """Söhbətdə böhran sözləri: psixoloqa avtomatik məxfi təcili müraciət (eyni söhbətdən gündə bir dəfə)."""
    mark = f"Canlı söhbətdən avtomatik siqnal (müraciət №{r['id']})"
    today = dt.date.today().isoformat()
    old = con.execute("SELECT id FROM requests WHERE text LIKE ? AND created_at >= ?", (mark + "%", today)).fetchone()
    if old:
        return old["id"]
    t = now()
    cur = con.execute(
        "INSERT INTO requests(student_id,text,summary,category,priority,confidence,department_id,status,engine,"
        "created_at,updated_at,lang,summary_user,ai_category) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (r["student_id"], f"{mark}: {text}", "Tələbə canlı söhbətdə böhran əlaməti olan mesaj yazdı. Təcili əlaqə saxlayın.",
         "psixoloji_yardim", "yüksək", 1.0, dept_id(con, PSY_DEPT), "Yönləndirildi", "qaydalar", t, t, "az",
         "Psixoloji yardım sektoru sizinlə əlaqə saxlayacaq.", "psixoloji_yardim"))
    add_history(con, cur.lastrowid, "Yönləndirildi", "Böhran sözləri aşkarlandı: psixoloqa avtomatik təcili siqnal",
                "Sistem")
    notify_dept(PSY_DEPT, f"Lumen: TƏCİLİ böhran siqnalı, müraciət №{cur.lastrowid}",
                f"Canlı söhbətdə böhran əlaməti olan mesaj aşkarlandı. Müraciət №{cur.lastrowid}. Dərhal baxın.")
    return cur.lastrowid


@app.post("/api/requests/{rid}/chat/summary")
def chat_to_answer(rid: int, user=Depends(need("staff", "admin"))):
    """Söhbət bitəndə: yazışmanı yekun cavab qaralamasına çevirir. Əməkdaş yoxlayıb "Cavabı göndər" basır."""
    con = db()
    r = request_row(con, rid)
    chat_access(user, r)
    deny_admin_foreign(user, r)
    msgs = [dict(m) for m in con.execute("SELECT sender, text, sensitive FROM chat WHERE request_id=? AND dept_id=? ORDER BY id",
                                         (rid, r["department_id"]))]
    con.close()
    if not any(m["sender"] == "staff" for m in msgs):
        raise HTTPException(400, "Söhbətdə hələ şöbənin cavabı yoxdur.")
    text, engine = None, "qaydalar"
    confidential = is_conf(r) or any(m.get("sensitive") for m in msgs)
    # Məxfi (psixoloji) söhbət xarici AI-ya getmir; AI limiti dolubsa da qayda ilə
    if not confidential and llm.ai_enabled() and ai_allowed(user["id"]):
        text = llm.chat_summary(msgs, r["department"])
        engine = "ai" if text else engine
    if not text:
        text = llm.chat_summary_fallback(msgs, r["department"])
    return {"draft": text, "engine": engine}


class ChatOpenIn(BaseModel):
    open: bool = True


@app.post("/api/requests/{rid}/chat/open")
def chat_open(rid: int, body: ChatOpenIn, user=Depends(need("staff", "admin"))):
    """Şöbə prioriteti yüksək olmayan müraciətdə də söhbəti aça (və ya bağlaya) bilər."""
    con = db()
    r = request_row(con, rid)
    chat_access(user, r)
    con.execute("UPDATE requests SET chat_forced=? WHERE id=?", (1 if body.open else 0, rid))
    con.commit()
    con.close()
    return {"ok": True, "forced": body.open}


class PwChangeIn(BaseModel):
    old: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=8, max_length=200)


@app.post("/api/me/password")
def change_password(body: PwChangeIn, user=Depends(current_user)):
    """Hər istifadəçi öz parolunu dəyişir (köhnəni bilməklə). Digər sessiyalar bağlanır."""
    con = db()
    row = con.execute("SELECT password FROM users WHERE id=?", (user["id"],)).fetchone()
    if not check_pw(body.old, row["password"]):
        con.close()
        raise HTTPException(400, "Hazırkı parol səhvdir.")
    if body.new == body.old or not (re.search(r"[A-Za-z]", body.new) and re.search(r"\d", body.new)):
        con.close()
        raise HTTPException(400, "Yeni parol ən azı 8 simvol olmalı, hərf və rəqəm daxil etməlidir.")
    con.execute("UPDATE users SET password=?, pw_changed=1 WHERE id=?", (hash_pw(body.new), user["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=? AND token<>?", (user["id"], user.get("_token") or ""))
    con.commit()
    con.close()
    return {"ok": True}


@app.get("/api/admin/staff")
def staff_accounts(user=Depends(need("admin"))):
    con = db()
    rows = [dict(r) for r in con.execute(
        """SELECT u.id, u.full_name, u.email, u.username, d.name AS department FROM users u
           LEFT JOIN departments d ON d.id=u.department_id WHERE u.role='staff' ORDER BY d.name""")]
    for r in rows:
        r["locked"] = r["department"] in CONFIDENTIAL_DEPTS
    con.close()
    return rows


@app.post("/api/admin/staff/{uid}/reset")
def reset_staff_password(uid: int, user=Depends(need("admin"))):
    """Admin əməkdaşın parolunu sıfırlayır: müvəqqəti parol BİR DƏFƏ göstərilir, əməkdaşın bütün sessiyaları bağlanır."""
    con = db()
    row = con.execute("""SELECT u.id, u.full_name, d.name AS department FROM users u LEFT JOIN departments d
                         ON d.id=u.department_id WHERE u.id=? AND u.role='staff'""", (uid,)).fetchone()
    if not row:
        con.close()
        raise HTTPException(404, "Əməkdaş tapılmadı")
    if row["department"] in CONFIDENTIAL_DEPTS:
        # Admin psixoloq/etika hesabına girib məxfi mətni oxuya bilməsin: bunu yalnız server administratoru edir
        con.close()
        raise HTTPException(403, "Psixoloji yardım və Etika komissiyası hesablarını admin sıfırlaya bilməz "
                                 "(məxfilik). Bunu yalnız texniki server administratoru edir.")
    temp = "Lm-" + secrets.token_urlsafe(6) + "7"
    con.execute("UPDATE users SET password=?, pw_changed=1 WHERE id=?", (hash_pw(temp), uid))
    con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    con.commit()
    con.close()
    print(f"[HESAB] {user['full_name']} {row['full_name']} üçün parolu sıfırladı", flush=True)
    return {"ok": True, "temp_password": temp, "name": row["full_name"]}


@app.post("/api/requests/{rid}/consent")
def forward_consent(rid: int, body: ConsentIn, user=Depends(need("student"))):
    """Tələbə psixoloqun ötürmə təklifinə razılıq verir və ya imtina edir."""
    con = db()
    r = request_row(con, rid)
    if r["student_id"] != user["id"]:
        con.close()
        raise HTTPException(403, "Bu müraciət sizə aid deyil")
    if not r.get("pending_dept_id"):
        con.close()
        raise HTTPException(400, "Bu müraciət üçün ötürmə təklifi yoxdur")
    target = r.get("pending_department") or ""
    if body.accept:
        cat = category_for_dept(target, "diger")
        con.execute("UPDATE requests SET department_id=?, category=?, status='Yönləndirildi', pending_dept_id=NULL, "
                    "pending_note=NULL, updated_at=? WHERE id=?", (r["pending_dept_id"], cat, now(), rid))
        add_history(con, rid, "Yönləndirildi", f"Tələbənin razılığı ilə: {r['department']} → {target}",
                    user["full_name"])
    else:
        con.execute("UPDATE requests SET pending_dept_id=NULL, pending_note=NULL, updated_at=? WHERE id=?", (now(), rid))
        add_history(con, rid, r["status"], "Tələbə ötürməyə razı olmadı: müraciət psixoloqda qalır", user["full_name"])
    con.commit()
    out = request_row(con, rid)
    con.close()
    return redact(user, out)


@app.post("/api/requests/{rid}/draft")
def draft(rid: int, user=Depends(need("staff", "admin"))):
    con = db()
    r = request_row(con, rid)
    con.close()
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciət sizin şöbəyə aid deyil")
    deny_admin_on_confidential(user, r)
    deny_admin_foreign(user, r)
    if r.get("department") == ETHICS_DEPT:
        return {"draft": "Hörmətli tələbə, şikayətiniz Etika komissiyası tərəfindən məxfi qaydada qəbul edilib. Adınız "
                         "şikayət etdiyiniz şəxsə bildirilmir. Əlavə məlumat üçün sizinlə məxfi görüş təyin etmək istəyirik: "
                         "uyğun gün və saatı yazın. Hörmətlə, Etika komissiyası."}
    if is_conf(r):
        return {"draft": "Hörmətli tələbə, müraciətiniz üçün təşəkkür edirik. Sizinlə məxfi görüş təyin etmək "
                         "istəyirik: sizə uyğun gün və saatı yazın. Hörmətlə, Psixoloji yardım sektoru."}
    import knowledge
    facts = knowledge.search(r["text"] + " " + (r["summary"] or ""), r.get("category"))
    first = (r.get("student") or "").split()
    ctx = {"name": first[0] if first else "tələbə", "no": rid, "due": r.get("due_at") or "",
           "doc": llm.doc_hint(r["text"], r.get("category")), "lang": r.get("lang") or "az",
           "student": ", ".join(str(x) for x in [r.get("specialty"), f"{llm.ordinal_az(r['course'])} kurs" if r.get("course") else None,
                                                 r.get("level"), r.get("study_form")] if x) or "-"}
    text, used = None, False
    if llm.ai_enabled():
        # Buluda tələbənin adı getmir: yer tutucu göndərilir, cavab gələndən sonra serverdə əvəz olunur
        real_name = ctx["name"]
        if llm.AI_MODE != "local":
            ctx = dict(ctx, name="TELEBE_ADI")
        text, used = llm.draft_answer(r["text"], r["summary"], r["department"], facts, ctx)
        if text:
            text = text.replace("TELEBE_ADI", real_name)
    if not text:
        # AI yoxdursa: uyğun rəsmi FAQ cavabı, o da yoxdursa konkret tarixli şablon (fakt uydurulmur)
        fq = [] if llm.has_problem(r["text"]) else match_faq(r["text"], limit=1)
        if fq:
            text, used = (f"Hörmətli {ctx['name']}, müraciətiniz üçün təşəkkür edirik. {fq[0]['answer']} "
                          f"Əlavə sualınız olarsa, bizə yazın. Hörmətlə, {r['department']}."), True
        else:
            text, used = llm.draft_fallback(r["department"], ctx), False
    return {"draft": text, "sources": [{"id": f["id"], "title": f["title"]} for f in facts] if used else []}


@app.post("/api/requests/{rid}/reopen")
def reopen(rid: int, body: ReopenIn, user=Depends(need("student"))):
    """Tələbə cavabdan razı deyil: müraciət eyni şöbədə yenidən açılır."""
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        con.close()
        raise HTTPException(403, "Bu müraciət sizin deyil")
    if r["status"] not in ("Cavablandı", "Bağlandı"):
        con.close()
        raise HTTPException(400, "Müraciət hələ açıqdır.")
    t = now()
    # Yeni 3 günlük müddət: şöbənin əvvəlki "yeni tarix"i və gecikmə məktubu sıfırlanır
    con.execute("UPDATE requests SET status='İcrada', updated_at=?, sla_from=?, due_override=NULL, overdue_mailed=0 "
                "WHERE id=?", (t, t, rid))
    add_history(con, rid, "İcrada", "Tələbə: həll olunmadı. " + body.note.strip(), user["full_name"])
    con.commit()
    out = request_row(con, rid)
    con.close()
    return redact(user, out)


@app.get("/api/stats")
def stats(user=Depends(need("admin"))):
    con = db()
    rows = [dict(r) for r in con.execute(
        "SELECT r.*, d.name AS department FROM requests r JOIN departments d ON d.id=r.department_id")]
    fw = forward_counts(con)
    pairs = {}
    for h in con.execute("SELECT note FROM history WHERE status='Yönləndirildi' AND actor<>'Sistem'"):
        head = (h["note"] or "").split(". ")[0]
        if " → " in head:
            pairs[head] = pairs.get(head, 0) + 1
    fb = con.execute("SELECT COUNT(*) AS n, COALESCE(SUM(helped),0) AS ok FROM faq_feedback").fetchone()
    rt = con.execute("SELECT COUNT(rating) AS n, AVG(rating) AS avg FROM requests WHERE rating IS NOT NULL").fetchone()
    con.close()
    forwards = [fw.get(r["id"], 0) for r in rows]
    # AI dəqiqliyi: yalnız real (demo olmayan), AI-ın özü yönləndirdiyi və işi bitmiş müraciətlər.
    # Açıq müraciət hələ ötürülə bilər, ona görə "düzgün" sayılmır.
    ai_rows = [r for r in rows if (r["confidence"] or 0) >= MIN_CONFIDENCE and r["engine"] != "demo"
               and r["status"] in ("Cavablandı", "Bağlandı")]
    by_status = {s: 0 for s in STATUSES}
    by_dept, by_cat, hours = {}, {}, []
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        by_dept[r["department"]] = by_dept.get(r["department"], 0) + 1
        by_cat[llm.CATEGORY_NAMES.get(r["category"], r["category"])] = by_cat.get(
            llm.CATEGORY_NAMES.get(r["category"], r["category"]), 0) + 1
        if r["answered_at"]:
            delta = dt.datetime.fromisoformat(r["answered_at"]) - dt.datetime.fromisoformat(r["created_at"])
            hours.append(delta.total_seconds() / 3600)
    overdue = [{"id": r["id"], "summary": "Məxfi müraciət" if is_conf(r) else r["summary"],
                "department": r["department"], "created_at": r["created_at"]}
               for r in rows if is_overdue(r)]
    return {"total": len(rows), "by_status": by_status, "by_department": by_dept, "by_category": by_cat,
            "avg_response_hours": round(sum(hours) / len(hours), 1) if hours else None,
            "overdue": overdue, "sla_days": SLA_DAYS,
            "avg_forwards": round(sum(forwards) / len(forwards), 2) if forwards else 0,
            "max_forwards": max(forwards) if forwards else 0,
            # AI özü yönləndirdiyi (əminlik >= hədd) müraciətlərdən neçəsi heç ötürülmədən qalıb
            "ai_routed": len(ai_rows),
            "ai_correct_pct": round(100 * sum(1 for r in ai_rows if not fw.get(r["id"])) / len(ai_rows)) if ai_rows else None,
            "misroutes": [{"route": k, "count": v} for k, v in sorted(pairs.items(), key=lambda x: -x[1])[:5]],
            "faq_shown": fb["n"], "faq_resolved": fb["ok"],
            "rating_count": rt["n"], "rating_avg": round(rt["avg"], 1) if rt["avg"] else None,
            "student_overrides": sum(1 for r in rows if r.get("ai_category") and r["ai_category"] != r["category"])}


@app.get("/api/radar")
def radar_view(user=Depends(need("staff", "admin")), open_only: bool = False, hours: int = 24, min_size: int = 3):
    """Oxşar müraciətlərin qrupları (mümkün insidentlər). Şöbə yalnız öz müraciətlərini görür. Məxfi heç vaxt."""
    from radar import find_clusters
    rows = [r for r in list_requests(user=user) if not r.get("confidential")]
    if open_only:
        rows = [r for r in rows if r["status"] in OPEN_STATUSES]
    return find_clusters(rows, hours=max(1, min(hours, 24 * 14)), min_size=max(2, min_size))


# ---------------- FAQ: müraciətdən əvvəl hazır cavab ----------------
FAQ_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "faq.json")
try:
    with open(FAQ_PATH, encoding="utf-8") as f:
        FAQ = [dict(x, id=i) for i, x in enumerate(json.load(f), 1)]
except (OSError, ValueError):
    FAQ = []
FAQ_STOP = {"yer"}  # çox ümumi sözlər


def match_faq(q, limit=2):
    """Müraciət mətninə uyğun FAQ cavabları. Yalnız eyni kateqoriyadan seçir ki, təsadüfi uyğunluq olmasın."""
    if not q.strip() or llm.is_safety(q) or llm.rule_priority(q) == "yüksək":
        return []           # təhlükəli və ya təcili şəxsi problemdə tələbəni FAQ ilə ləngitmirik, müraciət lazımdır
    cat = llm.keyword_analyze(q)["category"]
    t = llm._fold(q)
    scored = []
    if llm.has_problem(q):
        return []           # tələbə şəxsi problem bildirir (isti su yoxdur, arayış hazır deyil): müraciət lazımdır
    for x in FAQ:
        if not x.get("menbe", "").startswith("BDU rəsmi məlumatı"):
            continue        # yalnız rəsmi sənədə əsaslanan cavablar göstərilir (mənbəli cavab)
        if cat != x.get("kateqoriya") and cat not in x.get("elave_kateqoriyalar", []):
            continue
        score = sum(len(k.split()) for k in x.get("acar_sozler", [])
                    if k.lower() not in FAQ_STOP and llm._fold(k) in t)
        if score:
            scored.append((score, x))
    scored.sort(key=lambda s: -s[0])
    return [{"id": x["id"], "question": x["sual"], "answer": x["cavab"], "category": x["kateqoriya"],
             "source": x.get("menbe", ""),
             "verified": "yoxlanmayıb" not in x.get("menbe", "") and x.get("menbe", "").startswith("BDU")}
            for _, x in scored[:limit]]


FAQ_TOPICS = {"maliyye_ve_odenisler": "Ödənişlər", "diplom_ve_senedler": "Diplom və sənədlər",
              "poliklinika": "Tələbə poliklinikası", "yataqxana": "Yataqxana", "kitabxana": "Elmi Kitabxana",
              "beynelxalq_emekdasliq_mubadile_tecrube": "Mübadilə və təcrübə", "psixoloji_destek": "Psixoloji dəstək",
              "karyera_ve_mezunlar": "Karyera", "telebe_heyati": "Tələbə həyatı", "qebul_ve_qeydiyyat": "Qəbul və qeydiyyat"}


@app.get("/api/faq/all")
def faq_all(user=Depends(current_user)):
    """Kömək səhifəsi: yalnız rəsmi sənədə əsaslanan FAQ-lar, mövzulara görə."""
    out = {}
    for x in FAQ:
        if x.get("menbe", "").startswith("BDU rəsmi məlumatı"):
            src = x["menbe"].rsplit("(", 1)[-1].rstrip(")").split(",")[0].strip()
            topic = FAQ_TOPICS.get(src, src)
            out.setdefault(topic, []).append({"id": x["id"], "question": x["sual"], "answer": x["cavab"], "source": x["menbe"]})
    return [{"topic": k, "items": v} for k, v in out.items()]


@app.get("/api/faq")
def faq(q: str = "", user=Depends(current_user)):
    return {"matches": match_faq(q)}


class FaqFeedback(BaseModel):
    faq_id: int
    helped: bool


@app.post("/api/faq/feedback")
def faq_feedback(body: FaqFeedback, user=Depends(current_user)):
    con = db()
    con.execute("INSERT INTO faq_feedback (faq_id, helped, at) VALUES (?,?,?)", (body.faq_id, int(body.helped), now()))
    con.commit()
    con.close()
    return {"ok": True}


class AskIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=MAX_TEXT)]
    history: list[dict] = Field(default_factory=list, max_length=12)


SYSTEM_CHUNK = {"id": "lumen", "source": "lumen", "title": "Lumen müraciət sistemi", "text": llm.SYSTEM_FACTS}
SYSTEM_HINTS = ["sikayet", "teklif", "muraciet", "anonim", "nece gun", "nece gune", "baxilir", "rehberliy", "korrupsiya", "rusvet"]


# ---------------- Onlayn xidmətə yönləndirmə (arayış, tələbə bileti) ----------------
SERVICES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "online_services.json")


DEFAULT_SERVICES = {'arayis': {'title': 'Təhsil aldığınıza dair arayış', 'message': 'Bu arayışı dekanlığa getmədən myGov-dan onlayn ala bilərsiniz. Orada alınmasa, dekanlığa müraciət göndərin.', 'button': 'myGov-da al', 'url': 'https://my.gov.az/', 'url_tesdiqlenib': True, 'steps': ['myGov portalına (my.gov.az) və ya myGov tətbiqinə daxil olun.', '"Məlumatlarım" bölməsində "Cari ali və orta ixtisas təhsili haqqında məlumatlarım" hissəsini açın.', 'Təhsil məlumatınızı elektron arayış kimi yükləyin və ya lazım olan quruma göndərin.', 'Orada tapılmasa və ya qurum dekanlıqdan möhürlü arayış istəyirsə: aşağıdan dekanlığa müraciət göndərin.'], 'note': 'Sağlamlıq arayışı (Forma 086) başqa sənəddir: onu Tələbə poliklinikası verir.', 'fallback_button': 'myGov-da alınmadı: dekanlığa müraciət göndər', 'source': 'Elm və Təhsil Nazirliyi: myGov-da təhsil məlumatları', 'source_url': 'https://edu.gov.az/az/news-and-updates/21306-1'}, 'bilet': {'title': 'Tələbə bileti', 'message': 'Rəqəmsal tələbə kartınız mygov tətbiqinin "Sənədlər" bölməsindədir. Yeni bilet üçün müraciət göndərək?', 'button': '', 'url': '', 'url_tesdiqlenib': False, 'steps': []}}


def load_services():
    """data/online_services.json; fayl yoxdursa və ya pozulubsa kod içindəki standart mətnlər (kart heç vaxt itməsin)."""
    try:
        with open(SERVICES_PATH, encoding="utf-8") as f:
            data = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
            return data or DEFAULT_SERVICES
    except (OSError, ValueError):
        return DEFAULT_SERVICES


# "bilet" tək başına tələbə bileti deyil: hərbi bilet, imtahan bileti, nəqliyyat/konsert bileti başqa şeydir
_OTHER_TICKETS = ("herbi", "imtahan bilet", "imtahanda bilet", "bilet cek", "metro", "avtobus", "qatar", "teyyare",
                  "aviabilet", "konsert", "kino", "teatr", "oyun", "matc", "ekskursiya", "imtahana")


def is_student_id(t):
    """t: llm._fold() olunmuş mətn. Tələbə bileti/kartı nəzərdə tutulursa True."""
    if any(w in t for w in _OTHER_TICKETS):
        return False
    return "telebe bilet" in t or "telebe kart" in t or "biletim" in t or "student id" in t


def online_service(text):
    """Qayda ilə (AI-sız): "təhsil aldığıma dair arayış" → onlayn arayış; tələbə bileti itib → rəqəmsal kart."""
    t = llm._fold(text)
    if llm.is_sensitive(text) or llm.is_safety(text):
        return None
    if is_student_id(t) and any(w in t for w in ("itir", "itib", "oğurla", "ogurla", "tapa bilmir",
                                                  "yoxdur", "yeni bilet", "itmis")):
        key = "bilet"
    elif "arayis" in t and any(w in t for w in ("tehsil aldig", "telebe oldug", "oxudug", "tehsil almagim", "telebe arayis",
                                                "arayis lazim", "arayis almaq", "arayis isteyirem", "herbi komissarlig",
                                                "bank ucun", "is yeri", "sefirlik", "viza")) \
            and not llm.has_problem(text) and not any(w in t for w in ("xasiyyetname", "transkript", "diplom", "akademik arayis")):
        key = "arayis"
    else:
        return None
    s = load_services().get(key)
    return dict(s, key=key) if s else None


SUPPORT = {
    "az": "Bunu yazdığınız üçün təşəkkür edirəm. Belə hiss etmək çətindir və siz tək deyilsiniz. BDU-nun psixoloqları "
          "pulsuz və məxfi kömək edir: istəsəniz, indi onlara məxfi müraciət göndərə bilərsiniz. Mətninizi yalnız psixoloq görəcək.",
    "en": "Thank you for sharing this. Feeling this way is hard, and you are not alone. BSU psychologists offer free, "
          "confidential help: you can send them a confidential request now. Only the psychologist will see your text.",
    "ru": "Спасибо, что поделились. Так чувствовать себя тяжело, и вы не одни. Психологи БГУ помогают бесплатно и "
          "конфиденциально: можно прямо сейчас отправить им конфиденциальное обращение. Текст увидит только психолог.",
}

OFFTOPIC = {
    "az": "Mən BDU ilə bağlı suallara və müraciətlərə kömək edirəm: ödənişlər, sənədlər, yataqxana, kitabxana, imtahanlar və s. Universitetlə bağlı sualınızı yazın.",
    "en": "I help with questions and requests about Baku State University: payments, documents, dormitory, library, exams and more. Please ask something about the university.",
    "ru": "Я помогаю с вопросами и обращениями по БГУ: оплата, документы, общежитие, библиотека, экзамены и т. д. Задайте вопрос, связанный с университетом.",
}


@app.post("/api/ask")
def ask_lumen(body: AskIn, user=Depends(need("student")), x_lang: str = Header("az")):
    """Lumen AI: məlumat sualına rəsmi mənbə ilə dərhal cavab verir, şəxsi problemi müraciət axınına yönləndirir."""
    import knowledge
    text = body.text
    facts = knowledge.search(text, None, k=4)
    ft = llm._fold(text)
    if "arayis" in ft and not any(w in ft for w in ("saglamliq", "tibbi", "086", "poliklinika", "hekim", "xeste")):
        facts = [f for f in facts if "poliklinika" not in llm._fold(f.get("title", ""))]   # təhsil arayışı ≠ Forma 086
    facts += [SYSTEM_CHUNK]
    ai = llm.ai_enabled() and ai_allowed(user["id"])
    lang = llm.norm_lang(x_lang)
    rate_limit(f"ask:{user['id']}", ASK_PER_MIN)
    svc = online_service(text)
    if svc:     # onlayn xidmətlə həll olunur: AI çağırılmır (token qənaəti)
        return {"intent": "muraciet", "answer": "", "sources": [], "complete": True, "service": svc,
                "dept": ROUTING.get(llm.keyword_analyze(text)["category"], GENERAL_DEPT), "engine": "qaydalar"}
    emer = llm.emergency(text)
    if (llm.is_ethics(text) or emer) and not llm.is_sensitive(text):
        # Təhlükə və ya müəllimdən ciddi şikayət: AI-ya getmir, birbaşa müraciət axınına (112 / məxfi etika yolu)
        cat = llm.keyword_analyze(text)["category"]
        return {"intent": "muraciet", "answer": "", "sources": [], "complete": True, "service": None,
                "dept": ETHICS_DEPT if llm.is_ethics(text) else ROUTING.get(cat, GENERAL_DEPT),
                "emergency": emer, "ethics": llm.is_ethics(text), "engine": "qaydalar"}
    res = llm.ask_lumen(text, facts, body.history, use_ai=ai, lang=lang)
    cat = llm.keyword_analyze(text)["category"]
    out = {"intent": res["intent"], "answer": "", "sources": [], "complete": True, "emergency": emer,
           "dept": ROUTING.get(cat, GENERAL_DEPT), "engine": res.get("engine"), "service": online_service(text)}
    if res["intent"] == "destek":
        out.update(crisis=res.get("crisis", False), contacts=CRISIS_CONTACTS, answer=SUPPORT[lang],
                   dept=PSY_DEPT)
        return out
    if res["intent"] == "elaqesiz":
        out["answer"] = OFFTOPIC[lang]
        return out
    if res["intent"] != "sual":
        return out
    answer, used, complete = res.get("answer") or "", res.get("used") or [], res.get("complete", True)
    if not answer:   # AI yoxdur və ya rəsmi məlumatda tapmadı: yerli rəsmi FAQ / sənəd parçası
        fq = match_faq(text, limit=1)
        hits = [f for f in facts[:-1] if f.get("score", 0) >= 3]
        t = llm._fold(text)
        if fq:
            answer, complete = fq[0]["answer"], True
            out["sources"] = [{"title": fq[0]["source"].replace("BDU rəsmi məlumatı: ", "").split(" (")[0]}]
        elif hits:
            body_txt = hits[0]["text"]
            answer, complete = (body_txt[:600].rsplit(" ", 1)[0] + "...") if len(body_txt) > 600 else body_txt, False
            out["sources"] = [{"title": hits[0]["title"]}]
        elif any(w in t for w in SYSTEM_HINTS):
            answer, complete = llm.SYSTEM_FACTS, True
            out["sources"] = [{"title": SYSTEM_CHUNK["title"]}]
    else:
        out["sources"] = [{"title": facts[i]["title"]} for i in dict.fromkeys(used)]
    out["answer"], out["complete"] = answer, bool(answer) and complete
    out["lang_note"] = bool(answer) and lang != "az" and not res.get("answer")   # yerli rəsmi cavab: Azərbaycan dilində
    return out


# ---------------- Sənəd əlavə etmək ----------------
FILE_MAX = 3 * 1024 * 1024          # 3 MB
FILE_LIMIT = 3                      # bir müraciətə ən çox 3 fayl
FILE_TYPES = {"application/pdf": b"%PDF", "image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG"}


class FileIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    mime: str = Field(max_length=40)
    data: str = Field(max_length=FILE_MAX * 4 // 3 + 16)     # base64


@app.post("/api/requests/{rid}/files")
def add_file(rid: int, body: FileIn, user=Depends(need("student"))):
    """Tələbə müraciətinə sənəd əlavə edir (həkim arayışı, qəbz və s.). Yalnız PDF, JPG, PNG, 3 MB-a qədər."""
    import base64
    con = db()
    r = request_row(con, rid)
    if r["student_id"] != user["id"]:
        con.close()
        raise HTTPException(403, "Bu müraciət sizə aid deyil")
    if r["status"] == "Bağlandı":
        con.close()
        raise HTTPException(400, "Bağlanmış müraciətə sənəd əlavə etmək olmaz")
    if len(r["files"]) >= FILE_LIMIT:
        con.close()
        raise HTTPException(400, f"Bir müraciətə ən çox {FILE_LIMIT} sənəd əlavə etmək olar")
    try:
        raw = base64.b64decode(body.data.split(",")[-1], validate=True)
    except Exception:
        con.close()
        raise HTTPException(400, "Fayl oxunmadı")
    magic = FILE_TYPES.get(body.mime)
    if not magic or not raw.startswith(magic):     # uzantıya yox, faylın özünə baxırıq
        con.close()
        raise HTTPException(400, "Yalnız PDF, JPG və PNG faylları qəbul olunur")
    if len(raw) > FILE_MAX:
        con.close()
        raise HTTPException(400, "Fayl 3 MB-dan böyük olmamalıdır")
    name = re.sub(r"[^\w.\- ()əğıöüşçƏĞİÖÜŞÇ]", "_", body.name)[:120]
    con.execute("INSERT INTO files(request_id,name,mime,size,data,uploader,at) VALUES (?,?,?,?,?,?,?)",
                (rid, name, body.mime, len(raw), raw, user["full_name"], now()))
    add_history(con, rid, r["status"], f"Tələbə sənəd əlavə etdi: {name}", user["full_name"])
    con.commit()
    out = request_row(con, rid)
    con.close()
    return redact(user, out)


@app.get("/api/files/{fid}")
def get_file(fid: int, user=Depends(current_user)):
    con = db()
    f = con.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
    if not f:
        con.close()
        raise HTTPException(404, "Fayl tapılmadı")
    r = request_row(con, f["request_id"])
    con.close()
    if not can_see(user, r) or (user["role"] == "admin" and is_conf(r)):
        raise HTTPException(403, "Bu fayla icazəniz yoxdur")
    return Response(f["data"], media_type=f["mime"], headers={
        "Content-Disposition": f'inline; filename="file{fid}"', "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store"})


# ---------------- Cavabın qiymətləndirilməsi ----------------
class RateIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)


@app.post("/api/requests/{rid}/rate")
def rate(rid: int, body: RateIn, user=Depends(need("student"))):
    con = db()
    r = request_row(con, rid)
    if r["student_id"] != user["id"]:
        con.close()
        raise HTTPException(403, "Bu müraciət sizə aid deyil")
    if r["status"] not in ("Cavablandı", "Bağlandı"):
        con.close()
        raise HTTPException(400, "Qiymət yalnız cavab verildikdən sonra verilir")
    con.execute("UPDATE requests SET rating=?, rating_comment=? WHERE id=?", (body.rating, body.comment.strip(), rid))
    add_history(con, rid, r["status"], f"Tələbə cavabı qiymətləndirdi: {body.rating}/5", user["full_name"])
    con.commit()
    out = request_row(con, rid)
    con.close()
    return redact(user, out)


# ---------------- Bildirişlər (zəng işarəsi) ----------------
@app.get("/api/notifications")
def notifications(user=Depends(need("student"))):
    """Tələbənin müraciətlərində son hadisələr (öz etdiyi əməliyyatlar istisna)."""
    con = db()
    rows = [dict(r) for r in con.execute(
        """SELECT h.request_id, h.status, h.note, h.actor, h.at, d.name AS department FROM history h
           JOIN requests r ON r.id=h.request_id JOIN departments d ON d.id=r.department_id
           WHERE r.student_id=? AND h.actor<>? ORDER BY h.id DESC LIMIT 20""", (user["id"], user["full_name"]))]
    rows += [dict(m, status="Mesaj", note=m["text"][:120]) for m in con.execute(
        """SELECT c.request_id, c.author AS actor, c.at, c.text, d.name AS department FROM chat c
           JOIN requests r ON r.id=c.request_id JOIN departments d ON d.id=r.department_id
           WHERE r.student_id=? AND c.sender='staff' ORDER BY c.id DESC LIMIT 10""", (user["id"],))]
    rows.sort(key=lambda x: x["at"], reverse=True)
    con.close()
    return rows[:20]


@app.get("/api/categories")
def categories(user=Depends(current_user)):
    return [{"key": k, "label": v} for k, v in llm.CATEGORY_NAMES.items()]


@app.get("/api/ai-status")
def ai_status():
    return {"mode": llm.AI_MODE, "gemini": bool(llm.GEMINI_KEY) and llm.cloud_allowed(),
            "gemini_keys": len(llm.GEMINI_KEYS),
            "openrouter": bool(llm.OPENROUTER_KEY) and llm.cloud_allowed(),
            "ollama": llm.OLLAMA_MODEL if llm.AI_MODE in ("local", "hybrid") else None}


# ---------------- Frontend ----------------
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")


APP_VERSION = "v24"


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    from fastapi.responses import FileResponse
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "assets", "favicon-32.png"), media_type="image/png")


@app.get("/")
def index():
    # brauzer köhnə səhifəni yaddaşdan göstərməsin
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"),
                        headers={"Cache-Control": "no-store"})


@app.get("/api/version")
def version():
    return {"version": APP_VERSION}


# Gecikmə nəzarətçisi: bütün funksiyalar yükləndikdən SONRA başlayır
if os.environ.get("LUMEN_NO_WATCH") != "1":
    import threading as _th
    _th.Thread(target=overdue_watch, daemon=True, name="overdue_watch").start()
