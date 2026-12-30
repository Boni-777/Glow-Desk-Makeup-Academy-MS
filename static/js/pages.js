/* Signed-in pages. */
const PAGE_SIZE = 12;
const view = () => $("#view");
const TONE = { Active: "ok", Present: "ok", Paid: "ok", OK: "ok", Issued: "ok", Completed: "ok", Graduated: "ok", Late: "warn", Applicant: "warn", Upcoming: "warn", Low: "warn", Paused: "warn", Excused: "warn", Absent: "bad", Overdue: "bad", Revoked: "bad", Dropped: "bad", Withdrawn: "bad", Inactive: "bad" };
const tag = v => `<span class="tag ${TONE[v] || ""}">${esc(val(v))}</span>`;
const MONEY_COLUMNS = ["fee", "amount", "paid", "balance", "discount", "unit_cost", "value", "overdue", "billed"];

function cell(row, column) {
  if (column + "_label" in row) return esc(loc(row, column + "_label") || "—");
  const v = row[column];
  if (MONEY_COLUMNS.includes(column)) return money(v);
  if (["status", "state"].includes(column)) return tag(v);
  if (/(_date|_on)$/.test(column)) return date(v);
  if (["name", "item_name", "title", "class", "course", "item"].includes(column)) return esc(loc(row, column) || "—");
  if (column === "course_label") return esc(loc(row, "course_label"));
  return esc(val(v));
}

/* A searchable, filterable, paged table. */
function dataTable(host, rows, columns, actions) {
  const state = { q: "", page: 1, filter: {} };
  const filterable = columns.filter(c => ["status", "state", "category", "method", "level", "audience", "weekday", "course_id", "class_id", "instructor_id"].includes(c));
  const plain = (r, c) => { const d = document.createElement("div"); d.innerHTML = cell(r, c); return d.textContent; };
  host.innerHTML = `<div class="tools"><input type="search" placeholder="${t("c.search")}" aria-label="${t("c.search")}">${filterable.map(c => {
    const values = [...new Set(rows.map(r => plain(r, c)))].filter(v => v !== "—").sort();
    return `<select data-filter="${c}" aria-label="${t("f." + c)}"><option value="">${t("f." + c)}: ${t("c.all")}</option>${values.map(v => `<option>${esc(v)}</option>`).join("")}</select>`;
  }).join("")}</div><div class="panel scroll"><table><thead><tr>${columns.map(c => `<th>${t("f." + c).replace(/ \((English|እንግሊዝኛ)\)/, "")}</th>`).join("")}${actions ? `<th>${t("c.actions")}</th>` : ""}</tr></thead><tbody></tbody></table></div><div class="pager"></div>`;
  const draw = () => {
    const shown = rows.filter(r => (!state.q || columns.map(c => plain(r, c)).join(" ").toLowerCase().includes(state.q)) && Object.entries(state.filter).every(([c, v]) => !v || plain(r, c) === v));
    const pages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
    state.page = Math.min(state.page, pages);
    const slice = shown.slice((state.page - 1) * PAGE_SIZE, state.page * PAGE_SIZE);
    $("tbody", host).innerHTML = slice.map(r => `<tr data-id="${r.id}">${columns.map(c => `<td>${cell(r, c)}</td>`).join("")}${actions ? `<td class="acts">${actions.map((a, i) => (!a.show || a.show(r) ? `<button class="btn ghost small" data-action="${i}">${t(a.label)}</button> ` : "")).join("")}</td>` : ""}</tr>`).join("") || `<tr><td colspan="${columns.length + 1}">${t("c.empty")}</td></tr>`;
    $(".pager", host).innerHTML = `<span>${t("c.page", { page: state.page, pages, total: shown.length })}</span><span><button class="btn ghost small" data-step="-1" ${state.page === 1 ? "disabled" : ""}>${t("c.prev")}</button> <button class="btn ghost small" data-step="1" ${state.page === pages ? "disabled" : ""}>${t("c.next")}</button></span>`;
    $$("[data-action]", host).forEach(b => (b.onclick = () => actions[b.dataset.action].run(rows.find(r => r.id === Number(b.closest("tr").dataset.id)))));
    $$("[data-step]", host).forEach(b => (b.onclick = () => { state.page += Number(b.dataset.step); draw(); }));
  };
  $("input[type=search]", host).oninput = e => { state.q = e.target.value.trim().toLowerCase(); state.page = 1; draw(); };
  $$("[data-filter]", host).forEach(s => (s.onchange = () => { state.filter[s.dataset.filter] = s.value; state.page = 1; draw(); }));
  draw();
}

async function recordForm(name, record, done) {
  const res = BOOT.meta[name];
  const fields = res.fields.filter(f => !(record && f.create_only) && f.name !== "certificate_no");
  const options = {};
  await Promise.all(fields.filter(f => f.type === "ref").map(async f => (options[f.name] = (await api("options/" + f.ref)).items)));
  const defaults = record || { enrollment_date: isoToday(), enrolled_on: isoToday(), payment_date: isoToday(), attendance_date: isoToday(), assessment_date: isoToday(), discount: 0, status: ["students", "courses", "instructors", "staff", "enrollments"].includes(name) ? "Active" : "", audience: "all" };
  openModal(`<h2>${t(record ? "c.edit_title" : "c.add_title")}</h2><form><p class="alert form-error" hidden></p><div class="fields">${fields.map(f => inputFor(f, defaults[f.name], options[f.name])).join("")}</div><div class="actions"><button class="btn">${t("c.save")}</button><button type="button" class="btn ghost" data-close>${t("c.cancel")}</button></div></form>`);
  // Assessment modules follow the chosen student's course.
  if (name === "assessments") {
    const enrolment = $("[name=enrollment_id]", modal), module = $("[name=module_id]", modal);
    const narrow = () => {
      const course = options.enrollment_id.find(o => String(o.id) === enrolment.value)?.course_id;
      $$("option", module).forEach(o => { const m = options.module_id.find(x => String(x.id) === o.value); o.hidden = o.disabled = !!(m && course && m.course_id !== course); });
      if (module.selectedOptions[0]?.disabled) module.value = "";
    };
    enrolment.onchange = narrow;
    narrow();
  }
  onSubmit($("form", modal), async data => {
    await api(record ? `records/${name}/${record.id}` : "records/" + name, record ? "PUT" : "POST", data);
    modal.close();
    toast(t("c.saved"));
    done();
  });
}

async function crudPage(name, host = view(), extraActions = []) {
  const res = BOOT.meta[name];
  const { items } = await api("records/" + name);
  const reload = () => route();
  const actions = [...extraActions];
  if (res.can.update) actions.push({ label: "c.edit", run: r => recordForm(name, r, reload) });
  if (res.can.delete) actions.push({ label: "c.delete", run: async r => {
    if (!(await ask(t("c.delete_q")))) return;
    try { await api(`records/${name}/${r.id}`, "DELETE"); toast(t("c.deleted")); reload(); } catch (e) { toast(errorText(e), true); }
  } });
  host.innerHTML = `${res.can.create ? `<div class="tools"><button class="btn push" data-add>+ ${t("c.add")}</button></div>` : ""}<div class="table"></div>`;
  if (res.can.create) $("[data-add]", host).onclick = () => recordForm(name, null, reload);
  dataTable($(".table", host), items, res.columns, actions.length ? actions : null);
}

/* ---------- special pages ---------- */
async function dashboardPage() {
  const [d, notes] = await Promise.all([api("dashboard"), api("notifications")]);
  const news = notes.items.filter(n => n.key === "note.announcement");
  const max = Math.max(1, ...(d.income || []).map(m => m.total));
  const most = Math.max(1, ...(d.by_course || []).map(c => c.n));
  const ethiopian = lang === "am" ? new Intl.DateTimeFormat("am-ET-u-ca-ethiopic", { day: "numeric", month: "long", year: "numeric" }).format(new Date()) + " · " : "";
  view().innerHTML = `<section class="banner"><div><h2>${esc(t("d.hello", { name: BOOT.user.name }))}</h2><p>${esc(ethiopian)}${date(isoToday())}</p></div>${photo("brushes", t("photo.tools"))}</section>
    ${d.applicant ? `<p class="info" style="margin-bottom:16px">${t("d.applicant")}</p>` : ""}
    <div class="stats">${d.stats.map(s => `<div class="stat"><b class="serif">${s.money ? money(s.value) : num(s.value) + s.suffix}</b><span>${t(s.key)}</span></div>`).join("")}</div>
    <div class="two">
    ${d.income ? `<div class="panel"><h3>${t("d.income")}</h3><div class="chart">${d.income.map(m => `<div title="${money(m.total)}"><span>${m.total ? num(Math.round(m.total / 100) / 10) + (lang === "am" ? " ሺ" : "k") : "0"}</span><i style="height:${(m.total / max) * 75}%"></i><span>${MONTHS[lang][m.month - 1]}</span></div>`).join("")}</div></div>` : ""}
    ${d.finance ? `<div class="panel"><h3>${t("d.finance")}</h3>${["billed", "collected", "overdue", "stock"].map(k => `<div class="line"><span>${t("d." + k)}</span><b>${money(d.finance[k])}</b></div>`).join("")}</div>` : ""}
    <div class="panel"><h3>${t("d.today")}</h3>${d.schedule.map(s => `<div class="line"><span><b>${esc(loc(s, "class_id_label"))}</b><br><span class="muted">${esc(s.instructor || "")} · ${esc(s.room || "")}</span></span><span>${s.start_time}–${s.end_time}</span></div>`).join("") || `<p class="muted">${t("d.no_classes")}</p>`}</div>
    ${d.by_course ? `<div class="panel"><h3>${t("d.by_course")}</h3>${d.by_course.map(c => `<div class="line" style="border:0;padding:0"><span>${esc(loc(c, "name"))}</span><b>${c.n}</b></div><div class="meter"><i style="width:${(c.n / most) * 100}%"></i></div>`).join("")}</div>` : ""}
    <div class="panel"><h3>${t("d.news")}</h3>${news.map(n => `<div class="line" style="display:block"><b>${esc(loc(n, "title"))}</b><p class="muted">${esc(loc(n, "body"))}</p></div>`).join("") || `<p class="muted">${t("c.empty")}</p>`}</div>
    </div>`;
}

const progressCard = (p, canIssue) => `<div class="panel"><h3>${esc(p.student)}</h3><p class="muted">${esc(loc(p, "course"))} · ${esc(loc(p, "class"))}</p>
  <div class="line" style="border:0"><span>${t("f.attendance")}</span><b>${p.attendance}%</b></div><div class="meter"><i style="width:${p.attendance}%"></i></div>
  <div class="line" style="border:0"><span>${t("f.average")}</span><b>${p.average}%</b></div><div class="meter"><i style="width:${p.average}%"></i></div>
  ${p.modules.map(m => `<div class="line"><span>${esc(loc(m, "name"))}</span><b>${m.score ?? `<span class="muted">${t("pr.pending")}</span>`}</b></div>`).join("")}
  <p style="margin-top:12px">${Object.entries(p.checks).filter(([k]) => !(k === "fees" && p.balance === null)).map(([k, ok]) => `<span class="tag ${ok ? "ok" : "warn"}">${ok ? "✓" : "○"} ${t("pr." + k)}</span>`).join(" ")}</p>
  ${p.certificate ? `<p style="margin-top:10px"><b>${t("pr.issued", { number: esc(p.certificate.certificate_no) })}</b> ${tag(p.certificate.status)}</p>` : p.eligible && canIssue ? `<p style="margin-top:12px"><button class="btn" data-issue="${p.enrollment_id}">${t("pr.issue")}</button></p>` : ""}</div>`;

async function progressPage() {
  const { items } = await api("progress");
  const canIssue = ["admin", "staff"].includes(BOOT.user.role);
  view().innerHTML = `<div class="tools"><input type="search" placeholder="${t("c.search")}" aria-label="${t("c.search")}"></div><div class="two">${items.map(p => progressCard(p, canIssue)).join("") || `<p>${t("c.empty")}</p>`}</div>`;
  $("input[type=search]").oninput = e => $$(".two>.panel").forEach(c => (c.hidden = !c.textContent.toLowerCase().includes(e.target.value.toLowerCase())));
  $$("[data-issue]").forEach(b => (b.onclick = async () => {
    try { await api("certificates/issue", "POST", { enrollment_id: b.dataset.issue }); toast(t("pr.done")); route(); } catch (e) { toast(errorText(e), true); }
  }));
}

async function studentProfile(student) {
  const [{ items }, res] = [await api("progress"), BOOT.meta.students];
  const own = items.filter(p => p.student_id === student.id);
  const shown = res.fields.filter(f => f.type !== "password" && f.name in student);
  openModal(`<h2>${esc(student.full_name)}</h2>${shown.map(f => `<div class="line"><span class="muted">${t("f." + f.name)}</span><span>${cell(student, f.name === "birth_date" ? "birth_date" : f.name)}</span></div>`).join("")}
    <h3 style="margin:18px 0 10px">${t("st.enrolments")}</h3>${own.map(p => progressCard(p, false) + (p.balance ? `<p><span class="tag warn">${t("f.balance")}: ${money(p.balance)}</span></p>` : "")).join("") || `<p>${t("c.empty")}</p>`}
    <div class="actions" style="margin-top:14px"><button class="btn ghost" data-close>${t("c.close")}</button></div>`);
}

function showCertificate(row) {
  openModal(`<div class="cert"><p>${esc(schoolName())}</p><h1>${t("cert.title")}</h1><p>${t("cert.certifies")}</p><h2>${esc(row.student_label)}</h2><p>${t("cert.completed")}</p><h3>${esc(loc(row, "course_label"))}</h3><p>${date(row.issue_date)} · ${esc(loc(BOOT.settings, "city"))}</p>
    <p style="margin-top:46px">______________________<br>${t("cert.director")}</p><p style="margin-top:20px;font-size:12px">${t("cert.number", { number: esc(row.certificate_no) })}<br>${esc(location.origin)}/#/verify/${esc(row.certificate_no)}</p></div>
    <div class="actions no-print" style="margin-top:14px"><button class="btn" id="print">${t("c.print")}</button><button class="btn ghost" data-close>${t("c.close")}</button></div>`);
  $("#print", modal).onclick = printDialog;
}

async function timetablePage() {
  view().innerHTML = `<h3 style="margin-bottom:10px">${t("tt.week")}</h3><div class="week"></div><h3 style="margin-bottom:10px">${t("tt.list")}</h3><div id="list"></div>`;
  const { items } = await api("records/timetable");
  $(".week").innerHTML = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(day => `<div><h3>${t("v." + day)}</h3>${items.filter(s => s.weekday === day).map(s => `<div class="slot"><b>${s.start_time}–${s.end_time}</b><br>${esc(loc(s, "class_id_label"))}<br><span class="muted">${esc(s.instructor || "")} · ${esc(s.room || "")}</span></div>`).join("") || '<span class="muted">—</span>'}</div>`).join("");
  await crudPage("timetable", $("#list"));
}

let sheet = { class_id: "", date: "" };
async function attendancePage() {
  if (BOOT.user.role === "student") return crudPage("attendance");
  sheet.date ||= isoToday();
  const [classes, enrolments, records] = await Promise.all([api("options/classes"), api("records/enrollments"), api("records/attendance")]);
  view().innerHTML = `<div class="panel" style="margin-bottom:22px"><h3>${t("at.sheet")}</h3><div class="tools"><select id="class" aria-label="${t("f.class_id")}"><option value="">${t("c.choose")}</option>${classes.items.map(c => `<option value="${c.id}" ${String(c.id) === sheet.class_id ? "selected" : ""}>${esc(loc(c, "label"))}</option>`).join("")}</select><input type="date" id="day" max="${isoToday()}" value="${sheet.date}" aria-label="${t("f.date")}"></div><div id="sheet"></div></div><h3 style="margin-bottom:10px">${t("at.history")}</h3><div id="history"></div>`;
  const draw = () => {
    const list = enrolments.items.filter(e => String(e.class_id) === sheet.class_id && e.status === "Active");
    if (!sheet.class_id) return ($("#sheet").innerHTML = `<p class="muted">${t("at.pick")}</p>`);
    if (!list.length) return ($("#sheet").innerHTML = `<p class="muted">${t("at.none")}</p>`);
    $("#sheet").innerHTML = `<form>${list.map(e => {
      const current = records.items.find(a => a.enrollment_id === e.id && a.attendance_date === sheet.date)?.status;
      return `<div class="line"><b>${esc(e.student_id_label)}</b><span class="seg">${["Present", "Late", "Absent", "Excused"].map(s => `<label><input type="radio" name="m${e.id}" value="${s}" ${current === s ? "checked" : ""}><span>${t("v." + s)}</span></label>`).join("")}</span></div>`;
    }).join("")}<div class="actions"><button type="button" class="btn ghost" id="all">${t("at.all")}</button><button class="btn">${t("at.save")}</button></div></form>`;
    $("#all").onclick = () => $$('#sheet input[value="Present"]').forEach(i => (i.checked = true));
    onSubmit($("#sheet form"), async data => {
      const marks = Object.fromEntries(Object.entries(data).map(([k, v]) => [k.slice(1), v]));
      await api("attendance-sheet", "POST", { date: sheet.date, marks });
      toast(t("c.saved"));
      route();
    });
  };
  $("#class").onchange = e => { sheet.class_id = e.target.value; draw(); };
  $("#day").onchange = e => { sheet.date = e.target.value || isoToday(); draw(); };
  draw();
  await crudPage("attendance", $("#history"));
}

async function reportsPage(name) {
  const role = BOOT.user.role;
  const list = role === "instructor" ? ["attendance", "performance"] : role === "staff" ? ["payments", "balances", "attendance", "enrollment", "stock"] : ["payments", "balances", "attendance", "performance", "enrollment", "stock"];
  const current = list.includes(name) ? name : list[0];
  const dated = ["payments", "attendance", "enrollment"].includes(current);
  view().innerHTML = `<div class="tabs">${list.map(r => `<a href="#/app/reports/${r}" class="${r === current ? "on" : ""}">${t("r." + r)}</a>`).join("")}</div><div class="tools">${dated ? `<label><span>${t("c.from")}</span><input type="date" id="from"></label><label><span>${t("c.to")}</span><input type="date" id="to"></label>` : ""}<button class="btn ghost push" id="csv">${t("c.csv")}</button><button class="btn" id="print">${t("c.print")}</button></div><div class="print-head"><h2>${esc(schoolName())}</h2><p>${t("r." + current)} · ${date(isoToday())}</p></div><div class="panel scroll" id="out"></div>`;
  let data;
  const load = async () => {
    data = await api(`reports/${current}?from=${$("#from")?.value || ""}&to=${$("#to")?.value || ""}`);
    const totals = data.money.map(c => `${t("f." + c)}: ${money(data.rows.reduce((a, r) => a + Number(r[c] || 0), 0))}`).join(" · ");
    $("#out").innerHTML = `<table><thead><tr>${data.columns.map(c => `<th>${t("f." + c)}</th>`).join("")}</tr></thead><tbody>${data.rows.map(r => `<tr>${data.columns.map(c => `<td>${cell(r, c)}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${data.columns.length}">${t("c.empty")}</td></tr>`}</tbody></table>${totals ? `<p style="margin-top:12px"><b>${t("c.total")} — ${totals}</b></p>` : ""}`;
  };
  $$("#from,#to").forEach(i => (i.onchange = load));
  $("#print").onclick = () => window.print();
  $("#csv").onclick = () => {
    const safe = v => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; return `"${s.replace(/"/g, '""')}"`; };
    const raw = (r, c) => (data.money.includes(c) || typeof r[c] === "number" ? r[c] : /_date$/.test(c) ? r[c] : ["class", "course", "item"].includes(c) ? loc(r, c) : val(r[c]));
    const csv = [data.columns.map(c => safe(t("f." + c))).join(","), ...data.rows.map(r => data.columns.map(c => safe(raw(r, c))).join(","))].join("\r\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv" }));
    link.download = `${current}-${isoToday()}.csv`;
    link.click();
    URL.revokeObjectURL(link.href);
  };
  await load();
}

async function usersPage() {
  const { items } = await api("users");
  view().innerHTML = `<p class="info" style="margin-bottom:14px">${t("u.hint")}</p><div class="panel scroll"><table><thead><tr><th>${t("f.full_name")}</th><th>${t("f.email")}</th><th>${t("f.role")}</th><th>${t("f.status")}</th><th>${t("c.actions")}</th></tr></thead><tbody>${items.map(u => `<tr><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td>${t("v." + u.role)}</td><td>${tag(u.active ? "Active" : "Inactive")} ${u.reset_requested ? `<span class="tag warn">${t("u.requested")}</span>` : ""}</td><td class="acts"><button class="btn ghost small" data-code="${u.id}">${t("u.code")}</button> ${u.id !== BOOT.user.id ? `<button class="btn ghost small" data-toggle="${u.id}">${t(u.active ? "u.disable" : "u.enable")}</button>` : ""}</td></tr>`).join("")}</tbody></table></div>`;
  $$("[data-code]").forEach(b => (b.onclick = async () => {
    const user = items.find(u => u.id === Number(b.dataset.code));
    const { code } = await api(`users/${user.id}/reset-code`, "POST");
    openModal(`<p>${esc(t("u.code_is", { name: user.name }))}</p><div class="code">${code}</div><button class="btn ghost" data-close>${t("c.close")}</button>`);
  }));
  $$("[data-toggle]").forEach(b => (b.onclick = async () => { await api(`users/${b.dataset.toggle}/toggle`, "POST"); route(); }));
}

function settingsPage() {
  const names = ["school", "school_am", "city", "city_am", "phone", "min_attendance", "pass_score"];
  view().innerHTML = `<div class="panel"><form><p class="alert form-error" hidden></p><div class="fields">${names.map(n => inputFor({ name: n, type: n === "min_attendance" || n === "pass_score" ? "int" : "text", required: true }, BOOT.settings[n], [])).join("")}</div><div class="actions"><button class="btn">${t("c.save")}</button></div></form></div>`;
  onSubmit($("#view form"), async data => { await api("settings", "PUT", data); await boot(); toast(t("c.saved")); route(); });
}

async function accountPage() {
  const profile = BOOT.user.role === "student" ? await api("profile") : null;
  view().innerHTML = `<div class="two">${profile ? `<div class="panel"><h3>${t("pf.title")}</h3><form id="profile"><p class="alert form-error" hidden></p><div class="fields">${profile.fields.map(f => inputFor(f, profile.record[f.name], [])).join("")}</div><div class="actions"><button class="btn">${t("c.save")}</button></div></form></div>` : ""}
    <div class="panel"><h3>${t("pf.password")}</h3><p class="muted">${esc(BOOT.user.email)} · ${t("v." + BOOT.user.role)}</p><form id="password" style="margin-top:12px"><p class="alert form-error" hidden></p>${["current_password", "password", "confirm_password"].map(n => inputFor({ name: n, type: "password", required: true }, "", [])).join("")}<small class="muted">${t("auth.rule")}</small><button class="btn">${t("pf.password")}</button></form></div></div>`;
  if (profile) onSubmit($("#profile"), async data => { await api("profile", "PUT", data); toast(t("c.saved")); });
  onSubmit($("#password"), async data => { await api("password", "POST", data); await boot(); toast(t("pf.changed")); route(); });
}
