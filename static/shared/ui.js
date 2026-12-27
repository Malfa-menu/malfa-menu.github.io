/* Malfa HR — shared helpers. Every value from the server is set with textContent (never as HTML). */
(function () {
  "use strict";

  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") el.className = v;
        else if (k === "text") el.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
        else if (k === "style" && typeof v === "object") {
          for (const [sk, sv] of Object.entries(v)) { if (sv === null || sv === undefined) continue; if (sk.startsWith("--")) el.style.setProperty(sk, sv); else el.style[sk] = sv; }
        }
        else if (k === "value") el.value = v;
        else if (k === "checked") el.checked = !!v;
        else if (v === true) el.setAttribute(k, "");
        else el.setAttribute(k, v);
      }
    }
    add(el, kids);
    // A row or card that reacts to a click also reacts to Tab, Enter and Space.
    if (attrs && typeof attrs.onclick === "function" && !/^(a|button|input|select|textarea|label|summary|dialog)$/i.test(tag)) {
      if (!el.hasAttribute("tabindex")) el.tabIndex = 0;
      if (!/^(tr|td|li)$/i.test(tag) && !el.hasAttribute("role")) el.setAttribute("role", "button");
      el.addEventListener("keydown", (ev) => { if (ev.target === el && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); el.click(); } });
    }
    return el;
  }
  function add(el, kids) {
    for (const k of kids.flat(Infinity)) {
      if (k === null || k === undefined || k === false) continue;
      el.appendChild(k instanceof Node ? k : document.createTextNode(String(k)));
    }
    return el;
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

  // SF Symbols-like line icons
  const ICONS = {
    house: ["M3.5 10.5 12 3.5l8.5 7V20a1 1 0 0 1-1 1H15v-6.5H9V21H4.5a1 1 0 0 1-1-1z"],
    person: ["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M4 20.5c.6-3.9 3.8-6.5 8-6.5s7.4 2.6 8 6.5"],
    share: ["M12 3v12", "M7.5 7.5 12 3l4.5 4.5", "M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"],
    people: ["M9 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z", "M2.5 20.5c.4-3.6 3.1-6 6.5-6s6.1 2.4 6.5 6", "M16 4.8a3.2 3.2 0 0 1 0 6.2", "M18 14.6c2 .7 3.3 2.7 3.5 5.9"],
    calendar: ["M5 4.5h14a2 2 0 0 1 2 2V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6.5a2 2 0 0 1 2-2z", "M3 9.5h18", "M8 2.5v4", "M16 2.5v4"],
    clock: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 7v5.2l3.4 2"],
    tray: ["M3 13.5h5l1.5 2.5h5l1.5-2.5h5", "M5.5 4.5h13l2.5 9V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5.5z"],
    money: ["M3.5 6.5h17a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-17a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1z", "M12 14.6a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2z", "M6 9.5v5", "M18 9.5v5"],
    doc: ["M7 2.5h7l5 5V20a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 6 20V4a1.5 1.5 0 0 1 1-1.5z", "M14 2.5v5h5", "M9 13h6", "M9 17h6"],
    finger: ["M12 11.5v2.5c0 2.5-.8 4.6-2.2 6.5", "M8.6 8.8A4.5 4.5 0 0 1 16.5 11.5v2.2", "M5.5 13.5v-2a6.5 6.5 0 0 1 11.6-4", "M16.3 16.5c-.3 1.6-.8 3-1.6 4.3", "M19 15.5c0-.9 0-2 .1-3", "M8.3 13.7c0 2-.6 3.6-1.7 5"],
    gear: ["M4 7h9", "M17 7h3", "M4 17h3", "M11 17h9", "M15 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4z", "M9 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z"],
    more: ["M6 12h.01", "M12 12h.01", "M18 12h.01"],
    chev: ["M9 5.5 15.5 12 9 18.5"], down: ["M6.5 9.5 12 15l5.5-5.5"],
    sheet: ["M5 3.5h14a1.5 1.5 0 0 1 1.5 1.5v14a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19V5A1.5 1.5 0 0 1 5 3.5z", "M3.5 9h17", "M3.5 14.7h17", "M9.5 9v11.5"],
    again: ["M19.5 12a7.5 7.5 0 1 1-2.3-5.4", "M19.8 3.5v4h-4"], bank: ["M4 9.5 12 4l8 5.5", "M5.5 10v7", "M10 10v7", "M14 10v7", "M18.5 10v7", "M3.5 20h17"],
    search: ["M10.8 17.6a6.8 6.8 0 1 0 0-13.6 6.8 6.8 0 0 0 0 13.6z", "M15.8 15.8 20.5 20.5"],
    right: ["M9 5.5 15.5 12 9 18.5"],
    eye: ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z", "M12 14.8a2.8 2.8 0 1 0 0-5.6 2.8 2.8 0 0 0 0 5.6z"],
    phone: ["M6.6 3.5h2.7l1.5 4-2 1.6a12 12 0 0 0 6.1 6.1l1.6-2 4 1.5v2.7a2 2 0 0 1-2.2 2A16.4 16.4 0 0 1 4.6 5.7a2 2 0 0 1 2-2.2z"],
    plus: ["M12 5v14", "M5 12h14"],
    swap: ["M4 8h14l-3.5-3.5", "M20 16H6l3.5 3.5"],
    sun: ["M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M12 2.5v2", "M12 19.5v2", "M4.6 4.6 6 6", "M18 18l1.4 1.4", "M2.5 12h2", "M19.5 12h2", "M4.6 19.4 6 18", "M18 6l1.4-1.4"],
    moon: ["M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"],
    leaf: ["M5 19c0-8 5-13 15-14-1 10-6 15-14 15", "M5 19 13 11"],
    out: ["M15 4.5h3a1.5 1.5 0 0 1 1.5 1.5v12a1.5 1.5 0 0 1-1.5 1.5h-3", "M10 16.5 5.5 12 10 7.5", "M5.5 12h10"],
    lock: ["M6.5 10.5h11a1.5 1.5 0 0 1 1.5 1.5v7.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19.5V12a1.5 1.5 0 0 1 1.5-1.5z", "M8 10.5V7.5a4 4 0 0 1 8 0v3"],
    globe: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M3 12h18", "M12 3c2.5 2.6 3.7 5.6 3.7 9s-1.2 6.4-3.7 9c-2.5-2.6-3.7-5.6-3.7-9S9.5 5.6 12 3z"],
    bell: ["M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z", "M10 20.5a2 2 0 0 0 4 0"],
    check: ["M5 12.5 10 17.5 19 7"],
    pin: ["M12 21.5s-6.8-5.9-6.8-11.6a6.8 6.8 0 0 1 13.6 0c0 5.7-6.8 11.6-6.8 11.6z", "M12 12.4a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z"],
    alert: ["M12 3.5 21.5 20h-19z", "M12 10v4.5", "M12 17.5h.01"],
    cup: ["M5.5 10h10v4.2a4.3 4.3 0 0 1-4.3 4.3H9.8a4.3 4.3 0 0 1-4.3-4.3z", "M15.5 11h1.2a2.1 2.1 0 0 1 0 4.2h-1.4", "M8.8 4.5c-.9 1.1.9 1.8 0 3", "M12 4c-.9 1.1.9 1.8 0 3"],
  };
  // Malfa's own logo, taken as-is from the brand pack (vector paths, never redrawn). Colour comes from CSS (currentColor).
  const BRAND = {
    symbol: { vb: "0 0 94.656 94.656", d: "M 47.477 23.887 L 23.59 23.887 L 23.59 18.938 C 23.59 8.477 32.066 0.0 42.527 0.0 L 47.477 0.0 Z M 47.477 23.887 M 47.477 47.477 L 23.59 47.477 L 23.59 42.527 C 23.59 32.066 32.066 23.59 42.527 23.59 L 47.477 23.59 Z M 47.477 47.477 M 23.887 47.477 L 0.0 47.477 L 0.0 42.527 C 0.0 32.066 8.477 23.59 18.938 23.59 L 23.887 23.59 Z M 23.887 47.477 M 47.18 70.77 L 71.066 70.77 L 71.066 75.719 C 71.066 86.176 62.59 94.656 52.129 94.656 L 47.18 94.656 Z M 47.18 70.77 M 47.18 47.18 L 71.066 47.18 L 71.066 52.129 C 71.066 62.586 62.59 71.066 52.129 71.066 L 47.18 71.066 Z M 47.18 47.18 M 70.77 47.18 L 94.656 47.18 L 94.656 52.129 C 94.656 62.586 86.18 71.066 75.719 71.066 L 70.77 71.066 Z M 70.77 47.18" },
    wordmark: { vb: "0 0 526.0 215.551", d: "M 480.555 135.102 L 480.555 105.586 L 510.066 105.586 C 495.051 108.242 483.211 120.082 480.555 135.102 M 303.48 149.855 L 273.969 149.855 C 288.984 147.199 300.824 135.359 303.48 120.344 Z M 516.465 59.566 C 496.316 59.566 479.98 75.902 479.98 96.051 L 479.98 105.016 L 471.016 105.016 C 450.867 105.016 434.535 121.348 434.535 141.496 L 434.535 150.746 C 417.688 150.746 404.031 137.09 404.031 120.242 L 404.031 0.0 L 383.312 0.0 L 383.312 120.242 C 383.312 137.09 369.652 150.746 352.805 150.746 L 338.996 150.746 C 347.824 140.797 353.098 127.617 352.793 113.199 C 352.188 84.676 329.441 61.145 300.949 59.645 C 269.328 57.98 243.164 83.129 243.164 114.387 C 243.164 128.344 248.387 141.07 256.973 150.746 L 220.145 150.746 L 220.145 89.781 L 210.332 89.781 C 184.281 89.781 163.164 110.898 163.164 136.945 L 163.164 150.746 L 81.684 150.746 C 48.016 150.746 20.719 123.453 20.719 89.781 L 0.0 89.781 L 0.0 122.027 C 0.0 173.68 41.871 215.551 93.52 215.551 L 183.887 215.551 L 183.887 152.742 L 199.426 152.742 L 199.426 215.551 L 526.0 215.551 L 526.0 59.566 Z M 516.465 59.566 M 113.469 48.742 L 113.469 107.773 L 54.438 107.773 C 84.477 102.457 108.152 78.781 113.469 48.742 M 303.48 61.312 L 281.348 39.18 L 303.48 17.047 L 325.613 39.18 Z M 303.48 61.312" },
  };
  function brandSvg(kind, cls, label) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", BRAND[kind].vb);
    svg.setAttribute("class", cls || "brand-" + kind);
    svg.setAttribute("fill", "currentColor");
    if (label) { svg.setAttribute("role", "img"); svg.setAttribute("aria-label", label); } else svg.setAttribute("aria-hidden", "true");
    const p = document.createElementNS(ns, "path"); p.setAttribute("d", BRAND[kind].d); svg.appendChild(p);
    return svg;
  }
  const mark = (cls, label) => brandSvg("symbol", cls, label);
  const wordmark = (cls, label) => brandSvg("wordmark", cls, label);
  // The app icon: the orange symbol on charcoal.
  const appIcon = (extra) => h("div", Object.assign({ class: "appicon" }, extra || {}), mark("appicon-mark"));

  // Salwa Palace: the line drawing, and over its own openings (measured on the drawing) one lit window per person on duty.
  // [x, y, width, height, "t" = triangle]; the order spreads the light over the whole palace.
  const WINDOWS = [[1103, 105, 36, 36], [874, 481, 36, 37], [1397, 70, 34, 27, "t"], [674, 467, 36, 36], [1037, 217, 34, 27, "t"], [1631, 255, 35, 32], [482, 506, 35, 25, "t"],
    [1270, 462, 35, 26, "t"], [101, 561, 35, 36], [1398, 108, 34, 26, "t"], [1062, 248, 35, 26, "t"], [1014, 247, 33, 27, "t"], [1246, 492, 35, 26, "t"], [1293, 492, 35, 26, "t"],
    [458, 534, 34, 27, "t"], [506, 534, 33, 27, "t"], [1397, 143, 34, 27, "t"]];
  function palace(lit, cls) {
    const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 1800 682");
    WINDOWS.slice(0, lit || 0).forEach(([x, y, w, hh, tri], i) => {
      const p = document.createElementNS(ns, "path");
      p.setAttribute("d", tri ? `M${x + w / 2} ${y}L${x + w} ${y + hh}H${x}Z` : `M${x} ${y}h${w}v${hh}h${-w}Z`);
      p.setAttribute("class", "lit"); p.style.setProperty("--i", i); svg.appendChild(p);
    });
    return h("div", { class: "palace" + (cls ? " " + cls : ""), "aria-hidden": "true" }, h("div", { class: "salwa" }), svg);
  }
  const avatar = (name, on) => h("span", { class: "av" + (on ? " on" : ""), "aria-hidden": "true", text: String(name || "").trim().slice(0, 1) });

  function icon(name, cls) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", cls || "ico");
    svg.setAttribute("aria-hidden", "true");
    for (const d of ICONS[name] || []) { const p = document.createElementNS(ns, "path"); p.setAttribute("d", d); svg.appendChild(p); }
    return svg;
  }
  function tile(name, color) { return h("span", { class: "tile", style: { background: color } }, icon(name)); }
  function chev() { return icon("chev", "chev"); }


  class ApiError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

  async function api(method, path, body) {
    const opt = { method, headers: { "X-Requested-With": "malfa" }, credentials: "same-origin" };
    if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); opt.keepalive = opt.body.length < 60000; }   // a decision still goes out if the page is closed
    let res;
    try { res = await fetch(path, opt); } catch (e) { throw new ApiError(0, MalfaUI.netError || "تعذر الاتصال بالخادم"); }
    let data = {};
    const ct = res.headers.get("Content-Type") || "";
    if (ct.includes("json")) data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new ApiError(res.status, data.error || `خطأ ${res.status}`);
      if (MalfaUI.onAuthError && !path.endsWith("/login") && (res.status === 401 || res.status === 403)) MalfaUI.onAuthError(err);   // a wrong password is told by the form itself
      throw err;
    }
    return data;
  }

  const W = (k, ar) => (MalfaUI.words && MalfaUI.words[k]) || ar;   // the employee site sets MalfaUI.words for English
  // opts.undo: a function that takes the action back; opts.link: { label, href }; opts.ms: time on screen
  function toast(msg, err, opts) {
    opts = opts || {};
    const host = [...document.querySelectorAll("dialog[open]")].pop() || document.body;
    let box = host.querySelector(":scope > .toasts");
    if (!box) { box = h("div", { id: host === document.body ? "toasts" : null, class: "toasts", "aria-live": "polite" }); host.appendChild(box); }
    if (host === document.body) box.replaceChildren();      // one message at a time: the last thing that happened
    const t = h("div", { class: "toast" + (err ? " err" : ""), role: err ? "alert" : "status" }, h("span", { text: err && MalfaUI.errText ? MalfaUI.errText(msg) : msg }));
    let timer = null;
    const go = () => { clearTimeout(timer); t.remove(); };
    if (opts.link) t.appendChild(h("a", { class: "toast-act", href: opts.link.href, target: "_blank", rel: "noopener", text: opts.link.label }));
    if (opts.undo) t.appendChild(h("button", { type: "button", class: "toast-act", text: W("undo", "تراجع"), onclick: async () => { go(); await opts.undo(); } }));
    box.appendChild(t);
    const arm = () => { timer = setTimeout(go, opts.ms || (err ? 6000 : opts.undo || opts.link ? 7000 : 3200)); };
    t.addEventListener("pointerenter", () => clearTimeout(timer));
    t.addEventListener("pointerleave", arm);
    arm();
    return { close: go };
  }
  // A sheet that closes hands its messages to the page.
  function keepToasts(dlg) {
    const box = dlg.querySelector(":scope > .toasts");
    if (!box || !box.children.length) return;
    const page = document.getElementById("toasts");
    if (page) page.replaceWith(box);
    box.id = "toasts"; document.body.appendChild(box);
  }

  // "المزيد": everything that is not the next step of the page lives behind one quiet button.
  function menu(items, opts) {
    opts = opts || {};
    items = items.filter(Boolean);
    if (!items.length) return null;
    const list = h("div", { class: "menu-list hidden", role: "menu" });
    const btn = h("button", { type: "button", class: "btn plain menu-btn", "aria-haspopup": "menu", "aria-expanded": "false" }, h("span", { text: opts.label || W("more", "المزيد") }), icon("more"));
    const wrap = h("div", { class: "menu" }, btn, list);
    const away = (ev) => { if (!wrap.contains(ev.target)) set(false); };
    const set = (on) => {
      list.classList.toggle("hidden", !on); btn.setAttribute("aria-expanded", String(on));
      document[on ? "addEventListener" : "removeEventListener"]("pointerdown", away, true);
      if (on) { list.classList.remove("flip"); if (list.getBoundingClientRect().left < 8) list.classList.add("flip"); const f = list.querySelector("a,button"); if (f) f.focus({ preventScroll: true }); }
    };
    for (const it of items) {
      const close = () => set(false);
      list.appendChild(it.href ? h("a", { role: "menuitem", href: it.href, target: it.blank ? "_blank" : null, class: it.danger ? "danger" : null, text: it.label, onclick: close })
        : h("button", { type: "button", role: "menuitem", class: it.danger ? "danger" : null, text: it.label, onclick: () => { close(); it.run(); } }));
    }
    btn.addEventListener("click", () => set(list.classList.contains("hidden")));
    wrap.addEventListener("keydown", (ev) => {
      const all = [...list.querySelectorAll("a,button")], i = all.indexOf(document.activeElement);
      if (ev.key === "Escape") { set(false); btn.focus(); ev.stopPropagation(); }
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { ev.preventDefault(); all[(i + (ev.key === "ArrowDown" ? 1 : -1) + all.length) % all.length].focus(); }
    });
    return wrap;
  }

  // A sheet: one person or one decision. Close at the top; the result and the one main action at the bottom, on every screen size.
  // opts.foot: what the action will do (a node, kept live by the caller); opts.nav: { prev, next } to walk a list without closing.
  let sheetNo = 0;
  function modal(title, body, actions, opts) {
    opts = opts || {};
    actions = (actions || []).filter(Boolean);
    const back = document.activeElement, id = `sheet-${++sheetNo}`;
    const dlg = h("dialog", { class: (opts.wide ? "wide " : "") + (opts.cls || ""), tabindex: "-1", "aria-labelledby": id });
    let closed = false, dirty = false;
    const close = () => { if (closed) return; closed = true; keepToasts(dlg); dlg.close(); dlg.remove(); if (back && back.isConnected) back.focus({ preventScroll: true }); };
    // Leaving with changes asks once; leaving without changes never asks.
    const leave = async () => {
      if (dirty && !await alertBox(W("leave_q", "تطلع بدون حفظ؟"), W("leave_text", "التعديلات اللي سويتها ما انحفظت."), W("leave_yes", "اطلع بدون حفظ"), { danger: true, cancel: W("leave_no", "كمّل التعديل") })) return false;
      close(); return true;
    };
    const primary = actions.find((a) => (a.kind || "").includes("primary"));
    const cancel = actions.find((a) => !a.run && a !== primary);
    const rest = actions.filter((a) => a !== primary && a !== cancel);
    const errBox = h("div", { class: "sheet-err hidden", role: "alert" });
    const runner = (a, b) => async () => {
      if (!a.run) return close();
      if (b.disabled) return;
      b.disabled = true;
      errBox.classList.add("hidden");
      try { const r = await a.run(); if (r !== false) close(); }
      catch (e) { errBox.textContent = (MalfaUI.errText || ((m) => m))(e.message); errBox.classList.remove("hidden"); }
      finally { b.disabled = false; }
    };
    const lead = h("button", { class: "tbtn lead", type: "button", text: cancel ? cancel.label : (primary && primary.run ? MalfaUI.cancelLabel || "إلغاء" : opts.closeLabel || MalfaUI.closeLabel || "إغلاق") });
    lead.addEventListener("click", leave);
    const step = (to, label, cls) => h("button", { type: "button", class: "nav-btn", "aria-label": label, title: label, disabled: !to, onclick: async () => { if (await leave()) to(); } }, icon("chev", cls));
    const nav = opts.nav ? h("span", { class: "trail sheet-nav" }, step(opts.nav.prev, W("prev", "السابق"), "ico back"), step(opts.nav.next, W("next", "التالي"), "ico fwd")) : h("span", { class: "trail" });
    const bodyBox = h("div", { class: "dlg-body" }, body);
    dlg.append(h("div", { class: "grabber" }), h("div", { class: "dlg-head" }, lead, h("h2", { id, text: title }), nav), bodyBox);
    let go = null;
    if (primary || opts.foot) {
      const bar = h("div", { class: "dlg-cta" }, opts.foot ? h("div", { class: "dlg-result" }, opts.foot) : null);
      if (primary) {
        const cta = h("button", { class: "btn primary", type: "button", text: primary.label });
        go = runner(primary, cta);
        cta.addEventListener("click", go);
        bar.appendChild(cta);
      }
      dlg.appendChild(errBox);
      dlg.classList.add("has-cta");
      dlg.appendChild(bar);
    }
    if (!errBox.parentNode) bodyBox.prepend(errBox);      // a sheet with no main action
    if (rest.length) {
      const foot = h("div", { class: "dlg-foot" });
      for (const a of rest) {
        const b = h("button", { type: "button", class: (a.kind || "").includes("danger") ? "danger" : "", text: a.label });
        b.addEventListener("click", runner(a, b));
        foot.appendChild(b);
      }
      bodyBox.appendChild(foot);
    }
    if (primary && primary.run && opts.guard !== false) ["input", "change"].forEach((ev) => bodyBox.addEventListener(ev, () => { dirty = true; }));
    // Enter saves from any one-line field; Ctrl or Cmd + Enter from anywhere; left and right walk the list when no field is open.
    dlg.addEventListener("keydown", (ev) => {
      const el = ev.target, typing = el.matches && el.matches("input, select, textarea");
      if (ev.key === "Enter" && go && !ev.isComposing && ((ev.ctrlKey || ev.metaKey) || (el.matches("input:not([type=checkbox]):not([type=file])") && !el.closest("[data-enter]")))) { ev.preventDefault(); go(); }
      if (opts.nav && !typing && ev.key === "ArrowLeft" && opts.nav.next) { ev.preventDefault(); nav.lastChild.click(); }
      if (opts.nav && !typing && ev.key === "ArrowRight" && opts.nav.prev) { ev.preventDefault(); nav.firstChild.click(); }
    });
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); leave(); });
    // a press that starts inside the sheet and ends outside it (selecting text in a field) is not a click outside
    let downOutside = false;
    dlg.addEventListener("pointerdown", (e) => { downOutside = e.target === dlg; });
    dlg.addEventListener("click", (e) => { if (e.target === dlg && downOutside) leave(); });
    document.body.appendChild(dlg);
    dlg.showModal();
    dlg.focus({ preventScroll: true });   // the sheet itself, not its first button: no stray focus ring, no keyboard popping up
    return { dlg, close, leave, touch: () => { dirty = true; } };
  }

  // Phones: the keyboard covers the page instead of shrinking it (iPhone), so measure what is really visible
  // and let the sheets sit above it (see --vvh and --kb in ui.css). Android resizes the page by itself.
  const TYPING = "input:not([type=checkbox]):not([type=radio]):not([type=file]):not([type=button]):not([type=date]):not([type=time]):not([type=datetime-local]), textarea";
  function fitKeyboard() {
    const el = document.documentElement, vv = window.visualViewport;
    if (!vv) return;
    const covered = el.clientHeight - vv.height;
    const open = vv.scale < 1.05 && covered > 120 && !!document.activeElement && document.activeElement.matches("input, textarea, select");
    el.classList.toggle("kb", open);
    if (open) {
      el.style.setProperty("--vvh", `${Math.round(vv.height)}px`);
      el.style.setProperty("--kb", `${Math.max(0, Math.round(covered - vv.offsetTop))}px`);
    } else { el.style.removeProperty("--vvh"); el.style.removeProperty("--kb"); }
  }
  if (window.visualViewport) ["resize", "scroll"].forEach((ev) => window.visualViewport.addEventListener(ev, fitKeyboard));
  document.addEventListener("focusin", (e) => {
    const typing = e.target.matches && e.target.matches(TYPING);
    document.documentElement.classList.toggle("typing", !!typing);
    if (typing && e.target.closest("dialog")) setTimeout(() => { fitKeyboard(); if (document.activeElement === e.target) e.target.scrollIntoView({ block: "center", behavior: "smooth" }); }, 350);
  });
  document.addEventListener("focusout", () => { document.documentElement.classList.remove("typing"); setTimeout(fitKeyboard, 60); });

  // iOS alert: title, message, two buttons side by side
  function alertBox(title, text, okLabel, opts) {
    opts = opts || {};
    return new Promise((resolve) => {
      const id = `sheet-${++sheetNo}`;
      const dlg = h("dialog", { class: "alert", role: "alertdialog", "aria-labelledby": id });
      const inp = opts.input ? h("input", { type: "text", value: opts.value || "", placeholder: opts.placeholder || "", "aria-label": text || title }) : null;
      let done = false;
      const finish = (v) => { if (done) return; done = true; dlg.close(); dlg.remove(); resolve(v); };
      const ok = h("button", { type: "button", class: opts.danger ? "danger bold" : "bold", text: okLabel });
      ok.addEventListener("click", () => {
        if (inp && opts.required && !inp.value.trim()) { inp.setAttribute("aria-invalid", "true"); inp.focus(); return; }
        finish(inp ? inp.value.trim() : true);
      });
      const no = h("button", { type: "button", text: opts.cancel || MalfaUI.cancelLabel || "إلغاء" });
      no.addEventListener("click", () => finish(inp ? null : false));
      dlg.append(h("div", { class: "a-body" }, h("h2", { id, text: title }), text ? h("p", { text }) : null, inp),
        h("div", { class: "a-btns" + (opts.ok ? " one" : "") }, opts.ok ? null : no, ok));       // opts.ok: something to know, not to choose
      dlg.addEventListener("cancel", (e) => { e.preventDefault(); finish(inp ? null : false); });
      document.body.appendChild(dlg);
      dlg.showModal();
      if (inp) setTimeout(() => inp.focus(), 40);
    });
  }
  function confirmBox(title, text, label, danger, cancel) { return alertBox(title, text, label, { danger, cancel }); }
  function promptBox(title, label, value, required, okLabel) {
    return alertBox(title, label, okLabel || MalfaUI.okLabel || "تم", { input: true, value, required });
  }

  const TEXTY = ["text", "tel", "email", "password", "search"];
  // iOS-style attachment row: a paperclip link and the chosen file's name (camera allowed on phones)
  function filePicker(label, accept) {
    const inp = h("input", { type: "file", accept: accept || ".pdf,image/*" });
    const name = h("span", { class: "fname" });
    inp.addEventListener("change", () => { name.textContent = inp.files[0] ? inp.files[0].name : ""; });
    const el = h("label", { class: "picker" }, icon("doc"), h("span", { text: label }), name, inp);
    return { el, input: inp };
  }

  // wa.me link with a prefilled message, sent from the owner's own phone (no provider needed)
  function waLink(phone, text) {
    let p = String(phone || "").replace(/\D/g, "");
    if (!p) return null;
    if (p.startsWith("00")) p = p.slice(2);
    if (p.startsWith("05") && p.length === 10) p = "966" + p.slice(1);
    else if (p.startsWith("5") && p.length === 9) p = "966" + p;
    return `https://wa.me/${p}?text=${encodeURIComponent(text || "")}`;
  }

  // print one document only (settlement, certificate, payslip)
  // Papers on the café's letterhead. The dashboard and the employee site print the same ones, in Arabic and English side by side.
  const longDate = (iso, loc) => parseD(iso).toLocaleDateString(loc, { day: "numeric", month: "long", year: "numeric" });
  const dateAr = (iso) => longDate(iso, "ar-SA-u-ca-gregory-nu-latn"), dateEn = (iso) => longDate(iso, "en-GB");
  function docHead(ar, en, company) {
    return h("div", null, wordmark("doc-mark", "ملفى"), h("div", { class: "bi doc-title" }, h("div", null, h("h1", { text: ar }), h("div", { text: company.ar })), h("div", null, h("h1", { text: en }), h("div", { text: company.en }))));
  }
  const docSign = (...labels) => h("div", { class: "sign" }, labels.map((x) => h("div", { text: x })));
  function salaryDoc(c) {
    const id = c.id_number, sar = (v) => money(v), row = (k, v) => (v ? h("tr", null, h("td", { text: k }), h("td", { text: sar(v) })) : null);
    return h("div", { class: "doc-print" }, docHead("تعريف بالراتب", "Salary Certificate", { ar: c.company_ar, en: c.company_en }),
      h("div", { class: "bi" },
        h("div", null, h("p", { text: `تشهد ${c.company_ar} بأن ${c.name_ar}${c.nationality ? `، ${c.nationality} الجنسية` : ""}${id ? `، رقم الهوية أو الإقامة ${id}` : ""}، ${c.still_employed ? "يعمل" : "كان يعمل"} لديها${c.job_title ? ` بوظيفة ${c.job_title}` : ""} منذ ${dateAr(c.hire_date)}، ويتقاضى راتبًا شهريًا إجماليًا قدره ${sar(c.gross)} ريال سعودي.` }),
          h("p", { text: "أُعطي هذا التعريف بناءً على طلبه دون أدنى مسؤولية على المنشأة." })),
        h("div", null, h("p", { text: `${c.company_en} certifies that ${c.name_en || c.name_ar}${id ? `, ID ${id}` : ""}, ${c.still_employed ? "has been" : "was"} employed${c.job_title_en ? ` as ${c.job_title_en}` : ""} since ${dateEn(c.hire_date)}, with a total monthly salary of SAR ${sar(c.gross)}.` }),
          h("p", { text: "Issued at the employee's request without any liability on the company." }))),
      h("table", { class: "money" }, h("tbody", null, row("الراتب الأساسي / Basic", c.basic), row("بدل السكن / Housing", c.housing), row("بدل النقل / Transport", c.transport), row("بدلات أخرى / Other", c.other_allowance), row("الإجمالي / Total", c.gross))),
      h("p", { class: "doc-date" }, `التاريخ ${dateAr(c.date)}`, h("span", { dir: "ltr", text: `Date ${dateEn(c.date)}` })), docSign("", "صاحب العمل والختم / Authorized signature"));
  }
  function printNode(node) {
    const area = h("div", { class: "print-area" }, node);
    document.body.appendChild(area);
    document.body.classList.add("printing");
    const done = () => { document.body.classList.remove("printing"); area.remove(); window.removeEventListener("afterprint", done); };
    window.addEventListener("afterprint", done);
    setTimeout(() => window.print(), 50);
    setTimeout(done, 60000);
  }

  // mark a table so it turns into cards on phones; each cell carries its column name
  function cardify(table) {
    const heads = [...table.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    table.querySelectorAll("tbody tr, tfoot tr").forEach((tr) => {
      [...tr.children].forEach((td, i) => { if (!td.hasAttribute("data-label")) td.setAttribute("data-label", heads[i] || ""); });
    });
    const wrap = table.closest(".table-wrap");
    if (wrap) wrap.classList.add("cards");
    return table;
  }

  function field(label, input, hint) {
    if (input && input.tagName === "INPUT" && TEXTY.includes(input.type) && !input.placeholder) {
      input.placeholder = input.required ? (MalfaUI.reqLabel || "مطلوب") : (MalfaUI.optLabel || "اختياري");
    }
    return h("label", { class: "field" }, h("span", { text: label }), input, hint ? h("span", { class: "hint", text: hint }) : null);
  }
  function input(name, value, attrs) { return h("input", Object.assign({ name, type: "text", value: value ?? "" }, attrs || {})); }
  function select(name, options, value, attrs) {
    const s = h("select", Object.assign({ name }, attrs || {}));
    for (const [v, label] of options) {
      const o = h("option", { value: v ?? "", text: label });
      if (String(v ?? "") === String(value ?? "")) o.selected = true;
      s.appendChild(o);
    }
    return s;
  }
  function formData(root) {
    const out = {};
    root.querySelectorAll("input[name], select[name], textarea[name]").forEach((el) => {
      if (el.type === "checkbox") out[el.name] = el.checked;
      else if (el.type === "file") return;
      else out[el.name] = el.value;
    });
    return out;
  }
  const MAX_FILE = 6 * 1024 * 1024;   // same limit as the server
  // Phone photos are often 5–12 MB, and HEIC on iPhone: redraw them as a JPEG the server and any reader can open.
  function shrinkPhoto(file) {
    return new Promise((resolve) => {
      const url = URL.createObjectURL(file), img = new Image();
      const done = (f) => { URL.revokeObjectURL(url); resolve(f); };
      img.onerror = () => done(file);
      img.onload = () => {
        const k = Math.min(1, 2200 / Math.max(img.naturalWidth, img.naturalHeight));
        const c = h("canvas", { width: Math.round(img.naturalWidth * k), height: Math.round(img.naturalHeight * k) });
        const g = c.getContext("2d");
        g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
        g.drawImage(img, 0, 0, c.width, c.height);
        c.toBlob((b) => done(b ? new File([b], file.name.replace(/\.[^.]*$/, "") + ".jpg", { type: "image/jpeg" }) : file), "image/jpeg", 0.86);
      };
      img.src = url;
    });
  }
  async function fileToB64(file) {
    if (!file) return null;
    const photo = /^image\//.test(file.type) || /\.(heic|heif)$/i.test(file.name);
    if (photo && (file.size > 1.5 * 1024 * 1024 || !/\.(jpe?g|png|webp)$/i.test(file.name))) file = await shrinkPhoto(file);
    if (file.size > MAX_FILE) throw new Error("حجم الملف أكبر من 6 ميجا | File is larger than 6 MB");
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve({ name: file.name, data: String(r.result).split(",")[1] || "" });
      r.onerror = () => reject(new Error("تعذر قراءة الملف | Could not read the file"));
      r.readAsDataURL(file);
    });
  }

  const nf2 = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const nf0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
  function money(v) { return nf2.format(Number(v || 0)); }
  function n(v) { return nf0.format(Number(v || 0)); }
  function parseD(iso) { const [y, m, d] = String(iso).slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); }
  function locale() { return document.documentElement.lang === "en" ? "en-GB" : "ar-SA-u-ca-gregory-nu-latn"; }
  function date(iso, opts) {
    if (!iso) return "—";
    return new Intl.DateTimeFormat(locale(), opts || { day: "numeric", month: "short", year: "numeric" }).format(parseD(iso));
  }
  function dayName(iso, long) { return new Intl.DateTimeFormat(locale(), { weekday: long ? "long" : "short" }).format(parseD(iso)); }
  function dayShort(iso) { return new Intl.DateTimeFormat(locale(), { weekday: "short", day: "numeric", month: "short" }).format(parseD(iso)); }
  function time(ts) {
    if (!ts) return "—";
    const m = String(ts).match(/(\d{1,2}):(\d{2})(?::\d{2})?\s*$/);
    if (!m) return "—";
    let hh = Number(m[1]), mm = Number(m[2]);
    const ar = document.documentElement.lang !== "en";
    const suffix = hh >= 12 ? (ar ? "م" : "PM") : (ar ? "ص" : "AM");
    hh = hh % 12 || 12;
    return `${hh}:${String(mm).padStart(2, "0")} ${suffix}`;
  }
  function hm(mins) {
    mins = Math.round(Number(mins || 0));
    const hh = Math.floor(mins / 60), mm = mins % 60;
    const ar = document.documentElement.lang !== "en";
    if (!hh) return ar ? `${mm} د` : `${mm}m`;
    return ar ? `${hh} س ${mm ? mm + " د" : ""}`.trim() : `${hh}h ${mm ? mm + "m" : ""}`.trim();
  }
  function isoToday() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; }
  function addDays(iso, k) { const d = parseD(iso); d.setDate(d.getDate() + k); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; }

  // ---------------------------------------------------------------- notifications on this phone
  const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const standalone = () => (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
  // `base` is the side of the site it is for (staff or dashboard). What was chosen is kept on this phone, not in the account.
  function notices(base) {
    const mem = (k, v) => { try { if (v === undefined) return localStorage.getItem(`${base}:${k}`); localStorage.setItem(`${base}:${k}`, v); } catch (e) { /* storage off */ } return null; };
    const can = window.isSecureContext && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
    // on | off | denied | install (an iPhone allows it only from the home screen icon) | no
    const state = () => (!can ? (isIOS() && !standalone() ? "install" : "no") : Notification.permission === "denied" ? "denied" : Notification.permission === "granted" && mem("on") === "1" ? "on" : "off");
    const bytes = (t) => Uint8Array.from(atob(t.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
    async function signUp(hello) {
      const want = bytes((await api("GET", base)).key);
      await navigator.serviceWorker.register("/sw.js", { scope: "/" });
      const reg = await navigator.serviceWorker.ready;
      let sub = await reg.pushManager.getSubscription();
      const has = sub && sub.options && sub.options.applicationServerKey;
      if (has && String(new Uint8Array(has)) !== String(want)) { await sub.unsubscribe(); sub = null; }      // it was made with another key
      if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: want });
      const j = sub.toJSON();
      const r = await api("POST", base, { endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth, hello: !!hello });
      mem("at", String(Date.now())); mem("address", j.endpoint);
      return r;
    }
    return { state,
      async enable() {
        if (await Notification.requestPermission() !== "granted") return state();
        const r = await signUp(true); mem("on", "1");
        return r.sent ? "on" : "silent";
      },
      async disable() {
        mem("on", "0");
        const endpoint = mem("address"); if (endpoint) await api("POST", `${base}/remove`, { endpoint });
      },
      // The phone may renew its address, and a new PIN signs every phone out: put this one back on the list, quietly.
      sync(now) { if (state() === "on" && (now || Date.now() - Number(mem("at") || 0) > 6 * 3600e3)) signUp(false).catch(() => {}); },
      onOpen(go) { if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", (ev) => { if (ev.data && ev.data.open) go(ev.data.open); }); } };
  }

  window.MalfaUI = { isIOS, standalone, notices, mark, wordmark, appIcon, palace, avatar, h, add, clear, api, ApiError, toast, menu, modal, alertBox, confirmBox, promptBox, icon, tile, chev, filePicker, waLink, printNode, docHead, docSign, dateAr, dateEn, salaryDoc, cardify, field, input, select, formData, fileToB64,
    money, n, date, dayName, dayShort, time, hm, parseD, isoToday, addDays, onAuthError: null };
})();
