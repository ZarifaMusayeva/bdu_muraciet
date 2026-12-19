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
  if (!$("lu").value.trim() || !$("lp").value) { $("loginErr").textContent = "İstifadəçi adı və parolu daxil edin."; return; }
  try {
    const { token } = await api("/api/login", "POST", { username: $("lu").value, password: $("lp").value });
    TOKEN = token;
    try { localStorage.setItem("bdu_token", token); } catch (e) {}
    await boot();
  } catch (e) { $("loginErr").textContent = e.message; }
};
$("lp").addEventListener("keydown", (e) => { if (e.key === "Enter") $("loginBtn").click(); });

function logout() {
  TOKEN = null;
  try { localStorage.removeItem("bdu_token"); } catch (e) {}
  location.reload();
}

async function boot() {
  try { ME = await api("/api/me"); } catch (e) { TOKEN = null; return show("login"); }
  DEPTS = await api("/api/departments");
  const roleName = { student: "Tələbə", staff: ME.department, admin: "Rəhbərlik" }[ME.role];
  $("who").innerHTML = `<span>${esc(ME.full_name)} · ${esc(roleName)}</span><button onclick="logout()">Çıxış</button>`;
  show(ME.role);
  if (ME.role === "student") loadMine();
  if (ME.role === "staff") { $("inboxTitle").textContent = ME.department + ": müraciətlər"; loadInbox(); }
  if (ME.role === "admin") loadAdmin();
}

function show(id) {
  for (const s of ["login", "student", "staff", "admin"]) $(s).hidden = s !== id;
}

// ---------------- Tələbə ----------------
$("analyzeBtn").onclick = () => analyze($("reqText").value);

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
  const question = a.missing_info
    ? `<div class="q"><b>Bir sual:</b> ${esc(a.missing_info)}
         <input id="extra" placeholder="Cavabınız...">
         <button class="ghost" onclick="addInfo()">Əlavə et və yenidən oxu</button></div>`
    : "";
  box.innerHTML = `<div class="flow">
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
        ${question}</div></div>

      <div class="fstep"><div class="fnum go">3</div><div class="fbody">
        <div class="fhead">Hara gedəcək</div>
        <div class="dest">→ ${esc(a.department)}</div>
        ${lowConf ? '<div class="muted">AI tam əmin deyil, ona görə əməkdaş müraciətinizi oxuyub doğru şöbəyə yönləndirəcək.</div>' : ""}
        <button onclick="confirmReq()">Bəli, düzgündür, göndər</button>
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

async function confirmReq() {
  const a = PENDING;
  try {
    await api("/api/requests", "POST", { text: a.text, summary: a.summary, category: a.category,
      priority: a.priority, confidence: a.confidence, engine: a.engine });
    $("reqText").value = ""; $("analysis").hidden = true; PENDING = null;
    toast("Müraciətiniz göndərildi və şöbəyə yönləndirildi.", true);
    loadMine();
  } catch (e) { toast(e.message); }
}

async function loadMine() {
  const rows = await api("/api/requests");
  $("myList").innerHTML = rows.length ? rows.map((r) => `
    <div class="item" onclick="this.querySelector('.more').hidden = !this.querySelector('.more').hidden; loadTimeline(${r.id}, this)">
      <div class="t">#${r.id} · ${esc(r.summary)}</div>
      ${stepper(r.status)}
      <div class="meta">${chips(r)}</div>
      <div class="sub">Göndərildi: ${fmt(r.created_at)}</div>
      ${r.answer ? `<div class="answer"><b>Cavab:</b> ${esc(r.answer)}</div>` : ""}
      <div class="more" hidden></div>
    </div>`).join("") : '<div class="empty"><div class="ic">📝</div>Hələ müraciətiniz yoxdur.<br>Yuxarıdakı sahədə probleminizi yazın, qalanını sistem edəcək.</div>';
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
  return `<div class="item ${CURRENT === r.id ? "active" : ""}" onclick="${fn}(${r.id})">
      <div class="t">#${r.id} · ${esc(r.summary)}</div>
      <div class="meta">${chips(r)}</div>
      <div class="sub">${esc(r.student)} · ${fmt(r.created_at)}</div>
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
    <p><b>${esc(r.student)}</b>${r.faculty ? " · " + esc(r.faculty) : ""}</p>
    <p><b>Xülasə:</b> ${esc(r.summary)}</p>
    <div class="orig"><b>Tələbənin mətni:</b><br>${esc(r.text).replace(/\n/g, "<br>")}</div>
    ${r.answer ? `<div class="answer"><b>Cavab:</b> ${esc(r.answer)}</div>` : ""}
    <h2 style="margin-top:16px">Əməliyyatlar</h2>
    <button onclick="setStatus(${r.id}, 'İcrada', '${target}')">İcraya götür</button>
    <button class="ghost" onclick="setStatus(${r.id}, 'Bağlandı', '${target}')">Bağla</button>
    <label>Cavab <textarea id="ans-${target}" rows="4" placeholder="Tələbəyə cavab..."></textarea></label>
    <button class="ghost" onclick="aiDraft(${r.id}, '${target}', this)">AI qaralama</button>
    <button onclick="sendAnswer(${r.id}, '${target}')">Cavabı göndər</button>
    <label>Başqa şöbəyə ötür
      <select id="fw-${target}">${deptOpts}</select></label>
    <button class="ghost" onclick="forwardReq(${r.id}, '${target}')">Ötür</button>
    <h2 style="margin-top:16px">Tarixçə</h2>
    ${timeline(r.history)}`;
  if (ME.role === "staff") loadInbox(); else loadAdmin(false);
}

async function setStatus(id, status, target) {
  await api(`/api/requests/${id}/status`, "POST", { status });
  openDetail(id, target);
}

async function aiDraft(id, target, btn) {
  btn.disabled = true; btn.textContent = "Yazır...";
  try { $("ans-" + target).value = (await api(`/api/requests/${id}/draft`, "POST")).draft; }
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
    <div class="kpi ${s.overdue.length ? "bad" : ""}"><div class="v">${s.overdue.length}</div><div class="l">${s.sla_days} gündən çox gecikən</div></div>`;
  loadRadar();
  $("byDept").innerHTML = bars(s.by_department);
  $("byCat").innerHTML = bars(s.by_category);
  $("overdue").innerHTML = s.overdue.length ? s.overdue.map((o) => `
    <div class="item" onclick="openDetail(${o.id}, 'adminDetail')"><div class="t">#${o.id} · ${esc(o.summary)}</div>
    <div class="sub">${esc(o.department)} · ${fmt(o.created_at)}</div></div>`).join("") : '<div class="empty"><div class="ic">✅</div>Gecikən müraciət yoxdur.</div>';
  if (withList) {
    const rows = await api("/api/requests");
    $("allList").innerHTML = rows.length ? rows.map((r) => listItem(r, "openAdminDetail")).join("") : '<div class="empty"><div class="ic">📭</div>Hələ heç bir müraciət yoxdur.</div>';
  }
}
function openAdminDetail(id) { openDetail(id, "adminDetail"); }

boot();