"""BDU tələbə müraciətləri: backend (FastAPI + SQLite).

İşə salmaq:  uvicorn app:app --reload   →  http://127.0.0.1:8000
"""
import datetime as dt
import hashlib
import os
import secrets
import sqlite3
from typing import Optional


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
from pydantic import BaseModel  # noqa: E402

import llm  # noqa: E402

DB = os.environ.get("DB_PATH", "bdu.db")
STATUSES = ["Qəbul edildi", "Yönləndirildi", "İcrada", "Cavablandı", "Bağlandı"]
OPEN_STATUSES = ("Qəbul edildi", "Yönləndirildi", "İcrada")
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
]
ROUTING = {
    "teqaud_odenis": "Maliyyə şöbəsi", "arayis_sened": "Dekanlıq", "ders_davamiyyet": "Dekanlıq",
    "imtahan_qiymet": "Tədrisin təşkili və idarə olunması Mərkəzi", "yataqxana": "Yataqxana idarəsi", "kitabxana": "Elmi Kitabxana",
    "texniki": "İnformasiya Texnologiyaları Mərkəzi", "beynelxalq": "Beynəlxalq əlaqələr şöbəsi",
    "psixoloji_yardim": "Psixoloji yardım sektoru", "elm_innovasiya": "Elmi fəaliyyətin təşkili və innovasiyalar Mərkəzi",
    "xarici_telebe": "Xarici tələbələrlə iş şöbəsi",
    "gencler_siyaseti": "Humanitar məsələlər və gənclər siyasəti şöbəsi",
    "medeniyyet": "Mədəniyyət-yaradıcılıq Mərkəzi", "idman": "İdman-Sağlamlıq Mərkəzi",
    "diger": GENERAL_DEPT,
}
# (istifadəçi adı, parol, ad soyad, rol, şöbə, fakültə)
USERS = [
    ("telebe", "1234", "Aysel Məmmədova", "student", None, "Tətbiqi riyaziyyat və kibernetika"),
    ("telebe2", "1234", "Murad Həsənov", "student", None, "Fizika"),
    ("maliyye", "1234", "Nigar Əliyeva", "staff", "Maliyyə şöbəsi", None),
    ("dekanliq", "1234", "Rauf Quliyev", "staff", "Dekanlıq", None),
    ("tedris", "1234", "Leyla Kərimova", "staff", "Tədrisin təşkili və idarə olunması Mərkəzi", None),
    ("qebul", "1234", "Elvin Babayev", "staff", GENERAL_DEPT, None),
    ("psixoloq", "1234", "Günay Rəhimova", "staff", "Psixoloji yardım sektoru", None),
    ("admin", "1234", "Tədris prorektoru (demo)", "admin", None, None),
]


# ---------------- Baza ----------------
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def now(days_ago=0, hours_ago=0):
    t = dt.datetime.now() - dt.timedelta(days=days_ago, hours=hours_ago)
    return t.isoformat(timespec="seconds")


def hash_pw(pw):
    # Demo üçün PBKDF2. Real tətbiqdə hər istifadəçiyə ayrıca salt və ya universitetin SSO sistemi.
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), b"bdu-hackathon", 100_000).hex()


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
    CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, request_id INTEGER, status TEXT, note TEXT,
        actor TEXT, at TEXT);
    """)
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
    row = con.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?", (token,)).fetchone()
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
    r = con.execute("""SELECT r.*, d.name AS department, u.full_name AS student, u.faculty
                       FROM requests r JOIN departments d ON d.id=r.department_id
                       JOIN users u ON u.id=r.student_id WHERE r.id=?""", (rid,)).fetchone()
    if not r:
        raise HTTPException(404, "Müraciət tapılmadı")
    out = dict(r)
    out["history"] = [dict(h) for h in con.execute(
        "SELECT status, note, actor, at FROM history WHERE request_id=? ORDER BY id", (rid,))]
    out["overdue"] = is_overdue(out)
    out["forwards"] = forward_counts(con).get(rid, 0)
    return out


def forward_counts(con):
    """Hər müraciət neçə dəfə başqa şöbəyə ötürülüb ("ping-pong"). Sistemin ilk yönləndirməsi sayılmır."""
    rows = con.execute("""SELECT request_id, COUNT(*) AS n FROM history
                          WHERE status='Yönləndirildi' AND actor<>'Sistem' GROUP BY request_id""")
    return {r["request_id"]: r["n"] for r in rows}


def is_overdue(r):
    return r["status"] in OPEN_STATUSES and \
        dt.datetime.fromisoformat(r["created_at"]) < dt.datetime.now() - dt.timedelta(days=SLA_DAYS)


CONFIDENTIAL = {"psixoloji_yardim"}   # mətni yalnız tələbənin özü və aidiyyəti şöbə görür
HIDDEN = "🔒 Məxfi müraciət: məzmunu yalnız psixoloji yardım sektoru görür"


def redact(user, r):
    """Rəhbərlik məxfi müraciətin yalnız statusunu və vaxtlarını görür, məzmununu yox."""
    r["confidential"] = r.get("category") in CONFIDENTIAL
    if r["confidential"] and user["role"] == "admin":
        r.update(text=HIDDEN, summary="Məxfi müraciət", answer=None, student="Məxfi", faculty=None)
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


class AnalyzeIn(BaseModel):
    text: str


class CreateIn(BaseModel):
    text: str
    summary: str
    category: str
    priority: str
    confidence: float
    engine: Optional[str] = None


class StatusIn(BaseModel):
    status: str
    note: str = ""


class AnswerIn(BaseModel):
    answer: str


class ForwardIn(BaseModel):
    department_id: int
    note: str = ""


# ---------------- API ----------------
@app.post("/api/login")
def login(body: Login):
    con = db()
    u = con.execute("SELECT * FROM users WHERE username=? AND password=?",
                    (body.username.strip(), hash_pw(body.password))).fetchone()
    if not u:
        con.close()
        raise HTTPException(401, "İstifadəçi adı və ya parol səhvdir")
    token = secrets.token_hex(16)
    con.execute("INSERT INTO sessions VALUES (?,?)", (token, u["id"]))
    con.commit()
    con.close()
    return {"token": token}


@app.get("/api/me")
def me(user=Depends(current_user)):
    con = db()
    dname = None
    if user["department_id"]:
        dname = con.execute("SELECT name FROM departments WHERE id=?", (user["department_id"],)).fetchone()["name"]
    con.close()
    return {"id": user["id"], "full_name": user["full_name"], "role": user["role"],
            "department": dname, "faculty": user["faculty"]}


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
    if res["confidence"] < MIN_CONFIDENCE:
        res["department"] = GENERAL_DEPT
    else:
        res["department"] = con.execute("""SELECT d.name FROM routing r JOIN departments d ON d.id=r.department_id
                                           WHERE r.category=?""", (res["category"],)).fetchone()["name"]
    con.close()
    res["category_label"] = llm.CATEGORIES[res["category"]]
    return res


@app.post("/api/requests")
def create(body: CreateIn, user=Depends(need("student"))):
    con = db()
    category = body.category if body.category in llm.CATEGORIES else "diger"
    if body.confidence < MIN_CONFIDENCE:
        did = dept_id(con, GENERAL_DEPT)
        note = f"AI əmin deyil ({body.confidence:.0%}), ümumi qəbula göndərildi"
    else:
        did = con.execute("SELECT department_id FROM routing WHERE category=?", (category,)).fetchone()[0]
        note = f"AI tərəfindən avtomatik yönləndirildi (əminlik {body.confidence:.0%})"
    t = now()
    cur = con.execute(
        "INSERT INTO requests(student_id,text,summary,category,priority,confidence,department_id,status,engine,"
        "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (user["id"], body.text.strip(), body.summary, category, body.priority, body.confidence, did,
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
    deny_admin_on_confidential(user, r)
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
    target = con.execute("SELECT name FROM departments WHERE id=?", (body.department_id,)).fetchone()
    if not target:
        raise HTTPException(400, "Şöbə tapılmadı")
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
    return {"draft": llm.draft_answer(r["text"], r["summary"], r["department"])}


@app.get("/api/stats")
def stats(user=Depends(need("admin"))):
    con = db()
    rows = [dict(r) for r in con.execute(
        "SELECT r.*, d.name AS department FROM requests r JOIN departments d ON d.id=r.department_id")]
    fw = forward_counts(con)
    con.close()
    forwards = [fw.get(r["id"], 0) for r in rows]
    by_status = {s: 0 for s in STATUSES}
    by_dept, by_cat, hours = {}, {}, []
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        by_dept[r["department"]] = by_dept.get(r["department"], 0) + 1
        by_cat[llm.CATEGORIES.get(r["category"], r["category"])] = by_cat.get(
            llm.CATEGORIES.get(r["category"], r["category"]), 0) + 1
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
            "max_forwards": max(forwards) if forwards else 0}


@app.get("/api/radar")
def radar_view(user=Depends(need("admin"))):
    """Son 24 saatda oxşar müraciətlərin qrupları (mümkün insidentlər). Bazaya yazmır."""
    from radar import find_clusters
    rows = [r for r in list_requests(user=user) if r["category"] not in CONFIDENTIAL]
    return find_clusters(rows, hours=24, min_size=3)


@app.get("/api/ai-status")
def ai_status():
    return {"gemini": bool(llm.GEMINI_KEY), "openrouter": bool(llm.OPENROUTER_KEY)}


# ---------------- Frontend ----------------
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))