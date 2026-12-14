"use strict";
/* CLOUD DRIVE web client. All DOM is built with h(), which never parses user text as HTML. */

const $ = (s, el = document) => el.querySelector(s);
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "value") el.value = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) el.append(c);
  return el;
}

const ICONS = {
  home: "M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10", drive: "M4 6h6l2 2h8v11H4z", users: "M9 11a4 4 0 100-8 4 4 0 000 8zM2 21c0-4 3-6 7-6s7 2 7 6M17 11a3 3 0 100-6M18 15c3 0 4 2 4 5",
  share: "M18 8a3 3 0 100-6 3 3 0 000 6zM6 15a3 3 0 100-6 3 3 0 000 6zM18 22a3 3 0 100-6 3 3 0 000 6zM8.6 13.5l6.8 4M15.4 6.5l-6.8 4", clock: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2",
  star: "M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z", trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5", pie: "M12 3a9 9 0 109 9h-9zM16 3.5A9 9 0 0120.5 8H16z",
  user: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6", shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4", help: "M12 21a9 9 0 100-18 9 9 0 000 18zM9.5 9a2.5 2.5 0 115 0c0 2-2.5 2-2.5 4M12 17h.01",
  gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM12 2v3M12 19v3M4.9 4.9L7 7M17 17l2.1 2.1M2 12h3M19 12h3M4.9 19.1L7 17M17 7l2.1-2.1", up: "M12 16V4M7 9l5-5 5 5M4 17v3h16v-3", down: "M12 4v12M7 11l5 5 5-5M4 20h16",
  plus: "M12 5v14M5 12h14", grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01", more: "M12 6h.01M12 12h.01M12 18h.01",
  file: "M6 3h8l5 5v13H6zM14 3v5h5", image: "M4 5h16v14H4zM8.5 11a1.5 1.5 0 100-3 1.5 1.5 0 000 3zM4 17l5-4 4 3 3-3 4 4", video: "M3 6h13v12H3zM16 10l5-3v10l-5-3", music: "M9 18V5l11-2v13M9 18a3 3 0 11-3-3 3 3 0 013 3zM20 16a3 3 0 11-3-3 3 3 0 013 3z",
  moon: "M20 14A8 8 0 1110 4a7 7 0 0010 10z", bell: "M6 9a6 6 0 1112 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 004 0", menu: "M4 6h16M4 12h16M4 18h16", out: "M15 4h5v16h-5M10 8l-4 4 4 4M6 12h11", x: "M6 6l12 12M18 6L6 18", edit: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4", copy: "M9 9h11v11H9zM5 15H4V4h11v1", move: "M5 12h14M13 6l6 6-6 6", restore: "M4 9a8 8 0 111 8M4 4v5h5",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "i ic-" + name); svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(svg.namespaceURI, "path");
  p.setAttribute("d", ICONS[name] || ICONS.file); svg.append(p);
  return svg;
}
const btn = (label, ic, onclick, cls = "") => h("button", { type: "button", class: cls, onclick, title: label, "aria-label": label }, ic && icon(ic), h("span", { class: ic ? "label" : "" }, label));
const ibtn = (label, ic, onclick) => h("button", { type: "button", class: "icon", title: label, "aria-label": label, onclick }, icon(ic));

const fmt = (n) => { if (n == null) return "unavailable"; const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0; while (n >= 1024 && i < 4) { n /= 1024; i++; } return `${i ? n.toFixed(1) : n} ${u[i]}`; };
const when = (s) => (s ? new Date(s).toLocaleString() : "never");
const notes = [];
function toast(text, bad) {
  notes.unshift({ text, at: new Date() }); notes.length = Math.min(notes.length, 30);
  const t = h("div", { class: "toast glass" + (bad ? " bad" : "") }, text);
  $("#toasts").append(t); setTimeout(() => t.remove(), 4500);
}
const csrf = () => (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "";
async function api(url, { method = "GET", json, form, raw, headers = {} } = {}) {
  const opt = { method, headers: { "X-CSRFToken": csrf(), ...headers }, credentials: "same-origin" };
  if (json) { opt.body = JSON.stringify(json); opt.headers["Content-Type"] = "application/json"; }
  if (form) opt.body = form;
  if (raw) opt.body = raw;
  const r = await fetch(url, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(data.error || `Request failed (${r.status})`); e.status = r.status; e.data = data; throw e; }
  return data;
}
const fmtLeft = (sec) => {
  if (sec == null) return "";
  if (sec <= 0) return "expired";
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
  if (h > 0) return `${h}h ${m}m`;
  return m > 0 ? `${m}m` : "less than a minute";
};
function updateRequiredPage(u) {
  const admin = S.user && S.user.admin;
  $("#root").replaceChildren(h("main", { class: "center" }, h("section", { class: "glass card wide" },
    h("div", { class: "brand" }, h("img", { src: "/logo.svg", alt: "", width: 46, height: 46 }), S.boot?.server_name || "CLOUD DRIVE"),
    h("h1", {}, "Update required"),
    h("p", {}, `CLOUD DRIVE ${u.latest} has been available for more than ${u.grace_hours || 24} hours. Version ${u.current} is no longer allowed to run.`),
    u.release_notes && h("pre", { class: "doc" }, u.release_notes),
    h("p", { class: "muted" }, "Run this command on the server to update:"),
    h("pre", { class: "cmd" }, "sudo clouddrive update"),
    h("div", { class: "row" },
      btn("Check again", "restore", boot, "btn primary"),
      admin && btn("Re-check GitHub", "restore", () => run(async () => { await api("/api/admin/update-check", { method: "POST", json: {} }); await boot(); })),
      u.release_url && h("a", { class: "btn", href: u.release_url, target: "_blank", rel: "noopener noreferrer" }, "View release")))));
}
function updateBanner(u) {
  if (!u || !u.available) return null;
  const left = u.remaining_seconds;
  const urgent = left != null && left < 6 * 3600;
  return h("div", { class: "update-bar glass" + (urgent ? " urgent" : ""), role: "status" },
    h("div", { class: "update-text" },
      h("b", {}, `Update available: v${u.latest}`),
      h("span", { class: "muted" }, ` (installed v${u.current})` + (left != null ? ` — ${fmtLeft(left)} left before this version stops working` : ""))),
    h("div", { class: "row" },
      u.release_url && h("a", { class: "btn mini", href: u.release_url, target: "_blank", rel: "noopener noreferrer" }, "Release notes"),
      S.user?.admin && btn("Update details", null, () => { adminTab = "Overview"; location.hash = "#admin"; }, "btn mini primary")));
}
/* run an action and surface any failure to the user */
const run = async (fn) => { try { return await fn(); } catch (e) { if (e.status === 426 && e.data?.update) return updateRequiredPage(e.data.update); toast(e.message, true); if (e.status === 401) boot(); } };

function modal(title, content, { big, locked } = {}) {
  const d = h("dialog", { class: big ? "big" : "" },
    h("div", { class: "row" }, h("h2", {}, title), !locked && ibtn("Close", "x", () => d.close())), content);
  d.addEventListener("close", () => d.remove());
  if (locked) d.addEventListener("cancel", (e) => e.preventDefault());
  document.body.append(d); d.showModal();
  return d;
}
const field = (label, name, attrs = {}) => h("label", {}, label, h("input", { name, required: true, ...attrs }));
const select = (label, name, options, value) => { const s = h("select", { name }, options.map((o) => h("option", { value: Array.isArray(o) ? o[0] : o }, Array.isArray(o) ? o[1] : o))); if (value != null) s.value = value; return h("label", {}, label, s); };
const check = (label, name, on) => h("label", { class: "check" }, h("input", { type: "checkbox", name, checked: on }), label);
function form(fields, submit, onsubmit) {
  const err = h("p", { class: "error", role: "alert" });
  const button = h("button", { class: "btn primary" }, submit);
  const f = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = ""; button.disabled = true;
      const data = {};
      for (const el of f.elements) if (el.name) data[el.name] = el.type === "checkbox" ? el.checked : el.value;
      try { await onsubmit(data, f); } catch (x) { err.textContent = x.message; }
      button.disabled = false;
    },
  }, fields, err, button);
  return f;
}
function ask(title, label, value = "", type = "text") {
  return new Promise((resolve) => {
    let answer = null;
    const d = modal(title, form([field(label, "v", { value, type })], "Confirm", async (x) => { answer = x.v; d.close(); }));
    d.addEventListener("close", () => resolve(answer));
    $("input", d).select();
  });
}

/* ---------- state ---------- */
const S = { boot: null, user: null, view: "home", folder: null, q: "", cat: "", items: [], selected: new Set(), layout: "grid", sort: "name", smartView: false };
try { S.layout = localStorage.layout || "grid"; document.documentElement.dataset.theme = localStorage.theme || "light"; } catch { document.documentElement.dataset.theme = "light"; }
function toggleTheme() {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = t;
  try { localStorage.theme = t; } catch { /* ignore */ }
}

let _firstBoot = true;
async function boot() {
  const minSplash = _firstBoot ? new Promise((r) => setTimeout(r, 2500)) : null;
  _firstBoot = false;
  let bootData;
  try { bootData = await api("/api/bootstrap"); } catch (e) {
    if (minSplash) await minSplash;
    $("#root").replaceChildren(h("main", { class: "center" }, h("section", { class: "glass card" }, h("h1", {}, "Cannot reach the server"), h("p", { class: "muted" }, e.message), btn("Retry", "restore", boot, "btn primary"))));
    return;
  }
  if (minSplash) await minSplash;
  S.boot = bootData;
  S.user = S.boot.user;
  document.title = S.boot.server_name;
  if (S.boot.update?.expired) return updateRequiredPage(S.boot.update);
  if (S.boot.setup_needed) return setupPage();
  if (!S.user) return authPage("welcome");
  if (S.user.must_change_password) return forcedPassword();
  shell(); route();
  if (S.user.pending_policies.length) reaccept();
}

/* ---------- signed-out pages ---------- */
function frame(title, sub, ...content) {
  $("#root").replaceChildren(h("main", { class: "center" }, h("section", { class: "glass card" + (content.length > 2 ? " wide" : "") },
    h("div", { class: "brand" }, h("img", { src: "/logo.svg", alt: "", width: 46, height: 46 }), S.boot.server_name),
    h("h1", {}, title), sub && h("p", { class: "muted" }, sub), content)));
}
function showPolicy(key) {
  const p = S.boot.policies[key];
  const text = `${p.title}\nVersion ${p.version} - last updated ${p.updated}\n\n${p.text}\n`;
  const blob = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  modal(p.title, h("div", { class: "stack" }, h("p", { class: "muted" }, `Version ${p.version}, last updated ${p.updated}`), h("pre", { class: "doc" }, p.text),
    h("div", { class: "row" }, h("a", { class: "btn", href: blob, download: `${key}-${p.version}.txt` }, "Download"), btn("Print", null, () => {
      const w = window.open("", "_blank"); if (!w) return toast("Allow pop-ups to print.", true);
      w.document.body.append(Object.assign(w.document.createElement("pre"), { textContent: text, style: "white-space:pre-wrap" })); w.print();
    }))));
}
const policyLinks = () => h("p", { class: "muted" }, "Read the ", h("a", { href: "#", onclick: (e) => { e.preventDefault(); showPolicy("terms"); } }, "Terms and Conditions"), " and ", h("a", { href: "#", onclick: (e) => { e.preventDefault(); showPolicy("privacy"); } }, "Privacy Policy"), ".");
const accountFields = () => [field("Full name", "full_name", { autocomplete: "name" }), field("Username", "username", { autocomplete: "username", minlength: 3 }), field("Email", "email", { type: "email" }),
  field("Password (10 characters or more)", "password", { type: "password", autocomplete: "new-password" }), field("Confirm password", "confirm", { type: "password", autocomplete: "new-password" })];
const questionFields = () => [select("Security question 1", "question1", S.boot.questions, S.boot.questions[0]), field("Answer 1", "answer1", { autocomplete: "off" }),
  select("Security question 2", "question2", S.boot.questions, S.boot.questions[1]), field("Answer 2", "answer2", { autocomplete: "off" })];

function showCodes(codes, done) {
  const d = modal("Save your recovery codes", h("div", { class: "stack" },
    h("p", {}, "You need one of these, plus your security answers, to reset a forgotten password. They are shown only once."),
    h("pre", { class: "doc stat" }, codes.join("\n")),
    h("a", { class: "btn", download: "clouddrive-recovery-codes.txt", href: URL.createObjectURL(new Blob([codes.join("\n") + "\n"], { type: "text/plain" })) }, "Download"),
    btn("I have saved them", null, () => d.close(), "btn primary")), { locked: true });
  d.addEventListener("close", done);
}

function setupPage() {
  frame("Set up your server", "Create the administrator account. The setup code was printed by the installer.",
    form([field("Setup code", "setup_code", { required: false, autocomplete: "off" }), field("Server name", "server_name", { value: "CLOUD DRIVE" }), accountFields(), questionFields(),
      field("Default storage quota for each user (GB, maximum 60)", "default_quota_gb", { type: "number", min: 0.1, max: 60, step: 0.1, value: 1 }), check("Allow people on this network to sign up", "signup", true), policyLinks()],
    "Finish setup", async (data) => { const r = await api("/api/setup", { method: "POST", json: data }); showCodes(r.recovery_codes, boot); }), null);
}

function authPage(page) {
  const link = (text, to) => btn(text, null, () => authPage(to));
  if (page === "welcome") return frame("Your files, on your own network", "Private storage that keeps working without the internet.",
    h("div", { class: "stack" }, btn("Sign in", "user", () => authPage("login"), "btn primary"), S.boot.signup && link("Create an account", "signup")));
  if (page === "login") return frame("Sign in", null, form([field("Username", "username", { autocomplete: "username", autofocus: true }), field("Password", "password", { type: "password", autocomplete: "current-password" })],
    "Sign in", async (data) => { await api("/api/auth/login", { method: "POST", json: data }); location.hash = "#home"; await boot(); }),
    h("div", { class: "row" }, link("Forgot password", "forgot"), S.boot.signup && link("Create account", "signup")));
  if (page === "signup") return frame("Create your account", null,
    form([accountFields(), questionFields(), policyLinks(), check("I accept the Terms and Conditions", "accept_terms"), check("I accept the Privacy Policy", "accept_privacy")],
      "Create account", async (data) => { const r = await api("/api/auth/signup", { method: "POST", json: data }); showCodes(r.recovery_codes, boot); }), link("I already have an account", "login"), null);
  return frame("Reset your password", "Step 1: enter your username.", form([field("Username", "username")], "Continue", async ({ username }) => {
    const r = await api("/api/auth/recover/questions", { method: "POST", json: { username } });
    frame("Reset your password", "Step 2: answer both questions and enter one recovery code.", form([field(r.questions[0], "answer1"), field(r.questions[1], "answer2"), field("Recovery code", "recovery_code"),
      field("New password", "password", { type: "password" }), field("Confirm new password", "confirm", { type: "password" })], "Reset password", async (data) => {
      await api("/api/auth/recover/reset", { method: "POST", json: { username, ...data } }); toast("Password changed. Sign in with the new password."); authPage("login");
    }), link("Back to sign in", "login"));
  }), link("Back to sign in", "login"));
}
const passwordForm = (done) => form([field("Current password", "current", { type: "password" }), field("New password", "password", { type: "password" }), field("Confirm new password", "confirm", { type: "password" })],
  "Change password", async (data, f) => { await api("/api/auth/password", { method: "POST", json: data }); f.reset(); toast("Password changed."); done && done(); });
const forcedPassword = () => frame("Choose a new password", "Your administrator set a temporary password.", passwordForm(boot));
function reaccept() {
  const d = modal("Updated policies", h("div", { class: "stack" }, policyLinks(), btn("I accept", null, () => run(async () => { await api("/api/auth/consent", { method: "POST", json: {} }); d.close(); }), "btn primary")), { locked: true });
}

/* ---------- shell ---------- */
const NAV = [["home", "Home", "home"], ["drive", "My Drive", "drive"], ["gallery", "Gallery", "image"], ["music", "Music", "music"], ["shared", "Shared with me", "users"], ["by-me", "Shared by me", "share"], ["recent", "Recent", "clock"], ["starred", "Starred", "star"], ["trash", "Trash", "trash"],
  ["storage", "Storage", "pie"], ["profile", "Profile", "user"], ["security", "Security", "shield"], ["help", "Help & Support", "help"], ["admin", "Admin Portal", "gear"]];
function openNewMenu(anchor) {
  document.querySelector(".menu")?.remove();
  const picker = h("input", { type: "file", multiple: true, hidden: true, onchange: () => { uploadFiles(picker.files); picker.value = ""; } });
  const m = h("div", { class: "menu glass" },
    btn("New folder", "plus", () => { m.remove(); newFolder(); }),
    btn("File upload", "up", () => { m.remove(); document.body.append(picker); picker.click(); }),
    btn("Photo / video backup", "image", () => { m.remove(); location.hash = "#gallery"; }));
  document.body.append(m);
  const r = anchor.getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = Math.max(8, Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 8)) + "px";
  setTimeout(() => document.addEventListener("click", () => m.remove(), { once: true }));
}
function sideStorageHtml() {
  const box = h("div", { class: "side-storage" });
  updateSideStorage(box);
  return box;
}
function updateSideStorage(el) {
  const box = el || $(".side-storage");
  if (!box || !S.user) return;
  box.replaceChildren(
    h("div", { class: "row" }, h("span", { class: "muted" }, "Storage"), h("span", { class: "muted" }, `${fmt(S.user.used)} / ${fmt(S.user.quota)}`)),
    meter(S.user.used, S.user.quota),
    h("div", { class: "row" }, h("a", { href: "#storage" }, "Manage storage"), S.boot?.update?.current && h("span", { class: "muted", style: "font-size:.76rem" }, `v${S.boot.update.current}`)));
}
function shell() {
  const hasUpdate = Boolean(S.boot.update?.available);
  let sideHidden = false;
  try { sideHidden = localStorage.sideHidden === "1"; } catch { /* ignore */ }
  const isMobile = () => window.matchMedia("(max-width: 860px)").matches;
  const newBtn = h("button", { type: "button", class: "new-btn", onclick: (e) => { e.stopPropagation(); openNewMenu(e.currentTarget); } }, icon("plus"), "New");
  const backdrop = h("div", { class: "side-backdrop", onclick: () => closeDrawer() });
  const closeDrawer = () => { side.classList.remove("open"); backdrop.classList.remove("open"); };
  const closeBtn = h("button", { type: "button", class: "icon only-small", "aria-label": "Hide menu", onclick: closeDrawer }, icon("x"));
  const side = h("nav", { class: "side", "aria-label": "Main" },
    h("div", { class: "row side-head" },
      h("div", { class: "brand" }, h("img", { src: "/logo.svg", alt: "", width: 32, height: 32 }), S.boot.server_name),
      closeBtn),
    newBtn,
    NAV.filter(([k]) => k !== "admin" || S.user.admin).map(([k, label, ic]) => h("a", { href: "#" + k, "data-view": k, onclick: closeDrawer }, icon(ic), label, k === "admin" && hasUpdate && h("span", { class: "nav-badge", title: `Update v${S.boot.update.latest} available` }, "NEW"))),
    sideStorageHtml());
  const rootShell = h("div", { class: "shell" + (sideHidden ? " side-hidden" : "") });
  const toggleSidebar = () => {
    if (isMobile()) {
      const open = side.classList.toggle("open");
      backdrop.classList.toggle("open", open);
      return;
    }
    const hidden = rootShell.classList.toggle("side-hidden");
    try { localStorage.sideHidden = hidden ? "1" : "0"; } catch { /* ignore */ }
  };
  const search = h("input", { class: "search", type: "search", placeholder: "Search in Drive", "aria-label": "Search in Drive" });
  let timer;
  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { S.q = search.value.trim(); if (S.q && !FILE_VIEWS.includes(S.view)) location.hash = "#drive"; else route(true); }, 250); });
  const top = h("header", { class: "top" },
    h("button", { type: "button", class: "icon side-toggle", title: "Show / hide sidebar", "aria-label": "Show or hide sidebar", onclick: toggleSidebar }, icon("menu")),
    search,
    h("div", { class: "top-actions" },
      ibtn("Notifications", "bell", () => modal("Notifications", h("ul", { class: "plain" }, notes.length ? notes.map((n) => h("li", {}, h("span", { class: "muted" }, n.at.toLocaleTimeString() + "  "), n.text)) : h("li", { class: "muted" }, "Nothing yet.")))),
      ibtn("Switch theme", "moon", toggleTheme),
      ibtn("Sign out", "out", () => run(async () => { await api("/api/auth/logout", { method: "POST", json: {} }); location.hash = ""; await boot(); }))));
  rootShell.append(backdrop, side, h("main", { class: "page" }, top, updateBanner(S.boot.update), h("section", { id: "view", class: "panel" })));
  $("#root").replaceChildren(rootShell);
}
const FILE_VIEWS = ["drive", "shared", "by-me", "recent", "starred", "trash"];
function route(keepSearch) {
  if (!S.user || !$("#view")) return;
  const [view, arg] = location.hash.slice(1).split("/");
  S.view = NAV.some((n) => n[0] === view) ? view : "home";
  S.folder = S.view === "drive" ? arg || null : null;
  if (keepSearch !== true) { S.q = ""; S.cat = ""; const s = $(".search"); if (s) s.value = ""; }
  S.selected.clear();
  for (const a of document.querySelectorAll(".side a")) a.classList.toggle("on", a.dataset.view === S.view);
  $(".side")?.classList.remove("open");
  $(".side-backdrop")?.classList.remove("open");
  document.querySelector(".menu")?.remove();
  const pages = { home: homePage, gallery: galleryPage, music: musicPage, storage: storagePage, profile: profilePage, security: securityPage, help: helpPage, admin: adminPage };
  run(pages[S.view] || filesPage);
}
window.addEventListener("hashchange", () => route());
const show = (...kids) => $("#view").replaceChildren(...kids.flat().filter(Boolean));
const skeleton = () => show(h("div", { class: "items" }, Array.from({ length: 8 }, () => h("div", { class: "skel" }))));
const empty = (ic, text) => h("div", { class: "empty" }, icon(ic), h("p", {}, text));

/* ---------- files ---------- */
const typeIcon = (i) => (i.dir ? "drive" : i.mime.startsWith("image/") ? "image" : i.mime.startsWith("video/") ? "video" : i.mime.startsWith("audio/") ? "music" : "file");
const contentUrl = (i, inline) => `/api/files/${i.id}/content${inline ? "?inline=1" : ""}`;
const can = (i, p) => i.perms.includes(p);

async function filesPage() {
  skeleton();
  const view = S.view, params = new URLSearchParams({ view });
  if (S.folder) params.set("parent", S.folder);
  if (S.q) params.set("q", S.q);
  if (S.view === "drive" && S.cat && !S.folder && !S.q) params.set("category", S.cat);
  let r;
  try { r = await api("/api/files?" + params); } catch (e) { return show(empty("x", e.message), btn("Go to My Drive", "drive", () => (location.hash = "#drive"))); }
  if (view !== S.view) return;
  Object.assign(S, { items: r.items, current: r.folder, crumbs: r.crumbs, smartView: Boolean(r.smart_view) });
  S.user.used = r.used; S.user.quota = r.quota;
  updateSideStorage();
  drawFiles();
}
function drawFiles() {
  const order = { name: (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }), newest: (a, b) => b.modified.localeCompare(a.modified), largest: (a, b) => b.size - a.size };
  const items = [...S.items].sort((a, b) => (S.view === "recent" ? 0 : b.dir - a.dir || order[S.sort](a, b)));
  const title = NAV.find((n) => n[0] === S.view)[1];
  const canAdd = S.view === "drive" && !S.q;
  const input = h("input", { type: "file", multiple: true, hidden: true, onchange: () => { uploadFiles(input.files); input.value = ""; } });
  const sortSel = h("select", { "aria-label": "Sort by", style: "width:auto", onchange: (e) => { S.sort = e.target.value; drawFiles(); } }, ["name", "newest", "largest"].map((o) => h("option", { value: o }, "Sort: " + o)));
  sortSel.value = S.sort;
  const chosen = items.filter((i) => S.selected.has(i.id));
  const chips = S.view === "drive" && !S.folder && !S.q && h("div", { class: "chips" },
    [["", "All"], ["image", "Images"], ["video", "Videos"], ["document", "Documents"], ["audio", "Music"]].map(([k, lbl]) =>
      h("button", { type: "button", class: "chip" + (S.cat === k ? " on" : ""), onclick: () => { S.cat = k; filesPage(); } }, lbl)));
  const smartNote = S.smartView && h("p", { class: "muted" }, "Auto-sorted view: showing files directly in this folder and matching files from all your other folders using the same single storage (no copies).");
  show(
    h("div", { class: "row" },
      h("div", { class: "crumbs" }, h("a", { href: "#" + S.view }, S.q ? `Results for "${S.q}"` : title), (S.crumbs || []).map((c) => [" / ", h("a", { href: "#drive/" + c.id }, c.name)])),
      h("div", { class: "row" },
        canAdd && (!S.current || can(S.current, "upload")) && S.user.max_file > 0 && h("span", { class: "muted limit" }, `Max ${fmt(S.user.max_file)} per file`),
        canAdd && (!S.current || can(S.current, "upload")) && btn("Upload", "up", () => input.click(), "primary"),
        canAdd && (!S.current || can(S.current, "mkdir")) && btn("New folder", "plus", newFolder),
        S.view === "trash" && items.length > 0 && btn("Empty trash", "trash", () => act("purge", items), "danger"),
        sortSel, ibtn(S.layout === "grid" ? "List view" : "Grid view", S.layout === "grid" ? "list" : "grid", () => { S.layout = S.layout === "grid" ? "list" : "grid"; try { localStorage.layout = S.layout; } catch { /* ignore */ } drawFiles(); }), input)),
    chips, smartNote,
    chosen.length > 0 && h("div", { class: "row stat" }, h("b", { style: "font-size:1rem;display:inline" }, `${chosen.length} selected`), h("div", { class: "row" },
      actionsFor(chosen).map(([label, ic, fn]) => btn(label, ic, fn)), btn("Clear", "x", () => { S.selected.clear(); drawFiles(); }))),
    items.length ? h("div", { class: "items " + (S.layout === "list" ? "list" : "") }, items.map(card))
      : empty(S.view === "trash" ? "trash" : "drive", S.q ? "No files match your search." : canAdd ? "This folder is empty. Drop files here or use + New." : "Nothing here yet."),
  );
}
const isImage = (i) => !i.dir && (/^image\/(png|jpeg|gif|webp|avif|bmp)$/.test(i.mime) || /\.(png|jpe?g|gif|webp|avif|bmp)$/i.test(i.name));
function card(item) {
  const pick = h("input", { type: "checkbox", class: "pick", checked: S.selected.has(item.id), "aria-label": "Select " + item.name, onclick: (e) => { e.stopPropagation(); e.target.checked ? S.selected.add(item.id) : S.selected.delete(item.id); drawFiles(); } });
  const thumb = h("div", { class: "thumb" });
  if (isImage(item) && item.size < 50e6) {
    const img = h("img", { src: contentUrl(item, true) + "&thumb=1", loading: "lazy", decoding: "async", alt: "" });
    img.addEventListener("error", () => thumb.replaceChildren(icon("image")));
    thumb.append(img);
  } else {
    thumb.append(icon(typeIcon(item)));
  }
  const more = h("button", { class: "icon more", "aria-label": "Actions for " + item.name, onclick: (e) => { e.stopPropagation(); menu(item, e.currentTarget); } }, icon("more"));
  const catCls = item.category ? ` cat-${item.category}` : "";
  const smartCls = item.smart ? " smart" : "";
  const sub = (item.dir ? "Folder" : fmt(item.size))
    + (item.virtual && item.source_folder ? ` · in ${item.source_folder}` : "")
    + (can(item, "owner") ? "" : ", " + item.owner)
    + (item.starred ? ", starred" : "");
  return h("article", { class: "item" + catCls + smartCls + (S.selected.has(item.id) ? " sel" : ""), tabindex: 0, onclick: () => open(item), oncontextmenu: (e) => { e.preventDefault(); menu(item, more); }, onkeydown: (e) => { if (e.key === "Enter" && e.target === e.currentTarget) open(item); } },
    pick, thumb, h("div", { style: "min-width:0;padding-right:26px" }, h("div", { class: "name", title: item.name }, item.name, item.smart && h("span", { class: "smart-pill" }, "Auto")), h("div", { class: "muted" }, sub)), more);
}
function actionsFor(items) {
  const all = (p) => items.every((i) => can(i, p));
  if (S.view === "trash") return [["Restore", "restore", () => act("restore", items)], ["Delete forever", "trash", () => act("purge", items)]];
  return [
    items.length > 0 && all("download") && [items.length === 1 && items[0].dir ? "Download as ZIP" : "Download", "down", () => items.forEach(download)],
    all("owner") && ["Move", "move", () => pickFolder("move", items)],
    all("download") && ["Copy", "copy", () => pickFolder("copy", items)],
    all("owner") && [items.every((i) => i.starred) ? "Unstar" : "Star", "star", () => act(items.every((i) => i.starred) ? "unstar" : "star", items)],
    all("delete") && ["Delete", "trash", () => act("trash", items)],
  ].filter(Boolean);
}
function menu(item, anchor) {
  document.querySelector(".menu")?.remove();
  const list = S.view === "trash" ? actionsFor([item]) : [
    ["Open", typeIcon(item), () => open(item)],
    can(item, "edit") && ["Rename", "edit", () => rename(item)],
    can(item, "owner") && ["Share", "share", () => shareDialog(item)],
    ...actionsFor([item]),
  ].filter(Boolean);
  const m = h("div", { class: "menu glass" }, list.map(([label, ic, fn]) => btn(label, ic, () => { m.remove(); fn(); })));
  document.body.append(m);
  const r = anchor.getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = Math.max(8, Math.min(r.bottom, innerHeight - m.offsetHeight - 8)) + "px";
  setTimeout(() => document.addEventListener("click", () => m.remove(), { once: true }));
}
const act = (action, items, extra = {}) => run(async () => {
  if (action === "purge" && !confirm(`Permanently delete ${items.length} item(s)? This cannot be undone.`)) return;
  await api("/api/files/action", { method: "POST", json: { action, ids: items.map((i) => i.id), ...extra } });
  S.selected.clear(); toast("Done."); await filesPage();
});
function download(item) {
  const label = item.dir ? `${item.name}.zip` : item.name;
  const a = h("a", { href: contentUrl(item), download: label }); document.body.append(a); a.click(); a.remove();
  toast(item.dir ? `Downloading ${label}...` : `Downloading ${item.name}`);
}
async function newFolder() {
  const name = await ask("New folder", "Folder name");
  if (name) run(async () => { await api("/api/files/folder", { method: "POST", json: { name, parent: S.folder } }); await filesPage(); });
}
async function rename(item) {
  const name = await ask("Rename", "New name", item.name);
  if (name && name !== item.name) act("rename", [item], { name });
}
function pickFolder(action, items) {
  const body = h("div", { class: "stack" });
  const d = modal(action === "move" ? "Move to" : "Copy to", body);
  const go = (parent, label) => run(async () => {
    const r = await api("/api/files?view=drive" + (parent ? "&parent=" + parent : ""));
    body.replaceChildren(h("p", { class: "muted" }, "Destination: " + label),
      ...(parent ? [btn("Back to My Drive", "home", () => go(null, "My Drive"))] : []),
      ...r.items.filter((i) => i.dir && !items.some((x) => x.id === i.id)).map((i) => btn(i.name, "drive", () => go(i.id, i.name))),
      btn(action === "move" ? "Move here" : "Copy here", "move", () => { d.close(); act(action, items, { parent }); }, "primary"));
  });
  go(null, "My Drive");
}
function open(item) {
  if (S.view === "trash") return;
  if (item.dir) return void (location.hash = "#drive/" + item.id);
  const src = contentUrl(item, true), ext = item.name.split(".").pop().toLowerCase();
  const body = h("div", { class: "stack" });
  modal(item.name, body, { big: true });
  const actions = h("div", { class: "row" }, h("span", { class: "muted" }, `${fmt(item.size)}, modified ${when(item.modified)}`), can(item, "download") && btn("Download", "down", () => download(item), "primary"));
  if (item.editable || ["txt", "md", "csv", "json", "log"].includes(ext)) {
    fetch(src).then(async (r) => {
      if (!r.ok) throw new Error("Preview is not available.");
      const area = h("textarea", { class: "editor", readonly: !(can(item, "edit") && item.editable), "aria-label": "File content" });
      area.value = item.size > 1048576 ? "This text file is too large to preview. Download it instead." : await r.text();
      body.replaceChildren(area, actions);
      if (can(item, "edit") && item.editable) actions.append(btn("Save", "edit", () => run(async () => { await api(`/api/files/${item.id}/text`, { method: "PUT", json: { text: area.value } }); toast("Saved."); await filesPage(); }), "primary"));
    }).catch((e) => body.replaceChildren(h("p", { class: "error" }, e.message), actions));
    return;
  }
  const el = isImage(item) ? h("img", { class: "preview", src, alt: item.name })
    : /^video\//.test(item.mime) ? h("video", { class: "preview", src, controls: true })
    : /^audio\//.test(item.mime) ? h("audio", { src, controls: true, style: "width:100%" })
    : item.mime === "application/pdf" ? h("iframe", { class: "preview", src, title: item.name })
    : empty("file", "No preview for this file type.");
  body.append(el, actions);
}
function shareDialog(item) {
  const body = h("div", { class: "stack" });
  modal(`Share "${item.name}"`, body);
  const PERMS = [["view", "View and preview"], ["download", "Download"], ["upload", "Upload"], ["mkdir", "Create folders"], ["edit", "Edit and rename"], ["delete", "Delete"]];
  const draw = () => run(async () => {
    const r = await api(`/api/files/${item.id}/shares`);
    body.replaceChildren(
      h("h2", {}, "People"),
      h("ul", { class: "plain" }, r.users.map((u) => h("li", { class: "row" }, h("span", {}, h("b", {}, u.username), " ", h("span", { class: "muted" }, u.perms.join(", ") + (u.expires_in ? `, ${u.expires_in}` : ", no expiry"))),
        btn("Remove", "x", () => run(async () => { await api(`/api/files/${item.id}/shares?share=${u.id}`, { method: "DELETE" }); draw(); }))))),
      form([field("Username (sharing again replaces permissions)", "username"), select("Access time", "days", [["0", "No expiry"], ["1", "1 day"], ["7", "7 days"], ["30", "30 days"]], "7"), h("div", { class: "row" }, PERMS.map(([p, l]) => check(l, p, p === "view" || p === "download")))], "Share", async (d) => {
        await api(`/api/files/${item.id}/shares`, { method: "POST", json: { username: d.username, days: Number(d.days || 0), perms: PERMS.map((p) => p[0]).filter((p) => d[p]) } }); toast("Shared."); draw();
      }),
      h("h2", {}, "Links (local network only)"),
      h("ul", { class: "plain" }, r.links.map((l) => h("li", { class: "row" }, h("span", { class: "muted" }, `${l.protected ? "Password, " : ""}${l.expires_in || "no expiry"}${l.max_downloads != null ? `, ${l.remaining_downloads}/${l.max_downloads} downloads left` : ""}, ${l.hits} opens`),
        btn("Revoke", "x", () => run(async () => { await api("/api/links/" + l.id, { method: "DELETE" }); draw(); }))))),
      form([field("Password (optional)", "password", { required: false, type: "password" }), field("Expires after days (0 = never)", "days", { type: "number", min: 0, value: 7 }), field("Max downloads (0 = unlimited)", "max_downloads", { type: "number", min: 0, value: 0 }), check("Allow download", "download", true)], "Create link", async (d) => {
        const made = await api(`/api/files/${item.id}/link`, { method: "POST", json: d });
        const out = h("input", { value: made.url, readonly: true, "aria-label": "Share link" });
        modal("Your link", h("div", { class: "stack" }, h("p", { class: "muted" }, "Copy it now; it is shown only once."), out, btn("Copy", "copy", () => { out.select(); document.execCommand("copy"); toast("Link copied."); }, "primary")));
        draw();
      }),
      h("p", { class: "muted" }, "Anyone who can view a file can still take a screenshot or record the screen."));
  });
  draw();
}

/* ---------- uploads ---------- */
function uploadPanel() {
  let p = $(".uploads");
  if (!p) {
    p = h("aside", { class: "uploads glass", "aria-label": "Uploads" }, h("div", { class: "row" }, h("b", {}, "Uploads"),
      h("div", { class: "row" }, h("button", { type: "button", class: "mini", onclick: () => p.querySelectorAll(".up-row.done, .up-row.fail").forEach((r) => r.remove()) }, "Clear finished"),
        ibtn("Hide", "x", () => p.remove()))),
    S.user && S.user.max_file > 0 && h("div", { class: "muted" }, `Largest single file: ${fmt(S.user.max_file)}`));
    document.body.append(p);
  }
  return p;
}
let queue = Promise.resolve();
function uploadFiles(files, targetParent) {
  const parent = targetParent !== undefined ? targetParent : S.folder;
  for (const file of files) {
    const bar = h("i", { style: "width:0" }), status = h("span", { class: "muted" }, "Waiting");
    let cancelled = false, id = null;
    const row = h("div", { class: "up-row" }, h("div", { class: "row" }, h("span", { class: "name", style: "max-width:220px" }, file.name), ibtn("Cancel", "x", () => { cancelled = true; if (id) api("/api/uploads/" + id, { method: "DELETE" }).catch(() => {}); row.remove(); })), h("div", { class: "meter" }, bar), status);
    uploadPanel().append(row);
    if (S.user && S.user.max_file > 0 && file.size > S.user.max_file) {  // the server enforces this too; this just saves the wait
      const why = `Too large. The limit is ${fmt(S.user.max_file)} per file.`;
      status.textContent = why; status.className = "error"; row.classList.add("fail"); bar.style.width = "100%";
      toast(`${file.name}: ${why}`, true);
      continue;
    }
    queue = queue.then(async () => {
      if (cancelled) return;
      const start = await api("/api/uploads", { method: "POST", json: { name: file.name, size: file.size, parent, stamp: String(file.lastModified) } });
      id = start.id;
      let offset = start.received, failures = 0;
      while (offset < file.size && !cancelled) {
        try {
          const r = await api("/api/uploads/" + id, { method: "PUT", raw: file.slice(offset, offset + start.chunk), headers: { "X-Offset": offset, "Content-Type": "application/octet-stream" } });
          offset = r.received; failures = 0;
        } catch (e) {
          if (e.status === 409) offset = e.data.received;
          else if (e.status || ++failures > 5) throw e;
          else { status.textContent = "Connection lost, retrying"; await new Promise((r) => setTimeout(r, 2000 * failures)); continue; }
        }
        bar.style.width = (100 * offset) / file.size + "%"; status.textContent = `${fmt(offset)} of ${fmt(file.size)}`;
      }
      if (cancelled) return;
      if (!file.size) await api(`/api/uploads/${id}/finish`, { method: "POST", json: {} });
      bar.style.width = "100%"; status.textContent = "Complete"; row.classList.add("done");
      const ext = file.name.split(".").pop().toLowerCase();
      const catHint = file.type.startsWith("image/") || /^(png|jpe?g|gif|webp|avif|bmp)$/.test(ext) ? "Images"
        : file.type.startsWith("video/") || /^(mp4|webm|ogg|mov|m4v|mkv|avi)$/.test(ext) ? "Videos"
        : file.type.startsWith("audio/") || /^(mp3|flac|wav|aac|m4a|opus)$/.test(ext) ? "Music"
        : /^(pdf|doc|docx|xls|xlsx|ppt|pptx|txt|md|csv)$/.test(ext) ? "Documents" : "";
      if (catHint) status.textContent = `Complete · auto-sorted to ${catHint}`;
      if (S.view === "drive") await filesPage();
    }).catch((e) => { status.textContent = e.message; status.className = "error"; row.classList.add("fail"); toast(`${file.name}: ${e.message}`, true); });
  }
}
document.addEventListener("dragover", (e) => { if (S.user && S.view === "drive" && e.dataTransfer.types.includes("Files")) { e.preventDefault(); $("#view")?.classList.add("drop"); } });
document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) $("#view")?.classList.remove("drop"); });
document.addEventListener("drop", (e) => {
  $("#view")?.classList.remove("drop");
  if (!e.dataTransfer.files.length) return;
  e.preventDefault();
  if (S.user && S.view === "drive") uploadFiles(e.dataTransfer.files);
});

/* ---------- account pages ---------- */
const meter = (used, total) => h("div", { class: "meter", role: "meter", "aria-valuenow": used, "aria-valuemax": total }, h("i", { style: `width:${total ? Math.min(100, (100 * used) / total) : 0}%` }));
const stat = (label, value) => h("div", { class: "stat" }, h("span", { class: "muted" }, label), h("b", {}, value));
async function homePage() {
  skeleton();
  const [me, recent] = await Promise.all([api("/api/auth/profile"), api("/api/files?view=recent")]);
  S.user = me.user;
  if (S.view !== "home") return;
  Object.assign(S, { items: recent.items.slice(0, 8), crumbs: [] });
  show(h("h1", {}, "Welcome, " + S.user.full_name),
    h("div", { class: "stats" }, stat("Storage used", fmt(S.user.used)), stat("Available", fmt(Math.max(0, S.user.quota - S.user.used)))), meter(S.user.used, S.user.quota),
    h("div", { class: "row" }, btn("Open My Drive", "drive", () => (location.hash = "#drive"), "primary")),
    h("h2", {}, "Recent files"), S.items.length ? h("div", { class: "items" }, S.items.map(card)) : empty("up", "No files yet. Upload something from My Drive."));
}
/* ---------- gallery, slideshow, audio playlists & auto-upload ---------- */
const isVideo = (i) => !i.dir && (/^video\//.test(i.mime) || /\.(mp4|webm|ogg|mov|m4v|mkv)$/i.test(i.name));
let galleryFilter = "all";
let autoUploadStatus = "";

function openSlideshow(items, startIdx = 0) {
  if (!items.length) return;
  let idx = startIdx, timer = null, playing = false;
  const stage = h("div", { class: "lb-stage" });
  const titleEl = h("div", { class: "lb-title" });
  const countEl = h("span", { class: "muted" });
  const playBtn = btn("Slideshow", "clock", togglePlay, "mini");
  const dlBtn = h("a", { class: "btn mini" }, icon("down"), "Download");
  const stop = () => { if (timer) { clearInterval(timer); timer = null; } playing = false; playBtn.querySelector("span").textContent = "Slideshow"; };
  const close = () => { stop(); document.removeEventListener("keydown", onKey); box.remove(); };
  function togglePlay() {
    if (playing) { stop(); return; }
    playing = true;
    playBtn.querySelector("span").textContent = "Pause";
    timer = setInterval(() => { if (!isVideo(items[idx])) go(1); }, 5000);
  }
  function go(delta) { idx = (idx + delta + items.length) % items.length; draw(); }
  function onKey(e) {
    if (e.key === "Escape") close();
    else if (e.key === "ArrowLeft") go(-1);
    else if (e.key === "ArrowRight") go(1);
    else if (e.key === " ") { e.preventDefault(); togglePlay(); }
  }
  function draw() {
    const it = items[idx];
    const src = contentUrl(it, true);
    titleEl.textContent = it.name;
    countEl.textContent = `${idx + 1} / ${items.length}  (${fmt(it.size)})`;
    dlBtn.href = contentUrl(it);
    dlBtn.download = it.name;
    const media = isVideo(it)
      ? h("video", { class: "lb-media", src, controls: true, autoplay: true })
      : h("img", { class: "lb-media", src, alt: it.name });
    stage.replaceChildren(media);
  }
  const box = h("div", { class: "lightbox", role: "dialog", "aria-modal": "true", "aria-label": "Media slideshow" },
    h("div", { class: "lb-top" }, h("div", {}, titleEl, countEl), h("div", { class: "row" }, playBtn, dlBtn, ibtn("Close", "x", close))),
    h("div", { class: "lb-body" },
      items.length > 1 && h("button", { type: "button", class: "lb-nav lb-prev", "aria-label": "Previous", onclick: () => go(-1) }, "<"),
      stage,
      items.length > 1 && h("button", { type: "button", class: "lb-nav lb-next", "aria-label": "Next", onclick: () => go(1) }, ">")));
  document.body.append(box);
  document.addEventListener("keydown", onKey);
  draw();
}

const _idb = () => new Promise((res, rej) => {
  const req = indexedDB.open("clouddrive-autoupload", 1);
  req.onupgradeneeded = () => req.result.createObjectStore("handles");
  req.onsuccess = () => res(req.result);
  req.onerror = () => rej(req.error);
});
async function saveDirHandle(handle) {
  const db = await _idb();
  return new Promise((res, rej) => { const tx = db.transaction("handles", "readwrite"); tx.objectStore("handles").put(handle, "camera"); tx.oncomplete = res; tx.onerror = rej; });
}
async function loadDirHandle() {
  try {
    const db = await _idb();
    return new Promise((res) => { const tx = db.transaction("handles", "readonly"); const r = tx.objectStore("handles").get("camera"); r.onsuccess = () => res(r.result || null); r.onerror = () => res(null); });
  } catch { return null; }
}
async function backupCameraFiles(fileList) {
  const files = [...fileList].filter((f) => f && (f.type.startsWith("image/") || f.type.startsWith("video/") || /\.(png|jpe?g|gif|webp|avif|bmp|mp4|mov|webm|m4v|mkv)$/i.test(f.name)));
  if (!files.length) { toast("No photos or videos found to back up."); return; }
  const check = await api("/api/uploads/auto-check", {
    method: "POST",
    json: { items: files.map((f) => ({ name: f.name, size: f.size, stamp: String(f.lastModified || "") })) },
  });
  const toSend = check.missing.map((i) => files[i]);
  autoUploadStatus = `${toSend.length} new to upload, ${check.skipped} already backed up (${check.folder_name}).`;
  if (toSend.length) {
    uploadFiles(toSend, check.folder_id);
    toast(`Backing up ${toSend.length} new photo(s)/video(s) to ${check.folder_name}.`);
  } else {
    toast(`All ${check.skipped} photo(s)/video(s) are already backed up.`);
  }
  try { localStorage.lastAutoBackup = new Date().toLocaleString(); } catch { /* ignore */ }
}
async function syncLinkedFolder(handle, silent) {
  if (!handle) return;
  const perm = handle.queryPermission ? await handle.queryPermission({ mode: "read" }) : "granted";
  if (perm !== "granted") {
    if (silent) return;
    if ((await handle.requestPermission({ mode: "read" })) !== "granted") return;
  }
  const files = [];
  for await (const entry of handle.values()) {
    if (entry.kind === "file") files.push(await entry.getFile());
  }
  await backupCameraFiles(files);
}

async function galleryPage() {
  skeleton();
  const r = await api("/api/files?view=gallery");
  if (S.view !== "gallery") return;
  const all = r.items;
  const items = galleryFilter === "photos" ? all.filter(isImage) : galleryFilter === "videos" ? all.filter(isVideo) : all;
  const picker = h("input", { type: "file", accept: "image/*,video/*", multiple: true, hidden: true, onchange: () => run(async () => { await backupCameraFiles(picker.files); picker.value = ""; await galleryPage(); }) });
  const canPickDir = typeof window.showDirectoryPicker === "function";
  let lastBackup = "";
  try { lastBackup = localStorage.lastAutoBackup || ""; } catch { /* ignore */ }
  const autoBox = h("div", { class: "qr-box" },
    h("div", { class: "stack", style: "flex:1;min-width:220px" },
      h("b", {}, "Phone auto-upload (Photos / Camera Roll)"),
      h("p", { class: "muted" }, autoUploadStatus || (lastBackup ? `Last backup: ${lastBackup}` : "Automatically skips photos and videos already backed up.")),
      h("div", { class: "row" },
        btn("Back up photos now", "up", () => picker.click(), "primary"),
        canPickDir && btn("Link camera folder", "drive", () => run(async () => {
          const handle = await window.showDirectoryPicker({ mode: "read" });
          await saveDirHandle(handle);
          await syncLinkedFolder(handle, false);
          await galleryPage();
        })),
        canPickDir && btn("Sync linked folder", "restore", () => run(async () => {
          const handle = await loadDirHandle();
          if (!handle) { toast("No folder linked yet. Click 'Link camera folder' first.", true); return; }
          await syncLinkedFolder(handle, false);
          await galleryPage();
        }))),
      picker));
  const tabs = h("div", { class: "tabs" }, [["all", "All"], ["photos", "Photos"], ["videos", "Videos"]].map(([k, lbl]) =>
    h("button", { class: galleryFilter === k ? "on" : "", onclick: () => { galleryFilter = k; run(galleryPage); } }, lbl)));
  const grid = items.length ? h("div", { class: "gallery-grid" }, items.map((it, i) => {
    const mediaEl = isImage(it)
      ? h("img", { src: contentUrl(it, true) + "&thumb=1", loading: "lazy", decoding: "async", alt: it.name })
      : h("div", { class: "vid-tile" }, icon("video"), h("span", { class: "badge" }, "Video"));
    return h("button", { type: "button", class: "gallery-item", title: it.name, onclick: () => openSlideshow(items, i) }, mediaEl, h("span", { class: "g-cap" }, it.name));
  })) : empty("image", "No photos or videos yet. Back up photos above or upload to My Drive.");
  show(
    h("div", { class: "row" }, h("h1", {}, "Gallery"), items.length > 0 && btn("Start slideshow", "image", () => openSlideshow(items, 0), "primary")),
    autoBox, tabs, grid);
}

let audioState = { idx: -1, shuffle: false, autoNext: true };
async function musicPage() {
  skeleton();
  const r = await api("/api/files?view=music");
  if (S.view !== "music") return;
  const tracks = r.items;
  if (!tracks.length) {
    return show(h("h1", {}, "Music & Playlists"), empty("music", "No audio files yet. Upload MP3, FLAC, WAV, or OGG files to My Drive."));
  }
  const player = h("audio", { controls: true, style: "width:100%" });
  const nowTitle = h("b", {}, "Select a track to play");
  const rows = [];
  const playAt = (i) => {
    if (i < 0 || i >= tracks.length) return;
    audioState.idx = i;
    const t = tracks[i];
    player.src = contentUrl(t, true);
    nowTitle.textContent = t.name;
    rows.forEach((el, j) => el.classList.toggle("on", j === i));
    player.play().catch(() => {});
  };
  const next = () => {
    if (audioState.shuffle && tracks.length > 1) {
      let n = audioState.idx;
      while (n === audioState.idx) n = Math.floor(Math.random() * tracks.length);
      playAt(n);
    } else {
      playAt((audioState.idx + 1) % tracks.length);
    }
  };
  const prev = () => playAt((audioState.idx - 1 + tracks.length) % tracks.length);
  player.addEventListener("ended", () => { if (audioState.autoNext) next(); });
  const list = h("ul", { class: "plain playlist" }, tracks.map((t, i) => {
    const row = h("li", { class: "row track-row" + (i === audioState.idx ? " on" : ""), onclick: () => playAt(i) },
      h("span", { class: "name" }, t.name), h("span", { class: "muted" }, fmt(t.size)));
    rows.push(row);
    return row;
  }));
  const shufBtn = btn(audioState.shuffle ? "Shuffle: On" : "Shuffle: Off", "copy", () => { audioState.shuffle = !audioState.shuffle; shufBtn.querySelector("span").textContent = audioState.shuffle ? "Shuffle: On" : "Shuffle: Off"; }, "mini");
  const autoBtn = btn(audioState.autoNext ? "Auto-next: On" : "Auto-next: Off", "clock", () => { audioState.autoNext = !audioState.autoNext; autoBtn.querySelector("span").textContent = audioState.autoNext ? "Auto-next: On" : "Auto-next: Off"; }, "mini");
  show(
    h("h1", {}, "Music & Playlists"),
    h("div", { class: "stack stat" },
      h("div", { class: "row" }, nowTitle, h("div", { class: "row" }, btn("Prev", null, prev, "mini"), btn("Play all", "music", () => playAt(0), "mini primary"), btn("Next", null, next, "mini"), shufBtn, autoBtn)),
      player),
    list);
}

async function storagePage() {
  skeleton();
  const r = await api("/api/storage/report");
  if (S.view !== "storage") return;
  const cleanup = (action, msg) => run(async () => {
    if (!confirm(msg)) return;
    const out = await api("/api/storage/cleanup", { method: "POST", json: { action } });
    toast(`Cleaned ${out.removed} item(s), freed ${fmt(out.freed_bytes)}.`);
    await storagePage();
  });
  show(
    h("h1", {}, "Storage & Cleanup"),
    h("div", { class: "stats" },
      stat("Used", fmt(r.used)),
      stat("Available", fmt(Math.max(0, r.quota - r.used))),
      stat("Duplicate waste", fmt(r.reclaimable)),
      stat("Trash", fmt(r.trash_bytes))),
    meter(r.used, r.quota),
    h("div", { class: "row" },
      r.reclaimable > 0 && btn(`Clean duplicates (free ${fmt(r.reclaimable)})`, "copy", () => cleanup("dedupe", `Move duplicate copies to Trash and free ${fmt(r.reclaimable)}? The oldest copy of each file is kept.`), "primary"),
      r.trash_count > 0 && btn(`Empty trash (free ${fmt(r.trash_bytes)})`, "trash", () => cleanup("empty_trash", `Permanently delete ${r.trash_count} item(s) in Trash to free ${fmt(r.trash_bytes)}?`), "danger"),
      btn("Review trash", "trash", () => (location.hash = "#trash"))),
    h("h2", {}, "Duplicate files"),
    r.duplicate_groups.length ? table(["File (kept)", "Copies", "Wasted", "Extra locations", ""], r.duplicate_groups.map((g) => [
      h("div", {}, h("b", {}, g.keep.name), h("div", { class: "muted" }, g.keep.path)),
      `${g.count}x (${fmt(g.size)})`,
      fmt(g.wasted),
      h("div", { class: "muted" }, g.extras.map((e) => `${e.path}/${e.name}`).join(", ")),
      btn("Trash extras", "trash", () => run(async () => {
        await api("/api/files/action", { method: "POST", json: { action: "trash", ids: g.extras.map((e) => e.id) } });
        toast(`Moved ${g.extras.length} duplicate(s) to Trash.`);
        await storagePage();
      }), "mini"),
    ])) : h("p", { class: "muted" }, "No duplicate files found."),
    h("h2", {}, "Biggest files"),
    r.biggest.length ? table(["Name", "Folder", "Size", ""], r.biggest.map((f) => [
      h("b", {}, f.name), f.path, fmt(f.size),
      btn("Trash", "trash", () => run(async () => {
        await api("/api/files/action", { method: "POST", json: { action: "trash", ids: [f.id] } });
        toast(`Moved ${f.name} to Trash.`);
        await storagePage();
      }), "mini"),
    ])) : h("p", { class: "muted" }, "No files uploaded yet."));
}
async function profilePage() {
  const me = (await api("/api/auth/profile")).user;
  show(h("h1", {}, "Profile"), h("p", { class: "muted" }, "Username: " + me.username),
    form([field("Full name", "full_name", { value: me.full_name }), field("Email", "email", { type: "email", value: me.email })], "Save", async (d) => { S.user = (await api("/api/auth/profile", { method: "POST", json: d })).user; toast("Profile saved."); }),
    h("div", { class: "row" }, btn("Terms and Conditions", "file", () => showPolicy("terms")), btn("Privacy Policy", "file", () => showPolicy("privacy"))));
}
async function securityPage() {
  const s = await api("/api/auth/sessions");
  show(h("h1", {}, "Security"), h("h2", {}, "Password"), passwordForm(),
    h("h2", {}, "Sessions"), h("div", { class: "row" }, h("span", {}, `${s.count} active session(s)`), btn("Sign out other devices", "out", () => run(async () => { const r = await api("/api/auth/sessions", { method: "DELETE" }); toast(`Signed out ${r.revoked} session(s).`); route(); }))),
    h("h2", {}, "Recovery"), h("p", { class: "muted" }, `${S.user.recovery_left} recovery codes left. Saving new answers issues new codes.`),
    form([field("Current password", "current", { type: "password" }), questionFields()], "Save and get new codes", async (d) => { const r = await api("/api/auth/security", { method: "POST", json: d }); showCodes(r.recovery_codes, () => route()); }));
}

/* ---------- support ---------- */
async function helpPage() {
  const all = S.user.admin;
  const r = await api("/api/tickets" + (all ? "?all=1" : ""));
  const fd = h("input", { type: "file", name: "attachment", accept: ".png,.jpg,.jpeg,.webp,.gif,.pdf,.txt,.log" });
  show(h("h1", {}, "Help & Support"),
    h("ul", { class: "plain" }, r.items.map((t) => h("li", {}, h("button", { class: "btn row", style: "width:100%", onclick: () => ticketDialog(t.id) }, h("span", {}, `${t.ref}  ${t.subject}`), h("span", { class: "badge" }, (all ? t.user + ", " : "") + t.status_label))))),
    !r.items.length && empty("help", "No tickets yet."),
    h("h2", {}, "New ticket"),
    form([select("Category", "category", r.categories), field("Subject", "subject"), h("label", {}, "Description", h("textarea", { name: "body", rows: 4, required: true })), h("label", {}, "Screenshot or attachment (optional, up to 5 MB)", fd)], "Submit ticket", async (d) => {
      const body = new FormData();
      for (const k of ["category", "subject", "body"]) body.append(k, d[k]);
      if (fd.files[0]) body.append("attachment", fd.files[0]);
      const t = await api("/api/tickets", { method: "POST", form: body });
      await helpPage(); ticketDialog(t.id);
    }));
}
function ticketDialog(id) {
  const box = h("div", { class: "stack" });
  const d = modal("Support ticket", box, { big: true });
  d.addEventListener("close", () => S.view === "help" && route());
  const send = (fields) => { const b = new FormData(); for (const [k, v] of Object.entries(fields)) b.append(k, v); return api("/api/tickets/" + id, { method: "POST", form: b }); };
  const draw = (t) => {
    const staff = S.user.admin;
    box.replaceChildren(h("div", { class: "row" }, h("b", {}, `${t.ref}  ${t.subject}`), h("span", { class: "badge" }, t.status_label)),
      ...t.messages.map((m) => h("div", { class: "msg " + m.author }, h("div", { class: "muted" }, `${{ user: t.user, ai: "Assistant", admin: "Administrator" }[m.author]}, ${when(m.created)}`), m.body, m.attachment && h("div", {}, h("a", { href: "/api/attachments/" + m.id }, m.attachment)))),
      form([h("label", {}, "Reply", h("textarea", { name: "body", rows: 3, required: true }))], "Send", async (x) => draw(await send({ body: x.body }))),
      h("div", { class: "row" }, btn("Problem solved", "shield", () => run(async () => draw(await send({ action: "solved" })))), btn("Ask an administrator", "user", () => run(async () => draw(await send({ action: "escalate" }))))),
      ...(staff ? [form([select("Set status", "status", [["progress", "In progress"], ["waiting", "Waiting for user"], ["resolved", "Resolved"], ["closed", "Closed"]])], "Update status", async (x) => draw(await send({ action: "status", status: x.status }))),
        btn("Propose knowledge article", "file", async () => { const text = await ask("Knowledge article", "Solution (remove personal details)"); if (text) run(async () => { draw(await send({ action: "article", body: text })); toast("Saved for review in Admin, Settings."); }); })] : []));
  };
  run(async () => draw(await api("/api/tickets/" + id)));
}

/* ---------- admin ---------- */
let adminTab = "Overview";
const table = (head, rows) => h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, head.map((x) => h("th", {}, x)))), h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c) => h("td", {}, c)))))));
async function adminPage() {
  if (!S.user.admin) return show(empty("shield", "Administrator access required."));
  const tabs = h("div", { class: "tabs" }, ["Overview", "Users", "Links", "Logs", "Backups", "Settings"].map((t) => h("button", { class: t === adminTab ? "on" : "", onclick: () => { adminTab = t; run(adminPage); } }, t)));
  const body = h("div", { class: "stack" }, h("div", { class: "skel" }));
  show(h("h1", {}, "Admin Portal"), tabs, body);
  const fill = (...k) => body.replaceChildren(...k.flat().filter(Boolean));
  const reload = () => run(adminPage);
  if (adminTab === "Overview") {
    const s = await api("/api/admin/stats");
    fill(h("h2", {}, "Storage"), meter(s.disk.used, s.disk.total),
      h("div", { class: "stats" }, [["Disk capacity", s.disk.total], ["Disk used", s.disk.used], ["Disk free", s.disk.free], ["Usable budget", s.disk.budget], ["Allocated quota", s.allocated], ["User files", s.user_files], ["Unused allocation", s.unused_allocation], ["Unallocated", s.unallocated], ["Trash", s.trash], ["Backups", s.backups]].map(([l, v]) => stat(l, fmt(v)))),
      h("h2", {}, "System"),
      h("div", { class: "stats" }, [["Users", s.users], ["Active (5 min)", s.active_users], ["Uploads (24h)", s.uploads_24h], ["Uploads running", s.uploads_running], ["CPU cores", s.cpu_count], ["Load (1 min)", s.load == null ? "unavailable" : s.load.toFixed(2)], ["RAM available", s.memory ? fmt(s.memory.available) : "unavailable"], ["RAM total", s.memory ? fmt(s.memory.total) : "unavailable"], ["Uptime", Math.floor(s.uptime / 3600) + " h"], ["Version", s.version], ["Database", s.database], ["AI", s.ai.enabled ? (s.ai.online ? "online" : "offline") : "disabled"]].map(([l, v]) => stat(l, v))),
      h("p", { class: "muted" }, `${s.platform}. Last backup: ${s.backup_status ? s.backup_status.message : "none yet"}`),
      h("h2", {}, "Open on your phone"),
      h("div", { class: "qr-box" },
        h("img", { class: "qr", src: "/api/admin/qr", alt: "QR code for " + (s.lan_url || location.origin), width: 168, height: 168 }),
        h("div", { class: "stack", style: "flex:1;min-width:200px" },
          h("p", {}, "Scan this QR code with a phone on the same Wi-Fi to open CLOUD DRIVE."),
          h("input", { value: s.lan_url || location.origin, readonly: true, "aria-label": "Server LAN address" }),
          h("div", { class: "row" }, btn("Copy address", "copy", () => { navigator.clipboard?.writeText(s.lan_url || location.origin); toast("Address copied."); })))),
      h("h2", {}, "Updates"),
      h("div", { class: "row" }, h("span", {}, s.update?.available
        ? `Update available: v${s.update.latest} (installed v${s.version})` + (s.update.expired ? " — grace period expired, update required" : s.update.remaining_seconds != null ? ` — ${fmtLeft(s.update.remaining_seconds)} remaining` : "")
        : s.update?.latest ? `Up to date: v${s.version} (latest v${s.update.latest})`
        : s.update?.error || "Updates not checked yet."),
      h("div", { class: "row" },
        s.update?.release_url && h("a", { class: "btn", href: s.update.release_url, target: "_blank", rel: "noopener noreferrer" }, "View release"),
        btn("Check for updates", "restore", () => run(async () => { const u = await api("/api/admin/update-check", { method: "POST", json: {} }); S.boot.update = u; if (u.expired) return updateRequiredPage(u); shell(); route(); })))),
      s.update?.checked && h("p", { class: "muted" }, `Last checked: ${new Date(s.update.checked * 1000).toLocaleString()}` + (s.update?.error ? ` — ${s.update.error}` : "")),
      s.update?.available && s.update?.release_notes && h("pre", { class: "doc" }, s.update.release_notes),
      h("p", { class: "muted" }, "To install an update, run 'sudo clouddrive update' on the server. When a new release is detected, this version continues working for 24 hours."));
  } else if (adminTab === "Users") {
    const rows = h("div", {});
    const temp = (u, pw) => modal("Temporary password", h("div", { class: "stack" }, h("p", {}, `Give this to ${u}. It is shown once and must be changed at first sign-in.`), h("input", { value: pw, readonly: true })));
    const change = (u, json) => run(async () => { const r = await api("/api/admin/users/" + u.id, { method: "POST", json }); if (r.temporary_password) temp(u.username, r.temporary_password); toast("Saved."); load(); });
    const load = (q = "") => run(async () => {
      const r = await api("/api/admin/users?q=" + encodeURIComponent(q));
      rows.replaceChildren(table(["User", "Storage", "Status", "Actions"], r.items.map((u) => [
        h("div", {}, h("b", {}, u.username), h("div", { class: "muted" }, `${u.full_name}, ${u.email}${u.admin ? ", admin" : ""}`)),
        `${fmt(u.used)} of ${fmt(u.quota)}`, h("div", {}, u.active ? "Active" : "Blocked", h("div", { class: "muted" }, "Seen " + when(u.last_seen))),
        h("div", { class: "row" }, btn("Quota", "pie", async () => { const v = await ask("Quota for " + u.username, "Gigabytes (0 to 60)", (u.quota / 1073741824).toFixed(1), "number"); if (v != null) change(u, { action: "quota", quota_gb: v }); }),
          u.id !== S.user.id && btn(u.active ? "Block" : "Unblock", "shield", () => change(u, { action: u.active ? "block" : "unblock" })),
          u.id !== S.user.id && btn("Reset password", "restore", () => confirm(`Reset the password for ${u.username}?`) && change(u, { action: "reset" })),
          btn("Revoke sessions", "out", () => change(u, { action: "revoke" })))])));
    });
    fill(h("input", { type: "search", placeholder: "Search users", "aria-label": "Search users", oninput: (e) => load(e.target.value) }), rows, h("h2", {}, "Create user"),
      form([field("Full name", "full_name"), field("Username", "username"), field("Email", "email", { type: "email" }), field("Quota (GB)", "quota_gb", { type: "number", min: 0, max: 60, step: 0.1, value: 1 }), check("Administrator", "admin")], "Create user",
        async (d, f) => { const r = await api("/api/admin/users", { method: "POST", json: d }); temp(r.user.username, r.temporary_password); f.reset(); load(); }));
    load();
  } else if (adminTab === "Links") {
    const r = await api("/api/admin/links");
    fill(r.items.length ? table(["Owner", "Item", "Protection", "Opens", ""], r.items.map((l) => [l.owner, l.item, (l.protected ? "Password, " : "") + (l.expires_in || "no expiry") + (l.max_downloads != null ? `, ${l.remaining_downloads}/${l.max_downloads} left` : ""), l.hits, btn("Revoke", "x", () => run(async () => { await api("/api/links/" + l.id, { method: "DELETE" }); reload(); }))])) : empty("share", "No active links."));
  } else if (adminTab === "Logs") {
    const rows = h("div", {});
    const load = (sec) => run(async () => { const r = await api("/api/admin/logs" + (sec ? "?security=1" : "")); rows.replaceChildren(table(["Time", "Actor", "Event", "Detail", "Address"], r.items.map((a) => [when(a.at), a.actor, a.action, a.detail, a.ip]))); });
    fill(h("label", { class: "check" }, h("input", { type: "checkbox", onchange: (e) => load(e.target.checked) }), "Security events only"), rows); load(false);
  } else if (adminTab === "Backups") {
    const r = await api("/api/admin/backups");
    fill(h("p", { class: "muted" }, r.status ? `${r.status.message} (${when(r.status.at * 1000)})` : "No backup has run yet."),
      h("div", { class: "row" }, btn("Back up now", "copy", () => run(async () => { toast("Backup started."); await api("/api/admin/backups", { method: "POST", json: {} }); toast("Backup verified."); reload(); }), "primary")),
      r.items.length ? table(["File", "Size", "Created"], r.items.map((b) => [b.name, fmt(b.size), when(b.created * 1000)])) : null,
      h("p", { class: "muted" }, "Restore on the server with: sudo clouddrive restore FILE. Copy backups to another disk to survive a disk failure."));
  } else {
    const s = await api("/api/admin/settings");
    const provDefaults = { auto: "", ollama: "http://127.0.0.1:11434", lmstudio: "http://127.0.0.1:1234", llamacpp: "http://127.0.0.1:8081", custom: "" };
    const aiOut = h("div", { class: "stack" });
    const urlInput = h("input", { name: "ai_url", value: s.ai_url || "", placeholder: "http://127.0.0.1:11434 (blank = auto-detect)" });
    const modelInput = h("input", { name: "ai_model", value: s.ai_model || "", placeholder: "Leave blank to use first loaded model" });
    const provSelect = h("select", { name: "ai_provider", onchange: () => { if (!urlInput.value && provDefaults[provSelect.value]) urlInput.value = provDefaults[provSelect.value]; } },
      s.ai.providers.map((p) => h("option", { value: p.id }, p.default_url ? `${p.label} (${p.default_url})` : p.label)));
    provSelect.value = s.ai_provider || "auto";
    const pickModel = (m) => { modelInput.value = m; toast(`Selected model: ${m}. Click Save settings to apply.`); };
    const modelsList = s.ai.models || [];
    const ggufList = s.ai.gguf_models || [];
    fill(
      form([
        field("Server name", "server_name", { value: s.server_name }),
        field("Default quota (GB)", "default_quota_gb", { type: "number", min: 0.1, max: 60, step: 0.1, value: s.default_quota_gb }),
        field("Largest single file (MB, 0 = no limit)", "max_file_mb", { type: "number", min: 0, step: 1, value: s.max_file_mb }),
        check("Allow sign-up", "signup", s.signup),
        h("h2", {}, "Local AI Support Assistant"),
        check("Enable AI support assistant", "ai_enabled", s.ai_enabled),
        check("Answer any user question (even without a matching help article)", "ai_any_question", s.ai_any_question),
        h("label", {}, "AI backend (Ollama, LM Studio, llama.cpp, or custom)", provSelect),
        h("label", {}, "Backend URL (optional)", urlInput),
        h("label", {}, "Model name (optional)", modelInput),
      ], "Save settings",
      async (d) => { const saved = await api("/api/admin/settings", { method: "POST", json: d }); S.user.max_file = (Number(saved.max_file_mb) || 0) * 1048576; toast("Settings saved."); reload(); }),
      h("div", { class: "row" },
        h("span", { class: "badge" }, s.ai.enabled ? (s.ai.online ? `Online (${s.ai.active_provider}: ${s.ai.url})` : "Offline (using help docs)") : "Disabled"),
        btn("Test AI connection", "restore", () => run(async () => {
          aiOut.replaceChildren(h("p", { class: "muted" }, "Checking Ollama, LM Studio, llama.cpp..."));
          const res = await api("/api/admin/ai/test", { method: "POST", json: { ai_provider: provSelect.value, ai_url: urlInput.value, ai_model: modelInput.value } });
          aiOut.replaceChildren(
            res.online
              ? h("div", { class: "msg ai" }, `Connected to ${res.provider} at ${res.url}.` + (res.reply ? `\n\nModel reply: ${res.reply}` : "") + (res.error ? `\n\nWarning: ${res.error}` : ""))
              : h("p", { class: "error" }, res.error || "Could not connect."),
            res.models?.length ? h("div", { class: "row" }, h("span", { class: "muted" }, "Loaded models:"), res.models.map((m) => btn(m, null, () => pickModel(m), "mini"))) : null);
        }))),
      aiOut,
      modelsList.length > 0 && h("div", { class: "row" }, h("span", { class: "muted" }, "Detected server models:"), modelsList.map((m) => btn(m, null, () => pickModel(m), "mini"))),
      ggufList.length > 0 && h("div", { class: "stack" }, h("h2", {}, "Installed local GGUF models"),
        h("ul", { class: "plain" }, ggufList.slice(0, 12).map((g) => h("li", { class: "row" }, h("span", { class: "muted" }, `${g.name} (${fmt(g.size)})`), btn("Use name", null, () => pickModel(g.name), "mini"))))),
      h("p", { class: "muted" }, "Supports Ollama (port 11434), LM Studio (port 1234), llama.cpp (port 8081), or any OpenAI-compatible local server."),
      h("h2", {}, "Knowledge articles"), s.articles.length ? table(["Article", "Status", ""], s.articles.map((a) => [h("div", {}, h("b", {}, a.title), h("div", { class: "muted" }, a.body)), a.approved ? "Approved" : "Awaiting review",
        h("div", { class: "row" }, !a.approved && btn("Approve", "shield", () => run(async () => { await api("/api/admin/articles/" + a.id, { method: "POST", json: {} }); reload(); })), btn("Delete", "trash", () => run(async () => { await api("/api/admin/articles/" + a.id, { method: "DELETE" }); reload(); })))])) : h("p", { class: "muted" }, "None proposed."));
  }
}

boot();
