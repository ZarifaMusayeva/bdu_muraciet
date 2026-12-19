// BDU müraciətlər: sadə frontend (framework-süz)
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (iso) => iso ? new Date(iso).toLocaleString("az-AZ", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";

let TOKEN = null;
try { TOKEN = localStorage.getItem("bdu_token"); } catch (e) {}
let ME = null, DEPTS = [], CURRENT = null, PENDING = null;

async function api(path, method = "GET", body) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", ...(TOKEN ? { Authorization: "Bearer " + TOKEN } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Xəta: " + res.status);
  return data;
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
  if (text.trim().length < 5) return;
  const btn = $("analyzeBtn");
  btn.disabled = true; btn.textContent = "AI oxuyur...";
  try {
    const a = await api("/api/requests/analyze", "POST", { text });
    PENDING = { text, ...a };
    renderAnalysis();
  } catch (e) { alert(e.message); }
  btn.disabled = false; btn.textContent = "Davam et";
}

function renderAnalysis() {
  const a = PENDING, box = $("analysis");
  box.hidden = false;
  const question = a.missing_info
    ? `<div class="q"><b>Bir sual:</b> ${esc(a.missing_info)}
         <input id="extra" placeholder="Cavabınız...">
         <button onclick="addInfo()">Əlavə et</button></div>`
    : "";
  box.innerHTML = `<div class="ai-box">
      <div><b>Müraciətinizi belə başa düşdük:</b></div>
      <p>${esc(a.summary)}</p>
      <div class="meta">
        <span class="chip">→ ${esc(a.department)}</span>
        <span class="chip p-${esc(a.priority)}">${esc(a.priority)} prioritet</span>
        <span class="chip">${esc(a.category_label)}</span>
        <span class="chip">AI əminliyi: ${Math.round(a.confidence * 100)}%</span>
      </div>
      ${question}
      <button onclick="confirmReq()">Bəli, düzgündür, göndər</button>
      <button class="ghost" onclick="editReq()">Düzəlt</button>
      <div class="muted" style="margin-top:8px">Təhlil: ${esc(a.engine || "")}</div>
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
    loadMine();
  } catch (e) { alert(e.message); }
}

async function loadMine() {
  const rows = await api("/api/requests");
  $("myList").innerHTML = rows.length ? rows.map((r) => `
    <div class="item" onclick="this.querySelector('.more').hidden = !this.querySelector('.more').hidden; loadTimeline(${r.id}, this)">
      <div class="t">#${r.id} · ${esc(r.summary)}</div>
      <div class="meta">${chips(r)}</div>
      <div class="sub">Göndərildi: ${fmt(r.created_at)}</div>
      ${r.answer ? `<div class="answer"><b>Cavab:</b> ${esc(r.answer)}</div>` : ""}
      <div class="more" hidden></div>
    </div>`).join("") : '<p class="muted">Hələ müraciətiniz yoxdur.</p>';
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
  $("inbox").innerHTML = rows.length ? rows.map((r) => listItem(r, "openDetail")).join("") : '<p class="muted">Müraciət yoxdur.</p>';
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
  catch (e) { alert(e.message); }
  btn.disabled = false; btn.textContent = "AI qaralama";
}

async function sendAnswer(id, target) {
  const answer = $("ans-" + target).value.trim();
  if (!answer) return alert("Cavab boşdur");
  await api(`/api/requests/${id}/answer`, "POST", { answer });
  openDetail(id, target);
}

async function forwardReq(id, target) {
  await api(`/api/requests/${id}/forward`, "POST", { department_id: +$("fw-" + target).value });
  if (ME.role === "staff") { $("detail").innerHTML = '<p class="muted">Müraciət ötürüldü.</p>'; CURRENT = null; loadInbox(); }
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

async function loadAdmin(withList = true) {
  const s = await api("/api/stats");
  const open = s.by_status["Yönləndirildi"] + s.by_status["İcrada"] + s.by_status["Qəbul edildi"];
  $("kpis").innerHTML = `
    <div class="kpi"><div class="v">${s.total}</div><div class="l">Cəmi müraciət</div></div>
    <div class="kpi"><div class="v">${open}</div><div class="l">Açıq müraciət</div></div>
    <div class="kpi"><div class="v">${s.avg_response_hours ?? "–"}</div><div class="l">Orta cavab müddəti (saat)</div></div>
    <div class="kpi ${s.overdue.length ? "bad" : ""}"><div class="v">${s.overdue.length}</div><div class="l">${s.sla_days} gündən çox gecikən</div></div>
    <div class="kpi"><div class="v">${s.avg_forwards}</div><div class="l">Orta ötürülmə sayı (ping-pong)</div></div>`;
  $("byDept").innerHTML = bars(s.by_department);
  $("byCat").innerHTML = bars(s.by_category);
  $("overdue").innerHTML = s.overdue.length ? s.overdue.map((o) => `
    <div class="item" onclick="openDetail(${o.id}, 'adminDetail')"><div class="t">#${o.id} · ${esc(o.summary)}</div>
    <div class="sub">${esc(o.department)} · ${fmt(o.created_at)}</div></div>`).join("") : '<p class="muted">Gecikən müraciət yoxdur.</p>';
  try {
    const radar = await api("/api/radar");
    $("radar").innerHTML = radar.length ? radar.map((g) => `
      <div class="item radar-item" onclick="openDetail(${g.request_ids[0]}, 'adminDetail')">
        <div class="t">⚠️ ${esc(g.title)}</div>
        <div class="meta"><span class="chip late">${g.count} müraciət</span><span class="chip">${esc(g.department)}</span></div>
        <div class="sub">Mümkün insident: eyni problemi bir neçə tələbə yazıb. Müraciətlər: ${g.request_ids.map((i) => "#" + i).join(", ")}</div>
      </div>`).join("") : '<p class="muted">Kütləvi problem aşkarlanmayıb.</p>';
  } catch (e) { $("radar").innerHTML = '<p class="muted">Radar əlçatan deyil.</p>'; }
  if (withList) {
    const rows = await api("/api/requests");
    $("allList").innerHTML = rows.map((r) => listItem(r, "openAdminDetail")).join("");
  }
}
function openAdminDetail(id) { openDetail(id, "adminDetail"); }

boot();
