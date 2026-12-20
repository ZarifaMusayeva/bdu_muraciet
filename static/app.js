const initials = (n) => (n || "").trim().split(/\s+/).map((x) => x[0]).slice(0, 2).join("").toLocaleUpperCase("az");
// BDU müraciətlər: sadə frontend (framework-süz)
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (iso) => iso ? new Date(iso).toLocaleString("az-AZ", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";

let TOKEN = null;
try { TOKEN = localStorage.getItem("bdu_token"); } catch (e) {}
let ME = null, DEPTS = [], CURRENT = null, PENDING = null;

// Xəta mesajı: backend-in Azərbaycan dilindəki mesajı varsa o, yoxsa ümumi mesaj
const HTTP_ERR = {
  401: "Sessiyanın vaxtı bitib. Yenidən daxil olun.",
  403: "Bu əməliyyat üçün icazəniz yoxdur.",
  404: "Axtardığınız məlumat tapılmadı.",
  422: "Daxil edilən məlumat düzgün deyil.",
  500: "Serverdə xəta baş verdi. Bir az sonra yenidən cəhd edin.",
};
async function api(path, method = "GET", body) {
  let res;
  try {
    res = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json", "X-Lang": (window.I18N && I18N.lang) || "az",
                 ...(TOKEN ? { Authorization: "Bearer " + TOKEN } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (e) { throw new Error("Serverlə əlaqə qurulmadı. İnternetinizi yoxlayıb yenidən cəhd edin."); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = typeof data.detail === "string" ? data.detail : (HTTP_ERR[res.status] || "Xəta baş verdi (" + res.status + ").");
    const err = new Error(msg); err.status = res.status; throw err;
  }
  return data;
}

// Bildiriş (alert əvəzinə): xəta qırmızı, uğur yaşıl
let toastTimer;
function toast(msg, ok = false) {
  const t = $("toast");
  t.textContent = msg; t.className = ok ? "ok" : ""; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 5000);
}
// Tutulmamış xətaların hamısı (məs. şəbəkə kəsilsə) bir yerdə göstərilir
window.addEventListener("unhandledrejection", (e) => {
  e.preventDefault();
  const err = e.reason || {};
  if (err.status === 401 && TOKEN) return logout();
  toast(err.message || "Gözlənilməz xəta baş verdi.");
});

const STATUSES = ["Qəbul edildi", "Yönləndirildi", "İcrada", "Cavablandı", "Bağlandı"];

// 5 addımlı üfüqi status xətti: keçilmiş addımlar rəngli, cari addım vurğulu
// Azərbaycan dilində sıra şəkilçisi: 1-ci, 2-ci, 3-cü, 4-cü, 5-ci, 6-cı
function ordinal(n) {
  n = Number(n);
  const last = n % 10 || (n % 100 ? Math.floor((n % 100) / 10) * 10 : 100);
  const s = { 1: "ci", 2: "ci", 3: "cü", 4: "cü", 5: "ci", 6: "cı", 7: "ci", 8: "ci", 9: "cu", 10: "cu", 20: "ci", 30: "cu", 40: "cı", 50: "ci", 60: "cı", 70: "ci", 80: "ci", 90: "cı", 100: "cü" }[last] || "ci";
  return `${n}-${s}`;
}
// "Cavab müddəti: 22 dekabr, 3 gün qalıb" / "1 gün gecikir"
function dueLine(r) {
  if (!r.due_at || !["Qəbul edildi", "Yönləndirildi", "İcrada"].includes(r.status)) return "";
  const ms = new Date(r.due_at) - new Date(), day = 864e5;
  const left = Math.ceil(ms / day);
  const tail = ms < 0 ? `<b class="late-text">${Math.max(1, Math.ceil(-ms / day))} gün gecikir</b>` : left <= 0 ? "bu gün bitir" : `${left} gün qalıb`;
  return `<p class="due-line">Cavab müddəti: <b>${dLong(r.due_at)}</b>, ${tail}</p>`;
}

function stepper(status) {
  const cur = STATUSES.indexOf(status);
  return `<div class="stepper" role="list" aria-label="Status: ${esc(status)}, addım ${cur + 1}/${STATUSES.length}">
    ${STATUSES.map((name, i) => `
      <div class="step ${i < cur ? "done" : ""} ${i === cur ? "cur" : ""}" role="listitem">
        <div class="dot">${i < cur ? "✓" : i + 1}</div>
        <div class="lb">${esc(name)}</div>
      </div>`).join("")}
  </div>
  <div class="step-cap">Hazırda: <b>${esc(status)}</b> (${cur + 1}/${STATUSES.length})</div>`;
}

function chips(r) {
  return `<span class="chip s">${esc(r.status)}</span>
          <span class="chip p-${esc(r.priority)}">${esc(r.priority)} prioritet</span>
          <span class="chip">${esc(r.department)}</span>
          ${r.overdue ? '<span class="chip late">gecikir</span>' : ""}
          ${r.confidential ? '<span class="chip">🔒 məxfi</span>' : ""}`;
}

// ---------------- Giriş ----------------
$("loginBtn").onclick = async () => {
  $("loginErr").textContent = "";
  if (!$("lu").value.trim() || !$("lp").value) { $("loginErr").textContent = "E-poçtu (və ya istifadəçi adını) və parolu daxil edin."; return; }
  try {
    const { token } = await api("/api/login", "POST", { username: $("lu").value, password: $("lp").value });
    TOKEN = token;
    try { localStorage.setItem("bdu_token", token); } catch (e) {}
    await boot();
  } catch (e) { $("loginErr").textContent = e.message; }
};
$("lp").addEventListener("keydown", (e) => { if (e.key === "Enter") $("loginBtn").click(); });

// ---------------- Qeydiyyat və parolun yenilənməsi (e-poçta kod) ----------------
let REG_INFO = { domain: "", resend_sec: 60 };
fetch("/api/register-info").then((r) => r.json()).then((d) => {
  REG_INFO = d;
  if (d.domain) $("rEmail").placeholder = "ad.soyad@" + d.domain;
  const hint = document.querySelector("details.hint");
  if (hint) hint.hidden = !d.demo_hint;      // demo hesabları yalnız mock rejimində görünür
  if (d.demo_domain) renderDemoAccounts(d.demo_domain, d.demo_password);
}).catch(() => {});

function pane(name) {
  ["loginPane", "regPane", "resetPane"].forEach((id) => ($(id).hidden = id !== name));
  $({ loginPane: "lu", regPane: "rEmail", resetPane: "pEmail" }[name]).focus();
}
$("toReg").onclick = (e) => { e.preventDefault(); pane("regPane"); };
$("toReset").onclick = (e) => { e.preventDefault(); $("pEmail").value = $("lu").value.includes("@") ? $("lu").value.trim() : ""; pane("resetPane"); };
document.querySelectorAll(".toLogin").forEach((a) => (a.onclick = (e) => { e.preventDefault(); pane("loginPane"); }));

// "Kod göndər" düyməsi göndərişdən sonra bir müddət söndürülür
function cooldown(btn, sec) {
  btn.disabled = true;
  const label = "Kodu yenidən göndər";
  const tick = () => {
    if (sec <= 0) { btn.disabled = false; btn.textContent = label; return; }
    btn.textContent = `${label} (${sec--})`;
    setTimeout(tick, 1000);
  };
  tick();
}

// Kod istəyi: qeydiyyat və parol bərpası üçün eyni axın
async function requestCode(url, emailId, btn, msgId, stepId, errId, codeId) {
  const err = $(errId); err.textContent = "";
  const email = $(emailId).value.trim();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return (err.textContent = "E-poçt ünvanını düzgün yazın.");
  if (REG_INFO.domain && url.includes("register") && !email.toLowerCase().endsWith("@" + REG_INFO.domain))
    return (err.textContent = `Universitet e-poçtunuzu yazın (@${REG_INFO.domain}).`);
  btn.disabled = true;
  try {
    const r = await api(url, "POST", { email });
    if (r.ok === false) { err.textContent = r.message; btn.disabled = false; return; }   // məs. poçt qurulmayıb
    $(msgId).innerHTML = esc(r.message) + (r.demo_code ? ` <b class="demo-code">Demo kod: ${esc(r.demo_code)}</b>` : "")
      + (r.mail_reason ? `<br><small class="mail-reason">Səbəb: ${esc(r.mail_reason)}</small>` : "");
    $(stepId).hidden = false;
    $(codeId).focus();
    cooldown(btn, REG_INFO.resend_sec || 60);
  } catch (e) { err.textContent = e.message; btn.disabled = false; }
}

function strongPw(pw) { return pw.length >= 8 && /\d/.test(pw) && /\p{L}/u.test(pw); }

async function finish(url, body, errId, btn, okMsg) {
  const err = $(errId); err.textContent = "";
  if (!/^\d{6}$/.test(body.code)) return (err.textContent = "E-poçta gələn 6 rəqəmli kodu yazın.");
  if (!strongPw(body.password)) return (err.textContent = "Parol ən azı 8 simvol olmalı, içində hərf və rəqəm olmalıdır.");
  btn.disabled = true;
  try {
    const r = await api(url, "POST", body);
    TOKEN = r.token;
    try { localStorage.setItem("bdu_token", r.token); } catch (e) {}
    await boot();
    toast(okMsg(r), true);
  } catch (e) { err.textContent = e.message; }
  finally { btn.disabled = false; }
}

$("regSend").onclick = () => requestCode("/api/register/start", "rEmail", $("regSend"), "regMsg", "regStep2", "regErr", "rCode");
$("regBtn").onclick = () => finish("/api/register/verify",
  { email: $("rEmail").value.trim(), code: $("rCode").value.trim(), password: $("rPass").value },
  "regErr", $("regBtn"), (r) => `Xoş gəldiniz, ${r.full_name}! Məlumatlarınız LMS-dən götürüldü.`);
$("rPass").addEventListener("keydown", (e) => { if (e.key === "Enter") $("regBtn").click(); });

$("pSend").onclick = () => requestCode("/api/password/start", "pEmail", $("pSend"), "pMsg", "pStep2", "pErr", "pCode");
$("pBtn").onclick = () => finish("/api/password/reset",
  { email: $("pEmail").value.trim(), code: $("pCode").value.trim(), password: $("pPass").value },
  "pErr", $("pBtn"), () => "Parolunuz yeniləndi.");
$("pPass").addEventListener("keydown", (e) => { if (e.key === "Enter") $("pBtn").click(); });

function logout() {
  stopLive(); clearInterval(window.INBOX_TIMER);
  if (TOKEN) fetch("/api/logout", { method: "POST", headers: { Authorization: "Bearer " + TOKEN } }).catch(() => {});
  TOKEN = null;
  try { localStorage.removeItem("bdu_token"); } catch (e) {}
  location.reload();
}

async function boot() {
  try { ME = await api("/api/me"); } catch (e) { TOKEN = null; return show("login"); }
  DEPTS = await api("/api/departments");
  const roleName = { student: "Tələbə", staff: ME.department, admin: (ME.department || "Rəhbərlik") + ", admin" }[ME.role];
  if (ME.role === "student") {
    // dizayndakı kimi: zəng, dil, baş hərflərlə avatar və menyu
    $("who").innerHTML = `
      <div class="menu"><button type="button" class="bell" id="bellBtn" aria-label="Bildirişlər" aria-expanded="false"><svg class="i" viewBox="0 0 24 24"><path d="M6 17V11a6 6 0 0 1 12 0v6l2 2H4z"/><path d="M10 21a2 2 0 0 0 4 0"/></svg><span class="dot" id="bellDot" hidden></span></button>
        <div class="menu-list notif-list" id="notifList" hidden></div></div>
      <button type="button" class="theme-btn" onclick="toggleTheme()" aria-label="Qaranlıq / işıqlı rejim" title="Qaranlıq / işıqlı rejim"><svg class="i sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg><svg class="i moon" viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg></button>
      <select class="lang lang-sel" aria-label="Dil / Language"><option value="az">AZ</option><option value="en">EN</option><option value="ru">RU</option></select>
      <div class="menu"><button class="avatar" id="avatarBtn" aria-haspopup="true" aria-expanded="false" title="${esc(ME.full_name)}">${esc(initials(ME.full_name))}</button>
        <div class="menu-list" id="menuList" hidden><div class="menu-name">${esc(ME.full_name)}<small>${esc(ME.faculty || "Tələbə")}</small></div>
          <a href="#" data-view="mine">Müraciətlərim</a><a href="#" data-view="help">Kömək</a><button onclick="pwDialog()">Parolu dəyiş</button><button onclick="logout()">Çıxış</button></div></div>`;
    $("avatarBtn").onclick = (e) => { e.stopPropagation(); const m = $("menuList"); m.hidden = !m.hidden; $("avatarBtn").setAttribute("aria-expanded", String(!m.hidden)); };
    $("bellBtn").onclick = (e) => { e.stopPropagation(); toggleNotifs(); };
    document.addEventListener("click", (e) => {
      if ($("menuList")) $("menuList").hidden = true;
      if ($("notifList") && !e.target.closest("#notifList")) $("notifList").hidden = true;
    });
  } else {
    $("who").innerHTML = `<span class="who-name" data-noi18n>${esc(ME.full_name)} <span class="role">${esc(roleName)}</span></span>
      <button type="button" class="theme-btn" onclick="toggleTheme()" aria-label="Qaranlıq / işıqlı rejim" title="Qaranlıq / işıqlı rejim"><svg class="i sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg><svg class="i moon" viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg></button>
      <select class="lang lang-sel" aria-label="Dil / Language"><option value="az">AZ</option><option value="en">EN</option><option value="ru">RU</option></select>
      <button class="btn-out" onclick="pwDialog()">Parol</button>
      <button class="btn-out" onclick="logout()">Çıxış</button>`;
  }
  show(ME.role);
  if (ME.role === "student") {
    const first = (ME.full_name || "").trim().split(/\s+/)[0];
    $("hello").textContent = first ? `Salam, ${first}!` : "Salam!";
    const bits = [ME.faculty, ME.specialty, ME.course ? ordinal(ME.course) + " kurs" : ""].filter(Boolean);
    if (bits.length) { $("profileLine").textContent = bits.join(" · "); $("profileLine").hidden = false; }
    $("stuNav").hidden = false;
    view("home");
    loadMine();
  }
  if (ME.role === "staff") {
    $("inboxTitle").textContent = ME.department + ": müraciətlər"; loadInbox();
    // yeni təcili mesajlar siyahıda görünsün (səhifə açıq olanda, 20 saniyədən bir)
    clearInterval(window.INBOX_TIMER);
    window.INBOX_TIMER = setInterval(() => { if (!document.hidden && TOKEN && ME && ME.role === "staff") loadInbox().catch(() => {}); }, 20000);
  }
  if (ME.role === "admin") loadAdmin();
}

// ---------- Müraciəti izləmə: 5 mərhələ, tarixlər, cavabdeh şəxs ----------
const STEPS = [
  { s: "Qəbul edildi", d: "Müraciət qeydə alındı", p: 20, ic: '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>' },
  { s: "Yönləndirildi", d: "Aidiyyəti şöbəyə ötürüldü", p: 45, ic: '<path d="M5 20v-6a4 4 0 0 1 4-4h10"/><path d="m15 5 4 5-4 5"/>' },
  { s: "İcrada", d: "Məsələ üzrə araşdırma və iş aparılır", p: 70, ic: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/>' },
  { s: "Cavablandı", d: "Yekun rəy və ya həll təqdim olundu", p: 90, ic: '<path d="M4 5h16v11H9l-5 4z"/><path d="M10 9 8 11l2 2M8 11h6"/>' },
  { s: "Bağlandı", d: "Müraciət tamamlandı", p: 100, ic: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4h6v3H9zM9 14l2 2 4-4"/>' },
];
const AYLAR = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avqust", "sentyabr", "oktyabr", "noyabr", "dekabr"];
const AY3 = ["Yan", "Fev", "Mar", "Apr", "May", "İyn", "İyl", "Avq", "Sen", "Okt", "Noy", "Dek"];
const dShort = (iso) => { const d = new Date(iso); return d.getDate() + " " + AY3[d.getMonth()]; };
const dLong = (iso) => { const d = new Date(iso); return d.getDate() + " " + AYLAR[d.getMonth()] + " " + d.getFullYear(); };
const dTime = (iso) => { const d = new Date(iso); return dLong(iso) + ", " + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); };
let MINE = [], TRK = null, TRK_SEL = 0;

// "Siz bu müraciəti göndərmək istəyirsiniz: ..." kimi xülasədən qısa başlıq
const shortSummary = (r) => (r.summary_user || r.summary || "").split("\n")[0].replace(/^Siz bu müraciəti göndərmək istəyirsiniz:\s*/, "").replace(/^Siz\s+/, "");

let TRK_WANT = null;   // view("mine", id): hansı müraciət açılsın
function renderPicker() {
  const has = MINE.length > 0;
  $("trkBody").hidden = !has;
  $("trkNum").textContent = "";
  $("trkPicker").innerHTML = has ? MINE.map((r) => `<button type="button" role="tab" class="pick" data-id="${r.id}"
      aria-selected="${TRK && TRK.id === r.id}"><b>№${r.id}</b> ${r.chat_unread ? `<span class="unread" title="Yeni mesaj">${r.chat_unread}</span> ` : ""}${esc(shortSummary(r))}</button>`).join("")
    : MINE_EMPTY;
  const want = TRK_WANT || (TRK && TRK.id);
  TRK_WANT = null;
  if (has && !$("vMine").hidden) openTrack(MINE.some((r) => r.id === want) ? want : MINE[0].id);
}
$("trkPicker").addEventListener("click", (e) => { const b = e.target.closest(".pick"); if (b) openTrack(+b.dataset.id); });

async function openTrack(id) {
  try { TRK = await api("/api/requests/" + id); } catch (e) { return toast(e.message); }
  TRK_SEL = Math.max(0, STEPS.findIndex((x) => x.s === TRK.status));
  document.querySelectorAll("#trkPicker .pick").forEach((b) => b.setAttribute("aria-selected", String(+b.dataset.id === id)));
  $("trkNum").textContent = "Müraciət №" + TRK.id + " · " + TRK.department;
  const last = TRK.history.length ? TRK.history[TRK.history.length - 1].at : TRK.updated_at;
  $("trkUpd").textContent = "Yenilənmə: " + dTime(last);
  renderTrack();
}

function renderTrack() {
  const now = Math.max(0, STEPS.findIndex((x) => x.s === TRK.status));
  const closed = TRK.status === "Bağlandı";
  const dateOf = (st) => { const h = TRK.history.filter((x) => x.status === st.s); return h.length ? dShort(h[h.length - 1].at) : ""; };
  $("trkSteps").style.setProperty("--fill", (now / (STEPS.length - 1) * 100) + "%");
  $("trkSteps").innerHTML = STEPS.map((x, i) => `
    <li class="tstep ${i < now || (closed && i === now) ? "done" : i === now ? "now" : ""}">
      <button type="button" data-i="${i}" ${i === TRK_SEL ? 'aria-current="step"' : ""}>
        <span class="ico"><svg viewBox="0 0 24 24">${x.ic}</svg></span>
        <span class="tx"><b>${x.s}</b><small>${x.d}</small></span><time>${dateOf(x)}</time>
      </button></li>`).join("");
  const st = STEPS[TRK_SEL];
  const state = TRK_SEL < now || (closed && TRK_SEL === now) ? "Tamamlandı" : TRK_SEL === now ? "Davam edir" : "Gözlənilir";
  const ev = TRK.history.filter((x) => x.status === st.s).pop();
  const note = ev && ev.note ? ev.note : (TRK_SEL <= now ? st.d + "." : "Bu mərhələyə hələ çatılmayıb.");
  const staff = [...TRK.history].reverse().find((x) => !["Sistem", "Tələbə", TRK.student].includes(x.actor) && x.status !== "Qəbul edildi");
  const pct = STEPS[now].p;
  $("trkDetail").innerHTML = `
    <h3>${st.s}</h3>
    <dl><dt>Status</dt><dd class="state-${state === "Tamamlandı" ? "ok" : state === "Davam edir" ? "now" : "wait"}">${state}</dd>
    <dt>Təfərrüatlar</dt><dd>${esc(note)}</dd></dl>
    <div class="prog"><span>Ümumi irəliləyiş</span><span>${pct}%</span></div>
    <div class="pbar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><i style="width:${pct}%"></i></div>
    ${closed || TRK.status === "Cavablandı" ? "" : `<dl><dt>Gözlənilən tamamlanma</dt><dd>${dLong(TRK.due_at)}</dd></dl>`}
    ${TRK.overdue ? '<div class="late">Bu müraciət gözlənilən vaxtdan gecikir.</div>' : ""}
    ${liveBox(TRK, "trk")}
    ${TRK.answer ? `<div class="answer"><b>Cavab:</b> <span data-noi18n>${esc(TRK.answer)}</span></div>` : ""}
    ${["Cavablandı", "Bağlandı"].includes(TRK.status) ? `<div class="reopen">
      <button class="ghost" onclick="this.nextElementSibling.hidden = false; this.hidden = true">Problem həll olunmadı</button>
      <div hidden><label>Nə həll olunmadı? <textarea rows="2" id="re-${TRK.id}"></textarea></label>
      <button onclick="reopenReq(${TRK.id}, this)">Yenidən aç</button></div></div>` : ""}
    ${TRK.pending_department ? `<div class="consent"><b>Psixoloq müraciətinizi "${esc(TRK.pending_department)}" şöbəsinə ötürməyi təklif edir.</b>
      ${TRK.pending_note ? `<p data-noi18n>${esc(TRK.pending_note)}</p>` : ""}
      <p class="muted">Razı olsanız, həmin şöbə müraciətinizin mətnini görəcək. Razı olmasanız, müraciət psixoloqda qalır.</p>
      <button onclick="consent(${TRK.id}, true)">Razıyam</button> <button class="ghost" onclick="consent(${TRK.id}, false)">Razı deyiləm</button></div>` : ""}
    ${ratingBlock(TRK)}
    ${filesBlock(TRK, true)}
    <dl><dt>Əlaqə</dt></dl>
    ${(() => { const who = staff ? staff.actor : (TRK.contact || TRK.department);
      return `<div class="contact"><div class="pic">${esc(initials(who))}</div>
      <div><b>${esc(who)}</b><span>${who !== TRK.department ? esc(TRK.department) : "Cavabdeh şöbə"}</span></div></div>`; })()}`;
  startLive(TRK, "trk");
}
$("trkSteps").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { TRK_SEL = +b.dataset.i; renderTrack(); } });

// Tələbənin üç görünüşü: ana səhifə, müraciətlərim, kömək
function view(name, id) {
  if (id) TRK_WANT = id;
  for (const [k, id] of Object.entries({ home: "vHome", mine: "vMine", help: "vHelp" })) $(id).hidden = k !== name;
  document.body.dataset.page = name;
  document.querySelectorAll("#stuNav a").forEach((a) => a.toggleAttribute("aria-current", a.dataset.view === name));
  if (name === "help") loadHelp();
  if (name !== "help" && ME && ME.role === "student") loadMine();   // statuslar həmişə təzə olsun
  if (name === "home") $("reqText").focus();
  window.scrollTo({ top: 0 });
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-view], button[data-view]");
  if (a) { e.preventDefault(); view(a.dataset.view); }
});

let HELP_LOADED = false;
async function loadHelp() {
  if (HELP_LOADED) return;
  try {
    const groups = await api("/api/faq/all");
    $("helpList").innerHTML = groups.map((g) => `<h3 class="sub-h">${esc(g.topic)}</h3>` + g.items.map((x) => `
      <details class="faq-item"><summary>${esc(x.question)}</summary>
        <p>${esc(x.answer)}</p><p class="src">Mənbə: ${esc(x.source.replace("BDU rəsmi məlumatı: ", "BDU rəsmi məlumatı, ").replace(/\s*\([^)]*\)$/, ""))}</p>
      </details>`).join("")).join("");
    HELP_LOADED = true;
  } catch (e) { $("helpList").innerHTML = '<p class="muted">Suallar yüklənmədi.</p>'; }
}

// Təhlil qutusu görünəndə onun kartı da görünsün
new MutationObserver(() => { $("analysisCard").hidden = $("analysis").hidden; })
  .observe($("analysis"), { attributes: true, attributeFilter: ["hidden"] });

function show(id) {
  for (const s of ["login", "student", "staff", "admin"]) $(s).hidden = s !== id;
  document.body.dataset.mode = id;
  $("top").hidden = id === "login";
}

// ---------------- Tələbə ----------------
$("analyzeBtn").onclick = () => startRequest($("reqText").value);
// Yazı sahəsi: Enter göndərir, Shift+Enter yeni sətir; mətnə görə hündürləşir
$("reqText").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("analyzeBtn").click(); } });
$("topics").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-q]");
  if (!b) return;
  const t = $("reqText");
  const lang = document.documentElement.lang || "az";
  t.value = (lang === "en" && b.dataset.qEn) || (lang === "ru" && b.dataset.qRu) || b.dataset.q;
  t.dispatchEvent(new Event("input")); t.focus(); t.setSelectionRange(t.value.length, t.value.length);
});
$("reqText").addEventListener("input", (e) => { e.target.style.height = "auto"; e.target.style.height = Math.min(e.target.scrollHeight, 220) + "px"; });
$("newBtn").onclick = () => { $("reqText").focus(); $("reqText").scrollIntoView({ behavior: "smooth", block: "center" }); };
// Üzən "Lumen AI" düyməsi v22-də silindi: suallara ana səhifədəki axtarış sahəsi cavab verir

// ---------- FAQ: AI təhlilindən ƏVVƏL hazır cavab ----------
async function getFaq(text) {
  try {
    const r = await api("/api/faq?q=" + encodeURIComponent(text));
    return Array.isArray(r.matches) ? r.matches.slice(0, 2) : [];
  } catch (e) { return []; }   // xəta olsa FAQ-sız, birbaşa AI təhlili
}

// Lumen AI əvvəlcə ayırır: məlumat sualıdır (dərhal mənbəli cavab), şəxsi problemdir (müraciət), yoxsa əlaqəsiz.
async function askLumen(text, history) {
  try { return await api("/api/ask", "POST", { text, history: history || [] }); } catch (e) { return null; }
}

const srcLine = (r) => r.sources && r.sources.length
  ? `<p class="src">Mənbə: ${r.sources.map((s) => esc(s.title)).join(", ")}${r.sources.some((s) => s.title !== "Lumen müraciət sistemi") ? " (BDU rəsmi məlumatı)" : ""}</p>` : "";

async function startRequest(text) {
  if (text.trim().length < 5) return toast("Müraciət mətni ən azı 5 simvol olmalıdır.");
  const btn = $("analyzeBtn");
  btn.disabled = true;
  const r = await askLumen(text);
  btn.disabled = false;
  EMERG = (r && r.emergency) || null;
  if (EMERG) { analyze(text); return; }     // təhlükə: 112 dərhal göstərilir, müraciət axını davam edir
  if (r && r.service) return renderService(r.service, text);
  if (r && r.intent === "destek") return renderSupport(r, text);
  if (r && r.intent === "sual") return renderAnswer(r, text);
  if (r && r.intent === "elaqesiz") return renderOffTopic(r);
  let matches = [];
  try { matches = await getFaq(text); } catch (e) {}
  if (matches.length) renderFaq(matches, text);
  else analyze(text);
}

function renderAnswer(r, text) {
  const box = $("analysis");
  $("analysisCard").hidden = false; box.hidden = false;
  box.innerHTML = r.answer ? `<section class="faq lumen-answer" aria-labelledby="ansTitle">
      <h3 id="ansTitle" tabindex="-1"><span class="spark" aria-hidden="true"></span>Lumen AI cavabı</h3>
      <div class="faq-card"><p class="faq-a" data-noi18n>${esc(r.answer)}</p>${r.lang_note ? '<p class="src">Rəsmi cavab Azərbaycan dilindədir.</p>' : ""}${srcLine(r)}</div>
      ${r.complete ? "" : `<p class="muted">Cavab tam olmaya bilər: dəqiqləşdirmək üçün sualı müraciət kimi göndərə bilərsiniz (şöbə: ${esc(r.dept)}).</p>`}
      <button id="ansYes">Kömək etdi</button>
      <button id="ansNo" class="ghost">Yox, müraciət göndərmək istəyirəm</button>
    </section>` : `<section class="faq lumen-answer" aria-labelledby="ansTitle">
      <h3 id="ansTitle" tabindex="-1"><span class="spark" aria-hidden="true"></span>Rəsmi məlumatlarda cavab tapmadım</h3>
      <p>Bu sualı müraciət kimi göndərək: AI onu aidiyyəti şöbəyə (ehtimal ki, <b>${esc(r.dept)}</b>) yönləndirəcək və cavabı "Müraciətlərim"də görəcəksiniz.</p>
      <button id="ansNo">Sualı göndər</button>
    </section>`;
  if ($("ansYes")) $("ansYes").onclick = () => {
    api("/api/faq/feedback", "POST", { faq_id: 0, helped: true }).catch(() => {});
    $("reqText").value = ""; $("reqText").dispatchEvent(new Event("input"));
    box.innerHTML = '<div class="faq-done" role="status">Əla! Müraciət göndərilmədi, sualınız cavablandı.</div>';
  };
  $("ansNo").onclick = () => {
    if (r.answer) api("/api/faq/feedback", "POST", { faq_id: 0, helped: false }).catch(() => {});
    analyze(text);
  };
  $("ansTitle").focus();
}

// Emosional/psixoloji mesaj: dəstək sözü, əlaqə və psixoloqa məxfi müraciət (mətn xarici AI-ya getməyib)
function supportHtml(r) {
  const c = r.contacts || {};
  return `${r.crisis ? `<div class="crisis" role="alert"><b>Siz tək deyilsiniz.</b> Həyatınız təhlükədədirsə,
      indi <a href="tel:112">112</a>-yə zəng edin.</div>` : ""}
    <p data-noi18n>${esc(r.answer)}</p>
    ${c.psy_phone ? `<p class="src">BDU Psixoloji Yardım Sektoru: <a href="tel:${esc(c.psy_phone.replace(/\s/g, ""))}">${esc(c.psy_phone)}</a>,
      <a href="mailto:${esc(c.psy_email)}">${esc(c.psy_email)}</a> (${esc(c.psy_hours)})</p>` : ""}`;
}
function renderSupport(r, text) {
  $("analysisCard").hidden = false; $("analysis").hidden = false;
  $("analysis").innerHTML = `<section class="faq lumen-answer support" aria-labelledby="supTitle">
    <h3 id="supTitle" tabindex="-1"><span class="spark" aria-hidden="true"></span>Lumen AI</h3>${supportHtml(r)}
    <button id="supGo">Psixoloqa məxfi müraciət göndər</button></section>`;
  $("supGo").onclick = () => analyze(text);
  $("supTitle").focus();
}

// Onlayn xidmət (arayış, tələbə bileti): müraciətdən əvvəl tələbəyə yolu göstəririk. Link data/online_services.json-dadır.
function renderService(s, text) {
  $("analysisCard").hidden = false; $("analysis").hidden = false;
  const go = s.url && s.button ? `<a class="btn-link" href="${esc(s.url)}" target="_blank" rel="noopener" id="svcGo">${esc(s.button)}</a>` : "";
  $("analysis").innerHTML = `<section class="faq lumen-answer" aria-labelledby="svcTitle">
    <h3 id="svcTitle" tabindex="-1"><span class="spark" aria-hidden="true"></span>${esc(s.title)}</h3>
    <p>${esc(s.message)}</p>
    ${s.steps && s.steps.length ? `<ol>${s.steps.map((x) => `<li>${esc(x)}</li>`).join("")}</ol>` : ""}
    ${s.note ? `<p class="src">${esc(s.note)}</p>` : ""}
    ${s.source_url ? `<p class="src">Mənbə: <a href="${esc(s.source_url)}" target="_blank" rel="noopener">${esc(s.source || s.source_url)}</a></p>` : ""}
    ${go}
    <button class="${go ? "ghost" : ""}" id="svcReq">${s.key === "bilet" ? "Bəli, müraciət göndər" : esc(s.fallback_button || "Bu mənə uyğun deyil, müraciət göndər")}</button>
    ${s.key === "bilet" ? '<button class="ghost" id="svcOk">Bu kifayətdir</button>' : ""}</section>`;
  $("svcReq").onclick = () => analyze(text);
  if ($("svcOk")) $("svcOk").onclick = () => { $("analysis").innerHTML = '<div class="faq-done" role="status">Əla, müraciət göndərilmədi.</div>'; };
  if ($("svcGo")) $("svcGo").onclick = () => api("/api/faq/feedback", "POST", { faq_id: 0, helped: true }).catch(() => {});
  $("svcTitle").focus();
}

function renderOffTopic(r) {
  $("analysisCard").hidden = false; $("analysis").hidden = false;
  $("analysis").innerHTML = `<section class="faq lumen-answer"><h3><span class="spark" aria-hidden="true"></span>Lumen AI</h3><p data-noi18n>${esc(r.answer)}</p></section>`;
}

// ---------- Lumen AI söhbət paneli ----------
function faqFeedback(matches, helped) {
  // statistikaya yazılır; xəta olsa tələbəni narahat etmirik
  // bir tələbənin cavabı bir dəfə sayılır (ən uyğun FAQ üzrə)
  api("/api/faq/feedback", "POST", { faq_id: matches[0].id, helped }).catch(() => {});
}

function renderFaq(matches, text) {
  const box = $("analysis");
  box.hidden = false;
  box.innerHTML = `<section class="faq" aria-labelledby="faqTitle">
      <h3 id="faqTitle" tabindex="-1">Bəlkə sualınızın cavabı artıq var</h3>
      ${matches.map((m) => `<article class="faq-card">
          <div class="faq-q" data-noi18n>${esc(m.question)}</div>
          <p class="faq-a" data-noi18n>${esc(m.answer)}</p>${window.I18N && I18N.lang !== "az" ? '<p class="src">Rəsmi cavab Azərbaycan dilindədir.</p>' : ""}
          ${m.source ? `<p class="src">Mənbə: ${esc(m.source.replace("BDU rəsmi məlumatı: ", "BDU rəsmi məlumatı, ").replace(/\s*\([^)]*\)$/, ""))}</p>` : ""}
        </article>`).join("")}
      <button id="faqYes">Bəli, bu kifayətdir</button>
      <button id="faqNo" class="ghost">Xeyr, müraciət göndərmək istəyirəm</button>
    </section>`;
  $("faqYes").onclick = () => {
    faqFeedback(matches, true);
    $("reqText").value = "";
    box.innerHTML = '<div class="faq-done" role="status">Əla, müraciət göndərilmədi.</div>';
  };
  $("faqNo").onclick = () => { faqFeedback(matches, false); analyze(text); };
  $("faqTitle").focus();
}

async function analyze(text) {
  if (text.trim().length < 5) return toast("Müraciət mətni ən azı 5 simvol olmalıdır.");
  const btn = $("analyzeBtn");
  btn.disabled = true; btn.textContent = "AI oxuyur...";
  renderLoading(text);
  try {
    const a = await api("/api/requests/analyze", "POST", { text });
    if (a.offtopic) { renderOffTopic({ answer: a.message }); btn.disabled = false; btn.textContent = "Davam et"; return; }
    PENDING = { text, ...a };
    renderAnalysis();
  } catch (e) {
    // Təhlil alınmasa (məs. dəqiqəlik limit), təhlükə xəbərdarlığı yenə də ekranda qalır
    if (EMERG) { $("analysisCard").hidden = false; $("analysis").hidden = false; $("analysis").innerHTML = emergencyHtml(EMERG); }
    else $("analysis").hidden = true;
    toast(e.message);
  }
  btn.disabled = false; btn.textContent = "Davam et";
}

// AI işləyərkən: addımlar görünür, sonuncusu "düşünür" animasiyası ilə
function renderLoading(text) {
  const box = $("analysis");
  box.hidden = false;
  box.innerHTML = `<div class="flow" aria-busy="true" aria-live="polite">
      <div class="fstep"><div class="fnum">1</div><div class="fbody">
        <div class="fhead">Siz yazdınız</div><div class="ftext" data-noi18n>${esc(text)}</div></div></div>
      <div class="fstep"><div class="fnum busy">2</div><div class="fbody">
        <div class="fhead">AI belə başa düşdü</div>
        <div class="thinking"><span class="spinner"></span> AI müraciətinizi oxuyur<span class="dots"><i>.</i><i>.</i><i>.</i></span></div>
        <div class="skel"></div><div class="skel short"></div></div></div>
      <div class="fstep"><div class="fnum off">3</div><div class="fbody">
        <div class="fhead off">Hara gedəcək</div></div></div>
    </div>`;
}

function renderAnalysis() {
  const a = PENDING, box = $("analysis");
  box.hidden = false;
  const pct = Math.round((a.confidence || 0) * 100);
  const lowConf = (a.confidence || 0) < 0.6;
  const crisis = a.crisis ? `<div class="crisis" role="alert"><b>Siz tək deyilsiniz.</b> Həyatınız təhlükədədirsə,
      indi <a href="tel:112">112</a>-yə zəng edin. Müraciətiniz psixoloji yardım sektoruna məxfi şəkildə və yüksək prioritetlə gedəcək.
      ${a.crisis_contacts ? `<br>BDU Psixoloji Yardım Sektoru: <a href="tel:${esc(a.crisis_contacts.psy_phone.replace(/\s/g, ""))}">${esc(a.crisis_contacts.psy_phone)}</a>,
      <a href="mailto:${esc(a.crisis_contacts.psy_email)}">${esc(a.crisis_contacts.psy_email)}</a> (${esc(a.crisis_contacts.psy_hours)}). Xidmət pulsuz və məxfidir.` : ""}</div>` : "";
  const question = a.missing_info
    ? `<div class="q"><b>Bir sual:</b> <span data-noi18n>${esc(a.missing_info_user || a.missing_info)}</span>
         <input id="extra" placeholder="Cavabınız...">
         <button class="ghost" onclick="addInfo()">Əlavə et və yenidən oxu</button></div>`
    : "";
  const emerg = a.emergency || EMERG;
  const emergBox = emerg ? emergencyHtml(emerg) : "";
  const ethics = a.ethics ? `<div class="ethics-note" role="note"><b>Məxfi şikayət.</b> Bu müraciət dekanlığa yox, məxfi qaydada
      <b>Etika komissiyasına</b> gedəcək. Şikayət etdiyiniz şəxs və dekanlıq mətni görmür.</div>` : "";
  box.innerHTML = emergBox + crisis + ethics + `<div class="flow">
      <div class="fstep"><div class="fnum">1</div><div class="fbody">
        <div class="fhead">Siz yazdınız</div>
        <div class="ftext" data-noi18n>${esc(a.text)}</div></div></div>

      <div class="fstep"><div class="fnum">2</div><div class="fbody">
        <div class="fhead">AI belə başa düşdü</div>
        <p class="fsum" data-noi18n>${esc(a.summary_user || a.summary)}</p>
        <div class="meta">
          <span class="chip">${esc(a.category_label)}</span>
          <span class="chip p-${esc(a.priority)}">${esc(a.priority)} prioritet</span>
          <span class="chip">AI əminliyi: ${pct}%</span>
        </div>
        ${a.parts && a.parts.length > 1 ? `<div class="parts"><b>Müraciətdə ${a.parts.length} ayrı məsələ var, hər biri ayrıca yoxlanacaq:</b>
            <ol>${a.parts.map((p) => `<li>${esc(p)}</li>`).join("")}</ol></div>` : ""}
        ${a.also && a.also.length ? `<div class="also"><b>Mətndə başqa şöbəyə aid məsələ də var:</b>
            ${a.also.map((x, i) => `<label class="also-item"><input type="checkbox" data-i="${i}" checked>
              "${esc(x.text.length > 90 ? x.text.slice(0, 90) + "..." : x.text)}" → ayrıca müraciət: <b>${esc(x.department)}</b></label>`).join("")}</div>` : ""}
        ${a.injection ? '<div class="muted">Mətndə AI-ya göstəriş vermə cəhdi aşkarlandı: kateqoriya və prioritet qaydalarla təyin olundu.</div>' : ""}
        ${a.doc_hint ? `<div class="doc-hint"><b>Hazır saxlayın:</b> ${esc(a.doc_hint)}. Şöbə bunu sizdən istəyə bilər.</div>` : ""}
        ${question}</div></div>

      <div class="fstep"><div class="fnum go">3</div><div class="fbody">
        <div class="fhead">Hara gedəcək</div>
        <div class="dest" id="destName">${esc(a.department)}</div>
        ${lowConf ? '<div class="muted">AI tam əmin deyil, ona görə əməkdaş müraciətinizi oxuyub doğru şöbəyə yönləndirəcək.</div>' : ""}
        <button onclick="confirmReq(this)">Bəli, düzgündür, göndər</button>
        <button class="ghost" onclick="editReq()">Mətni düzəlt</button>
        ${a.crisis || a.category === "psixoloji_yardim" ? "" : `<button class="ghost" onclick="pickCategory()">Şöbə səhvdir</button>
        <div id="catPick" class="cat-pick" hidden><label>Müraciətiniz nə haqdadır?
          <select id="catSel"></select></label><p class="muted">Seçdiyiniz mövzunun şöbəsinə birbaşa gedəcək.</p></div>`}
        <div class="muted engine-note">${engineNote(a.engine)}</div></div></div>
    </div>`;
}

function addInfo() {
  const extra = $("extra").value.trim();
  if (!extra) return;
  const text = PENDING.text + "\n(Əlavə məlumat: " + PENDING.missing_info + " " + extra + ")";
  $("reqText").value = text;
  analyze(text);
}

async function consent(id, accept) {
  try {
    await api(`/api/requests/${id}/consent`, "POST", { accept });
    toast(accept ? "Razılığınız qeydə alındı: müraciət ötürüldü." : "Müraciət psixoloqda qaldı.", true);
    openTrack(id);
  } catch (e) { toast(e.message); }
}

// ---------- Bildirişlər ----------
let NOTIFS = [];
const seenAt = () => { try { return localStorage.getItem("notifSeen:" + ME.id) || ""; } catch (e) { return ""; } };
async function loadNotifs() {
  try { NOTIFS = await api("/api/notifications"); } catch (e) { NOTIFS = []; }
  if ($("bellDot")) $("bellDot").hidden = !NOTIFS.some((n) => n.at > seenAt());
}
function toggleNotifs() {
  const box = $("notifList");
  if (!box.hidden) { box.hidden = true; return; }
  const seen = seenAt();
  box.innerHTML = `<div class="menu-name">Bildirişlər</div>` + (NOTIFS.length ? NOTIFS.slice(0, 10).map((n) => `
    <button type="button" class="notif ${n.at > seen ? "new" : ""}" onclick="view('mine', ${n.request_id})">
      <b>№${n.request_id} · ${esc(n.status)}</b><span>${esc(n.note || n.department)}</span><time>${dShort(n.at)}</time></button>`).join("")
    : '<p class="muted notif-empty">Hələ bildiriş yoxdur.</p>');
  box.hidden = false;
  $("bellBtn").setAttribute("aria-expanded", "true");
  try { if (NOTIFS[0]) localStorage.setItem("notifSeen:" + ME.id, NOTIFS[0].at); } catch (e) {}
  $("bellDot").hidden = true;
}

// ---------- Sənədlər ----------
const kb = (n) => n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
function filesBlock(r, student) {
  const files = r.files || [];
  const canAdd = student && r.status !== "Bağlandı" && files.length < 3;
  if (!files.length && !canAdd) return "";
  return `<div class="files"><dl><dt>Sənədlər</dt></dl>
    ${files.map((f) => `<button type="button" class="file-chip" onclick="openFile(${f.id})"><span data-noi18n>${esc(f.name)}</span> · ${kb(f.size)}</button>`).join("")}
    ${!files.length && !canAdd ? "" : ""}
    ${canAdd ? `<label class="file-add">${r.doc_hint ? `Tövsiyə: <b>${esc(r.doc_hint)}</b>. ` : ""}Sənəd əlavə et (PDF, JPG, PNG, 3 MB-a qədər)
      <input type="file" accept="application/pdf,image/jpeg,image/png" onchange="uploadFile(this, ${r.id})"></label>` : ""}
    ${!student && !files.length ? '<p class="muted">Tələbə sənəd əlavə etməyib.</p>' : ""}</div>`;
}
async function openFile(id) {
  try {
    const res = await fetch("/api/files/" + id, { headers: { Authorization: "Bearer " + TOKEN } });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Fayl açılmadı");
    const url = URL.createObjectURL(await res.blob());
    window.open(url, "_blank", "noopener");
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) { toast(e.message); }
}
function uploadFile(input, rid) {
  const f = input.files && input.files[0];
  if (!f) return;
  if (f.size > 3 * 1048576) { input.value = ""; return toast("Fayl 3 MB-dan böyük olmamalıdır"); }
  const rd = new FileReader();
  rd.onload = async () => {
    try {
      await api(`/api/requests/${rid}/files`, "POST", { name: f.name, mime: f.type, data: rd.result });
      toast("Sənəd əlavə olundu.", true);
      openTrack(rid);
    } catch (e) { toast(e.message); input.value = ""; }
  };
  rd.readAsDataURL(f);
}

// ---------- Cavabın qiymətləndirilməsi ----------
function ratingBlock(r) {
  if (!["Cavablandı", "Bağlandı"].includes(r.status)) return "";
  if (r.rating) return `<p class="rating-show">Qiymətiniz: <span class="stars">${"★".repeat(r.rating)}${"☆".repeat(5 - r.rating)}</span> Təşəkkür edirik!</p>`;
  return `<div class="rate"><b>Cavab sizə kömək etdi?</b>
    <div class="star-row" role="radiogroup" aria-label="Qiymət">${[1, 2, 3, 4, 5].map((n) =>
      `<button type="button" class="star" role="radio" aria-checked="false" aria-label="${n}" onclick="pickStar(this, ${n})">★</button>`).join("")}</div>
    <textarea id="rateC-${r.id}" rows="2" placeholder="İstəsəniz, qısa rəy yazın..." hidden></textarea>
    <button id="rateB-${r.id}" onclick="sendRate(${r.id}, this)" hidden>Qiyməti göndər</button></div>`;
}
let STAR = 0;
function pickStar(btn, n) {
  STAR = n;
  const row = btn.parentElement;
  [...row.children].forEach((b, i) => { b.classList.toggle("on", i < n); b.setAttribute("aria-checked", i === n - 1); });
  const box = row.parentElement;
  box.querySelector("textarea").hidden = false;
  box.querySelector("button[id^=rateB]").hidden = false;
}
async function sendRate(rid, btn) {
  if (!STAR) return;
  btn.disabled = true;
  try {
    await api(`/api/requests/${rid}/rate`, "POST", { rating: STAR, comment: $("rateC-" + rid).value.trim() });
    toast("Təşəkkür edirik! Qiymətiniz şöbəyə çatdı.", true);
    STAR = 0; openTrack(rid);
  } catch (e) { toast(e.message); btn.disabled = false; }
}

function editReq() { $("analysis").hidden = true; $("reqText").focus(); }

// Tələbəyə texniki model adı göstərilmir: yalnız necə təhlil olunduğu
function engineNote(e) {
  e = e || "";
  if (e.includes("həssas")) return "Məxfilik üçün mətniniz xarici AI xidmətinə göndərilmədi.";
  if (e.includes("göstəriş")) return "Qərar sistemin qaydaları ilə verildi.";
  if (e.startsWith("açar")) return "Sistemin qaydaları ilə təhlil edildi.";
  return "Süni intellekt ilə təhlil edildi.";
}

let CATS = null;
async function pickCategory() {
  if (!CATS) CATS = await api("/api/categories").catch(() => []);
  const sel = $("catSel");
  sel.innerHTML = `<option value="">Seçin...</option>` + CATS.filter((c) => c.key !== "diger")
    .map((c) => `<option value="${c.key}" ${PENDING.override === c.key ? "selected" : ""}>${esc(c.label)}</option>`).join("");
  $("catPick").hidden = false;
  sel.onchange = () => {
    PENDING.override = sel.value || null;
    const c = CATS.find((x) => x.key === sel.value);
    $("destName").textContent = c ? c.label : PENDING.department;
  };
  sel.focus();
}

let SENDING = false;
async function confirmReq(btn) {
  const a = PENDING;
  if (!a || SENDING) return;            // iki dəfə klikləmə iki müraciət yaratmasın
  SENDING = true;
  if (btn) btn.disabled = true;
  try {
    // Server kateqoriya/prioriteti özündə saxladığı təhlildən götürür: brauzer yalnız mətni və təhlil nömrəsini göndərir
    const r = await api("/api/requests", "POST", { text: a.text, analysis_id: a.analysis_id, category_override: a.override || null });
    if (r.duplicate) toast(`Bu müraciət artıq göndərilib (№${r.id}).`);
    const extra = [...document.querySelectorAll(".also-item input:checked")].map((c) => a.also[+c.dataset.i]).filter(Boolean);
    const sentTo = [r.department];
    for (const x of extra) {     // başqa şöbəyə aid ikinci məsələ: ayrıca müraciət
      try {
        const b = await api("/api/requests/analyze", "POST", { text: x.text });
        const r2 = await api("/api/requests", "POST", { text: x.text, analysis_id: b.analysis_id });
        sentTo.push(r2.department);
      } catch (e) { toast("İkinci müraciət göndərilmədi: " + e.message); }
    }
    $("reqText").value = ""; $("analysis").hidden = true; PENDING = null;
    toast(sentTo.length > 1 ? `${sentTo.length} müraciət göndərildi: ${sentTo.join(", ")}.` : `Müraciətiniz göndərildi: ${r.department}.`, true);
    await loadMine();
    view("mine", r.id);      // tələbə dərhal müraciətinin izləmə səhifəsini görür
  } catch (e) { toast(e.message); if (btn) btn.disabled = false; }
  finally { SENDING = false; }
}

const mineItem = (r) => `
    <div class="item slip" onclick="view('mine', ${r.id})" tabindex="0" onkeydown="if(event.key==='Enter')this.click()">
      <div class="no" aria-label="Müraciət nömrəsi">${r.id}</div>
      <div class="body">
        <div class="t" data-noi18n>${esc(ME && ME.role === "student" ? shortSummary(r) : r.summary)}</div>
        ${stepper(r.status)}
        <div class="meta">${chips(r)}</div>
        <div class="sub">Göndərildi: ${fmt(r.created_at)}</div>
      </div>
    </div>`;
const MINE_EMPTY = '<div class="empty"><div class="ic">📝</div>Hələ müraciətiniz yoxdur.<br>Yuxarıdakı sahədə probleminizi yazın, qalanını sistem edəcək.</div>';

async function loadMine() {
  const rows = await api("/api/requests");
  MINE = rows;
  renderPicker();
  $("recentList").innerHTML = rows.length ? rows.slice(0, 3).map((r) => `
    <a href="#" class="rec" onclick="event.preventDefault(); view('mine', ${r.id})">
      <span class="rec-no">№${r.id}</span><span class="rec-t" data-noi18n>${esc(shortSummary(r))}</span>
      <span class="rec-s s-${STEPS.findIndex((x) => x.s === r.status)}">${esc(r.status)}</span></a>`).join("")
    : '<p class="rec-empty">Hələ müraciətiniz yoxdur. Yuxarıda probleminizi yazın.</p>';
  const active = rows.filter((r) => !["Cavablandı", "Bağlandı"].includes(r.status)).length;
  for (const id of ["mineBadge", "mineBadge2"]) { $(id).textContent = active; $(id).hidden = !active; }
  loadNotifs();
}

async function reopenReq(id, btn) {
  const note = $("re-" + id).value.trim();
  if (note.length < 3) return toast("Qısaca yazın: nə həll olunmadı?");
  btn.disabled = true;
  try {
    await api(`/api/requests/${id}/reopen`, "POST", { note });
    toast("Müraciət yenidən açıldı və şöbəyə qaytarıldı.", true);
    loadMine();
  } catch (e) { toast(e.message); btn.disabled = false; }
}

async function loadTimeline(id, el) {
  const more = el.querySelector(".more");
  if (more.hidden || more.dataset.loaded) return;
  const r = await api("/api/requests/" + id);
  more.innerHTML = timeline(r.history);
  more.dataset.loaded = "1";
}

function timeline(h) {
  return `<ul class="timeline">${h.map((x) => `
    <li><b>${esc(x.status)}</b> · ${esc(x.actor)}<br>${x.note ? esc(x.note) + "<br>" : ""}${x.staff_note ? `<span class="internal" title="Tələbə görmür">Daxili qeyd: <span data-noi18n>${esc(x.staff_note)}</span></span><br>` : ""}<span class="when">${fmt(x.at)}</span></li>`).join("")}</ul>`;
}

// ---------------- Əməkdaş ----------------
$("statusFilter").onchange = () => loadInbox();

let BULK_LOADED = false;
async function loadInbox() {
  if (!BULK_LOADED && ME.role === "staff") { BULK_LOADED = true; loadBulk(); }
  const st = $("statusFilter").value;
  const rows = await api("/api/requests" + (st ? "?status=" + encodeURIComponent(st) : ""));
  $("inbox").innerHTML = rows.length ? rows.map((r) => listItem(r, "openDetail")).join("") : '<div class="empty"><div class="ic">📭</div>Bu filtrə uyğun müraciət yoxdur.</div>';
}

function listItem(r, fn) {
  return `<div class="item slip ${CURRENT === r.id ? "active" : ""}" onclick="${fn}(${r.id})">
      <div class="no" aria-label="Müraciət nömrəsi">${r.id}</div>
      <div class="body">
        <div class="t" data-noi18n>${esc(r.summary)}</div>
        <div class="meta">${chips(r)}${r.remind_state && r.remind_state.open ? '<span class="chip remind">Rəhbərlikdən xatırlatma</span>' : ""}${r.chat_unread ? `<span class="chip live-chip">Yeni mesaj: ${r.chat_unread}</span>` : ""}</div>
        <div class="sub">${esc(r.student)}, ${fmt(r.created_at)}</div>
      </div>
    </div>`;
}

async function openDetail(id, target = "detail") {
  CURRENT = id;
  const r = await api("/api/requests/" + id);
  const foreign = ME.role === "admin" && r.department !== ME.department;   // admin başqa şöbənin müraciətində
  const locked = r.confidential && ME.role === "admin";
  const open = ["Qəbul edildi", "Yönləndirildi", "İcrada"].includes(r.status);
  const deptOpts = `<option value="">Şöbə seçin...</option>` + DEPTS.filter((d) => d.name !== r.department)
    .map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join("");
  const conf = Math.round((r.confidence || 0) * 100);
  const rs = r.remind_state;
  // 1) status və son tarix
  let html = `<h2>Müraciət №${r.id}</h2>${stepper(r.status)}
    <div class="meta">${chips(r)}${conf < 60 ? `<span class="chip warn">AI əmin deyil (${conf}%): yönləndirməni yoxlayın</span>` : ""}</div>
    ${dueLine(r)}`;
  // rəhbərlik xatırlatması (tələbə görmür)
  if (rs && ME.role !== "student") {
    html += `<div class="remind-box ${rs.open ? "open" : ""}"><b>Rəhbərlikdən xatırlatma</b> (${rs.count}, son: ${fmt(rs.last_at)})
      <p data-noi18n>${esc(rs.text)}</p>
      ${rs.reason ? `<p class="muted">Səbəb bildirilib: <span data-noi18n>${esc(rs.reason)}</span>; yeni tarix ${dLong(rs.new_due)}.</p>` : ""}
      ${rs.answered ? '<p class="muted">Cavab verilib.</p>' : ""}
      ${rs.open && !foreign && !locked ? `<details class="delay-form"><summary>Gecikmənin səbəbini və yeni tarixi bildir</summary>
        <label>Səbəb <textarea id="dr-${target}" rows="2" placeholder="Məs. bankdan cavab gözlənilir"></textarea></label>
        <label>Yeni tarix <input type="date" id="dd-${target}" min="${new Date().toISOString().slice(0, 10)}"></label>
        <button onclick="sendDelay(${r.id}, '${target}')">Göndər</button>
        <p class="muted">Tələbə səbəbi görmür, yalnız yeni tarixi görür.</p></details>` : ""}</div>`;
  }
  // 2) tələbə və mətni
  html += `<p><b>${esc(r.student)}</b>${[r.faculty, r.specialty, r.course ? ordinal(r.course) + " kurs" : ""].filter(Boolean).map((x) => " · " + esc(x)).join("")}
      ${r.pay_form ? `<span class="chip">${esc(r.pay_form)}</span>` : ""}</p>
    <p class="pre"><b>Xülasə:</b> <span data-noi18n>${esc(r.summary)}</span></p>
    <div class="orig" data-noi18n><b>Tələbənin mətni:</b><br>${esc(r.text).replace(/\n/g, "<br>")}</div>
    ${r.answer ? `<div class="answer"><b>Cavab:</b> <span data-noi18n>${esc(r.answer)}</span></div>` : ""}
    ${r.rating ? `<p class="rating-show"><b>Tələbənin qiyməti:</b> <span class="stars">${"★".repeat(r.rating)}${"☆".repeat(5 - r.rating)}</span>
      ${r.rating_comment ? `<span data-noi18n>"${esc(r.rating_comment)}"</span>` : ""}</p>` : ""}
    ${r.pending_department ? `<p class="muted">Ötürmə təklifi: ${esc(r.pending_department)}. Tələbənin razılığı gözlənilir.</p>` : ""}
    ${filesBlock(r, false)}`;
  // canlı söhbət (təcili müraciətlər; şöbə istəsə adi müraciətdə də aça bilər)
  if (!locked && !foreign) {
    if (r.chat && (r.chat.enabled || r.chat.count)) html += liveBox(r, target);
    else if (open) html += `<p class="live-offer"><button class="ghost small" onclick="openLive(${r.id}, true, '${target}')">Tələbə ilə canlı söhbət aç</button>
      <span class="muted">Təcili (yüksək prioritetli) müraciətlərdə söhbət avtomatik açıqdır.</span></p>`;
  }
  // 3) əməliyyatlar
  if (locked) {
    html += '<p class="muted">Məxfi müraciət: əməliyyatları yalnız psixoloji yardım sektoru apara bilər.</p>';
  } else if (foreign) {
    html += `<div class="ops"><p class="muted">Bu müraciət ${esc(r.department)} şöbəsinə aiddir: siz yalnız xatırlada və ya başqa şöbəyə ötürə bilərsiniz.</p>
      ${r.overdue ? remindForm(r, target) : ""}</div>`;
  } else if (r.status !== "Bağlandı") {
    const primary = r.status === "Yönləndirildi"
      ? `<button onclick="setStatus(${r.id}, 'İcrada', '${target}')">İcraya götür</button>` : "";
    html += `<div class="ops"><h2>Cavab</h2>
      ${r.status === "Cavablandı" ? `<p class="muted">Cavab göndərilib. Tələbə razı qalmasa, müraciəti yenidən aça bilər.</p>
        <button onclick="setStatus(${r.id}, 'Bağlandı', '${target}')">Bağla</button>` : `
      ${primary}
      <textarea id="ans-${target}" rows="4" placeholder="Tələbəyə cavab..." aria-label="Tələbəyə cavab"></textarea>
      <button class="ghost" onclick="aiDraft(${r.id}, '${target}', this)">AI qaralama</button>
      <button class="${r.status === "İcrada" ? "" : "ghost"}" onclick="sendAnswer(${r.id}, '${target}')">Cavabı göndər</button>`}</div>`;
  }
  // 4) başqa şöbəyə ötür (sakit, aşağıda)
  if (!locked && open) {
    html += `<details class="forward-box"><summary>Başqa şöbəyə ötür</summary>
      <select id="fw-${target}" aria-label="Şöbə">${deptOpts}</select>
      <input id="fwn-${target}" placeholder="Qısa səbəb (məs. təqaüd məsələsi Maliyyəyə aiddir)" aria-label="Ötürmə səbəbi">
      <button class="ghost" onclick="forwardReq(${r.id}, '${target}')">Ötür</button>
      ${r.confidential ? '<p class="muted">Məxfi müraciət yalnız tələbənin razılığı ilə ötürülür: tələbəyə təklif göndəriləcək.</p>' : ""}</details>`;
  }
  // 5) tarixçə
  html += `<h2 style="margin-top:16px">Tarixçə</h2>${timeline(r.history)}`;
  if (r.views && r.views.length) html += `<details class="views"><summary>Kim baxıb (${r.views.length})</summary><ul>${r.views.map((v) =>
    `<li data-noi18n>${esc(v.who)} · ${esc(v.department || v.role)} · <span class="when">${fmt(v.at)}</span></li>`).join("")}</ul></details>`;
  $(target).innerHTML = html;
  if (!locked && !foreign) startLive(r, target);
  if (window.innerWidth < 900) $(target).scrollIntoView({ behavior: "smooth", block: "start" });
  if (ME.role === "staff") loadInbox(); else loadAdmin(false);
}

function remindForm(r, target) {
  const rs = r.remind_state;
  const today = new Date().toISOString().slice(0, 10);
  if (rs && rs.last_at && rs.last_at.slice(0, 10) === today) return `<p class="muted">Bu gün xatırlatma göndərilib (${fmt(rs.last_at)}).</p>`;
  const days = Math.max(1, Math.ceil((new Date() - new Date(r.due_at)) / 864e5));
  const text = r.confidential ? "" : `Müraciət №${r.id} cavab müddətini ${days} gün keçib. Zəhmət olmasa, bu gün cavablandırın və ya gecikmənin səbəbini yazın.`;
  return `<details class="remind-form" open><summary>Şöbəyə xatırlat</summary>
    ${r.confidential ? '<p class="muted">Məxfi müraciət: xatırlatmada yalnız nömrə və gecikmə yazılır.</p>'
      : `<textarea id="rm-${target}" rows="3" aria-label="Xatırlatma mətni">${esc(text)}</textarea>`}
    <button onclick="sendRemind(${r.id}, '${target}')">Xatırlatma göndər</button></details>`;
}

async function sendRemind(id, target) {
  const el = $("rm-" + target);
  try {
    await api(`/api/requests/${id}/remind`, "POST", { text: el ? el.value.trim() : "" });
    toast("Xatırlatma şöbəyə göndərildi.", true);
    openDetail(id, target);
  } catch (e) { toast(e.message); }
}

async function sendDelay(id, target) {
  const reason = $("dr-" + target).value.trim(), nd = $("dd-" + target).value;
  if (reason.length < 5 || !nd) return toast("Səbəbi və yeni tarixi yazın.");
  try {
    await api(`/api/requests/${id}/delay`, "POST", { reason, new_due: nd });
    toast("Səbəb və yeni tarix bildirildi.", true);
    openDetail(id, target);
  } catch (e) { toast(e.message); }
}

async function setStatus(id, status, target) {
  await api(`/api/requests/${id}/status`, "POST", { status });
  openDetail(id, target);
}

async function aiDraft(id, target, btn) {
  btn.disabled = true; btn.textContent = "Yazır...";
  try {
    const d = await api(`/api/requests/${id}/draft`, "POST");
    $("ans-" + target).value = d.draft;
    const titles = [...new Set((d.sources || []).map((s) => s.title))];
    const note = $("ans-" + target).parentElement.querySelector(".src") || document.createElement("p");
    note.className = "src";
    note.textContent = titles.length ? "Rəsmi mənbə: " + titles.join(", ") : "";
    $("ans-" + target).after(note);
  }
  catch (e) { toast(e.message); }
  btn.disabled = false; btn.textContent = "AI qaralama";
}

async function sendAnswer(id, target) {
  const answer = $("ans-" + target).value.trim();
  if (!answer) return toast("Cavab sahəsi boşdur. Əvvəlcə cavab yazın.");
  await api(`/api/requests/${id}/answer`, "POST", { answer });
  toast("Cavab tələbəyə göndərildi.", true);
  openDetail(id, target);
}

async function forwardReq(id, target) {
  const sel = $("fw-" + target), note = $("fwn-" + target).value.trim();
  if (!sel.value) return toast("Şöbə seçin.");
  if (note.length < 3) return toast("Ötürmənin qısa səbəbini yazın.");
  if (!confirm(`Müraciət "${sel.options[sel.selectedIndex].text}" şöbəsinə ötürülsün?`)) return;
  let res;
  try { res = await api(`/api/requests/${id}/forward`, "POST", { department_id: +sel.value, note }); }
  catch (e) { return toast(e.message); }
  if (res && res.consent_required) { toast("Tələbəyə ötürmə təklifi göndərildi: razılıq verəndən sonra ötürüləcək.", true); return openDetail(id, target); }
  if (ME.role === "staff") { $("detail").innerHTML = '<div class="empty"><div class="ic">➡️</div>Müraciət ötürüldü.</div>'; toast("Müraciət başqa şöbəyə ötürüldü.", true); CURRENT = null; loadInbox(); }
  else openDetail(id, target);
}

// ---------------- Rəhbərlik ----------------
function bars(obj) {
  const max = Math.max(1, ...Object.values(obj));
  return Object.entries(obj).sort((a, b) => b[1] - a[1]).map(([k, v]) => `
    <div class="bar"><span class="name">${esc(k)}</span>
      <span class="track"><span class="fill" style="width:${(v / max) * 100}%; display:block"></span></span>
      <span class="n">${v}</span></div>`).join("");
}

// ---- Problem radarı ----
async function loadRadar() {
  try {
    const items = await api("/api/radar");
    renderRadar(Array.isArray(items) ? items : [], false);
  } catch (e) { $("radar").innerHTML = '<p class="muted">Radar hazırda əlçatan deyil.</p>'; }
}

function renderRadar(items, sample) {
  const box = $("radar");
  if (!items.length) { box.innerHTML = '<p class="muted">Hələ təkrarlanan problem aşkarlanmayıb.</p>'; return; }
  const max = Math.max(1, ...items.map((x) => Number(x.count) || 0));
  box.innerHTML = (sample ? '<div class="sample-note">Nümunə data: backend hazır olanda real məlumat görünəcək.</div>' : "") +
    items.slice().sort((a, b) => b.count - a.count).map((x) => {
      const ids = (x.request_ids || []).map(Number).filter(Number.isFinite);
      const links = ids.map((id) => sample ? `<span class="rid">#${id}</span>`
        : `<a href="#" class="rid" onclick="openFromRadar(${id}); return false">#${id}</a>`).join(" ");
      return `<div class="radar-item">
        <div class="radar-top"><span class="radar-title">${esc(x.title)}</span><span class="radar-n">${Number(x.count) || 0}</span></div>
        <div class="track"><span class="fill" style="width:${((Number(x.count) || 0) / max) * 100}%; display:block"></span></div>
        <div class="meta"><span class="chip">${esc(x.department)}</span>${links}</div>
      </div>`;
    }).join("");
}

async function openFromRadar(id) {
  await openDetail(id, "adminDetail");
  $("adminDetail").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function loadAdmin(withList = true) {
  const s = await api("/api/stats");
  const open = s.by_status["Yönləndirildi"] + s.by_status["İcrada"] + s.by_status["Qəbul edildi"];
  const avgFw = s.avg_forwards ?? 0;
  $("kpis").innerHTML = `
    <div class="kpi"><div class="v">${s.total}</div><div class="l">Cəmi müraciət</div></div>
    <div class="kpi"><div class="v">${open}</div><div class="l">Açıq müraciət</div></div>
    <div class="kpi"><div class="v">${s.avg_response_hours ?? "–"}</div><div class="l">Orta cavab müddəti (saat)</div></div>
    <div class="kpi"><div class="v">${avgFw}</div><div class="l">Orta ötürülmə sayı</div></div>
    <div class="kpi"><div class="v">${s.ai_correct_pct == null ? "–" : s.ai_correct_pct + "%"}</div><div class="l">${s.ai_correct_pct == null ? "AI dəqiqliyi: hələ həll olunmuş müraciət yoxdur" : `AI ötürülmədən düzgün yönləndirib (${s.ai_routed} həll olunmuş)`}</div></div>
    <div class="kpi ${s.overdue.length ? "bad" : ""}"><div class="v">${s.overdue.length}</div><div class="l">${s.sla_days} gündən çox gecikən</div></div>`;
  loadRadar();
  $("byDept").innerHTML = bars(s.by_department) + (s.misroutes && s.misroutes.length
    ? `<h3 class="sub-h">Əməkdaşların düzəltdiyi yönləndirmələr</h3>` + s.misroutes.map((m) =>
        `<div class="bar"><span class="name">${esc(m.route)}</span><span class="n">${m.count}</span></div>`).join("")
    : "") + (s.rating_count ? `<p class="muted">Tələbə məmnuniyyəti: <b>${s.rating_avg}/5</b> (${s.rating_count} qiymət).</p>` : "")
    + (s.student_overrides ? `<p class="muted">Tələbə AI-ın təklif etdiyi şöbəni ${s.student_overrides} dəfə özü dəyişib: bu hallar AI-ın öyrənməsi üçün siqnaldır.</p>` : "")
    + (s.faq_shown ? `<p class="muted">Hazır cavab (FAQ və Lumen AI) ${s.faq_shown} dəfə qiymətləndirilib: ${s.faq_resolved} tələbənin sualı müraciətsiz cavablanıb.</p>` : "");
  $("byCat").innerHTML = bars(s.by_category);
  const allRows = await api("/api/requests");
  const byId = Object.fromEntries(allRows.map((r) => [r.id, r]));
  $("overdue").innerHTML = s.overdue.length ? s.overdue.map((o) => {
    const rs = (byId[o.id] || {}).remind_state;
    const state = !rs ? "" : rs.reason ? `Səbəb bildirilib, yeni tarix ${dLong(rs.new_due)}` : rs.answered ? "Cavab verilib"
      : `${rs.count} xatırlatma göndərilib, ${fmt(rs.last_at)}`;
    return `<div class="item" onclick="openDetail(${o.id}, 'adminDetail')"><div class="t" data-noi18n>№${o.id} · ${esc(o.summary)}</div>
    <div class="sub">${esc(o.department)} · ${fmt(o.created_at)}${state ? ` · <b>${esc(state)}</b>` : ""}</div>
    <button class="ghost small" onclick="event.stopPropagation(); openDetail(${o.id}, 'adminDetail').then(() => $('adminDetail').scrollIntoView({behavior: 'smooth'}))">Şöbəyə xatırlat</button></div>`;
  }).join("") : '<div class="empty"><div class="ic">✅</div>Gecikən müraciət yoxdur.</div>';
  loadDeptMails();
  loadStaffAccounts().catch(() => {});
  // Yönləndirilməli: bu şöbəyə (Sənədlər və Müraciətlərlə iş) düşən açıq müraciətlər
  const all = allRows;
  const triage = all.filter((r) => r.department === ME.department && !["Cavablandı", "Bağlandı"].includes(r.status));
  $("triageList").innerHTML = triage.length ? triage.map((r) => listItem(r, "openTriage")).join("")
    : '<div class="empty">Yönləndirilməli müraciət yoxdur: AI hamısını şöbələrə çatdırıb.</div>';
  if (withList) {
    const rows = all;
    $("allList").innerHTML = rows.length ? rows.map((r) => listItem(r, "openAdminDetail")).join("") : '<div class="empty"><div class="ic">📭</div>Hələ heç bir müraciət yoxdur.</div>';
  }
}
function openAdminDetail(id) { openDetail(id, "adminDetail"); }

async function loadDeptMails() {
  if ($("deptMails").dataset.loaded) return;
  const ds = await api("/api/departments");
  $("deptMails").innerHTML = ds.map((d) => `<div class="mail-row"><span>${esc(d.name)}</span>
    <input type="email" id="dm-${d.id}" value="${esc(d.email || "")}" placeholder="bildiriş e-poçtu" aria-label="${esc(d.name)} e-poçtu">
    <button class="ghost small" onclick="saveDeptMail(${d.id})">Saxla</button></div>`).join("");
  $("deptMails").dataset.loaded = "1";
}
async function saveDeptMail(id) {
  try { await api(`/api/departments/${id}`, "PUT", { email: $("dm-" + id).value.trim() }); toast("Saxlanıldı.", true); }
  catch (e) { toast(e.message); }
}

// ---------------- Kütləvi cavab (şöbə) ----------------
async function loadBulk() {
  let groups = [];
  try { groups = await api("/api/radar?open_only=true&hours=168&min_size=2"); } catch (e) { groups = []; }
  const card = $("bulkCard");
  card.hidden = !groups.length;
  if (!groups.length) return;
  const rows = await api("/api/requests");
  const byId = Object.fromEntries(rows.map((r) => [r.id, r]));
  $("bulkGroups").innerHTML = groups.map((g, gi) => `<div class="bulk-group">
    <b data-noi18n>${esc(g.title)}</b> <span class="chip">${g.count} müraciət</span>
    ${g.request_ids.map((id) => `<label class="also-item"><input type="checkbox" class="bk-${gi}" value="${id}" checked>
      №${id} · <span data-noi18n>${esc((byId[id] || {}).student || "")}</span></label>`).join("")}
    <textarea id="bka-${gi}" rows="3" placeholder="Hamısına gedəcək cavab..." aria-label="Ümumi cavab"></textarea>
    <button onclick="sendBulk(${gi})">Seçilənlərə cavab göndər</button></div>`).join("");
}
async function sendBulk(gi) {
  const ids = [...document.querySelectorAll(".bk-" + gi + ":checked")].map((c) => +c.value);
  const answer = $("bka-" + gi).value.trim();
  if (!ids.length) return toast("Ən azı bir müraciət seçin.");
  if (answer.length < 5) return toast("Cavabı yazın.");
  if (!confirm(`${ids.length} müraciətə eyni cavab göndərilsin?`)) return;
  try {
    const r = await api("/api/requests/bulk-answer", "POST", { ids, answer });
    toast(`${r.answered.length} tələbəyə cavab göndərildi.` + (r.skipped.length ? ` ${r.skipped.length} müraciət atlandı.` : ""), true);
    loadInbox(); loadBulk();
  } catch (e) { toast(e.message); }
}
function openTriage(id) { openDetail(id, "triageDetail"); }

boot();


// ---------- Qaranlıq rejim ----------
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  const m = document.querySelector('meta[name="theme-color"]'); if (m) m.content = t === "dark" ? "#0b1220" : "#0a1f5c";
}
function toggleTheme() {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(t);
  try { localStorage.setItem("theme", t); } catch (e) {}
}

// ---------- Canlı söhbət: təcili müraciətlərdə tələbə ↔ şöbə ----------
// WebSocket yox, 4 saniyədən bir sorğu: Render free planında da etibarlı işləyir, əlavə server tələb etmir.
let LIVE = null;   // {rid, target, after, timer}
function stopLive() { if (LIVE) clearInterval(LIVE.timer); LIVE = null; }
function liveBox(r, target) {
  const c = r.chat || {};
  if (!c.enabled && !c.count) return "";
  const student = ME.role === "student";
  const status = !c.enabled ? '<span class="live-st off">Söhbət bağlıdır</span>'
    : student ? (c.dept_online ? '<span class="live-st on">Şöbə onlayndır</span>' : '<span class="live-st">Şöbə hazırda oflayndır: mesajınız qalacaq</span>')
    : '<span class="live-st on">Təcili müraciət</span>';
  return `<section class="live" id="live-${target}" aria-label="Canlı söhbət">
    <div class="live-head"><b>Canlı söhbət</b>${status}
      ${!student && c.forced ? `<button class="btn-link-s" onclick="openLive(${r.id}, false, '${target}')">Söhbəti bağla</button>` : ""}</div>
    ${student && c.enabled ? '<p class="muted live-note">Müraciətiniz təcilidir: şöbə əməkdaşı ilə burada birbaşa yazışa bilərsiniz.</p>' : ""}
    <div class="live-log" id="livelog-${target}" role="log" aria-live="polite"><p class="muted live-empty">Hələ mesaj yoxdur.</p></div>
    ${c.enabled ? `<form class="live-form" onsubmit="event.preventDefault(); sendLive(${r.id}, '${target}')">
      <input id="livein-${target}" maxlength="1000" autocomplete="off" placeholder="${student ? "Şöbəyə yazın..." : "Tələbəyə yazın..."}" aria-label="Mesaj">
      <button type="submit">Göndər</button></form>` : ""}
    ${!student && c.count && ["Yönləndirildi", "İcrada"].includes(r.status) ? `<div class="live-end">
      <button class="ghost small" onclick="chatToAnswer(${r.id}, '${target}', this)">Söhbəti bitir: cavaba köçür</button>
      <span class="muted">AI yazışmanı yekun cavab kimi "Cavab" sahəsinə yazacaq: yoxlayıb göndərin.</span></div>` : ""}
  </section>`;
}
function liveMsg(m) {
  const mine = (ME.role === "student") === (m.sender === "student");
  return `<div class="lmsg ${mine ? "me" : "them"}${m.hidden ? " hidden-msg" : ""}"><span data-noi18n>${esc(m.text)}</span>
    <small>${mine ? "Siz" : esc(m.author)} · ${new Date(m.at).toTimeString().slice(0, 5)}</small></div>`;
}
async function pollLive() {
  if (!LIVE) return;
  const log = $("livelog-" + LIVE.target);
  if (!log) return stopLive();             // səhifə dəyişib: sorğunu dayandır
  if (document.hidden || !log.offsetParent) return;   // tab və ya bölmə gizlidir
  const cur = LIVE;
  if (cur.busy) { cur.again = true; return; }   // eyni anda iki sorğu eyni mesajı iki dəfə gətirməsin
  cur.busy = true;
  let d;
  try { d = await api(`/api/requests/${cur.rid}/chat?after=${cur.after}`); } catch (e) { cur.busy = false; return; }
  cur.busy = false;
  if (LIVE !== cur) return;
  d.messages = d.messages.filter((m) => m.id > cur.after);
  if (cur.again) { cur.again = false; setTimeout(pollLive, 0); }
  if (!d.messages.length) return;
  const empty = log.querySelector(".live-empty"); if (empty) empty.remove();
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.insertAdjacentHTML("beforeend", d.messages.map(liveMsg).join(""));
  cur.after = d.messages[d.messages.length - 1].id;
  if (atBottom || cur.first) log.scrollTop = log.scrollHeight;
  cur.first = false;
}
function startLive(r, target) {
  stopLive();
  if (!r.chat || (!r.chat.enabled && !r.chat.count) || !$("livelog-" + target)) return;
  LIVE = { rid: r.id, target, after: 0, first: true };
  pollLive();
  LIVE.timer = setInterval(pollLive, 4000);
}
async function sendLive(rid, target) {
  const inp = $("livein-" + target);
  const text = inp.value.trim();
  if (!text) return;
  inp.disabled = true;
  try {
    const res = await api(`/api/requests/${rid}/chat`, "POST", { text });
    inp.value = "";
    if (res.withheld) {
      const w = res.withheld, c = w.contacts;
      const name = w.target === "ethics" ? "Etika komissiyasına" : "psixoloqa";
      $("livelog-" + target).insertAdjacentHTML("afterend", `<div class="withheld" role="status" id="wh-${res.id}">
        <b>Bu mesaj şöbəyə göstərilmədi.</b> İçində ${w.target === "ethics" ? "əməkdaşdan şikayət" : "şəxsi, psixoloji məlumat"} var:
        məxfilik üçün şöbə əməkdaşı onu görmür. Şöbəyə aid sualınızı (məs. təqaüd) həmin hissə olmadan yenidən yazın.
        <div class="ops"><button class="small" onclick="escalateMsg(${res.id}, '${w.target}')">Bu mesajı ${name} məxfi göndər</button></div>
        ${w.target === "psy" ? `<small>Psixoloji Yardım Sektoru: <a href="tel:${esc(c.psy_phone.replace(/\s/g, ""))}">${esc(c.psy_phone)}</a>, ${esc(c.psy_email)}</small>` : ""}</div>`);
    }
    if (res.crisis || res.emergency) {
      const log = $("livelog-" + target);
      const c = res.contacts;
      log.insertAdjacentHTML("afterend", (res.emergency ? emergencyHtml(res.emergency) : "") + (res.crisis ? `<div class="crisis" role="alert"><b>Siz tək deyilsiniz.</b>
        Həyatınız təhlükədədirsə, indi <a href="tel:112">112</a>-yə zəng edin. BDU Psixoloji Yardım Sektoru:
        <a href="tel:${esc(c.psy_phone.replace(/\s/g, ""))}">${esc(c.psy_phone)}</a>, <a href="mailto:${esc(c.psy_email)}">${esc(c.psy_email)}</a> (${esc(c.psy_hours)}).
        Psixoloqa məxfi siqnal göndərildi: sizinlə əlaqə saxlayacaqlar. Bu mesajı şöbə əməkdaşı görmür.</div>` : ""));
    }
    if (LIVE) { LIVE.first = true; await pollLive(); }
  } catch (e) { toast(e.message); }
  inp.disabled = false; inp.focus();
}
async function openLive(rid, open, target) {
  try { await api(`/api/requests/${rid}/chat/open`, "POST", { open }); } catch (e) { return toast(e.message); }
  toast(open ? "Canlı söhbət açıldı: tələbə artıq yaza bilər." : "Söhbət bağlandı.", true);
  openDetail(rid, target);
}

async function chatToAnswer(id, target, btn) {
  const box = $("ans-" + target);
  if (!box) return;
  btn.disabled = true; const label = btn.textContent; btn.textContent = "Yazır...";
  try {
    const d = await api(`/api/requests/${id}/chat/summary`, "POST");
    box.value = d.draft;
    box.scrollIntoView({ behavior: "smooth", block: "center" });
    box.focus();
    toast("Söhbətin nəticəsi cavab sahəsinə yazıldı: yoxlayıb \"Cavabı göndər\" basın.", true);
  } catch (e) { toast(e.message); }
  btn.disabled = false; btn.textContent = label;
}

// Demo hesabları: kliklə e-poçt və parol sahələrə yazılır (videoda yazmağa vaxt getmir)
function renderDemoAccounts(dom, pw) {
  const groups = [
    ["Tələbə", [["aysel.memmedova", "Aysel Məmmədova (TRK)"], ["murad.hasanov", "Murad Həsənov (Fizika)"]]],
    ["Admin", [["muracietler", "Sənədlər və Müraciətlərlə iş şöbəsi"]]],
    ["Şöbələr", [["maliyye", "Maliyyə"], ["dekanliq", "Dekanlıq"], ["tedris", "Tədris"], ["psixoloq", "Psixoloji yardım"],
      ["itm", "İT Mərkəzi"], ["yataqxana", "Tələbə şəhərciyi"], ["kitabxana", "Kitabxana"], ["herbi", "Hərbi səfərbərlik"], ["etika", "Etika komissiyası (məxfi)"]]],
    ["Fakültə dekanlıqları", [["tetbiqi.dekanliq", "Tətbiqi riyaziyyat"], ["fizika.dekanliq", "Fizika"], ["kimya.dekanliq", "Kimya"]]],
  ];
  $("demoAccounts").innerHTML = `<p>Parol (hamısı üçün): <code>${esc(pw)}</code>. Hesaba klikləyin: sahələr doldurulacaq.</p>` +
    groups.map(([g, list]) => `<p><b>${g}:</b> ${list.map(([l, t]) =>
      `<button type="button" class="demo-acc" title="${esc(t)}" data-u="${l}@${dom}">${l}@${dom}</button>`).join(" ")}</p>`).join("") +
    `<p>Digər şöbələr də eyni qaydadadır: <code>&lt;şöbə&gt;@${esc(dom)}</code>.</p>`;
  $("demoAccounts").querySelectorAll(".demo-acc").forEach((b) => b.onclick = () => {
    $("lu").value = b.dataset.u; $("lp").value = pw; $("lp").focus();
  });
}


// ---------- Həyati təhlükə: 112 ----------
let EMERG = null;
function emergencyHtml(e) {
  return `<div class="emergency" role="alert"><b>Həyati təhlükə varsa, indi 112-yə zəng edin.</b>
    <span>${esc(e.message)}</span><a class="call" href="tel:112">112-yə zəng et</a>
    <small>Müraciətiniz də yüksək prioritetlə aidiyyəti şöbəyə göndəriləcək, amma şöbə təcili xidmət deyil.</small></div>`;
}

// ---------- Parol ----------
function pwDialog() {
  if ($("pwDlg")) return $("pwOld").focus();
  const d = document.createElement("div");
  d.id = "pwDlg"; d.className = "pw-dlg"; d.setAttribute("role", "dialog"); d.setAttribute("aria-label", "Parolu dəyiş");
  d.innerHTML = `<form class="card" onsubmit="event.preventDefault(); savePw()">
    <h2>Parolu dəyiş</h2>
    <label>Hazırkı parol<input id="pwOld" type="password" autocomplete="current-password" required></label>
    <label>Yeni parol (ən azı 8 simvol, hərf və rəqəm)<input id="pwNew" type="password" autocomplete="new-password" minlength="8" required></label>
    <p class="err" id="pwErr" role="alert"></p>
    <div class="ops"><button type="submit">Saxla</button><button type="button" class="ghost" onclick="$('pwDlg').remove()">Ləğv et</button></div></form>`;
  d.onclick = (e) => { if (e.target === d) d.remove(); };
  d.onkeydown = (e) => { if (e.key === "Escape") d.remove(); };
  document.body.appendChild(d);
  $("pwOld").focus();
}
async function savePw() {
  try {
    await api("/api/me/password", "POST", { old: $("pwOld").value, new: $("pwNew").value });
    $("pwDlg").remove(); toast("Parol dəyişdi. Digər cihazlardakı sessiyalar bağlandı.", true);
  } catch (e) { $("pwErr").textContent = e.message; }
}

// ---------- Admin: əməkdaş hesabları ----------
async function loadStaffAccounts() {
  if (!$("staffAccs") || $("staffAccs").dataset.loaded) return;
  const rows = await api("/api/admin/staff");
  $("staffAccs").innerHTML = rows.map((u) => `<div class="mail-row"><span data-noi18n>${esc(u.full_name)}<small> · ${esc(u.department || "")} · ${esc(u.email || u.username)}</small></span>
    ${u.locked ? '<span class="muted small-note">Məxfi bölmə: yalnız server administratoru sıfırlayır</span>'
      : `<button class="ghost small" onclick="resetStaff(${u.id}, this)">Parolu sıfırla</button>`}</div>`).join("");
  $("staffAccs").dataset.loaded = "1";
}
async function resetStaff(id, btn) {
  if (!confirm("Bu əməkdaşın parolu sıfırlansın? Bütün sessiyaları bağlanacaq.")) return;
  try {
    const d = await api(`/api/admin/staff/${id}/reset`, "POST");
    btn.outerHTML = `<span class="temp-pw">Müvəqqəti parol: <code data-noi18n>${esc(d.temp_password)}</code> (bir dəfə göstərilir)</span>`;
  } catch (e) { toast(e.message); }
}

async function escalateMsg(mid, targetKind) {
  try {
    const d = await api(`/api/chat/${mid}/escalate`, "POST", { target: targetKind });
    const box = $("wh-" + mid);
    if (box) box.innerHTML = `<b>Göndərildi.</b> Məxfi müraciət №${d.request_id}: ${esc(d.department)}. "Müraciətlərim"də izləyə bilərsiniz.`;
  } catch (e) { toast(e.message); }
}
