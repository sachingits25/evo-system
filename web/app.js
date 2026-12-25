/* Evo System front end. Plain JavaScript, no libraries, works offline on a local network.
   Every change is sent to the server as a small "op"; the page then shows the server's copy. */
"use strict";

const S = {
  me: null, doc: null, role: "none", page: null, editing: false, display: false,
  version: 0, rendered: {}, sortBy: {}, filter: {}, skew: 0, online: true, cycle: 0,
  meta: null, pending: 0,
};
const $ = (sel, el = document) => el.querySelector(sel);

/* ---------- tiny DOM helper: everything is text, never HTML, so names cannot inject code */
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") {
      for (const [sk, sv] of Object.entries(v)) sk.startsWith("--") ? el.style.setProperty(sk, sv) : (el.style[sk] = sv);
    }
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = !!v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(5)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const ICONS = {
  edit: "M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4",
  theme: "M12 3a9 9 0 1 0 0 18c1 0 1.5-.8 1.5-1.6 0-.9-.6-1.4-.6-2.2 0-.9.7-1.5 1.6-1.5H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3zM7.5 12a1 1 0 1 0 0-.01M10 8a1 1 0 1 0 0-.01M15 8a1 1 0 1 0 0-.01",
  screen: "M3 5h18v11H3zM8 20h8M12 16v4",
  down: "M12 4v11M7 10l5 5 5-5M5 20h14",
  menu: "M4 7h16M4 12h16M4 17h16",
  plus: "M12 5v14M5 12h14",
  x: "M6 6l12 12M18 6L6 18",
  up: "M12 19V5M6 11l6-6 6 6",
  left: "M15 18l-6-6 6-6", right: "M9 6l6 6-6 6",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1V21a2 2 0 1 1-4 0v-.1a1.6 1.6 0 0 0-2.7-1.1l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.6 1.6 0 0 0 3.6 15H3a2 2 0 1 1 0-4h.1a1.6 1.6 0 0 0 1.1-2.7l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.6 1.6 0 0 0 9.7 4.6V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 2.7 1.1l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0 1.1 2.7H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5.3z",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  play: "M7 4l13 8-13 8z", pause: "M7 4h3v16H7zM14 4h3v16h-3z", reset: "M4 12a8 8 0 1 0 2.3-5.7M4 4v4h4",
  clock: "M12 7v5l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  sort: "M8 4v16M4 16l4 4 4-4M16 20V4M12 8l4-4 4 4",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2"); svg.setAttribute("stroke-linecap", "round"); svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", ICONS[name] || ""); svg.append(p);
  return svg;
}
const btn = (label, onclick, cls = "", ic = null, title = null) =>
  h("button", { class: "btn " + cls, onclick, type: "button", title: title || (ic && !label ? null : null), "aria-label": title || label || null },
    ic ? icon(ic) : null, label ? h("span", { class: ic ? "lbl" : "" }, label) : null);

/* ---------- network */
async function api(path, body) {
  const opt = body === undefined ? { credentials: "same-origin" } :
    { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  let j = {};
  try { j = await r.json(); } catch (e) { j = { ok: false, error: "The server sent something unexpected." }; }
  if (r.status === 401 && path !== "/api/login") { S.role = "none"; showLogin(); }
  return j;
}
const rid = () => (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2) + Date.now());

async function op(o, quiet) {
  const id = rid();
  S.pending++; syncDot();
  for (let attempt = 0; attempt < 4; attempt++) {
    try {
      const j = await api("/api/op", { id, op: o });
      S.pending--; syncDot();
      if (!j.ok) { toast(j.error || "That did not work.", true); await refresh(true); return null; }
      await refresh();
      return j;
    } catch (e) {
      await new Promise(r => setTimeout(r, 600 * (attempt + 1)));
    }
  }
  S.pending--; S.online = false; syncDot();
  toast("No connection. Your last change was not saved; try again.", true);
  return null;
}

let polling = null;
async function refresh(force) {
  try {
    const j = await api("/api/state?v=" + (force ? 0 : S.version));
    S.online = true;
    if (!j.ok) return;
    if (j.now) S.skew = j.now - Date.now();
    if (j.same) { syncDot(); return; }
    S.doc = j.doc; S.role = j.role; S.version = j.doc.version;
    render();
  } catch (e) { S.online = false; }
  syncDot();
}
function startPolling() {
  clearInterval(polling);
  polling = setInterval(() => { if (!document.hidden) refresh(); }, 2000);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && S.doc) refresh(); });

/* ---------- toasts and overlays */
let toastTimer = null;
function toast(msg, err) {
  document.querySelectorAll(".toast").forEach(t => t.remove());
  const t = h("div", { class: "toast" + (err ? " err" : ""), role: "status" }, msg);
  document.body.append(t);
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.remove(), err ? 5000 : 2200);
}
function modal(title, body, actions = [], wide = false) {
  const close = () => { scrim.remove(); document.removeEventListener("keydown", esc); };
  const esc = e => { if (e.key === "Escape") close(); };
  const foot = actions.length ? h("div", { class: "modal-f" }, actions.map(a => btn(a.label, async () => {
    const keep = await a.run?.(); if (keep !== true) close();
  }, a.cls || ""))) : null;
  const scrim = h("div", { class: "scrim", onmousedown: e => { if (e.target === scrim) close(); } },
    h("div", { class: "modal" + (wide ? " wide" : ""), role: "dialog", "aria-modal": "true", "aria-label": title },
      h("div", { class: "modal-h" }, h("h3", {}, title), btn("", close, "ghost icon", "x", "Close")),
      h("div", { class: "modal-b" }, body), foot));
  document.body.append(scrim);
  document.addEventListener("keydown", esc);
  setTimeout(() => scrim.querySelector("input,select,textarea,button.primary")?.focus(), 30);
  return close;
}
function drawer(title, body) {
  document.querySelectorAll(".drawer").forEach(d => d.remove());
  const d = h("aside", { class: "drawer", role: "dialog", "aria-label": title },
    h("div", { class: "modal-h" }, h("h3", {}, title), btn("", () => d.remove(), "ghost icon", "x", "Close")),
    h("div", { class: "modal-b" }, body));
  document.body.append(d);
  return d;
}
function confirmBox(msg, yes = "Delete") {
  return new Promise(res => {
    let answered = false;
    modal("Are you sure?", h("p", {}, msg), [
      { label: "Cancel", run: () => { answered = true; res(false); } },
      { label: yes, cls: "primary", run: () => { answered = true; res(true); } }]);
    const obs = setInterval(() => { if (!document.querySelector(".scrim")) { clearInterval(obs); if (!answered) res(false); } }, 200);
  });
}
const field = (label, input) => h("label", { class: "field" }, h("span", {}, label), input);
const inp = (value, attrs = {}) => h("input", { class: "inp", value: value ?? "", ...attrs });
function sel(value, options, attrs = {}) {
  const s = h("select", { class: "inp", ...attrs }, options.map(([v, l]) => h("option", { value: v }, l)));
  s.value = value ?? ""; return s;
}

/* ---------- theme */
function applyTheme(th, ev) {
  const root = document.documentElement;
  th = th || {};
  root.dataset.preset = th.preset || "midnight";
  root.dataset.font = th.font || "system";
  root.dataset.pattern = th.pattern || "none";
  root.dataset.density = th.density || "comfy";
  root.dataset.animate = th.animate === false ? "0" : "1";
  for (const k of ["accent", "bg", "surface", "text"]) root.style.removeProperty("--" + k);
  root.style.removeProperty("--scheme");
  for (const k of ["accent", "bg", "surface", "text"]) if (th[k]) root.style.setProperty("--" + k, th[k]);
  if (th.bg) root.style.setProperty("--scheme", lum(th.bg) < .4 ? "dark" : "light");
  if (th.mode === "light" || th.mode === "dark") applyMode(th.mode, th);
  root.style.setProperty("--r", (th.radius ?? 14) + "px");
  const acc = getComputedStyle(root).getPropertyValue("--accent").trim();
  root.style.setProperty("--accent-ink", lum(acc) > .55 ? "#111" : "#fff");
  const meta = $('meta[name="theme-color"]'); if (meta) meta.content = getComputedStyle(root).getPropertyValue("--bg").trim();
  if (ev) document.title = ev.name + " · Evo System";
}
function applyMode(mode, th) {
  // force light or dark while keeping the preset's accent
  const root = document.documentElement, cs = getComputedStyle(root);
  const dark = lum(cs.getPropertyValue("--bg").trim()) < .4;
  if ((mode === "dark") === dark) return;
  if (!th.bg) root.style.setProperty("--bg", mode === "dark" ? "#0e1015" : "#f7f7f5");
  if (!th.surface) root.style.setProperty("--surface", mode === "dark" ? "#171a21" : "#ffffff");
  if (!th.text) root.style.setProperty("--text", mode === "dark" ? "#eef0f4" : "#16181d");
  root.style.setProperty("--scheme", mode);
}
function lum(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec((hex || "").trim()); if (!m) return 0;
  const n = parseInt(m[1], 16), c = [n >> 16, (n >> 8) & 255, n & 255].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
  return .2126 * c[0] + .7152 * c[1] + .0722 * c[2];
}
const PRESET_INFO = {
  midnight: ["Midnight", "#0d0f14", "#161a22", "#7c9cff"], paper: ["Paper", "#f6f4ef", "#ffffff", "#c2410c"],
  neon: ["Neon arcade", "#07020f", "#140a24", "#ff2bd6"], campus: ["Campus", "#f2f6fb", "#ffffff", "#1d5fbf"],
  arena: ["Sports arena", "#0b1410", "#13211a", "#22d36b"], gala: ["Gold gala", "#0a0907", "#16130e", "#d4af37"],
  forest: ["Forest", "#eef3ea", "#fbfdf8", "#3f7d2b"], sunset: ["Sunset", "#1a0d14", "#2a1420", "#ff7a45"],
  ocean: ["Ocean", "#04161f", "#0b2430", "#22c3d6"], terminal: ["Hacker", "#050805", "#0b120b", "#39ff14"],
  festival: ["Festival", "#fff8ec", "#ffffff", "#e0218a"], mono: ["Minimal", "#ffffff", "#ffffff", "#111111"],
};

/* ---------- login */
async function boot() {
  const params = new URLSearchParams(location.search);
  S.display = params.has("display");
  S.cycle = parseInt(params.get("cycle") || "0", 10) || 0;
  let me;
  try { me = await api("/api/me"); } catch (e) { return offlineScreen(); }
  S.me = me; S.role = me.role;
  applyTheme(me.event.theme, me.event);
  if (me.role === "none") return showLogin();
  start();
}
function offlineScreen() {
  document.body.replaceChildren(h("div", { class: "login" }, h("div", { class: "modal" },
    h("h2", {}, "Cannot reach the event"), h("p", { class: "muted" }, "Check the Wi-Fi or the link, then try again."),
    btn("Try again", () => location.reload(), "primary"))));
}
function showLogin() {
  clearInterval(polling);
  const ev = S.me?.event || { name: "Evo System" };
  const pin = inp("", { class: "inp pin", type: "password", inputmode: "numeric", autocomplete: "current-password", placeholder: "PIN", maxlength: 12, "aria-label": "PIN" });
  const name = inp(localStorage.getItem("evo-name") || "", { placeholder: "Your name (shown in the history)", maxlength: 40, "aria-label": "Your name" });
  const err = h("p", { class: "small", style: { color: "var(--bad)", minHeight: "1.2em" } });
  const go = async e => {
    e?.preventDefault(); err.textContent = "";
    const j = await api("/api/login", { pin: pin.value.trim(), name: name.value.trim() });
    if (!j.ok) { err.textContent = j.error; pin.select(); return; }
    localStorage.setItem("evo-name", name.value.trim());
    S.role = j.role; start();
  };
  document.body.replaceChildren(h("div", { class: "login" }, h("form", { class: "modal", onsubmit: go },
    logoEl(ev), h("h2", { style: { margin: "0 0 4px" } }, ev.name), h("p", { class: "muted", style: { marginTop: 0 } }, ev.tagline || "Enter the PIN from the organiser"),
    field("PIN", pin), field("Name", name), err, h("button", { class: "btn primary", type: "submit", style: { width: "100%", justifyContent: "center" } }, "Enter"),
    h("p", { class: "small muted" }, "Evo System · open-source event organiser"))));
  pin.focus();
}
function logoEl(ev) {
  const initials = (ev.name || "E").split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join("");
  return h("div", { class: "logo" }, ev.logo ? h("img", { src: ev.logo, alt: "" }) : initials);
}

async function start() {
  if (!S.meta) S.meta = await api("/api/templates");
  S.me = await api("/api/me");
  await refresh(true);
  startPolling();
  if (S.cycle && S.display) setInterval(() => {
    const pages = S.doc.pages, i = pages.findIndex(p => p.id === S.page);
    location.hash = pages[(i + 1) % pages.length].id;
  }, S.cycle * 1000);
}
window.addEventListener("hashchange", () => { if (S.doc) { S.page = location.hash.slice(1); render(true); window.scrollTo(0, 0); } });

/* ---------- main render */
const canEdit = () => S.role === "editor" || S.role === "admin";
const isAdmin = () => S.role === "admin";
function currentPage() {
  const pages = S.doc.pages;
  let p = pages.find(x => x.id === (S.page || location.hash.slice(1)));
  if (!p) p = pages[0];
  S.page = p.id; return p;
}
let shell = null;
function render(full) {
  const doc = S.doc; if (!doc) return;
  applyTheme(doc.event.theme, doc.event);
  document.documentElement.classList.toggle("display", S.display);
  document.body.classList.toggle("display", S.display);
  if (!shell || !document.body.contains(shell.root)) { full = true; buildShell(); }
  const page = currentPage();
  renderHeader();
  const grid = shell.grid;
  grid.classList.toggle("editing", S.editing && canEdit());
  shell.main.classList.toggle("editing", S.editing && canEdit());
  if (full || grid.dataset.page !== page.id) { grid.replaceChildren(); S.rendered = {}; grid.dataset.page = page.id; }
  const wanted = page.blocks.filter(b => !b.hidden || (S.editing && canEdit()));
  const ids = new Set(wanted.map(b => b.id));
  for (const el of [...grid.children]) if (el.dataset.id && !ids.has(el.dataset.id)) { el.remove(); delete S.rendered[el.dataset.id]; }
  let prev = null;
  for (const b of wanted) {
    const key = JSON.stringify(b) + (b.source ? sourceKey(b.source) : "") + S.editing + S.role + (S.sortBy[b.id] || "") + (S.filter[b.id] || "");
    let el = grid.querySelector(`[data-id="${b.id}"]`);
    if (!el || S.rendered[b.id] !== key) {
      const act = document.activeElement;
      const inside = el && el.contains(act) && act.matches("input,textarea,select");
      if (inside && !act.dataset.k) {
        el.dataset.stale = "1"; // refresh after they leave the field
      } else {
        // keep the cursor (and anything half-typed) in the same field after the refresh
        const keep = inside ? { k: act.dataset.k, v: act.value, dirty: act.dataset.dirty, s: act.selectionStart, e: act.selectionEnd } : null;
        const fresh = renderBlock(b);
        if (el) { el.replaceWith(fresh); } else { grid.append(fresh); }
        el = fresh; S.rendered[b.id] = key;
        if (keep) {
          const n = fresh.querySelector(`[data-k="${CSS.escape(keep.k)}"]`);
          if (n) {
            if (keep.dirty && n.type !== "checkbox") { n.value = keep.v; n.dataset.dirty = "1"; } // only what they typed, never an old value
            n.focus({ preventScroll: true });
            try { if (keep.s !== null) n.setSelectionRange(keep.s, keep.e); } catch (e) { /* not a text field */ }
          }
        }
      }
    }
    if (prev ? prev.nextSibling !== el : grid.firstChild !== el) (prev ? prev.after(el) : grid.prepend(el));
    prev = el;
  }
  let add = grid.querySelector(".add-box");
  if (!add) add = h("div", { class: "add-box" }, btn("Add a box", () => addBlockDialog(page), "primary", "plus"));
  grid.append(add);
  if (!wanted.length && !(S.editing && canEdit())) {
    grid.prepend(h("div", { class: "empty", style: { gridColumn: "1/-1" }, "data-id": "_empty" },
      canEdit() ? "This page is empty. Click Edit layout to add boxes." : "Nothing here yet."));
  }
  tickTimers();
}
function sourceKey(id) {
  for (const p of S.doc.pages) for (const b of p.blocks) if (b.id === id) return JSON.stringify([b.columns, b.rows]);
  return "";
}
document.addEventListener("input", e => { if (e.target.dataset) e.target.dataset.dirty = "1"; });
document.addEventListener("focusout", e => {
  const box = e.target.closest?.(".box[data-stale]");
  if (box) setTimeout(() => { if (!box.contains(document.activeElement)) { delete box.dataset.stale; S.rendered[box.dataset.id] = ""; render(); } }, 50);
});

function buildShell() {
  const root = h("div", {});
  const header = h("header", { class: "top" });
  const main = h("main", {});
  const grid = h("div", { class: "grid" });
  main.append(grid);
  root.append(header, main);
  if (S.display) root.append(btn("Exit display", () => { location.search = ""; }, "sm exit-display"));
  document.body.replaceChildren(root);
  shell = { root, header, main, grid };
}
function renderHeader() {
  const ev = S.doc.event, page = currentPage();
  const tools = h("div", { class: "tools" },
    h("span", { class: "sync" + (S.online ? (S.pending ? " busy" : "") : " off"), id: "sync", title: "Live sync" }),
    canEdit() ? btn(S.editing ? "Done" : "Edit layout", () => { S.editing = !S.editing; render(true); }, S.editing ? "primary" : "", "edit") : null,
    canEdit() ? btn("Theme", themeDrawer, "", "theme") : null,
    btn("Display", () => { const u = new URL(location.href); u.searchParams.set("display", "1"); location.href = u.toString(); }, "", "screen", "Big-screen display mode"),
    canEdit() ? btn("", menuDrawer, "", "menu", "Menu") : null);
  const tabs = h("nav", { class: "tabs", "aria-label": "Pages" }, S.doc.pages.map(p =>
    h("button", { class: "tab" + (p.id === page.id ? " on" : ""), onclick: () => { location.hash = p.id; }, ondblclick: () => canEdit() && renamePage(p) }, p.name)),
    S.editing && canEdit() ? h("button", { class: "tab add", onclick: addPage }, "+ Page") : null);
  const pageTools = S.editing && canEdit() ? h("div", { class: "row", style: { padding: "6px 0 8px" } },
    h("span", { class: "small muted" }, "Page:"), btn("Rename", () => renamePage(page), "sm"),
    btn("", () => op({ op: "page.move", page: page.id, by: -1 }), "sm icon", "left", "Move page left"),
    btn("", () => op({ op: "page.move", page: page.id, by: 1 }), "sm icon", "right", "Move page right"),
    btn("Delete page", async () => { if (await confirmBox(`Delete the page "${page.name}" and all its boxes? (A backup is kept.)`)) op({ op: "page.delete", page: page.id }); }, "sm danger")) : null;
  const sub = [ev.tagline, ev.date, ev.venue].filter(Boolean).join(" · ");
  shell.header.replaceChildren(h("div", { class: "top-in" },
    h("div", { class: "bar" }, h("div", { class: "brand" }, logoEl(ev), h("div", { class: "title" }, h("h1", {}, ev.name), sub ? h("p", {}, sub) : null)), tools),
    tabs, pageTools));
}
function syncDot() {
  const d = $("#sync"); if (d) d.className = "sync" + (S.online ? (S.pending ? " busy" : "") : " off");
}

/* ---------- blocks */
function findBlock(id) { for (const p of S.doc.pages) for (const b of p.blocks) if (b.id === id) return b; return null; }
function tablesList() { const out = []; for (const p of S.doc.pages) for (const b of p.blocks) if (b.type === "table") out.push([b, p]); return out; }

function renderBlock(b) {
  const box = h("section", { class: `box t-${b.type}` + (b.hidden ? " hidden-box" : "") + (b.type === "announce" ? " s-" + (b.style || "accent") : ""),
    "data-id": b.id, style: { "--w": b.width || 1 }, "aria-label": b.title });
  const edit = h("div", { class: "edit-bar" },
    btn("", () => blockSettings(b), "sm icon", "gear", "Box settings"),
    btn("", () => op({ op: "block.move", block: b.id, by: -1 }), "sm icon", "left", "Move earlier"),
    btn("", () => op({ op: "block.move", block: b.id, by: 1 }), "sm icon", "right", "Move later"),
    sizeSeg(b),
    btn("", () => op({ op: "block.duplicate", block: b.id }), "sm icon", "copy", "Duplicate"),
    btn("", async () => { if (await confirmBox(`Delete the box "${b.title}"?`)) op({ op: "block.delete", block: b.id }); }, "sm icon danger", "trash", "Delete box"));
  box.append(h("div", { class: "box-h" }, h("h2", {}, b.title), edit));
  const body = (RENDER[b.type] || (() => h("p", {}, "Unknown box")))(b);
  box.append(body);
  return box;
}
function sizeSeg(b) {
  return h("div", { class: "seg", role: "group", "aria-label": "Width" }, [1, 2, 3].map(w =>
    h("button", { class: (b.width || 1) === w ? "on" : "", onclick: () => op({ op: "block.update", block: b.id, set: { width: w } }), title: ["Small", "Medium", "Full width"][w - 1], type: "button" }, ["S", "M", "L"][w - 1])));
}
const fmtNum = (v, cur) => {
  if (typeof v !== "number") return v ?? "";
  const s = Math.abs(v) >= 1000 ? v.toLocaleString(undefined, { maximumFractionDigits: 2 }) : String(Math.round(v * 100) / 100);
  return (cur || "") + s;
};

const RENDER = {
  table: renderTable,
  leaderboard(b) {
    const rows = leaderboard(b);
    if (!rows.length) return h("p", { class: "muted" }, b.source ? "No scores yet." : "Choose a table in this box's settings.");
    const max = Math.max(...rows.map(r => Math.abs(r[2]))) || 1;
    return h("ol", { class: "lb" }, rows.map(([rk, nm, sc]) => h("li", { class: "r" + rk },
      h("span", { class: "rk" }, rk), h("span", { class: "nm" }, nm), h("span", { class: "sc" }, fmtNum(sc)),
      h("i", { class: "bar-fill", style: { width: Math.max(4, Math.abs(sc) / max * 100) + "%" } }))));
  },
  stat(b) {
    const v = statValue(b);
    return h("div", { class: "stat" }, h("div", { class: "big" }, v === null ? "–" : (b.prefix || "") + fmtNum(v) + (b.suffix ? " " + b.suffix : "")),
      h("div", { class: "small muted" }, statLabel(b)));
  },
  counter(b) {
    const step = b.step || 1;
    const wrap = h("div", {},
      h("div", { class: "counter" },
        canEdit() ? btn("−", () => op({ op: "counter", block: b.id, by: -step }), "", null, "Minus " + step) : null,
        h("div", { style: { textAlign: "center", flex: 1 } }, h("div", { class: "big" }, fmtNum(b.value)), b.label ? h("div", { class: "muted small" }, b.label) : null),
        canEdit() ? btn("+", () => op({ op: "counter", block: b.id, by: step }), "primary", null, "Plus " + step) : null));
    if (b.goal) wrap.append(h("div", { class: "goal", title: `Goal ${b.goal}` }, h("i", { style: { width: Math.min(100, Math.max(0, b.value / b.goal * 100)) + "%" } })),
      h("div", { class: "small muted", style: { marginTop: "4px" } }, `${Math.round(b.value / b.goal * 100)}% of ${fmtNum(b.goal)}`));
    if (canEdit()) wrap.append(h("div", { class: "row", style: { marginTop: "10px" } }, btn("Set…", () => {
      const i = inp(b.value, { type: "number", step: "any" });
      modal("Set " + b.title, field("Value", i), [{ label: "Save", cls: "primary", run: () => op({ op: "counter", block: b.id, set: i.value }) }]);
    }, "sm ghost")));
    return wrap;
  },
  timer(b) {
    const el = h("div", { class: "timer" }, h("div", { class: "big", "data-timer": b.id }, "--:--"),
      h("div", { class: "small muted", style: { margin: "4px 0 10px" } }, b.mode === "stopwatch" ? "Stopwatch" : b.mode === "until" ? "Counting down to a time" : "Countdown"),
      canEdit() && b.mode !== "until" ? h("div", { class: "row" },
        b.running ? btn("Pause", () => op({ op: "timer", block: b.id, action: "pause" }), "", "pause") : btn("Start", () => op({ op: "timer", block: b.id, action: "start" }), "primary", "play"),
        btn("Reset", () => op({ op: "timer", block: b.id, action: "reset" }), "", "reset")) : null);
    return el;
  },
  checklist(b) {
    const done = b.items.filter(i => i.done).length;
    const list = h("ul", { class: "check" }, b.items.map(it => h("li", { class: it.done ? "done" : "" },
      h("input", { type: "checkbox", checked: it.done, disabled: !canEdit(), "aria-label": it.text, onchange: e => op({ op: "item.update", block: b.id, item: it.id, done: e.target.checked }) }),
      h("span", { class: "grow", ondblclick: () => canEdit() && editText("Edit task", it.text, v => op({ op: "item.update", block: b.id, item: it.id, text: v })) }, it.text),
      S.editing && canEdit() ? btn("", () => op({ op: "item.delete", block: b.id, item: it.id }), "sm icon ghost danger", "x", "Remove") : null)));
    const add = canEdit() ? h("form", { class: "row", style: { marginTop: "8px" }, onsubmit: e => { e.preventDefault(); const v = e.target.t.value.trim(); if (v) { op({ op: "item.add", block: b.id, text: v }); e.target.reset(); } } },
      h("input", { class: "inp grow", name: "t", "data-k": "add", placeholder: "Add a task", maxlength: 200, "aria-label": "New task" }), h("button", { class: "btn", type: "submit" }, "Add")) : null;
    return h("div", {}, b.items.length ? h("div", { class: "small muted", style: { marginBottom: "6px" } }, `${done} of ${b.items.length} done`) : null, list, add);
  },
  notes(b) {
    const wrap = h("div", {}, h("div", { class: "notes" }, b.text || (canEdit() ? "Empty. Click Edit." : "")));
    if (canEdit()) wrap.append(h("div", { class: "row", style: { marginTop: "8px" } }, btn("Edit", () => editText("Edit " + b.title, b.text, v => op({ op: "block.update", block: b.id, set: { text: v } }), true), "sm ghost", "edit")));
    return wrap;
  },
  announce(b) {
    const el = h("div", { class: "announce" }, b.text);
    if (canEdit()) el.addEventListener("dblclick", () => editText("Change announcement", b.text, v => op({ op: "block.update", block: b.id, set: { text: v } })));
    return h("div", {}, el, canEdit() && !S.display ? h("div", { class: "row", style: { marginTop: "8px" } }, btn("Change message", () => editText("Change announcement", b.text, v => op({ op: "block.update", block: b.id, set: { text: v } })), "sm ghost")) : null);
  },
  link(b) {
    return h("div", {}, h("div", { class: "links" }, b.items.map(it => h("span", { class: "row" },
      h("a", { class: "btn", href: it.url, target: "_blank", rel: "noopener noreferrer" }, icon("link"), it.label),
      S.editing && canEdit() ? btn("", () => op({ op: "item.delete", block: b.id, item: it.id }), "sm icon ghost danger", "x", "Remove") : null))),
      canEdit() ? h("div", { style: { marginTop: "8px" } }, btn("Add link", () => {
        const l = inp("", { placeholder: "Registration form", maxlength: 60 }), u = inp("", { placeholder: "https://…", maxlength: 500 });
        modal("Add link", h("div", {}, field("Button text", l), field("Address", u)), [{ label: "Add", cls: "primary", run: () => op({ op: "item.add", block: b.id, label: l.value, url: u.value }) }]);
      }, "sm ghost", "plus")) : null);
  },
};
function editText(title, value, save, multi) {
  const i = multi ? h("textarea", { class: "inp", maxlength: 4000 }, value || "") : inp(value, { maxlength: 300 });
  modal(title, i, [{ label: "Cancel" }, { label: "Save", cls: "primary", run: () => save(i.value) }]);
}

/* ---- leaderboard / stat maths (same rules as the server's Excel export) */
function cellVal(t, r, c) {
  if (c.type === "total") return Math.round((c.sources || []).reduce((s, id) => s + (typeof r.cells[id] === "number" ? r.cells[id] : 0), 0) * 1e6) / 1e6;
  return r.cells[c.id];
}
function leaderboard(b) {
  const t = findBlock(b.source); if (!t) return [];
  const nc = t.columns.find(c => c.id === b.nameCol), sc = t.columns.find(c => c.id === b.scoreCol);
  if (!nc || !sc) return [];
  const rows = t.rows.map(r => [cellVal(t, r, nc), cellVal(t, r, sc)]).filter(([n, s]) => n !== undefined && n !== null && n !== "" && typeof s === "number");
  rows.sort((a, z) => b.order === "asc" ? a[1] - z[1] : z[1] - a[1]);
  let rank = 0, prev = null;
  return rows.slice(0, b.top || 10).map(([n, s], i) => { if (s !== prev) { rank = i + 1; prev = s; } return [rank, String(n), s]; });
}
function statValue(b) {
  const t = findBlock(b.source); if (!t) return null;
  if (b.agg === "count") return t.rows.length;
  const c = t.columns.find(x => x.id === b.col); if (!c) return null;
  const vals = t.rows.map(r => cellVal(t, r, c));
  if (b.agg === "checked") return vals.filter(v => v === true).length;
  const nums = vals.filter(v => typeof v === "number");
  if (!nums.length) return b.agg === "sum" ? 0 : null;
  const sum = nums.reduce((a, z) => a + z, 0);
  return Math.round({ sum, avg: sum / nums.length, min: Math.min(...nums), max: Math.max(...nums) }[b.agg] * 100) / 100;
}
function statLabel(b) {
  const t = findBlock(b.source); if (!t) return "Choose a table in settings";
  const c = t.columns.find(x => x.id === b.col);
  return { count: `rows in ${t.title}`, checked: `ticked in ${c?.name || "?"}`, sum: `total ${c?.name || ""}`, avg: `average ${c?.name || ""}`, min: `lowest ${c?.name || ""}`, max: `highest ${c?.name || ""}` }[b.agg] || "";
}

/* ---- timers tick locally between syncs, using the server's clock */
function timerRemaining(b) {
  const now = Date.now() + S.skew;
  if (b.mode === "until") return b.target ? Math.max(0, b.target - now) : null;
  const elapsed = b.elapsed + (b.running && b.startedAt ? now - b.startedAt : 0);
  return b.mode === "stopwatch" ? elapsed : Math.max(0, b.duration * 1000 - elapsed);
}
function fmtTime(ms) {
  if (ms === null) return "--:--";
  const s = Math.floor(ms / 1000), hh = Math.floor(s / 3600), mm = Math.floor(s % 3600 / 60), ss = s % 60;
  const p = n => String(n).padStart(2, "0");
  return hh ? `${hh}:${p(mm)}:${p(ss)}` : `${p(mm)}:${p(ss)}`;
}
function tickTimers() {
  document.querySelectorAll("[data-timer]").forEach(el => {
    const b = findBlock(el.dataset.timer); if (!b) return;
    const ms = timerRemaining(b);
    el.textContent = fmtTime(ms);
    const counting = b.mode !== "stopwatch";
    el.classList.toggle("done", counting && ms === 0 && (b.running || b.mode === "until"));
    el.classList.toggle("warn", counting && ms > 0 && ms < 60000);
  });
}
setInterval(tickTimers, 250);

/* ---------- tables */
function renderTable(b) {
  const edit = canEdit();
  const q = (S.filter[b.id] || "").toLowerCase();
  const [sortCol, sortDir] = (S.sortBy[b.id] || "").split(":");
  let rows = b.rows.slice();
  if (q) rows = rows.filter(r => b.columns.some(c => String(cellVal(b, r, c) ?? "").toLowerCase().includes(q)));
  if (sortCol) {
    const c = b.columns.find(x => x.id === sortCol);
    if (c) rows.sort((a, z) => {
      const x = cellVal(b, a, c), y = cellVal(b, z, c);
      if (x === y) return 0; if (x === undefined || x === null || x === "") return 1; if (y === undefined || y === null || y === "") return -1;
      const r = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
      return sortDir === "d" ? -r : r;
    });
  }
  const search = h("input", { class: "inp", type: "search", "data-k": "search", placeholder: "Search", value: S.filter[b.id] || "", "aria-label": "Search " + b.title,
    oninput: e => { S.filter[b.id] = e.target.value; clearTimeout(e.target._t); e.target._t = setTimeout(render, 250); } });
  const tools = h("div", { class: "tbl-tools" }, search,
    h("span", { class: "small muted grow" }, `${rows.length}${rows.length !== b.rows.length ? " of " + b.rows.length : ""} row${b.rows.length === 1 ? "" : "s"}`),
    edit ? btn("Column", () => columnDialog(b), "sm", "plus") : null,
    edit ? btn("Paste rows", () => pasteDialog(b), "sm") : null,
    btn("CSV", () => downloadCsv(b), "sm ghost", "down", "Download this table as CSV"));
  const head = h("tr", {}, b.columns.map(c => h("th", { scope: "col" }, h("button", {
    type: "button", title: edit ? "Click: sort. Edit layout: change column" : "Sort",
    onclick: () => { if (S.editing && edit) return columnDialog(b, c); const cur = S.sortBy[b.id]; S.sortBy[b.id] = cur === c.id + ":a" ? c.id + ":d" : cur === c.id + ":d" ? "" : c.id + ":a"; render(); },
  }, c.name, sortCol === c.id ? (sortDir === "d" ? " ↓" : " ↑") : "", S.editing && edit ? icon("gear") : null))), edit ? h("th", {}, "") : null);
  const body = h("tbody", {}, rows.map(r => h("tr", { "data-row": r.id }, b.columns.map(c => cellTd(b, r, c, edit)),
    edit ? h("td", { class: "act" },
      S.editing ? btn("", () => op({ op: "row.move", block: b.id, row: r.id, by: -1 }), "sm icon ghost", "up", "Move up") : null,
      h("button", { class: "rowbtn", type: "button", title: "Delete row", "aria-label": "Delete row", onclick: async () => {
        const label = cellVal(b, r, b.columns[0]); if (await confirmBox(`Delete the row "${label ?? "(blank)"}"?`)) op({ op: "row.delete", block: b.id, row: r.id });
      } }, icon("trash"))) : null)));
  const wrap = h("div", { class: "tbl-wrap" }, h("table", { class: "tbl" }, h("thead", {}, head), body));
  const foot = edit ? h("div", { class: "tbl-foot" }, btn("Add row", async () => {
    const j = await op({ op: "row.add", block: b.id, cells: {} });
    if (j?.id) setTimeout(() => document.querySelector(`[data-row="${j.id}"] .cell`)?.focus(), 60);
  }, "primary sm", "plus"),
    S.editing && b.rows.length ? btn("Clear all rows", async () => { if (await confirmBox(`Remove all ${b.rows.length} rows from "${b.title}"? A backup is kept.`, "Clear")) op({ op: "rows.clear", block: b.id }); }, "sm danger ghost") : null) : null;
  return h("div", {}, tools, wrap, foot);
}
function cellTd(b, r, c, edit) {
  const v = cellVal(b, r, c);
  const save = val => op({ op: "cell", block: b.id, row: r.id, col: c.id, value: val });
  const label = `${c.name}`;
  if (c.type === "total") return h("td", { class: "total" }, fmtNum(v));
  if (c.type === "check") return h("td", { class: "ck" }, h("input", { type: "checkbox", checked: v === true, disabled: !edit, "aria-label": label, onchange: e => save(e.target.checked) }));
  if (c.type === "rating") return h("td", {}, h("div", { class: "stars", role: "group", "aria-label": label }, [1, 2, 3, 4, 5].map(n =>
    h("button", { type: "button", class: (v || 0) >= n ? "on" : "", disabled: !edit, "aria-label": n + " stars", onclick: () => save(v === n ? "" : n) }, "★"))));
  if (!edit) {
    if (c.type === "link" && v) return h("td", {}, h("a", { class: "cell", href: v, target: "_blank", rel: "noopener noreferrer", style: { display: "block" } }, "Open"));
    if (c.type === "choice" && v) return h("td", {}, h("div", { class: "cell" }, h("span", { class: "pill" }, v)));
    return h("td", { class: c.type === "number" ? "num" : "" }, h("div", { class: "cell" }, c.type === "number" ? fmtNum(v) : (v ?? "")));
  }
  if (c.type === "choice") {
    const s = sel(v ?? "", [["", "—"], ...(c.options || []).map(o => [o, o])], { class: "cell", "data-k": r.id + c.id, "aria-label": label, onchange: e => save(e.target.value) });
    return h("td", {}, s);
  }
  const type = { number: "text", date: "date", time: "time", link: "url" }[c.type] || "text";
  const input = h("input", { class: "cell", type, value: v ?? "", "data-k": r.id + c.id, "aria-label": label, inputmode: c.type === "number" ? "decimal" : null,
    maxlength: c.type === "text" ? 1000 : null });
  const commit = () => { const nv = input.value.trim(); const old = v ?? ""; if (String(nv) !== String(old)) save(nv); };
  input.addEventListener("change", commit);
  input.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); input.blur(); const tr = input.closest("tr").nextElementSibling; const idx = [...input.closest("tr").children].indexOf(input.closest("td")); tr?.children[idx]?.querySelector(".cell")?.focus(); }
    if (e.key === "Escape") { input.value = v ?? ""; input.blur(); }
  });
  return h("td", { class: c.type === "number" ? "num" : "" }, input);
}
function downloadCsv(b) {
  const esc = s => { s = s === true ? "Yes" : s === false ? "No" : String(s ?? ""); if (/^[=+\-@]/.test(s)) s = "'" + s; return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const lines = [b.columns.map(c => esc(c.name)).join(",")].concat(b.rows.map(r => b.columns.map(c => esc(cellVal(b, r, c))).join(",")));
  const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv" });
  const a = h("a", { href: URL.createObjectURL(blob), download: (b.title || "table").replace(/[^\w -]/g, "") + ".csv" });
  document.body.append(a); a.click(); a.remove();
}
function pasteDialog(b) {
  const ta = h("textarea", { class: "inp", placeholder: "Paste rows from Excel or Google Sheets (one row per line), or comma-separated text.\nColumns are filled in this order: " + b.columns.filter(c => c.type !== "total").map(c => c.name).join(", ") });
  const hasHeader = h("input", { type: "checkbox" });
  modal("Paste rows into " + b.title, h("div", {}, ta, h("label", { class: "row", style: { marginTop: "10px" } }, hasHeader, "The first line is a header (match columns by name)")), [
    { label: "Cancel" },
    { label: "Add rows", cls: "primary", run: async () => {
      const lines = ta.value.replace(/\r/g, "").split("\n").filter(l => l.trim());
      if (!lines.length) return;
      const split = l => l.includes("\t") ? l.split("\t") : parseCsvLine(l);
      const editable = b.columns.filter(c => c.type !== "total");
      let keys = editable.map(c => c.id);
      if (hasHeader.checked) { keys = split(lines.shift()).map(s => s.trim()); }
      const rows = lines.map(l => { const vals = split(l); const o = {}; keys.forEach((k, i) => { if (vals[i] !== undefined && vals[i].trim() !== "") o[k] = vals[i].trim(); }); return o; });
      for (let i = 0; i < rows.length; i += 500) await op({ op: "row.add", block: b.id, rows: rows.slice(i, i + 500) });
      toast(`Added ${rows.length} rows`);
    } }], true);
}
function parseCsvLine(l) {
  const out = []; let cur = "", q = false;
  for (let i = 0; i < l.length; i++) {
    const ch = l[i];
    if (q) { if (ch === '"' && l[i + 1] === '"') { cur += '"'; i++; } else if (ch === '"') q = false; else cur += ch; }
    else if (ch === '"') q = true; else if (ch === ",") { out.push(cur); cur = ""; } else cur += ch;
  }
  out.push(cur); return out;
}

const COL_LABEL = { text: "Text", number: "Number", choice: "Choice (drop-down)", check: "Tick box", date: "Date", time: "Time", rating: "Rating (stars)", link: "Link", total: "Total (adds number columns)" };
function columnDialog(b, c) {
  const isNew = !c;
  const name = inp(c?.name || "", { maxlength: 60, placeholder: "e.g. Round 4, Phone, Paid" });
  const type = sel(c?.type || "text", (S.meta.columns || Object.keys(COL_LABEL)).map(t => [t, COL_LABEL[t] || t]));
  const opts = h("textarea", { class: "inp", style: { minHeight: "80px" }, placeholder: "One option per line" }, (c?.options || []).join("\n"));
  const nums = b.columns.filter(x => x.type === "number");
  const srcs = h("div", { class: "row" }, nums.map(n => h("label", { class: "row" }, h("input", { type: "checkbox", value: n.id, checked: c ? (c.sources || []).includes(n.id) : true }), n.name)));
  const optField = field("Options", opts), srcField = field("Add up these columns", nums.length ? srcs : h("p", { class: "muted small" }, "Add some Number columns first."));
  const sync = () => { optField.classList.toggle("hidden", type.value !== "choice"); srcField.classList.toggle("hidden", type.value !== "total"); };
  type.addEventListener("change", sync); sync();
  const body = h("div", {}, field("Column name", name), field("Type", type), optField, srcField,
    !isNew ? h("div", { class: "row" },
      btn("Move left", () => op({ op: "col.move", block: b.id, col: c.id, by: -1 }), "sm", "left"),
      btn("Move right", () => op({ op: "col.move", block: b.id, col: c.id, by: 1 }), "sm", "right")) : null,
    !isNew && c.type !== type.value ? null : null,
    h("p", { class: "small muted" }, "Changing a column's type converts what can be converted; values that do not fit are cleared (a backup is kept)."));
  const actions = [];
  if (!isNew) actions.push({ label: "Delete column", cls: "danger", run: async () => { if (await confirmBox(`Delete the column "${c.name}" and its values?`)) op({ op: "col.delete", block: b.id, col: c.id }); else return true; } });
  actions.push({ label: "Cancel" });
  actions.push({ label: isNew ? "Add column" : "Save", cls: "primary", run: async () => {
    const options = opts.value.split("\n").map(s => s.trim()).filter(Boolean);
    const sources = [...srcs.querySelectorAll("input:checked")].map(i => i.value);
    if (isNew) {
      const j = await op({ op: "col.add", block: b.id, name: name.value || "Column", type: type.value, options });
      if (j?.id && type.value === "total") await op({ op: "col.update", block: b.id, col: j.id, sources });
    } else {
      const o = { op: "col.update", block: b.id, col: c.id, name: name.value };
      if (type.value !== c.type) o.type = type.value;
      if (type.value === "choice") o.options = options;
      await op(o);
      if (type.value === "total") await op({ op: "col.update", block: b.id, col: c.id, sources });
    }
  } });
  modal(isNew ? "Add a column to " + b.title : "Column: " + c.name, body, actions);
}

/* ---------- box dialogs */
function addBlockDialog(page) {
  const types = S.meta.blocks;
  const cards = h("div", { class: "cards" }, Object.entries(types).map(([t, about]) => {
    const [name, desc] = about.split(": ");
    return h("button", { class: "card", type: "button", onclick: async () => {
      document.querySelector(".scrim")?.remove();
      const j = await op({ op: "block.add", page: page.id, type: t, title: name });
      if (j?.id && t !== "table") { const b = findBlock(j.id); if (b && ["leaderboard", "stat", "timer", "counter"].includes(t)) blockSettings(b); }
    } }, h("b", {}, name), h("small", {}, desc));
  }));
  modal("Add a box to " + page.name, cards, [], true);
}
function blockSettings(b) {
  const title = inp(b.title, { maxlength: 80 });
  const fields = [field("Title", title)];
  const set = {};
  const hidden = h("input", { type: "checkbox", checked: !!b.hidden });
  const tables = tablesList();
  let source, nameCol, scoreCol, col;
  const colOpts = (tid, filter) => { const t = findBlock(tid); return t ? t.columns.filter(filter).map(c => [c.id, c.name]) : []; };
  if (b.type === "leaderboard" || b.type === "stat") {
    source = sel(b.source, [["", "— choose a table —"], ...tables.map(([t, p]) => [t.id, `${t.title} (${p.name})`])]);
    fields.push(field("Table", source));
    if (b.type === "leaderboard") {
      nameCol = sel(b.nameCol, colOpts(b.source, () => true));
      scoreCol = sel(b.scoreCol, colOpts(b.source, c => c.type === "number" || c.type === "total"));
      const order = sel(b.order, [["desc", "Highest first"], ["asc", "Lowest first (e.g. fastest time)"]]);
      const top = inp(b.top, { type: "number", min: 1, max: 100 });
      fields.push(field("Name column", nameCol), field("Score column", scoreCol), field("Order", order), field("How many to show", top));
      Object.assign(set, { order: () => order.value, top: () => top.value });
    } else {
      const agg = sel(b.agg, [["count", "Number of rows"], ["checked", "Number ticked (tick-box column)"], ["sum", "Total"], ["avg", "Average"], ["min", "Lowest"], ["max", "Highest"]]);
      col = sel(b.col, colOpts(b.source, c => c.type !== "text"));
      const prefix = inp(b.prefix, { maxlength: 8, placeholder: "e.g. ₹ or $" }), suffix = inp(b.suffix, { maxlength: 12, placeholder: "e.g. people" });
      fields.push(field("Show", agg), field("Column", col), h("div", { class: "colours" }, field("Before the number", prefix), field("After the number", suffix)));
      Object.assign(set, { agg: () => agg.value, prefix: () => prefix.value, suffix: () => suffix.value });
    }
    source.addEventListener("change", () => {
      const fill = (s, list) => { if (!s) return; s.replaceChildren(...list.map(([v, l]) => h("option", { value: v }, l))); };
      fill(nameCol, colOpts(source.value, () => true));
      fill(scoreCol, colOpts(source.value, c => c.type === "number" || c.type === "total"));
      fill(col, colOpts(source.value, c => c.type !== "text"));
      if (scoreCol && scoreCol.options.length) scoreCol.selectedIndex = scoreCol.options.length - 1;
    });
  }
  if (b.type === "counter") {
    const label = inp(b.label, { maxlength: 40, placeholder: "e.g. people inside" }), step = inp(b.step, { type: "number", step: "any", min: 0 }), goal = inp(b.goal ?? "", { type: "number", step: "any", placeholder: "optional" });
    fields.push(field("Label", label), h("div", { class: "colours" }, field("Step for + and −", step), field("Goal", goal)));
    Object.assign(set, { label: () => label.value, step: () => step.value, goal: () => goal.value || null });
  }
  if (b.type === "timer") {
    const mode = sel(b.mode, [["countdown", "Countdown (minutes)"], ["stopwatch", "Stopwatch"], ["until", "Count down to a date and time"]]);
    const mins = inp(Math.round(b.duration / 6) / 10, { type: "number", step: "any", min: 0.1 });
    const pad = n => String(n).padStart(2, "0");
    const d = b.target ? new Date(b.target) : null;
    const target = inp(d ? `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}` : "", { type: "datetime-local" });
    const mf = field("Minutes", mins), tf = field("Ends at", target);
    const sync = () => { mf.classList.toggle("hidden", mode.value !== "countdown"); tf.classList.toggle("hidden", mode.value !== "until"); };
    mode.addEventListener("change", sync); sync();
    fields.push(field("Kind", mode), mf, tf);
    Object.assign(set, { mode: () => mode.value, duration: () => Math.max(1, Math.round(parseFloat(mins.value || "1") * 60)), target: () => target.value ? new Date(target.value).getTime() : null });
  }
  if (b.type === "announce") {
    const text = h("textarea", { class: "inp", maxlength: 300, style: { minHeight: "80px" } }, b.text);
    const style = sel(b.style, [["accent", "Bold colour"], ["info", "Info"], ["warning", "Warning"], ["success", "Good news"], ["plain", "Plain"]]);
    fields.push(field("Message", text), field("Style", style));
    Object.assign(set, { text: () => text.value, style: () => style.value });
  }
  if (b.type === "notes") {
    const text = h("textarea", { class: "inp", maxlength: 4000 }, b.text);
    fields.push(field("Text", text)); set.text = () => text.value;
  }
  const pages = S.doc.pages.filter(p => !p.blocks.includes(b));
  const move = pages.length ? sel("", [["", "— stay on this page —"], ...pages.map(p => [p.id, p.name])]) : null;
  if (move) fields.push(field("Move to page", move));
  fields.push(h("label", { class: "row" }, hidden, "Hide this box (only visible while editing the layout)"));
  modal("Box settings", h("div", {}, fields), [{ label: "Cancel" }, { label: "Save", cls: "primary", run: async () => {
    const patch = { title: title.value, hidden: hidden.checked };
    for (const [k, f] of Object.entries(set)) patch[k] = f();
    if (source) {
      if (source.value !== b.source) { await op({ op: "block.update", block: b.id, set: { source: source.value } }); }
      if (nameCol) { patch.nameCol = nameCol.value; patch.scoreCol = scoreCol.value; }
      if (col) patch.col = col.value;
    }
    if (b.type === "timer" && patch.mode === b.mode) { if (patch.duration === b.duration) delete patch.duration; delete patch.mode; }
    await op({ op: "block.update", block: b.id, set: patch });
    if (move?.value) await op({ op: "block.move", block: b.id, toPage: move.value });
  } }]);
}

/* ---------- pages */
function addPage() {
  const n = inp("", { maxlength: 40, placeholder: "e.g. Judges, Budget, Volunteers" });
  modal("New page", field("Page name", n), [{ label: "Cancel" }, { label: "Add page", cls: "primary", run: async () => {
    const j = await op({ op: "page.add", name: n.value }); if (j?.id) location.hash = j.id;
  } }]);
}
function renamePage(p) { editText("Rename page", p.name, v => op({ op: "page.rename", page: p.id, name: v })); }

/* ---------- theme drawer: changes show instantly for everyone */
let themeTimer = null;
function themeOp(o) {
  Object.assign(S.doc.event.theme, o); if (o.preset) Object.assign(S.doc.event.theme, { accent: "", bg: "", surface: "", text: "" });
  applyTheme(S.doc.event.theme);
  clearTimeout(themeTimer); const pend = { ...(themeOp.pend || {}), ...o }; themeOp.pend = pend;
  themeTimer = setTimeout(() => { themeOp.pend = null; op({ op: "theme", ...pend }).then(() => themeDrawer(true)); }, 350);
}
function themeDrawer(refreshOnly) {
  if (refreshOnly === true && !document.querySelector(".drawer[data-theme]")) return;
  const th = S.doc.event.theme;
  const cs = getComputedStyle(document.documentElement);
  const swatches = h("div", { class: "swatches" }, (S.meta.presets || Object.keys(PRESET_INFO)).map(p => {
    const [label, bg, sf, ac] = PRESET_INFO[p] || [p, "#000", "#111", "#888"];
    return h("button", { class: "swatch" + (th.preset === p ? " on" : ""), type: "button", onclick: () => themeOp({ preset: p }), "aria-label": label },
      h("div", { class: "sw", style: { background: bg } }, h("i", { style: { background: sf, border: "1px solid #8884" } }), h("i", { style: { background: ac } })), h("span", {}, label));
  }));
  const colour = (k, label) => h("label", {}, h("input", { type: "color", value: th[k] || cs.getPropertyValue("--" + k).trim() || "#888888", oninput: e => themeOp({ [k]: e.target.value }) }), label);
  const seg = (k, opts) => h("div", { class: "seg" }, opts.map(([v, l]) => h("button", { type: "button", class: th[k] === v ? "on" : "", onclick: () => themeOp({ [k]: v }) }, l)));
  const body = h("div", {},
    h("h4", {}, "Theme presets"), swatches,
    h("h4", {}, "Your colours"), h("div", { class: "colours" }, colour("accent", "Accent"), colour("bg", "Background"), colour("surface", "Boxes"), colour("text", "Text")),
    h("div", { style: { marginTop: "8px" } }, btn("Reset colours to preset", () => themeOp({ accent: "", bg: "", surface: "", text: "" }), "sm ghost")),
    h("h4", {}, "Light or dark"), seg("mode", [["auto", "As preset"], ["light", "Light"], ["dark", "Dark"]]),
    h("h4", {}, "Font"), seg("font", [["system", "Clean"], ["rounded", "Rounded"], ["serif", "Classic"], ["condensed", "Condensed"], ["display", "Poster"], ["mono", "Code"]]),
    h("h4", {}, "Background"), seg("pattern", [["none", "Plain"], ["glow", "Glow"], ["dots", "Dots"], ["grid", "Grid"], ["stripes", "Stripes"], ["waves", "Waves"]]),
    h("h4", {}, "Spacing"), seg("density", [["compact", "Compact"], ["comfy", "Comfortable"], ["roomy", "Roomy"]]),
    h("h4", {}, "Corners"), h("input", { type: "range", min: 0, max: 28, value: th.radius ?? 14, style: { width: "100%" }, oninput: e => themeOp({ radius: +e.target.value }), "aria-label": "Corner roundness" }),
    h("h4", {}, "Motion"), seg("animate", [[true, "Animated"], [false, "Still"]]),
    h("p", { class: "small muted" }, "Everyone sees theme changes within two seconds. Set the logo and event name in Menu → Event details."));
  const d = drawer("Theme", body); d.dataset.theme = "1";
}

/* ---------- menu */
function menuDrawer() {
  const ev = S.doc.event;
  const item = (label, desc, fn, ic) => h("button", { class: "card", type: "button", style: { width: "100%", marginBottom: "8px" }, onclick: fn }, h("b", { class: "row" }, ic ? icon(ic) : null, label), desc ? h("small", {}, desc) : null);
  const body = h("div", {},
    item("Event details", "Name, tagline, date, venue, logo", eventDialog, "edit"),
    h("h4", {}, "Download"),
    S.me.excel ? item("Excel workbook", "Every table as a sheet, plus a summary and the history", () => location.href = "/api/export.xlsx", "down") : null,
    item("All tables as CSV (zip)", "Opens in any spreadsheet app", () => location.href = "/api/export.csv.zip", "down"),
    item("Event file (.json)", "A full copy you can import on another computer", () => location.href = "/api/export.json", "down"),
    item("Print / save as PDF", "Prints the current page", () => { document.querySelector(".drawer")?.remove(); setTimeout(print, 100); }, "screen"),
    h("h4", {}, "Activity"),
    item("History", "Who changed what, newest first", historyDrawer, "clock"),
    isAdmin() ? h("div", {}, h("h4", {}, "Organiser"),
      item("Start from a template", "Competition, fest, hackathon, sports, quiz…", templateDialog, "copy"),
      item("Import an event file", "Replace this event with a .json export", importDialog, "up"),
      item("Devices and PINs", "See who is connected, sign devices out, change PINs", devicesDialog, "gear"),
      item(ev.publicView ? "Public view is ON" : "Public view is off", ev.publicView ? "Anyone with the link can watch (read only). Click to turn off." : "Let anyone with the link watch without a PIN (read only)", () => op({ op: "event.public", value: !ev.publicView }).then(menuDrawer), "eye"),
      item("Archive a copy", "Saves a snapshot into data/archive on the server", async () => { const j = await api("/api/archive", {}); toast(j.ok ? "Saved " + j.file : j.error, !j.ok); }, "down")) : null,
    h("h4", {}, "This device"),
    item("Install as an app", "Add Evo System to your home screen", installHelp, "screen"),
    S.me.local ? null : item("Sign out", null, async () => { await api("/api/logout", {}); location.reload(); }, "x"),
    h("p", { class: "small muted" }, `Signed in as ${S.role === "admin" ? "organiser" : S.role}. Evo System ${S.me.app}. Open source under the MIT licence.`));
  drawer("Menu", body);
}
function eventDialog() {
  const ev = S.doc.event;
  const f = {};
  const mk = (k, label, attrs = {}) => (f[k] = inp(ev[k], { maxlength: { name: 80, tagline: 160, date: 40, venue: 120, organiser: 80, currency: 6 }[k], ...attrs }), field(label, f[k]));
  let logo = ev.logo;
  const preview = h("div", { class: "row" }, logoEl(ev));
  const file = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp,image/gif", onchange: async e => {
    const fl = e.target.files[0]; if (!fl) return;
    logo = await shrinkImage(fl);
    if (!logo) { toast("Could not read that picture.", true); return; }
    preview.replaceChildren(logoEl({ ...ev, logo }));
  } });
  const body = h("div", {}, mk("name", "Event name"), mk("tagline", "Tagline"), h("div", { class: "colours" }, mk("date", "Date(s)", { placeholder: "12–14 March" }), mk("venue", "Venue")),
    mk("organiser", "Organised by"),
    field("Logo", h("div", { class: "row" }, preview, file, btn("Remove", () => { logo = ""; preview.replaceChildren(logoEl({ ...ev, logo: "" })); }, "sm ghost"))));
  modal("Event details", body, [{ label: "Cancel" }, { label: "Save", cls: "primary", run: () => {
    const o = { op: "event.update", logo }; for (const k in f) o[k] = f[k].value; return op(o);
  } }]);
}
function shrinkImage(file) {
  return new Promise(res => {
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => {
      const size = 192, c = document.createElement("canvas"); c.width = c.height = size;
      const s = Math.min(img.width, img.height), ctx = c.getContext("2d");
      ctx.drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, 0, 0, size, size);
      URL.revokeObjectURL(url); res(c.toDataURL("image/webp", .85).startsWith("data:image/webp") ? c.toDataURL("image/webp", .85) : c.toDataURL("image/png"));
    };
    img.onerror = () => res(null); img.src = url;
  });
}
function templateDialog() {
  let pick = null;
  const keepDetails = h("input", { type: "checkbox" }), keepTheme = h("input", { type: "checkbox" });
  const cards = h("div", { class: "cards" }, S.meta.templates.map(t => h("button", { class: "card", type: "button", onclick: e => {
    pick = t.id; cards.querySelectorAll(".card").forEach(c => c.classList.remove("on")); e.currentTarget.classList.add("on");
  } }, h("b", {}, t.name), h("small", {}, t.about))));
  modal("Start from a template", h("div", {}, h("p", { class: "muted" }, "This replaces every page and box of the current event. A backup is saved first, and you can download a copy from the menu."),
    cards, h("label", { class: "row", style: { marginTop: "12px" } }, keepDetails, "Keep my event name and tagline"),
    h("label", { class: "row" }, keepTheme, "Keep my current theme")), [
    { label: "Cancel" },
    { label: "Use template", cls: "primary", run: async () => {
      if (!pick) { toast("Pick a template first.", true); return true; }
      if (!await confirmBox("Replace all pages and boxes with the template?", "Replace")) return;
      await op({ op: "doc.template", template: pick, keepDetails: keepDetails.checked, keepTheme: keepTheme.checked });
      document.querySelector(".drawer")?.remove(); location.hash = "";
    } }], true);
}
function importDialog() {
  const file = h("input", { type: "file", accept: ".json,application/json" });
  modal("Import an event file", h("div", {}, h("p", { class: "muted" }, "Choose a .json file exported from Evo System. It replaces the current event (a backup is kept)."), file), [
    { label: "Cancel" },
    { label: "Import", cls: "primary", run: async () => {
      const f = file.files[0]; if (!f) return true;
      if (f.size > 1.9e6) { toast("That file is too large (2 MB limit).", true); return true; }
      let data; try { data = JSON.parse(await f.text()); } catch (e) { toast("That is not a valid event file.", true); return true; }
      const j = await op({ op: "doc.import", doc: data }); if (j) { toast("Imported"); document.querySelector(".drawer")?.remove(); }
    } }]);
}
async function devicesDialog() {
  const j = await api("/api/sessions"); if (!j.ok) return toast(j.error, true);
  const list = h("ul", { class: "hist" }, j.sessions.map(s => h("li", { class: "row" },
    h("div", { class: "grow" }, h("b", {}, s.name || s.dev || "Device"), s.me ? " (this device)" : "", h("time", {}, `${s.role === "admin" ? "Organiser" : "Editor"} · ${s.dev} · ${s.ip} · last seen ${ago(s.last)}`)),
    s.me ? null : btn("Sign out", async () => { await api("/api/sessions/revoke", { id: s.id }); document.querySelector(".scrim")?.remove(); devicesDialog(); }, "sm danger"))));
  const ed = inp("", { inputmode: "numeric", placeholder: "new editor PIN", maxlength: 12 }), ad = inp("", { inputmode: "numeric", placeholder: "new organiser PIN", maxlength: 12 });
  const pins = j.pins ? h("p", { class: "small" }, `Current PINs (shown only on the host computer): editor ${j.pins.editor}, organiser ${j.pins.admin}`) : null;
  modal("Devices and PINs", h("div", {}, j.sessions.length ? list : h("p", { class: "muted" }, "No devices signed in yet."),
    j.sessions.length > 1 ? btn("Sign out every other device", async () => { await api("/api/sessions/revoke", { id: "all" }); document.querySelector(".scrim")?.remove(); devicesDialog(); }, "sm danger") : null,
    h("h4", {}, "Change PINs"), pins, h("div", { class: "colours" }, field("Editor PIN (volunteers)", ed), field("Organiser PIN", ad)),
    h("p", { class: "small muted" }, "4 to 12 digits. Changing a PIN signs out every other device.")), [
    { label: "Close" },
    { label: "Save PINs", cls: "primary", run: async () => {
      if (!ed.value && !ad.value) return;
      const r = await api("/api/pins", { editor: ed.value, admin: ad.value }); toast(r.ok ? "PINs changed" : r.error, !r.ok); if (!r.ok) return true;
    } }], true);
}
function historyDrawer() {
  const items = (S.doc.history || []).slice().reverse();
  drawer("History", items.length ? h("ul", { class: "hist" }, items.map(x => h("li", {}, h("time", {}, `${new Date(x.t).toLocaleString()} · ${x.who}`), x.msg))) : h("p", { class: "muted" }, "Nothing yet."));
}
function ago(ms) { const s = (Date.now() - ms) / 1000; return s < 60 ? "just now" : s < 3600 ? Math.round(s / 60) + " min ago" : s < 86400 ? Math.round(s / 3600) + " h ago" : Math.round(s / 86400) + " days ago"; }

let installEvt = null;
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); installEvt = e; });
function installHelp() {
  if (installEvt) { installEvt.prompt(); installEvt = null; return; }
  modal("Install as an app", h("div", {},
    h("p", {}, h("b", {}, "Android (Chrome): "), "menu ⋮ → Add to Home screen / Install app."),
    h("p", {}, h("b", {}, "iPhone / iPad (Safari): "), "Share button → Add to Home Screen."),
    h("p", {}, h("b", {}, "Windows / Mac (Chrome or Edge): "), "the install icon at the right end of the address bar."),
    h("p", { class: "small muted" }, "Installing needs the secure https:// link (the public link or a hosted copy). On plain Wi-Fi addresses (http://192.168…) you can still add a shortcut.")));
}

/* ---------- keyboard: E = edit layout, T = theme, 1-9 = pages */
document.addEventListener("keydown", e => {
  if (e.target.matches("input,textarea,select") || e.ctrlKey || e.metaKey || e.altKey || document.querySelector(".scrim") || !S.doc) return;
  if (e.key === "e" && canEdit() && !S.display) { S.editing = !S.editing; render(true); }
  if (e.key === "t" && canEdit() && !S.display) themeDrawer();
  if (/^[1-9]$/.test(e.key)) { const p = S.doc.pages[+e.key - 1]; if (p) location.hash = p.id; }
});

if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
boot();
