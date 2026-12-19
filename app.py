"""BDU tələbə müraciətləri: backend (FastAPI + SQLite).

İşə salmaq:  uvicorn app:app --reload   →  http://127.0.0.1:8000
"""
import datetime as dt
import hashlib
import json
import os
import re
from email.message import EmailMessage
import ssl
import smtplib
import secrets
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

from fastapi import Depends, FastAPI, Header, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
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
SLA_DAYS = 3                 # bu qədər gün cavabsız qalan müraciət "gecikən" sayılır
MIN_CONFIDENCE = 0.6         # AI bundan az əmindirsə, müraciət ümumi qəbula düşür
GENERAL_DEPT = "Sənədlər və Müraciətlərlə iş şöbəsi"

DEPARTMENTS = [
    (GENERAL_DEPT, "Ərizə, şikayət, təklif, arxiv arayışı; AI-ın əmin olmadığı müraciətləri əl ilə yönləndirir"),
    ("Maliyyə şöbəsi", "Təqaüd, ödənişlər, təhsil haqqı"),
    ("Dekanlıq", "Arayışlar, sənədlər, dərs cədvəli, davamiyyət"),
    ("Tədrisin təşkili və idarə olunması Mərkəzi", "İmtahan sessiyası, qiymətlər, akademik məzuniyyət, köçürülmə və bərpa, təcrübə"),
    ("Yataqxana idarəsi", "Yataqxana məsələləri"),
    ("Elmi Kitabxana", "Kitab və elektron resurslar"),
    ("İnformasiya Texnologiyaları Mərkəzi", "Portal, parol, e-poçt, internet"),
    ("Beynəlxalq əlaqələr şöbəsi", "Mübadilə proqramları, Erasmus, ikili diplom, yay məktəbləri"),
    ("Psixoloji yardım sektoru", "Stress, imtahan qorxusu, psixoloji dəstək (məxfi)"),
    ("Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi", "Tələbə elmi cəmiyyəti, konfranslar, qrantlar, elmi məqalə, patent, startap"),
    ("Xarici tələbələrlə iş şöbəsi", "Əcnəbi tələbələr: yaşayış icazəsi, təhsil kartı, tibbi sığorta, adaptasiya"),
    ("Humanitar məsələlər və gənclər siyasəti şöbəsi", "Tələbə təşkilatları, könüllülük, tədbirlər, müsabiqələr"),
    ("Mədəniyyət-yaradıcılıq Mərkəzi", "Rəqs, xor, ansambl, dram və rəsm dərnəkləri, festivallar"),
    ("İdman-Sağlamlıq Mərkəzi", "İdman komandaları, idman zalı, hovuz, turnirlər"),
    ("Təhsil sənədləri ilə iş şöbəsi", "Diplom, diplom əlavəsi, rəsmi transkript, dublikat"),
    ("Karyera və Məzunlarla İş Mərkəzi", "Vakansiya, CV, iş təcrübəsi proqramları, məzunlar"),
    ("Tələbə Həmkarlar İttifaqı Komitəsi", "Maddi yardım, sosial dəstək, endirim kartları"),
]
ROUTING = {
    "teqaud_odenis": "Maliyyə şöbəsi", "arayis_sened": "Dekanlıq", "ders_davamiyyet": "Dekanlıq",
    "imtahan_qiymet": "Tədrisin təşkili və idarə olunması Mərkəzi", "yataqxana": "Yataqxana idarəsi", "kitabxana": "Elmi Kitabxana",
    "texniki": "İnformasiya Texnologiyaları Mərkəzi", "beynelxalq": "Beynəlxalq əlaqələr şöbəsi",
    "psixoloji_yardim": "Psixoloji yardım sektoru", "elm_innovasiya": "Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi",
    "xarici_telebe": "Xarici tələbələrlə iş şöbəsi",
    "gencler_siyaseti": "Humanitar məsələlər və gənclər siyasəti şöbəsi",
    "medeniyyet": "Mədəniyyət-yaradıcılıq Mərkəzi", "idman": "İdman-Sağlamlıq Mərkəzi",
    "tehsil_senedleri": "Təhsil sənədləri ilə iş şöbəsi",
    "karyera": "Karyera və Məzunlarla İş Mərkəzi",
    "hemkarlar": "Tələbə Həmkarlar İttifaqı Komitəsi",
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
    ("yataqxana", "1234", "Səbinə Hüseynova", "staff", "Yataqxana idarəsi", None),
    ("kitabxana", "1234", "Fidan Qasımova", "staff", "Elmi Kitabxana", None),
    ("beynelxalq", "1234", "Kamran Əhmədov", "staff", "Beynəlxalq əlaqələr şöbəsi", None),
    ("xarici", "1234", "Aytən Rzayeva", "staff", "Xarici tələbələrlə iş şöbəsi", None),
    ("elm", "1234", "Orxan Məlikov", "staff", "Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi", None),
    ("gencler", "1234", "Nərmin Abbasova", "staff", "Humanitar məsələlər və gənclər siyasəti şöbəsi", None),
    ("medeniyyet", "1234", "Lalə Səfərova", "staff", "Mədəniyyət-yaradıcılıq Mərkəzi", None),
    ("idman", "1234", "Elçin Vəliyev", "staff", "İdman-Sağlamlıq Mərkəzi", None),
    ("senedler", "1234", "Samir Cəfərov", "staff", "Təhsil sənədləri ilə iş şöbəsi", None),
    ("karyera", "1234", "Aynur İsmayılova", "staff", "Karyera və Məzunlarla İş Mərkəzi", None),
    ("hemkarlar", "1234", "Vüsal Ağayev", "staff", "Tələbə Həmkarlar İttifaqı Komitəsi", None),
    # Admin = Sənədlər və Müraciətlərlə iş şöbəsi: ümumi nəzarət + AI-ın əmin olmadığı müraciətləri yönləndirir
    ("admin", "1234", "Elvin Babayev", "admin", GENERAL_DEPT, None),
]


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
    """)
    for sql in ("ALTER TABLE users ADD COLUMN email TEXT", "ALTER TABLE users ADD COLUMN course INTEGER",
                "ALTER TABLE users ADD COLUMN created_at TEXT", "ALTER TABLE sessions ADD COLUMN created_at TEXT",
                "ALTER TABLE requests ADD COLUMN sla_from TEXT",
                "ALTER TABLE users ADD COLUMN lms_id TEXT", "ALTER TABLE users ADD COLUMN specialty TEXT",
                "ALTER TABLE users ADD COLUMN level TEXT", "ALTER TABLE users ADD COLUMN study_form TEXT",
                "ALTER TABLE users ADD COLUMN study_lang TEXT", "ALTER TABLE users ADD COLUMN pay_form TEXT",
                "ALTER TABLE users ADD COLUMN notify_email TEXT"):
        try:
            con.execute(sql)
        except sqlite3.OperationalError:
            pass  # sütun artıq var
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users(email)")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_lms ON users(lms_id)")
    if con.execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 0:
        seed(con)
    con.commit()
    con.close()


def dept_id(con, name):
    return con.execute("SELECT id FROM departments WHERE name=?", (name,)).fetchone()["id"]


def seed(con):
    for name, desc in DEPARTMENTS:
        con.execute("INSERT INTO departments(name, description) VALUES (?,?)", (name, desc))
    for cat, dname in ROUTING.items():
        con.execute("INSERT INTO routing VALUES (?,?)", (cat, dept_id(con, dname)))
    for u, p, fn, role, dname, fac in USERS:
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
    for uname, text, summ, cat, prio, status, days in demo:
        sid = con.execute("SELECT id FROM users WHERE username=?", (uname,)).fetchone()["id"]
        did = con.execute("SELECT department_id FROM routing WHERE category=?", (cat,)).fetchone()[0]
        created = now(days_ago=days) if days else now(hours_ago=1)
        answered = now(days_ago=days - 1) if status in ("Cavablandı", "Bağlandı") else None
        answer = "Müraciətiniz həll olundu. Əlavə sualınız olarsa, bizə yazın." if answered else None
        cur = con.execute(
            "INSERT INTO requests(student_id,text,summary,category,priority,confidence,department_id,status,answer,"
            "engine,created_at,updated_at,answered_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, text, summ, cat, prio, 0.9, did, status, answer, "demo", created, answered or created, answered))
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
    return dict(row)


def need(*roles):
    def dep(user=Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "Bu əməliyyat üçün icazəniz yoxdur")
        return user
    return dep


def add_history(con, rid, status, note, actor):
    con.execute("INSERT INTO history(request_id,status,note,actor,at) VALUES (?,?,?,?,?)",
                (rid, status, note, actor, now()))


def request_row(con, rid):
    r = con.execute("""SELECT r.*, d.name AS department, u.full_name AS student, u.faculty,
                       u.specialty, u.course, u.level, u.study_form, u.pay_form
                       FROM requests r JOIN departments d ON d.id=r.department_id
                       JOIN users u ON u.id=r.student_id WHERE r.id=?""", (rid,)).fetchone()
    if not r:
        raise HTTPException(404, "Müraciət tapılmadı")
    out = dict(r)
    out["history"] = [dict(h) for h in con.execute(
        "SELECT status, note, actor, at FROM history WHERE request_id=? ORDER BY id", (rid,))]
    out["overdue"] = is_overdue(out)
    out["forwards"] = forward_counts(con).get(rid, 0)
    start = dt.datetime.fromisoformat(out.get("sla_from") or out["created_at"])
    out["due_at"] = (start + dt.timedelta(days=SLA_DAYS)).isoformat(timespec="minutes")   # gözlənilən tamamlanma
    return out


def forward_counts(con):
    """Hər müraciət neçə dəfə başqa şöbəyə ötürülüb ("ping-pong"). Sistemin ilk yönləndirməsi sayılmır."""
    rows = con.execute("""SELECT request_id, COUNT(*) AS n FROM history
                          WHERE status='Yönləndirildi' AND actor<>'Sistem' GROUP BY request_id""")
    return {r["request_id"]: r["n"] for r in rows}


def is_overdue(r):
    # SLA vaxtı müraciət yaradılanda və ya tələbə onu yenidən açanda başlayır
    start = r.get("sla_from") or r["created_at"]
    return r["status"] in OPEN_STATUSES and \
        dt.datetime.fromisoformat(start) < dt.datetime.now() - dt.timedelta(days=SLA_DAYS)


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
    r["confidential"] = r.get("category") in CONFIDENTIAL
    # Ödəniş forması yalnız işi üçün lazım olanlara görünür: Maliyyə şöbəsi, admin və tələbənin özü
    if user["role"] == "staff" and user["department_id"] != _dept_id_cached("Maliyyə şöbəsi"):
        r["pay_form"] = None
    if r["confidential"] and user["role"] == "admin":
        r.update(text=HIDDEN, summary="Məxfi müraciət", answer=None, student="Məxfi", faculty=None,
                 specialty=None, course=None, level=None, study_form=None, pay_form=None)
        if "history" in r:
            r["history"] = [dict(h, note="", actor=h["actor"] if h["actor"] == "Sistem" else "Əməkdaş")
                            for h in r["history"]]
    return r


def deny_admin_on_confidential(user, r):
    if r.get("category") in CONFIDENTIAL and user["role"] == "admin":
        raise HTTPException(403, "Məxfi müraciət: yalnız psixoloji yardım sektoru əməliyyat apara bilər")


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
    text: Text
    summary: str = Field(max_length=600)
    category: str = Field(max_length=40)
    priority: Literal["aşağı", "orta", "yüksək"]
    confidence: float = Field(ge=0, le=1)
    engine: Optional[str] = Field(default=None, max_length=80)


class StatusIn(BaseModel):
    status: str
    note: str = Field(default="", max_length=500)


class AnswerIn(BaseModel):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=MAX_TEXT)]


class ForwardIn(BaseModel):
    department_id: int
    note: str = Field(default="", max_length=500)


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
    if not u and "@" in key:
        rec = lms.find_student(key)   # şəxsi və BSU e-poçtu eyni tələbəyə aiddir: hər ikisi ilə giriş olar
        if rec:
            u = con.execute("SELECT * FROM users WHERE lms_id=?", (rec["lms_id"],)).fetchone()
    return u if u and check_pw(password, u["password"]) else None


def new_session(con, user_id):
    token = secrets.token_hex(24)
    con.execute("INSERT INTO sessions(token, user_id, created_at) VALUES (?,?,?)", (token, user_id, now()))
    return token


@app.post("/api/login")
def login(body: Login):
    key = lms.norm_email(body.username) if "@" in body.username else body.username.strip().lower()
    t = dt.datetime.now().timestamp()
    recent = [x for x in FAILED.get(key, []) if t - x < FAIL_WINDOW]
    if len(recent) >= MAX_FAILS:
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
        raise HTTPException(401, "E-poçt (istifadəçi adı) və ya parol səhvdir")
    FAILED.pop(key, None)
    token = new_session(con, u["id"])
    con.commit()
    con.close()
    return {"token": token}


def send_email(to, subject, body):
    """Məktub göndərir. SMTP qurulmayıbsa, konsola yazır (demo). Uğurludursa True."""
    if not SMTP_HOST:
        print(f"[POÇT DEMO] {to}: {subject}\n{body}", flush=True)
        return False
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, SMTP_FROM, to
    msg.set_content(body)
    try:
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
        return True
    except Exception as e:  # tələbəyə ətraflı xəta göstərmirik
        print(f"[POÇT XƏTA] {to}: {e}", flush=True)
        return False


def _code_hash(salt, code):
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


SENT = {}   # e-poçt → kod sorğularının vaxtları (yaddaşda)
EMAIL_RX = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@app.get("/api/register-info")
def register_info():
    return {"mode": lms.LMS_MODE, "domain": lms.BSU_DOMAIN if lms.LMS_MODE == "production" else "",
            "code_ttl_min": CODE_TTL_MIN, "resend_sec": CODE_RESEND_SEC}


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
    if not sent and lms.LMS_MODE == "mock":
        out["demo_code"] = code   # poçt serveri qurulmayıb: yalnız demo rejimində ekranda göstərilir
        out["message"] = "Demo rejimi: poçt serveri qurulmayıb, kod aşağıda göstərilir."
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
    con = db()
    u = _student_by_any_email(con, email)
    if u:
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(8)
        expires = (dt.datetime.now() + dt.timedelta(minutes=CODE_TTL_MIN)).isoformat(timespec="seconds")
        con.execute("INSERT OR REPLACE INTO email_codes(email,salt,code_hash,expires_at,tries,created_at) VALUES (?,?,?,?,0,?)",
                    ("reset:" + email, salt, _code_hash(salt, code), expires, now()))
        con.commit()
        sent = send_email(email, "Lumen: parolun yenilənməsi",
                          f"Salam,\n\nParolunuzu yeniləmək üçün kod: {code}\n\nKod {CODE_TTL_MIN} dəqiqə etibarlıdır. "
                          "Bunu siz istəməmisinizsə, məktubu nəzərə almayın: parolunuz dəyişməyəcək.\n")
        if not sent and lms.LMS_MODE == "mock":
            out["demo_code"] = code
            out["message"] = "Demo rejimi: poçt serveri qurulmayıb, kod aşağıda göstərilir."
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
    FAILED.pop(email, None)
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
    con.close()
    return rows


@app.post("/api/requests/analyze")
def analyze(body: AnalyzeIn, user=Depends(need("student"))):
    """Müraciəti AI ilə təhlil edir, amma HƏLƏ saxlamır: tələbə əvvəlcə təsdiq etməlidir."""
    text = body.text.strip()
    if len(text) < 5:
        raise HTTPException(400, "Müraciət çox qısadır")
    res = llm.analyze(text)
    con = db()
    if res["confidence"] < MIN_CONFIDENCE and res["category"] not in CONFIDENTIAL:
        res["department"] = GENERAL_DEPT
    else:
        res["department"] = con.execute("""SELECT d.name FROM routing r JOIN departments d ON d.id=r.department_id
                                           WHERE r.category=?""", (res["category"],)).fetchone()["name"]
    con.close()
    res["category_label"] = llm.CATEGORY_NAMES.get(res["category"], res["category"])
    if res.get("crisis"):
        res["crisis_contacts"] = CRISIS_CONTACTS
    return res


@app.post("/api/requests")
def create(body: CreateIn, user=Depends(need("student"))):
    con = db()
    category = body.category if body.category in llm.CATEGORIES else "diger"
    priority = "yüksək" if llm.is_safety(body.text) else body.priority  # brauzer bunu aşağı sala bilməz
    if category in CONFIDENTIAL:
        did = con.execute("SELECT department_id FROM routing WHERE category=?", (category,)).fetchone()[0]
        note = "Məxfi müraciət birbaşa psixoloji yardım sektoruna göndərildi"
    elif body.confidence < MIN_CONFIDENCE:
        did = dept_id(con, GENERAL_DEPT)
        note = f"AI əmin deyil ({body.confidence:.0%}), ümumi qəbula göndərildi"
    else:
        did = con.execute("SELECT department_id FROM routing WHERE category=?", (category,)).fetchone()[0]
        note = f"AI tərəfindən avtomatik yönləndirildi (əminlik {body.confidence:.0%})"
    t = now()
    cur = con.execute(
        "INSERT INTO requests(student_id,text,summary,category,priority,confidence,department_id,status,engine,"
        "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (user["id"], body.text.strip(), body.summary, category, priority, body.confidence, did,
         "Yönləndirildi", body.engine, t, t))
    rid = cur.lastrowid
    add_history(con, rid, "Qəbul edildi", "Tələbə müraciəti təsdiqlədi", user["full_name"])
    add_history(con, rid, "Yönləndirildi", note, "Sistem")
    con.commit()
    out = request_row(con, rid)
    con.close()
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
    for r in con.execute(q, args):
        d = dict(r)
        d["overdue"] = is_overdue(d)
        rows.append(redact(user, d))
    con.close()
    return rows


@app.get("/api/requests/{rid}")
def get_request(rid: int, user=Depends(current_user)):
    con = db()
    r = request_row(con, rid)
    con.close()
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciətə baxmaq icazəniz yoxdur")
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
    return redact(user, out)


@app.post("/api/requests/{rid}/answer")
def answer(rid: int, body: AnswerIn, user=Depends(need("staff", "admin"))):
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciət sizin şöbəyə aid deyil")
    deny_admin_on_confidential(user, r)
    t = now()
    con.execute("UPDATE requests SET status='Cavablandı', answer=?, answered_at=?, updated_at=? WHERE id=?",
                (body.answer.strip(), t, t, rid))
    add_history(con, rid, "Cavablandı", "Cavab göndərildi", user["full_name"])
    con.commit()
    out = request_row(con, rid)
    con.close()
    return redact(user, out)


@app.post("/api/requests/{rid}/forward")
def forward(rid: int, body: ForwardIn, user=Depends(need("staff", "admin"))):
    con = db()
    r = request_row(con, rid)
    if not can_see(user, r):
        raise HTTPException(403, "Bu müraciət sizin şöbəyə aid deyil")
    deny_admin_on_confidential(user, r)
    target = con.execute("SELECT name FROM departments WHERE id=?", (body.department_id,)).fetchone()
    if not target:
        con.close()
        raise HTTPException(400, "Şöbə tapılmadı")
    if target["name"] == r["department"]:
        con.close()
        raise HTTPException(400, "Müraciət artıq bu şöbədədir.")
    con.execute("UPDATE requests SET department_id=?, status='Yönləndirildi', updated_at=? WHERE id=?",
                (body.department_id, now(), rid))
    add_history(con, rid, "Yönləndirildi", f"{r['department']} → {target['name']}. {body.note}".strip(),
                user["full_name"])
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
    if r.get("category") in CONFIDENTIAL:
        return {"draft": "Hörmətli tələbə, müraciətiniz üçün təşəkkür edirik. Sizinlə məxfi görüş təyin etmək "
                         "istəyirik: sizə uyğun gün və saatı yazın. Hörmətlə, Psixoloji yardım sektoru."}
    import knowledge
    facts = knowledge.search(r["text"] + " " + (r["summary"] or ""), r.get("category"))
    first = (r.get("student") or "").split()
    ctx = {"name": first[0] if first else "tələbə", "no": rid, "due": r.get("due_at") or "",
           "doc": llm.doc_hint(r["text"], r.get("category")),
           "student": ", ".join(str(x) for x in [r.get("specialty"), f"{r['course']}-cü kurs" if r.get("course") else None,
                                                 r.get("level"), r.get("study_form")] if x) or "-"}
    text, used = None, False
    if llm.GEMINI_KEY or llm.OPENROUTER_KEY:
        text, used = llm.draft_answer(r["text"], r["summary"], r["department"], facts, ctx)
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
    con.execute("UPDATE requests SET status='İcrada', updated_at=?, sla_from=? WHERE id=?", (t, t, rid))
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
    overdue = [{"id": r["id"], "summary": "Məxfi müraciət" if r["category"] in CONFIDENTIAL else r["summary"],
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
            "faq_shown": fb["n"], "faq_resolved": fb["ok"]}


@app.get("/api/radar")
def radar_view(user=Depends(need("admin"))):
    """Son 24 saatda oxşar müraciətlərin qrupları (mümkün insidentlər). Bazaya yazmır."""
    from radar import find_clusters
    rows = [r for r in list_requests(user=user) if r["category"] not in CONFIDENTIAL]
    return find_clusters(rows, hours=24, min_size=3)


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


@app.post("/api/ask")
def ask_lumen(body: AskIn, user=Depends(need("student"))):
    """Lumen AI: məlumat sualına rəsmi mənbə ilə dərhal cavab verir, şəxsi problemi müraciət axınına yönləndirir."""
    import knowledge
    text = body.text
    facts = knowledge.search(text, None, k=4) + [SYSTEM_CHUNK]
    ai = bool(llm.GEMINI_KEY or llm.OPENROUTER_KEY)
    res = llm.ask_lumen(text, facts, body.history, use_ai=ai)
    cat = llm.keyword_analyze(text)["category"]
    out = {"intent": res["intent"], "answer": "", "sources": [], "complete": True,
           "dept": ROUTING.get(cat, GENERAL_DEPT), "engine": res.get("engine")}
    if res["intent"] == "elaqesiz":
        out["answer"] = ("Mən BDU ilə bağlı suallara və müraciətlərə kömək edirəm: ödənişlər, sənədlər, yataqxana, "
                         "kitabxana, imtahanlar və s. Universitetlə bağlı sualınızı yazın.")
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
    return out


@app.get("/api/ai-status")
def ai_status():
    return {"gemini": bool(llm.GEMINI_KEY), "openrouter": bool(llm.OPENROUTER_KEY)}


# ---------------- Frontend ----------------
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")


APP_VERSION = "v14"


@app.get("/")
def index():
    # brauzer köhnə səhifəni yaddaşdan göstərməsin
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"),
                        headers={"Cache-Control": "no-store"})


@app.get("/api/version")
def version():
    return {"version": APP_VERSION}
