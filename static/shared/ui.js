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
    chev: ["M9 5.5 15.5 12 9 18.5"],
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
    phone: ["M8 2.5h8A1.5 1.5 0 0 1 17.5 4v16a1.5 1.5 0 0 1-1.5 1.5H8A1.5 1.5 0 0 1 6.5 20V4A1.5 1.5 0 0 1 8 2.5z", "M11 18.5h2"],
    alert: ["M12 3.5 21.5 20h-19z", "M12 10v4.5", "M12 17.5h.01"],
    cup: ["M5.5 10h10v4.2a4.3 4.3 0 0 1-4.3 4.3H9.8a4.3 4.3 0 0 1-4.3-4.3z", "M15.5 11h1.2a2.1 2.1 0 0 1 0 4.2h-1.4", "M8.8 4.5c-.9 1.1.9 1.8 0 3", "M12 4c-.9 1.1.9 1.8 0 3"],
  };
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
    if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
    let res;
    try { res = await fetch(path, opt); } catch (e) { throw new ApiError(0, MalfaUI.netError || "تعذر الاتصال بالخادم"); }
    let data = {};
    const ct = res.headers.get("Content-Type") || "";
    if (ct.includes("json")) data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new ApiError(res.status, data.error || `خطأ ${res.status}`);
      if (MalfaUI.onAuthError && (res.status === 401 || res.status === 403)) MalfaUI.onAuthError(err);
      throw err;
    }
    return data;
  }

  function toast(msg, err) {
    const host = [...document.querySelectorAll("dialog[open]")].pop() || document.body;
    let box = host.querySelector(":scope > .toasts");
    if (!box) { box = h("div", { id: host === document.body ? "toasts" : null, class: "toasts", "aria-live": "polite" }); host.appendChild(box); }
    const t = h("div", { class: "toast" + (err ? " err" : ""), role: err ? "alert" : "status", text: msg });
    box.appendChild(t);
    setTimeout(() => t.remove(), err ? 6000 : 3200);
  }

  // iOS sheet: Cancel on the leading side, the main action on the trailing side, other actions as rows at the bottom
  function modal(title, body, actions, opts) {
    opts = opts || {};
    actions = (actions || []).filter(Boolean);
    const dlg = h("dialog", { class: opts.wide ? "wide" : "" });
    let closed = false;
    const close = () => { if (closed) return; closed = true; dlg.close(); dlg.remove(); };
    const primary = actions.find((a) => (a.kind || "").includes("primary"));
    const cancel = actions.find((a) => !a.run && a !== primary);
    const rest = actions.filter((a) => a !== primary && a !== cancel);
    const errBox = h("div", { class: "sheet-err hidden", role: "alert" });
    const runner = (a, b) => async () => {
      if (!a.run) return close();
      b.disabled = true;
      errBox.classList.add("hidden");
      try { const r = await a.run(); if (r !== false) close(); }
      catch (e) { errBox.textContent = (MalfaUI.errText || ((m) => m))(e.message); errBox.classList.remove("hidden"); errBox.scrollIntoView({ block: "nearest" }); }
      finally { b.disabled = false; }
    };
    const lead = h("button", { class: "tbtn lead", type: "button", text: cancel ? cancel.label : (opts.closeLabel || MalfaUI.closeLabel || "إغلاق") });
    lead.addEventListener("click", close);
    const trail = primary ? h("button", { class: "tbtn trail bold", type: "button", text: primary.label }) : h("span", { class: "trail" });
    if (primary) trail.addEventListener("click", runner(primary, trail));
    dlg.append(h("div", { class: "grabber" }), h("div", { class: "dlg-head" }, lead, h("h2", { text: title }), trail),
      h("div", { class: "dlg-body" }, errBox, body));
    if (rest.length) {
      const foot = h("div", { class: "dlg-foot" });
      for (const a of rest) {
        const b = h("button", { type: "button", class: (a.kind || "").includes("danger") ? "danger" : "", text: a.label });
        b.addEventListener("click", runner(a, b));
        foot.appendChild(b);
      }
      dlg.appendChild(foot);
    }
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
    dlg.addEventListener("click", (e) => { if (e.target === dlg) close(); });
    document.body.appendChild(dlg);
    dlg.showModal();
    return { dlg, close };
  }

  // iOS alert: title, message, two buttons side by side
  function alertBox(title, text, okLabel, opts) {
    opts = opts || {};
    return new Promise((resolve) => {
      const dlg = h("dialog", { class: "alert" });
      const inp = opts.input ? h("input", { type: "text", value: opts.value || "", placeholder: opts.placeholder || "" }) : null;
      let done = false;
      const finish = (v) => { if (done) return; done = true; dlg.close(); dlg.remove(); resolve(v); };
      const ok = h("button", { type: "button", class: opts.danger ? "danger bold" : "bold", text: okLabel });
      ok.addEventListener("click", () => {
        if (inp && opts.required && !inp.value.trim()) { inp.focus(); return; }
        finish(inp ? inp.value.trim() : true);
      });
      const no = h("button", { type: "button", text: MalfaUI.cancelLabel || "إلغاء" });
      no.addEventListener("click", () => finish(inp ? null : false));
      dlg.append(h("div", { class: "a-body" }, h("h2", { text: title }), text ? h("p", { text }) : null, inp),
        h("div", { class: "a-btns" }, no, ok));
      dlg.addEventListener("cancel", (e) => { e.preventDefault(); finish(inp ? null : false); });
      document.body.appendChild(dlg);
      dlg.showModal();
      if (inp) setTimeout(() => inp.focus(), 40);
    });
  }
  function confirmBox(title, text, label, danger) { return alertBox(title, text, label, { danger }); }
  function promptBox(title, label, value, required) {
    return alertBox(title, label, MalfaUI.okLabel || "تم", { input: true, value, required });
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
    table.querySelectorAll("tbody tr").forEach((tr) => {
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
  function fileToB64(file) {
    return new Promise((resolve, reject) => {
      if (!file) return resolve(null);
      const r = new FileReader();
      r.onload = () => resolve({ name: file.name, data: String(r.result).split(",")[1] || "" });
      r.onerror = () => reject(new Error("تعذر قراءة الملف"));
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

  window.MalfaUI = { h, add, clear, api, ApiError, toast, modal, alertBox, confirmBox, promptBox, icon, tile, chev, filePicker, waLink, printNode, cardify, field, input, select, formData, fileToB64,
    money, n, date, dayName, dayShort, time, hm, parseD, isoToday, addDays, onAuthError: null };
})();
