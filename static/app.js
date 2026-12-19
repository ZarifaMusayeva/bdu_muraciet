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
      headers: { "Content-Type": "application/json", ...(TOKEN ? { Authorization: "Bearer " + TOKEN } : {}) },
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
    $(msgId).innerHTML = esc(r.message) + (r.demo_code ? ` <b class="demo-code">Demo kod: ${esc(r.demo_code)}</b>` : "");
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
      <a href="#" class="bell" data-view="mine" aria-label="Müraciətlərim"><svg class="i" viewBox="0 0 24 24"><path d="M6 17V11a6 6 0 0 1 12 0v6l2 2H4z"/><path d="M10 21a2 2 0 0 0 4 0"/></svg><span class="dot" id="bellDot" hidden></span></a>
      <span class="lang">AZ</span>
      <div class="menu"><button class="avatar" id="avatarBtn" aria-haspopup="true" aria-expanded="false" title="${esc(ME.full_name)}">${esc(initials(ME.full_name))}</button>
        <div class="menu-list" id="menuList" hidden><div class="menu-name">${esc(ME.full_name)}<small>${esc(ME.faculty || "Tələbə")}</small></div>
          <a href="#" data-view="mine">Müraciətlərim</a><a href="#" data-view="help">Kömək</a><button onclick="logout()">Çıxış</button></div></div>`;
    $("avatarBtn").onclick = (e) => { e.stopPropagation(); const m = $("menuList"); m.hidden = !m.hidden; $("avatarBtn").setAttribute("aria-expanded", String(!m.hidden)); };
    document.addEventListener("click", () => { if ($("menuList")) $("menuList").hidden = true; });
  } else {
    $("who").innerHTML = `<span class="who-name">${esc(ME.full_name)} <span class="role">${esc(roleName)}</span></span><button class="btn-out" onclick="logout()">Çıxış</button>`;
  }
  show(ME.role);
  if (ME.role === "student") {
    const first = (ME.full_name || "").trim().split(/\s+/)[0];
    $("hello").textContent = first ? `Salam, ${first}!` : "Salam!";
    const bits = [ME.faculty, ME.specialty, ME.course ? ME.course + "-ci kurs" : ""].filter(Boolean);
    if (bits.length) { $("profileLine").textContent = bits.join(" · "); $("profileLine").hidden = false; }
    $("stuNav").hidden = false;
    view("home");
    loadMine();
  }
  if (ME.role === "staff") { $("inboxTitle").textContent = ME.department + ": müraciətlər"; loadInbox(); }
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
const shortSummary = (r) => (r.summary || "").split("\n")[0].replace(/^Siz bu müraciəti göndərmək istəyirsiniz:\s*/, "").replace(/^Siz\s+/, "");

let TRK_WANT = null;   // view("mine", id): hansı müraciət açılsın
function renderPicker() {
  const has = MINE.length > 0;
  $("trkBody").hidden = !has;
  $("trkNum").textContent = "";
  $("trkPicker").innerHTML = has ? MINE.map((r) => `<button type="button" role="tab" class="pick" data-id="${r.id}"
      aria-selected="${TRK && TRK.id === r.id}"><b>№${r.id}</b> ${esc(shortSummary(r))}</button>`).join("")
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
    ${TRK.answer ? `<div class="answer"><b>Cavab:</b> ${esc(TRK.answer)}</div>` : ""}
    ${["Cavablandı", "Bağlandı"].includes(TRK.status) ? `<div class="reopen">
      <button class="ghost" onclick="this.nextElementSibling.hidden = false; this.hidden = true">Problem həll olunmadı</button>
      <div hidden><label>Nə həll olunmadı? <textarea rows="2" id="re-${TRK.id}"></textarea></label>
      <button onclick="reopenReq(${TRK.id}, this)">Yenidən aç</button></div></div>` : ""}
    <dl><dt>Əlaqə</dt></dl>
    <div class="contact"><div class="pic">${esc(initials(staff ? staff.actor : TRK.department))}</div>
      <div><b>${esc(staff ? staff.actor : TRK.department)}</b><span>${staff ? esc(TRK.department) : "Cavabdeh şöbə"}</span></div></div>`;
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
  t.value = b.dataset.q; t.dispatchEvent(new Event("input")); t.focus(); t.setSelectionRange(t.value.length, t.value.length);
});
$("reqText").addEventListener("input", (e) => { e.target.style.height = "auto"; e.target.style.height = Math.min(e.target.scrollHeight, 220) + "px"; });
$("newBtn").onclick = () => { $("reqText").focus(); $("reqText").scrollIntoView({ behavior: "smooth", block: "center" }); };
$("lumenBtn").onclick = () => ($("chat").hidden ? openChat() : ($("chat").hidden = true));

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
      <div class="faq-card"><p class="faq-a">${esc(r.answer)}</p>${srcLine(r)}</div>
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

function renderOffTopic(r) {
  $("analysisCard").hidden = false; $("analysis").hidden = false;
  $("analysis").innerHTML = `<section class="faq lumen-answer"><h3><span class="spark" aria-hidden="true"></span>Lumen AI</h3><p>${esc(r.answer)}</p></section>`;
}

// ---------- Lumen AI söhbət paneli ----------
let CHAT = [];
function chatBubble(role, html) {
  const d = document.createElement("div");
  d.className = "msg " + role;
  d.innerHTML = html;
  $("chatLog").appendChild(d);
  $("chatLog").scrollTop = $("chatLog").scrollHeight;
  return d;
}
function openChat() {
  $("chat").hidden = false;
  if (!$("chatLog").children.length) chatBubble("bot", "Salam! BDU ilə bağlı sualınızı yazın: ödənişlər, sənədlər, yataqxana, kitabxana, fakültələr. Şəxsi problem yazsanız, onu müraciət kimi aidiyyəti şöbəyə göndərməyə kömək edəcəm.");
  $("chatText").focus();
}
function toRequest(text) {
  $("chat").hidden = true;
  view("home");
  $("reqText").value = text; $("reqText").dispatchEvent(new Event("input"));
  analyze(text);
}
$("chatClose").onclick = () => { $("chat").hidden = true; };
$("chatText").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("chatForm").requestSubmit(); } });
$("chatForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("chatText").value.trim();
  if (text.length < 2) return;
  $("chatText").value = "";
  chatBubble("user", esc(text));
  const wait = chatBubble("bot typing", '<span class="dots"><i>•</i><i>•</i><i>•</i></span>');
  const r = await askLumen(text, CHAT.slice(-6));
  wait.remove();
  CHAT.push({ role: "user", text });
  if (!r) return chatBubble("bot", "Bağlantı xətası. Bir az sonra yenidən yazın.");
  let html;
  if (r.intent === "muraciet") html = `Bu, şəxsi müraciətə oxşayır: məsələnin həlli üçün aidiyyəti şöbə (ehtimal ki, <b>${esc(r.dept)}</b>) lazımdır.
      <button class="msg-btn">Müraciət kimi göndər</button>`;
  else if (r.intent === "sual" && r.answer) html = `${esc(r.answer)}${srcLine(r)}${r.complete ? "" : `<button class="msg-btn ghost">Dəqiqləşdir: müraciət göndər</button>`}`;
  else if (r.intent === "sual") html = `Bu barədə BDU-nun rəsmi məlumatlarında cavab tapmadım. Sualı müraciət kimi göndərə bilərəm.
      <button class="msg-btn">Sualı göndər (${esc(r.dept)})</button>`;
  else html = esc(r.answer);
  const b = chatBubble("bot", html);
  const btn = b.querySelector(".msg-btn");
  if (btn) btn.onclick = () => toRequest(text);
  CHAT.push({ role: "bot", text: r.answer || r.intent });
});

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
          <div class="faq-q">${esc(m.question)}</div>
          <p class="faq-a">${esc(m.answer)}</p>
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
    PENDING = { text, ...a };
    renderAnalysis();
  } catch (e) { $("analysis").hidden = true; toast(e.message); }
  btn.disabled = false; btn.textContent = "Davam et";
}

// AI işləyərkən: addımlar görünür, sonuncusu "düşünür" animasiyası ilə
function renderLoading(text) {
  const box = $("analysis");
  box.hidden = false;
  box.innerHTML = `<div class="flow" aria-busy="true" aria-live="polite">
      <div class="fstep"><div class="fnum">1</div><div class="fbody">
        <div class="fhead">Siz yazdınız</div><div class="ftext">${esc(text)}</div></div></div>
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
    ? `<div class="q"><b>Bir sual:</b> ${esc(a.missing_info)}
         <input id="extra" placeholder="Cavabınız...">
         <button class="ghost" onclick="addInfo()">Əlavə et və yenidən oxu</button></div>`
    : "";
  box.innerHTML = crisis + `<div class="flow">
      <div class="fstep"><div class="fnum">1</div><div class="fbody">
        <div class="fhead">Siz yazdınız</div>
        <div class="ftext">${esc(a.text)}</div></div></div>

      <div class="fstep"><div class="fnum">2</div><div class="fbody">
        <div class="fhead">AI belə başa düşdü</div>
        <p class="fsum">${esc(a.summary)}</p>
        <div class="meta">
          <span class="chip">${esc(a.category_label)}</span>
          <span class="chip p-${esc(a.priority)}">${esc(a.priority)} prioritet</span>
          <span class="chip">AI əminliyi: ${pct}%</span>
        </div>
        ${a.parts && a.parts.length > 1 ? `<div class="parts"><b>Müraciətdə ${a.parts.length} ayrı məsələ var, hər biri ayrıca yoxlanacaq:</b>
            <ol>${a.parts.map((p) => `<li>${esc(p)}</li>`).join("")}</ol></div>` : ""}
        ${a.doc_hint ? `<div class="doc-hint"><b>Hazır saxlayın:</b> ${esc(a.doc_hint)}. Şöbə bunu sizdən istəyə bilər.</div>` : ""}
        ${question}</div></div>

      <div class="fstep"><div class="fnum go">3</div><div class="fbody">
        <div class="fhead">Hara gedəcək</div>
        <div class="dest">${esc(a.department)}</div>
        ${lowConf ? '<div class="muted">AI tam əmin deyil, ona görə əməkdaş müraciətinizi oxuyub doğru şöbəyə yönləndirəcək.</div>' : ""}
        <button onclick="confirmReq(this)">Bəli, düzgündür, göndər</button>
        <button class="ghost" onclick="editReq()">Düzəlt</button>
        <div class="muted" style="margin-top:8px">Təhlil: ${esc(a.engine || "")}</div></div></div>
    </div>`;
}

function addInfo() {
  const extra = $("extra").value.trim();
  if (!extra) return;
  const text = PENDING.text + "\n(Əlavə məlumat: " + PENDING.missing_info + " " + extra + ")";
  $("reqText").value = text;
  analyze(text);
}

function editReq() { $("analysis").hidden = true; $("reqText").focus(); }

let SENDING = false;
async function confirmReq(btn) {
  const a = PENDING;
  if (!a || SENDING) return;            // iki dəfə klikləmə iki müraciət yaratmasın
  SENDING = true;
  if (btn) btn.disabled = true;
  try {
    let summary = a.summary;
    if (a.parts && a.parts.length > 1) summary += "\nBəndlər: " + a.parts.map((p, i) => `${i + 1}) ${p}`).join(" ");
    if (a.doc_hint) summary += "\nLazım ola biləcək sənəd: " + a.doc_hint;
    summary = summary.slice(0, 600);
    const r = await api("/api/requests", "POST", { text: a.text, summary, category: a.category,
      priority: a.priority, confidence: a.confidence, engine: a.engine });
    $("reqText").value = ""; $("analysis").hidden = true; PENDING = null;
    toast(`Müraciətiniz göndərildi: ${r.department}.`, true);
    await loadMine();
    view("mine", r.id);      // tələbə dərhal müraciətinin izləmə səhifəsini görür
  } catch (e) { toast(e.message); if (btn) btn.disabled = false; }
  finally { SENDING = false; }
}

const mineItem = (r) => `
    <div class="item slip" onclick="view('mine', ${r.id})" tabindex="0" onkeydown="if(event.key==='Enter')this.click()">
      <div class="no" aria-label="Müraciət nömrəsi">${r.id}</div>
      <div class="body">
        <div class="t">${esc(r.summary)}</div>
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
      <span class="rec-no">№${r.id}</span><span class="rec-t">${esc(shortSummary(r))}</span>
      <span class="rec-s s-${STEPS.findIndex((x) => x.s === r.status)}">${esc(r.status)}</span></a>`).join("")
    : '<p class="rec-empty">Hələ müraciətiniz yoxdur. Yuxarıda probleminizi yazın.</p>';
  const active = rows.filter((r) => !["Cavablandı", "Bağlandı"].includes(r.status)).length;
  for (const id of ["mineBadge", "mineBadge2"]) { $(id).textContent = active; $(id).hidden = !active; }
  if ($("bellDot")) $("bellDot").hidden = !rows.some((r) => r.status === "Cavablandı");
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
    <li><b>${esc(x.status)}</b> · ${esc(x.actor)}<br>${x.note ? esc(x.note) + "<br>" : ""}<span class="when">${fmt(x.at)}</span></li>`).join("")}</ul>`;
}

// ---------------- Əməkdaş ----------------
$("statusFilter").onchange = () => loadInbox();

async function loadInbox() {
  const st = $("statusFilter").value;
  const rows = await api("/api/requests" + (st ? "?status=" + encodeURIComponent(st) : ""));
  $("inbox").innerHTML = rows.length ? rows.map((r) => listItem(r, "openDetail")).join("") : '<div class="empty"><div class="ic">📭</div>Bu filtrə uyğun müraciət yoxdur.</div>';
}

function listItem(r, fn) {
  return `<div class="item slip ${CURRENT === r.id ? "active" : ""}" onclick="${fn}(${r.id})">
      <div class="no" aria-label="Müraciət nömrəsi">${r.id}</div>
      <div class="body">
        <div class="t">${esc(r.summary)}</div>
        <div class="meta">${chips(r)}</div>
        <div class="sub">${esc(r.student)}, ${fmt(r.created_at)}</div>
      </div>
    </div>`;
}

async function openDetail(id, target = "detail") {
  CURRENT = id;
  const r = await api("/api/requests/" + id);
  const deptOpts = DEPTS.filter((d) => d.name !== r.department).map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join("");
  $(target).innerHTML = `
    <h2>Müraciət #${r.id}</h2>
    ${stepper(r.status)}
    <div class="meta">${chips(r)}<span class="chip">AI əminliyi: ${Math.round((r.confidence || 0) * 100)}%</span></div>
    <p><b>${esc(r.student)}</b>${[r.faculty, r.specialty, r.course ? r.course + "-ci kurs" : ""].filter(Boolean).map((x) => " · " + esc(x)).join("")}
      ${r.pay_form ? `<span class="chip">${esc(r.pay_form)}</span>` : ""}</p>
    <p class="pre"><b>Xülasə:</b> ${esc(r.summary)}</p>
    <div class="orig"><b>Tələbənin mətni:</b><br>${esc(r.text).replace(/\n/g, "<br>")}</div>
    ${r.answer ? `<div class="answer"><b>Cavab:</b> ${esc(r.answer)}</div>` : ""}
    ${r.confidential && ME.role === "admin"
      ? '<p class="muted">Məxfi müraciət: əməliyyatları yalnız psixoloji yardım sektoru apara bilər.</p>'
      : `
    <h2 style="margin-top:16px">Əməliyyatlar</h2>
    <button onclick="setStatus(${r.id}, 'İcrada', '${target}')">İcraya götür</button>
    <button class="ghost" onclick="setStatus(${r.id}, 'Bağlandı', '${target}')">Bağla</button>
    <label>Cavab <textarea id="ans-${target}" rows="4" placeholder="Tələbəyə cavab..."></textarea></label>
    <button class="ghost" onclick="aiDraft(${r.id}, '${target}', this)">AI qaralama</button>
    <button onclick="sendAnswer(${r.id}, '${target}')">Cavabı göndər</button>
    <label>Başqa şöbəyə ötür
      <select id="fw-${target}">${deptOpts}</select></label>
    <button class="ghost" onclick="forwardReq(${r.id}, '${target}')">Ötür</button>`}
    <h2 style="margin-top:16px">Tarixçə</h2>
    ${timeline(r.history)}`;
  // telefonda təfərrüat siyahının altında açılır: ora sürüşdür
  if (window.innerWidth < 900) $(target).scrollIntoView({ behavior: "smooth", block: "start" });
  if (ME.role === "staff") loadInbox(); else loadAdmin(false);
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
  await api(`/api/requests/${id}/forward`, "POST", { department_id: +$("fw-" + target).value });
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
    : "") + (s.faq_shown ? `<p class="muted">Hazır cavab (FAQ və Lumen AI) ${s.faq_shown} dəfə qiymətləndirilib: ${s.faq_resolved} tələbənin sualı müraciətsiz cavablanıb.</p>` : "");
  $("byCat").innerHTML = bars(s.by_category);
  $("overdue").innerHTML = s.overdue.length ? s.overdue.map((o) => `
    <div class="item" onclick="openDetail(${o.id}, 'adminDetail')"><div class="t">#${o.id} · ${esc(o.summary)}</div>
    <div class="sub">${esc(o.department)} · ${fmt(o.created_at)}</div></div>`).join("") : '<div class="empty"><div class="ic">✅</div>Gecikən müraciət yoxdur.</div>';
  // Yönləndirilməli: bu şöbəyə (Sənədlər və Müraciətlərlə iş) düşən açıq müraciətlər
  const all = await api("/api/requests");
  const triage = all.filter((r) => r.department === ME.department && !["Cavablandı", "Bağlandı"].includes(r.status));
  $("triageList").innerHTML = triage.length ? triage.map((r) => listItem(r, "openTriage")).join("")
    : '<div class="empty">Yönləndirilməli müraciət yoxdur: AI hamısını şöbələrə çatdırıb.</div>';
  if (withList) {
    const rows = all;
    $("allList").innerHTML = rows.length ? rows.map((r) => listItem(r, "openAdminDetail")).join("") : '<div class="empty"><div class="ic">📭</div>Hələ heç bir müraciət yoxdur.</div>';
  }
}
function openAdminDetail(id) { openDetail(id, "adminDetail"); }
function openTriage(id) { openDetail(id, "triageDetail"); }

boot();
