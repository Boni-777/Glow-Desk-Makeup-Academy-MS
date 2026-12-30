/* Public website, sign in, sign up, password recovery, certificate check. */
const schoolName = () => loc(BOOT.settings, "school");
const LOGO = '<svg class="logo" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="19"/><path d="M11 29V12l9 11 9-11v17"/><path class="spark" d="M20 5l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5z"/></svg>';
const footer = () => `<footer class="legal"><span>${LOGO} ${esc(schoolName())}</span><span>© ${new Date().getFullYear()} ${esc(schoolName())}. ${t("foot.rights")}</span></footer>`;
const brand = () => `<a class="brand" href="#/">${LOGO}<span>${esc(schoolName())}</span></a>`;

function homePage() {
  const picture = c => (c.category === "Hair" ? "hair" : /bridal/i.test(c.name) ? "pink" : "brushes");
  appEl.innerHTML = `<nav class="topnav">${brand()}<div class="links"><a href="#/" data-scroll="courses">${t("nav.courses")}</a><a href="#/" data-scroll="gallery">${t("nav.gallery")}</a><a href="#/verify">${t("nav.verify")}</a>
    <span class="controls">${controls()}</span><a class="btn" href="#/${BOOT.user ? "app/dashboard" : "login"}">${t(BOOT.user ? "p.dashboard" : "auth.signin")}</a></div></nav>
  <header class="hero"><div><h1>${t("home.title1")} <em>${t("home.title2")}</em></h1><p>${t("home.lead")}</p><a class="btn" href="#/register">${t("home.apply")}</a></div>
    <div class="collage">${photo("hero", t("photo.makeup"))}${photo("hair", t("photo.hair"))}${photo("brushes", t("photo.tools"))}</div></header>
  <section class="block" id="courses"><h2>${t("home.courses")}</h2><div class="cards">${BOOT.courses.map(c => `<article class="card">${photo(picture(c), loc(c, "name"))}<div class="txt"><h3>${esc(loc(c, "name"))}</h3><p>${esc(loc(c, "description"))}</p><span class="tag">${t("home.weeks", { n: c.weeks })}</span> <b>${money(c.fee)}</b></div></article>`).join("") || `<p>${t("home.none")}</p>`}</div></section>
  <section class="block" id="gallery"><h2>${t("home.studio")}</h2><div class="gallery">${["lipstick", "cut", "salon", "tools"].map(k => photo(k, t("photo.studio"))).join("")}</div></section>
  <footer class="foot"><h3>${t("home.visit")}</h3><p>${esc(schoolName())} · ${esc(loc(BOOT.settings, "city"))} · ${esc(BOOT.settings.phone)}</p></footer>${footer()}`;
  reveal();
  $$("[data-scroll]").forEach(a => (a.onclick = e => { e.preventDefault(); document.getElementById(a.dataset.scroll).scrollIntoView({ behavior: "smooth" }); }));
}

function authFrame(title, lead, form, links, picture = "pink") {
  appEl.innerHTML = `<div class="auth">${photo(picture, t("photo.makeup"))}<div class="side"><header>${brand()}<span class="controls">${controls()}</span></header>
    <div class="box"><h1>${title}</h1><p class="muted">${lead}</p>${form}<p>${links.map(([href, key]) => `<a href="${href}">${t(key)}</a>`).join("<br>")}</p></div>${footer()}</div></div>`;
}
const textField = (name, type = "text", required = true, extra = "") => inputFor({ name, type, required }, "", []).replace("<input ", `<input ${extra} `);
const formHtml = (inner, button) => `<form><p class="alert form-error" hidden></p>${inner}<button class="btn">${t(button)}</button></form>`;

function reveal() {
  if (!window.IntersectionObserver) return;
  const seen = new IntersectionObserver(list => list.forEach(x => { if (x.isIntersecting) { x.target.classList.add("in"); seen.unobserve(x.target); } }));
  $$(".card, .gallery .ph, .block > h2").forEach(el => { el.classList.add("reveal"); seen.observe(el); });
}

async function enter(message) {
  await boot();
  if (message) toast(t(message));
  location.hash = "#/app/dashboard";
}
function loginPage() {
  authFrame(t("auth.welcome"), t("auth.signin_lead"), formHtml(textField("email", "email", true, 'autocomplete="username"') + textField("password", "password").replace("new-password", "current-password"), "auth.signin"),
    [["#/forgot", "auth.forgot"], ["#/register", "auth.new"], ["#/", "auth.back"]]);
  onSubmit($("form"), async data => { await api("login", "POST", data); await enter(); });
  if (!BOOT.demo) return;
  const accounts = { admin: ["admin@glowdesk.local", "GlowDesk2026!"], instructor: ["sara@glowdesk.local", "Demo2026!"], staff: ["staff@glowdesk.local", "Demo2026!"], student: ["maya@example.com", "Demo2026!"] };
  $("form").insertAdjacentHTML("afterend", `<div><p class="muted">${t("auth.demo")}</p><div class="roles">${Object.keys(accounts).map(r => `<button type="button" class="btn ghost" data-demo="${r}">${t("v." + r)}</button>`).join("")}</div></div>`);
  $$("[data-demo]").forEach(b => (b.onclick = () => { const [email, password] = accounts[b.dataset.demo]; $("[name=email]").value = email; $("[name=password]").value = password; $("form").requestSubmit(); }));
}
function registerPage() {
  const course = inputFor({ name: "interest_course_id", type: "ref" }, "", BOOT.courses.map(c => ({ id: c.id, label: c.name, label_am: c.name_am })));
  authFrame(t("auth.signup"), t("auth.signup_lead"), formHtml(`<div class="roles">${["student", "instructor", "staff", "admin"].map(r => `<label><input type="radio" name="role" value="${r}" ${r === "student" ? "checked" : ""}><span>${t("v." + r)}</span></label>`).join("")}</div><small class="muted" id="role-note" hidden>${t("auth.approval")}</small>` + textField("full_name") + textField("email", "email") + textField("phone", "phone") + course + textField("password", "password") + textField("confirm_password", "password") + `<small class="muted">${t("auth.rule")}</small>`, "auth.signup"),
    [["#/login", "auth.have"], ["#/", "auth.back"]], "hero");
  $$("[name=role]").forEach(input => (input.onchange = () => {
    $("[name=interest_course_id]").closest("label").hidden = input.value !== "student";
    $("#role-note").hidden = input.value === "student";
  }));
  onSubmit($("form"), async data => {
    const result = await api("register", "POST", data);
    if (!result.pending) return enter("msg.registered");
    toast(t("msg.pending"));
    location.hash = "#/login";
  });
}
function forgotPage() {
  authFrame(t("auth.forgot_title"), t(BOOT.email_reset ? "auth.forgot_email" : "auth.forgot_office"), formHtml(textField("email", "email"), "auth.send"),
    [["#/reset", "auth.have_code"], ["#/login", "auth.signin"]], "lipstick");
  onSubmit($("form"), async data => { await api("forgot", "POST", data); toast(t("msg.requested")); location.hash = "#/reset"; });
}
function resetPage() {
  authFrame(t("auth.reset_title"), t("auth.rule"), formHtml(textField("email", "email") + textField("code") + textField("password", "password"), "auth.reset_btn"), [["#/login", "auth.signin"]], "tools");
  onSubmit($("form"), async data => { await api("reset", "POST", data); toast(t("msg.reset")); location.hash = "#/login"; });
}
function verifyPage(number = "") {
  authFrame(t("nav.verify"), t("ver.lead"), formHtml(textField("certificate_no"), "ver.btn") + '<div id="result"></div>', [["#/", "auth.back"]], "salon");
  const input = $("[name=certificate_no]");
  input.value = number;
  const check = async value => {
    const { certificate: c } = await api("verify?no=" + encodeURIComponent(value));
    $("#result").innerHTML = !c ? `<p class="alert">${t("ver.none")}</p>` : `<div class="info"><p><span class="tag ${c.status === "Issued" ? "ok" : "bad"}">${t(c.status === "Issued" ? "ver.valid" : "ver.revoked")}</span></p><p><b>${esc(c.student)}</b><br>${esc(loc(c, "course"))}<br>${date(c.issue_date)}</p></div>`;
  };
  onSubmit($("form"), data => check(data.certificate_no));
  if (number) check(number);
}
