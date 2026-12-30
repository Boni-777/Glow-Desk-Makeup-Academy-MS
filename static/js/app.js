/* Navigation, routing and start-up. */
const GROUPS = [
  [null, ["dashboard"]],
  ["g.people", ["students", "instructors", "staff"]],
  ["g.learning", ["courses", "modules", "classes", "timetable", "enrollments", "attendance", "assessments", "progress", "certificates"]],
  ["g.finance", ["installments", "payments"]],
  ["g.studio", ["inventory", "reports", "announcements"]],
  ["g.system", ["users", "settings", "account"]]
];
function allowed(page) {
  const role = BOOT.user.role;
  if (page === "dashboard" || page === "account") return true;
  if (page === "users" || page === "settings") return role === "admin";
  if (page === "progress") return true;
  if (page === "reports") return role !== "student";
  if (page === "announcements") return !!BOOT.meta.announcements;
  return !!BOOT.meta[page];
}

async function appShell(page, sub) {
  if (!allowed(page)) page = "dashboard";
  const scroll = $(".sidebar")?.scrollTop || 0;
  appEl.innerHTML = `<div class="shell"><aside class="sidebar">${brand()}<nav>${GROUPS.map(([group, pages]) => {
    const links = pages.filter(allowed);
    return links.length ? `${group ? `<h4>${t(group)}</h4>` : ""}${links.map(p => `<a href="#/app/${p}" class="${p === page ? "on" : ""}" ${p === page ? 'aria-current="page"' : ""}>${icon(p)}<span>${t("p." + p)}</span></a>`).join("")}` : "";
  }).join("")}<a href="#/" id="signout">${icon("out")}<span>${t("auth.signout")}</span></a></nav></aside>
  <div><header class="top"><div class="controls"><button class="btn ghost icon menu-btn" aria-label="${t("c.menu")}">${icon("menu")}</button><h1>${t("p." + page)}</h1></div>
    <div class="controls"><button class="btn ghost icon" id="bell" aria-label="${t("c.notifications")}" aria-expanded="false">${icon("bell")}</button>${controls()}</div></header>
    <div class="drop" id="drop" hidden></div><main id="view"><p class="muted">${t("c.loading")}</p></main>${footer()}</div></div>`;
  $(".sidebar").scrollTop = scroll;
  $(".menu-btn").onclick = e => { e.stopPropagation(); $(".shell").classList.toggle("open"); };
  $(".shell").onclick = e => { if (e.target.classList.contains("shell")) e.target.classList.remove("open"); };
  $("#signout").onclick = async e => { e.preventDefault(); await api("logout", "POST"); await boot(); location.hash = "#/"; };
  $("#bell").onclick = () => { const d = $("#drop"); d.hidden = !d.hidden; $("#bell").setAttribute("aria-expanded", String(!d.hidden)); };
  refreshNotifications();

  if (page === "dashboard") await dashboardPage();
  else if (page === "timetable") await timetablePage();
  else if (page === "attendance") await attendancePage();
  else if (page === "progress") await progressPage();
  else if (page === "reports") await reportsPage(sub);
  else if (page === "users") await usersPage();
  else if (page === "settings") settingsPage();
  else if (page === "account") await accountPage();
  else if (page === "students") await crudPage("students", view(), [{ label: "c.view", run: studentProfile }]);
  else if (page === "certificates") await crudPage("certificates", view(), [{ label: "c.view", run: showCertificate, show: r => r.status === "Issued" }]);
  else await crudPage(page);
}

async function refreshNotifications() {
  const { items } = await api("notifications");
  const text = n => {
    const p = { ...n.params };
    if (p.amount !== undefined) p.amount = money(p.amount);
    if (p.name_am && lang === "am") p.name = p.name_am;
    return n.key === "note.announcement" ? loc(n, "title") : t(n.key, p);
  };
  const bell = $("#bell");
  if (!bell) return;
  if (items.length) bell.insertAdjacentHTML("beforeend", `<span class="badge">${items.length}</span>`);
  $("#drop").innerHTML = items.map(n => `<a href="#/app/${n.page}">${esc(text(n))}</a>`).join("") || `<p style="padding:10px">${t("c.none_new")}</p>`;
}

async function boot() {
  BOOT = await api("bootstrap");
}
let turn = 0;
async function route() {
  const mine = ++turn;
  const [, first = "", second = "", third = ""] = location.hash.split("/");
  if (modal.open) modal.close();
  document.documentElement.lang = lang;
  try {
    if (first === "app") {
      if (!BOOT.user) return void (location.hash = "#/login");
      await appShell(second || "dashboard", third);
    } else if (first === "login" || first === "register") {
      if (BOOT.user) return void (location.hash = "#/app/dashboard");
      first === "login" ? loginPage() : registerPage();
    } else if (first === "forgot") forgotPage();
    else if (first === "reset") resetPage();
    else if (first === "verify") verifyPage(second);
    else homePage();
    document.title = schoolName();
  } catch (e) {
    if (mine === turn) toast(errorText(e), true);
  }
}

document.addEventListener("click", e => {
  if (e.target.closest("[data-theme-toggle]")) {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    store.set("glow-theme", next);
    route();
  } else if (e.target.closest("[data-lang-toggle]")) {
    lang = lang === "en" ? "am" : "en";
    store.set("glow-lang", lang);
    route();
  } else if (!e.target.closest("#bell,#drop") && $("#drop")) $("#drop").hidden = true;
});
addEventListener("hashchange", () => { window.scrollTo(0, 0); route(); });
boot().then(route).catch(e => toast(errorText(e), true));
