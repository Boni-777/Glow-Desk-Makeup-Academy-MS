/* Shared helpers: language, theme, API calls, formatting, forms. */
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const appEl = $("#app"), modal = $("#modal");
const store = {
  get: k => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } }
};
let lang = store.get("glow-lang") === "am" ? "am" : "en";
let BOOT = { user: null, meta: {}, settings: {}, courses: [] };

const t = (key, params = {}) => {
  const pair = STRINGS[key];
  const text = pair ? pair[lang === "am" ? 1 : 0] : key;
  return text.replace(/\{(\w+)\}/g, (_, name) => params[name] ?? "");
};
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const loc = (row, key) => (lang === "am" && row?.[key + "_am"]) || row?.[key] || "";
const val = v => (v === null || v === undefined || v === "" ? "—" : STRINGS["v." + v] ? t("v." + v) : v);
const num = n => Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 2 });
const money = n => t("c.money", { n: num(n) });
const isoToday = () => new Date().toLocaleDateString("en-CA");
function date(iso) {
  if (!iso) return "—";
  const [y, m, d] = String(iso).slice(0, 10).split("-").map(Number);
  return lang === "am" ? `${MONTHS.am[m - 1]} ${d}፣ ${y}` : `${d} ${MONTHS.en[m - 1]} ${y}`;
}

const ICONS = {
  dashboard: "M4 4h7v7H4zM13 4h7v4h-7zM13 11h7v9h-7zM4 13h7v7H4z", students: "M12 4 2 9l10 5 10-5zM6 12v5c3 3 9 3 12 0v-5", instructors: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6", staff: "M9 11a3 3 0 100-6 3 3 0 000 6zM3 20c0-4 3-6 6-6s6 2 6 6M17 11a3 3 0 000-6M18 14c2 1 3 3 3 6",
  courses: "M4 5c3-1 6 0 8 2 2-2 5-3 8-2v14c-3-1-6 0-8 2-2-2-5-3-8-2zM12 7v14", modules: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5", classes: "M4 5h16v12H4zM8 21h8M12 17v4", timetable: "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5", enrollments: "M6 3h9l4 4v14H6zM9 13l2 2 4-4", attendance: "M12 3a9 9 0 100 18 9 9 0 000-18zM8 12l3 3 5-6", assessments: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z", progress: "M4 20V10M10 20V4M16 20v-7M22 20H2", certificates: "M12 14a6 6 0 100-12 6 6 0 000 12zM8 13l-2 8 6-3 6 3-2-8", installments: "M4 7h16v13H4zM4 7l2-3h12l2 3M8 13h8", payments: "M3 6h18v12H3zM3 10h18M7 15h4", inventory: "M3 8l9-5 9 5v8l-9 5-9-5zM3 8l9 5 9-5M12 13v8", reports: "M6 3h12v18H6zM9 8h6M9 12h6M9 16h3", announcements: "M4 10v4h4l8 5V5l-8 5zM19 9c1 2 1 4 0 6", users: "M15 8a5 5 0 11-4 4.9L4 20v-3l6-6a5 5 0 015-3zM16.5 7.5h.01", settings: "M4 6h10M18 6h2M4 12h2M10 12h10M4 18h12M20 18h0M16 4v4M8 10v4M18 16v4", account: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 13a3 3 0 100-6 3 3 0 000 6zM6 19c1-4 11-4 12 0",
  bell: "M6 16V11a6 6 0 1112 0v5l2 2H4zM10 21h4", sun: "M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.500 17.500 19 19M19 5l-1.500 1.500M6.500 17.500 5 19", moon: "M20 14A8 8 0 019.500 4 8 8 0 1020 14z", menu: "M4 6h16M4 12h16M4 18h16", out: "M10 4H4v16h6M15 8l5 4-5 4M20 12H9", spark: "M12 3l2 7 7 2-7 2-2 7-2-7-7-2 7-2z", brush: "M14 4l6 6-8 8-6-6zM6 12c-3 1-2 6-3 8 3 0 7-1 8-3"
};
const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[name] || ICONS.spark}"/></svg>`;

/* Photos: Shopify Burst free stock. A local copy in /img is used when present. */
const PHOTOS = {
  hero: "makeup-application", brushes: "a-bunch-of-clean-makeup-brushes-together", pink: "pink-makeup-by-artist",
  hair: "woman-stylist-cuts-hair-at-salon", cut: "stylist-cutting-long-hair", salon: "woman-getting-hair-cut-at-salon",
  lipstick: "makeup-brush-lays-on-vibrant-red-lipstick-color", tools: "hand-holds-two-make-up-brushes-up"
};
const photo = (key, alt) => `<div class="ph">${icon("brush")}<img src="/img/${key}.jpg" alt="${esc(alt)}" data-remote="https://burst.shopifycdn.com/photos/${PHOTOS[key]}.jpg?width=1000&format=pjpg"></div>`;
document.addEventListener("error", e => {
  const img = e.target;
  if (img.tagName !== "IMG") return;
  if (img.dataset.remote) { img.src = img.dataset.remote; delete img.dataset.remote; } else img.remove();
}, true);

function toast(message, bad) {
  const el = $("#toast");
  el.textContent = message;
  el.className = "show" + (bad ? " bad" : "");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (el.className = ""), 3600);
}
function errorText(e) {
  const p = { ...(e.params || {}) };
  if (p.field) p.field = t("f." + p.field).replace(/ \(0–25\)/, "");
  return t(e.key || "err.server", p);
}
async function api(path, method = "GET", body) {
  let response, data;
  try {
    response = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json", "X-App": "glowdesk", "X-CSRF-Token": BOOT.user?.csrf || "" }, body: method === "GET" ? undefined : JSON.stringify(body || {}) });
    data = await response.json();
  } catch { throw { key: "err.network" }; }
  if (!response.ok) {
    if (response.status === 401 && data.error === "err.signin") { BOOT.user = null; location.hash = "#/login"; }
    throw { key: data.error, params: data.params };
  }
  return data;
}

/* Forms: our own validation so every message follows the chosen language. */
function inputFor(field, value, options) {
  const name = field.name, v = value ?? field.default ?? "";
  const attrs = `name="${name}" data-type="${field.type}" ${field.required ? 'data-required="1"' : ""}`;
  let control;
  if (field.type === "select" || field.type === "ref") {
    const list = field.type === "ref" ? options.map(o => [o.id, loc(o, "label")]) : field.options.map(o => [o, val(o)]);
    control = `<select ${attrs}><option value="">${t("c.choose")}</option>${list.map(([id, label]) => `<option value="${esc(id)}" ${String(id) === String(v) ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>`;
  } else if (field.type === "textarea") control = `<textarea ${attrs} rows="3">${esc(v)}</textarea>`;
  else {
    const type = { number: "number", int: "number", date: "date", time: "time", email: "email", password: "password", phone: "tel" }[field.type] || "text";
    control = `<input ${attrs} type="${type}" value="${esc(v)}" ${type === "number" ? 'step="any"' : ""} ${type === "password" ? 'autocomplete="new-password"' : ""}>`;
  }
  return `<label class="${field.type === "textarea" ? "wide" : ""}"><span>${t("f." + name)}${field.required ? " *" : ""}</span>${control}<small class="field-error"></small></label>`;
}
function validate(form) {
  let valid = true;
  $$("[name]", form).forEach(el => {
    const slot = el.closest("label")?.querySelector(".field-error");
    if (!slot) return;
    const field = t("f." + el.name);
    let message = "";
    if (el.validity.badInput) message = t("err.invalid", { field });
    else if (el.dataset.required && !el.value.trim()) message = t("err.required", { field });
    else if (el.dataset.type === "email" && el.value && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(el.value)) message = t("err.email");
    slot.textContent = message;
    if (message) valid = false;
  });
  return valid;
}
/** Attach submit handling: validate, call, show translated errors. */
function onSubmit(form, handler) {
  form.noValidate = true;
  form.addEventListener("submit", async e => {
    e.preventDefault();
    if (!validate(form)) return;
    const button = $("button:not([type=button])", form);
    button.disabled = true;
    try { await handler(Object.fromEntries(new FormData(form))); }
    catch (err) {
      const box = $(".form-error", form);
      if (box) { box.hidden = false; box.textContent = errorText(err); } else toast(errorText(err), true);
    } finally { button.disabled = false; }
  });
}
function openModal(html) {
  modal.innerHTML = html;
  if (!modal.open) modal.showModal();
  $$("[data-close]", modal).forEach(b => (b.onclick = () => modal.close()));
}
function ask(message) {
  return new Promise(resolve => {
    openModal(`<p>${esc(message)}</p><div class="actions" style="margin-top:20px"><button class="btn" id="yes">${t("c.confirm")}</button><button class="btn ghost" data-close>${t("c.cancel")}</button></div>`);
    let answer = false;
    $("#yes", modal).onclick = () => { answer = true; modal.close(); };
    modal.addEventListener("close", () => resolve(answer), { once: true });
  });
}
function printDialog() {
  document.body.classList.add("printing-dialog");
  window.print();
  document.body.classList.remove("printing-dialog");
}

function controls() {
  const dark = document.documentElement.dataset.theme === "dark";
  const themeLabel = t(dark ? "c.theme_light" : "c.theme_dark");
  return `<button class="btn ghost toggle" data-theme-toggle aria-label="${themeLabel}" title="${themeLabel}">${icon(dark ? "sun" : "moon")}<span>${themeLabel}</span></button>
    <button class="btn ghost toggle" data-lang-toggle aria-label="${t("c.language")}" title="${t("c.language")}">${lang === "en" ? "አማርኛ" : "English"}</button>`;
}
