/* Malfa HR — HR dashboard */
(function () {
  "use strict";
  const U = window.MalfaUI;
  const { h, api, toast, modal, alertBox, field, input, select, formData, money, n, date, dayShort, time, hm, clear, icon, tile, chev, waLink, cardify } = U;
  U.errText = (m) => String(m).split(" | ")[0];   // some messages also carry English, for the employee site
  const copy = async (text) => { try { await navigator.clipboard.writeText(text); toast("تم النسخ"); } catch (e) { await U.promptBox("انسخ النص", "المتصفح ما سمح بالنسخ التلقائي", text); } };
  const dt = (ts) => (ts ? `${date(ts.slice(0, 10))} ${time(ts)}` : "—");

  const WD = { 0: "الاثنين", 1: "الثلاثاء", 2: "الأربعاء", 3: "الخميس", 4: "الجمعة", 5: "السبت", 6: "الأحد" };
  const WEEK_ORDER = [6, 0, 1, 2, 3, 4, 5]; // Sunday first
  const ST = {
    present: ["حاضر", "ok"], late: ["تأخر", "warn"], absent: ["غايب", "bad"], not_in_yet: ["ما بصم للحين", "warn"],
    upcoming: ["ما بدأ دوامه", ""], in_progress: ["في المقهى", "ok"], off: ["راحة", ""], off_worked: ["داوم يوم راحته", "info"],
    holiday: ["إجازة رسمية", "adobe"], holiday_worked: ["داوم في إجازة رسمية", "info"], leave: ["إجازة", "info"],
    missing_punch: ["بصمة ناقصة", "warn"], excused: ["غياب بعذر", ""], not_employed: ["—", ""], untracked: ["قبل بدء التتبع", ""],
    unscheduled: ["بدون جدول", "warn"], exempt: ["معفى من البصمة", ""],
  };
  const REQ_ST = { pending: ["بانتظار القرار", "warn"], approved: ["مقبول", "ok"], rejected: ["مرفوض", "bad"], cancelled: ["ملغي", ""],
    paid_off: ["مسددة", "ok"], pending_colleague: ["بانتظار الزميل", "warn"], pending_admin: ["بانتظار الإدارة", "warn"], declined: ["رفضه الزميل", "bad"] };
  const RUN_ST = { draft: ["مسودة", "warn"], submitted: ["بانتظار الموافقة", "info"], approved: ["معتمد", "info"], published: ["القسائم منشورة", "ok"] };

  const S = { me: null, meta: null, shifts: null, emps: null };
  const root = document.getElementById("app");

  function chip(map, key, extra) {
    const [label, cls] = map[key] || [key, ""];
    return h("span", { class: "chip " + cls, text: extra ? `${label}، ${extra}` : label });
  }
  function dayStatus(r) {
    if (r.status === "leave") return h("span", { class: "chip info", text: leaveName(r.leave_type) });
    if (r.status === "holiday" && r.holiday) return h("span", { class: "chip adobe", text: r.holiday });
    return chip(ST, r.flags && r.flags.includes("missing_punch") && r.status !== "missing_punch" ? "missing_punch" : r.status);
  }
  function leaveName(t) { return (S.meta && S.meta.leave_types[t] && S.meta.leave_types[t].ar) || t; }
  function sar(v, sign) { return h("span", { class: "num" }, (sign || "") + money(v)); }
  const nil = () => h("span", { class: "nil", text: "–" });
  const person = (name, sub, extra) => h("div", { class: "person" }, U.avatar(name), h("div", null, h("b", { text: name }), extra || null, sub ? h("div", { class: "sub" }, sub) : null));
  const monthOf = (r) => date(r.pay_date || r.cycle_end || r.end, { month: "long", year: "numeric" });
  const shortDate = (iso) => date(iso, { day: "numeric", month: "long" });
  // "4 م – 1 ص": read from the right, like the words around it
  const hoursOf = (a, b) => [a, b].map((x) => time("x " + x).replace(":00", "")).join(" – ");

  async function meta() {
    if (!S.meta) S.meta = await api("GET", "/api/admin/settings");
    return S.meta;
  }
  async function shifts(force) {
    if (!S.shifts || force) S.shifts = (await api("GET", "/api/admin/shifts")).shifts;
    return S.shifts;
  }
  async function emps(force) {
    if (!S.emps || force) S.emps = (await api("GET", "/api/admin/employees?status=all")).employees;
    return S.emps;
  }
  function empOptions(blank) {
    const list = (S.emps || []).filter((e) => e.status === "active").map((e) => [e.id, `${e.name_ar} (${e.emp_no})`]);
    return blank ? [["", blank], ...list] : list;
  }

  U.onAuthError = (err) => {
    if (err.status === 401 && location.hash !== "#/login") { S.me = null; renderLogin(); }
  };

  // ------------------------------------------------------------ shared words
  const li = (name) => (/^\d/.test(name) ? "لـ " + name : name.startsWith("ال") ? "لل" + name.slice(2) : "ل" + name);      // لسليمان، للوليد، لـ 7 موظفين
  const gone = (id) => (emp(id).gender === "F" ? "غابت" : "غاب");
  const MONTH = (iso) => date(iso, { month: "long" });
  const near = (iso) => Math.abs(U.parseD(iso) - U.parseD(S.me.today || U.isoToday())) < 200 * 864e5;
  // the year is written only when it could be misread
  const dayWord = (iso, long) => (long ? `${U.dayName(iso, true)} ` : "") + date(iso, Object.assign({ day: "numeric", month: "long" }, near(iso) ? {} : { year: "numeric" }));
  const span = (a, b) => (a === b ? dayWord(a) : a.slice(0, 7) === b.slice(0, 7) ? `${Number(a.slice(8))} – ${dayWord(b)}` : `${dayWord(a)} – ${dayWord(b)}`);
  const plural = (k, one, two, few, many) => (k === 1 ? one : k === 2 ? two : `${k} ${k >= 3 && k <= 10 ? few : many}`);
  const nDays = (k) => (Number.isInteger(k) ? plural(k, "يوم واحد", "يومين", "أيام", "يوم") : `${n(k)} يوم`);
  const minsBetween = (a, b) => Math.round((new Date(b.replace(" ", "T")) - new Date(a.replace(" ", "T"))) / 60000);
  const emp = (id) => (S.emps || []).find((e) => e.id === id) || {};
  // first name when nobody else has it, the full name otherwise
  const short = (name) => { const f = name.split(" ")[0]; return (S.emps || []).filter((e) => e.status === "active" && e.name_ar.split(" ")[0] === f).length > 1 ? name : f; };
  const andList = (a) => (a.length < 2 ? a.join("") : `${a.slice(0, -1).join("، ")} و${a[a.length - 1]}`);
  const tel = (p) => (p ? `tel:${String(p).replace(/\s/g, "")}` : null);
  const SITE = () => location.origin;
  const enTime = (ts) => time(ts).replace("م", "PM").replace("ص", "AM");
  // A ready message in the employee's own language.
  const waAny = (phone, text) => waLink(phone, text) || `https://wa.me/?text=${encodeURIComponent(text)}`;      // no number: WhatsApp asks whom to send it to
  const tell = (e, ar, en) => waLink(e.phone, e.lang === "en" ? en : ar);

  // The page stays as it is while the new one loads. Under 400 ms nothing moves; after that a thin line shows it is working.
  let waitTimer = null, waitEl = null;
  function waiting(on) {
    clearTimeout(waitTimer);
    if (on) waitTimer = setTimeout(() => { waitEl = h("div", { class: "wait-line", role: "status", "aria-label": "جاري التحميل" }); document.body.appendChild(waitEl); }, 400);
    else if (waitEl) { waitEl.remove(); waitEl = null; }
  }
  // After a save the page redraws in place and the row that changed lights up once.
  let landOn = null;
  const landed = (key) => { landOn = key; };
  // ------------------------------------------------------------- shell
  const NAV = [
    ["#/", "اليوم", "house", "var(--blue)"], ["#/employees", "الموظفين", "people", "var(--orange)"],
    ["#/schedule", "الجدول والشفتات", "calendar", "var(--red)"], ["#/attendance", "الحضور", "clock", "var(--indigo)"],
    ["#/requests", "الطلبات", "tray", "var(--pink)", "req"], ["#/payroll", "الرواتب", "money", "var(--green)", "pay", "pay"],
    ["#/documents", "الوثائق", "doc", "var(--teal)", "docs", "pay"], ["#/device", "جهاز البصمة", "finger", "var(--purple)", null, "pay"],
    ["#/settings", "الإعدادات", "gear", "var(--gray)", null, "pay"],
  ];
  const MTABS = ["#/", "#/attendance", "#/requests", "#/schedule"];
  let mainEl, navEl, sideEl, mtabEl, sideNow;
  const isSup = () => S.me && S.me.role === "supervisor";
  const navItems = () => NAV.filter((x) => !(x[5] === "pay" && isSup()));

  function shell() {
    clear(root);
    navEl = h("nav", { class: "nav", "aria-label": "القائمة" });
    for (const [href, label, ic, , badge] of navItems()) {
      navEl.appendChild(h("a", { href, "data-badge": badge || null }, icon(ic), h("span", { class: "lbl", text: label })));
    }
    sideEl = h("aside", { class: "side" },
      h("div", { class: "brand" }, U.wordmark("brand-word", "ملفى"), h("span", { class: "brand-sub", text: isSup() ? "حساب مشرف" : "الموارد البشرية" })),
      navEl,
      sideNow = h("a", { class: "side-now", href: "#/" }),
      h("div", { class: "side-foot" }, isSup() ? h("button", { type: "button", class: "linkish", title: "غيّر كلمة مرورك", text: S.me.name || S.me.username, onclick: passwordSheet }) : h("span", { text: S.me.name || S.me.username }),
        h("span", { class: "foot-acts" }, S.me.push ? h("button", { type: "button", class: "btn sm ghost", "aria-label": "الإشعارات", title: "الإشعارات", onclick: noticesSheet }, icon("bell")) : null, h("button", { class: "btn sm ghost", onclick: logout, text: "خروج" }))));
    mainEl = h("main", { id: "main", tabindex: "-1" });
    mtabEl = h("nav", { class: "mtab", "aria-label": "القائمة" });
    for (const href of MTABS) {
      const [, label, ic, , badge] = NAV.find((x) => x[0] === href);
      mtabEl.appendChild(h("a", { href, "data-badge": badge || null }, icon(ic), h("span", { text: label.split(" ")[0] })));
    }
    mtabEl.appendChild(h("button", { type: "button", "data-more": "1", "data-badge": "more", onclick: moreSheet }, icon("more"), h("span", { text: "المزيد" })));
    root.append(h("div", { class: "shell" }, sideEl, mainEl), mtabEl);
  }

  function moreSheet() {
    const list = h("div", { class: "more-list" });
    let m = null;
    for (const [href, label, ic, color] of navItems().filter((x) => !MTABS.includes(x[0]))) {
      list.appendChild(h("a", { href, onclick: () => m.close() }, tile(ic, color), h("span", { class: "lbl", text: label }), chev()));
    }
    const out = h("div", { class: "more-list", style: { marginTop: "22px" } }, S.me.push ? h("a", { href: "#", onclick: (ev) => { ev.preventDefault(); m.close(); noticesSheet(); } }, tile("bell", "var(--gray)"), h("span", { class: "lbl", text: "الإشعارات" })) : null, isSup() ? h("a", { href: "#", onclick: (ev) => { ev.preventDefault(); m.close(); passwordSheet(); } }, tile("lock", "var(--gray)"), h("span", { class: "lbl", text: "كلمة مرورك" })) : null,
      h("a", { href: "#", onclick: (ev) => { ev.preventDefault(); m.close(); logout(); } }, tile("out", "var(--red)"), h("span", { class: "lbl", style: { color: "var(--red)" }, text: "تسجيل الخروج" })));
    m = modal("ملفى", h("div", null, list, out), [{ label: "تم" }]);
  }

  async function logout() {
    await PUSH.disable().catch(() => {});
    await api("POST", "/api/admin/logout").catch(() => {});
    S.me = null;
    renderLogin();
  }

  function setActive(hash) {
    document.body.dataset.page = hash.slice(2).split(/[/?]/)[0] || "today";
    [...navEl.querySelectorAll("a"), ...mtabEl.querySelectorAll("a")].forEach((a) => {
      const href = a.getAttribute("href");
      const on = href === "#/" ? hash === "#/" || hash === "" : hash.startsWith(href);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    const inTabs = MTABS.some((x) => (x === "#/" ? hash === "#/" || hash === "" : hash.startsWith(x)));
    const more = mtabEl.querySelector("[data-more]");
    if (inTabs) more.removeAttribute("aria-current"); else more.setAttribute("aria-current", "page");
  }

  // Who is in the café right now: punched in, not out yet. The palace lights one window for each.
  const onDuty = (r) => r.in && !r.out && r.status !== "missing_punch";
  const IN_WORDS = ["المقهى فاضي الحين", "واحد في المقهى الحين", "اثنين في المقهى الحين", "ثلاثة في المقهى الحين", "أربعة في المقهى الحين", "خمسة في المقهى الحين",
    "ستة في المقهى الحين", "سبعة في المقهى الحين", "ثمانية في المقهى الحين", "تسعة في المقهى الحين", "عشرة في المقهى الحين"];
  const inWords = (k) => IN_WORDS[k] || `${k} في المقهى الحين`;
  let sideLit = -1;
  function drawSideNow(d) {
    const k = d.board.filter(onDuty).length;
    if (k === sideLit && sideNow.firstChild) return;     // no repeated animation while nothing changed
    sideLit = k;
    clear(sideNow).append(U.palace(k), h("span", { text: inWords(k) }));
  }

  async function refreshBadges() {
    try {
      const d = await api("GET", "/api/admin/dashboard");
      S.dash = d;
      drawSideNow(d);
      const req = (isSup() ? 0 : d.pending.leaves + d.pending.advances) + d.pending.swaps + (d.pending.corrections || 0) - (held ? 1 : 0);
      const docs = d.alerts.filter((a) => a.kind === "document" && a.level !== "info").length;
      const pay = (d.pending.payroll || []).length;
      for (const [key, val] of [["req", req], ["docs", docs], ["pay", pay], ["more", docs + pay]]) {
        for (const a of [...navEl.querySelectorAll(`[data-badge=${key}]`), ...mtabEl.querySelectorAll(`[data-badge=${key}]`)]) {
          if ((key === "docs" || key === "more") && isSup()) continue;
          const old = a.querySelector(".badge");
          if (old) old.remove();
          if (val) a.appendChild(h("span", { class: "badge", text: val }));
        }
      }
      return d;
    } catch (e) { return null; }
  }

  function head(title, sub, ...actions) {
    return h("div", { class: "page-head" },
      h("div", null, h("h1", { text: title }), sub ? h("p", { text: sub }) : null),
      h("div", { class: "btn-row" }, actions));
  }

  // One choice out of two to four views of the same page.
  function tabs(list, on, pick) {
    const seg = h("div", { class: "seg" + (list.length > 4 ? " long" : ""), role: "group" });
    for (const [k, label, count] of list) {
      seg.appendChild(h("button", { type: "button", "aria-pressed": String(k === on), onclick: (ev) => { [...seg.children].forEach((b) => b.setAttribute("aria-pressed", "false")); ev.currentTarget.setAttribute("aria-pressed", "true"); pick(k); } }, label, count ? h("span", { class: "n", text: count }) : null));
    }
    // more tabs than a phone is wide: they scroll, and the current one is brought into view
    if (list.length > 4) requestAnimationFrame(() => { const b = seg.querySelector("[aria-pressed=true]"); if (b && seg.scrollWidth > seg.clientWidth) b.scrollIntoView({ inline: "center", block: "nearest" }); });
    return seg;
  }

  let lastKey = null;
  document.addEventListener("click", (ev) => { const k = ev.target.closest && ev.target.closest("main [data-key]"); lastKey = k ? k.dataset.key : ev.target.closest && ev.target.closest("dialog") ? lastKey : null; }, true);
  let routeSeq = 0, refreshTimer = null, lastHash = null;
  // quiet: the same page with fresh data (after a save, or the minute refresh). Nothing dims, the place on the page stays.
  async function route(opts) {
    if (!S.me) return;
    if (held && !(opts && opts.quiet)) held.run();
    const seq = ++routeSeq;
    clearInterval(refreshTimer);
    const hash = location.hash || "#/";
    const same = hash === lastHash;
    setActive(hash);
    waiting(true);
    const parts = hash.split("?")[0].slice(2).split("/");
    try {
      await meta();
      await emps();
      if (isSup() && ["payroll", "documents", "device", "settings"].includes(parts[0])) return location.replace("#/");     // an old link: his pages are elsewhere
      const page = { "": pageToday, employees: parts[1] ? pageEmployee : pageEmployees, schedule: pageSchedule,
        attendance: pageAttendance, requests: pageRequests, payroll: parts[1] ? pageRun : pagePayroll,
        documents: pageDocuments, device: pageDevice, settings: pageSettings }[parts[0]] || pageToday;
      const view = await page(parts[1]);
      if (seq !== routeSeq) return;      // a newer navigation started: drop this result
      waiting(false);
      const y = window.scrollY, from = document.activeElement && document.activeElement.closest("[data-key]"), key = landOn || (from && from.dataset.key) || lastKey;
      mainEl.replaceChildren(view);
      mainEl.querySelectorAll(".table-wrap table").forEach((t) => { if (!t.classList.contains("roster") && !t.hasAttribute("data-nocard")) cardify(t); });
      window.scrollTo({ top: same ? y : 0, behavior: "instant" });
      const again = same && key && mainEl.querySelector(`[data-key="${key}"]`);
      if (!same || !document.querySelector("dialog[open]")) (again ? again.querySelector("button, a") || again : mainEl).focus({ preventScroll: true });
      lastHash = hash;
      if (landOn) { const el = mainEl.querySelector(`[data-key="${landOn}"]`); landOn = null; if (el) { el.classList.add("landed"); el.scrollIntoView({ block: "nearest" }); } }
      if (page === pageToday) refreshTimer = setInterval(() => { if (!document.hidden && !document.querySelector("dialog[open]") && !held) route({ quiet: true }); }, 60000);
    } catch (e) {
      waiting(false);
      if (seq !== routeSeq || e.status === 401) return;
      if (same && mainEl.firstChild) { toast(e.message, true); return; }      // keep what is on screen when only the refresh failed
      mainEl.replaceChildren(h("div", { class: "panel empty" }, h("p", { text: e.message }), h("button", { class: "btn", text: "حاول مرة ثانية", onclick: () => route() })));
    }
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden && S.me && (location.hash || "#/") === "#/") route(); });

  // -------------------------------------------------------------- login
  function loginBox(title, sub, form) {
    clear(root).appendChild(h("div", { class: "login" }, U.palace(9), h("div", { class: "login-box" },
      h("h1", null, U.wordmark("login-word", title)), h("p", { text: sub }), form)));
  }
  function renderLogin(msg) {
    const user = input("username", "", { autocomplete: "username", required: true, dir: "ltr", placeholder: "admin" });
    const pass = input("password", "", { type: "password", autocomplete: "current-password", required: true, dir: "ltr", placeholder: "مطلوب" });
    const err = h("div", { class: "err", role: "alert" });
    const form = h("form", null, h("div", { class: "grid" }, field("المستخدم", user), field("كلمة المرور", pass)), err,
      h("button", { class: "btn primary block", type: "submit", text: "دخول" }));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      err.textContent = "";
      try {
        await api("POST", "/api/admin/login", { username: user.value, password: pass.value });
        await boot(); PUSH.sync(true);
      } catch (e) { err.textContent = e.message; }
    });
    loginBox("ملفى", "إدارة الموارد البشرية", form);
    if (msg) toast(msg);
    user.focus();
  }

  function renderChangePassword() {
    const cur = input("current", "", { required: true, type: "password", autocomplete: "current-password", dir: "ltr" });
    const nw = input("new", "", { required: true, type: "password", autocomplete: "new-password", dir: "ltr", minlength: 10, placeholder: "10 أحرف على الأقل" });
    const err = h("div", { class: "err", role: "alert" });
    const form = h("form", null, h("div", { class: "grid" }, field("الحالية", cur), field("الجديدة", nw)), err,
      h("button", { class: "btn primary block", type: "submit", text: "حفظ كلمة المرور" }));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try { await api("POST", "/api/admin/password", { current: cur.value, new: nw.value }); await boot(); }
      catch (e) { err.textContent = e.message; }
    });
    loginBox("غيّر كلمة المرور", "أول دخول: اختر كلمة مرور جديدة", form);
  }

  async function boot() {
    try { S.me = await api("GET", "/api/admin/me"); } catch (e) { return renderLogin(); }
    if (S.me.must_change) return renderChangePassword();
    S.meta = null; S.emps = null; S.shifts = null;
    shell();
    route();
    refreshBadges();
    PUSH.sync();
  }
  window.addEventListener("hashchange", route);

  // -------------------------------------------------------------- today
  const AX_START = 6 * 60, AX_LEN = 21 * 60; // 06:00 → 03:00 next day
  function pos(ts, dayIso) {
    const d0 = U.parseD(dayIso);
    const t = new Date(ts.replace(" ", "T"));
    const mins = (t - d0) / 60000 - AX_START;
    return Math.max(0, Math.min(100, (mins / AX_LEN) * 100));
  }
  // A change that reaches into a closed payroll says what it does to the next one.
  function retroNote(r) {
    const list = r && r.retro ? [].concat(r.retro) : [];
    if (!list.length) return;
    const sum = Math.round(list.reduce((x, y) => x + y.amount, 0) * 100) / 100, who = list.length === 1 && list[0].name ? ` على راتب ${short(list[0].name)}` : "";
    alertBox("هذا اليوم داخل مسير معتمد", `الفرق ${money(Math.abs(sum))} ر.س ${sum > 0 ? "زيادة" : "حسم"}${who}، وبينزل في مسير الدورة الجاية كتسوية. تقدر تشيله من هناك.`, "فهمت", { ok: true });
  }

  // Who is where, right now. Exempt people are not on the floor plan.
  function floorNow(d) {
    const g = { coming: [], gone: [], awaited: [], here: [], later: [], left: [], off: [] };
    for (const r of d.board) {
      if (r.status === "exempt" || r.status === "not_employed" || r.status === "untracked") continue;
      if (r.here) g.here.push(r);
      else if (r.cover && !r.in && !r.out) g.coming.push(r);
      else if (r.status === "absent" || r.status === "not_in_yet") (r.status === "absent" || minsBetween(r.start, d.now) >= 60 ? g.gone : g.awaited).push(r);
      else if (r.in || r.out) g.left.push(r);
      else if (r.status === "upcoming") g.later.push(r);
      else g.off.push(r);
    }
    // someone called in for the same shift answers for the one who did not come
    const covers = d.board.filter((r) => r.cover);
    for (const r of [...g.gone, ...g.awaited]) { const c = covers.findIndex((x) => x.shift_id === r.shift_id); if (c > -1) r.covered_by = covers.splice(c, 1)[0]; }
    return g;
  }
  // The page title is the answer, not the name of the page.
  function floorTitle(d, g) {
    const gone = g.gone.filter((r) => !r.covered_by), wait = g.awaited.filter((r) => !r.covered_by);
    const f = (r) => emp(r.employee_id).gender === "F", nm = (r) => short(r.name);
    const parts = [];
    if (gone.length === 1) parts.push(`${nm(gone[0])} ما ${f(gone[0]) ? "جت" : "جا"}`);
    else if (gone.length) parts.push(gone.length === 2 ? `${andList(gone.map(nm))} ما جوا` : `${gone.length} ما جوا`);
    if (wait.length === 1) parts.push(`${nm(wait[0])} ${f(wait[0]) ? "متأخرة" : "متأخر"} ${plural(minsBetween(wait[0].start, d.now), "دقيقة", "دقيقتين", "دقائق", "دقيقة")}`);
    else if (wait.length) parts.push(`${andList(wait.map(nm))} ما وصلوا للحين`);
    if (parts.length) return parts.join("، و");
    const on = d.board.find((r) => r.start && r.start <= d.now && r.end > d.now);
    if (on) return g.here.length ? inWords(g.here.length) : `شفت ${on.shift_name} مكتمل`;
    const next = g.later.slice().sort((a, b) => (a.start < b.start ? -1 : 1))[0];
    if (next) return `${next.shift_name} يبدأ ${time(next.start)}`;
    return d.board.length ? "خلص دوام اليوم" : "اليوم في ملفى";
  }

  // Someone is missing: who can come instead. One tap puts him on the shift, the second step tells him.
  async function coverSheet(r, day, done) {
    const g = await api("GET", `/api/admin/roster?start=${day}&days=1`);
    const free = g.rows.filter((x) => x.employee_id !== r.employee_id && !x.cells[0].shift_id && !x.cells[0].leave);
    const busy = g.rows.filter((x) => x.employee_id !== r.employee_id && x.cells[0].shift_id && x.cells[0].shift_id !== r.shift_id && !x.cells[0].leave);
    const when = `${r.shift_name}، ${time(r.start)} – ${time(r.end)}`;
    const body = h("div");
    const line = (x, sub, act) => { const p = emp(x.employee_id).phone; return h("div", { class: "pick" }, h("div", { class: "person-id" }, h("b", { text: x.name }), h("small", { text: sub })), h("div", { class: "person-act" }, p ? h("a", { class: "btn plain", href: tel(p), text: "اتصل" }) : null, act)); };
    const pick = async (x) => {
      const saved = await api("POST", "/api/admin/roster", { employee_id: x.employee_id, dates: [day], shift_id: r.shift_id, is_cover: true, note: `تغطية بدل ${r.name}` });
      const e = emp(x.employee_id), link = tell(e, `أهلًا ${short(x.name)}، نحتاجك اليوم تغطي ${when}. ينحسب لك أوفر تايم. تقدر تجي؟`, `Hi ${(e.name_en || x.name).split(" ")[0]}, can you cover today's shift ${enTime(r.start)} – ${enTime(r.end)}? It counts as overtime.`);
      clear(body).append(h("div", { class: "done-step" }, h("span", { class: "yes" }, icon("check")), h("b", { text: `${short(x.name)} يغطي مكان ${short(r.name)}` }), h("p", { class: "muted", text: "نزل في جدوله. للحين ما وصله شي، أرسل له الحين." }),
        link ? h("a", { class: "btn primary block", href: link, target: "_blank", rel: "noopener", text: `أرسل ${li(short(x.name))} بالواتساب` }) : null,
        h("button", { type: "button", class: "btn plain", text: "تراجع عن التغطية", onclick: async () => { await api("POST", "/api/admin/roster", { employee_id: x.employee_id, date: day, mode: "default" }); m.close(); toast("رجع الجدول مثل ما كان"); done(); } })));
      retroNote(saved);
      done();
    };
    body.append(h("p", { class: "lead-in", text: when }),
      free.length ? h("div", { class: "people-list" }, free.map((x) => line(x, "راحته اليوم", h("button", { type: "button", class: "btn", text: "يغطي", onclick: (ev) => { ev.currentTarget.disabled = true; pick(x).catch((e) => toast(e.message, true)); } }))))
        : h("p", { class: "calm", text: "ما فيه أحد راحته اليوم. كلّم واحد من الشفت الثاني يطوّل." }),
      busy.length ? h("h3", { class: "sheet-h", text: "عنده شفت ثاني اليوم" }) : null, busy.length ? h("div", { class: "people-list quiet" }, busy.map((x) => line(x, `${shiftWord(x.cells[0])} ${hoursOf(x.cells[0].start, x.cells[0].end)}`))) : null);
    const m = modal(`مين يغطي مكان ${short(r.name)}؟`, body, []);
  }

  function floorSlab(d, g, refresh) {
    const link = (r) => h("a", { href: `#/employees/${r.employee_id}`, text: r.name });
    const contact = (r) => [r.phone ? h("a", { class: "btn plain sm", href: tel(r.phone), text: "اتصل" }) : null,
      r.phone ? h("a", { class: "btn plain sm", target: "_blank", rel: "noopener", text: "واتساب", href: tell(r, `أهلًا ${short(r.name)}، شفتك بدأ ${time(r.start)} وما وصلت للحين. وينك؟`, `Hi ${(emp(r.employee_id).name_en || r.name).split(" ")[0]}, your shift has started and you have not punched in yet. Are you on your way?`) }) : null];
    let lead = true;
    const alarm = (r, gone) => {
      const main = lead && gone && !r.covered_by; if (main) lead = false;
      if (r.covered_by) return h("div", { class: "missing covered" }, h("div", { class: "person-id" }, link(r), h("small", { text: `ما ${emp(r.employee_id).gender === "F" ? "جت" : "جا"}، ${r.covered_by.here ? "ومكانه" : "وجاي مكانه"} ${short(r.covered_by.name)}` })));
      return h("div", { class: "missing" + (gone ? "" : " soon") }, h("div", { class: "person-id" }, link(r), h("small", { text: `شفته ${r.shift_name} بدأ ${time(r.start)}، قبل ${hm(minsBetween(r.start, d.now))}` })),
        h("div", { class: "person-act" }, h("button", { type: "button", class: "btn sm" + (main ? " lit" : ""), text: "غطّ مكانه", onclick: () => coverSheet(r, d.date, refresh) }), contact(r)));
    };
    const hereFact = (r) => (r.status !== "in_progress" ? `راحته، وصل ${time(r.in)}` : r.cover ? `تغطية، من ${time(r.in)}` : r.late ? `وصل ${time(r.in)}، متأخر ${hm(r.late)}` : `من ${time(r.in)}`);
    const names = (list) => list.map((r, i) => [h("a", { href: `#/employees/${r.employee_id}`, text: short(r.name) }), i < list.length - 1 ? "، " : null]);
    const rest = (label, list) => (list.length ? h("p", null, h("span", { text: label }), " ", names(list)) : null);
    const by = (f) => g.off.filter(f), starts = [...new Set(g.later.map((r) => r.start))].sort();
    return h("section", { class: "slab now-slab", "aria-label": "مين في المقهى الحين" }, U.palace(g.here.length), h("h2", { text: floorTitle(d, g) }),
      g.gone.length + g.awaited.length ? h("div", { class: "now-missing" }, g.gone.map((r) => alarm(r, true)), g.awaited.map((r) => alarm(r, false))) : null,
      g.here.length ? h("ul", { class: "now-here" }, g.here.map((r) => h("li", null, h("span", null, link(r), " ", h("small", { class: r.late ? "late" : null, text: hereFact(r) }))))) : null,
      h("div", { class: "now-rest" }, starts.map((s) => rest(`يبدأ ${time(s)}`, g.later.filter((r) => r.start === s))), rest("انصرف", g.left), rest("إجازة", by((r) => r.status === "leave")),
        rest("راحة", by((r) => r.status === "off" || r.status === "holiday")), rest("غايب بعذر", by((r) => r.status === "excused")), rest("بدون جدول", by((r) => r.status === "unscheduled"))));
  }

  // The actions that fix a day, each with its way back.
  const FIX_NOTE = { missing_out: "نسي يبصم خروج، أُضيف على نهاية الشفت", missing_in: "نسي يبصم دخول، أُضيف على بداية الشفت" };
  async function fixPunch(it, refresh) {
    const ts = it.kind === "missing_out" ? it.end : it.start;
    const res = await api("POST", "/api/admin/punches", { employee_id: it.employee_id, ts, note: FIX_NOTE[it.kind] });
    await refresh();
    toast(`انضافت بصمة ${time(ts)} ${li(short(it.name))}`, false, { undo: async () => { await api("POST", "/api/admin/punches/delete", { employee_id: it.employee_id, ts, note: "تراجع" }); refresh(); } });
    retroNote(res);
  }
  async function markDays(name, items, status, note, refresh) {
    const put = (st, nt) => Promise.all(items.map((it) => api("POST", "/api/admin/attendance/override", { employee_id: it.employee_id, date: it.date, status: st, note: nt })));
    const res = await put(status, note);
    await refresh();
    toast(status === "confirmed" ? `تأكد غياب ${short(name)}، ${nDays(items.length)}` : `تسجل العذر ${li(short(name))}، ${nDays(items.length)}`, false, { undo: async () => { await put("clear", ""); refresh(); } });
    retroNote(res.find((x) => x.retro && x.retro.length));
  }
  async function excuseDays(name, items, refresh) {
    const note = await U.promptBox(`عذر ${short(name)}`, `${items.length === 1 ? "اليوم ينحسب" : "الأيام تنحسب"} له بدون خصم. وش العذر؟`, "", true, "سجّل العذر");
    if (note) await markDays(name, items, "excused", note, refresh);
  }
  // Consecutive days are said once: "الأحد إلى الثلاثاء".
  function daysWord(dates) {
    dates = dates.slice().sort();
    if (dates.length === 1) return dayWord(dates[0], true);
    const run = dates.every((x, i) => !i || U.addDays(dates[i - 1], 1) === x);
    return run && dates.length > 2 ? `${U.dayName(dates[0], true)} إلى ${dayWord(dates[dates.length - 1], true)}` : dates.length === 2 ? (run ? `${U.dayName(dates[0], true)} و${dayWord(dates[1], true)}` : `${dayWord(dates[0], true)} و${dayWord(dates[1], true)}`) : `${nDays(dates.length)} من ${dayWord(dates[0])}`;
  }

  // One list for everything that waits for you. Each line says what, who and when, and carries the one action that closes it.
  function needRow({ key, text, sub, act, open, href, tone }) {
    if (!act && (open || href)) act = chev();
    const label = h("span", { class: "need-text" }, h("b", { text }), sub ? h("small", { class: tone || null, text: sub }) : null);
    return h("li", { class: "need", "data-key": key || null }, href ? h("a", { class: "need-open", href }, label) : open ? h("button", { type: "button", class: "need-open", onclick: open }, label) : h("div", { class: "need-open" }, label), act || null);
  }
  const small = (text, run, cls) => h("button", { type: "button", class: "btn sm " + (cls || ""), text, onclick: async (ev) => { const b = ev.currentTarget; b.disabled = true; try { await run(); } catch (e) { toast(e.message, true); } finally { b.disabled = false; } } });

  function needsCard(d, rv, reqs, refresh) {
    const groups = [];
    const pay = (d.pending.payroll || []).map((x) => needRow({ key: `pay-${x.id}`, text: x.kind === "approve" ? "مسير رواتب ينتظر موافقتك" : "مسير رجع لك بملاحظة", sub: x.kind === "approve" ? "راجعه ووافق، أو رجّعه بملاحظة" : "شوف الملاحظة وعدّل وارفعه من جديد", href: `#/payroll/${x.id}` }));
    if (pay.length) groups.push(["الرواتب", pay]);
    const fixes = [], absent = {};
    for (const it of (rv && rv.items) || []) {
      if (it.request) continue;            // he already sent a request for that day: it is below, once
      if (it.kind === "absent") { (absent[it.employee_id] = absent[it.employee_id] || []).push(it); continue; }
      fixes.push(punchRow(it, refresh));
    }
    for (const items of Object.values(absent)) fixes.push(absentRow(items, refresh));
    if (fixes.length) groups.push(["بصمات وغياب", fixes.slice(0, 6), fixes.length > 6 ? h("details", { class: "rest" }, h("summary", { text: `و${fixes.length - 6} بعد` }), h("ul", null, fixes.slice(6))) : null]);
    if (reqs.length) {
      groups.push(["الطلبات", reqs.slice(0, 3).map((q) => { const t = reqText(q); return needRow({ key: q.key, text: `${short(q.name)}: ${t.what}`, sub: t.when, open: () => openRequest(q, refresh) }); }),
        reqs.length > 3 ? h("a", { class: "more-link", href: "#/requests", text: `كل الطلبات (${reqs.length})` }) : null]);
    }
    const HREF = { missing_docs: "#/documents", pins: "#/device", device: "#/device" };
    const WHAT = { document: (a) => `${S.meta.doc_types[a.doc_type] || "وثيقة"} ${a.days < 0 ? "منتهية" : "تنتهي"}`, contract: (a) => (a.days < 0 ? "انتهى عقده" : "ينتهي عقده"), probation: () => "تنتهي فترة تجربته", settlement: () => "مخالصته ما انصرفت" };
    const docs = d.alerts.filter((a) => !isSup() || ["pins", "device"].includes(a.kind)).map((a) => needRow({
      key: `al-${a.kind}-${a.employee_id || ""}-${a.date || ""}`, tone: a.level === "danger" ? "bad-text" : null, href: a.employee_id ? `#/employees/${a.employee_id}` : HREF[a.kind] || "#/",
      text: WHAT[a.kind] ? `${short(a.name)}: ${WHAT[a.kind](a)}` : a.text,
      sub: !a.date ? "" : a.days < 0 ? `من ${nDays(-a.days)}، ${dayWord(a.date)}` : a.days === 0 ? "اليوم" : `بعد ${nDays(a.days)}، ${dayWord(a.date)}`,
      act: a.kind === "document" && a.days <= 30 ? small("جدّدها", () => documentForm({ employee_id: a.employee_id, doc_type: a.doc_type, renew: true })) : null }));
    if (docs.length) groups.push(["وثائق وعقود", docs.slice(0, 5), docs.length > 5 ? h("a", { class: "more-link", href: "#/documents", text: `كل التنبيهات (${docs.length})` }) : null]);
    const total = pay.length + fixes.length + reqs.length + docs.filter((x) => x.querySelector(".bad-text")).length;
    return h("section", { class: "needs", "aria-label": "يحتاجك" }, h("h2", null, "يحتاجك", total ? h("span", { class: "count tnum", text: total }) : null),
      groups.length ? groups.map(([title, rows, more]) => h("div", { class: "need-group" }, h("h3", { text: title }), h("ul", null, rows), more || null)) : h("p", { class: "calm", text: "ما فيه شي ينتظرك اليوم." }));
  }
  // The same two rows serve Today and the checklist of a payroll.
  function punchRow(it, refresh) {
    const ts = it.kind === "missing_out" ? it.end : it.start;
    return needRow({ key: `fix-${it.employee_id}-${it.date}`, text: `${short(it.name)} ما بصم ${it.kind === "missing_in" ? "دخول" : "خروج"}`,
      sub: [dayWord(it.date, true), it.shift_name, it.in ? `دخل ${time(it.in)}` : it.out ? `خرج ${time(it.out)}` : null].filter(Boolean).join("، "),
      open: () => dayDetail({ employee_id: it.employee_id, name: it.name }, it), act: ts ? small(`${it.kind === "missing_in" ? "دخل" : "خرج"} ${time(ts)}`, () => fixPunch(it, refresh)) : null });
  }
  function absentRow(items, refresh) {
    const it = items[0], days = items.map((x) => x.date);
    return needRow({ key: `abs-${it.employee_id}`, text: `${short(it.name)} ${gone(it.employee_id)} ${items.length > 1 ? nDays(items.length) : ""}`.trim(), sub: daysWord(days), href: `#/attendance?employee=${it.employee_id}`,
      act: h("span", { class: "need-two" }, small("أكّد", () => markDays(it.name, items, "confirmed", "غياب مؤكد", refresh)), small("بعذر", () => excuseDays(it.name, items, refresh), "ghost")) });
  }

  function boardCard(d, g) {
    const axis = h("div", { class: "tl-axis" });
    for (let k = 0; k <= 21; k += 3) {
      const hr = (6 + k) % 24;
      axis.appendChild(h("span", { class: k % 6 ? "minor" : null, style: { right: (k / 21 * 100) + "%" }, text: time(`2000-01-01 ${String(hr).padStart(2, "0")}:00`).replace(":00", "") }));
    }
    const tl = h("div", { class: "tl two" }, h("div", { class: "tl-blank" }), axis);
    const nowPct = pos(d.now, d.date);
    for (const r of [...g.gone, ...g.awaited, ...g.here, ...g.later, ...g.left, ...g.off]) {
      const track = h("div", { class: "tl-track" });
      if (r.start && r.end) {
        const a = pos(r.start, d.date), b = pos(r.end, d.date);
        track.appendChild(h("div", { class: "tl-shift", style: { right: a + "%", width: (b - a) + "%" } }));
        if (r.late && r.in) track.appendChild(h("div", { class: "tl-late", style: { right: a + "%", width: Math.max(0.4, pos(r.in, d.date) - a) + "%" }, title: `تأخير ${hm(r.late)}` }));
      } else track.appendChild(h("span", { class: "tl-word", text: r.status === "leave" ? leaveName(r.leave_type) : "راحة" }));
      if (r.in) {
        const a = pos(r.in, d.date), b = r.out ? pos(r.out, d.date) : g.here.includes(r) ? nowPct : a + 0.6;
        track.appendChild(h("div", { class: "tl-work" + (g.here.includes(r) ? " open" : "") + (r.ot ? " ot" : ""), style: { right: a + "%", width: Math.max(0.6, b - a) + "%" }, title: `${time(r.in)} ← ${r.out ? time(r.out) : "للحين"}` }));
      }
      if (nowPct > 0 && nowPct < 100) track.appendChild(h("div", { class: "tl-now", style: { right: nowPct + "%" } }));
      tl.append(h("div", { class: "tl-name" }, h("a", { href: `#/employees/${r.employee_id}`, text: r.name })), track);
    }
    const key = (c, t) => h("span", null, h("i", { style: { background: c } }), t);
    return h("section", { class: "board", "aria-label": "دوام اليوم بالساعات" }, h("div", { class: "board-head" }, h("h2", { text: "دوام اليوم" }),
      h("div", { class: "board-legend" }, key("var(--fill-2)", "شفته"), key("var(--brand)", "داخل الحين"), key("var(--label)", "داوم"), key("var(--orange)", "تأخير"), key("var(--blue)", "أوفر تايم"))), tl);
  }

  async function pageToday() {
    await shifts();
    const [d0, rv, reqs] = await Promise.all([refreshBadges(), api("GET", "/api/admin/review").catch(() => null), loadRequests(false).catch(() => [])]);
    const d = d0 || await api("GET", "/api/admin/dashboard");
    const view = h("div", { class: "today" });
    const hidden = new Set();      // decided from here and still inside its six seconds
    const draw = () => {
      const g = floorNow(d);
      clear(view).append(head("اليوم في ملفى", `${dayWord(d.date, true)}، ${time(d.now)}`), ...[noticesOffer()].filter(Boolean),
        d.board.length ? floorSlab(d, g, refresh) : h("section", { class: "slab now-slab" }, U.palace(0), h("h2", { text: "أضف أول موظف" }), h("p", { text: "أضف الموظفين وجدولهم، وتشوف هنا مين موجود ومين متأخر." }), h("div", null, h("a", { class: "btn primary", href: "#/employees", text: "الموظفين" }))),
        h("div", { class: "today-grid" }, needsCard(d, rv, reqs.filter((q) => !hidden.has(q.key)), refresh), h("div", { class: "stack" }, d.board.length ? boardCard(d, g) : null, cycleStrip(d))));
    };
    async function refresh(key) {
      if (key === undefined) return route({ quiet: true });
      if (key) hidden.add(key); else hidden.clear();
      draw();
    }
    draw();
    return view;
  }
  // Where the pay cycle stands, with an estimate on request: it takes the server a moment, so it is not worked out every time.
  function cycleStrip(d) {
    if (isSup()) return null;
    const c = d.cycle, out = h("div", { class: "estimate hidden" });
    const btn = h("button", { type: "button", class: "btn sm", text: "كم الرواتب للحين؟", onclick: async () => {
      btn.disabled = true;
      try {
        const x = await api("GET", "/api/admin/dashboard/cycle-estimate");
        clear(out).append(...[["الصافي المتوقع", money(x.net)], ["أوفر تايم", money(x.ot_pay)], ["غياب", x.absent_days ? nDays(x.absent_days) : "ما فيه"], ["تأخير", x.late_minutes ? hm(x.late_minutes) : "ما فيه"]].map(([k, v]) => h("div", null, h("small", { text: k }), h("b", { class: "tnum", text: v }))));
        out.classList.remove("hidden"); btn.remove();
      } catch (e) { toast(e.message, true); btn.disabled = false; }
    } });
    return h("section", { class: "panel" }, h("div", { class: "strip" }, h("div", null, h("h3", { text: `دورة ${MONTH(c.pay_date)}` }), h("p", { class: "small muted", text: `${span(c.start, c.end)}، ${c.days_left > 0 ? `باقي ${nDays(c.days_left)}` : "آخر يوم فيها"}، والصرف ${dayWord(c.pay_date)}` })), btn), out);
  }

  // ---------------------------------------------------------- employees
  function weekSummary(e) {
    const sh = Object.fromEntries((S.shifts || []).map((s) => [s.id, s.name]));
    const offs = WEEK_ORDER.filter((d) => !e.default_week[String(d)]).map((d) => WD[d]);
    const names = [...new Set(Object.values(e.default_week).map((id) => sh[id]).filter(Boolean))];
    return `${names.join(" / ") || "بدون جدول"}${offs.length && offs.length < 7 ? "، راحة " + offs.join(" و") : ""}`;
  }

  // "احمد" finds "أحمد", "فاطمه" finds "فاطمة"
  const plain = (v) => String(v || "").toLowerCase().replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").replace(/[\u064B-\u0652]/g, "");
  async function pageEmployees() {
    await shifts();
    const list = await emps(true);
    let filter = "active";
    const body = h("tbody");
    const search = input("q", "", { type: "search", placeholder: "بحث بالاسم أو الرقم", "aria-label": "بحث" });
    const cols = ["الاسم", "الرقم", "المسمى", "الجنسية", "رقم البصمة", "الجدول", isSup() ? null : "الراتب الشهري"].filter(Boolean);
    function draw() {
      clear(body);
      const q = plain(search.value.trim());
      const rows = list.filter((e) => (filter === "all" || e.status === filter) &&
        (!q || [e.name_ar, e.name_en, e.emp_no, e.device_pin, e.phone].some((v) => plain(v).includes(q))));
      for (const e of rows) {
        body.appendChild(h("tr", { class: "click", onclick: () => { location.hash = `#/employees/${e.id}`; } },
          h("td", null, person(e.name_ar, [h("span", { class: "wide-only", text: e.name_en || "" }), h("span", { class: "phone-only", text: [e.job_title, e.attendance_exempt ? "معفى من البصمة" : weekSummary(e)].filter(Boolean).join("، ") })], e.status === "active" ? null : h("span", { class: "chip", style: { marginInlineStart: "10px" }, text: "منتهية خدمته" }))),
          h("td", { class: "tnum", text: e.emp_no }),
          h("td", { text: e.job_title || "—" }),
          h("td", { text: (e.nationality || (e.is_saudi ? "سعودي" : "—")) }),
          h("td", { class: "tnum" }, e.device_pin || nil()),
          h("td", { text: e.attendance_exempt ? "معفى من البصمة" : weekSummary(e) }),
          isSup() ? null : h("td", { class: "end" }, sar(e.gross))));
      }
      if (!rows.length) body.appendChild(h("tr", null, h("td", { colspan: cols.length, class: "empty", text: list.length ? "ما فيه نتائج" : "ما فيه موظفين. ابدأ بإضافة أول موظف." })));
      cardify(body.closest("table") || h("table"));
    }
    search.addEventListener("input", draw);
    const seg = tabs([["active", "الحاليين"], ["inactive", "منتهية خدمتهم"], ["all", "الكل"]], filter, (k) => { filter = k; draw(); });
    const view = h("div", null,
      head("الموظفين", null,
        isSup() ? null : h("div", { class: "btn-row" }, h("button", { class: "btn", text: "أرسل بيانات الدخول", onclick: () => loginsSheet().catch((er) => toast(er.message, true)) }), h("button", { class: "btn primary", text: "إضافة موظف", onclick: () => employeeForm() }))),
      h("div", { class: "toolbar" }, seg, search),
      h("div", { class: "table-wrap slim" }, h("table", null,
        h("thead", null, h("tr", null, cols.map((t) => h("th", { class: t === "الراتب الشهري" ? "end" : "", text: t })))), body)));
    draw();
    return view;
  }

  async function employeeForm(e) {
    const m = await meta(), sh = await shifts();
    const isNew = !e;
    e = e || { gender: "M", contract_type: "fixed", gosi_system: "new", status: "active", probation_days: 90, default_week: {}, hire_date: U.isoToday(), leave_opening: 0, is_muslim: 1, lang: "ar",
      emp_no: Math.max(1000, ...(S.emps || []).map((x) => Number(x.emp_no)).filter((x) => x > 0 && x < 9000)) + 1 };
    const phonePunch = m.settings.mobile_punch;
    const shiftOpts = [["", "راحة"], ...sh.filter((s) => s.active || Object.values(e.default_week).includes(s.id)).map((s) => [s.id, `${s.name} ${hoursOf(s.start_time, s.end_time)}`])];
    const num_ = (name, v, extra) => input(name, v || "", Object.assign({ type: "number", step: "0.01", min: "0", inputmode: "decimal", placeholder: "0" }, extra || {}));
    const tick = (name, on, text) => h("label", { class: "check" }, h("input", { type: "checkbox", name, checked: !!on }), text);
    const grid = (...x) => h("div", { class: "grid" }, x), part = (title, ...x) => h("fieldset", null, h("legend", { text: title }), x);
    const more = (title, ...x) => h("details", { class: "form-more" }, h("summary", { text: title }), x);

    // nationality decides GOSI and the contract, so it is one choice, not two that can disagree
    const NAT = ["سعودي", "فلبيني", "هندي", "بنغلاديشي", "باكستاني", "مصري", "سوري", "يمني", "سوداني", "نيبالي", "سريلانكي", "إندونيسي", "كيني", "أوغندي", "إثيوبي", "أردني", "لبناني", "مغربي", "تونسي"];
    const was = e.is_saudi ? "سعودي" : e.nationality || "";
    const nat = select("nationality", [["", "اختر"], ...NAT.map((x) => [x, x]), ...(was && !NAT.includes(was) ? [[was, was]] : []), ["other", "جنسية ثانية"]], was);
    const natText = input("nationality_other", "", { placeholder: "اكتبها" }), natRow = field("الجنسية بالكتابة", natText);
    const gosi = select("gosi_system", [["legacy", "النظام السابق (مسجل قبل 3 يوليو 2024)"], ["new", "النظام الجديد (أول تسجيل من 3 يوليو 2024)"], ["none", "غير مشترك"]], e.gosi_system), gosiRow = field("نظام التأمينات", gosi);
    const contract = select("contract_type", [["fixed", "محدد المدة"], ["indefinite", "غير محدد المدة"]], e.contract_type);
    const cEnd = input("contract_end", e.contract_end, { type: "date" }), cEndRow = field("نهاية العقد", cEnd);
    const exempt = tick("attendance_exempt", e.attendance_exempt, "مدير معفى من البصمة: ما ينحسب عليه غياب ولا تأخير ولا أوفر تايم");
    // the salary and the schedule start on a day of their own; it is asked only when they change
    const pay = [["basic", "الأساسي"], ["housing", "بدل السكن"], ["transport", "بدل النقل"], ["other_allowance", "بدلات أخرى"]].map(([k, t]) => { const x = num_(k, e[k]); x.dataset.k = k; return [x, field(t, x)]; });
    const payFrom = input("salary_effective", U.isoToday(), { type: "date" }), payRow = field("الراتب الجديد يبدأ من", payFrom, "الأيام قبله تنحسب بالراتب القديم");
    const weekSel = WEEK_ORDER.map((d) => { const x = select("wk_" + d, shiftOpts, e.default_week[String(d)] || ""); x.dataset.d = d; return x; });
    const weekFrom = input("week_effective", U.addDays(U.isoToday(), 1), { type: "date" }), weekRow = field("الجدول الجديد يبدأ من", weekFrom, "الأيام قبله تبقى على جدوله القديم. لو تصحح جدول كان غلط، حط أول يوم صحيح");
    const total = h("p", { class: "group-note" });
    const sync = () => {
      const sa = nat.value === "سعودي";
      natRow.classList.toggle("hidden", nat.value !== "other"); gosiRow.classList.toggle("hidden", !sa);
      if (!sa) contract.value = "fixed"; contract.disabled = !sa;
      cEndRow.classList.toggle("hidden", contract.value !== "fixed");
      payRow.classList.toggle("hidden", isNew || pay.every(([x]) => Number(x.value || 0) === Number(e[x.dataset.k] || 0)));
      weekRow.classList.toggle("hidden", isNew || weekSel.every((x) => String(x.value || "") === String(e.default_week[x.dataset.d] || "")));
      const g = pay.reduce((s, [x]) => s + Number(x.value || 0), 0);
      total.textContent = g ? `الإجمالي ${money(g)} ر.س في الشهر، ${money(g / Number(m.settings.day_divisor))} في اليوم` : "";
    };
    const same = h("button", { type: "button", class: "btn sm", text: "كل الأيام نفس الأحد", onclick: () => { weekSel.slice(1).forEach((x) => { x.value = weekSel[0].value; }); sync(); } });
    const form = h("form", null,
      part("مين هو", grid(
        field("رقم الموظف", input("emp_no", e.emp_no, { required: true, dir: "ltr" })),
        field("الاسم بالعربي", input("name_ar", e.name_ar, { required: true })), field("الاسم بالإنجليزي", input("name_en", e.name_en, { dir: "ltr" })),
        field("الجوال", input("phone", e.phone, { type: "tel", dir: "ltr", placeholder: "05xxxxxxxx" }), "يدخل فيه موقع الموظفين، ونرسل له عليه واتساب"),
        field("المسمى الوظيفي", input("job_title", e.job_title, { placeholder: "باريستا" })), field("المسمى بالإنجليزي", input("job_title_en", e.job_title_en, { dir: "ltr", placeholder: "Barista" })),
        field("الجنسية", nat), natRow, field("رقم الهوية أو الإقامة", input("id_number", e.id_number, { dir: "ltr", inputmode: "numeric" })),
        field("الجنس", select("gender", [["M", "ذكر"], ["F", "أنثى"]], e.gender)), field("لغته في موقع الموظفين", select("lang", [["ar", "العربية"], ["en", "English"]], e.lang || "ar")))),
      part("العقد", grid(field("تاريخ المباشرة", input("hire_date", e.hire_date, { type: "date", required: true })), field("نوع العقد", contract, "عقد غير السعودي يكون محدد المدة (المادة 37)"), cEndRow)),
      part("الراتب", grid(pay.map((x) => x[1]), payRow, gosiRow, field("البنك", input("bank", e.bank)), field("الآيبان", input("iban", e.iban, { dir: "ltr", placeholder: "SA…" }))), total),
      part("جدوله الأسبوعي", grid(weekSel.map((x, i) => field(WD[WEEK_ORDER[i]], x)), weekRow), h("div", { class: "btn-row", style: { marginTop: "10px" } }, same)),
      part("البصمة", grid(field("رقم البصمة في الجهاز", input("device_pin", e.device_pin, { dir: "ltr", inputmode: "numeric" }), phonePunch ? "اختياري: يقدر يبصم من جواله" : "نفس الرقم المسجل له في جهاز البصمة"),
        tick("mobile_punch", e.mobile_punch !== 0 && e.mobile_punch !== false, phonePunch ? "يبصم من جواله داخل المقهى" : "يبصم من جواله (لما تفعّلها من الإعدادات)"), exempt)),
      more("تفاصيل أكثر", grid(field("القسم", input("department", e.department)), field("البريد", input("email", e.email, { type: "email", dir: "ltr" })),
        field("فترة التجربة (يوم)", input("probation_days", e.probation_days, { type: "number", min: 0, max: 180 }), "الحد الأعلى 180 يوم (المادة 53)"),
        field("رصيد إجازة من قبل النظام", input("leave_opening", e.leave_opening || "", { type: "number", step: "0.5", placeholder: "0" })), field("الرصيد كما في", input("leave_opening_date", e.leave_opening_date, { type: "date" }), "يبدأ الاستحقاق من هذا التاريخ"),
        tick("is_muslim", e.is_muslim !== 0 && e.is_muslim !== false, "مسلم، وتنطبق عليه ساعات رمضان المخفضة (المادة 98)"),
        isNew ? null : field("الحالة", select("status", [["active", "يشتغل عندنا"], ["inactive", "انتهت خدمته"]], e.status)), isNew ? null : field("آخر يوم عمل", input("end_date", e.end_date, { type: "date" }), "إنهاء الخدمة يكون من «المزيد» في ملفه، وهناك تطلع مخالصته")),
        h("label", { class: "field", style: { marginTop: "14px" } }, h("span", { text: "ملاحظات لك أنت" }), h("textarea", { name: "notes", text: e.notes || "" }))));
    form.addEventListener("input", sync); form.addEventListener("change", sync); sync();
    modal(isNew ? "موظف جديد" : `بيانات ${e.name_ar}`, form, [
      { label: isNew ? "أضف الموظف" : "احفظ", kind: "primary", run: async () => {
        const d = formData(form), wk = {};
        WEEK_ORDER.forEach((day) => { if (d["wk_" + day]) wk[String(day)] = Number(d["wk_" + day]); delete d["wk_" + day]; });
        d.default_week = wk; d.contract_type = contract.value;
        if (d.nationality === "other") d.nationality = natText.value.trim();
        delete d.nationality_other;
        const stop = (name, text) => { const el = form.querySelector(`[name="${name}"]`); for (let x = el.closest("details"); x; x = null) x.open = true; el.focus(); throw new Error(text); };
        if (isNew && !d.name_ar.trim()) stop("name_ar", "اكتب اسمه بالعربي");
        if (isNew && !d.nationality) { nat.focus(); throw new Error("اختر الجنسية"); }
        if (isNew && !(Number(d.basic) > 0)) stop("basic", "اكتب راتبه الأساسي");
        if (isNew && !d.attendance_exempt && !Object.keys(wk).length) stop("wk_6", "حدد شفته في الجدول، وأيام راحته خلها راحة");
        d.is_saudi = d.nationality === "سعودي";
        if (d.contract_type !== "fixed") d.contract_end = "";
        if (payRow.classList.contains("hidden")) delete d.salary_effective;
        if (weekRow.classList.contains("hidden")) delete d.week_effective;
        if (isNew) {
          const r = await api("POST", "/api/admin/employees", d);
          await emps(true); route({ quiet: true });
          setTimeout(() => onboarding(Object.assign({ id: r.id }, d), r), 250);
        } else {
          const r = await api("PUT", `/api/admin/employees/${e.id}`, d);
          await emps(true); route({ quiet: true }); toast("انحفظت البيانات"); retroNote(r);
        }
      } }, { label: "إلغاء" }], { wide: true });
  }

  // The link carries his number and the language of the message, so he only types the PIN.
  function pinMessage(e, pin, lang) {
    const link = `${location.origin}/#id=${encodeURIComponent(e.emp_no)}${lang === "en" ? "&en" : ""}`;
    return lang === "en" ? `Hi ${(e.name_en || e.name_ar).split(" ")[0]}, here is your sign-in for the Malfa staff site:\n${link}\n\nEmployee no.: ${e.emp_no}\nTemporary PIN: ${pin}\n\nOpen the link and type the PIN, then choose your own. Do not share it.`
      : `أهلًا ${short(e.name_ar)}، هذا دخولك لموقع موظفي ملفى:\n${link}\n\nرقم الموظف: ${e.emp_no}\nالرمز المؤقت: ${pin}\n\nافتح الرابط واكتب الرمز، وبعدها اختر رمزك بنفسك. لا ترسله لأحد.`;
  }

  // After adding someone: everything needed before their first shift, in one place.
  function onboarding(e, r) {
    const msg = pinMessage(e, r.pin, e.lang), wa = waAny(e.phone, msg), phone = S.meta.settings.mobile_punch && e.mobile_punch;
    const step = (title, text, ...acts) => h("li", { class: "need" }, h("div", { class: "need-open" }, h("span", { class: "need-text" }, h("b", { text: title }), h("small", null, text))), acts);
    const push = (dv) => small(`أضفه في ${dv.name}`, async () => { await api("POST", `/api/admin/devices/${dv.id}/command`, { action: "push_user", employee_id: e.id }); toast("انرسل للجهاز، بيظهر فيه خلال دقيقة"); });
    modal(`${e.name_ar} جاهز`, h("div", null, h("div", { class: "needs" }, h("ul", null,
      step("أرسل له دخوله", ["رقمه ", h("span", { class: "copy", text: e.emp_no }), " ورمزه المؤقت ", h("span", { class: "copy", text: r.pin })], wa ? h("a", { class: "btn sm primary", href: wa, target: "_blank", rel: "noopener", text: "واتساب" }) : null, small("نسخ", () => copy(msg))),
      phone && !e.device_pin ? step("بصمته من جواله", "يبصم من موقع الموظفين داخل المقهى، ما يحتاج جهاز.")
        : step("سجّله في جهاز البصمة", e.device_pin ? `رقمه في الجهاز ${e.device_pin}. بعدها: إدارة المستخدمين ← رقمه ← بصمة الإصبع، 3 مرات.` : "حدد رقم البصمة في بياناته أول.", e.device_pin ? (r.devices || []).map(push) : null),
      step("أضف وثائقه", e.is_saudi ? "الشهادة الصحية والعقد." : "الإقامة والشهادة الصحية والتأمين الطبي والعقد.", small("أضف وثيقة", async () => documentForm({ employee_id: e.id, doc_type: "health_card" })))))),
    [{ label: "افتح ملفه", kind: "primary", run: () => { location.hash = `#/employees/${e.id}`; } }, { label: "تم" }], { guard: false });
  }

  // His number and PIN, ready to send: WhatsApp or SMS opens on his own chat with the message written.
  function showPin(e, pin) {
    const out = h("p", { class: "msg-preview" }), acts = h("div", { class: "btn-row" }), num = h("div"); let lang = e.lang === "en" ? "en" : "ar";
    const draw = () => {
      const msg = pinMessage(e, pin, lang), to = tel(e.phone);
      out.textContent = msg; out.dir = lang === "en" ? "ltr" : "rtl";
      clear(acts).append(...[h("a", { class: "btn primary", href: waAny(e.phone, msg), target: "_blank", rel: "noopener", text: "أرسله بالواتساب" }), to ? h("a", { class: "btn", href: `${to.replace("tel:", "sms:")}?&body=${encodeURIComponent(msg)}`, text: "رسالة SMS" }) : null,
        h("button", { type: "button", class: "btn", text: "نسخ", onclick: () => copy(msg) })].filter(Boolean));
    };
    // No number saved: it can be typed here, and the chat opens on him from then on.
    if (!e.phone) {
      const inp = input("phone", "", { type: "tel", inputmode: "tel", dir: "ltr", placeholder: "05xxxxxxxx", autocomplete: "off" });
      const save = async () => {
        const v = inp.value.replace(/[٠-٩]/g, (c) => "٠١٢٣٤٥٦٧٨٩".indexOf(c)).replace(/[^\d+]/g, "");
        if (v.replace(/\D/g, "").length < 9) return inp.focus();
        await api("PUT", `/api/admin/employees/${e.id}`, { phone: v }); e.phone = v; clear(num); draw(); toast(`انحفظ جوال ${short(e.name_ar)}`);
      };
      num.append(h("div", { class: "phone-row" }, field("جواله، ما هو مسجل", inp), small("احفظ", save)), h("p", { class: "group-note", text: "بدون رقم، الواتساب يخليك تختاره من جهات اتصالك." }));
    }
    draw();
    modal(`دخول ${short(e.name_ar)}`, h("div", null, h("div", { class: "toolbar" }, tabs([["ar", "بالعربي"], ["en", "بالإنجليزي"]], lang, (v) => { lang = v; draw(); })), out, num, acts, h("p", { class: "group-note", text: "الرمز ما يظهر مرة ثانية. لو ضاع أرسل له غيره." })), [], { closeLabel: "تم" });
  }
  // A new temporary PIN for one person. Whoever already uses the site is signed out by it, so that is asked first.
  async function sendLogin(e, after) {
    if (!e.must_change_pin && e.has_pin && !await U.confirmBox(`رمز جديد ${li(short(e.name_ar))}`, "هو يستخدم الموقع الحين. رمزه الحالي يتوقف ويطلع من جواله، ويدخل بالرمز الجديد.", "أصدر رمز")) return;
    const r = await api("POST", `/api/admin/employees/${e.id}/reset-pin`);
    Object.assign(e, { must_change_pin: 1, has_pin: true, pin_issued_at: `${U.isoToday()} 00:00:00` });
    if (after) after();
    showPin(e, r.pin);
  }
  // Everybody's sign-in in one list: who has not used the site yet comes first.
  async function loginsSheet() {
    const list = (await emps(true)).filter((e) => e.status === "active"), ul = h("ul"), lead = h("p", { class: "lead-in" });
    const draw = () => {
      const out = list.filter((e) => e.must_change_pin || !e.has_pin);
      lead.textContent = out.length ? `${nEmp(out.length)} ${out.length === 1 ? "ما دخل" : "ما دخلوا"} الموقع للحين. اضغط أرسل، وتطلع لك رسالة فيها الرقم والرمز جاهزة للواتساب.` : "كل الموظفين دخلوا الموقع.";
      clear(ul).append(...[...out, ...list.filter((e) => !out.includes(e))].map((e) => {
        const waits = out.includes(e), send = () => sendLogin(e, draw);
        return needRow({ text: e.name_ar, sub: [`رقمه ${e.emp_no}`, !waits ? "يستخدم الموقع" : e.pin_issued_at ? `طلع له رمز ${e.pin_issued_at.slice(0, 10) === U.isoToday() ? "اليوم" : dayWord(e.pin_issued_at.slice(0, 10))} وما دخل للحين` : "ما دخل للحين", e.phone ? "" : "ما له جوال مسجل"].filter(Boolean).join("، "),
          act: small(!waits ? "رمز جديد" : e.pin_issued_at ? "أرسل غيره" : "أرسل", send, waits ? "" : "ghost") });
      }));
    };
    draw();
    modal("بيانات دخول الموظفين", h("div", null, lead, h("div", { class: "needs" }, ul)), [], { closeLabel: "تم" });
  }

  // ---------------------------------------------------- printable documents
  function settlementDoc(r) {
    const e = r.employee, en = U.dateEn;
    const tr = (ar, eng, v, strong) => { const c = strong ? "th" : "td"; return h("tr", null, h(c, { text: ar }), h(c, { class: "mid num", text: v }), h(c, { class: "en", text: eng })); };
    const amt = (v) => (v < 0 ? "−" : "") + money(Math.abs(v));
    return h("div", { class: "doc-print" }, r.approved ? null : h("div", { class: "draft-mark", text: "مسودة غير معتمدة / DRAFT" }), U.docHead("مخالصة نهائية", "Final Settlement", { ar: r.company_ar, en: r.company_en }),
      h("table", { class: "three" }, h("tbody", null,
        tr("الموظف", "Employee", `${e.name_ar}${e.name_en ? " / " + e.name_en : ""}`), tr("رقم الموظف", "Employee no.", e.emp_no), tr("رقم الهوية أو الإقامة", "ID / Iqama no.", e.id_number || "—"), tr("تاريخ المباشرة", "Start date", en(e.hire_date)),
        tr("آخر يوم عمل", "Last working day", en(r.end_date)), tr(r.reason_ar, r.reason_en, ""), tr("الأجر الشهري الأخير", "Last monthly wage (SAR)", money(r.wage)))),
      h("h3", { style: { margin: "18px 0 6px" }, text: "المستحقات والحسميات / Entitlements and deductions (SAR)" }),
      h("table", { class: "three" }, h("tbody", null,
        r.salary_rows.map((x) => tr(x.label, x.label_en || (x.advance ? "Advance balance" : "Correction for an earlier cycle"), amt(x.amount))),
        r.cycle.already_paid ? tr(`راتب دورة ${date(r.cycle.end)} انصرف في المسير`, `Salary for the cycle ending ${en(r.cycle.end)} was paid in payroll`, "—") : null,
        tr(`مكافأة نهاية الخدمة، ${n(r.eos.years)} سنة (${r.eos.rule})`, `End-of-service award, ${n(r.eos.years)} years`, amt(r.eos.award)), tr(`رصيد الإجازة ${n(r.leave_balance)} يوم (المادة 111)`, `Unused leave, ${n(r.leave_balance)} days`, amt(r.leave_compensation)),
        r.notice_pay ? tr("تعويض مهلة الإشعار (المادة 76)", "Pay in lieu of notice", amt(r.notice_pay)) : null, r.art77 ? tr("تعويض المادة 77", "Compensation (Article 77)", amt(r.art77)) : null,
        tr("الصافي المستحق", "Net amount due", amt(r.total), true))),
      h("div", { class: "bi", style: { marginTop: "16px" } },
        h("div", null, h("p", { text: `تُصرف قبل ${date(r.pay_by)} (المادة 88).` }), h("p", { text: `أقر أنا ${e.name_ar} باستلامي المبلغ المذكور أعلاه، وهو كامل مستحقاتي عن فترة عملي لدى ${r.company_ar}.` })),
        h("div", null, h("p", { text: `Payable by ${en(r.pay_by)}.` }), h("p", { text: `I, ${e.name_en || e.name_ar}, confirm that I received the amount above, and that it is everything due to me for my work with ${r.company_en}.` }))),
      h("div", { class: "sign" }, h("div", { text: "توقيع الموظف والتاريخ / Employee signature and date" }), h("div", { text: "توقيع صاحب العمل والختم / Employer signature and stamp" })));
  }
  function serviceCertDoc(e, endDate, company) {
    return h("div", { class: "doc-print" }, U.docHead("شهادة خدمة", "Certificate of Service", company),
      h("div", { class: "bi" },
        h("div", null, h("p", { text: `تشهد ${company.ar} بأن ${e.name_ar}${e.nationality ? `، ${e.nationality} الجنسية` : ""}${e.id_number ? `، رقم الهوية أو الإقامة ${e.id_number}` : ""}، عمل لديها${e.job_title ? ` بوظيفة ${e.job_title}` : ""} من ${U.dateAr(e.hire_date)} إلى ${U.dateAr(endDate)}.` }),
          h("p", { text: "أُعطيت له هذه الشهادة بناءً على طلبه ودون مقابل (المادة 64)." })),
        h("div", null, h("p", { text: `${company.en} certifies that ${e.name_en || e.name_ar}${e.id_number ? `, ID ${e.id_number}` : ""}, worked with us${e.job_title_en ? ` as ${e.job_title_en}` : ""} from ${U.dateEn(e.hire_date)} to ${U.dateEn(endDate)}.` }),
          h("p", { text: "This certificate is issued at the employee's request, free of charge." }))),
      h("p", { class: "doc-date" }, `التاريخ ${U.dateAr(U.isoToday())}`, h("span", { dir: "ltr", text: `Date ${U.dateEn(U.isoToday())}` })), U.docSign("", "صاحب العمل والختم / Authorized signature"));
  }

  // Ending a service: the day, the reason, what it comes to, then one approval that stores the paper, closes the advances and keeps him out of the payroll.
  async function settlementSheet(e) {
    const m = await meta();
    if (e.settlement) return settlementView(e);
    const endIn = input("end_date", e.end_date || U.isoToday(), { type: "date", min: e.hire_date }), reason = select("reason", [["", "اختر السبب"], ...Object.entries(m.end_reasons).map(([k, v]) => [k, v.ar])], "");
    const notice = input("notice_pay", "", { type: "number", step: "0.01", min: 0, inputmode: "decimal", placeholder: "0" }), art77 = input("art77", "", { type: "number", step: "0.01", min: 0, inputmode: "decimal", placeholder: "0" });
    const noticeRow = field("تعويض مهلة الإشعار", notice, "إذا انتهى العقد بدون إشعار 30 أو 60 يوم (المادتين 75 و76)"), art77Row = field("تعويض المادة 77", art77);
    const out = h("div"), foot = h("div", { class: "result-line" });
    let last = null, seq = 0;
    const paint = () => {
      const r = last; clear(out); clear(foot);
      foot.append(h("span", { text: "المستحق له" }), h("b", { class: "num", text: r ? money(r.total) : "—" }));
      if (!r) return;
      const line = (label, v) => h("div", { class: "check" }, h("span", { text: label }), h("b", { class: "num" + (v < 0 ? " bad-text" : ""), text: (v < 0 ? "−" : "") + money(Math.abs(v)) }));
      const left = r.contract_left, warn = [];
      if (r.blocked) warn.push(["bad", r.blocked]);      // said once, above the figures; the button only points at it
      if (left && r.reason === "contract_end") warn.push(["warn", `عقده ينتهي ${dayWord(left.until)}، يعني باقي ${nDays(left.days)}. متأكد إن السبب انتهاء المدة؟`]);
      if (r.art77_estimate) warn.push(["bad", `العقد باقي عليه ${n(left.months)} شهر. إذا ما فيه سبب مشروع للإنهاء، وما في العقد تعويض محدد، قد يستحق أجر المدة الباقية: تقريبًا ${money(r.art77_estimate)} ر.س (المادة 77). راجع مستشار قبل ما تبلّغه.`]);
      if (r.end_date > (S.me.today || U.isoToday())) warn.push(["warn", "آخر يوم لسه ما جا، فأيامه الباقية محسوبة كأنه داوم فيها."]);
      const rows = [...r.salary_rows.map((x) => line(x.label.replace(/\s*\(\d{4}.*\)/, ""), x.amount)), line(`مكافأة نهاية الخدمة، ${n(r.eos.years)} سنة`, r.eos.award), line(`رصيد الإجازة، ${n(r.leave_balance)} يوم`, r.leave_compensation),
        r.notice_pay ? line("تعويض مهلة الإشعار", r.notice_pay) : null, r.art77 ? line("تعويض المادة 77", r.art77) : null].filter(Boolean);
      out.append(...warn.map(([tone, text]) => h("p", { class: tone === "bad" ? "sheet-err" : "warn-note", text })), h("h3", { class: "sheet-h", text: "وش له" }), h("div", { class: "grid" }, rows),
        h("p", { class: "group-note", text: `${r.eos.rule}. تنصرف قبل ${dayWord(r.pay_by)} (خلال ${r.pay_by_days} يوم، المادة 88).${r.cycle.already_paid ? ` راتب دورته انصرف في مسير ${dayWord(r.cycle.end)}.` : ""}` }));
    };
    async function calc() {
      const my = ++seq, fixed = e.contract_type === "fixed";
      noticeRow.classList.toggle("hidden", fixed || !reason.value); art77Row.classList.toggle("hidden", !(fixed && reason.value === "employer_termination"));
      if (!reason.value || !endIn.value) { last = null; return paint(); }
      const r = await api("GET", `/api/admin/employees/${e.id}/settlement?end_date=${endIn.value}&reason=${reason.value}&notice_pay=${fixed ? 0 : notice.value || 0}&art77=${art77Row.classList.contains("hidden") ? 0 : art77.value || 0}`);
      if (my === seq) { last = r; paint(); }
    }
    [endIn, reason, notice, art77].forEach((x) => x.addEventListener("change", () => calc().catch((er) => toast(er.message, true))));
    await calc();
    const need = () => { if (!last) { reason.focus(); throw new Error("اختر سبب انتهاء الخدمة"); } };
    modal(`مخالصة ${e.name_ar}`, h("div", null, h("div", { class: "grid" }, field("آخر يوم عمل", endIn), field("سبب انتهاء الخدمة", reason), noticeRow, art77Row), out), [
      { label: "اعتمد المخالصة", kind: "primary", run: async () => {
        need();
        if (last.blocked) { out.firstChild.scrollIntoView({ block: "center" }); return false; }
        if (!await U.confirmBox(`تعتمد مخالصة ${short(e.name_ar)}؟`, `${money(last.total)} ر.س. تتسكر سلفه، وما ينزل له راتب لهذه الدورة في المسير، وبعد آخر يوم ينقفل دخوله للموقع.`, "اعتمد")) return false;
        await api("POST", `/api/admin/employees/${e.id}/settlement`, { end_date: last.end_date, reason: last.reason, notice_pay: last.notice_pay, art77: last.art77, total: last.total });
        await emps(true); await route({ quiet: true }); refreshBadges();
        const x = await api("GET", `/api/admin/employees/${e.id}`); setTimeout(() => settlementView(x), 200);
      } },
      { label: "اطبع مسودة", run: () => { need(); U.printNode(settlementDoc(last)); return false; } }, { label: "إلغاء" }], { foot, wide: true });
  }
  async function settlementView(e) {
    const r = await api("GET", `/api/admin/employees/${e.id}/settlement`), a = r.approved, d0 = (ts) => dayWord(ts.slice(0, 10));
    const run = (path, msg) => async () => { await api("POST", `/api/admin/settlements/${a.id}/${path}`, {}); await emps(true); await route({ quiet: true }); refreshBadges(); toast(msg); };
    modal(`مخالصة ${e.name_ar}`, h("div", null, h("div", { class: "grid" }, [["المستحق له", `${money(r.total)} ر.س`], ["آخر يوم", dayWord(r.end_date)], ["السبب", r.reason_ar], ["اعتمدها", `${short(a.created_by_name || "")}، ${d0(a.created_at)}`], ["الصرف", a.paid_at ? `انصرفت ${d0(a.paid_at)}` : `لازم قبل ${dayWord(r.pay_by)}`]].map(([k, v]) => h("div", { class: "check" }, h("span", { text: k }), h("b", { text: v }))))),
    [a.paid_at ? null : { label: "انصرفت له", kind: "primary", run: run("paid", "تسجل صرف المخالصة") }, { label: "اطبع المخالصة", run: () => { U.printNode(settlementDoc(r)); return false; } },
      { label: "شهادة خدمة", run: () => { U.printNode(serviceCertDoc(e, r.end_date, { ar: r.company_ar, en: r.company_en })); return false; } },
      a.paid_at ? null : { label: "إلغاء المخالصة", kind: "danger", run: async () => { if (!await U.confirmBox("إلغاء المخالصة", "ترجع سلفه وراتبه مثل ما كانت. استخدمها إذا اعتمدتها بالغلط، وعدّل حالته من بياناته.", "الغِها", true)) return false; await run("cancel", "انلغت المخالصة")(); } }], { guard: false, closeLabel: "إغلاق" });
  }

  async function pageEmployee(id) {
    await shifts();
    const [e, m] = await Promise.all([api("GET", `/api/admin/employees/${id}`), meta()]);
    const lb = e.leave, full = !isSup(), today = S.me.today || U.isoToday(), wa = waLink(e.phone, e.lang === "en" ? `Hi ${(e.name_en || e.name_ar).split(" ")[0]}, ` : `أهلًا ${short(e.name_ar)}، `);
    const kv = (rows) => h("dl", { class: "kv" }, rows.filter(Boolean).map(([k, v, cls]) => [h("dt", { text: k }), h("dd", { class: cls || null }, v)]));
    const panel = (title, action, ...body) => h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: title }), action || null), body);
    const rows = (list, empty) => (list.length ? h("ul", { class: "rows" }, list) : h("p", { class: "calm", text: empty }));
    const missing = (t) => h("span", { class: "muted", text: t });
    const cancelNext = (kind, text) => small("الغِه", async () => { await api("POST", `/api/admin/employees/${e.id}/cancel-change`, { kind }); await emps(true); await route({ quiet: true }); toast(text); }, "ghost");

    // documents: the newest of each kind; older ones are folded
    const docRow = (d) => {
      const left = d.expiry_date ? Math.round((U.parseD(d.expiry_date) - U.parseD(today)) / 864e5) : null, soon = left !== null && left <= 60 && !d.old;
      return needRow({ text: m.doc_types[d.doc_type] || d.doc_type, tone: !d.old && left !== null && left < 0 ? "bad-text" : soon ? "warn-text" : null, open: () => documentForm(d),
        sub: [d.number, left === null ? "بدون تاريخ انتهاء" : left < 0 ? `انتهت ${dayWord(d.expiry_date)}` : `تنتهي ${dayWord(d.expiry_date)}${soon ? `، ${left ? `بعد ${nDays(left)}` : "اليوم"}` : ""}`].filter(Boolean).join("، "),
        act: h("span", { class: "need-two" }, d.file_name ? h("a", { class: "btn sm ghost", href: `/api/admin/documents/${d.id}/file`, target: "_blank", rel: "noopener", text: "الملف" }) : null, soon ? small("جدّدها", async () => documentForm({ employee_id: e.id, doc_type: d.doc_type, renew: true })) : null) });
    };
    const docs = e.documents.filter((d) => !d.old), old = e.documents.filter((d) => d.old);
    const live = e.advances.filter((a) => a.status === "approved" && a.balance > 0), pastAdv = e.advances.filter((a) => !live.includes(a));
    const advRow = (a) => needRow({ text: `سلفة ${money(a.approved_amount || a.amount)}`, sub: a.status === "approved" ? `القسط ${money(a.monthly_installment || 0)}، يبقى عليه ${money(a.balance)}` : (REQ_ST[a.status] || [a.status])[0], act: a.status === "approved" && a.balance > 0 ? small("عدّلها", async () => advanceSheet(a, e)) : null });
    const lvRow = (l) => needRow({ text: `${leaveName(l.leave_type)}، ${nDays(l.days)}`, sub: `${span(l.start_date, l.end_date)}، ${(REQ_ST[l.status] || [l.status])[0]}`, tone: l.status === "rejected" ? "bad-text" : null });
    const fold = (title, list) => (list.length ? h("details", { class: "rest" }, h("summary", { text: title }), h("ul", { class: "rows" }, list)) : null);
    const hist = (e.salary_history || []).filter((x) => x.effective_date <= today);
    const st = e.settlement;

    const more = U.menu([
      full && e.status === "active" ? { label: "أرسل له رمز دخول جديد", run: () => sendLogin(e, () => route({ quiet: true })).catch((er) => toast(er.message, true)) } : null,
      full ? { label: "تعريف بالراتب", run: async () => { U.printNode(U.salaryDoc(await api("GET", `/api/admin/employees/${e.id}/certificate`))); } } : null,
      full ? { label: st ? "المخالصة" : "إنهاء الخدمة والمخالصة", run: () => settlementSheet(e).catch((er) => toast(er.message, true)), danger: !st } : null]);
    return h("div", null,
      h("a", { href: "#/employees", class: "back" }, icon("chev", "ico back"), "الموظفين"),
      h("div", { class: "profile-head" }, h("div", { class: "who" }, h("div", { class: "avatar", "aria-hidden": "true", text: e.name_ar.slice(0, 1) }),
        h("div", null, h("h1", { text: e.name_ar }), h("p", { text: [e.job_title, `رقم ${e.emp_no}`, e.status === "active" ? null : "منتهية خدمته"].filter(Boolean).join("، ") }), e.health_expired ? h("span", { class: "chip bad", text: "شهادته الصحية منتهية" }) : null)),
      h("div", { class: "btn-row" }, e.phone ? h("a", { class: "btn", href: tel(e.phone), text: "اتصل" }) : null, wa ? h("a", { class: "btn", href: wa, target: "_blank", rel: "noopener", text: "واتساب" }) : null,
        full ? h("button", { class: "btn", text: "عدّل بياناته", onclick: () => employeeForm(e) }) : null, more)),
      st ? h("div", { class: "said state-box" }, U.avatar(st.created_by_name || "م"), h("div", null, h("p", { class: "small muted", text: `اعتمد ${short(st.created_by_name || "")} مخالصته ${dayWord(st.created_at.slice(0, 10))}` }), h("p", { class: "said-text", text: `${money(st.total)} ر.س، ${st.paid_at ? "وانصرفت له" : `لازم تنصرف قبل ${dayWord(st.pay_by)}`}` }), h("button", { type: "button", class: "btn sm", text: "افتحها", onclick: () => settlementView(e) }))) : null,
      full && e.status === "active" && (e.must_change_pin || !e.has_pin) ? h("div", { class: "invite" }, h("p", null, `${e.gender === "F" ? "ما دخلت" : "ما دخل"} موقع الموظفين للحين.`), small("أرسل له دخوله", () => sendLogin(e, () => route({ quiet: true })))) : null,
      e.missing_docs && e.missing_docs.length ? h("p", { class: "warn-note", text: `ناقصه: ${e.missing_docs.join("، ")}.` }) : null,
      h("div", { class: "split" },
        h("div", { class: "stack" },
          full ? panel("راتبه", null, h("div", { class: "pay-total" }, h("span", { class: "num", text: money(e.gross) }), h("small", { text: `ر.س في الشهر، ${money(e.gross / Number(m.settings.day_divisor))} في اليوم` })),
            e.next_salary ? h("div", { class: "strip" }, h("p", { class: "small", text: `من ${dayWord(e.next_salary.date)}: ${money(e.next_salary.gross)}` }), cancelNext("salary", "انلغت الزيادة القادمة")) : null,
            kv([["الأساسي", sar(e.basic)], ["السكن", sar(e.housing)], ["النقل", sar(e.transport)], e.other_allowance ? ["بدلات أخرى", sar(e.other_allowance)] : null, e.is_saudi ? ["التأمينات", { legacy: "النظام السابق", new: "النظام الجديد", none: "غير مشترك" }[e.gosi_system]] : null,
              ["الآيبان", e.iban ? e.iban.replace(/(.{4})(?=.)/g, "$1 ") : missing("ناقص"), e.iban ? "num" : null]]),
            hist.length > 1 ? fold("راتبه من أول", hist.map((x) => h("li", { class: "need" }, h("div", { class: "need-open" }, `من ${dayWord(x.effective_date)}`), h("b", { class: "num", text: money(x.basic + x.housing + x.transport + x.other_allowance) })))) : null) : null,
          panel("إجازته السنوية", full ? small("عدّل الرصيد", async () => leaveAdjust(e)) : null, h("div", { class: "pay-total" }, h("span", { class: "num" + (lb.available < 0 ? " bad-text" : ""), text: n(lb.available) }), h("small", { text: "يوم يقدر ياخذها الحين" })),
            kv([lb.upcoming ? ["محجوزة لإجازة قادمة", nDays(lb.upcoming)] : null, ["استحقاقه في السنة", `${lb.entitlement} يوم`], ["جمّع لين اليوم", n(lb.accrued), "num"], ["أخذ منها", n(lb.taken), "num"], lb.adjustments ? ["تعديلات منك", n(lb.adjustments), "num"] : null, lb.pending ? ["طلبات تنتظر قرارك", nDays(lb.pending)] : null])),
          panel("بياناته", h("a", { class: "btn sm", href: `#/attendance?employee=${e.id}`, text: "سجل حضوره" }), kv([["الجوال", e.phone || missing("ناقص"), e.phone ? "num" : null], ["الجنسية", e.nationality || (e.is_saudi ? "سعودي" : missing("ناقصة"))], full ? ["الهوية أو الإقامة", e.id_number || missing("ناقصة"), e.id_number ? "num" : null] : null,
            ["المباشرة", `${date(e.hire_date)}، ${n(lb.service_years)} سنة`], ["العقد", e.contract_type === "fixed" ? `محدد المدة${e.contract_end ? `، ينتهي ${date(e.contract_end)}` : ""}` : "غير محدد المدة"], e.end_date ? ["آخر يوم عمل", date(e.end_date)] : null,
            ["جدوله", e.attendance_exempt ? "معفى من البصمة" : weekSummary(e)], ["البصمة", [e.device_pin ? `رقمه في الجهاز ${e.device_pin}` : null, m.settings.mobile_punch && e.mobile_punch && !e.attendance_exempt ? "من جواله" : null].filter(Boolean).join("، ") || (e.attendance_exempt ? "—" : missing("ما حددت"))],
            ["موقع الموظفين", e.has_pin ? (e.must_change_pin ? "ما دخله للحين" : "يستخدمه") : "بدون رمز"]]),
            e.next_week ? h("div", { class: "strip" }, h("p", { class: "small", text: `جدول جديد من ${dayWord(e.next_week.date)}: ${weekSummary({ default_week: e.next_week.week })}` }), cancelNext("week", "انلغى الجدول القادم")) : null)),
        full ? h("div", { class: "stack" },
          panel("وثائقه", small("أضف وثيقة", async () => documentForm({ employee_id: e.id })), rows(docs.map(docRow), "ما فيه وثائق للحين. ابدأ بالإقامة أو الهوية والشهادة الصحية."), fold(`وثائق سابقة (${old.length})`, old.map(docRow))),
          panel("إجازاته", small("سجّل إجازة", async () => adminLeave(e.id)), rows(e.leaves.slice(0, 5).map(lvRow), "ما أخذ إجازة للحين."), fold(`و${e.leaves.length - 5} قبلها`, e.leaves.slice(5).map(lvRow))),
          panel("سلفه", small("سجّل سلفة", async () => adminAdvance(e.id)), rows(live.map(advRow), "ما عليه سلف."), fold(`سلف سابقة (${pastAdv.length})`, pastAdv.map(advRow)))) : null));
  }
  // An approved advance: its instalment, a cash repayment, or cancelling it while nothing was taken.
  async function advanceSheet(a, e) {
    const inst = input("monthly_installment", a.monthly_installment, { type: "number", step: "0.01", min: 1, inputmode: "decimal" }), cash = input("amount", "", { type: "number", step: "0.01", min: 1, max: a.balance, inputmode: "decimal", placeholder: money(a.balance) }), day = input("date", S.me.today || U.isoToday(), { type: "date" });
    const put = async (body, msg) => { await api("PUT", `/api/admin/advances/${a.id}`, body); await route({ quiet: true }); toast(msg); };
    const half = e.gross / 2, note = h("p", { class: "group-note" }), sync = () => { const v = Number(inst.value || 0); note.textContent = v > 0 ? `${v > half ? `أكثر من نصف راتبه (${money(half)}). ` : ""}تخلص على ${plural(Math.ceil(a.balance / v), "مسير واحد", "مسيرين", "مسيرات", "مسير")}` : ""; };
    inst.addEventListener("input", sync); sync();
    const m = modal(`سلفة ${short(e.name_ar)}`, h("div", null, h("p", { class: "lead-in", text: `أصلها ${money(a.approved_amount || a.amount)}، ويبقى عليه ${money(a.balance)}.` }),
      h("div", { class: "grid" }, field("القسط في كل مسير", inst)), note,
      h("h3", { class: "sheet-h", text: "سدد نقدًا" }), h("div", { class: "grid" }, field("المبلغ", cash), field("التاريخ", day)), h("div", { class: "btn-row", style: { marginTop: "10px" } }, small("سجّل السداد", async () => { if (!(Number(cash.value) > 0)) { cash.focus(); throw new Error("اكتب المبلغ"); } await put({ do: "cash", amount: Number(cash.value), date: day.value }, "تسجل السداد"); m.close(); })),
      (a.payments || []).length ? h("p", { class: "group-note", text: `سدد قبل: ${a.payments.map((x) => `${money(x.amount)} يوم ${dayWord(x.date)}`).join("، ")}` }) : null),
    [{ label: "احفظ القسط", kind: "primary", run: () => put({ do: "installment", monthly_installment: Number(inst.value), consent: a.employee_consent }, "تعدّل القسط") },
      { label: "إلغاء السلفة", kind: "danger", run: async () => { const why = await U.promptBox("إلغاء السلفة", "تنفع إذا ما انصرفت له أصلًا. وش السبب؟", "", true, "الغِها"); if (!why) return false; await put({ do: "cancel", note: why }, "انلغت السلفة"); } }]);
  }

  function leaveAdjust(e) {
    const days = input("days", "", { type: "number", step: "0.5", placeholder: "مثل 2 أو -1" }), note = input("note", "", { placeholder: "مثل: بدل إجازة رسمية جت في راحته" }), foot = h("div", { class: "result-line" });
    const sync = () => clear(foot).append(h("span", { text: "رصيده بعدها" }), h("b", { class: "num", text: n(Math.round((e.leave.available + Number(days.value || 0)) * 100) / 100) }));
    days.addEventListener("input", sync); sync();
    modal(`رصيد إجازة ${short(e.name_ar)}`, h("div", { class: "grid" }, field("زيادة أو نقص بالأيام", days), field("السبب", note)), [{ label: "احفظ", kind: "primary", run: async () => {
      if (!Number(days.value)) { days.focus(); throw new Error("اكتب عدد الأيام"); }
      if (!note.value.trim()) { note.focus(); throw new Error("اكتب السبب"); }
      await api("POST", "/api/admin/leave-adjustments", { employee_id: e.id, days: Number(days.value), note: note.value }); await route({ quiet: true }); toast("تعدّل الرصيد");
    } }], { foot });
  }

  // ----------------------------------------------------------- schedule
  let weekStart = null, schedView = null, schedDay = null, schedX = null;     // where the schedule was left, so a save does not move it
  async function pageSchedule() {
    const today = S.me.today || U.isoToday(), narrow = window.matchMedia("(max-width: 760px)").matches;
    if (!weekStart) weekStart = U.addDays(today, -U.parseD(today).getDay()); // back to Sunday
    if (!schedView) schedView = narrow ? "day" : "week";
    if (!schedDay) schedDay = today;
    const from = schedView === "day" ? schedDay : weekStart;
    const [r, shData] = await Promise.all([api("GET", `/api/admin/roster?start=${from}&days=${schedView === "day" ? 1 : 7}`), api("GET", "/api/admin/shifts")]);
    S.shifts = shData.shifts;
    const by = Object.fromEntries(shData.shifts.map((s) => [s.id, s])), days = Object.keys(r.coverage), again = () => route({ quiet: true });
    const step = (k) => () => { if (schedView === "day") schedDay = k ? U.addDays(schedDay, k) : today; else weekStart = k ? U.addDays(weekStart, 7 * k) : null; again(); };
    const isNow = schedView === "day" ? schedDay === today : days.includes(today);
    const nav = h("div", { class: "stepnav" }, h("button", { type: "button", "aria-label": schedView === "day" ? "اليوم السابق" : "الأسبوع السابق", onclick: step(-1) }, icon("chev", "ico back")),
      h("button", { type: "button", disabled: isNow, text: schedView === "day" ? "اليوم" : "هذا الأسبوع", onclick: step(0) }), h("button", { type: "button", "aria-label": schedView === "day" ? "اليوم التالي" : "الأسبوع القادم", onclick: step(1) }, icon("chev", "ico flip")));
    const views = tabs([["day", "يوم"], ["week", "أسبوع"]], schedView, (k) => { schedView = k; if (k === "day" && !days.includes(schedDay)) schedDay = days.includes(today) ? today : days[0]; if (k === "week") weekStart = U.addDays(schedDay, -U.parseD(schedDay).getDay()); again(); });

    // ---- one day: who is on each shift, then who is off
    const dayView = () => {
      const hol = (r.rows[0] || { cells: [{}] }).cells[0].holiday, group = (f) => r.rows.filter((x) => f(x.cells[0]));
      const row = (x, sub) => { const c = x.cells[0]; return needRow({ text: x.name, sub: sub || [c.cover ? "تغطية" : c.source === "roster" ? "معدّل لهذا اليوم" : "", c.note].filter(Boolean).join("، "), open: () => editCell(x, c, shData.shifts), key: `cell-${x.employee_id}`,
        act: x.phone ? h("a", { class: "btn sm ghost", href: tel(x.phone), text: "اتصل" }) : null }); };
      const box = (title, sub, list, cls) => h("section", { class: "needs " + (cls || "") }, h("h2", null, title, h("span", { class: "count tnum" + (list.length ? "" : " bad-text"), text: list.length })), sub ? h("p", { class: "small muted", style: { margin: 0 }, text: sub }) : null, h("ul", null, list));
      const active = shData.shifts.filter((s) => s.active || r.rows.some((x) => x.cells[0].shift_id === s.id));
      return h("div", { class: "stack" }, hol ? h("p", { class: "warn-note", text: `${hol}: إجازة رسمية، واللي يداوم فيها ينحسب له أوفر تايم.` }) : null,
        h("div", { class: "split" }, active.map((s) => { const list = group((c) => c.shift_id === s.id && !c.leave), one = list[0] && list[0].cells[0]; return box(s.name, one ? hoursOf(one.start, one.end) : "ما فيه أحد على هذا الشفت", list.map((x) => row(x))); })),
        box("مو على شفت", "", [...group((c) => c.leave).map((x) => row(x, leaveName(x.cells[0].leave))), ...group((c) => !c.leave && !c.shift_id).map((x) => row(x, x.cells[0].usual_id ? "راحة لهذا اليوم" : "راحته"))], "off-box"));
    };

    // ---- the week: neighbouring days on the same shift are drawn as one bar, so a week reads as a line with a gap
    const weekView = () => {
      const kind = (c) => (!c ? null : c.leave ? "l:" + c.leave : c.shift_id && !c.cover && !c.holiday ? "s:" + c.shift_id : null), tbody = h("tbody");
      for (const row of r.rows) {
        const tr = h("tr", null, h("td", null, h("a", { href: `#/employees/${row.employee_id}`, text: row.name })));
        for (const [i, c] of row.cells.entries()) {
          let cls = "cell", content, color = null;
          if (kind(c) && kind(c) === kind(row.cells[i - 1])) cls += " joined run-prev";
          if (kind(c) && kind(c) === kind(row.cells[i + 1])) cls += " run-next";
          if (c.leave) { cls += " leave"; content = [h("span", { class: "sh", text: "إجازة" }), leaveName(c.leave).replace("إجازة ", "")]; }
          else if (c.shift_id) { color = by[c.shift_id].color; content = [h("span", { class: "sh", text: by[c.shift_id].name }), h("span", { class: "tm", text: hoursOf(c.start, c.end) })]; }
          else { cls += " off"; content = [h("span", { class: "sh", text: "راحة" })]; }
          if (c.holiday) { cls += " holiday"; content.push(h("div", { class: "small", text: c.holiday })); }
          if (c.source === "roster") cls += " roster-set";
          if (c.cover) content.unshift(h("span", { class: "tag", text: "تغطية" }));
          tr.appendChild(h("td", null, h("button", { class: cls, type: "button", style: color ? { "--c": color } : null, "aria-label": `${row.name}، ${dayWord(c.date, true)}`, title: c.note || (c.source === "roster" ? "معدّل لهذا اليوم" : null), onclick: () => editCell(row, c, shData.shifts) }, content)));
        }
        const over = row.cap && row.hours > row.cap + 0.01;
        tr.appendChild(h("td", null, h("span", { class: over ? "over" : null, title: over ? `فوق ${n(row.cap)} ساعة في الأسبوع، والزيادة أوفر تايم` : null, text: n(row.hours) })));
        tbody.appendChild(tr);
      }
      if (!r.rows.length) tbody.appendChild(h("tr", null, h("td", { colspan: 9, class: "empty", text: "أضف الموظفين أول، ويطلع جدولهم هنا" })));
      // is every shift covered? one line per shift, red when nobody is on it
      const cover = h("tfoot", null, shData.shifts.filter((x) => x.active).map((x) => h("tr", null, h("td", { text: `على ${x.name}` }), days.map((d) => { const k = r.coverage[d][x.id] || 0; return h("td", { class: k ? null : "zero", text: k }); }), h("td"))));
      const wrap = h("div", { class: "table-wrap" }, h("table", { class: "roster" }, h("thead", null, h("tr", null, h("th", { text: "الموظف" }), days.map((d) => h("th", { class: d === today ? "today" : "" }, U.dayName(d, true), h("small", { text: U.parseD(d).getDate() }))), h("th", { text: "الساعات" }))), tbody, r.rows.length ? cover : null));
      // on a phone the week opens at today, and a save leaves it where it was
      requestAnimationFrame(() => { const t = wrap.querySelector("th.today"); if (schedX !== null) wrap.scrollLeft = schedX; else if (t && wrap.scrollWidth > wrap.clientWidth) wrap.scrollLeft = t.offsetLeft - wrap.clientWidth + t.offsetWidth + 150; });
      wrap.addEventListener("scroll", () => { schedX = wrap.scrollLeft; }, { passive: true });
      return h("div", null, wrap, h("p", { class: "small muted", text: "اضغط أي يوم عشان تغيّره. النقطة تعني إنه معدّل عن جدوله المعتاد." }));
    };

    const shiftRow = (s) => { const odd = Object.entries(s.day_overrides || {}).map(([d, o]) => `${d === "ramadan" ? "رمضان" : WD[d]} ${hoursOf(o.start_time || s.start_time, o.end_time || s.end_time)}`);
      return needRow({ text: s.active ? s.name : `${s.name} (موقوف)`, sub: [hoursOf(s.start_time, s.end_time), `${n(s.net_hours)} ساعة عمل${s.break_minutes ? `، راحة ${s.break_minutes} دقيقة` : ""}`, ...odd].join("، "), open: isSup() ? null : () => shiftForm(s) }); };
    const hols = shData.holidays.filter((x) => x.date >= U.addDays(today, -60));
    const holRow = (x) => needRow({ text: x.name, sub: dayWord(x.date, true), act: isSup() ? null : small("احذفها", async () => {
      if (!await U.confirmBox(`حذف ${x.name}`, `يوم ${dayWord(x.date)} يرجع يوم عادي، واللي داوم فيه ما ينحسب له أوفر تايم.`, "احذفها", true)) return;
      const res = await api("DELETE", `/api/admin/holidays/${x.id}`); await again(); toast("انحذفت الإجازة"); retroNote(res);
    }, "ghost") });
    return h("div", null, head("الجدول", schedView === "day" ? dayWord(schedDay, true) : span(days[0], days[6]), h("button", { class: "btn", text: "جدولة لفترة", onclick: () => bulkSchedule(shData.shifts, days[0]) })),
      h("div", { class: "toolbar" }, views, nav), schedView === "day" ? dayView() : weekView(),
      h("div", { class: "split", style: { marginTop: "16px" } },
        h("section", { class: "needs" }, h("div", { class: "panel-head" }, h("h2", { text: "الشفتات" }), isSup() ? null : small("شفت جديد", async () => shiftForm())), h("ul", null, shData.shifts.map(shiftRow))),
        h("section", { class: "needs" }, h("div", { class: "panel-head" }, h("h2", { text: "الإجازات الرسمية" }), isSup() ? null : small("أضف إجازة", async () => holidayForm())),
          hols.length ? h("ul", null, hols.map(holRow)) : h("p", { class: "calm", text: "ما فيه إجازات رسمية قادمة. العيدين 4 أيام لكل واحد، واليوم الوطني ويوم التأسيس (المادة 112)." }))));
  }

  function editCell(row, c, shiftList) {
    const list = shiftList.filter((s) => s.active || s.id === c.shift_id), e = emp(row.employee_id), past = c.date < (S.me.today || U.isoToday());
    const usual = shiftList.find((s) => s.id === c.usual_id);
    const pick = h("div", { class: "grid choice", role: "radiogroup", "aria-label": "الشفت" }, [["", "راحة", usual ? "بدل دوامه المعتاد" : "راحته المعتادة"], ...list.map((s) => [s.id, s.name, hoursOf(s.start_time, s.end_time)])].map(([v, t, sub]) =>
      h("label", { class: "check" }, h("span", null, t, sub ? h("small", { text: sub }) : null), h("input", { type: "radio", name: "shift_id", value: v, checked: String(v) === String(c.shift_id || "") }))));
    const cover = h("input", { type: "checkbox", name: "is_cover", checked: !!c.cover }), coverRow = h("label", { class: "check" }, cover, h("span", null, "تغطية في يوم راحته", h("small", { text: "أوفر تايم، إلا إذا ارتاح يوم ثاني في نفس الأسبوع" })));
    const repeat = select("repeat", [["1", "هذا اليوم فقط"], ["4", "نفس اليوم 4 أسابيع"]], "1"), note = input("note", c.note || "", { placeholder: "اختيارية" });
    const val = () => { const x = pick.querySelector("input:checked"); return x ? x.value : ""; };
    const sync = () => coverRow.classList.toggle("hidden", !val() || !!c.usual_id);
    pick.addEventListener("change", sync); sync();
    const done = async (res, text, word, many) => {
      await route({ quiet: true });
      const link = tell(Object.assign({ phone: row.phone, lang: row.lang }), `أهلًا ${short(row.name)}، تغيّر جدولك يوم ${dayWord(c.date, true)}: ${word}.`, `Hi ${(e.name_en || row.name).split(" ")[0]}, your schedule on ${c.date} changed: ${val() ? (shiftList.find((s) => String(s.id) === val()) || {}).name_en || "new shift" : "day off"}. Details: ${SITE()}`);
      const back = c.source === "roster" ? { shift_id: c.shift_id, note: c.note || "", is_cover: !!c.cover } : { mode: "default" };
      toast(text, false, { link: !past && link ? { label: "بلّغه بالواتساب", href: link } : null, undo: many ? null : async () => { retroNote(await api("POST", "/api/admin/roster", Object.assign({ employee_id: row.employee_id, date: c.date }, back))); await route({ quiet: true }); toast("رجع مثل ما كان"); } });
      retroNote(res);
    };
    modal(`${short(row.name)}، ${dayWord(c.date, true)}`, h("div", null, past ? h("p", { class: "warn-note", text: "هذا يوم فات. تغييره يغيّر حساب راتبه." }) : null, c.leave ? h("p", { class: "warn-note", text: `عنده ${leaveName(c.leave)} هذا اليوم. الإجازة تنلغى من الطلبات.` }) : null,
      pick, h("div", { class: "grid", style: { marginTop: "14px" } }, coverRow, field("التكرار", repeat), field("ملاحظة", note))), [
      { label: "احفظ", kind: "primary", run: async () => {
        const dates = Array.from({ length: Number(repeat.value) }, (_, k) => U.addDays(c.date, 7 * k)), sid = val();
        const res = await api("POST", "/api/admin/roster", { employee_id: row.employee_id, dates, shift_id: sid || null, note: note.value, is_cover: !coverRow.classList.contains("hidden") && cover.checked });
        const s = shiftList.find((x) => String(x.id) === sid); await done(res, `${short(row.name)}: ${s ? s.name : "راحة"}، ${dayWord(c.date)}`, s ? `${s.name} ${hoursOf(s.start_time, s.end_time)}` : "راحة", dates.length > 1);
      } },
      c.source === "roster" ? { label: `رجّعه لجدوله المعتاد (${usual ? usual.name : "راحة"})`, run: async () => done(await api("POST", "/api/admin/roster", { employee_id: row.employee_id, date: c.date, mode: "default" }), "رجع لجدوله المعتاد", usual ? usual.name : "راحة") } : null], {});
  }

  // one shift (or rest) for several people over a date range, e.g. the Ramadan or Eid weeks
  function bulkSchedule(shiftList, from) {
    const shift = select("shift_id", [["", "راحة"], ...shiftList.filter((s) => s.active).map((s) => [s.id, `${s.name} ${hoursOf(s.start_time, s.end_time)}`]), ["__default", "رجوع للجدول المعتاد"]], "__default");
    const next = U.addDays(S.me.today || U.isoToday(), 1), start = from > next ? from : next;
    const a = input("from", start, { type: "date" }), b = input("to", U.addDays(start, 6), { type: "date" });
    const people = (S.emps || []).filter((e) => e.status === "active" && !e.attendance_exempt).map((e) => ({ e, el: h("input", { type: "checkbox" }) })), wd = WEEK_ORDER.map((d) => ({ d, el: h("input", { type: "checkbox", checked: true }) }));
    const pills = (list, text) => h("div", { class: "pills" }, list.map((x) => h("label", null, x.el, h("span", { text: text(x) }))));
    const foot = h("div", { class: "result-line small" }), body = (id, dates) => (shift.value === "__default" ? { employee_id: id, dates, mode: "default" } : { employee_id: id, dates, shift_id: shift.value || null });
    const plan = () => {
      const on = new Set(wd.filter((x) => x.el.checked).map((x) => x.d)), dates = [];
      for (let x = a.value; x && x <= b.value && dates.length < 93; x = U.addDays(x, 1)) if (on.has((U.parseD(x).getDay() + 6) % 7)) dates.push(x);
      return { dates, ids: people.filter((x) => x.el.checked).map((x) => x.e.id) };
    };
    // what it will change, before it changes it
    let seq = 0;
    const sync = async () => {
      const { dates, ids } = plan(), my = ++seq; clear(foot);
      if (!dates.length || !ids.length) return foot.append(h("span", { class: "muted", text: ids.length ? "ما فيه أيام في هذي الفترة" : "اختر الموظفين" }));
      const got = await Promise.all(ids.map((id) => api("POST", "/api/admin/roster", Object.assign(body(id, dates), { preview: true })))).catch(() => null);
      if (my !== seq || !got) return;
      const sum = (k) => got.reduce((s, x) => s + x[k], 0), rest = sum("rest_days"), past = sum("past");
      clear(foot).append(h("span", { class: rest || past ? "warn-text" : null, text: sum("changed") ? `بيتغير ${nDays(sum("changed"))} ${li(nEmp(ids.length))}${rest ? `، منها ${nDays(rest)} راحة` : ""}${past ? `، و${nDays(past)} فاتت وتغيّر رواتب` : ""}` : "ما بيتغير شي" }));
    };
    [shift, a, b, ...people.map((x) => x.el), ...wd.map((x) => x.el)].forEach((x) => x.addEventListener("change", sync)); sync();
    modal("جدولة لفترة", h("div", null, h("div", { class: "grid" }, field("من", a), field("إلى", b), field("يصير", shift)), h("h3", { class: "sheet-h", text: "الأيام" }), pills(wd, (x) => WD[x.d]), h("h3", { class: "sheet-h", text: "لمين" }), pills(people, (x) => short(x.e.name_ar))),
      [{ label: "طبّق", kind: "primary", run: async () => {
        const { dates, ids } = plan();
        if (!ids.length) throw new Error("اختر موظف واحد على الأقل");
        if (!dates.length) throw new Error("ما فيه أيام في الفترة المختارة");
        const fat = dates.filter((x) => x < (S.me.today || U.isoToday())).length;
        if (fat && !await U.confirmBox("فيه أيام فاتت", `${nDays(fat)} من الفترة فاتت، وتغييرها يغيّر رواتبهم. تبي تكمل؟`, "كمّل", true)) return false;
        const retro = [];
        for (const id of ids) retro.push(...((await api("POST", "/api/admin/roster", body(id, dates))).retro || []));
        await route({ quiet: true }); toast(`تعدّل جدول ${nEmp(ids.length)}`); retroNote({ retro });
      } }], { foot, wide: true });
  }

  function shiftForm(s) {
    const isNew = !s;
    s = s || { start_time: "08:00", end_time: "16:00", break_minutes: 30, color: "#6B5B4B", day_overrides: {}, active: 1 };
    const ov = s.day_overrides || {}, ram = ov.ramadan || {}, t = (name, v) => input(name, v || "", { type: "time" });
    const effective = input("effective", U.addDays(S.me.today || U.isoToday(), 1), { type: "date" }), effRow = field("الوقت الجديد يبدأ من", effective, "الأيام اللي قبله تبقى محسوبة على الوقت القديم");
    const pair = (label, x, y) => { x.setAttribute("aria-label", `${label}، من`); y.setAttribute("aria-label", `${label}، إلى`); return h("div", { class: "field pair-time" }, h("span", { text: label }), h("span", { class: "two-times" }, x, "إلى", y)); };
    const f = h("div", null, h("div", { class: "grid" }, field("اسم الشفت", input("name", s.name, { required: true })), field("الاسم بالإنجليزي", input("name_en", s.name_en, { dir: "ltr" })), pair("الوقت", t("start_time", s.start_time), t("end_time", s.end_time)),
      field("الاستراحة (دقيقة)", input("break_minutes", s.break_minutes, { type: "number", min: 0, step: 5, inputmode: "numeric" }), "ما تنحسب من ساعات العمل. نص ساعة على الأقل لو الشفت فوق 5 ساعات (المادة 101)"), effRow,
      field("اللون في الجدول", input("color", s.color, { type: "color" })), isNew ? null : h("label", { class: "check" }, h("input", { type: "checkbox", name: "active", checked: !!s.active }), "الشفت شغال")),
      h("h3", { class: "sheet-h", text: "أيام لها وقت مختلف" }), h("p", { class: "group-note", style: { padding: "0 4px 8px" }, text: "اتركها فاضية لو نفس الوقت. لو ينتهي بعد منتصف الليل اكتبه عادي، مثل 02:00." }),
      h("div", { class: "grid" }, WEEK_ORDER.map((d) => pair(WD[d], t("ovs_" + d, (ov[d] || {}).start_time), t("ove_" + d, (ov[d] || {}).end_time))), pair("في رمضان", t("ram_start", ram.start_time), t("ram_end", ram.end_time))));
    const read = () => {
      const d = formData(f), days = {};
      WEEK_ORDER.forEach((day) => { const o = {}; if (d["ovs_" + day]) o.start_time = d["ovs_" + day]; if (d["ove_" + day]) o.end_time = d["ove_" + day]; if (Object.keys(o).length) days[String(day)] = o; delete d["ovs_" + day]; delete d["ove_" + day]; });
      d.day_overrides = days; if (d.ram_start && d.ram_end) d.ramadan = { start_time: d.ram_start, end_time: d.ram_end };
      delete d.ram_start; delete d.ram_end;
      return d;
    };
    const times = () => { const d = read(); return JSON.stringify([d.start_time, d.end_time, Number(d.break_minutes || 0), Object.entries(d.day_overrides).sort().map(([k, v]) => [k, v.start_time || "", v.end_time || ""]), d.ramadan ? [d.ramadan.start_time, d.ramadan.end_time] : null]); }, first = times();
    const sync = () => effRow.classList.toggle("hidden", isNew || times() === first);
    f.addEventListener("input", sync); f.addEventListener("change", sync); sync();
    modal(isNew ? "شفت جديد" : `شفت ${s.name}`, f, [{ label: "احفظ", kind: "primary", run: async () => {
      const d = read(); if (effRow.classList.contains("hidden")) delete d.effective; if (isNew) d.active = true;
      const r = await api(isNew ? "POST" : "PUT", isNew ? "/api/admin/shifts" : `/api/admin/shifts/${s.id}`, d);
      S.shifts = null; await route({ quiet: true }); toast("انحفظ الشفت"); retroNote(r);
    } }]);
  }

  function holidayForm() {
    const from = input("date", "", { type: "date" }), to = input("end_date", "", { type: "date" }), name = input("name", "", { placeholder: "عيد الفطر" });
    from.addEventListener("change", () => { if (!to.value || to.value < from.value) to.value = from.value; });
    const chips = h("div", { class: "quick-why" }, ["عيد الفطر", "عيد الأضحى", "اليوم الوطني", "يوم التأسيس"].map((x) => h("button", { type: "button", text: x, onclick: () => { name.value = x; } })));
    modal("إجازة رسمية", h("div", null, h("div", { class: "grid" }, field("الاسم", name), field("من", from), field("إلى", to)), chips, h("p", { class: "group-note", text: "اللي يداوم فيها تنحسب كل ساعاته أوفر تايم (المادة 107)." })), [{ label: "أضفها", kind: "primary", run: async () => {
      const r = await api("POST", "/api/admin/holidays", { name: name.value, date: from.value, end_date: to.value }); await route({ quiet: true }); toast("انضافت الإجازة"); retroNote(r);
    } }]);
  }

  // --------------------------------------------------------- attendance
  async function pageAttendance() {
    const params = new URLSearchParams(location.hash.split("?")[1] || ""), today = S.me.today || U.isoToday(), asked = params.get("employee");
    let mode = asked ? "employee" : params.get("view") === "cycle" ? "cycle" : attView.mode, cycleEnd = attView.cycle;
    if (asked) attView.emp = asked;
    const dayInput = input("day", params.get("date") || attView.day || today, { type: "date", max: today, "aria-label": "اليوم" }), out = h("div"), controls = h("div", { class: "btn-row" });
    const empSel = select("emp", empOptions(), attView.emp || (S.emps[0] && S.emps[0].id), { "aria-label": "الموظف" });
    let cyc = null;
    const step = (k) => { const v = U.addDays(dayInput.value, k); if (v <= today) { dayInput.value = v; load(); } };
    dayInput.addEventListener("change", () => { if (dayInput.value) load(); }); empSel.addEventListener("change", () => load());
    const arrows = (prev, mid, next, canNext) => h("div", { class: "stepnav" }, h("button", { type: "button", "aria-label": "السابق", onclick: prev }, icon("chev", "ico back")), mid, h("button", { type: "button", "aria-label": "التالي", disabled: !canNext, onclick: next }, icon("chev", "ico flip")));
    const cycleNav = (d) => arrows(() => { cycleEnd = d.previous_end; load(); }, h("span", { class: "nav-mid", text: span(d.start, d.end) }), () => { cycleEnd = d.next_end; load(); }, !!d.next_end);
    const seg = tabs([["day", "يوم"], ["employee", "موظف"], isSup() ? null : ["cycle", "ملخص الدورة"]].filter(Boolean), mode, (k) => { mode = k; load(); });
    async function load() {
      attView = { mode, day: dayInput.value === today ? null : dayInput.value, emp: empSel.value, cycle: cycleEnd };
      waiting(true);
      try {
        if (mode === "day") {
          const d = await api("GET", `/api/admin/attendance?start=${dayInput.value}&end=${dayInput.value}`);
          clear(controls).append(arrows(() => step(-1), dayInput, () => step(1), dayInput.value < today));
          clear(out).append(h("div", { class: "table-wrap cards slim" }, h("table", null, attHead(true), h("tbody", null, d.employees.map((e) => attRow(e, e.days[0], true))))));
        } else if (mode === "employee") {
          cyc = isSup() ? null : await api("GET", `/api/admin/reports/cycle?cycle_end=${cycleEnd || today}`);
          const from = cyc ? cyc.start : U.addDays(today, -29), to = cyc ? (cyc.end < today ? cyc.end : today) : today;
          const d = await api("GET", `/api/admin/attendance?start=${from}&end=${to}&employee_id=${empSel.value}`), e = d.employees[0], sm = e.summary;
          clear(controls).append(empSel, ...(cyc ? [cycleNav(cyc)] : []));
          const box = (v, label, cls) => h("div", { class: cls || null }, h("b", { text: v }), h("span", { text: label }));
          clear(out).append(h("div", { class: "ledger" }, box(sm.present + sm.off_worked, "أيام حضور"), box(sm.absent, "غياب", sm.absent ? "bad" : ""), box(hm(sm.late), sm.late_days ? `تأخير في ${nDays(sm.late_days)}` : "تأخير", sm.late ? "warn" : ""),
            box(hm(sm.early), "خروج مبكر"), box(hm(sm.ot + (sm.excess || 0)), "أوفر تايم"), box(sm.missing_punch, "بصمات ناقصة", sm.missing_punch ? "warn" : "")),
          h("div", { class: "table-wrap cards slim" }, h("table", null, attHead(false), h("tbody", null, e.days.slice().reverse().map((r) => attRow(e, r, false))))));
        } else {
          const d = await api("GET", `/api/admin/reports/cycle?cycle_end=${cycleEnd || today}`);
          clear(controls).append(cycleNav(d), h("a", { class: "btn", href: `/api/admin/reports/cycle.xlsx?cycle_end=${d.end}`, text: "نزّلها Excel" }));
          clear(out).append(cycleTable(d));
        }
        out.querySelectorAll(".table-wrap.cards table").forEach(cardify);
      } catch (e) { clear(out).append(h("p", { class: "calm", text: e.message })); }
      waiting(false);
    }
    await load();
    return h("div", null, head("الحضور", null, isSup() ? null : h("a", { class: "btn", href: "#/device", text: "استورد ملف بصمات" })), h("div", { class: "toolbar" }, seg, controls), out);
  }
  let attView = { mode: "day", day: null, emp: null, cycle: null };      // where the page was left
  // One row per person: who was late or absent most, what leave is left, what is still owed. A tap on a heading sorts by it.
  function cycleTable(d) {
    const late = (r) => r.late_minutes + r.early_minutes;
    const cols = [["الموظف", (r) => r.name, (r) => h("div", null, h("b", { text: r.name }), h("div", { class: "phone-only sub", text: r.exempt ? "معفى من البصمة" : [r.present ? `${nDays(r.present)} حضور` : "ما حضر", r.absent ? `غياب ${nDays(r.absent)}` : "", late(r) ? `تأخير ${hm(late(r))}` : "", r.ot_minutes ? `أوفر تايم ${hm(r.ot_minutes)}` : "", r.missing ? (r.missing === 1 ? "بصمة ناقصة" : r.missing === 2 ? "بصمتين ناقصتين" : `${n(r.missing)} بصمات ناقصة`) : "", r.advances ? `عليه ${money(r.advances)}` : ""].filter(Boolean).join("، ") }))], ["حضور", (r) => r.present, (r) => (r.exempt ? h("span", { class: "muted", text: "معفى" }) : r.present || nil())], ["غياب", (r) => r.absent, (r) => (r.absent ? h("span", { class: "bad-text", text: r.absent }) : nil())],
      ["تأخير وخروج مبكر", late, (r) => (late(r) ? h("span", { class: late(r) >= 60 ? "warn-text" : null, text: hm(late(r)) }) : nil())], ["أوفر تايم", (r) => r.ot_minutes, (r) => (r.ot_minutes ? hm(r.ot_minutes) : nil())], ["بصمات ناقصة", (r) => r.missing, (r) => r.missing || nil()],
      ["إجازة", (r) => r.leave, (r) => r.leave || nil()], ["رصيد إجازته", (r) => r.leave_balance, (r) => n(r.leave_balance)], ["باقي عليه سلف", (r) => r.advances, (r) => (r.advances ? sar(r.advances) : nil())]];
    let by = null, desc = true;
    const tb = h("tbody"), hd = h("tr");
    const draw = () => {
      const list = d.rows.slice(); if (by !== null) list.sort((a, b) => { const x = cols[by][1](a), y = cols[by][1](b); return (typeof x === "string" ? x.localeCompare(y, "ar") : x - y) * (desc ? -1 : 1); });
      clear(tb).append(...list.map((r) => h("tr", { class: "click", tabindex: "0", onclick: () => { attView.mode = "employee"; attView.emp = r.employee_id; attView.cycle = d.end; route({ quiet: true }); } }, cols.map(([, , cell], i) => h("td", { class: i ? "tnum" : null }, cell(r))))));
      clear(hd).append(...cols.map(([t], i) => h("th", { "aria-sort": by === i ? (desc ? "descending" : "ascending") : null }, h("button", { type: "button", class: "sort", text: t, onclick: () => { desc = by === i ? !desc : i > 0; by = i; draw(); } }))));
    };
    draw();
    const t = d.totals;
    return h("div", { class: "table-wrap cards slim" }, h("table", { class: "sum-table" }, h("thead", null, hd), tb, h("tfoot", null, h("tr", null, ["المجموع", t.present, t.absent, hm(t.late_minutes + t.early_minutes), hm(t.ot_minutes), t.missing, t.leave, "", money(t.advances)].map((x) => h("td", { class: "tnum", text: x }))))));
  }
  function attHead(byDay) {
    return h("thead", null, h("tr", null, [byDay ? "الموظف" : "اليوم", "الشفت", "دخول", "خروج", "العمل", "تأخير", "خروج مبكر", "أوفر تايم", "الحالة"].map((t) => h("th", { text: t }))));
  }
  function attRow(e, r, byDay) {
    const val = (v, text) => (v ? text : nil());
    const ot = r.ot + (r.excess || 0);
    // on a phone a day is two lines: who and how it stands, then the times and only what is out of the ordinary
    const brief = [r.in || r.out ? `${r.in ? time(r.in) : "؟"} – ${r.out ? time(r.out) : r.status === "in_progress" ? "…" : "؟"}` : r.shift_name ? `${r.shift_name} ${time(r.start)} – ${time(r.end)}` : "", r.late ? `تأخير ${hm(r.late)}` : "", r.early ? `خرج قبل ${hm(r.early)}` : "", ot ? `أوفر تايم ${hm(ot)}` : ""].filter(Boolean).join("، ");
    return h("tr", { class: "click", onclick: () => dayDetail(e, r) },
      h("td", null, h("div", null, h("b", { text: byDay ? e.name : dayShort(r.date) }), brief ? h("div", { class: "phone-only sub", text: brief }) : null)),
      h("td", { class: "muted" }, val(r.shift_name, `${r.shift_name} ${time(r.start)} – ${time(r.end)}`)),
      h("td", { class: "tnum" }, val(r.in, time(r.in))), h("td", { class: "tnum" }, val(r.out, time(r.out))),
      h("td", { class: "tnum" }, val(r.worked, hm(r.worked))),
      h("td", { class: "tnum" }, r.late ? h("span", { style: { color: "var(--orange-text)" }, text: hm(r.late) }) : nil()),
      h("td", { class: "tnum" }, val(r.early, hm(r.early))),
      h("td", { class: "tnum" }, ot ? hm(ot) : nil(), r.flags.includes("ot_edited") ? h("div", { class: "edited-tag", text: "معدّل" }) : null),
      h("td", null, dayStatus(r), r.note ? h("div", { class: "sub", text: r.note }) : null));
  }

  // Hours and minutes as two small boxes, the way the schedule and the board read them.
  function hmInput(mins, label, onInput) {
    const box = (max, unit, name) => { const el = h("input", { type: "number", min: "0", max: String(max), step: "1", inputmode: "numeric", "aria-label": `${label}، ${name}`, onfocus: (ev) => ev.target.select() });
      return [el, h("span", { text: unit })]; };
    const [hh, hu] = box(400, "س", "ساعات"), [mm, mu] = box(59, "د", "دقايق");
    const num = (el) => Math.max(0, Math.round(Number(el.value) || 0));
    const get = () => num(hh) * 60 + num(mm);
    const set = (v) => { v = Math.round(v || 0); hh.value = Math.floor(v / 60); mm.value = v % 60; };
    set(mins);
    if (onInput) [hh, mm].forEach((x) => x.addEventListener("input", () => onInput(get())));
    return { el: h("div", { class: "hm-in", dir: "rtl" }, hh, hu, mm, mu), get, set, focus: () => hh.focus() };
  }
  const OT_KIND = { rest_day: "داوم يوم راحته", holiday: "داوم في إجازة رسمية", cover: "تغطية بدل زميل", after_shift: "بقى بعد الشفت", over_cap: "ساعات فوق الحد اليومي", week: "ساعات فوق الحد الأسبوعي", manual: "أضفته يدويًا" };
  const otDayName = (x) => (x.key.startsWith("week:") ? `الأسبوع المنتهي ${date(x.key.slice(5), { day: "numeric", month: "long" })}` : dayShort(x.key));
  const otDayInfo = (x) => [OT_KIND[x.kind] || "", x.in ? `${time(x.in)} – ${x.out ? time(x.out) : "ما بصم خروج"}` : ""].filter(Boolean).join("، ");

  // One day of one person: what happened, the likely fix first, everything else folded.
  function dayDetail(e, r) {
    let m = null;
    const name = short(e.name), day = dayWord(r.date, true), past = r.date < (S.me.today || U.isoToday());
    const done = async (msg, res) => { m.close(); await route({ quiet: true }); toast(msg); if (res && res.incomplete) alertBox("اليوم لسه ناقص", `انضافت البصمة، بس يوم ${dayWord(r.date)} لسه ناقصه بصمة ثانية.`, "فهمت", { ok: true }); retroNote(res); };
    const addPunch = (ts, note) => api("POST", "/api/admin/punches", { employee_id: e.employee_id, ts, note });
    const mark = (status, note) => api("POST", "/api/admin/attendance/override", { employee_id: e.employee_id, date: r.date, status, note });
    const excused = r.flags.includes("excused") || r.status === "excused", confirmed = r.flags.includes("confirmed"), odd = r.late || r.early || r.status === "absent";
    const punches = r.punches.map((p, i) => needRow({ text: time(p), sub: [i === 0 && r.in ? "دخول" : i === r.punches.length - 1 && r.out ? "خروج" : "بينهم، ما تأثر", p.slice(0, 10) !== r.date ? dayWord(p.slice(0, 10)) : "", { mobile: "من الجوال", manual: "باليد", import: "من ملف", adms: "من الجهاز", bridge: "من الجهاز" }[(r.sources || [])[i]]].filter(Boolean).join("، "),
      act: small("احذفها", async () => { const why = await U.promptBox(`حذف بصمة ${time(p)}`, "وش السبب؟", "", true, "احذفها"); if (why) await done("انحذفت البصمة", await api("POST", "/api/admin/punches/delete", { employee_id: e.employee_id, ts: p, note: why })); }, "ghost") }));
    const quick = [];
    if (past || r.in || r.out) {
      if (r.start && !r.in && r.status !== "upcoming") quick.push(small(`دخل ${time(r.start)}`, async () => done(`انضافت بصمة ${time(r.start)}`, await addPunch(r.start, FIX_NOTE.missing_in))));
      if (r.end && r.in && !r.out && past) quick.push(small(`خرج ${time(r.end)}`, async () => done(`انضافت بصمة ${time(r.end)}`, await addPunch(r.end, FIX_NOTE.missing_out))));
    }
    if (r.status === "absent" && !confirmed) quick.push(small("أكّد الغياب", async () => done("تأكد الغياب", await mark("confirmed", "غياب مؤكد"))));
    if (odd && !excused) quick.push(small("سجّل عذر", async () => { const why = await U.promptBox(`عذر ${name}`, "اليوم ينحسب له كامل بدون خصم. وش العذر؟", "", true, "سجّل العذر"); if (why) await done("تسجل العذر", await mark("excused", why)); }));
    if (excused || confirmed) quick.push(small(excused ? "شيل العذر" : "شيل التأكيد", async () => done(excused ? "انشال العذر" : "انشال التأكيد", await mark("clear")), "ghost"));

    const at = input("ts", `${r.date}T${(r.start || `${r.date} 08:30`).slice(11, 16)}`, { type: "datetime-local" }), why = input("note", "", { placeholder: "مثل: نسي يبصم وأكده المشرف" });
    const manual = h("details", { class: "form-more" }, h("summary", { text: "أضف بصمة بوقت ثاني" }), h("div", { class: "grid" }, field("الوقت", at), field("السبب", why)), h("div", { class: "btn-row", style: { marginTop: "10px" } },
      small("أضفها", async () => { if (!why.value.trim()) { why.focus(); throw new Error("اكتب سبب إضافة البصمة"); } await done("انضافت البصمة", await addPunch(at.value.replace("T", " "), why.value.trim())); })));
    let overtime = null;
    if (!isSup() && !["not_employed", "upcoming", "exempt"].includes(r.status)) {
      const now = r.ot + (r.excess || 0), ot = hmInput(now, "أوفر تايم اليوم"), note = input("otnote", r.ot_note || "", { placeholder: "السبب، اختياري" });
      const save = async (minutes) => { const res = await api("PUT", "/api/admin/attendance/overtime", { employee_id: e.employee_id, date: r.date, minutes, note: note.value }); await done(res.total_fixed ? "انحفظ، بس مجموع الأوفر تايم مكتوب باليد في المسير وهو اللي ينحسب" : "انحفظ الأوفر تايم", res); };
      overtime = h("details", { class: "form-more", open: r.flags.includes("ot_edited") || !!now }, h("summary", { text: "أوفر تايم هذا اليوم" }), h("div", { class: "grid" }, h("div", { class: "check" }, h("span", null, "الساعات", h("small", { class: "sub", text: `حساب النظام ${hm(r.ot_system)}` })), ot.el), field("السبب", note)),
        h("div", { class: "btn-row", style: { marginTop: "10px" } }, small("احفظ الأوفر تايم", () => save(ot.get())), r.flags.includes("ot_edited") ? small("رجّع حساب النظام", () => save(null), "ghost") : null));
    }
    const facts = [r.shift_name ? `${r.shift_name} ${time(r.start)} – ${time(r.end)}` : null, r.late ? `تأخير ${hm(r.late)}` : null, r.early ? `خرج قبل ${hm(r.early)}` : null, r.worked ? `اشتغل ${hm(r.worked)}` : null].filter(Boolean).join("، ");
    m = modal(`${name}، ${day}`, h("div", null, h("p", { class: "lead-in" }, dayStatus(r), " ", facts), r.note ? h("p", { class: "group-note", style: { padding: "0 4px 12px" }, text: `«${r.note}»` }) : null, quick.length ? h("div", { class: "btn-row", style: { marginBottom: "16px" } }, quick) : null,
      h("div", { class: "needs" }, punches.length ? h("ul", null, punches) : h("p", { class: "calm", text: "ما فيه بصمات هذا اليوم." })), h("div", { style: { marginTop: "14px" } }, manual, overtime)), []);
  }

  // ----------------------------------------------------------- requests
  // One list of everything that waits for a decision. The first one is open with the facts it depends on; the rest are one line each.
  const STATUTORY = ["marriage", "bereavement", "bereavement_sibling", "paternity", "maternity", "hajj", "iddah", "iddah_other", "exam"];
  const OPEN_SWAP = ["pending_admin"];      // a swap still with the colleague is not ours to decide

  async function loadRequests(all) {
    const d = await api("GET", `/api/admin/inbox?status=${all ? "all" : "pending"}`);
    const base = (kind, x, on, path) => ({ kind, key: `${kind}-${x.id}`, id: x.id, eid: x.employee_id, name: x.name_ar, on, at: x.created_at, status: x.status, raw: x, url: `/api/admin/${path}/${x.id}` });
    const list = [
      ...d.requests.map((x) => base("fix", x, x.date, "attendance-requests")),
      ...d.leaves.filter(() => !(isSup() && !all)).map((x) => base("leave", x, x.start_date, "leaves")),
      ...(d.advances || []).map((x) => Object.assign(base("advance", x, x.created_at.slice(0, 10), "advances"), { cycles: d.cycles, noConsent: d.max_no_consent_pct })),
      ...d.swaps.filter((x) => all || OPEN_SWAP.includes(x.status)).map((x) => Object.assign(base("swap", x, x.date, "swaps"), { eid: x.requester_id, name: x.requester })),
    ];
    return list.sort((a, b) => (all ? (a.raw.decided_at || a.at) < (b.raw.decided_at || b.at) ? 1 : -1 : a.on < b.on ? -1 : 1));
  }
  function reqText(q) {
    const x = q.raw;
    if (q.kind === "leave") return { what: `${x.type_ar}، ${nDays(x.days)}`, when: span(x.start_date, x.end_date), words: x.reason, noun: "الإجازة" };
    if (q.kind === "advance") return { what: `سلفة ${n(x.approved_amount || x.amount)} ر.س`, when: x.months > 1 ? `على ${plural(x.months, "شهر", "شهرين", "أشهر", "شهر")}` : "دفعة وحدة", words: x.reason, noun: "السلفة" };
    if (q.kind === "swap") return { what: `تبديل شفت مع ${short(x.target)}`, when: dayWord(x.date, true), words: x.note, noun: "التبديل" };
    if (x.kind === "excuse") return { what: "عذر عن غياب أو تأخير", when: dayWord(x.date, true), words: x.note, noun: "العذر" };
    if (x.kind === "missing_both") return { what: "داوم ونسي يبصم", when: `${dayWord(x.date, true)}، يقول ${time("x " + x.time)} – ${time("x " + x.time_out)}`, words: x.note, noun: "التصحيح" };
    return { what: x.kind === "missing_in" ? "نسي بصمة الدخول" : "نسي بصمة الخروج", when: `${dayWord(x.date, true)}، يقول الساعة ${time("x " + x.time)}`, words: x.note, noun: "التصحيح" };
  }
  const shiftWord = (c) => (c && c.leave ? "إجازة" : c && c.shift_id ? `${(S.shifts.find((s) => s.id === c.shift_id) || {}).name}` : "راحة");

  // What a decision depends on, in order of weight, from what the server sent with the request. tone: bad (stop and look), warn, or nothing.
  const swapSide = (x) => (x ? x.name : "راحة");
  function coverageFacts(coverage) {
    const low = (coverage || []).slice().sort((a, b) => a.left.length - b.left.length)[0];
    if (!low) return [];
    const day = dayWord(low.date, true);
    return [low.left.length === 0 ? { tone: "bad", text: `${day}: ${low.shift} يبقى بدون أحد` } : low.left.length === 1 ? { tone: "warn", text: `${day}: يبقى في ${low.shift} ${short(low.left[0])} لحاله` }
      : { text: `${low.shift} يبقى فيه ${low.left.length} على الأقل كل يوم` }];
  }
  function effectFact(l, ef) {
    if (!ef) return null;
    if (ef.kind === "balance") return ef.after < 0 ? { tone: "bad", text: `رصيده ${n(ef.available)} يوم فقط. لو انقبلت يصير عليه ${n(-ef.after)}` } : { text: `بأجر كامل من رصيده: ${n(ef.available)} يوم، ويبقى له ${n(ef.after)}` };
    if (ef.kind === "unpaid") return { tone: "warn", text: `بدون أجر: ينخصم من راتبه ${money(ef.amount)} ر.س` };
    if (ef.kind === "sick") return l.attachment ? { text: "معها تقرير طبي. أول 30 يوم في السنة بأجر كامل" } : { tone: "warn", text: "بدون تقرير طبي. أول 30 يوم في السنة بأجر كامل" };
    return { text: `بأجر كامل وما تنخصم من رصيده${STATUTORY.includes(l.leave_type) ? `. حق له بالنظام (المادة ${(S.meta.leave_types[l.leave_type] || {}).article})` : ""}` };
  }
  const FACTS = {
    leave(q) {
      return { facts: [effectFact(q.raw, q.raw.effect), ...coverageFacts(q.raw.coverage)].filter(Boolean), accept: "اقبل الإجازة", change: isSup() ? null : "اقبلها بنوع ثاني" };
    },
    fix(q) {
      const x = q.raw, r = x.day || { punches: [] }, out = [];
      const had = (y) => (y.in && y.out ? `${time(y.in)} – ${time(y.out)}` : y.in ? `دخل ${time(y.in)} وما بصم خروج` : y.out ? `خرج ${time(y.out)} وما بصم دخول` : "ما فيه بصمات");
      const shift = r.start ? `${r.shift_name} ${time(r.start)} – ${time(r.end)}` : null;
      if (x.kind === "excuse") {
        out.push(r.status === "absent" ? { text: `غايب ذاك اليوم (${shift}).${isSup() ? "" : ` الرفض يخصم عليه ${money((emp(q.eid).gross || 0) / Number(S.meta.settings.day_divisor))} ر.س`}` }
          : r.late ? { text: `وصل ${time(r.in)}، متأخر ${hm(r.late)}` } : { tone: "warn", text: `ما عليه غياب ولا تأخير ذاك اليوم: ${had(r)}` });
        return { facts: out, accept: "اقبل العذر" };
      }
      if (r.maybe) {
        const night = dayWord(r.maybe.date, true);
        out.push({ tone: "bad", text: `${dayWord(x.date, true)} يوم راحته` });
        out.push(r.maybe.in && r.maybe.out ? { tone: "bad", text: `غالبًا يقصد ليلة ${night}، وهي مكتملة: ${had(r.maybe)}. الطلب ما له داعي` } : { tone: "warn", text: `غالبًا يقصد ليلة ${night}: ${had(r.maybe)}` });
        if (!(r.maybe.in && r.maybe.out)) return { facts: out, accept: `أضفها على ليلة ${U.dayName(r.maybe.date, true)}`, body: { date: r.maybe.date }, change: "غيّر الوقت" };
      } else {
        out.push({ text: shift ? `شفته ${shift}` : "كان يوم راحته", tone: shift ? "" : "warn" }, { text: `بصماته: ${had(r)}` });
      }
      return { facts: out, accept: x.kind === "missing_both" ? "أضف البصمتين" : `أضف بصمة ${time("x " + x.time)}`, change: "غيّر الوقت", doubt: out.some((f) => f.tone === "bad") };
    },
    advance(q) {
      const a = q.raw, inst = a.monthly_installment || a.amount / Math.max(1, a.months), out = [], cap = a.gross * q.noConsent / 100;
      out.push(inst > a.gross / 2 ? { tone: "bad", text: `القسط ${money(inst)} أكثر من نصف راتبه (${money(a.gross)}). قلّل المبلغ أو زد الأشهر` }
        : { text: `ينخصم ${money(inst)} ر.س كل شهر من راتب ${MONTH(q.cycles[0].pay_date)}، يعني ${Math.round(inst / a.gross * 100)}% من راتبه ${money(a.gross)}` });
      out.push(a.outstanding ? { tone: "warn", text: `عليه ${money(a.outstanding)} ر.س من سلفة قبلها` } : { text: "ما عليه سلف ثانية" });
      out.push(a.employee_consent ? { text: "وافق خطيًا على الخصم" } : { tone: inst > cap ? "bad" : "", text: `ما وافق خطيًا، فالقسط ما يتجاوز ${money(cap)} ر.س (${q.noConsent}%)` });
      return { facts: out, accept: "اقبل السلفة", change: "غيّر المبلغ أو القسط", block: inst > a.gross / 2 };
    },
    swap(q) {
      const w = q.raw, a = w.shifts.requester, b = w.shifts.target, works = !a && b ? w.requester : !b && a ? w.target : null;
      return { facts: [{ text: `${short(w.requester)}: ${swapSide(a)} ← ${swapSide(b)}` }, { text: `${short(w.target)}: ${swapSide(b)} ← ${swapSide(a)}` },
        works ? { text: `${short(works)} يداوم يوم راحته. ما ينحسب له أوفر تايم إذا ارتاح يوم ثاني في نفس الأسبوع` } : null, { text: `${short(w.target)} موافق` }].filter(Boolean), accept: "اعتمد التبديل" };
    },
  };
  const WHY = { leave: ["ما فيه أحد يغطي", "أيام زحمة", "رصيدك ما يكفي"], fix: ["ما عندنا ما يثبت الوقت", "اليوم مكتمل أصلًا"], advance: ["عليك سلفة ما خلصت", "المبلغ كبير على راتبك"], swap: ["نحتاجك في شفتك", "بلّغتونا متأخر"] };

  // A decision waits six seconds before it is sent, so "تراجع" really undoes it: nothing reached the employee or the payroll.
  // It is sent at once if another decision is made, the page changes, or the browser is closed or hidden.
  let held = null;
  function hold(commit, after) {
    if (held) held.run();
    const me = { done: false };
    me.run = async () => {
      if (me.done) return;
      me.done = true; clearTimeout(me.timer); if (held === me) held = null;
      try { after(null, await commit()); } catch (e) { after(e); }
    };
    me.cancel = () => { if (me.done) return false; me.done = true; clearTimeout(me.timer); if (held === me) held = null; return true; };
    me.timer = setTimeout(me.run, 6000);
    held = me;
    return me;
  }
  window.addEventListener("pagehide", () => held && held.run());
  document.addEventListener("visibilitychange", () => { if (document.hidden && held) held.run(); });
  function bumpBadge(key, by) {
    document.querySelectorAll(`[data-badge=${key}] .badge`).forEach((b) => { const v = Number(b.textContent) + by; b.textContent = v; b.classList.toggle("hidden", v <= 0); });
  }

  const DONE = { leave: ["انقبلت إجازة", "انرفضت إجازة"], fix: ["انقبل طلب", "انرفض طلب"], advance: ["انقبلت سلفة", "انرفضت سلفة"], swap: ["انعتمد تبديل", "انرفض تبديل"] };
  function decisionMessage(q, ok, note) {
    const t = reqText(q), en = { leave: "leave request", fix: "attendance correction", advance: "salary advance", swap: "shift swap" }[q.kind];
    return tell(emp(q.eid), `أهلًا ${short(q.name)}، ${ok ? "انقبل" : "ما انقبل"} طلبك: ${t.what}، ${t.when}.${note ? `\n${note}` : ""}\nالتفاصيل: ${SITE()}`,
      `Hi ${(emp(q.eid).name_en || q.name).split(" ")[0]}, your ${en} (${q.on}) was ${ok ? "approved" : "not approved"}.${note ? `\n${note}` : ""}\nDetails: ${SITE()}`);
  }

  // The same card serves the Requests page and the sheet on Today. done(decision, body) is called with the choice.
  function decisionCard(q, done) {
    const t = reqText(q);
    const facts = h("ul", { class: "facts" });
    const acts = h("div", { class: "decide" });
    const box = h("div", { class: "req-open" }, t.words ? h("p", { class: "req-words", text: `«${t.words}»` }) : null, facts, acts);
    if (q.raw.attachment && !isSup()) box.insertBefore(h("a", { class: "req-file", href: `${q.url}/file`, target: "_blank", rel: "noopener", text: "افتح المرفق" }), facts);
    const info = FACTS[q.kind](q);
    facts.append(...info.facts.map((f) => h("li", { class: f.tone || null, text: f.text })));
    // when the facts point the other way, the lead moves with them
    const yes = h("button", { type: "button", class: "btn" + (info.doubt ? "" : " primary"), disabled: !!info.block, text: info.accept, onclick: () => done("approved", info.body || {}) });
    const no = h("button", { type: "button", class: "btn" + (info.doubt ? " primary" : ""), text: "ارفض" });
    acts.append(yes, no);
    if (info.change) acts.appendChild(h("button", { type: "button", class: "btn plain", text: info.change, onclick: () => CHANGE[q.kind](q, done, info.body) }));
    no.addEventListener("click", () => {
      const why = input("why", "", { placeholder: "السبب يوصل للموظف", maxlength: 200, "aria-label": "سبب الرفض" });
      const err = h("p", { class: "small bad-text hidden", text: "اكتب السبب أول، بيطلع للموظف مع الرفض" });
      const send = () => { if (!why.value.trim()) { err.classList.remove("hidden"); why.focus(); return; } done("rejected", { note: why.value.trim() }); };
      const pane = h("div", { class: "refuse" },
        q.kind === "leave" && STATUTORY.includes(q.raw.leave_type) ? h("p", { class: "small bad-text", text: "هذي الإجازة حق للموظف بالنظام. ارفضها بس إذا فيه خطأ في التاريخ أو ما فيه إثبات." }) : null,
        h("div", { class: "quick-why" }, WHY[q.kind].map((w) => h("button", { type: "button", text: w, onclick: () => { why.value = w; why.focus(); } }))), why, err,
        h("div", { class: "decide" }, h("button", { type: "button", class: "btn danger solid", text: `ارفض ${t.noun}`, onclick: send }), h("button", { type: "button", class: "btn plain", text: "رجوع", onclick: () => { pane.replaceWith(acts); no.focus(); } })));
      why.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); ev.stopPropagation(); send(); } });
      acts.replaceWith(pane); why.focus();
    });
    return box;
  }
  // Accepting on other terms is rare, so it is a sheet and not fields that everyone has to read past.
  const CHANGE = {
    leave(q, done) {
      const e = emp(q.eid), l = q.raw, types = Object.entries(S.meta.leave_types).filter(([, v]) => !v.gender || v.gender === e.gender);
      const type = select("leave_type", types.map(([k, v]) => [k, v.ar]), l.leave_type), eff = h("p", { class: "group-note" });
      const sync = async () => {
        const d = await api("GET", `/api/admin/leaves/effect?employee_id=${q.eid}&leave_type=${type.value}&start_date=${l.start_date}&end_date=${l.end_date}`).catch(() => null);
        const f = d && effectFact(Object.assign({}, l, { leave_type: type.value }), d.effect);
        eff.textContent = f ? f.text : "";
      };
      type.addEventListener("change", sync); sync();
      modal(`إجازة ${q.name}`, h("div", null, h("div", { class: "grid" }, field("تنحسب له كـ", type)), eff), [{ label: "اقبل الإجازة", kind: "primary", run: () => { done("approved", { leave_type: type.value }); } }], { guard: false });
    },
    fix(q, done, body) {
      const both = q.raw.kind === "missing_both", t = input("time", q.raw.time || "", { type: "time" }), t2 = both ? input("time_out", q.raw.time_out || "", { type: "time" }) : null;
      modal(`${q.name}، ${dayWord((body && body.date) || q.raw.date, true)}`, h("div", { class: "grid" }, field(both ? "الدخول" : "الوقت الصحيح", t), both ? field("الخروج", t2) : null), [{ label: both ? "أضف البصمتين" : "أضف البصمة", kind: "primary", run: () => {
        if (!t.value || (both && !t2.value)) throw new Error("حدد الوقت");
        done("approved", Object.assign({ time: t.value }, both ? { time_out: t2.value } : null, body));
      } }], { guard: false });
    },
    advance(q, done) {
      const a = q.raw, amt = input("approved_amount", a.amount, { type: "number", step: "0.01", inputmode: "decimal" }), months = select("m", Array.from({ length: 24 }, (_, i) => [i + 1, plural(i + 1, "شهر واحد", "شهرين", "أشهر", "شهر")]), a.months);
      const from = select("start_cycle", q.cycles.map((x) => [x.end, `راتب ${MONTH(x.pay_date)}`]), q.cycles[0].end);
      const out = h("div", { class: "result-line" }), inst = () => Math.round(Number(amt.value || 0) / Number(months.value) * 100) / 100;
      const sync = () => { clear(out).append(h("span", { text: "القسط كل شهر" }), h("b", { class: "num" + (inst() > a.gross / 2 ? " bad-text" : ""), text: money(inst()) })); };
      [amt, months].forEach((x) => x.addEventListener("input", sync)); sync();
      modal(`سلفة ${q.name}`, h("div", { class: "grid" }, field("المبلغ", amt), field("على", months), field("أول خصم من", from)), [{ label: "اقبل السلفة", kind: "primary", run: () => {
        if (inst() > a.gross / 2) throw new Error("القسط أكثر من نصف راتبه. قلّل المبلغ أو زد الأشهر");
        done("approved", { approved_amount: Number(amt.value), monthly_installment: inst(), start_cycle: from.value });
      } }], { foot: out, guard: false });
    },
  };
  const postDecision = (q, decision, body) => api("POST", `${q.url}/decide`, Object.assign({ decision }, body));
  const resultLine = (q, ok) => `${DONE[q.kind][ok ? 0 : 1]} ${short(q.name)}`;

  // From Today: the same card in a sheet; the page behind updates and the message keeps the way back.
  function openRequest(q, refresh) {
    const t = reqText(q);
    const m = modal(q.name, h("div", null, h("div", { class: "req-title" }, h("b", { text: t.what }), h("span", { text: t.when })), decisionCard(q, (decision, body) => {
      const ok = decision === "approved";
      document.querySelectorAll("dialog[open]").forEach((d) => { if (d !== m.dlg) { d.close(); d.remove(); } });
      m.close(); bumpBadge("req", -1); refresh(q.key);
      const w = hold(() => postDecision(q, decision, body), (e, r) => { if (e) { toast(e.message, true); route(); } else { retroNote(r); refreshBadges(); } });
      toast(resultLine(q, ok), false, { link: { label: "بلّغه بالواتساب", href: decisionMessage(q, ok, body.note) || "#" }, undo: () => { if (w.cancel()) { bumpBadge("req", 1); refresh(null); } } });
    })), [], { cls: "req-sheet" });
  }

  async function pageRequests() {
    await shifts();
    if (/[?&]all/.test(location.hash)) return requestsHistory();
    const [list, all] = await Promise.all([loadRequests(false), loadRequests(true)]);
    const want = (location.hash.match(/open=([a-z]+-\d+)/) || [])[1];
    let open = list.some((q) => q.key === want) ? want : list[0] && list[0].key;
    const out = h("div", { class: "queue" });
    const row = new Map();
    const count = () => list.filter((q) => !q.done).length;
    const sub = h("p");
    const say = () => { const k = count(); sub.textContent = k ? `${plural(k, "طلب واحد ينتظر", "طلبين ينتظرون", "طلبات تنتظر", "طلب ينتظر")} قرارك` : "ما فيه شي ينتظرك"; };
    function draw(q) {
      const t = reqText(q), el = row.get(q.key);
      clear(el); el.className = "req" + (q.done ? " done" : q.key === open ? " open" : "");
      if (q.done) {
        const ok = q.done.decision === "approved", link = decisionMessage(q, ok, q.done.body.note);
        el.append(h("div", { class: "req-done", role: "status" }, h("span", { class: ok ? "yes" : "no" }, icon(ok ? "check" : "out")), h("span", { class: "req-res", text: resultLine(q, ok) }),
          link ? h("a", { class: "btn plain", href: link, target: "_blank", rel: "noopener", text: "بلّغه بالواتساب", onclick: () => held && held.run() }) : null,
          q.done.wait.done ? null : h("button", { type: "button", class: "btn plain", text: "تراجع", onclick: () => { if (q.done.wait.cancel()) { q.done = null; bumpBadge("req", 1); show(q.key); } } })));
        return;
      }
      const head = h("button", { type: "button", class: "req-head", "aria-expanded": String(q.key === open), onclick: () => show(q.key === open ? null : q.key) },
        h("span", { class: "req-who", text: q.name }), h("span", { class: "req-what", text: t.what }), h("span", { class: "req-when", text: t.when }));
      el.append(head);
      if (q.key === open) el.append(decisionCard(q, (decision, body) => settle(q, decision, body)));
    }
    function show(key) { const old = open; open = key; for (const q of list) if (q.key === old || q.key === key) draw(q); say(); }
    function settle(q, decision, body) {
      document.querySelectorAll("dialog[open]").forEach((d) => { d.close(); d.remove(); });
      const wait = hold(() => postDecision(q, decision, body), (e, r) => {
        if (e) { q.done = null; toast(/معلّق|متاح/.test(e.message) ? `طلب ${short(q.name)} انحسم من شخص ثاني قبلك` : e.message, true); bumpBadge("req", 1); show(q.key); return; }
        draw(q); retroNote(r); refreshBadges();
      });
      q.done = { decision, body, wait };
      bumpBadge("req", -1);
      const i = list.indexOf(q), next = [...list.slice(i + 1), ...list.slice(0, i)].find((x) => !x.done);
      draw(q); open = null; show(next ? next.key : null);
      const nx = next && row.get(next.key).querySelector(".req-head");
      if (nx) { nx.focus({ preventScroll: true }); row.get(next.key).scrollIntoView({ block: "nearest", behavior: "smooth" }); }
      else empty();
    }
    function empty() { if (!count()) out.appendChild(h("p", { class: "calm", text: "خلصت كل الطلبات. أي طلب جديد يطلع هنا وفي صفحة اليوم." })); }
    for (const q of list) { row.set(q.key, h("section", { class: "req" })); out.appendChild(row.get(q.key)); draw(q); }
    if (!list.length) empty();
    say();
    const past = all.filter((q) => !q.status.startsWith("pending")).slice(0, 6);
    const add = isSup() ? null : U.menu([{ label: "إجازة لموظف", run: adminLeave }, { label: "سلفة لموظف", run: adminAdvance }], { label: "سجّل إجازة أو سلفة" });
    return h("div", null, h("div", { class: "page-head" }, h("div", null, h("h1", { text: "الطلبات" }), sub), h("div", { class: "btn-row" }, add)),
      h("div", { class: "with-aside" }, out,
        h("aside", { class: "aside" }, h("h2", { class: "aside-title", text: "آخر القرارات" }), past.length ? past.map((q) => pastRow(q)) : h("p", { class: "muted small", text: "ما فيه قرارات للحين." }),
          all.length > past.length ? h("a", { class: "more-link", href: "#/requests?all", text: "كل الطلبات السابقة" }) : null)));
  }
  function pastRow(q, tools) {
    const t = reqText(q), x = q.raw, f = ["leave", "advance"].includes(q.kind), word = { approved: f ? "انقبلت" : "انقبل", rejected: f ? "انرفضت" : "انرفض", cancelled: f ? "انلغت" : "انلغى", paid_off: "تسددت", declined: "رفضه الزميل", pending: "ينتظر", pending_admin: "ينتظر", pending_colleague: "عند زميله" }[q.status] || q.status;
    return h("div", { class: "past" }, h("div", null, h("b", { text: short(q.name) }), " ", h("span", { text: t.what })),
      h("div", { class: "small muted", text: [t.when, `${word}${x.decided_by_name ? ` من ${short(x.decided_by_name)}` : ""}${x.decided_at ? `، ${dayWord(x.decided_at.slice(0, 10))}` : ""}`].join("، ") }),
      x.admin_note ? h("div", { class: "small", text: `«${x.admin_note}»` }) : null, tools || null);
  }
  async function requestsHistory() {
    const all = (await loadRequests(true)).filter((q) => !q.status.startsWith("pending"));
    const who = select("who", empOptions("كل الموظفين"), ""), what = select("what", [["", "كل الأنواع"], ["leave", "إجازات"], ["fix", "تصحيح بصمة"], isSup() ? null : ["advance", "سلف"], ["swap", "تبديل شفت"]].filter(Boolean), "");
    const out = h("div", { class: "panel" });
    const draw = () => { const rows = all.filter((q) => (!who.value || String(q.eid) === who.value) && (!what.value || q.kind === what.value)); clear(out).append(...(rows.length ? rows.map((q) => pastRow(q, !isSup() && q.kind === "leave" && q.status === "approved" && q.raw.end_date >= (S.me.today || U.isoToday()) ? h("button", { type: "button", class: "btn sm ghost", text: "ألغِ الإجازة", onclick: async () => {
      const note = await U.promptBox(`إلغاء إجازة ${short(q.name)} (${span(q.raw.start_date, q.raw.end_date)})`, "السبب يوصل للموظف", "", true, "ألغِ الإجازة"); if (!note) return;
      retroNote(await postDecision(q, "cancelled", { note })); route();
    } }) : null)) : [h("p", { class: "calm", text: "ما فيه طلبات بهالاختيار." })])); };
    [who, what].forEach((x) => x.addEventListener("change", draw)); draw();
    return h("div", null, h("a", { href: "#/requests", class: "back" }, icon("chev", "ico back"), "الطلبات"), head("كل الطلبات السابقة"), h("div", { class: "filters" }, who, what), out);
  }

  // Leave entered by the management is approved at once, so what it does to pay, balance and the shift is shown before saving.
  async function adminLeave(eid) {
    const m = await meta(), fp = U.filePicker("أرفق ملف، مثل التقرير الطبي"), t0 = S.me.today || U.isoToday();
    const who = select("employee_id", empOptions(), typeof eid === "number" ? eid : null), type = h("select", { name: "leave_type" }), from = input("start_date", t0, { type: "date" }), to = input("end_date", t0, { type: "date" }), eff = h("ul", { class: "facts" });
    const common = ["annual", "sick", "emergency", "unpaid"], rank = (k) => (common.includes(k) ? common.indexOf(k) : 99);
    const types = () => { const g = emp(Number(who.value)).gender, was = type.value; clear(type).append(...Object.entries(m.leave_types).filter(([, v]) => !v.gender || v.gender === g).sort(([a], [b]) => rank(a) - rank(b)).map(([k, v]) => h("option", { value: k, text: v.ar }))); if (was && [...type.options].some((o) => o.value === was)) type.value = was; };
    let seq = 0;
    const sync = async () => {
      if (!from.value || !to.value) return;
      if (to.value < from.value) to.value = from.value;
      const my = ++seq, d = await api("GET", `/api/admin/leaves/effect?employee_id=${who.value}&leave_type=${type.value}&start_date=${from.value}&end_date=${to.value}`).catch(() => null);
      if (d && my === seq) clear(eff).append(...[{ text: nDays(d.days) }, effectFact({ leave_type: type.value, attachment: fp.input.files.length }, d.effect), ...coverageFacts(d.coverage)].filter(Boolean).map((f) => h("li", { class: f.tone || null, text: f.text })));
    };
    who.addEventListener("change", () => { types(); sync(); }); [type, from, to].forEach((x) => x.addEventListener("change", sync)); types(); sync();
    const f = h("div", null, h("div", { class: "grid" }, field("الموظف", who), field("النوع", type), field("من", from), field("إلى", to), field("ملاحظة", input("reason", "", { placeholder: "اختيارية" })), h("div", { class: "field" }, fp.el)), eff);
    modal("إجازة لموظف", f, [{ label: "سجّل الإجازة", kind: "primary", run: async () => {
      const d = formData(f); d.file = await U.fileToB64(fp.input.files[0]);
      const r = await api("POST", "/api/admin/leaves", d);
      await route({ quiet: true }); toast("تسجلت الإجازة");
      if (r.notes && r.notes.length) await alertBox("تسجلت، وانتبه", r.notes.join("، "), "فهمت", { ok: true });
      retroNote(r);
    } }], {});
  }
  async function adminAdvance(eid) {
    const d = await api("GET", "/api/admin/advances?status=pending");
    const who = select("employee_id", empOptions(), typeof eid === "number" ? eid : null), amt = input("amount", "", { type: "number", step: "0.01", min: 1, inputmode: "decimal", placeholder: "0" });
    const months = select("months", Array.from({ length: 24 }, (_, i) => [i + 1, plural(i + 1, "شهر واحد", "شهرين", "أشهر", "شهر")]), 1), from = select("start_cycle", d.cycles.map((x) => [x.end, `راتب ${MONTH(x.pay_date)}`]), d.cycles[0].end);
    const ok = h("input", { type: "checkbox", name: "employee_consent" }), foot = h("div", { class: "result-line" }), warn = h("p", { class: "group-note" });
    const inst = () => Math.round(Number(amt.value || 0) / Number(months.value) * 100) / 100, gross = () => emp(Number(who.value)).gross || 0, cap = () => gross() * d.max_no_consent_pct / 100;
    const sync = () => {
      const over = inst() > gross() / 2;
      clear(foot).append(h("span", { text: "القسط في كل مسير" }), h("b", { class: "num" + (over ? " bad-text" : ""), text: money(inst()) }));
      warn.textContent = over ? `أكثر من نصف راتبه (${money(gross())}). زد الأشهر.` : !ok.checked && inst() > cap() ? `بدون موافقته الخطية ينخصم ${money(cap())} كحد أعلى في الشهر (${d.max_no_consent_pct}%، المادة 92).` : "";
    };
    [who, amt, months, ok].forEach((x) => x.addEventListener("input", sync)); sync();
    const f = h("div", null, h("div", { class: "grid" }, field("الموظف", who), field("المبلغ", amt), field("على", months), field("أول خصم من", from), field("السبب", input("reason", "", { placeholder: "اختياري" })), h("label", { class: "check" }, ok, "عندي موافقته الخطية على الخصم")), warn);
    modal("سلفة لموظف", f, [{ label: "سجّل السلفة", kind: "primary", run: async () => {
      if (!(Number(amt.value) > 0)) { amt.focus(); throw new Error("اكتب المبلغ"); }
      await api("POST", "/api/admin/advances", Object.assign(formData(f), { monthly_installment: inst() })); await route({ quiet: true }); toast("تسجلت السلفة");
    } }], { foot });
  }

  // ------------------------------------------------------------ payroll
  async function pagePayroll() {
    const d = await api("GET", "/api/admin/payroll");
    const st = S.meta.settings;
    const tb = h("tbody");
    const open = (x) => x.status !== "published" || !x.paid_at;
    const past = d.runs.filter((x) => !(x.cycle_end === d.previous.end && open(x)) && x.cycle_end !== d.current.end);
    const costDiff = (r) => { const b = d.runs.find((x) => x.cycle_end < r.cycle_end); if (!b) return null; const v = Math.round((r.totals.cost - b.totals.cost) * 100) / 100; return v ? h("div", { class: "sub num", text: `${v > 0 ? "+" : "−"}${money(Math.abs(v))}` }) : null; };
    for (const r of past) {
      const t = r.totals || {};
      tb.appendChild(h("tr", { class: "click", onclick: () => { location.hash = `#/payroll/${r.id}`; } },
        h("td", null, h("b", { text: monthOf(r) }), h("div", { class: "sub", text: `${shortDate(r.cycle_start)} – ${shortDate(r.cycle_end)}` })),
        h("td", { class: "tnum", text: t.employees || 0 }), h("td", { class: "end" }, sar(t.earned === undefined ? t.gross : t.earned)), h("td", { class: "end" }, t.ot_pay ? sar(t.ot_pay) : nil()),
        h("td", { class: "end" }, t.deductions ? sar(t.deductions, "−") : nil()), h("td", { class: "end net" }, h("b", null, sar(t.net))), h("td", { class: "end" }, sar(t.cost), costDiff(r)),
        h("td", null, r.paid_at ? h("span", { class: "chip ok", text: `تحوّل ${shortDate(r.paid_at.slice(0, 10))}` }) : chip(RUN_ST, r.status))));
    }
    if (!d.runs.length) tb.appendChild(h("tr", null, h("td", { colspan: 8, class: "empty", text: "ما فيه مسيرات للحين." })));
    const compute = async (end) => {
      const r = await api("POST", "/api/admin/payroll/compute", { cycle_end: end });
      location.hash = `#/payroll/${r.id}`;
    };
    // what is due leads the page: the cycle that has ended and is not published yet
    const due = d.runs.find((x) => x.cycle_end === d.previous.end), cur = d.runs.find((x) => x.cycle_end === d.current.end);
    const left = due ? Math.round((U.parseD(due.pay_date) - U.parseD(S.me.today || U.isoToday())) / 864e5) : 0;
    const when = (x) => `${shortDate(x.pay_date)}${left > 0 ? `، ${plural(left, "بكرة", "بعد يومين", "أيام باقية", "يوم باقي")}` : ""}`;
    const SAY = { draft: S.me.id === d.approver_id ? "مسودة، ما انرفعت لك للحين" : "مسودة، راجعها وارفعها", submitted: "ينتظر الموافقة", approved: due && due.paid_at ? "تحوّل، باقي تنشر القسائم" : "معتمد، باقي التحويل", published: "القسائم وصلت الموظفين، وباقي تسجّل التحويل" };
    const slab = !due ? h("section", { class: "slab run-slab" }, h("div", { class: "rs-top" }, h("div", null, h("h2", { text: `دورة ${date(d.previous.end, { month: "long" })} خلصت` }), h("p", { text: `${shortDate(d.previous.start)} – ${shortDate(d.previous.end)}` })),
        h("div", { class: "rs-do" }, h("button", { class: "btn primary", text: "احسب المسير", onclick: () => compute(d.previous.end) }))))
      : !open(due) ? null
        : h("section", { class: "slab run-slab" }, h("div", { class: "rs-top" }, h("div", null, h("h2", { text: `رواتب ${MONTH(due.pay_date)}` }),
          h("div", { style: { margin: "2px 0 6px" } }, h("span", { class: "figure", text: money(due.totals.net) }), h("span", { class: "unit", text: "ر.س" })), h("p", { style: { margin: 0 }, text: `${SAY[due.status] || RUN_ST[due.status][0]}. الصرف ${when(due)}.` })),
          h("div", { class: "rs-do" }, h("a", { class: "btn primary", href: `#/payroll/${due.id}`, text: "افتح المسير" }))));
    const rule = (k, v) => [h("dt", { text: k }), h("dd", { text: v })];
    return h("div", null,
      head("الرواتب", null, cur ? h("a", { class: "btn", href: `#/payroll/${cur.id}`, text: `تقدير ${date(d.current.end, { month: "long" })}` })
        : h("button", { class: "btn", text: `تقدير ${date(d.current.end, { month: "long" })}`, onclick: () => compute(d.current.end) })),
      slab, past.length ? h("h2", { style: { margin: "26px 4px 10px" }, text: "مسيرات سابقة" }) : null,
      !past.length && slab ? null : h("div", { class: "table-wrap" }, h("table", { class: "pay-table" }, h("thead", null, h("tr", null,
        ["الشهر", "الموظفين", "الرواتب", "أوفر تايم", "حسميات", "الصافي", "تكلفته على المقهى", ""].map((t, i) => h("th", { class: i >= 2 && i <= 6 ? "end" : "", text: t })))), tb)),
      h("details", { class: "panel rules", style: { marginTop: "16px" } }, h("summary", { text: "كيف ينحسب الراتب" }),
        h("dl", null,
          rule("أجر اليوم", `إجمالي الراتب ÷ ${st.day_divisor}. الغياب يُخصم بأجر يوم عن كل يوم.`),
          rule("الأوفر تايم", "كل ساعات العمل في يوم الراحة أو الإجازة الرسمية أو التغطية، ومعها وقت الاستراحة، بأجر الساعة + 50% من أجر الساعة الأساسي (المادة 107). ولو ارتاح يوم ثاني في نفس الأسبوع ينحسب تبديل."),
          rule("فوق الحد", st.pay_structural_ot ? `الساعات المجدولة فوق ${st.daily_max_hours} ساعات في اليوم أو ${st.weekly_max_hours} ساعة في الأسبوع تُصرف أوفر تايم تلقائيًا (المادة 98).` : "الساعات المجدولة فوق الحد اليومي ما تُصرف تلقائيًا (فعّلها من الإعدادات)."),
          rule("بعد الشفت", st.ot_after_shift ? `ينحسب أوفر تايم إذا وصل ${st.ot_after_shift_min_minutes} دقيقة.` : "البقاء بعد نهاية الشفت ما ينحسب أوفر تايم (حسب إعداداتكم)."),
          rule("التأخير", `إذا تأخر أكثر من ${st.grace_late_minutes} دقائق ينخصم كل التأخير بأجر الدقيقة، ونفس الشي للخروج المبكر بعد ${st.grace_early_minutes} دقائق.`),
          rule("الإجازة المرضية", "أول 30 يوم كامل، 60 يوم بثلاثة أرباع الأجر، 30 يوم بدون أجر خلال السنة (المادة 117)."),
          rule("الزيادة", "الراتب الجديد ينحسب من يومه، والأيام قبله على الراتب القديم."), rule("تكلفته على المقهى", "الصافي + التأمينات (حصة الموظف والمقهى) + أقساط السلف المخصومة."),
          rule("السلف والحسم", "قسط السلفة بدون موافقة خطية لا يتجاوز 10% من الأجر، ومجموع الحسميات لا يتجاوز نصف الأجر (المادتين 92 و93)."))));
  }

  // ------------------------------------------------------- one payroll run
  const payName = (r) => `رواتب ${date(r.pay_date, { month: "long" })}${near(r.pay_date) ? "" : ` ${r.pay_date.slice(0, 4)}`}`;
  const nEmp = (k) => plural(k, "موظف واحد", "موظفين", "موظفين", "موظف");
  const nChanges = (k) => (k ? plural(k, "تعديل واحد", "تعديلين", "تعديلات", "تعديل") : "بدون تعديلات");
  const CAT = { bonus: "مكافأة", allowance: "بدل", penalty: "جزاء", damages: "تلفيات", consented: "بموافقته الخطية", court: "حكم قضائي", retro: "فرق من دورة سابقة", other: "" };
  const RUN_KEY = (id) => `mhr_bank_file_${id}`;      // on this browser: the bank file was downloaded, so the next step is to record the transfer
  const gotFile = { get(id) { try { return localStorage.getItem(RUN_KEY(id)); } catch (e) { return null; } }, set(id) { try { localStorage.setItem(RUN_KEY(id), "1"); } catch (e) { /* storage off */ } } };

  // Everything changed by hand, one entry per change, the same bonus for everyone said once.
  const sameNet = (a, b) => Math.abs(a - b) < 0.005;
  function handChanges(r) {
    const out = [];
    for (const l of r.lines) {
      for (const e of l.edits || []) {
        const hours = e.field === "ot" && e.qty != null ? [hm(e.system_qty * 60), hm(e.qty * 60)] : null;
        out.push({ eid: l.employee_id, name: l.name_ar, what: e.label.replace("خصم ", ""), from: e.system, to: e.value, hours, effect: Math.round(e.sign * (e.value - e.system) * 100) / 100, note: e.note, by: e.by, at: e.at, field: e.field });
      }
    }
    const bonus = new Map();
    for (const a of r.adjustments) {
      const k = [a.kind, a.amount, a.note, a.category].join("|");
      if (!bonus.has(k)) bonus.set(k, []);
      bonus.get(k).push(a);
    }
    for (const list of bonus.values()) {
      const a = list[0], sign = a.kind === "addition" ? 1 : -1, many = list.length > 2;
      for (const x of many ? [a] : list) {
        out.push({ eid: many ? null : x.employee_id, name: many ? (list.length === r.lines.length ? "كل الموظفين" : nEmp(list.length)) : x.name_ar, what: x.note, cat: CAT[x.category] || (sign > 0 ? "إضافة" : "حسم"),
          effect: sign * x.amount * (many ? list.length : 1), each: many ? x.amount : null, by: x.created_by, at: x.created_at, retro: x.category === "retro" });
      }
    }
    return out;
  }
  const signed = (v) => h("span", { class: "num " + (v > 0 ? "up" : v < 0 ? "down" : "") }, (v > 0 ? "+" : v < 0 ? "−" : "") + money(Math.abs(v)));

  // What is not settled in this cycle, with the fix beside it. Built from the cycle's own days, so every line has a date.
  // What is not settled in this cycle, each line with the fix beside it. The server works it out; this gives it words.
  function pointRow(c, r, { draft, openLine, recalc }) {
    const first3 = (a) => `${andList(a.slice(0, 3).map(short))}${a.length > 3 ? ` و${a.length - 3} غيرهم` : ""}`;
    if (c.kind === "negative") return needRow({ text: `صافي ${short(c.name)} بالسالب: ${money(c.net)}`, sub: "ما يرتفع المسير لين تعدّله. ثبّت صافيه على صفر، وسجّل الباقي حسم في الدورة الجاية", tone: "bad-text", act: draft ? small("عدّله", async () => openLine(c.employee_id), "primary") : null });
    if (c.kind === "request") return needRow({ text: `${short(c.name)}: ${c.what} ${c.key.startsWith("leave") ? "ما انحسمت" : "ما انحسم"}`, sub: span(c.date, c.end || c.date), open: draft ? async () => { const q = (await loadRequests(false)).find((x) => x.key === c.key); if (q) openRequest(q, () => route({ quiet: true })); else route({ quiet: true }); } : null });
    if (c.kind === "absent") {
      const items = c.dates.map((date) => ({ employee_id: c.employee_id, name: c.name, date }));
      return needRow({ text: `${short(c.name)} ${gone(c.employee_id)} ${nDays(c.dates.length)} وما انخصم شي`, sub: "ما وصلت له أي بصمة في الدورة. أكّد الغياب، أو تأكد من رقم بصمته",
        act: draft ? h("span", { class: "need-two" }, small("أكّد", () => markDays(c.name, items, "confirmed", "غياب مؤكد", recalc)), small("بعذر", () => excuseDays(c.name, items, recalc), "ghost")) : null });
    }
    if (c.kind === "data") return needRow({ text: `${c.word} ناقص ${c.all ? "لكل الموظفين" : `${li(first3(c.names))}`}`, sub: c.field === "iban" ? "بدونه ما ينزلون في ملف البنك" : "البنك ومدد يطلبونه في ملف الرواتب", act: draft ? h("a", { class: "btn sm", href: c.ids.length === 1 ? `#/employees/${c.ids[0]}` : "#/employees", text: "كمّله" }) : null });
    const row = punchRow(c, recalc);
    return draft ? row : needRow({ text: row.querySelector("b").textContent, sub: row.querySelector("small").textContent });
  }

  async function pageRun(id) {
    let r = await api("GET", `/api/admin/payroll/runs/${id}`);
    if (r.status === "draft" && r.lines.some((l) => l.edit_key === undefined && !l.settled)) {   // a draft worked out by an earlier version
      await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end });
      r = await api("GET", `/api/admin/payroll/runs/${id}`);
    }
    const last = r.previous, lastNet = last ? last.lines : {}, lastMonth = last ? MONTH(last.pay_date) : "";
    const t = r.totals, L = r.lines, ap = r.approver, me = !!(ap && ap.me);
    const stage = r.status === "draft" ? "draft" : r.status === "submitted" ? "sent" : r.paid_at ? (r.status === "published" ? "done" : "paid") : r.status === "published" ? "published" : "approved";
    const draft = stage === "draft", sent = stage === "sent", points = r.checks, changes = handChanges(r);
    const today = S.me.today || U.isoToday(), boss = ap ? short(ap.name) : "";
    const at = (ts) => { const x = ts.slice(0, 10); return `${x === today ? "اليوم" : dayWord(x)} ${time(ts)}`; };

    const redraw = async () => { await route({ quiet: true }); };
    const recalc = async (msg) => { await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end }); await redraw(); if (typeof msg === "string") toast(msg); };
    const act = async (a, body, msg, opts) => { await api("POST", `/api/admin/payroll/runs/${r.id}/${a}`, body || {}); refreshBadges(); await redraw(); window.scrollTo({ top: 0 }); if (msg) toast(msg, false, opts); };
    const openLine = (eid) => { const i = L.findIndex((l) => l.employee_id === eid); if (i > -1 && !L[i].settled) paySheet(r, i, { edit: draft, lastNet, lastMonth, redraw, boss: me ? "" : boss }); };
    const waRun = `https://wa.me/?text=${encodeURIComponent(`${payName(r)} جاهزة وتنتظر موافقتك. الصافي ${money(t.net)} ريال.\n${SITE()}/admin#/payroll/${r.id}`)}`;
    const payDay = dayWord(r.pay_date, true);

    // ---- the slab: what goes out, the sum that makes it, where the run stands, and one sentence on what happens next
    const steps = ["التجهيز", ap ? (me ? "موافقتك" : `موافقة ${boss}`) : null, "التحويل", "القسائم"].filter(Boolean), k = ap ? 1 : 0;
    const now = { draft: 0, sent: 1, approved: k + 1, published: k + 1, paid: k + 2, done: steps.length }[stage];
    const stepper = h("ol", { class: "stepper", "aria-label": "خطوات المسير" }, steps.map((label, i) => {
      const done = i < now || (stage === "published" && i === steps.length - 1);
      return h("li", { class: done ? "done" : i === now ? "now" : null, "aria-current": i === now ? "step" : null, text: label });
    }));
    const eq = [["الرواتب", t.earned], ["أوفر تايم", t.ot_pay, "+"], ["مكافآت", t.additions, "+"], ["حسميات", t.deductions, "−"]].filter((x, i) => !i || x[1]);
    const diff = last ? Math.round((t.net - last.net) * 100) / 100 : null;
    const state = {
      draft: () => (!r.finished ? `تقدير للحين. الدورة تنتهي ${dayWord(r.cycle_end, true)}، والرفع يفتح بعدها.` : me ? "تحت التجهيز. بيوصلك للموافقة أول ما ينرفع." : null),
      sent: () => (me ? `رفعه ${short(r.submitted_by_name)} ${at(r.submitted_at)}.` : `عند ${boss} من ${at(r.submitted_at)}. مقفل لين يرد، وتقدر تسحبه لو تبي تعدّل.`),
      approved: () => `${me ? "وافقت عليه" : r.approved_by_name ? `وافق ${short(r.approved_by_name)}` : "معتمد"} ${at(r.approved_at)}. باقي التحويل من البنك.`,
      published: () => "القسائم عند الموظفين. باقي تسجّل إن التحويل تم.",
      paid: () => `تحوّلت الرواتب ${dayWord(r.paid_at.slice(0, 10), true)}. باقي تنشر القسائم للموظفين.`,
      done: () => `تحوّلت الرواتب ${dayWord(r.paid_at.slice(0, 10), true)}، والقسائم عند الموظفين. أي فرق بعدها ينزل في المسير الجاي.`,
    }[stage]();
    const slab = h("section", { class: "slab run-slab" },
      h("div", { class: "rs-cap", text: `صافي التحويل ${li(nEmp(L.filter((l) => !l.settled).length))}` }), h("div", null, h("span", { class: "figure", text: money(t.net) }), h("span", { class: "unit", text: "ر.س" })),
      h("ul", { class: "eq" }, eq.map(([label, v, sign]) => h("li", null, h("span", { text: label }), h("b", null, sign ? h("i", { "aria-hidden": "true", text: sign }) : null, h("span", { class: "num", style: { fontSize: "inherit", color: "inherit" }, text: money(v) })))),
        t.gosi_employer ? h("li", { class: "aside" }, h("span", { text: "وتأمينات على المقهى" }), h("b", { class: "num", text: money(t.gosi_employer) })) : null),
      last ? h("p", { class: "eq-foot" }, diff ? `${diff > 0 ? "أكثر" : "أقل"} من ${lastMonth} بـ ` : `نفس ${lastMonth}`, diff ? h("b", { class: "num", text: money(Math.abs(diff)) }) : null) : null,
      stepper, state ? h("p", { class: "state", text: state }) : null,
      sent && r.changed.length ? h("p", { class: "state alarm", text: `تغيّر حضور أو طلبات ${andList(r.changed.map(short))} بعد ما ارتفع المسير. حدّث الأرقام قبل الموافقة.` }) : null);

    // ---- what the other one wrote: his letter, his words
    const note = (who, when, text, ...more) => h("div", { class: "said state-box" }, U.avatar(who), h("div", null, h("p", { class: "small muted", text: `${who}، ${when}` }), h("p", { class: "said-text", text }), more));
    const back = r.returned, since = back && me && sent ? L.filter((l) => !sameNet(l.net, back.net[l.employee_id] || 0)) : [];
    const about = r.return_note ? L.find((l) => r.return_note.includes(short(l.name_ar))) : null;
    const letters = [
      draft && r.return_note ? note(r.returned_by_name || boss, `رجّعه ${at(r.returned_at)}`, r.return_note, about && !me ? h("button", { type: "button", class: "btn sm", text: `افتح راتب ${short(about.name_ar)}`, onclick: () => openLine(about.employee_id) }) : null) : null,
      sent && r.submit_note ? note(r.submitted_by_name, "كتب مع المسير", r.submit_note) : null,
      back && me && sent ? note(ap.name, `رجّعته ${at(back.at)}`, back.note, h("div", { class: "since" }, h("p", { class: "small", text: since.length ? "تغيّر من وقتها:" : "ما تغيّر شي من وقتها." }),
        since.map((l) => h("button", { type: "button", class: "since-row", onclick: () => openLine(l.employee_id) }, h("b", { text: short(l.name_ar) }), h("span", null, "الصافي ", h("span", { class: "num", text: money(l.net) }), " بدل ", h("span", { class: "num", text: money(back.net[l.employee_id] || 0) })), signed(Math.round((l.net - (back.net[l.employee_id] || 0)) * 100) / 100))))) : null].filter(Boolean);

    // ---- before submitting (or, for the approver, what was left open)
    const rowOf = (c) => pointRow(c, r, { draft: draft && !me, openLine, recalc });
    const checklist = (draft && !me) || (sent && points.length) ? h("section", { class: "block needs" }, h("h2", null, draft ? "قبل ما ترفعه" : "ما انحسم قبل الرفع", points.length ? h("span", { class: "count tnum", text: points.length }) : null),
      points.length ? h("ul", null, points.slice(0, 5).map(rowOf), points.length > 5 ? h("li", null, h("details", { class: "rest" }, h("summary", { text: `و${points.length - 5} بعد` }), h("ul", null, points.slice(5).map(rowOf)))) : null) : h("p", { class: "calm", text: "كل البصمات والطلبات في الدورة محسومة." })) : null;

    // ---- what was changed by hand, and why
    const undoOf = (c) => async () => {
      await api("PUT", `/api/admin/payroll/runs/${r.id}/lines/${c.eid}`, c.field === "ot" ? { ot_reset: true } : { overrides: { [c.field]: null } });
      await recalc(`رجع حساب النظام ${li(short(c.name))}`);
    };
    const byName = (by) => (r.names[by] ? r.names[by].split(" ")[0] : "");
    const changeRow = (c) => h("li", { class: "need change" },
      h(c.eid ? "button" : "div", { type: c.eid ? "button" : null, class: "need-open", onclick: c.eid ? () => openLine(c.eid) : null }, h("span", { class: "need-text" },
        h("b", { text: `${c.eid ? short(c.name) : c.name}: ${c.what}` }),
        c.field ? h("small", null, c.hours ? `${c.hours[1]} بدل ${c.hours[0]}` : [h("span", { class: "num", text: money(c.to) }), " بدل ", h("span", { class: "num", text: money(c.from) })]) : h("small", { text: [c.cat, c.each ? `${money(c.each)} لكل واحد` : ""].filter(Boolean).join("، ") }),
        c.field ? h("small", { class: c.note ? "why" : "warn-text", text: c.note ? `«${c.note}»` : "بدون سبب" }) : null)),
      h("div", { class: "change-eff" }, signed(c.effect), draft && !me && c.field ? h("button", { type: "button", class: "linkish", text: "رجّعه", onclick: () => undoOf(c)().catch((e) => toast(e.message, true)) }) : byName(c.by) ? h("small", { text: byName(c.by) }) : null));
    const handBox = h("section", { class: "block needs" }, h("h2", null, me ? `وش عدّل ${short(r.submitted_by_name || "اللي جهّزه")}` : "تعديلاتك على حساب النظام", changes.length ? h("span", { class: "count tnum", text: changes.length }) : null),
      changes.length ? h("ul", null, changes.map(changeRow)) : h("p", { class: "calm", text: "المسير كله على حساب النظام." }),
      r.waived.length && draft ? h("p", { class: "small muted", text: `شلت من هذا المسير: ${r.waived.map((a) => `تسوية ${short(a.name_ar)} ${money(a.amount)}`).join("، ")}.` }) : null,
      changes.length ? h("p", { class: "block-foot" }, "الصافي على حساب النظام ", h("span", { class: "num", text: money(t.system_net) }), "، وبعد التعديلات ", h("span", { class: "num", text: money(t.net) })) : null);

    // ---- people: three figures and their reasons in words, instead of nine columns of dashes
    const plus = (l) => [l.ot_pay ? `أوفر تايم ${(l.by_amount || []).includes("ot") ? "" : hm(l.ot_minutes)}`.trim() : null, ...l.additions.map((a) => a.note)].filter(Boolean);
    const minus = (l) => [l.absent_deduction ? `غياب ${l.absent_days ? nDays(l.absent_days) : ""}`.trim() : null, l.late_deduction ? `تأخير ${hm(l.late_minutes + l.early_minutes)}` : null, l.unpaid_leave_deduction ? "إجازة بدون أجر" : null, l.sick_deduction ? "إجازة مرضية" : null,
      l.advance_deduction ? "قسط سلفة" : null, ...l.deductions.map((a) => a.note), l.gosi_employee ? "تأمينات" : null].filter(Boolean);
    const up = (l) => Math.round((l.ot_pay + l.additions.reduce((s, x) => s + x.amount, 0)) * 100) / 100;
    const vs = (l) => (lastNet[l.employee_id] === undefined ? null : Math.round((l.net - lastNet[l.employee_id]) * 100) / 100);
    const cell = (v, words, sign) => h("td", null, v ? h("span", { class: "num" }, sign + money(v)) : null, words.length ? h("small", { text: words.join("، ") }) : null);
    const touched = new Set(changes.filter((c) => c.field).map((c) => c.eid));
    const peopleRow = (l) => {
      if (l.settled) return h("tr", null, h("td", null, h("b", { text: l.name_ar })), h("td", { colspan: last ? 5 : 4, class: "muted small", text: `انصرف راتبه في المخالصة، ${dayWord(l.settled.date)}` }));
      const d = vs(l), odd = d !== null && Math.abs(d) >= 300;
      return h("tr", { class: "click", tabindex: "0", "data-key": `line-${l.employee_id}`, onclick: () => openLine(l.employee_id), onkeydown: rowKeys },
        h("td", null, h("b", { text: l.name_ar }), touched.has(l.employee_id) ? [" ", h("span", { class: "hand", title: "فيه تعديل باليد", text: "معدّل" })] : null),
        h("td", null, h("span", { class: "num", text: money(l.earned) }), l.segments && l.segments.length ? h("small", { text: l.segments.map((x) => `${nDays(x.days)} على ${money(x.gross)}`).join("، ") }) : l.employed_days < l.cycle_days ? h("small", { text: `عن ${nDays(l.employed_days)} من ${l.cycle_days}` }) : null),
        cell(up(l), plus(l), "+"), cell(l.total_deductions, minus(l), "−"),
        h("td", { class: "net" }, h("b", { class: "num" + (l.net < 0 ? " bad-text" : ""), text: money(l.net) })),
        last ? h("td", { class: "vs" + (odd ? " odd" : "") }, d === null ? h("span", { class: "muted", text: "جديد" }) : sameNet(d, 0) ? h("span", { class: "muted", text: "نفسه" }) : signed(d)) : null);
    };
    function rowKeys(ev) {
      if (ev.target !== ev.currentTarget) return;
      const to = ev.key === "ArrowDown" ? ev.currentTarget.nextElementSibling : ev.key === "ArrowUp" ? ev.currentTarget.previousElementSibling : null;
      if (to) { ev.preventDefault(); to.focus(); }
    }
    const people = h("section", { class: "block" }, h("div", { class: "block-head" }, h("h2", { text: "الموظفين" }), draft && !me ? h("button", { type: "button", class: "btn sm", text: "مكافأة أو حسم لأكثر من واحد", onclick: () => bulkPay(r, redraw) }) : null),
      h("table", { class: "people", "data-nocard": "1" }, h("thead", null, h("tr", null, ["الموظف", "الراتب", "زيادات", "حسميات", "الصافي", last ? `عن ${lastMonth}` : null].filter(Boolean).map((x) => h("th", { text: x })))),
        h("tbody", null, L.map(peopleRow)),
        h("tfoot", null, h("tr", null, h("td", { text: "المجموع" }), [[t.earned, ""], [t.ot_pay + t.additions, "+"], [t.deductions, "−"]].map(([v, s]) => h("td", null, h("span", { class: "num", text: (v ? s : "") + money(v) }))), h("td", { class: "net" }, h("b", { class: "num", text: money(t.net) })), last ? h("td", null, signed(diff)) : null))));

    // ---- the one action, always at the foot of the page
    const stop = points.some((c) => c.block);
    const dock = (primary, ...others) => h("div", { class: "dock" }, h("div", { class: "dock-sum" }, h("b", { class: "num", text: money(t.net) }), h("small", { text: `${nEmp(t.employees)}، ${nChanges(changes.length)}` })), h("div", { class: "dock-acts" }, others.filter(Boolean), primary));
    const link = { link: { label: "بلّغه بالواتساب", href: waRun } };
    const submit = () => submitSheet(r, { points, changes, boss, go: (msg, early) => act("submit", { note: msg, early }, `وصل المسير ${boss}`, link) });
    const giveBack = async () => {
      const text = await U.promptBox(`ترجيع المسير ${li(short(r.submitted_by_name))}`, "وش المطلوب تعديله؟", "", true, "رجّعه");
      if (text) await act("return", { note: text }, `رجع المسير ${li(short(r.submitted_by_name))}`);
    };
    const approve = async () => {
      if (!await U.confirmBox(`${ap ? "توافق على" : "تعتمد"} ${payName(r)}؟`, `${money(t.net)} ريال ${li(nEmp(t.employees))}. بعدها ينقفل المسير ويجهز للتحويل.`, ap ? "وافق" : "اعتمد")) return;
      try { await act("approve", { seen: r.computed_at }, ap ? "وافقت على المسير" : "انعتمد المسير"); } catch (e) { toast(e.message, true); route({ quiet: true }); }
    };
    const pull = () => act("return", {}, "رجع المسير لك، تقدر تعدّل عليه", { undo: () => act("submit", {}, `رجع المسير عند ${boss}`) });
    const btn = (text, run, cls) => h("button", { type: "button", class: "btn " + (cls || ""), text, onclick: () => Promise.resolve(run()).catch((e) => toast(e.message, true)) });
    const file = (cls) => h("a", { class: "btn " + cls, href: `/api/admin/payroll/runs/${r.id}/export.csv`, text: "نزّل ملف البنك", onclick: () => { gotFile.set(r.id); setTimeout(redraw, 600); } });
    const paid = (cls) => btn("سجّل التحويل", () => paidSheet(r, redraw), cls);
    const publish = () => act("publish", {}, "وصلت القسائم للموظفين");
    const foot = {
      draft: () => (me || !r.finished ? null : ap ? dock(h("button", { type: "button", class: "btn primary", disabled: stop, text: `ارفعه ${li(boss)}`, onclick: submit })) : dock(btn("اعتمد المسير", approve, "primary"))),
      sent: () => (me ? (r.changed.length ? dock(btn("حدّث الأرقام", () => recalc("تحدثت الأرقام"), "primary"), btn("رجّعه بملاحظة", giveBack)) : dock(btn("وافق", approve, "primary"), btn("رجّعه بملاحظة", giveBack))) : dock(h("a", { class: "btn", href: waRun, target: "_blank", rel: "noopener", text: "ذكّره بالواتساب" }), btn("اسحبه", pull, "plain"))),
      approved: () => (gotFile.get(r.id) ? dock(paid("primary"), file("plain")) : dock(file("primary"), paid("plain"))),
      published: () => dock(paid("primary"), file("plain")),
      paid: () => dock(btn("انشر القسائم", publish, "primary"), file("plain")),
      done: () => null,
    }[stage]();
    const reopen = async () => {
      if (await U.confirmBox("إعادة فتح المسير", `يرجع مسودة وتنلغى الموافقة${ap ? `، ويحتاج موافقة ${boss} من جديد` : ""}. القسائم تختفي من عند الموظفين لين تنشرها مرة ثانية.`, "أعد فتحه", true)) await act("reopen", {}, "رجع المسير مسودة");
    };
    const unpay = async () => { if (await U.confirmBox("إلغاء تسجيل التحويل", "استخدمها إذا سجّلته بالغلط والرواتب ما تحوّلت فعلًا.", "الغِ التسجيل", true)) await act("unpaid", {}, "انلغى تسجيل التحويل"); };
    const early = async () => { if (await U.confirmBox("ترفعه قبل ما تخلص الدورة؟", `باقي أيام لين ${dayWord(r.cycle_end)}. النظام بيعتبرهم دوام كامل، وأي غياب أو أوفر تايم فيها ينزل تسوية في المسير الجاي. تنفع لصرف الرواتب قبل العيد.`, "كمّل")) { if (ap) submitSheet(r, { points, changes, boss, early: true, go: (msg) => act("submit", { note: msg, early: true }, `وصل المسير ${boss}`, link) }); else await act("approve", { early: true, seen: r.computed_at }, "انعتمد المسير"); } };
    const safe = (f) => () => Promise.resolve(f()).catch((e) => toast(e.message, true));
    const more = U.menu([{ label: "ملف Excel", href: `/api/admin/payroll/runs/${r.id}/export.xlsx` }, { label: "ملف Word للطباعة", href: `/api/admin/payroll/runs/${r.id}/export.docx` },
      !draft && !sent ? { label: "ملف البنك (CSV)", href: `/api/admin/payroll/runs/${r.id}/export.csv` } : null,
      stage === "approved" ? { label: "انشر القسائم قبل التحويل", run: safe(publish) } : null,
      draft && !me ? { label: "أعد حساب المسير", run: safe(() => recalc("انحسب من جديد من آخر البصمات")) } : null, draft && !me && !r.finished ? { label: "ارفعه قبل نهاية الدورة", run: safe(early) } : null,
      r.paid_at ? { label: "سجّلت التحويل بالغلط", run: safe(unpay), danger: true } : !draft && !sent ? { label: "أعد فتح المسير", run: safe(reopen), danger: true } : null]);
    // the approver reads what was changed first; the preparer sees what is left to settle first
    const pair = (me ? [handBox, checklist] : [checklist, handBox]).filter(Boolean);
    const versions = r.versions.length ? h("p", { class: "group-note", text: `انفتح بعد اعتماده ${r.versions.map((v) => `${at(v.created_at)} (كان صافيه ${money(v.totals.net || 0)})`).join("، و")}.` }) : null;
    return h("div", { class: "run" + (foot ? " has-dock" : "") },
      h("a", { href: "#/payroll", class: "back" }, icon("chev", "ico back"), "الرواتب"),
      head(payName(r), `دورة ${span(r.cycle_start, r.cycle_end)}، والصرف ${payDay}`, more),
      letters, slab, h("div", { class: pair.length > 1 ? "pair" : null, style: pair.length > 1 ? null : { marginTop: "16px" } }, pair), people, versions, foot);
  }

  function submitSheet(r, { points, changes, boss, go }) {
    const msg = input("msg", "", { placeholder: "مثل: زدت أوفر تايم أحمد لأنه غطى عن خوان", maxlength: 300 });
    const no = changes.filter((c) => c.field && !c.note);
    modal(`رفع ${payName(r)}`, h("div", null,
      h("dl", { class: "recap" }, h("dt", { text: "الصافي" }), h("dd", { class: "num", text: money(r.totals.net) }), h("dt", { text: "تعديلاتك" }), h("dd", { text: changes.length ? nChanges(changes.length) : "ما فيه" }), h("dt", { text: "أشياء ما انحسمت" }), h("dd", { class: points.length ? "warn-text" : null, text: points.length || "ما فيه" })),
      points.length ? h("p", { class: "small muted", text: `بيشوفها ${boss} مع المسير. ارجع وحلّها لو تبي يوافق أسرع.` }) : null,
      no.length ? h("p", { class: "small warn-text", text: `تعديل ${andList([...new Set(no.map((c) => short(c.name)))])} بدون سبب. غالبًا بيسألك عنه.` }) : null,
      h("div", { class: "grid" }, field(`رسالة ${li(boss)}، اختيارية`, msg)),
      h("p", { class: "group-note", text: `بعد الرفع ينقفل التعديل لين يرد ${boss}. تقدر تسحبه أي وقت قبل ما يوافق.` })),
    [{ label: `ارفعه ${li(boss)}`, kind: "primary", run: () => go(msg.value.trim()) }], { guard: false });
  }
  function paidSheet(r, redraw) {
    const today = S.me.today || U.isoToday(), day = input("date", today < r.pay_date ? today : r.pay_date, { type: "date", max: today });
    const pub = h("input", { type: "checkbox", checked: true }), ready = r.status === "published";
    modal("تسجيل التحويل", h("div", null, h("div", { class: "grid" }, field("تاريخ التحويل", day), ready ? null : h("label", { class: "check" }, pub, "انشر القسائم للموظفين الحين")),
      h("p", { class: "group-note", text: "بعد التسجيل ما ينفتح المسير. أي فرق ينزل تسوية في المسير الجاي." })),
    [{ label: "تم التحويل", kind: "primary", run: async () => {
      await api("POST", `/api/admin/payroll/runs/${r.id}/paid`, { date: day.value });
      if (!ready && pub.checked) await api("POST", `/api/admin/payroll/runs/${r.id}/publish`, {});
      setTimeout(async () => { await redraw(); toast("تسجل التحويل" + (pub.checked && !ready ? "، والقسائم وصلت الموظفين" : "")); }, 0);
    } }], { foot: h("div", { class: "result-line" }, h("span", { text: "المبلغ" }), h("b", { class: "num", text: money(r.totals.net) })), guard: false });
  }

  // The same bonus or deduction for several people: choose who, see what it adds up to, one save.
  function bulkPay(r, redraw) {
    let kind = "addition";
    const amount = input("amount", "", { type: "number", step: "0.01", min: "0", inputmode: "decimal", placeholder: "0" }), name = input("note", "", { placeholder: "مثل: عيدية" });
    const picks = r.lines.map((l) => ({ l, el: h("input", { type: "checkbox", checked: true }) }));
    const foot = h("div", { class: "result-line" });
    const sel = () => picks.filter((p) => p.el.checked);
    const sync = () => { const k = sel().length, v = Number(amount.value || 0); clear(foot).append(h("span", { text: k ? `${money(v)} × ${k}` : "اختر موظف" }), h("b", { class: "num", text: `${kind === "addition" ? "+" : "−"}${money(v * k)}` })); };
    const seg = h("div", { class: "seg wide-seg" }, [["addition", "زيادة"], ["deduction", "حسم"]].map(([k, t]) => h("button", { type: "button", "aria-pressed": String(k === kind), text: t, onclick: (ev) => { kind = k; [...seg.children].forEach((b) => b.setAttribute("aria-pressed", "false")); ev.currentTarget.setAttribute("aria-pressed", "true"); chips(); sync(); } })));
    const quick = h("div", { class: "quick-why" });
    const chips = () => clear(quick).append(...(kind === "addition" ? ["عيدية", "مكافأة أداء", "إكراميات", "بدل وجبات"] : ["تلفيات بموافقتهم", "خصم بموافقتهم الخطية"]).map((w) => h("button", { type: "button", text: w, onclick: () => { name.value = w; amount.value ? null : amount.focus(); } })));
    const all = h("button", { type: "button", class: "btn plain sm", text: "ولا واحد", onclick: () => { const on = !sel().length; picks.forEach((p) => { p.el.checked = on; }); all.textContent = on ? "ولا واحد" : "الكل"; sync(); } });
    amount.addEventListener("input", sync); picks.forEach((p) => p.el.addEventListener("change", sync)); chips(); sync();
    modal("لأكثر من واحد", h("div", null, seg, h("div", { class: "grid" }, field("المبلغ لكل واحد", amount), field("الاسم في القسيمة", name)), quick,
      h("div", { class: "block-head", style: { marginTop: "16px" } }, h("h3", { class: "sheet-h", text: "لمين" }), all), h("div", { class: "grid" }, picks.map((p) => h("label", { class: "check" }, p.el, p.l.name_ar)))),
    [{ label: "ضيفها للمسير", kind: "primary", run: async () => {
      const who = sel(), v = Number(amount.value || 0);
      if (!(v > 0)) { amount.focus(); throw new Error("اكتب المبلغ"); }
      if (!name.value.trim()) { name.focus(); throw new Error("اكتب الاسم اللي يطلع في القسيمة"); }
      if (!who.length) throw new Error("اختر موظف واحد على الأقل");
      const one = (id) => api("POST", "/api/admin/pay-adjustments", { cycle_end: r.cycle_end, employee_id: id, kind, category: kind === "addition" ? "bonus" : "consented", amount: v, note: name.value.trim() });
      if (who.length === r.lines.length) await one("all"); else for (const p of who) await one(p.l.employee_id);
      await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end });
      const fixed = r.lines.filter((x) => who.some((p) => p.l === x) && (x.edits || []).some((e) => e.field === "net")).map((x) => short(x.name_ar));
      setTimeout(async () => { await redraw(); if (fixed.length) alertBox(`ما زاد صافي ${andList(fixed)}`, "لأن صافيه مكتوب باليد. افتح راتبه وعدّل الصافي، أو رجّعه للحساب.", "فهمت", { ok: true }); else toast(`انضافت ${li(nEmp(who.length))}`); }, 0);
    } }], { foot });
  }

  // ------------------------------------------------------- one employee's pay
  // It reads like his payslip. A figure opens only when it is tapped, so nothing changes by accident; the system's figure,
  // the reason and the way back stay under every changed line, and the net at the foot follows every keystroke.
  function paySheet(r, i, ctx) {
    const l = r.lines[i], edit = ctx.edit, dayRate = l.gross / Number(S.meta.settings.day_divisor);
    const editOf = Object.fromEntries((l.edits || []).map((e) => [e.field, e]));
    const r2 = (v) => Math.round((v + Number.EPSILON) * 100) / 100;
    const val = (el) => { const v = parseFloat(String(el.value).replace(/,/g, "")); return Number.isFinite(v) ? v : 0; };
    const numIn = (v, label, attrs) => h("input", Object.assign({ type: "number", step: "0.01", min: "0", inputmode: "decimal", value: v, "aria-label": label, "data-enter": "1", onfocus: (ev) => ev.target.select() }, attrs || {}));
    const WHYS = { ot: ["اتفقنا على الساعات", "ما كان لازم يبقى"], late: ["كان عنده إذن", "خطأ في البصمة"], absent: ["كان عنده إذن", "خطأ في البصمة"], earned: ["اتفقنا عليه"], advance: ["أجّلناه لهالشهر"], gosi: ["حسب فاتورة التأمينات"], net: ["اتفقنا عليه"] };
    const F = [], ITEMS = [];
    let open = null, itemsTouched = false, m = null;
    const total = () => r2(F.filter((f) => f.field !== "net").reduce((s, f) => s + f.sign * f.v, 0) + ITEMS.reduce((s, x) => s + (x.kind === "addition" ? 1 : -1) * x.amount, 0));
    const fixed = () => F.find((f) => f.field === "net" && f.mode !== "system");
    const mark = () => { if (m) m.touch(); };

    // one line of the payslip
    function line(o) {
      const was = editOf[o.field];
      const f = Object.assign({ sys: was ? was.system : o.now, sysQ: null, v: o.now, q: null, note: (was && was.note) || "", by: was && was.by,
        mode: !was ? "system" : was.by_day ? "days" : was.qty != null ? "qty" : "amount" }, o);
      f.touched = false;
      f.el = h("div", { class: "pl" });
      f.changed = () => f.mode !== "system" && !(o.field !== "net" && sameNet(f.v, f.sys) && f.mode === "amount");
      f.reset = () => { f.mode = "system"; f.v = f.sys; f.q = f.sysQ; f.note = ""; f.touched = true; if (f.days) f.days.forEach((x) => { x.minutes = x.system; x.edited = false; }); f.days = f.days && f.days.filter((x) => x.kind !== "manual"); mark(); if (open === f) open = null; drawAll(); };
      F.push(f);
      return f;
    }
    const qtyWord = (f, q) => (f.unit === "hm" ? hm(q) : f.unit === "day" ? nDays(q) : "");
    function draw(f) {
      const el = clear(f.el), changed = f.changed(), isOpen = open === f;
      el.className = "pl" + (changed ? " changed" : "") + (isOpen ? " open" : "");
      const sub = f.q !== null && f.q !== undefined && f.mode !== "amount" && f.unit ? `${qtyWord(f, f.q)}${f.each ? ` × ${money(f.each)}` : ""}` : f.hint || "";
      const label = [h("span", { class: "pl-label" }, h("b", { text: f.label }), sub ? h("small", { text: sub }) : null), h("span", { class: "pl-val" }, h("span", { class: "num", text: (f.sign < 0 && f.v ? "−" : "") + money(f.v) }))];
      el.appendChild(edit ? h("button", { type: "button", class: "pl-head", "aria-expanded": String(isOpen), onclick: () => toggle(f) }, label, icon("chev", "chev")) : h("div", { class: "pl-head" }, label));
      if (changed && !isOpen) {
        el.appendChild(h("div", { class: "pl-was" }, h("span", null, f.field === "net" ? "بالحساب " : "النظام ", h("span", { class: "num", text: money(f.field === "net" ? total() : f.sys) }), f.unit && f.sysQ != null ? ` (${qtyWord(f, f.sysQ)})` : "", f.note ? `، «${f.note}»` : "", f.touched || !r.names[f.by] ? "" : `، ${r.names[f.by].split(" ")[0]}`),
          edit ? h("button", { type: "button", class: "linkish", text: "رجّعه", onclick: f.reset }) : null));
      }
      if (isOpen) el.appendChild(editor(f));
    }
    function toggle(f) { const old = open; open = open === f ? null : f; if (old && old !== f) draw(old); draw(f); if (open) { const x = f.el.querySelector(".pl-edit input"); if (x) x.focus(); f.el.scrollIntoView({ block: "nearest", behavior: "smooth" }); } else f.el.querySelector(".pl-head").focus({ preventScroll: true }); }

    function editor(f) {
      const amount = numIn(f.field === "net" && f.mode === "system" ? "" : f.v, `${f.label}، المبلغ`);
      const warn = h("p", { class: "small warn-text" });
      const why = h("input", { type: "text", value: f.note, placeholder: ctx.boss ? `السبب، يشوفه ${ctx.boss} وقت الموافقة` : "السبب", maxlength: 200, "aria-label": "سبب التعديل", "data-enter": "1" });
      let qty = null, qtyEl = null;
      const setQty = (q) => { f.q = q; if (qty) qty.set ? qty.set(q) : (qty.value = q); };
      const paint = () => {
        const less = f.sign * (f.v - f.sys) < -0.005;
        const base = F.find((x) => x.field === "net") === f ? r2(f.v - total()) : null;
        warn.textContent = base !== null ? (f.mode === "system" ? "" : Math.abs(base) < 0.005 ? "نفس الحساب، ما يتغير شي" : base > 0 ? `بينزل في القسيمة بند "تسوية الصافي" +${money(base)}` : `هذا يخصم ${money(-base)} من الموظف باسم "تسوية الصافي". يحتاج موافقته الخطية أو سبب نظامي (المادة 92)`)
          : f.field === "ot" && less ? `أقل من حساب النظام بـ ${money(f.sys - f.v)}. أجر الساعات الإضافية حق للموظف (المادة 107)` : less ? `هذا ينقص راتبه ${money(Math.abs(f.v - f.sys))}. اكتب السبب` : "";
        if (qtyEl) qtyEl.classList.toggle("dim", f.mode === "amount");
        foot();
      };
      const changedNow = () => { if (!f.touched && f.note) { why.placeholder = `كان السبب «${f.note}». اكتب الجديد`; f.note = why.value = ""; } f.touched = true; mark(); if (f.dayBox) f.dayBox(); paint(); };
      amount.addEventListener("input", () => { f.v = r2(val(amount)); f.mode = f.field !== "net" && sameNet(f.v, f.sys) ? "system" : f.field === "net" && amount.value === "" ? "system" : "amount"; if (f.mode === "system") setQty(f.sysQ); changedNow(); });
      why.addEventListener("input", () => { f.note = why.value; f.touched = true; mark(); });
      if (f.unit === "day") {
        qty = numIn(f.q ?? "", `${f.label}، أيام`, { step: "0.5", max: 31 });
        qty.addEventListener("input", () => { f.q = val(qty); f.v = r2(f.rate(f.q)); f.mode = f.q === f.sysQ ? "system" : "qty"; if (f.mode === "system") f.v = f.sys; amount.value = f.v; changedNow(); });
        qtyEl = h("label", { class: "box" }, h("small", { text: "الأيام" }), h("span", { class: "box-in" }, qty, "يوم"));
      } else if (f.unit === "hm") {
        qty = hmInput(f.q || 0, "أوفر تايم", (v) => { f.q = v; f.mode = v === f.sysQ ? "system" : "qty"; f.v = f.mode === "system" ? f.sys : r2(f.rate(v)); amount.value = f.v; changedNow(); });
        qty.el.querySelectorAll("input").forEach((x) => x.setAttribute("data-enter", "1"));
        qtyEl = h("div", { class: "box" }, h("small", { text: "الساعات" }), qty.el);
      }
      const chips = h("div", { class: "quick-why" }, (WHYS[f.field] || ["اتفقنا عليه"]).map((w) => h("button", { type: "button", text: w, onclick: () => { why.value = f.note = w; f.touched = true; mark(); } })));
      const box = h("div", { class: "pl-edit" },
        h("div", { class: "boxes" }, qtyEl, h("label", { class: "box" }, h("small", { text: "المبلغ" }), h("span", { class: "box-in" }, amount, "ر.س"))),
        f.days ? dayList(f, () => { setQty(f.q); amount.value = f.v; changedNow(); }) : null, warn, why, chips,
        h("div", { class: "pl-foot" }, f.changed() || f.mode !== "system" ? h("button", { type: "button", class: "btn plain", text: f.field === "net" ? "الغِه وخله بالحساب" : `رجّع حساب النظام ${money(f.sys)}`, onclick: f.reset }) : h("span", { class: "small muted", text: f.field === "net" ? "" : `حساب النظام ${money(f.sys)}` }),
          h("button", { type: "button", class: "btn", text: "تمام", onclick: () => toggle(f) })));
      box.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !(ev.ctrlKey || ev.metaKey) && ev.target.matches("input")) { ev.preventDefault(); ev.stopPropagation(); toggle(f); } });
      paint();
      return box;
    }
    // overtime by day: closed until asked for; days already changed come first
    function dayList(f, after) {
      const list = h("div", { class: "days" }), sum = () => f.days.reduce((s, x) => s + x.minutes, 0);
      const set = (x, v, on) => { x.minutes = v; x.edited = on; f.mode = f.days.some((d) => d.edited) ? "days" : "system"; f.q = sum(); f.v = f.mode === "system" ? f.sys : r2(f.days.reduce((s, d) => s + d.minutes / 60 * (d.rate || l.ot_rate), 0)); after(); };
      const rowOf = (x) => {
        const sub = h("small"), el = h("div", { class: "day" });
        const box = hmInput(x.minutes, otDayName(x), (v) => { set(x, v, v !== x.system || x.kind === "manual"); word(); });
        const word = () => { el.classList.toggle("changed", !!x.edited); clear(sub).append(otDayInfo(x), x.edited && x.kind !== "manual" ? `، النظام ${hm(x.system)} ` : " ", x.edited ? h("button", { type: "button", class: "linkish", text: x.kind === "manual" ? "احذفه" : "رجّعه", onclick: () => { if (x.kind === "manual") { x.minutes = 0; x.edited = true; x.gone = true; el.remove(); set(x, 0, true); } else { box.set(x.system); set(x, x.system, false); word(); } } }) : ""); };
        el.append(h("div", { class: "day-name" }, h("b", { text: otDayName(x) }), sub), box.el); word();
        return el;
      };
      const add = h("input", { type: "date", min: l.cycle_start, max: l.cycle_end, "aria-label": "يوم ما حسبه النظام", "data-enter": "1" });
      add.addEventListener("change", () => { const k = add.value; if (!k || k < l.cycle_start || k > l.cycle_end || f.days.some((x) => x.key === k)) return; const x = { key: k, kind: "manual", system: 0, minutes: 60, edited: true }; f.days.push(x); set(x, 60, true); list.insertBefore(rowOf(x), list.lastChild); add.value = ""; });
      const fill = () => { clear(list).append(...f.days.filter((x) => !x.gone).sort((a, b) => (b.edited ? 1 : 0) - (a.edited ? 1 : 0) || (a.key < b.key ? -1 : 1)).map(rowOf), h("label", { class: "day" }, h("span", { class: "day-name" }, h("b", { text: "يوم ما حسبه النظام" })), add)); };
      const d = h("details", { class: "day-box" }, h("summary", { text: `عدّل يوم بيومه (${plural(f.days.length, "يوم واحد", "يومين", "أيام", "يوم")})` }), list);
      d.addEventListener("toggle", () => { if (d.open && !list.firstChild) fill(); });
      return d;
    }

    // ---- his lines
    // a missing day costs one daily wage, and a day worked is never paid less than a day
    const days = Number(S.meta.settings.day_divisor), mean = l.days_gross ?? l.gross, daysPay = (q) => (q <= 0 ? 0 : q >= l.cycle_days ? mean : Math.max(mean - mean / days * (l.cycle_days - q), mean / days * Math.min(q, days)));
    const Q = (field, now) => (editOf[field] && editOf[field].system_qty != null ? editOf[field].system_qty : now);
    const earned = line({ field: "earned", label: "الراتب عن الدورة", sign: 1, now: l.earned, unit: "day", q: l.employed_days, sysQ: Q("earned", l.employed_days), rate: daysPay });
    const ot = line({ field: "ot", label: "أوفر تايم", sign: 1, now: l.ot_pay, unit: "hm", q: l.ot_minutes, sysQ: l.ot_system_minutes ?? l.ot_minutes, each: l.segments && l.segments.length ? null : l.ot_rate, rate: (v) => v / 60 * l.ot_rate, days: (l.ot_items || []).map((x) => Object.assign({}, x)) });
    const absent = line({ field: "absent", label: "غياب", sign: -1, now: l.absent_deduction, unit: "day", q: l.absent_days, sysQ: Q("absent", l.absent_days), each: l.daily_wage, rate: (q) => q * dayRate });
    const late = line({ field: "late", label: "تأخير وخروج مبكر", sign: -1, now: l.late_deduction, hint: l.late_minutes + l.early_minutes ? hm(l.late_minutes + l.early_minutes) : "" });
    const more = [["unpaid", "إجازة بدون أجر", l.unpaid_leave_deduction, l.unpaid_leave_days ? nDays(l.unpaid_leave_days) : ""], ["sick", "إجازة مرضية", l.sick_deduction, ""], ["advance", "قسط السلفة", l.advance_deduction, l.advances[0] ? `يبقى عليه ${money(l.advances[0].balance_after)}` : l.advance_balance ? `عليه ${money(l.advance_balance)}` : ""], ["gosi", "التأمينات", l.gosi_employee, l.gosi_base ? `من ${money(l.gosi_base)}` : ""]]
      .map(([field, label, now, hint]) => line({ field, label, sign: -1, now, hint }));
    const net = line({ field: "net", label: "الصافي مكتوب باليد", sign: 1, now: editOf.net ? editOf.net.value : 0 });
    net.sys = 0;
    const shown = new Set(F.filter((f) => f.field !== "net" && (f.v || editOf[f.field])).concat(earned, editOf.net ? net : []));

    // ---- bonuses and deductions by name
    function item(a, fresh) {
      const add = a.kind === "addition", x = { id: a.id, kind: a.kind, category: a.category || (add ? "bonus" : "consented"), note: a.note || "", amount: a.amount || 0, reference: "", el: h("div", { class: "pl" }), open: !!fresh, fresh: !!fresh };
      const retro = x.category === "retro";
      const shut = () => { x.open = false; x.fresh = false; paint(); };
      const paint = () => {
        const el = clear(x.el); el.className = "pl" + (x.open ? " open" : "");
        const label = [h("span", { class: "pl-label" }, h("b", { text: x.note || (add ? "زيادة جديدة" : "حسم جديد") }), h("small", { text: CAT[x.category] || (add ? "إضافة" : "حسم") })), h("span", { class: "pl-val" }, h("span", { class: "num", text: (add ? "" : "−") + money(x.amount) }))];
        el.appendChild(edit ? h("button", { type: "button", class: "pl-head", "aria-expanded": String(x.open), onclick: () => { x.open = !x.open; paint(); } }, label, icon("chev", "chev")) : h("div", { class: "pl-head" }, label));
        if (!x.open) return;
        const note = h("input", { type: "text", value: x.note, placeholder: add ? "اسمها في القسيمة" : "السبب في القسيمة", maxlength: 200, disabled: retro, "aria-label": "الاسم في القسيمة", "data-enter": "1" }), amt = numIn(x.amount || "", "المبلغ");
        const cat = add || retro ? null : select("cat", [["consented", "بموافقته الخطية"], ["penalty", "جزاء بعد تحقيق"], ["damages", "تلفيات (المادة 91)"], ["court", "حكم قضائي"]], x.category, { "aria-label": "سند الحسم" });
        const ref = h("input", { type: "text", value: x.reference, placeholder: "رقم أو تاريخ محضر التحقيق", maxlength: 80, class: x.category === "penalty" ? null : "hidden", "data-enter": "1" });
        const live = () => { x.note = note.value; x.amount = r2(val(amt)); x.reference = ref.value; itemsTouched = true; mark(); foot();
          el.querySelector(".pl-label b").textContent = x.note || (add ? "زيادة جديدة" : "حسم جديد"); el.querySelector(".pl-val .num").textContent = (add ? "" : "−") + money(x.amount); };
        [note, amt, ref].forEach((e) => e.addEventListener("input", live));
        if (cat) cat.addEventListener("change", () => { x.category = cat.value; ref.classList.toggle("hidden", x.category !== "penalty"); live(); });
        const box = h("div", { class: "pl-edit" }, h("div", { class: "boxes" }, h("label", { class: "box grow" }, h("small", { text: add ? "الاسم" : "السبب" }), h("span", { class: "box-in text" }, note)), h("label", { class: "box" }, h("small", { text: "المبلغ" }), h("span", { class: "box-in" }, amt, "ر.س"))),
          add && x.fresh ? h("div", { class: "quick-why" }, [["موظف الشهر", "bonus"], ["مكافأة أداء", "bonus"], ["عيدية", "bonus"], ["بدل مناوبة", "allowance"]].map(([t, c]) => h("button", { type: "button", text: t, onclick: () => { note.value = t; x.category = c; live(); amt.focus(); } }))) : null,
          cat ? h("div", { class: "boxes" }, h("label", { class: "box grow" }, h("small", { text: "سند الحسم" }), cat), ref) : null,
          h("div", { class: "pl-foot" }, h("button", { type: "button", class: "btn plain danger-text", text: "احذفه", onclick: () => { ITEMS.splice(ITEMS.indexOf(x), 1); x.el.remove(); itemsTouched = true; mark(); drawAll(); } }), h("button", { type: "button", class: "btn", text: "تمام", onclick: shut })));
        box.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !(ev.ctrlKey || ev.metaKey) && ev.target.matches("input")) { ev.preventDefault(); ev.stopPropagation(); shut(); } });
        el.appendChild(box);
        if (fresh && x.fresh) setTimeout(() => note.focus(), 30);
      };
      x.paint = paint; ITEMS.push(x); if (fresh) { itemsTouched = true; mark(); }
      return x;
    }
    r.adjustments.filter((a) => a.employee_id === l.employee_id).forEach((a) => item(a));

    // ---- layout
    const his = h("div", { class: "pay-list" }), off = h("div", { class: "pay-list" }), tail = h("div"), result = h("div", { class: "net-line" });
    const reveal = (f) => { shown.add(f); drawAll(); toggle(f); };
    const addMenu = (label, items) => { const list = items.filter(Boolean); return !edit ? null : h("div", { class: "pl-add" }, list.length > 1 ? U.menu(list, { label }) : h("button", { type: "button", class: "btn plain menu-btn", text: label, onclick: list[0].run })); };
    function drawAll() {
      const inS = (f) => shown.has(f);
      clear(his).append(...[earned, ot].filter(inS).map((f) => (draw(f), f.el)), ...ITEMS.filter((x) => x.kind === "addition").map((x) => (x.paint(), x.el)));
      const a = addMenu("زيادة", [{ label: "مكافأة أو بدل", run: () => { item({ kind: "addition" }, true); drawAll(); } }, inS(ot) ? null : { label: "أوفر تايم", run: () => reveal(ot) }]); if (a) his.append(a);
      clear(off).append(...[absent, late, ...more].filter(inS).map((f) => (draw(f), f.el)), ...ITEMS.filter((x) => x.kind === "deduction").map((x) => (x.paint(), x.el)));
      const b = addMenu("حسم", [inS(absent) ? null : { label: "أيام غياب", run: () => reveal(absent) }, inS(late) ? null : { label: "تأخير", run: () => reveal(late) }, { label: "حسم ثاني", run: () => { item({ kind: "deduction" }, true); drawAll(); } }]); if (b) off.append(b);
      if (!off.children.length) off.append(h("p", { class: "calm", text: "ما عليه حسميات." }));
      clear(tail);
      if (inS(net) && (net.mode !== "system" || open === net)) { draw(net); tail.append(h("div", { class: "pay-list" }, net.el)); }
      else if (edit) tail.append(h("button", { type: "button", class: "linkish quiet", text: "اكتب الصافي بنفسك بدل الحساب", onclick: () => reveal(net) }));
      foot();
    }
    const startNet = l.net;
    function foot() {
      const v = fixed() ? net.v : total(), d = r2(v - l.system_net), moved = r2(v - startNet);
      clear(result).append(h("div", null, h("small", { text: "الصافي" }), h("b", { class: "num", text: money(v) })),
        h("small", { class: "net-note" }, Math.abs(moved) >= 0.01 ? [h("span", null, "كان ", h("span", { class: "num", text: money(startNet) })), signed(moved)] : Math.abs(d) >= 0.01 ? [h("span", null, "النظام ", h("span", { class: "num", text: money(l.system_net) })), signed(d)] : "على حساب النظام"));
    }
    const lastNet = ctx.lastNet[l.employee_id], at = l.attendance;
    const facts = [`حضر ${nDays(at.present)}`, at.off_worked ? `داوم ${plural(at.off_worked, "يوم راحة واحد", "يومين راحة", "أيام راحة", "يوم راحة")}` : null, at.missing_punch ? `${plural(at.missing_punch, "بصمة ناقصة", "بصمتين ناقصتين", "بصمات ناقصة", "بصمة ناقصة")}` : null, lastNet !== undefined ? `صافيه في ${ctx.lastMonth} ${money(lastNet)}` : null].filter(Boolean).join("، ");
    const body = h("div", { class: "pay" }, h("p", { class: "pay-facts" }, facts, " ", h("a", { class: "linkish", href: `#/attendance?employee=${l.employee_id}`, text: "أيامه" })),
      l.warnings.filter((w) => !/بصمات ناقصة|الأوفر تايم بعد/.test(w)).map((w) => h("p", { class: "pay-warn", text: w })),
      h("h3", { class: "sheet-h", text: "له" }), his, h("h3", { class: "sheet-h", text: "عليه" }), off, tail);
    drawAll();

    const url = `/api/admin/payroll/runs/${r.id}/lines/${l.employee_id}`;
    async function save() {
      for (const x of ITEMS) {
        if (!x.note.trim()) { x.open = true; x.paint(); throw new Error("اكتب اسم المكافأة أو سبب الحسم"); }
        if (!(x.amount > 0)) { x.open = true; x.paint(); throw new Error(`اكتب مبلغ "${x.note.trim()}"`); }
      }
      const changed = F.filter((f) => f.touched);
      // a figure that lowers his pay needs a reason; the others only invite one
      const mute = changed.find((f) => f.mode !== "system" && !f.note.trim() && (f.field === "net" ? f.v < total() - 0.005 : f.sign * (f.v - f.sys) < -0.005));
      if (mute) { if (open !== mute) toggle(mute); throw new Error(`اكتب سبب تعديل "${mute.label}"، لأنه ينقص راتبه`); }
      const send = { overrides: {}, seen: l.edit_key };
      for (const f of changed) {
        const why = f.note.trim();
        if (f.field === "ot" && f.mode === "system") send.ot_reset = true;
        else if (f.field === "ot" && f.mode === "days") {
          send.overrides.ot = null; send.ot_items = {}; send.note = why;
          for (const x of f.days) { const b = (l.ot_items || []).find((d) => d.key === x.key); if (x.edited || (b && b.edited)) send.ot_items[x.key] = x.edited ? x.minutes : null; }
        } else send.overrides[f.field] = f.mode === "system" ? null : f.mode === "amount" ? { amount: f.v, note: why } : { qty: f.unit === "hm" ? f.q / 60 : f.q, note: why };
      }
      if (itemsTouched) send.items = ITEMS.map((x) => ({ id: x.id, kind: x.kind, category: x.category, note: x.note.trim(), amount: x.amount, reference: x.reference }));
      const res = changed.length || itemsTouched ? await api("PUT", url, send) : null;
      if (!res) return;
      landed(`line-${l.employee_id}`);
      setTimeout(async () => { await ctx.redraw(); toast(`انحفظ راتب ${short(l.name_ar)}: ${money(res.line.net)}`); }, 0);
    }
    const go = (k) => (r.lines[k] ? () => paySheet(r, k, ctx) : null);
    m = modal(l.name_ar, body, edit ? [{ label: "حفظ", kind: "primary", run: save }] : [], { foot: result, cls: "pay-sheet", nav: { prev: go(i - 1), next: go(i + 1) } });
  }

  // ---------------------------------------------------------- documents
  async function pageDocuments() {
    const d = await api("GET", "/api/admin/documents"), days = S.meta.settings.doc_alert_days;
    const live = d.documents.filter((x) => x.emp_status === "active" && !x.old), soon = live.filter((x) => x.days_left !== null && x.days_left <= days);
    const all = Object.values(live.reduce((o, x) => { (o[x.employee_id] = o[x.employee_id] || []).push(x); return o; }, {}));
    let tab = soon.length || !d.missing.length ? "soon" : "missing";
    const out = h("div", { class: "needs" });
    const row = (x, name) => {
      const l = x.days_left;
      return needRow({ text: name ? `${short(x.name_ar)}: ${x.type_ar}` : x.type_ar, tone: l !== null && l < 0 ? "bad-text" : l !== null && l <= 30 ? "warn-text" : null, open: () => documentForm(x),
        sub: [l === null ? "بدون تاريخ انتهاء" : l < 0 ? `انتهت من ${nDays(-l)}، ${dayWord(x.expiry_date)}` : l === 0 ? "تنتهي اليوم" : `تنتهي بعد ${nDays(l)}، ${dayWord(x.expiry_date)}`, x.number].filter(Boolean).join("، "),
        act: h("span", { class: "need-two" }, x.file_name ? h("a", { class: "btn sm ghost", href: `/api/admin/documents/${x.id}/file`, target: "_blank", rel: "noopener", text: "الملف" }) : null, l !== null && l <= days ? small("جدّدها", async () => documentForm({ employee_id: x.employee_id, doc_type: x.doc_type, renew: true })) : null) });
    };
    const TYPE = { "الإقامة": "iqama", "الشهادة الصحية": "health_card", "التأمين الطبي": "medical_insurance" };
    function draw() {
      clear(out);
      if (tab === "soon") out.append(soon.length ? h("ul", null, soon.map((x) => row(x, true))) : h("p", { class: "calm", text: `ما فيه شي ينتهي خلال ${nDays(days)}.` }));
      if (tab === "missing") out.append(d.missing.length ? h("ul", null, d.missing.map((x) => needRow({ text: short(x.name_ar), sub: `ناقصه: ${x.missing.join("، ")}`, href: `#/employees/${x.employee_id}`, act: small("أضف", async () => documentForm({ employee_id: x.employee_id, doc_type: TYPE[x.missing[0]] })) }))) : h("p", { class: "calm", text: "وثائق الكل كاملة." }));
      if (tab === "all") out.append(...(all.length ? all.map((list) => h("div", { class: "need-group" }, h("h3", { text: list[0].name_ar }), h("ul", null, list.map((x) => row(x))))) : [h("p", { class: "calm", text: "ما فيه وثائق للحين." })]));
    }
    const seg = tabs([["soon", "تنتهي قريب", soon.length], ["missing", "ناقصة", d.missing.length], ["all", "الكل"]], tab, (k) => { tab = k; draw(); });
    draw();
    return h("div", null, head("الوثائق", `ننبهك قبل الانتهاء بـ ${nDays(days)}`, h("button", { class: "btn", text: "أضف وثيقة", onclick: () => documentForm({}) })), h("div", { class: "toolbar" }, seg), out);
  }

  async function documentForm(doc) {
    const m = await meta(), fp = U.filePicker(doc.file_name ? "استبدل الملف" : "أرفق صورة أو PDF"), fixed = doc.id || doc.renew;
    const f = h("div", { class: "grid" },
      fixed ? h("div", { class: "check" }, h("span", { text: "الموظف" }), h("b", { text: doc.name_ar || emp(doc.employee_id).name_ar || "" })) : field("الموظف", select("employee_id", empOptions(), doc.employee_id)),
      field("النوع", select("doc_type", Object.entries(m.doc_types), doc.doc_type || "iqama", doc.renew ? { disabled: true } : null)),
      field("الرقم", input("number", doc.number, { dir: "ltr" })), field("تاريخ الإصدار", input("issue_date", doc.issue_date, { type: "date" })), field("تاريخ الانتهاء", input("expiry_date", doc.expiry_date, { type: "date" })),
      h("div", { class: "field" }, fp.el), field("ملاحظة", input("note", doc.note, { placeholder: "اختيارية" })));
    modal(doc.id ? m.doc_types[doc.doc_type] : doc.renew ? `تجديد ${m.doc_types[doc.doc_type]}` : "وثيقة جديدة", f, [
      { label: doc.renew ? "احفظ الجديدة" : "احفظ", kind: "primary", run: async () => {
        const d = Object.assign({ employee_id: doc.employee_id, doc_type: doc.doc_type }, formData(f)); d.file = await U.fileToB64(fp.input.files[0]);
        if (!d.file) delete d.file;
        if (doc.id) await api("PUT", `/api/admin/documents/${doc.id}`, d); else await api("POST", "/api/admin/documents", d);
        await route({ quiet: true }); refreshBadges(); toast(doc.renew ? "انحفظت الجديدة، وراح التنبيه" : "انحفظت الوثيقة");
      } },
      doc.id ? { label: "احذف الوثيقة", kind: "danger", run: async () => {
        if (!await U.confirmBox("حذف الوثيقة", `${m.doc_types[doc.doc_type]} ${doc.name_ar ? short(doc.name_ar) : ""}. الملف ينحذف معها وما يرجع.`, "احذفها", true)) return false;
        await api("DELETE", `/api/admin/documents/${doc.id}`); await route({ quiet: true }); refreshBadges(); toast("انحذفت الوثيقة");
      } } : null]);
  }

  // ------------------------------------------------------------- device
  async function pageDevice() {
    const d = await api("GET", "/api/admin/devices"), host = location.hostname, isDomain = !/^\d+\.\d+\.\d+\.\d+$/.test(host);
    const ago = (ts) => { const m = Math.round((new Date() - new Date(ts.replace(" ", "T"))) / 60000); return m < 3 ? "متصل الحين" : m < 60 ? `آخر اتصال قبل ${m} دقيقة` : `آخر اتصال ${dayWord(ts.slice(0, 10))} ${time(ts)}`; };
    const put = (x, body) => async () => { await api("PUT", `/api/admin/devices/${x.id}`, body); await route({ quiet: true }); };
    const order1 = (x, action) => async () => { await api("POST", `/api/admin/devices/${x.id}/command`, { action }); await route({ quiet: true }); toast("انرسل الأمر، والجهاز ينفذه خلال ثواني"); };
    const run = (f) => () => Promise.resolve(f()).catch((e) => toast(e.message, true));
    const CMD = { queued: "ينتظر", sent: "انرسل", done: "تم", failed: "ما تم" };
    const deviceCard = (x) => {
      const live = x.last_seen && new Date() - new Date(x.last_seen.replace(" ", "T")) < 180000;
      const more = isSup() ? null : U.menu([{ label: "اطلب كل البصمات من جديد", run: run(order1(x, "resend_all")) }, { label: "اطلب بصمات الحضور (الأجهزة الحديثة)", run: run(order1(x, "query_all")) }, { label: "اطلب أسماء المسجلين فيه", run: run(order1(x, "query_users")) },
        { label: "حدّث معلوماته", run: run(order1(x, "info")) }, { label: "أعد تشغيله", run: run(order1(x, "reboot")) }, { label: "غيّر اسمه", run: run(async () => { const nm = await U.promptBox("اسم الجهاز", "مثل: جهاز المدخل", x.name, true, "احفظ"); if (nm) await put(x, { name: nm })(); }) },
        x.status !== "blocked" ? { label: "احظره", danger: true, run: run(async () => { if (await U.confirmBox(`حظر ${x.name}`, "بصماته ما تنقبل لين تعتمده مرة ثانية.", "احظره", true)) await put(x, { status: "blocked" })(); }) } : null]);
      return h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("div", null, h("h2", { text: x.name }), h("p", { class: "small muted", style: { margin: 0 } }, "رقمه ", h("span", { class: "num", text: x.sn }))), more),
        h("p", { class: "dev-state" + (live ? " on" : "") }, h("i", { "aria-hidden": "true" }), x.status === "pending" ? "جهاز جديد ينتظر اعتمادك" : x.status === "blocked" ? "محظور، وبصماته ما تنقبل" : x.last_seen ? ago(x.last_seen) : "ما اتصل للحين"),
        h("p", { class: "muted", style: { margin: "2px 0 0" }, text: x.punches.n ? `${n(x.punches.n)} بصمة، آخرها ${dayWord(x.punches.last.slice(0, 10))} ${time(x.punches.last)}` : "ما وصلت منه بصمات" }),
        x.status !== "approved" && !isSup() ? h("div", { class: "btn-row", style: { marginTop: "12px" } }, h("button", { type: "button", class: "btn primary", text: "اعتمده", onclick: run(async () => { await put(x, { status: "approved" })(); toast("انعتمد الجهاز"); }) })) : null,
        x.new_ip ? h("div", { class: "warn-note", style: { margin: "14px 0 0" } }, h("p", { style: { margin: 0 }, text: `وصلت ${n(x.review_count)} بصمة من عنوان إنترنت جديد (${x.new_ip}). لو غيّرتوا الراوتر أو شركة النت اقبله، ولو ما تعرفه ارفضه.` }), isSup() ? null : h("div", { class: "btn-row", style: { marginTop: "10px" } },
          small("اقبل العنوان وبصماته", async () => { await api("POST", `/api/admin/devices/${x.id}/ip`, { decision: "accept" }); await route({ quiet: true }); toast("انقبلت البصمات"); }, "primary"),
          small("ارفضها", async () => { if (!await U.confirmBox("رفض البصمات", `تنحذف ${n(x.review_count)} بصمة وصلت من ${x.new_ip}.`, "ارفض واحذف", true)) return; await api("POST", `/api/admin/devices/${x.id}/ip`, { decision: "reject" }); await route({ quiet: true }); }, "ghost"))) : null,
        x.commands.length ? h("ul", { class: "dev-log" }, x.commands.slice(0, 3).map((c) => h("li", null, h("span", { text: c.label || c.command.slice(0, 30) }), h("small", { text: CMD[c.status] })))) : null);
    };
    const lost = d.unmapped.length ? h("section", { class: "needs" }, h("h2", null, "بصمات ما لها موظف", h("span", { class: "count tnum", text: d.unmapped.length })), h("p", { class: "small muted", style: { margin: 0 }, text: "وصلت برقم مو مسجل عند أحد. اربط كل رقم بصاحبه عشان تنحسب له." }),
      h("ul", null, d.unmapped.map((u) => needRow({ text: `رقم ${u.pin}${u.device_name ? `، ${u.device_name}` : ""}`, sub: `${plural(u.n, "بصمة وحدة", "بصمتين", "بصمات", "بصمة")}، آخرها ${dayWord(u.last.slice(0, 10))} ${time(u.last)}`, act: isSup() ? null : small("اربطه بموظف", async () => linkPin(u.pin)) })))) : null;

    // a file taken off the device by hand
    const fp = U.filePicker("اختر ملف البصمات", ".dat,.txt,.csv,.xlsx"), order = select("order", [["dmy", "يوم ثم شهر"], ["mdy", "شهر ثم يوم"]], "dmy"), out = h("div");
    const read = async (preview) => {
      const f = await U.fileToB64(fp.input.files[0]);
      if (!f) return;
      const r = await api("POST", "/api/admin/import/punches", { file: f, date_order: order.value, preview });
      clear(out).append(h("p", { style: { margin: "12px 0" } }, h("b", { text: `${n(r.rows)} بصمة` }), ` من ${dt(r.from)} إلى ${dt(r.to)}` + (r.skipped ? `، و${n(r.skipped)} سطر ما انقرأ` : "") + (preview ? "" : `. انضاف منها ${n(r.added)} جديدة`)),
        r.unknown_pins.length ? h("p", { class: "warn-note", text: `أرقام ما لها موظف: ${r.unknown_pins.join("، ")}` }) : "", preview ? h("button", { type: "button", class: "btn primary", text: "أضف البصمات", onclick: run(() => read(false)) }) : "");
      if (!preview) toast("انضافت البصمات");
    };
    fp.input.addEventListener("change", run(() => read(true))); order.addEventListener("change", run(() => read(true)));

    const word = h("span", { class: "copy", text: "••••••••••••" });
    let shown = false;
    const ways = h("details", { class: "panel ways", open: !d.devices.length }, h("summary", { text: d.devices.length ? "ربط جهاز ثاني" : "كيف تربط الجهاز" }), h("div", { class: "split", style: { marginTop: "8px" } },
      h("div", null, h("h3", { text: "ربط مباشر" }), h("p", { class: "small muted", text: "للأجهزة اللي فيها Cloud Server Setting أو ADMS. كل بصمة توصل على طول، بدون كمبيوتر في المقهى." }),
        h("ol", { class: "steps small" }, h("li", null, "وصّل الجهاز بالإنترنت، بالسلك أو الواي فاي."), h("li", null, "من قائمة الجهاز افتح COMM، ثم Cloud Server Setting."), h("li", null, "لو فيه Server Mode خله ", h("b", { text: "ADMS" }), "."),
          h("li", null, "Enable Domain Name: ", h("b", { text: isDomain ? "ON" : "OFF" }), "، وServer Address: ", h("span", { class: "copy", text: host })), h("li", null, "Server Port: ", h("span", { class: "copy", text: String(d.adms_port) }), "، وHTTPS وProxy: OFF."),
          h("li", null, "احفظ وانتظر دقيقة. يطلع الجهاز هنا، اعتمده وتبدأ البصمات توصل."), h("li", null, "تأكد إن ساعة الجهاز على توقيت الرياض."))),
      h("div", null, h("h3", { text: "برنامج الجسر" }), h("p", { class: "small muted", text: "للأجهزة القديمة. برنامج صغير على كمبيوتر في نفس شبكة المقهى، يرسل البصمات كل 5 دقائق. خطوات تشغيله في مجلد bridge." }),
        d.bridge_token ? h("p", { class: "small" }, "رمزه: ", word, " ", small("اعرضه", async () => { shown = !shown; word.textContent = shown ? d.bridge_token : "••••••••••••"; }, "ghost"), small("انسخه", async () => copy(d.bridge_token), "ghost"),
          small("رمز جديد", async () => { if (!await U.confirmBox("رمز جديد للجسر", "الجسر يتوقف لين تحط الرمز الجديد في ملف bridge.ini.", "أصدره")) return; await api("POST", "/api/admin/bridge-token/rotate"); await route({ quiet: true }); }, "ghost")) : h("p", { class: "small muted", text: "رمزه يشوفه المالك فقط." }),
        d.last_bridge ? h("p", { class: "small muted", text: `آخر بصمات وصلت منه ${dt(d.last_bridge)}` }) : null)));
    return h("div", null, head("جهاز البصمة"), h("div", { class: "stack" }, d.devices.length ? h("div", { class: d.devices.length > 1 ? "split" : null }, d.devices.map(deviceCard)) : null, lost,
      h("section", { class: "panel" }, h("h2", { text: "استورد بصمات من ملف" }), h("p", { class: "muted", style: { margin: "2px 0 14px" }, text: "نزّلها من الجهاز على فلاش (attlog.dat)، أو صدّرها من ZKTime أو ZKBio Time كـ Excel أو CSV. البصمة المكررة ما تنضاف مرتين." }),
        h("div", { class: "grid" }, h("div", { class: "field" }, fp.el), field("التاريخ في الملف مكتوب", order)), out, d.last_import ? h("p", { class: "small muted", text: `آخر ملف انضاف ${dt(d.last_import)}` }) : null), ways));
  }

  function linkPin(pin) {
    const sel = select("employee_id", empOptions());
    modal(`ربط رقم البصمة ${pin}`, h("div", { class: "grid" }, field("الموظف", sel, "رقم بصمته الحالي بيتغير لهذا الرقم")), [{ label: "اربطه", kind: "primary", run: async () => {
      await api("PUT", `/api/admin/employees/${sel.value}`, { device_pin: pin });
      await emps(true); toast("انربط الرقم، وانحسبت بصماته"); route({ quiet: true });
    } }]);
  }

  // ----------------------------------------------------------- settings
  // Phone punching: on/off, where the café is, and how far away a punch still counts.
  // A small OpenStreetMap map (no library): tap to place the café, the circle is where a phone punch counts.
  function zoneMap(get, onPick) {
    const TILE = 256;
    let z = 17, center = null, drag = null;
    const tiles = h("div", { class: "zm-tiles" });
    const ring = h("div", { class: "zm-ring" });
    const pin = h("div", { class: "zm-pin" });
    const box = h("div", { class: "zone-map", dir: "ltr", role: "application", tabindex: "0",
      "aria-label": "خريطة موقع المقهى. اضغط في مكان المقهى عشان تحدده" }, tiles, ring, pin,
      h("div", { class: "zm-zoom" },
        h("button", { type: "button", "aria-label": "تكبير", text: "+", onclick: () => zoom(1) }),
        h("button", { type: "button", "aria-label": "تصغير", text: "−", onclick: () => zoom(-1) })),
      h("div", { class: "zm-credit", text: "© OpenStreetMap" }));
    const world = (lat, lng) => {
      const n = TILE * 2 ** z, r = lat * Math.PI / 180;
      return [(lng + 180) / 360 * n, (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n];
    };
    const unworld = (x, y) => {
      const n = TILE * 2 ** z;
      return [Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))) * 180 / Math.PI, x / n * 360 - 180];
    };
    function draw() {
      const w = box.clientWidth, hh = box.clientHeight;
      if (!w || !center) return;
      const [cx, cy] = world(center[0], center[1]);
      const ox = cx - w / 2, oy = cy - hh / 2, max = 2 ** z;
      clear(tiles);
      for (let tx = Math.floor(ox / TILE); tx <= Math.floor((ox + w) / TILE); tx++) {
        for (let ty = Math.floor(oy / TILE); ty <= Math.floor((oy + hh) / TILE); ty++) {
          if (ty < 0 || ty >= max) continue;
          const img = h("img", { alt: "", draggable: "false", src: `https://tile.openstreetmap.org/${z}/${((tx % max) + max) % max}/${ty}.png` });
          img.style.left = (tx * TILE - ox) + "px"; img.style.top = (ty * TILE - oy) + "px";
          tiles.appendChild(img);
        }
      }
      const p = get();
      pin.hidden = ring.hidden = !p;
      if (!p) return;
      const [px, py] = world(p.lat, p.lng);
      const mpp = 156543.03392 * Math.cos(p.lat * Math.PI / 180) / 2 ** z;
      const rp = Math.max(4, p.radius / mpp);
      Object.assign(pin.style, { left: (px - ox) + "px", top: (py - oy) + "px" });
      Object.assign(ring.style, { left: (px - ox - rp) + "px", top: (py - oy - rp) + "px", width: 2 * rp + "px", height: 2 * rp + "px" });
    }
    function zoom(d) { z = Math.min(19, Math.max(12, z + d)); draw(); }
    box.addEventListener("wheel", (ev) => { ev.preventDefault(); zoom(ev.deltaY < 0 ? 1 : -1); }, { passive: false });
    box.addEventListener("pointerdown", (ev) => {
      if (ev.target.closest(".zm-zoom")) return;
      drag = { x: ev.clientX, y: ev.clientY, c: world(center[0], center[1]), moved: false };
      box.setPointerCapture(ev.pointerId);
    });
    box.addEventListener("pointermove", (ev) => {
      if (!drag) return;
      const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 6) drag.moved = true;
      if (drag.moved) { center = unworld(drag.c[0] - dx, drag.c[1] - dy); draw(); }
    });
    box.addEventListener("pointerup", (ev) => {
      if (!drag) return;
      const was = drag; drag = null;
      if (was.moved) return;
      const r = box.getBoundingClientRect(), [cx, cy] = world(center[0], center[1]);
      const [la, ln] = unworld(cx - r.width / 2 + (ev.clientX - r.left), cy - r.height / 2 + (ev.clientY - r.top));
      onPick(la, ln);
      draw();
    });
    box.addEventListener("pointercancel", () => { drag = null; });
    if (window.ResizeObserver) new ResizeObserver(() => draw()).observe(box);   // draws once the section is on screen
    return {
      el: box,
      show(lat, lng) { center = [lat, lng]; requestAnimationFrame(draw); },
      redraw: () => requestAnimationFrame(draw),
    };
  }

  // Phone punching: on/off, where the café is (picked on the map), and how far away a punch still counts.
  function mobilePunchSection(s, chk) {
    const lat = input("mobile_punch_lat", s.mobile_punch_lat ?? "", { dir: "ltr", inputmode: "decimal", placeholder: "24.7422" });
    const lng = input("mobile_punch_lng", s.mobile_punch_lng ?? "", { dir: "ltr", inputmode: "decimal", placeholder: "46.5719" });
    const radius = input("mobile_punch_radius", s.mobile_punch_radius ?? 100, { type: "number", min: 20, max: 2000, step: "10", inputmode: "numeric" });
    const note = h("span", { class: "hint", role: "status" });
    const point = () => {
      const a = parseFloat(lat.value), b = parseFloat(lng.value);
      return isFinite(a) && isFinite(b) ? { lat: a, lng: b, radius: Math.max(20, parseFloat(radius.value) || 100) } : null;
    };
    const map = zoneMap(point, (a, b) => {
      lat.value = a.toFixed(6); lng.value = b.toFixed(6); lat.dispatchEvent(new Event("change", { bubbles: true }));
      note.textContent = "تم تحديد موقع المقهى. احفظ من تحت.";
    });
    const p0 = point();
    map.show(p0 ? p0.lat : 24.7422, p0 ? p0.lng : 46.5719);   // Malfa, Samhaniya, until a point is set
    for (const el of [lat, lng, radius]) el.addEventListener("input", () => map.redraw());
    const here = h("button", { class: "btn sm", type: "button", text: "استخدم موقعي الحالي", onclick: () => {
      if (!window.isSecureContext || !navigator.geolocation) { note.textContent = "تحديد الموقع يحتاج فتح الداشبورد من رابط https"; return; }
      here.disabled = true; note.textContent = "نحدد موقعك…";
      navigator.geolocation.getCurrentPosition((pos) => {
        lat.value = pos.coords.latitude.toFixed(6); lng.value = pos.coords.longitude.toFixed(6);
        map.show(pos.coords.latitude, pos.coords.longitude); lat.dispatchEvent(new Event("change", { bubbles: true }));
        here.disabled = false;
        note.textContent = `تم تحديد الموقع بدقة ${Math.round(pos.coords.accuracy)} م. احفظ من تحت.`;
      }, (err) => {
        here.disabled = false;
        note.textContent = err.code === 1 ? "اسمح للمتصفح بالوصول لموقعك وحاول مرة ثانية" : "ما قدرنا نحدد موقعك. حاول مرة ثانية";
      }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
    } });
    const recenter = h("button", { class: "btn sm ghost", type: "button", text: "رجّع الخريطة للمقهى", onclick: () => {
      const p = point(); if (p) map.show(p.lat, p.lng);
    } });
    return h("section", { class: "section" }, h("div", { class: "group-title", text: "البصمة من الجوال" }), h("div", { class: "grid" },
      chk("mobile_punch", "الموظفين يبصمون من جوالاتهم", s.mobile_punch, "تنحسب بس داخل الدائرة اللي على الخريطة. نقرأ موقعه لحظة البصمة، والوقت من السيرفر. تقدر توقفها لأي موظف من بياناته"),
      h("div", { class: "field span-all zone-field" }, map.el, h("span", { class: "hint", text: "اضغط على الخريطة في مكان المقهى." }), h("div", { class: "btn-row" }, here, recenter), note),
      field("نصف قطر الدائرة (متر)", radius, "50 إلى 100 متر تناسب أغلب المحلات"), h("details", { class: "form-more coords" }, h("summary", { text: "الإحداثيات" }), h("div", { class: "grid" }, field("خط العرض", lat), field("خط الطول", lng)))));
  }

  async function pageSettings() {
    S.meta = null;
    const m = await meta(), s = m.settings, g = s.gosi, owner = S.me.role === "owner";
    const asked = new URLSearchParams(location.hash.split("?")[1] || "").get("tab");
    const TABS = [["cafe", "المقهى"], ["news", "الإعلانات"], ["users", "المستخدمين"], ["rules", "قواعد الحساب"], ["law", "الالتزام"], ["log", "السجل"]];
    let on = TABS.some((x) => x[0] === asked) ? asked : "cafe";
    const box = h("div"), pane = { cafe: cafePane, rules: rulesPane, news: newsPane, users: usersPane, law: lawPane, log: logPane };
    const num_ = (name, v, extra) => input(name, v, Object.assign({ type: "number", step: "1", inputmode: "numeric" }, extra || {}));
    const chk = (name, label, v, hint) => h("label", { class: "check" }, h("span", null, label, hint ? h("small", { class: "sub", text: hint }) : null), h("input", { type: "checkbox", name, checked: !!v }));
    const part = (title, ...fields) => h("section", { class: "section" }, h("div", { class: "group-title", text: title }), h("div", { class: "grid" }, fields));
    const show = async (k) => {
      on = k; history.replaceState(null, "", `#/settings?tab=${k}`); waiting(true);
      try { box.replaceChildren(await pane[k]()); } catch (e) { box.replaceChildren(h("p", { class: "calm", text: e.message })); }
      waiting(false);
    };
    // A form that saves only when something changed, and says what the change does before it does it.
    function saved(form, warn) {
      const bar = h("div", { class: "dock hidden" }, h("div", { class: "dock-sum" }, h("small", { text: "عندك تعديلات ما انحفظت" })), h("div", { class: "dock-acts" }, h("button", { type: "button", class: "btn plain", text: "تراجع", onclick: () => show(on) }), h("button", { type: "submit", class: "btn primary", text: "احفظ" })));
      form.append(bar); form.classList.add("settings");
      const touch = () => { bar.classList.remove("hidden"); form.classList.add("has-dock"); };
      form.addEventListener("input", touch); form.addEventListener("change", touch);
      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const body = {};
        for (const [k, v] of Object.entries(formData(form))) { if (k.startsWith("g_")) (body.gosi = body.gosi || {})[k.slice(2)] = v; else body[k] = v; }
        if (warn && !await U.confirmBox("تغيّر قواعد الحساب؟", warn, "غيّرها", true)) return;
        try { await api("PUT", "/api/admin/settings", body); S.meta = null; await meta(); Object.assign(s, S.meta.settings); await show(on); toast("انحفظت الإعدادات"); } catch (e) { toast(e.message, true); }
      });
      return owner ? form : h("div", null, h("p", { class: "warn-note", text: "هذي الإعدادات يعدلها المالك فقط." }), h("fieldset", { disabled: true }, form));
    }

    function cafePane() {
      return saved(h("form", null,
        part("المقهى", field("الاسم بالعربي", input("company_name_ar", s.company_name_ar)), field("الاسم بالإنجليزي", input("company_name_en", s.company_name_en, { dir: "ltr" })), field("يوم صرف الرواتب", num_("pay_day", s.pay_day, { min: 1, max: 31 }))),
        part("رمضان", field("من", input("ramadan_start", s.ramadan_start, { type: "date" })), field("إلى", input("ramadan_end", s.ramadan_end, { type: "date" }), "ساعات المسلمين 6 في اليوم كحد أعلى (المادة 98). أوقات الشفتات في رمضان تحددها من كل شفت")),
        mobilePunchSection(s, chk),
        part("تنبيهات وحماية", field("ينبهك قبل انتهاء الوثائق (يوم)", num_("doc_alert_days", s.doc_alert_days)), field("وقبل نهاية العقود (يوم)", num_("contract_alert_days", s.contract_alert_days)),
          chk("adms_lock_ip", "بصمات الجهاز تنقبل من شبكة المقهى فقط", s.adms_lock_ip, "لو وصلت من عنوان إنترنت جديد تنتظر موافقتك في صفحة الجهاز"))));
    }
    function rulesPane() {
      const fixed = (label, v, hint) => h("div", { class: "check" }, h("span", null, label, hint ? h("small", { class: "sub", text: hint }) : null), h("b", { class: "tnum", text: v }));
      const night = (S.shifts || []).map((x) => Math.max(x.net_hours)).sort((a, b) => b - a)[0], cap = Number(s.daily_max_hours), extra = night > cap ? Math.round((night - cap) * 60) : 0;
      return saved(h("form", null, h("p", { class: "warn-note", text: "هذي القواعد تغيّر حساب المسير المفتوح. المسيرات المعتمدة ما تتأثر." }),
        part("الدورة", fixed("بداية الدورة", `يوم ${s.cycle_start_day}`), fixed("أجر اليوم", `الراتب ÷ ${s.day_divisor}`), fixed("أجر الساعة", `أجر اليوم ÷ ${s.std_daily_hours}`), fixed("بصمات بعد منتصف الليل", `تنحسب لليوم اللي قبله لين ${time(`2000-01-01 ${String(s.day_boundary_hour).padStart(2, "0")}:00`)}`, "هذي الأربع ثابتة، لأنها أساس رواتب محسوبة")),
        part("التأخير والخروج المبكر", field("سماح التأخير (دقيقة)", num_("grace_late_minutes", s.grace_late_minutes), "لو تأخر أكثر منها ينخصم كل التأخير"), field("سماح الخروج المبكر (دقيقة)", num_("grace_early_minutes", s.grace_early_minutes)),
          chk("late_deduction", "اخصم دقائق التأخير", s.late_deduction), chk("early_leave_deduction", "اخصم دقائق الخروج المبكر", s.early_leave_deduction)),
        part("الأوفر تايم", chk("ot_rest_days", "ساعات يوم الراحة والإجازة الرسمية كلها أوفر تايم", s.ot_rest_days, "المادة 107"), chk("flexible_rest_day", "يوم الراحة مرن", s.flexible_rest_day, "لو داوم يوم راحته وارتاح يوم ثاني من الأحد إلى السبت ينحسب تبديل. الأوفر تايم بس لو داوم الأسبوع كامل"),
          field("حد ساعات اليوم", num_("daily_max_hours", s.daily_max_hours, { min: 6, max: 12, step: "0.5" }), "8 ساعات عمومًا (المادة 98)"), field("حد ساعات الأسبوع", num_("weekly_max_hours", s.weekly_max_hours, { min: 30, max: 60 })),
          chk("pay_structural_ot", "اللي فوق الحد ينصرف أوفر تايم لحاله", s.pay_structural_ot, extra ? `عندكم: أطول شفت ${n(night)} ساعة عمل، والحد ${n(cap)}، يعني ${hm(extra)} أوفر تايم في اليوم` : null),
          chk("ot_after_shift", "احسب البقاء بعد نهاية الشفت أوفر تايم", s.ot_after_shift), field("أقل مدة بعد الشفت تنحسب (دقيقة)", num_("ot_after_shift_min_minutes", s.ot_after_shift_min_minutes))),
        part("رمضان والإجازات", field("حد اليوم في رمضان للمسلمين", num_("ramadan_daily_hours", s.ramadan_daily_hours, { min: 4, max: 8 })), field("حد الأسبوع في رمضان", num_("ramadan_weekly_hours", s.ramadan_weekly_hours, { min: 20, max: 48 })),
          field("أيام الإجازة السنوية تنحسب", select("annual_leave_basis", [["calendar", "كل الأيام"], ["working", "أيام دوامه فقط"]], s.annual_leave_basis), "طابقها مع عقودكم في قوى"), field("الحضور ينحسب من", input("tracking_start", s.tracking_start, { type: "date" }), "قبل هذا التاريخ ما ينحسب غياب ولا تأخير")),
        part("السلف", field("أكبر سلفة يطلبها الموظف", input("max_advance_salaries", s.max_advance_salaries, { type: "number", step: "0.25", min: "0.25", max: "3", inputmode: "decimal" }), "كم راتب شهري. 1 يعني راتب شهر كامل. السلفة اللي تسجلها أنت ما لها حد")),
        part("التأمينات", field("المعاشات، النظام السابق %", input("g_legacy_pension", g.legacy_pension, { type: "number", step: "0.25" }), "على كل طرف"), field("ساند %", input("g_saned", g.saned, { type: "number", step: "0.25" }), "على كل طرف"), field("الأخطار المهنية %", input("g_hazards", g.hazards, { type: "number", step: "0.25" }), "على المقهى فقط"),
          field("أعلى أجر خاضع", input("g_base_cap", g.base_cap, { type: "number" }), `النظام الجديد: ${g.new_pension_schedule.map(([d, r]) => `${r}% من ${date(d)}`).join("، ")}`))), "أي مسير مفتوح بيتغير حسابه لما تعيد حسابه. الأحسن تغيّرها وأنت متأكد، أو مع محاسبك.");
    }
    async function newsPane() {
      const { announcements } = await api("GET", "/api/admin/announcements");
      const add = small("إعلان جديد", async () => {
        const f = h("div", null, h("div", { class: "grid" }, field("العنوان", input("title", "", { required: true })), field("النص", h("textarea", { name: "body" }))),
          h("h3", { class: "sheet-h", text: "بالإنجليزي" }), h("div", { class: "grid" }, field("العنوان", input("title_en", "", { dir: "ltr" })), field("النص", h("textarea", { name: "body_en", dir: "ltr" }))), h("p", { class: "group-note", text: "للي يستخدم الموقع بالإنجليزي. لو تركتها فاضية يشوفون العربي." }));
        modal("إعلان جديد", f, [{ label: "انشره", kind: "primary", run: async () => { await api("POST", "/api/admin/announcements", formData(f)); await show("news"); toast("وصل الإعلان للموظفين"); } }]);
      }, "primary");
      return h("section", { class: "needs" }, h("div", { class: "panel-head" }, h("h2", { text: "إعلانات الموظفين" }), add), announcements.length ? h("ul", null, announcements.map((a) => needRow({ text: a.title, sub: [a.body, dayWord(a.created_at.slice(0, 10))].filter(Boolean).join("، "), act: small("احذفه", async () => {
        if (!await U.confirmBox("حذف الإعلان", `«${a.title}» يختفي من عند الموظفين.`, "احذفه", true)) return; await api("DELETE", `/api/admin/announcements/${a.id}`); await show("news"); toast("انحذف الإعلان"); }, "ghost") }))) : h("p", { class: "calm", text: "ما فيه إعلانات. اللي تنشره هنا يطلع لكل الموظفين في صفحتهم الرئيسية." }));
    }
    async function usersPane() {
      const { admins } = await api("GET", "/api/admin/admins"), ROLE = { owner: "المالك", admin: "مدير، كل شي ما عدا الإعدادات", supervisor: "مشرف، بدون رواتب ولا وثائق" };
      const handOver = (a, x) => { const text = `داشبورد ملفى: ${location.origin}/admin\nاسم المستخدم: ${x.username}\nكلمة المرور المؤقتة: ${x.password}\nأول ما تدخل بيطلب منك تغييرها.`;
        modal(`دخول ${a.name || x.username}`, h("div", null, h("div", { class: "grid" }, h("div", { class: "check" }, "اسم المستخدم", h("b", { class: "num", text: x.username })), h("div", { class: "check" }, "كلمة المرور المؤقتة", h("b", { class: "num", text: x.password }))),
          h("div", { class: "btn-row", style: { marginTop: "14px" } }, h("a", { class: "btn primary", href: `https://wa.me/?text=${encodeURIComponent(text)}`, target: "_blank", rel: "noopener", text: "أرسلها له بالواتساب" }), h("button", { type: "button", class: "btn", text: "نسخ", onclick: () => copy(text) })), h("p", { class: "group-note", text: "ما بتطلع مرة ثانية. أول ما يدخل يختار كلمته بنفسه." })), [], { closeLabel: "تم" }); };
      const row = (a) => needRow({ text: a.name || a.username, sub: `${a.username}، ${a.active ? ROLE[a.role] || a.role : "حسابه موقوف"}`, act: owner && a.id !== S.me.id ? h("span", { class: "need-two" },
        a.active ? small("كلمة مرور جديدة", async () => { if (await U.confirmBox("كلمة مرور جديدة", `القديمة تتوقف، وتطلع لك وحدة مؤقتة ترسلها ${li(a.name || a.username)}.`, "أصدرها")) handOver(a, await api("POST", `/api/admin/admins/${a.id}/reset-password`)); }) : null,
        small(a.active ? "أوقفه" : "شغّله", async () => { if (a.active && !await U.confirmBox(`إيقاف حساب ${a.name || a.username}`, "يطلع من الداشبورد على طول وما يقدر يدخل لين تشغّله.", "أوقفه", true)) return; await api("POST", `/api/admin/admins/${a.id}/toggle`); await show("users"); }, "ghost")) : null });
      const cur = s.payroll_approver || "", sel = select("payroll_approver", [["", "بدون، اللي يجهّزه يعتمده"]].concat(admins.filter((a) => a.active && a.role !== "supervisor").map((a) => [a.id, a.name || a.username])), cur, { disabled: !owner });
      sel.addEventListener("change", async () => { try { await api("PUT", "/api/admin/settings", { payroll_approver: sel.value || 0 }); S.meta = null; Object.assign(s, (await meta()).settings); toast("انحفظ"); } catch (e) { toast(e.message, true); sel.value = cur; } });
      return h("div", { class: "stack" }, h("section", { class: "needs" }, h("div", { class: "panel-head" }, h("h2", { text: "مين يدخل الداشبورد" }), owner ? small("مستخدم جديد", async () => {
        const f = h("div", { class: "grid" }, field("الاسم", input("name", "", { required: true })), field("اسم المستخدم بالإنجليزي", input("username", "", { required: true, dir: "ltr", autocapitalize: "off" })), field("الصلاحية", select("role", [["supervisor", "مشرف"], ["admin", "مدير"]], "supervisor"), "المشرف: الحضور والجدول والطلبات، بدون رواتب ولا وثائق. المدير: كل شي ما عدا الإعدادات"));
        modal("مستخدم جديد", f, [{ label: "أضفه", kind: "primary", run: async () => { const d = formData(f), r = await api("POST", "/api/admin/admins", d); await show("users"); setTimeout(() => handOver(d, Object.assign({ username: d.username }, r)), 200); } }]);
      }, "primary") : null), h("ul", null, admins.map(row))),
      h("div", { class: "grid" }, field("مين يوافق على مسير الرواتب", sel, "واحد يجهّز المسير ويرفعه، وهذا يوافق عليه. الطلبات الثانية يقررها أي مدير."), h("div", { class: "check" }, "كلمة مرورك", small("غيّرها", async () => passwordSheet()))));
    }
    async function lawPane() {
      const { checks } = await api("GET", "/api/admin/compliance"), warn = checks.filter((c) => c.level === "warn"), info = checks.filter((c) => c.level !== "warn");
      const row = (c) => needRow({ text: c.text, sub: c.article ? `المادة ${c.article}` : "", href: c.employee_id ? `#/employees/${c.employee_id}` : null });
      const today = S.me.today || U.isoToday(), from = input("start", `${today.slice(0, 4)}-01-01`, { type: "date" }), to = input("end", today, { type: "date" });
      const file = h("a", { class: "btn primary", text: "نزّل الملف" }), link = () => { file.href = `/api/admin/reports/inspection.xlsx?start=${from.value}&end=${to.value}`; };
      [from, to].forEach((x) => x.addEventListener("change", link)); link();
      return h("div", { class: "stack" }, h("section", { class: "needs" }, h("h2", null, "يحتاج انتباهك", h("span", { class: "count tnum", text: warn.length })), warn.length ? h("ul", null, warn.map(row)) : h("p", { class: "calm", text: "ما فيه شي مخالف لنظام العمل في بيانات النظام." }),
        info.length ? h("details", { class: "rest" }, h("summary", { text: `بيانات تكمّلها (${info.length})` }), h("ul", null, info.map(row))) : null),
      h("section", { class: "panel" }, h("h2", { text: "ملف التفتيش" }), h("p", { class: "muted", style: { margin: "2px 0 14px" }, text: "ملف Excel فيه سجل الحضور والراحات، والحسميات والجزاءات بأسبابها، والإجازات. هذا اللي يطلبه مفتش العمل." }), h("div", { class: "grid" }, field("من", from), field("إلى", to)), h("div", { class: "btn-row", style: { marginTop: "14px" } }, file)));
    }
    async function logPane() {
      const who = select("who", empOptions("كل شي"), ""), list = h("ul"), more = h("button", { type: "button", class: "btn sm", text: "اعرض أقدم" });
      let last = null, lastDay = null;
      const load = async (fresh) => {
        if (fresh) { last = lastDay = null; clear(list); }
        const d = await api("GET", `/api/admin/audit?employee_id=${who.value || 0}&before=${last || 0}`);
        for (const x of d.log) { const day = x.ts.slice(0, 10); if (day !== lastDay) { list.append(h("li", { class: "log-day", text: dayWord(day, true) })); lastDay = day; } list.append(h("li", { class: "log" }, h("span", { class: "tnum", text: time(x.ts) }), h("div", null, h("b", { text: short(x.who) }), " ", x.text))); last = x.id; }
        if (!d.log.length && fresh) list.append(h("li", { class: "calm", text: "ما فيه شي للحين." }));
        more.classList.toggle("hidden", !d.more);
      };
      who.addEventListener("change", () => load(true)); more.addEventListener("click", () => load(false)); await load(true);
      return h("div", null, h("div", { class: "toolbar" }, who), h("section", { class: "needs" }, list, more));
    }
    await shifts(); await show(on);
    return h("div", null, head("الإعدادات", null), h("div", { class: "toolbar" }, tabs(TABS, on, show)), box);
  }
  // Notifications on this phone or computer: requests, swaps and the payroll that wait for him.
  const PUSH = U.notices("/api/admin/push");
  PUSH.onOpen((hash) => { if (location.hash === hash) route({ quiet: true }); else location.hash = hash; });
  async function turnOn() {
    const r = await PUSH.enable();
    if (r === "on") toast("اشتغلت الإشعارات، وأرسلنا لك إشعار تجربة"); else if (r === "silent") toast("تفعّلت، لكن إشعار التجربة ما انرسل. أوقفها وفعّلها مرة ثانية بعد شوي.", true, { ms: 7000 }); else if (r === "denied") noticesSheet();
    return r === "on" || r === "silent";
  }
  function noticesSheet() {
    const st = PUSH.state(), steps = (list) => h("ol", { class: "steps-list" }, list.map((x) => h("li", { text: x }))), lead = (text) => h("p", { class: "lead-in", text });
    const what = isSup() ? "يوصلك إشعار إذا وصل طلب تصحيح بصمة أو تبديل شفت." : "يوصلك إشعار إذا وصل طلب جديد من موظف، أو انتظرك المسير أو رجع لك. المبالغ ما تظهر فيه.";
    if (st === "on") modal("الإشعارات", lead(`شغالة على هذا الجهاز. ${what}`), [{ label: "إغلاق" }, { label: "أوقف الإشعارات", kind: "danger", run: async () => { await PUSH.disable(); toast("وقفت الإشعارات على هذا الجهاز"); } }]);
    else if (st === "off") modal("الإشعارات", lead(what), [{ label: "فعّل الإشعارات", kind: "primary", run: async () => { if (await turnOn()) document.querySelectorAll(".notice-offer").forEach((x) => x.remove()); } }], { guard: false });
    else if (st === "install") modal("الإشعارات", h("div", null, lead("على الآيفون تشتغل من أيقونة ملفى على الشاشة الرئيسية. أضفها أول، ثم افتح الداشبورد منها وسجل دخولك مرة وحدة، وفعّل الإشعارات."), steps(["اضغط زر المشاركة في Safari (المربع اللي فيه سهم لفوق).", "اختر \"إضافة إلى الشاشة الرئيسية\".", "اضغط \"إضافة\"."])), [{ label: "إغلاق" }]);
    else if (st === "denied") modal("الإشعارات", h("div", null, lead("جهازك مانع إشعارات ملفى. اسمح لها وارجع هنا."), steps(U.isIOS() ? ["افتح إعدادات الآيفون ثم الإشعارات.", "اختر ملفى HR.", "فعّل \"السماح بالإشعارات\"."] : ["اضغط الرمز اللي على يسار عنوان الموقع فوق.", "اختر الأذونات أو إعدادات الموقع، ثم الإشعارات.", "اسمح بها."])), [{ label: "إغلاق" }]);
    else modal("الإشعارات", lead("هذا المتصفح ما يدعم الإشعارات. افتح الداشبورد من Chrome."), [{ label: "إغلاق" }]);
  }
  function noticesOffer() {
    let later = null; try { later = localStorage.getItem("mhr_nt_later_admin"); } catch (e) { /* storage off */ }
    if (!S.me.push || later === "1" || !["off", "install"].includes(PUSH.state())) return null;
    const el = h("div", { class: "invite notice-offer" }, h("p", null, "خلّ الطلبات توصلك إشعار على هذا الجهاز."), h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn sm plain", text: "مو الحين", onclick: () => { try { localStorage.setItem("mhr_nt_later_admin", "1"); } catch (e) { /* storage off */ } el.remove(); } }), h("button", { type: "button", class: "btn sm", text: "فعّلها", onclick: noticesSheet })));
    return el;
  }
  function passwordSheet() {
    const f = h("div", { class: "grid" }, field("الحالية", input("current", "", { type: "password", autocomplete: "current-password", dir: "ltr" })), field("الجديدة", input("new", "", { type: "password", autocomplete: "new-password", dir: "ltr" }), "10 أحرف على الأقل"));
    modal("كلمة مرورك", f, [{ label: "احفظ", kind: "primary", run: async () => { await api("POST", "/api/admin/password", formData(f)); toast("تغيرت كلمة المرور"); PUSH.sync(true); } }]);
  }

  boot();
})();
