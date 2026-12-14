"use strict";
(function () {
  const listEl = document.getElementById("linkItems");
  const layoutBtn = document.getElementById("linkLayoutBtn");
  if (!listEl) return;

  const canDownload = listEl.dataset.download === "1";
  let layout = "grid";
  try { layout = localStorage.linkLayout || "grid"; } catch { /* ignore */ }

  function applyLayout() {
    listEl.classList.toggle("list", layout === "list");
    if (layoutBtn) layoutBtn.textContent = layout === "grid" ? "List view" : "Grid view";
  }
  applyLayout();
  layoutBtn?.addEventListener("click", () => {
    layout = layout === "grid" ? "list" : "grid";
    try { localStorage.linkLayout = layout; } catch { /* ignore */ }
    applyLayout();
  });

  function closeMenus() {
    document.querySelectorAll(".menu").forEach((m) => m.remove());
  }

  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === false || v == null) continue;
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "class") el.className = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const c of kids.flat()) if (c != null && c !== false) el.append(c);
    return el;
  }

  function downloadItem(el) {
    const isDir = el.dataset.dir === "1";
    const name = el.dataset.name + (isDir ? ".zip" : "");
    const a = h("a", { href: el.dataset.url + "?get=1", download: name });
    document.body.append(a);
    a.click();
    a.remove();
  }

  function openItem(el) {
    const isDir = el.dataset.dir === "1";
    const url = el.dataset.url;
    const name = el.dataset.name;
    const mime = el.dataset.mime || "";
    const previewable = el.dataset.preview === "1";
    if (isDir) {
      location.href = url;
      return;
    }
    const viewUrl = url + "?view=1";
    const body = h("div", { class: "stack" });
    const d = h("dialog", { class: "big" },
      h("div", { class: "row" },
        h("h2", { style: "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:75%" }, name),
        h("button", { type: "button", class: "icon", "aria-label": "Close", onclick: () => d.close() }, "×")),
      body);
    d.addEventListener("close", () => d.remove());
    const footer = h("div", { class: "row" },
      h("span", { class: "muted" }, mime || "file"),
      canDownload && h("a", { class: "btn primary", href: url + "?get=1", download: name }, "Download"));

    if (mime.startsWith("image/") && previewable) {
      body.append(h("img", { class: "preview", src: viewUrl, alt: name }), footer);
    } else if (mime.startsWith("video/") && previewable) {
      body.append(h("video", { class: "preview", src: viewUrl, controls: true, autoplay: true }), footer);
    } else if (mime.startsWith("audio/") && previewable) {
      body.append(h("audio", { src: viewUrl, controls: true, autoplay: true, style: "width:100%" }), footer);
    } else if (mime === "application/pdf") {
      body.append(h("iframe", { class: "preview", src: viewUrl, title: name }), footer);
    } else if (mime.startsWith("text/") && previewable) {
      const area = h("textarea", { class: "editor", readonly: true }, "Loading...");
      body.append(area, footer);
      fetch(viewUrl).then((r) => r.ok ? r.text() : Promise.reject()).then((t) => { area.value = t; }).catch(() => { area.value = "Preview unavailable."; });
    } else {
      body.append(h("p", { class: "muted" }, "No preview available for this file type."), footer);
    }
    document.body.append(d);
    d.showModal();
  }

  function showMenu(el, anchor) {
    closeMenus();
    const isDir = el.dataset.dir === "1";
    const m = h("div", { class: "menu glass" },
      h("button", { type: "button", onclick: () => { closeMenus(); openItem(el); } }, isDir ? "Open" : "View"),
      canDownload && h("button", { type: "button", onclick: () => { closeMenus(); downloadItem(el); } }, isDir ? "Download as ZIP" : "Download"));
    document.body.append(m);
    const r = anchor.getBoundingClientRect();
    m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
    m.style.top = Math.max(8, Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 8)) + "px";
    setTimeout(() => document.addEventListener("click", closeMenus, { once: true }));
  }

  listEl.querySelectorAll(".link-item").forEach((el) => {
    el.addEventListener("click", () => openItem(el));
    el.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === el) openItem(el); });
    const more = el.querySelector(".link-more");
    more?.addEventListener("click", (e) => {
      e.stopPropagation();
      showMenu(el, more);
    });
    const img = el.querySelector("img");
    img?.addEventListener("error", () => {
      const box = el.querySelector(".thumb");
      if (box) box.textContent = "IMG";
    });
  });
})();
