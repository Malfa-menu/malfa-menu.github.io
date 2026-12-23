/* Malfa HR — HR dashboard */
(function () {
  "use strict";
  const U = window.MalfaUI;
  const { h, api, toast, modal, field, input, select, formData, money, n, date, dayShort, time, hm, clear, icon, tile, chev, waLink, cardify } = U;
  const dt = (ts) => (ts ? `${date(ts.slice(0, 10))} ${time(ts)}` : "—");

  const WD = { 0: "الاثنين", 1: "الثلاثاء", 2: "الأربعاء", 3: "الخميس", 4: "الجمعة", 5: "السبت", 6: "الأحد" };
  const WEEK_ORDER = [6, 0, 1, 2, 3, 4, 5]; // Sunday first
  const ST = {
    present: ["حاضر", "ok"], late: ["متأخر", "warn"], absent: ["غائب", "bad"], not_in_yet: ["لم يبصم بعد", "warn"],
    upcoming: ["لم يبدأ دوامه", ""], in_progress: ["على رأس العمل", "ok"], off: ["راحة", ""], off_worked: ["داوم يوم راحته", "info"],
    holiday: ["إجازة رسمية", "adobe"], holiday_worked: ["داوم في إجازة رسمية", "info"], leave: ["إجازة", "info"],
    missing_punch: ["بصمة ناقصة", "warn"], excused: ["غياب بعذر", ""], not_employed: ["—", ""], untracked: ["قبل بدء التتبع", ""],
    unscheduled: ["بدون جدول", "warn"], exempt: ["معفى من البصمة", ""],
  };
  const REQ_ST = { pending: ["بانتظار القرار", "warn"], approved: ["مقبول", "ok"], rejected: ["مرفوض", "bad"], cancelled: ["ملغي", ""],
    paid_off: ["مسددة", "ok"], pending_colleague: ["بانتظار الزميل", "warn"], pending_admin: ["بانتظار الإدارة", "warn"], declined: ["رفضه الزميل", "bad"] };
  const RUN_ST = { draft: ["مسودة", "warn"], submitted: ["بانتظار الموافقة", "info"], approved: ["معتمد", "info"], published: ["منشور للموظفين", "ok"] };

  const S = { me: null, meta: null, shifts: null, emps: null };
  const root = document.getElementById("app");

  function chip(map, key, extra) {
    const [label, cls] = map[key] || [key, ""];
    return h("span", { class: "chip " + cls, text: extra ? `${label} — ${extra}` : label });
  }
  function dayStatus(r) {
    if (r.status === "leave") return chip(ST, "leave", leaveName(r.leave_type));
    if (r.status === "holiday" || r.status === "holiday_worked") return chip(ST, r.status, r.holiday);
    return chip(ST, r.flags && r.flags.includes("missing_punch") && r.status !== "missing_punch" ? "missing_punch" : r.status);
  }
  function leaveName(t) { return (S.meta && S.meta.leave_types[t] && S.meta.leave_types[t].ar) || t; }
  function sar(v, sign) { return h("span", { class: "num" }, (sign || "") + money(v)); }
  function empName(id) { const e = (S.emps || []).find((x) => x.id === id); return e ? e.name_ar : "#" + id; }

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

  // ------------------------------------------------------------- shell
  const NAV = [
    ["#/", "اليوم", "house", "var(--blue)"], ["#/employees", "الموظفين", "people", "var(--orange)"],
    ["#/schedule", "الجدول والشفتات", "calendar", "var(--red)"], ["#/attendance", "الحضور", "clock", "var(--indigo)"],
    ["#/requests", "الطلبات", "tray", "var(--pink)", "req"], ["#/payroll", "الرواتب", "money", "var(--green)", "pay", "pay"],
    ["#/documents", "الوثائق", "doc", "var(--teal)", "docs", "pay"], ["#/device", "جهاز البصمة", "finger", "var(--purple)", null, "pay"],
    ["#/settings", "الإعدادات", "gear", "var(--gray)"],
  ];
  const MTABS = ["#/", "#/attendance", "#/requests", "#/schedule"];
  let mainEl, navEl, sideEl, mtabEl;
  const isSup = () => S.me && S.me.role === "supervisor";
  const navItems = () => NAV.filter((x) => !(x[5] === "pay" && isSup()));

  function shell() {
    clear(root);
    navEl = h("nav", { class: "nav", "aria-label": "القائمة" });
    for (const [href, label, ic, color, badge] of navItems()) {
      navEl.appendChild(h("a", { href, "data-badge": badge || null }, tile(ic, color), h("span", { class: "lbl", text: label })));
    }
    sideEl = h("aside", { class: "side" },
      h("div", { class: "brand" }, U.wordmark("brand-word", "ملفى"), h("span", { class: "brand-sub", text: isSup() ? "حساب مشرف" : "الموارد البشرية" })),
      navEl,
      h("div", { class: "salwa", "aria-hidden": "true" }),
      h("div", { class: "side-foot" }, h("span", { text: S.me.name || S.me.username }),
        h("button", { class: "btn sm", onclick: logout, text: "خروج" })));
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
    let m;
    for (const [href, label, ic, color] of navItems().filter((x) => !MTABS.includes(x[0]))) {
      list.appendChild(h("a", { href, onclick: () => m.close() }, tile(ic, color), h("span", { class: "lbl", text: label }), chev()));
    }
    const out = h("div", { class: "more-list", style: { marginTop: "22px" } },
      h("a", { href: "#", onclick: (ev) => { ev.preventDefault(); m.close(); logout(); } }, tile("out", "var(--red)"), h("span", { class: "lbl", style: { color: "var(--red)" }, text: "تسجيل الخروج" })));
    m = modal("ملفى", h("div", null, list, out), [{ label: "تم" }]);
  }

  async function logout() {
    await api("POST", "/api/admin/logout").catch(() => {});
    S.me = null;
    renderLogin();
  }

  function setActive(hash) {
    [...navEl.querySelectorAll("a"), ...mtabEl.querySelectorAll("a")].forEach((a) => {
      const href = a.getAttribute("href");
      const on = href === "#/" ? hash === "#/" || hash === "" : hash.startsWith(href);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    const inTabs = MTABS.some((x) => (x === "#/" ? hash === "#/" || hash === "" : hash.startsWith(x)));
    const more = mtabEl.querySelector("[data-more]");
    if (inTabs) more.removeAttribute("aria-current"); else more.setAttribute("aria-current", "page");
  }

  async function refreshBadges() {
    try {
      const d = await api("GET", "/api/admin/dashboard");
      const req = d.pending.leaves + d.pending.advances + d.pending.swaps + (d.pending.corrections || 0);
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

  let routeSeq = 0, refreshTimer = null;
  async function route() {
    if (!S.me) return;
    const seq = ++routeSeq;
    clearInterval(refreshTimer);
    const hash = location.hash || "#/";
    setActive(hash);
    if (!mainEl.firstChild) mainEl.appendChild(h("div", { class: "loading" }));
    mainEl.style.opacity = ".55";
    const parts = hash.split("?")[0].slice(2).split("/");
    try {
      await meta();
      await emps();
      const page = { "": pageToday, employees: parts[1] ? pageEmployee : pageEmployees, schedule: pageSchedule,
        attendance: pageAttendance, requests: pageRequests, payroll: parts[1] ? pageRun : pagePayroll,
        documents: pageDocuments, device: pageDevice, settings: pageSettings }[parts[0]] || pageToday;
      const view = await page(parts[1]);
      if (seq !== routeSeq) return;      // a newer navigation started: drop this result
      mainEl.style.opacity = "";
      clear(mainEl).appendChild(view);
      mainEl.querySelectorAll(".table-wrap table").forEach((t) => { if (!t.classList.contains("roster") && !t.hasAttribute("data-nocard")) cardify(t); });
      mainEl.focus({ preventScroll: true });
      if (page === pageToday) refreshTimer = setInterval(() => { if (!document.hidden && !document.querySelector("dialog[open]")) route(); }, 60000);
    } catch (e) {
      if (seq !== routeSeq || e.status === 401) return;
      mainEl.style.opacity = "";
      clear(mainEl).appendChild(h("div", { class: "panel empty" }, h("p", { text: e.message }), h("button", { class: "btn", text: "إعادة المحاولة", onclick: route })));
    }
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden && S.me && (location.hash || "#/") === "#/") route(); });
  function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }

  // -------------------------------------------------------------- login
  function loginBox(title, sub, form) {
    clear(root).appendChild(h("div", { class: "login" }, h("div", { class: "salwa", "aria-hidden": "true" }), h("div", { class: "login-box" },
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
        await boot();
      } catch (e) { err.textContent = e.message; }
    });
    loginBox("ملفى", "إدارة الموارد البشرية", form);
    if (msg) toast(msg);
    user.focus();
  }

  function renderChangePassword() {
    const cur = input("current", "", { type: "password", autocomplete: "current-password", dir: "ltr" });
    const nw = input("new", "", { type: "password", autocomplete: "new-password", dir: "ltr", minlength: 10, placeholder: "10 أحرف على الأقل" });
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

  const KIND_AR = { missing_out: "ما بصم خروج", missing_in: "ما بصم دخول", missing: "بصمة ناقصة", absent: "غياب بدون عذر" };
  function retroNote(r) {
    if (r && r.retro) toast("اليوم داخل مسير معتمد، فالفرق بيُضاف تلقائيًا للمسير القادم");
  }
  async function quickPunch(it, ts, note) {
    const r = await api("POST", "/api/admin/punches", { employee_id: it.employee_id, ts, note });
    toast("تمت إضافة البصمة"); retroNote(r); route();
  }

  function reviewCard(rv) {
    const box = h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "يحتاج تصحيح" }),
      rv && rv.pending_requests ? h("a", { class: "btn sm", href: "#/requests?tab=corrections", text: `طلبات الموظفين (${rv.pending_requests})` }) : null));
    if (!rv) return box;
    if (!rv.items.length) {
      box.appendChild(h("p", { class: "muted", text: `كل البصمات مكتملة من ${date(rv.start)} إلى ${date(rv.end)}.` }));
      return box;
    }
    const list = h("div", { class: "fixlist" });
    for (const it of rv.items.slice(0, 8)) {
      const acts = h("div", { class: "btn-row" });
      if (it.kind === "missing_out" && it.end) {
        acts.appendChild(h("button", { class: "btn sm primary", text: `خرج ${time(it.end)}`,
          onclick: () => quickPunch(it, it.end, "نسي يبصم خروج، أُضيف على نهاية الشفت") }));
      }
      if (it.kind === "missing_in" && it.start) {
        acts.appendChild(h("button", { class: "btn sm primary", text: `دخل ${time(it.start)}`,
          onclick: () => quickPunch(it, it.start, "نسي يبصم دخول، أُضيف على بداية الشفت") }));
      }
      if (it.kind === "absent") {
        acts.appendChild(h("button", { class: "btn sm", text: "غياب بعذر", onclick: async () => {
          const note = await U.promptBox("غياب بعذر", "وش العذر؟", "", true);
          if (!note) return;
          const r = await api("POST", "/api/admin/attendance/override", { employee_id: it.employee_id, date: it.date, status: "excused", note });
          toast("تم تسجيل العذر"); retroNote(r); route();
        } }));
        acts.appendChild(h("button", { class: "btn sm", text: "تأكيد الغياب", onclick: async () => {
          await api("POST", "/api/admin/attendance/override", { employee_id: it.employee_id, date: it.date, status: "confirmed", note: "غياب مؤكد" });
          toast("تم تأكيد الغياب"); route();
        } }));
      }
      acts.appendChild(h("button", { class: "btn sm ghost", text: "تفاصيل", onclick: () => dayDetail({ employee_id: it.employee_id, name: it.name }, it) }));
      const wa = waLink(it.phone, `السلام عليكم ${it.name}، يوم ${date(it.date)}: ${KIND_AR[it.kind]}. تقدر ترسل طلب تصحيح من موقع الموظفين أو ترد علي هنا.`);
      list.appendChild(h("div", { class: "item" },
        h("div", { class: "who" }, h("a", { href: `#/employees/${it.employee_id}`, text: it.name }),
          h("small", { text: `${dayShort(it.date)}، ${KIND_AR[it.kind]}${it.shift_name ? ` (${it.shift_name} ${time(it.start)}–${time(it.end)})` : ""}` })),
        acts, wa ? h("a", { class: "wa", href: wa, target: "_blank", rel: "noopener", text: "واتساب" }) : null));
    }
    if (rv.items.length > 8) list.appendChild(h("p", { class: "small muted", text: `و${rv.items.length - 8} غيرها في صفحة الحضور.` }));
    box.appendChild(list);
    return box;
  }

  // When the system runs on the office PC, this is the temporary address staff open on their phones.
  function linkCard(pl) {
    const local = location.hostname === "localhost" || location.hostname === "127.0.0.1";
    // Online, the employee site lives at this same address; on the office PC it is the temporary tunnel link.
    if (!local) pl = { url: location.origin, fixed: true };
    if (!pl || !pl.url) return null;
    const copy = async (text) => { try { await navigator.clipboard.writeText(text); toast("تم النسخ"); } catch (e) { toast(text); } };
    const msg = `موقع موظفي ملفى: ${pl.url}\nادخل برقمك الوظيفي والرمز.`;
    return h("section", { class: "panel", style: { marginBottom: "16px" } },
      h("div", { class: "panel-head" }, h("h2", { text: "رابط موقع الموظفين" })),
      h("p", { class: "small", text: "أرسل هذا الرابط للموظفين. يفتحونه من جوالاتهم ويدخلون برقم الموظف والرمز، ويشوفون حضورهم وجدولهم ورواتبهم ويرسلون طلباتهم." }),
      h("p", null, h("a", { href: pl.url, target: "_blank", rel: "noopener", dir: "ltr", style: { wordBreak: "break-all", fontWeight: 600 }, text: pl.url })),
      h("div", { class: "btn-row" },
        h("a", { class: "btn sm primary", href: `https://wa.me/?text=${encodeURIComponent(msg)}`, target: "_blank", rel: "noopener", text: "أرسله للموظفين بالواتساب" }),
        h("button", { class: "btn sm", text: "نسخ الرابط", onclick: () => copy(pl.url) }),
        h("button", { class: "btn sm", text: "رابط الداشبورد لجوالك", onclick: () => copy(pl.url + "/admin") })),
      pl.fixed ? null : h("p", { class: "small muted", style: { marginTop: "10px" }, text: "الرابط يتغير لو طفيت الكمبيوتر أو أوقفت النظام. وقتها ارجع لهذي الصفحة وأرسل الجديد." }));
  }

  async function pageToday() {
    const [d0, rv, pl] = await Promise.all([refreshBadges(), api("GET", "/api/admin/review").catch(() => null),
      api("GET", "/api/admin/public-link").catch(() => null)]);
    const d = d0 || await api("GET", "/api/admin/dashboard");
    const c = d.counts;
    const ledger = h("div", { class: "ledger" },
      h("div", { class: "ok" }, h("span", { text: "على رأس العمل" }), h("b", { text: c.present })),
      h("div", { class: c.late ? "warn" : "" }, h("span", { text: "متأخرين" }), h("b", { text: c.late })),
      h("div", { class: c.absent ? "bad" : "" }, h("span", { text: "غياب" }), h("b", { text: c.absent })),
      h("div", null, h("span", { text: "ما بصموا بعد" }), h("b", { text: c.not_in_yet })),
      h("div", null, h("span", { text: "راحة" }), h("b", { text: c.off })),
      h("div", null, h("span", { text: "إجازة" }), h("b", { text: c.leave })),
      c.off_worked ? h("div", null, h("span", { text: "داوموا يوم راحتهم" }), h("b", { text: c.off_worked })) : null);

    // time axis
    const axis = h("div", { class: "tl-axis" });
    for (let k = 0; k <= 21; k += 3) {
      const hr = (6 + k) % 24;
      axis.appendChild(h("span", { class: k % 6 ? "minor" : null, style: { right: (k / 21 * 100) + "%" }, text: time(`2000-01-01 ${String(hr).padStart(2, "0")}:00`) }));
    }
    const tl = h("div", { class: "tl" }, h("div"), axis, h("div", { class: "tl-status tl-blank" }));
    const nowPct = pos(d.now, d.date);
    const shiftColor = {};
    d.shifts.forEach((s) => { shiftColor[s.id] = s.color; });
    for (const r of d.board) {
      const track = h("div", { class: "tl-track" });
      if (r.start && r.end) {
        const a = pos(r.start, d.date), b = pos(r.end, d.date);
        track.appendChild(h("div", { class: "tl-shift", style: { right: a + "%", width: (b - a) + "%", boxShadow: `inset 0 0 0 1.5px ${shiftColor[r.shift_id] || "var(--gray)"}` } }));
        if (r.late && r.in) {
          const li = pos(r.in, d.date);
          track.appendChild(h("div", { class: "tl-late", style: { right: a + "%", width: Math.max(0.4, li - a) + "%" }, title: `تأخير ${hm(r.late)}` }));
        }
      }
      if (r.in) {
        const a = pos(r.in, d.date);
        const open = !r.out;
        const b = r.out ? pos(r.out, d.date) : (r.status === "in_progress" ? nowPct : a + 0.6);
        track.appendChild(h("div", { class: "tl-work" + (open ? " open" : "") + (r.ot ? " ot" : ""), style: { right: a + "%", width: Math.max(0.6, b - a) + "%" },
          title: `${time(r.in)} ← ${r.out ? time(r.out) : "ما بصم خروج"}` }));
        for (const p of r.punches) track.appendChild(h("div", { class: "tl-tick", style: { right: pos(p, d.date) + "%" }, title: time(p) }));
      }
      if (nowPct > 0 && nowPct < 100) track.appendChild(h("div", { class: "tl-now", style: { right: nowPct + "%" } }));
      const sub = r.shift_name ? `${r.shift_name} ${time(r.start)} – ${time(r.end)}` : (r.status === "leave" ? leaveName(r.leave_type) : r.status === "unscheduled" ? "بدون جدول" : r.status === "exempt" ? "معفى من البصمة" : "راحة");
      tl.append(h("div", { class: "tl-name" }, h("a", { href: `#/employees/${r.employee_id}`, text: r.name }),
          r.health_expired ? h("span", { class: "hb", text: "شهادة صحية منتهية" }) : null, h("small", { text: sub })),
        track, h("div", { class: "tl-status" }, dayStatus(r)));
    }
    if (!d.board.length) tl.appendChild(h("div", { class: "empty span-all", style: { gridColumn: "1 / -1" }, text: "أضف الموظفين من صفحة الموظفين عشان يظهر جدول اليوم" }));

    const board = h("section", { class: "board", "aria-label": "دوام اليوم" },
      h("div", { class: "board-head" }, h("h2", { text: "دوام اليوم" }),
        h("div", { class: "board-legend" },
          h("span", null, h("i", { style: { background: "var(--fill-3)" } }), "الشفت"),
          h("span", null, h("i", { style: { background: "var(--green)" } }), "الحضور الفعلي"),
          h("span", null, h("i", { style: { background: "var(--orange)" } }), "تأخير"),
          h("span", null, h("i", { style: { background: "var(--blue)" } }), "أوفر تايم"),
          h("span", null, h("i", { style: { background: "var(--red)", width: "2px" } }), "الآن"))),
      tl);

    const p = d.pending;
    const todoRow = (href, ic, color, label, count) => h("a", { href }, tile(ic, color), h("span", { class: "lbl", text: label }), h("b", { text: count }), chev());
    const todo = h("div", { class: "todo" },
      (p.payroll || []).map((x) => todoRow(`#/payroll/${x.id}`, "money", "var(--green)", x.kind === "approve" ? "مسير رواتب ينتظر موافقتك" : "مسير رجع لك بملاحظة", 1)),
      todoRow("#/requests", "leaf", "var(--green)", "طلبات إجازة", p.leaves),
      todoRow("#/requests?tab=corrections", "clock", "var(--teal)", "تصحيح بصمة", p.corrections || 0),
      isSup() ? null : todoRow("#/requests?tab=advances", "money", "var(--orange)", "طلبات سلفة", p.advances),
      todoRow("#/requests?tab=swaps", "swap", "var(--indigo)", "تبديل شفتات", p.swaps));
    const cyc = d.cycle;
    const est = h("div", { class: "small muted", text: "" });
    const estBtn = h("button", { class: "btn sm", text: "تقدير رواتب الدورة", onclick: async () => {
      estBtn.disabled = true;
      const e = await api("GET", "/api/admin/dashboard/cycle-estimate");
      clear(est).append(`الصافي حتى الآن تقريبًا ${money(e.net)} ر.س، تأمينات المنشأة ${money(e.gosi_employer)} ر.س، أوفر تايم ${money(e.ot_pay)} ر.س`);
    } });
    const left = h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("h2", { text: "يحتاج قرارك" })), todo,
      h("div", { style: { marginTop: "14px", paddingTop: "14px", borderTop: ".5px solid var(--sep)" } },
        h("h3", { text: "دورة الرواتب الحالية" }),
        h("p", { class: "small", style: { margin: ".3rem 0 .6rem" } },
          `من ${date(cyc.start)} إلى ${date(cyc.end)}، باقي ${cyc.days_left} يوم، والصرف ${date(cyc.pay_date)}`),
        isSup() ? null : h("div", { class: "btn-row" }, estBtn, h("a", { class: "btn sm", href: "#/payroll", text: "الرواتب" })), est));
    const alertsBox = h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "تنبيهات" })));
    const alerts = d.alerts.filter((a) => !(isSup() && a.kind === "document"));
    if (!alerts.length) alertsBox.appendChild(h("p", { class: "muted", text: "ما فيه تنبيهات." }));
    for (const a of alerts) {
      const cls = { danger: "bad", warn: "warn", info: "info" }[a.level];
      const when = a.date ? (a.days < 0 ? `انتهت قبل ${-a.days} يوم` : a.days === 0 ? "اليوم" : `بعد ${a.days} يوم`) : "";
      alertsBox.appendChild(h("div", { class: "alert-line" }, tile(a.kind === "device" || a.kind === "pins" ? "finger" : a.kind === "probation" ? "clock" : "doc",
        { bad: "var(--red)", warn: "var(--orange)", info: "var(--blue)" }[cls]),
        h("div", null, a.employee_id ? h("a", { href: `#/employees/${a.employee_id}`, text: a.text }) :
          h("a", { href: a.kind === "device" || a.kind === "pins" ? "#/device" : "#/", text: a.text }),
          when ? h("div", { class: "small muted", text: `${when} (${date(a.date)})` }) : null)));
    }
    return h("div", null,
      head("اليوم في ملفى", `${U.dayName(d.date, true)} ${date(d.date, { day: "numeric", month: "long", year: "numeric" })}، يتحدث كل دقيقة`,
        h("button", { class: "btn", text: "تحديث", onclick: route })),
      linkCard(pl), ledger, h("div", { class: "top-cards" }, reviewCard(rv), left), board, h("div", { style: { marginTop: "16px" } }, alertsBox));
  }

  // ---------------------------------------------------------- employees
  function weekSummary(e) {
    const sh = Object.fromEntries((S.shifts || []).map((s) => [s.id, s.name]));
    const offs = WEEK_ORDER.filter((d) => !e.default_week[String(d)]).map((d) => WD[d]);
    const names = [...new Set(Object.values(e.default_week).map((id) => sh[id]).filter(Boolean))];
    return `${names.join(" / ") || "بدون جدول"}${offs.length && offs.length < 7 ? "، راحة " + offs.join(" و") : ""}`;
  }

  async function pageEmployees() {
    await shifts();
    const list = await emps(true);
    let filter = "active";
    const body = h("tbody");
    const search = input("q", "", { type: "search", placeholder: "بحث بالاسم أو الرقم", style: { maxWidth: "260px" } });
    const cols = ["الرقم", "الاسم", "المسمى", "الجنسية", "رقم البصمة", "الجدول", isSup() ? null : "الراتب الشهري", "الحالة"].filter(Boolean);
    function draw() {
      clear(body);
      const q = search.value.trim().toLowerCase();
      const rows = list.filter((e) => (filter === "all" || e.status === filter) &&
        (!q || [e.name_ar, e.name_en, e.emp_no, e.device_pin, e.phone].some((v) => String(v || "").toLowerCase().includes(q))));
      for (const e of rows) {
        body.appendChild(h("tr", { class: "click", onclick: () => { location.hash = `#/employees/${e.id}`; } },
          h("td", { class: "num", text: e.emp_no }),
          h("td", null, h("b", { text: e.name_ar }), e.name_en ? h("div", { class: "small muted", text: e.name_en }) : null),
          h("td", { text: e.job_title || "—" }),
          h("td", { text: (e.nationality || (e.is_saudi ? "سعودي" : "—")) }),
          h("td", { class: "num", text: e.device_pin || "—" }),
          h("td", { class: "small", text: weekSummary(e) }),
          isSup() ? null : h("td", { class: "end" }, sar(e.gross)),
          h("td", null, chip({ active: ["على رأس العمل", "ok"], inactive: ["منتهية خدمته", ""] }, e.status))));
      }
      if (!rows.length) body.appendChild(h("tr", null, h("td", { colspan: cols.length, class: "empty", text: list.length ? "ما فيه نتائج" : "ما فيه موظفين. ابدأ بإضافة أول موظف." })));
      cardify(body.closest("table") || h("table"));
    }
    search.addEventListener("input", draw);
    const seg = h("div", { class: "seg", role: "group" });
    for (const [k, label] of [["active", "على رأس العمل"], ["inactive", "منتهية خدمتهم"], ["all", "الكل"]]) {
      seg.appendChild(h("button", { "aria-pressed": String(k === filter), text: label, onclick: (ev) => {
        filter = k; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        ev.currentTarget.setAttribute("aria-pressed", "true"); draw();
      } }));
    }
    const view = h("div", null,
      head("الموظفين", `${list.filter((e) => e.status === "active").length} موظف على رأس العمل`,
        isSup() ? null : h("button", { class: "btn primary", text: "إضافة موظف", onclick: () => employeeForm() })),
      h("div", { class: "btn-row", style: { marginBottom: ".8rem", justifyContent: "space-between" } }, seg, search),
      h("div", { class: "table-wrap" }, h("table", null,
        h("thead", null, h("tr", null, cols.map((t) => h("th", { class: t === "الراتب الشهري" ? "end" : "", text: t })))), body)));
    draw();
    return view;
  }

  async function employeeForm(e) {
    const m = await meta();
    const sh = await shifts();
    const isNew = !e;
    e = e || { gender: "M", contract_type: "fixed", gosi_system: "new", status: "active", probation_days: 90, default_week: {},
      hire_date: U.isoToday(), basic: 0, housing: 0, transport: 0, other_allowance: 0, leave_opening: 0, is_muslim: 1, lang: "ar" };
    const shiftOpts = [["", "راحة"], ...sh.filter((s) => s.active).map((s) => [s.id, `${s.name} (${s.start_time}–${s.end_time})`])];
    const week = h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(130px, 1fr))" } },
      WEEK_ORDER.map((d) => field(WD[d], select("wk_" + d, shiftOpts, e.default_week[String(d)] || ""))));
    const num_ = (name, v, extra) => input(name, v ?? "", Object.assign({ type: "number", step: "0.01", min: "0", inputmode: "decimal" }, extra || {}));
    const form = h("form", null,
      h("fieldset", null, h("legend", { text: "البيانات الأساسية" }), h("div", { class: "grid" },
        field("رقم الموظف", input("emp_no", e.emp_no, { required: true, dir: "ltr" })),
        field("الاسم بالعربي", input("name_ar", e.name_ar, { required: true })),
        field("الاسم بالإنجليزي", input("name_en", e.name_en, { dir: "ltr" })),
        field("الجنس", select("gender", [["M", "ذكر"], ["F", "أنثى"]], e.gender)),
        field("الجنسية", input("nationality", e.nationality)),
        field("رقم الهوية أو الإقامة", input("id_number", e.id_number, { dir: "ltr", inputmode: "numeric" })),
        field("الجوال", input("phone", e.phone, { type: "tel", dir: "ltr", placeholder: "05xxxxxxxx" }), "يدخل فيه موقع الموظفين، ونرسل له عليه واتساب"),
        field("البريد", input("email", e.email, { type: "email", dir: "ltr" })),
        field("المسمى الوظيفي", input("job_title", e.job_title)),
        field("القسم", input("department", e.department)),
        field("رقم البصمة في الجهاز", input("device_pin", e.device_pin, { dir: "ltr", inputmode: "numeric" }), "نفس الرقم المسجل للموظف في جهاز البصمة"),
        field("لغة موقع الموظف", select("lang", [["ar", "العربية"], ["en", "English"]], e.lang || "ar")),
        h("label", { class: "check" }, h("input", { type: "checkbox", name: "is_saudi", checked: !!e.is_saudi }), "سعودي الجنسية"),
        h("label", { class: "check" }, h("input", { type: "checkbox", name: "is_muslim", checked: e.is_muslim !== 0 && e.is_muslim !== false }),
          "مسلم (تنطبق عليه ساعات رمضان المخفضة، المادة 98)"),
        h("label", { class: "check" }, h("input", { type: "checkbox", name: "attendance_exempt", checked: !!e.attendance_exempt }),
          "معفى من البصمة والدوام (مدير): ما ينحسب عليه غياب ولا تأخير ولا أوفر تايم"),
        h("label", { class: "check" }, h("input", { type: "checkbox", name: "mobile_punch", checked: e.mobile_punch !== 0 && e.mobile_punch !== false }),
          "يقدر يبصم من جواله (لما تكون البصمة من الجوال مفعلة في الإعدادات)"))),
      h("fieldset", null, h("legend", { text: "العقد" }), h("div", { class: "grid" },
        field("تاريخ المباشرة", input("hire_date", e.hire_date, { type: "date", required: true })),
        field("نوع العقد", select("contract_type", [["fixed", "محدد المدة"], ["indefinite", "غير محدد المدة"]], e.contract_type)),
        field("نهاية العقد", input("contract_end", e.contract_end, { type: "date" })),
        field("فترة التجربة (يوم)", input("probation_days", e.probation_days, { type: "number", min: 0, max: 180 }), "الحد الأعلى 180 يوم (المادة 53)"),
        field("الحالة", select("status", [["active", "على رأس العمل"], ["inactive", "منتهية خدمته"]], e.status)),
        field("تاريخ آخر يوم عمل", input("end_date", e.end_date, { type: "date" }), "بعد هذا اليوم تتحول حالته لمنتهية خدمته تلقائيًا"),
        field("سبب انتهاء الخدمة", select("end_reason", [["", "—"], ...Object.entries(m.end_reasons).map(([k, v]) => [k, v.ar])], e.end_reason)))),
      h("fieldset", null, h("legend", { text: "الراتب والتأمينات" }), h("div", { class: "grid" },
        field("الراتب الأساسي", num_("basic", e.basic)), field("بدل السكن", num_("housing", e.housing)),
        field("بدل النقل", num_("transport", e.transport)), field("بدلات أخرى", num_("other_allowance", e.other_allowance)),
        isNew ? null : field("الراتب الجديد يبدأ من", input("salary_effective", U.isoToday(), { type: "date" }), "لو غيّرت الراتب: الأيام قبل هذا التاريخ تنحسب بالراتب القديم"),
        field("التأمينات الاجتماعية", select("gosi_system", [["legacy", "النظام السابق (مسجل قبل 3 يوليو 2024)"], ["new", "النظام الجديد (أول تسجيل من 3 يوليو 2024)"], ["none", "غير مشترك"]], e.gosi_system),
          "لغير السعوديين: المنشأة تدفع 2% أخطار مهنية فقط"),
        field("البنك", input("bank", e.bank)), field("الآيبان", input("iban", e.iban, { dir: "ltr", placeholder: "SA…" })))),
      h("fieldset", null, h("legend", { text: "الجدول الأسبوعي الافتراضي" }), week,
        h("p", { class: "small muted", text: "أيام الراحة ما يُحسب فيها غياب، ولو داوم فيها تنحسب ساعاته كلها أوفر تايم. تقدر تغيّر أي يوم من صفحة الجدول." })),
      h("fieldset", null, h("legend", { text: "رصيد الإجازة الافتتاحي" }), h("div", { class: "grid" },
        field("الرصيد", input("leave_opening", e.leave_opening, { type: "number", step: "0.5" }), "رصيده المتبقي من نظامك القديم"),
        field("كما في تاريخ", input("leave_opening_date", e.leave_opening_date, { type: "date" }), "يبدأ الاستحقاق من هذا التاريخ"))),
      field("ملاحظات", h("textarea", { name: "notes", text: e.notes || "" })));
    modal(e.id ? `تعديل بيانات ${e.name_ar}` : "إضافة موظف", form, [
      { label: e.id ? "حفظ التعديلات" : "إضافة الموظف", kind: "primary", run: async () => {
        const d = formData(form);
        const wk = {};
        WEEK_ORDER.forEach((day) => { if (d["wk_" + day]) wk[String(day)] = Number(d["wk_" + day]); delete d["wk_" + day]; });
        d.default_week = wk;
        if (e.id) {
          await api("PUT", `/api/admin/employees/${e.id}`, d);
          toast("تم حفظ التعديلات");
          await emps(true);
          route();
        } else {
          const r = await api("POST", "/api/admin/employees", d);
          await emps(true);
          route();
          setTimeout(() => onboarding(Object.assign({ id: r.id }, d), r), 250);
        }
      } },
      { label: "إلغاء" },
    ], { wide: true });
  }

  function pinMessage(name, empNo, pin) {
    return `أهلًا ${name}، هذا دخولك لموقع موظفي ملفى: ${location.origin}/\nرقم الموظف: ${empNo}\nالرمز المؤقت: ${pin}\nبيُطلب منك تغييره أول مرة تدخل. Welcome! Employee no. ${empNo}, temporary PIN ${pin}.`;
  }

  // After adding someone: everything needed before their first shift, in one place.
  function onboarding(e, r) {
    const wa = waLink(e.phone, pinMessage(e.name_ar, e.emp_no, r.pin));
    const step = (title, ...body) => h("div", { class: "item" }, h("div", { class: "who" }, h("b", { text: title }), ...body));
    const devBtns = h("div", { class: "btn-row" });
    if (e.device_pin && r.devices && r.devices.length) {
      for (const dv of r.devices) {
        devBtns.appendChild(h("button", { class: "btn sm", text: `أضفه في ${dv.name}`, onclick: async (ev) => {
          ev.currentTarget.disabled = true;
          await api("POST", `/api/admin/devices/${dv.id}/command`, { action: "push_user", employee_id: e.id });
          toast("أُرسل للجهاز، بيظهر فيه خلال دقيقة");
        } }));
      }
    }
    const body = h("div", { class: "fixlist" },
      step("1. أرسل له رمز الدخول",
        h("small", null, "رقم الموظف ", h("span", { class: "copy", text: e.emp_no }), " والرمز المؤقت ", h("span", { class: "copy", style: { letterSpacing: ".15em" }, text: r.pin })),
        h("div", { class: "btn-row", style: { marginTop: "6px" } },
          wa ? h("a", { class: "btn sm primary", href: wa, target: "_blank", rel: "noopener", text: "إرسال بالواتساب" }) : h("span", { class: "small muted", text: "أضف جواله عشان ترسلها واتساب" }),
          h("button", { class: "btn sm", text: "نسخ الرسالة", onclick: async () => { await navigator.clipboard.writeText(pinMessage(e.name_ar, e.emp_no, r.pin)); toast("تم النسخ"); } }))),
      step("2. أضفه في جهاز البصمة",
        h("small", { text: !e.device_pin ? "حدد رقم البصمة في بياناته أولًا." : r.devices && r.devices.length
          ? `يُضاف برقم البصمة ${e.device_pin} واسمه.` : `ما فيه جهاز مربوط بالنظام. أضفه في الجهاز يدويًا برقم ${e.device_pin}.` }), devBtns),
      step("3. سجّل بصمة إصبعه عند الجهاز",
        h("small", { text: `في الجهاز: إدارة المستخدمين ← ابحث عن ${e.device_pin || "رقمه"} ← تعديل ← بصمة الإصبع، ويبصم 3 مرات. سجّل إصبعين احتياط.` })),
      step("4. أضف وثائقه",
        h("small", { text: "الإقامة أو الهوية، الشهادة الصحية (إلزامية للعاملين في الأغذية)، والعقد." }),
        h("div", { class: "btn-row", style: { marginTop: "6px" } }, h("button", { class: "btn sm", text: "إضافة وثيقة", onclick: () => documentForm({ employee_id: e.id, doc_type: "health_card" }) }))),
      step("5. راجع جدوله", h("small", { text: "تأكد إن أيام دوامه وراحته صحيحة في صفحة الجدول قبل أول يوم." })));
    modal(`${e.name_ar}: جاهز للبدء`, body, [{ label: "تم", kind: "primary" }, { label: "فتح ملفه", run: () => { location.hash = `#/employees/${e.id}`; } }]);
  }

  function showPin(name, empNo, pin, phone) {
    const wa = waLink(phone, pinMessage(name, empNo, pin));
    modal("رمز دخول الموظف", h("div", null,
      h("p", { text: `هذا رمز دخول ${name} لموقع الموظفين. أعطه له، وبيُطلب منه تغييره أول مرة يدخل.` }),
      h("dl", { class: "kv" }, h("dt", { text: "رقم الموظف" }), h("dd", { class: "num", text: empNo }),
        h("dt", { text: "الرمز" }), h("dd", null, h("span", { class: "copy", style: { fontSize: "1.3rem", letterSpacing: ".2em" }, text: pin }))),
      wa ? h("p", null, h("a", { class: "btn primary", href: wa, target: "_blank", rel: "noopener", text: "إرسال بالواتساب" })) : null,
      h("p", { class: "small muted", text: "الرمز ما يظهر مرة ثانية. لو ضاع تقدر تطلع رمز جديد من ملف الموظف." })),
    [{ label: "تم", kind: "primary" }]);
  }

  // ---------------------------------------------------- printable documents
  const fmtSar = (v) => `${money(v)} ر.س`;
  function docHead(titleAr, titleEn, company) {
    return h("div", { class: "bi", style: { marginBottom: "18px", borderBottom: "2px solid #000", paddingBottom: "10px" } },
      h("div", null, h("h1", { text: titleAr }), h("div", { text: company.ar })),
      h("div", null, h("h1", { text: titleEn }), h("div", { text: company.en })));
  }
  function settlementDoc(r) {
    const e = r.employee;
    const rows = [
      [`راتب الدورة حتى آخر يوم (${date(r.cycle.start)} – ${date(r.end_date)})`, r.cycle.already_paid ? "ضمن مسير الدورة" : fmtSar(r.salary_part)],
      [`مكافأة نهاية الخدمة (${n(r.eos.years)} سنة، ${r.eos.rule})`, fmtSar(r.eos.award)],
      [`تعويض رصيد الإجازة (${n(r.leave_balance)} يوم، المادة 111)`, fmtSar(r.leave_compensation)],
      r.notice_pay ? ["تعويض مهلة الإشعار (المادة 76)", fmtSar(r.notice_pay)] : null,
    ].filter(Boolean);
    return h("div", { class: "doc-print" }, docHead("مخالصة نهائية", "Final Settlement", { ar: r.company_ar, en: r.company_en }),
      h("table", null, h("tbody", null,
        [["الموظف", `${e.name_ar}${e.name_en ? " / " + e.name_en : ""}`], ["رقم الموظف", e.emp_no], ["رقم الهوية أو الإقامة", e.id_number || "—"],
          ["الجنسية", e.nationality || "—"], ["المسمى", e.job_title || "—"], ["تاريخ المباشرة", date(e.hire_date)], ["آخر يوم عمل", date(r.end_date)],
          ["سبب انتهاء العلاقة", r.reason_ar], ["الأجر الأخير", fmtSar(r.wage)]].map(([k, v]) => h("tr", null, h("th", { text: k }), h("td", { text: v }))))),
      h("h3", { style: { margin: "18px 0 6px" }, text: "المستحقات" }),
      h("table", null, h("tbody", null, rows.map(([k, v]) => h("tr", null, h("td", { text: k }), h("td", { style: { textAlign: "left" }, text: v }))),
        h("tr", null, h("th", { text: "الإجمالي المستحق" }), h("th", { style: { textAlign: "left" }, text: fmtSar(r.total) })))),
      h("p", { style: { marginTop: "14px" }, text: `تُصرف خلال ${r.pay_by_days} يوم من انتهاء العلاقة، أي قبل ${date(r.pay_by)} (المادة 88). أي سلفة متبقية تُخصم من المستحقات.` }),
      h("p", { style: { marginTop: "14px" }, text: `أقر أنا ${e.name_ar} باستلامي المبلغ المذكور أعلاه كاملًا، وهو كامل مستحقاتي عن فترة عملي لدى ${r.company_ar}.` }),
      h("div", { class: "sign" }, h("div", { text: "توقيع الموظف والتاريخ" }), h("div", { text: "توقيع صاحب العمل والختم" })));
  }
  function serviceCertDoc(e, endDate, company) {
    return h("div", { class: "doc-print" }, docHead("شهادة خدمة", "Certificate of Service", company),
      h("div", { class: "bi" },
        h("div", null, h("p", { text: `تشهد ${company.ar} بأن ${e.name_ar}، ${e.nationality || ""}، رقم الهوية أو الإقامة ${e.id_number || "—"}، عمل لديها بوظيفة ${e.job_title || "—"} من ${date(e.hire_date)} إلى ${date(endDate)}.` }),
          h("p", { text: "أُعطيت له هذه الشهادة بناءً على طلبه ودون مقابل (المادة 64)." })),
        h("div", null, h("p", { text: `${company.en} certifies that ${e.name_en || e.name_ar}, ID ${e.id_number || "—"}, worked with us as ${e.job_title || "—"} from ${e.hire_date} to ${endDate}.` }),
          h("p", { text: "This certificate is issued at the employee's request, free of charge." }))),
      h("p", { style: { marginTop: "20px" }, text: `التاريخ: ${date(U.isoToday())}` }),
      h("div", { class: "sign" }, h("div", { text: "" }), h("div", { text: "صاحب العمل والختم" })));
  }
  function salaryCertDoc(c) {
    const comp = { ar: c.company_ar, en: c.company_en };
    return h("div", { class: "doc-print" }, docHead("تعريف بالراتب", "Salary Certificate", comp),
      h("div", { class: "bi" },
        h("div", null, h("p", { text: `تشهد ${c.company_ar} بأن ${c.name_ar}، ${c.nationality || ""}، رقم الهوية أو الإقامة ${c.id_number || "—"}، ${c.still_employed ? "يعمل" : "كان يعمل"} لديها بوظيفة ${c.job_title || "—"} منذ ${date(c.hire_date)}، ويتقاضى راتبًا شهريًا إجماليًا قدره ${fmtSar(c.gross)}.` }),
          h("p", { text: "أُعطي هذا التعريف بناءً على طلبه دون أدنى مسؤولية على المنشأة." })),
        h("div", null, h("p", { text: `${c.company_en} certifies that ${c.name_en || c.name_ar}, ID ${c.id_number || "—"}, ${c.still_employed ? "is" : "was"} employed as ${c.job_title || "—"} since ${c.hire_date}, with a total monthly salary of SAR ${money(c.gross)}.` }),
          h("p", { text: "Issued at the employee's request without any liability on the company." }))),
      h("table", { style: { marginTop: "12px" } }, h("tbody", null,
        [["الراتب الأساسي / Basic", c.basic], ["بدل السكن / Housing", c.housing], ["بدل النقل / Transport", c.transport], ["بدلات أخرى / Other", c.other_allowance], ["الإجمالي / Total", c.gross]]
          .filter(([, v]) => v).map(([k, v]) => h("tr", null, h("td", { text: k }), h("td", { style: { textAlign: "left" }, text: money(v) }))))),
      h("p", { style: { marginTop: "20px" }, text: `التاريخ / Date: ${c.date}` }),
      h("div", { class: "sign" }, h("div", { text: "" }), h("div", { text: "صاحب العمل والختم / Authorized signature" })));
  }

  async function settlementSheet(e) {
    const m = await meta();
    const endIn = input("end_date", e.end_date || U.isoToday(), { type: "date" });
    const reason = select("reason", Object.entries(m.end_reasons).map(([k, v]) => [k, v.ar]), e.end_reason || "contract_end");
    const notice = input("notice_pay", "0", { type: "number", step: "0.01", min: 0 });
    const out = h("div");
    let last = null;
    async function calc() {
      const r = await api("GET", `/api/admin/employees/${e.id}/settlement?end_date=${endIn.value}&reason=${reason.value}&notice_pay=${notice.value || 0}`);
      last = r;
      const line = (k, v, strong) => h("div", { class: "summary-row", style: { marginTop: "6px" } }, h("span", { text: k }), strong ? h("b", { text: v }) : h("span", { class: "tnum", text: v }));
      clear(out).appendChild(h("div", null,
        line(r.cycle.already_paid ? "راتب الدورة: داخل مسير معتمد" : `راتب ${date(r.cycle.start)} – ${date(r.end_date)} (بعد الحسميات والسلف)`, r.cycle.already_paid ? "—" : fmtSar(r.salary_part)),
        line(`مكافأة نهاية الخدمة (${n(r.eos.years)} سنة)`, fmtSar(r.eos.award)),
        line(`رصيد الإجازة ${n(r.leave_balance)} يوم`, fmtSar(r.leave_compensation)),
        r.notice_pay ? line("تعويض مهلة الإشعار", fmtSar(r.notice_pay)) : null,
        line("الإجمالي", fmtSar(r.total), true),
        h("p", { class: "small muted", style: { marginTop: "10px" }, text: `${r.eos.rule}. تُصرف قبل ${date(r.pay_by)} (خلال ${r.pay_by_days} يوم، المادة 88).` }),
        r.salary && r.salary.warnings && r.salary.warnings.length ? h("ul", { class: "warn-list" }, r.salary.warnings.map((w) => h("li", { text: w }))) : null));
    }
    [endIn, reason, notice].forEach((x) => x.addEventListener("change", () => calc().catch((er) => toast(er.message, true))));
    await calc();
    modal(`مخالصة ${e.name_ar}`, h("div", null,
      h("div", { class: "grid" }, field("آخر يوم عمل", endIn), field("سبب الانتهاء", reason),
        field("تعويض مهلة الإشعار", notice, "لو أنهيت العقد بدون إشعار 30 أو 60 يوم (المادتين 75 و76)")), out,
      h("p", { class: "small muted", text: "تقدير حسب المواد 84 و85 و87 و88 و111. الحالات الخاصة (المادة 80، القوة القاهرة) راجعها مع مستشار قبل التوقيع." })), [
      { label: "طباعة المخالصة", kind: "primary", run: () => { U.printNode(settlementDoc(last)); return false; } },
      { label: "شهادة خدمة", run: () => { U.printNode(serviceCertDoc(e, last.end_date, { ar: last.company_ar, en: last.company_en })); return false; } },
      { label: "حفظ آخر يوم في ملفه", run: async () => {
        await api("PUT", `/api/admin/employees/${e.id}`, { end_date: last.end_date, end_reason: last.reason });
        toast("تم الحفظ. بعد آخر يوم تتحول حالته لمنتهية خدمته تلقائيًا"); route();
      } },
      { label: "إغلاق" }], { wide: true });
  }

  async function pageEmployee(id) {
    await shifts();
    const e = await api("GET", `/api/admin/employees/${id}`);
    const m = await meta();
    const lb = e.leave;
    const today = U.isoToday();
    const full = !isSup();

    const docsBody = h("tbody");
    for (const d of e.documents) {
      const left = d.expiry_date ? Math.round((U.parseD(d.expiry_date) - U.parseD(today)) / 864e5) : null;
      docsBody.appendChild(h("tr", { class: "click", onclick: () => documentForm(d) }, h("td", { text: m.doc_types[d.doc_type] || d.doc_type }), h("td", { class: "num", text: d.number || "—" }),
        h("td", null, date(d.expiry_date), " ", left === null ? null : chip({ x: [left < 0 ? "منتهية" : `${left} يوم`, left < 0 ? "bad" : left <= 30 ? "warn" : "ok"] }, "x")),
        h("td", null, d.file_name ? h("a", { href: `/api/admin/documents/${d.id}/file`, target: "_blank", rel: "noopener", text: "الملف", onclick: (ev) => ev.stopPropagation() }) : "—")));
    }
    if (!e.documents.length) docsBody.appendChild(h("tr", null, h("td", { colspan: 4, class: "muted", text: "ما فيه وثائق مسجلة" })));

    const advBody = h("tbody");
    for (const a of e.advances) {
      advBody.appendChild(h("tr", null, h("td", null, sar(a.approved_amount || a.amount)), h("td", null, sar(a.monthly_installment || 0)),
        h("td", null, a.balance === null || a.balance === undefined ? "—" : sar(a.balance)), h("td", null, chip(REQ_ST, a.status))));
    }
    if (!e.advances.length) advBody.appendChild(h("tr", null, h("td", { colspan: 4, class: "muted", text: "ما فيه سلف" })));

    const lvBody = h("tbody");
    for (const l of e.leaves) {
      lvBody.appendChild(h("tr", null, h("td", { text: leaveName(l.leave_type) }), h("td", { text: `${date(l.start_date)} – ${date(l.end_date)}` }),
        h("td", { class: "num", text: n(l.days) }), h("td", null, chip(REQ_ST, l.status))));
    }
    if (!e.leaves.length) lvBody.appendChild(h("tr", null, h("td", { colspan: 4, class: "muted", text: "ما فيه إجازات" })));

    const g = e.gross;
    const wa = waLink(e.phone, `السلام عليكم ${e.name_ar}، `);
    const hist = (e.salary_history || []).map((x) => h("div", { class: "alert-line" }, h("span", { text: `من ${date(x.effective_date)}` }),
      h("span", { class: "tnum", style: { marginInlineStart: "auto" }, text: fmtSar(x.basic + x.housing + x.transport + x.other_allowance) })));
    return h("div", null,
      h("div", { class: "profile-head" },
        h("div", null, h("a", { href: "#/employees", class: "back" }, icon("chev", "ico back"), "الموظفين"),
          h("div", { class: "who" }, h("div", { class: "avatar", text: e.name_ar.slice(0, 1) }),
            h("div", null, h("h1", { text: e.name_ar }), h("p", { text: `${e.job_title || "—"}، رقم الموظف ${e.emp_no}، رقم البصمة ${e.device_pin || "غير محدد"}` }),
              e.health_expired ? h("span", { class: "chip bad", text: "الشهادة الصحية منتهية" }) : null))),
        h("div", { class: "btn-row" },
          full ? h("button", { class: "btn primary", text: "تعديل البيانات", onclick: () => employeeForm(e) }) : null,
          h("a", { class: "btn", href: `#/attendance?employee=${e.id}`, text: "سجل الحضور" }),
          wa ? h("a", { class: "btn", href: wa, target: "_blank", rel: "noopener", text: "واتساب" }) : null,
          h("button", { class: "btn", text: "رمز دخول جديد", onclick: async () => {
            if (!await U.confirmBox("رمز دخول جديد", "الرمز القديم بيتوقف والموظف بيطلع من موقع الموظفين.", "إصدار رمز جديد")) return;
            const r = await api("POST", `/api/admin/employees/${e.id}/reset-pin`);
            showPin(e.name_ar, e.emp_no, r.pin, e.phone);
          } }),
          full ? h("button", { class: "btn", text: "تعريف بالراتب", onclick: async () => {
            U.printNode(salaryCertDoc(await api("GET", `/api/admin/employees/${e.id}/certificate`)));
          } }) : null,
          full ? h("button", { class: "btn", text: "إنهاء الخدمة والمخالصة", onclick: () => settlementSheet(e) }) : null)),
      h("div", { class: "split" },
        h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "البيانات" })),
          h("dl", { class: "kv" },
            h("dt", { text: "المباشرة" }), h("dd", { text: `${date(e.hire_date)} (${n(lb.service_years)} سنة)` }),
            h("dt", { text: "العقد" }), h("dd", { text: `${e.contract_type === "fixed" ? "محدد المدة" : "غير محدد المدة"}${e.contract_end ? " حتى " + date(e.contract_end) : ""}` }),
            e.end_date ? h("dt", { text: "آخر يوم عمل" }) : null, e.end_date ? h("dd", { text: date(e.end_date) }) : null,
            h("dt", { text: "الجنسية" }), h("dd", { text: e.nationality || (e.is_saudi ? "سعودي" : "—") }),
            full ? h("dt", { text: "الهوية/الإقامة" }) : null, full ? h("dd", { class: "num", text: e.id_number || "—" }) : null,
            h("dt", { text: "الجوال" }), h("dd", { class: "num", text: e.phone || "—" }),
            h("dt", { text: "الجدول" }), h("dd", { text: weekSummary(e) }),
            h("dt", { text: "موقع الموظفين" }), h("dd", { text: (e.has_pin ? (e.must_change_pin ? "ما دخل لسه (رمز مؤقت)" : "مفعل") : "بدون رمز") + (e.lang === "en" ? "، English" : "") }))),
        full ? h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "الراتب" })),
          h("dl", { class: "kv" },
            h("dt", { text: "الأساسي" }), h("dd", null, sar(e.basic)), h("dt", { text: "السكن" }), h("dd", null, sar(e.housing)),
            h("dt", { text: "النقل" }), h("dd", null, sar(e.transport)), h("dt", { text: "أخرى" }), h("dd", null, sar(e.other_allowance)),
            h("dt", { text: "الإجمالي" }), h("dd", null, h("b", null, sar(g)), " ر.س"),
            h("dt", { text: "أجر اليوم" }), h("dd", null, sar(g / 30), " (÷ 30)"),
            h("dt", { text: "التأمينات" }), h("dd", { text: { legacy: "النظام السابق", new: "النظام الجديد", none: "غير مشترك" }[e.gosi_system] }),
            h("dt", { text: "الآيبان" }), h("dd", { class: "num", text: e.iban || "—" })),
          hist.length > 1 ? h("details", { style: { marginTop: "10px" } }, h("summary", { class: "small", text: "تاريخ الراتب" }), hist) : null) : null),
      h("div", { class: "split", style: { marginTop: "1rem" } },
        h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "رصيد الإجازة السنوية" }),
          full ? h("button", { class: "btn sm", text: "تعديل الرصيد", onclick: () => leaveAdjust(e) }) : null),
          h("div", { class: "balance-big", text: n(lb.balance) }), h("div", { class: "muted small", text: "يوم متاح" }),
          h("dl", { class: "kv", style: { marginTop: ".8rem" } },
            h("dt", { text: "الاستحقاق السنوي" }), h("dd", { text: `${lb.entitlement} يوم (المادة 109)` }),
            h("dt", { text: "المستحق حتى اليوم" }), h("dd", { class: "num", text: n(lb.accrued) }),
            h("dt", { text: "المأخوذ" }), h("dd", { class: "num", text: n(lb.taken) }),
            lb.upcoming ? h("dt", { text: "إجازات معتمدة قادمة" }) : null, lb.upcoming ? h("dd", { class: "num", text: n(lb.upcoming) }) : null,
            h("dt", { text: "تعديلات يدوية" }), h("dd", { class: "num", text: n(lb.adjustments) }),
            h("dt", { text: "طلبات معلقة" }), h("dd", { class: "num", text: n(lb.pending) }))),
        full ? h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "الوثائق" }),
          h("button", { class: "btn sm", text: "إضافة وثيقة", onclick: () => documentForm({ employee_id: e.id }) })),
          h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["النوع", "الرقم", "الانتهاء", "الملف"].map((t) => h("th", { text: t })))), docsBody))) : null),
      full ? h("div", { class: "split", style: { marginTop: "1rem" } },
        h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "الإجازات" })),
          h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["النوع", "الفترة", "الأيام", "الحالة"].map((t) => h("th", { text: t })))), lvBody))),
        h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "السلف" })),
          h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["المبلغ", "القسط", "المتبقي", "الحالة"].map((t) => h("th", { text: t })))), advBody)))) : null);
  }

  function leaveAdjust(e) {
    const f = h("div", { class: "grid two" },
      field("عدد الأيام", input("days", "", { type: "number", step: "0.5" }), "موجب للإضافة، سالب للخصم"),
      field("السبب", input("note", "", { required: true })));
    modal(`تعديل رصيد ${e.name_ar}`, f, [{ label: "حفظ", kind: "primary", run: async () => {
      const d = formData(f);
      await api("POST", "/api/admin/leave-adjustments", { employee_id: e.id, days: d.days, note: d.note });
      toast("تم تعديل الرصيد"); route();
    } }, { label: "إلغاء" }]);
  }

  // ----------------------------------------------------------- schedule
  let weekStart = null;
  async function pageSchedule() {
    if (!weekStart) {
      const today0 = S.me.today || U.isoToday();
      weekStart = U.addDays(today0, -U.parseD(today0).getDay()); // back to Sunday
    }
    const [r, shData] = await Promise.all([api("GET", `/api/admin/roster?start=${weekStart}&days=7`), api("GET", "/api/admin/shifts")]);
    S.shifts = shData.shifts;
    const colors = Object.fromEntries(shData.shifts.map((s) => [s.id, s.color]));
    const names = Object.fromEntries(shData.shifts.map((s) => [s.id, s.name]));
    const days = r.rows.length ? r.rows[0].cells.map((c) => c.date) : Array.from({ length: 7 }, (_, i) => U.addDays(weekStart, i));
    const today = S.me.today || U.isoToday();
    const thead = h("thead", null, h("tr", null, h("th", { text: "الموظف" }),
      days.map((d) => h("th", { class: d === today ? "today" : "", text: dayShort(d) })), h("th", { text: "الساعات" })));
    const tbody = h("tbody");
    for (const row of r.rows) {
      const tr = h("tr", null, h("td", null, h("a", { href: `#/employees/${row.employee_id}`, text: row.name })));
      for (const c of row.cells) {
        let cls = "cell", content, color = null;
        if (c.leave) { cls += " leave"; content = [h("span", { class: "sh", text: "إجازة" }), leaveName(c.leave)]; }
        else if (c.shift_id) {
          color = colors[c.shift_id];
          content = [h("span", { class: "sh", text: names[c.shift_id] }), h("span", { class: "num", text: `${c.start}–${c.end}` })];
        } else { cls += " off"; content = [h("span", { class: "sh", text: "راحة" })]; }
        if (c.holiday) { cls += " holiday"; content.push(h("div", { class: "small", text: c.holiday })); }
        if (c.source === "roster") cls += " roster-set";
        if (c.cover) content.unshift(h("span", { class: "tag", text: "تغطية" }));
        tr.appendChild(h("td", null, h("button", { class: cls, type: "button", style: color ? { "--c": color } : null, title: c.source === "roster" ? "معدّل لهذا اليوم" : "حسب الجدول الافتراضي",
          onclick: () => editCell(row, c, shData.shifts) }, content)));
      }
      tr.appendChild(h("td", { class: "num", text: n(row.hours) + (row.hours > 48 ? " ⚠" : "") }));
      tbody.appendChild(tr);
    }
    if (!r.rows.length) tbody.appendChild(h("tr", null, h("td", { colspan: 9, class: "empty", text: "ما فيه موظفين" })));

    const shiftsBody = h("tbody");
    for (const s of shData.shifts) {
      const ov = Object.entries(s.day_overrides || {}).map(([d, o]) => h("div", null, `${d === "ramadan" ? "رمضان" : WD[d]}: `, h("span", { class: "num", text: `${o.start_time || s.start_time}–${o.end_time || s.end_time}` })));
      shiftsBody.appendChild(h("tr", { class: isSup() ? null : "click", onclick: () => { if (!isSup()) shiftForm(s); } },
        h("td", null, h("span", { class: "dot", style: { color: s.color, marginInlineEnd: ".4rem" } }), h("b", { text: s.name }), s.active ? null : h("span", { class: "chip", text: "موقوف" })),
        h("td", { class: "num", text: `${s.start_time} – ${s.end_time}` }), h("td", { class: "small" }, ov.length ? ov : "—"),
        h("td", { class: "num", text: `${n(s.net_hours)} س` }), h("td", { class: "num", text: s.break_minutes ? `${s.break_minutes} د` : "—" })));
    }
    const holBody = h("tbody");
    for (const hd of shData.holidays.filter((x) => x.date >= U.addDays(today, -60))) {
      holBody.appendChild(h("tr", null, h("td", { text: date(hd.date, { weekday: "short", day: "numeric", month: "short", year: "numeric" }) }), h("td", { text: hd.name }),
        h("td", { class: "end" }, isSup() ? null : h("button", { class: "btn sm ghost", text: "حذف", onclick: async () => {
          await api("DELETE", `/api/admin/holidays/${hd.id}`); route();
        } }))));
    }
    if (!holBody.children.length) holBody.appendChild(h("tr", null, h("td", { colspan: 3, class: "muted", text: "ما فيه إجازات رسمية قادمة مسجلة" })));

    return h("div", null,
      head("الجدول والشفتات", `أسبوع ${date(days[0])} – ${date(days[6])}`,
        h("button", { class: "btn", "aria-label": "الأسبوع السابق", text: "السابق", onclick: () => { weekStart = U.addDays(weekStart, -7); route(); } }),
        h("button", { class: "btn", text: "هذا الأسبوع", onclick: () => { weekStart = null; route(); } }),
        h("button", { class: "btn", "aria-label": "الأسبوع القادم", text: "القادم", onclick: () => { weekStart = U.addDays(weekStart, 7); route(); } }),
        h("button", { class: "btn primary", text: "جدولة لفترة", onclick: () => bulkSchedule(shData.shifts, days[0]) })),
      h("div", { class: "table-wrap" }, h("table", { class: "roster" }, thead, tbody)),
      h("p", { class: "small muted", text: "اضغط على أي خانة لتغيير شفت يوم معين. الخانة المحاطة بإطار تعديل على الجدول الافتراضي، و\"تغطية\" تعني ساعاتها كلها أوفر تايم." }),
      h("div", { class: "split", style: { marginTop: "1rem" } },
        h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "الشفتات" }),
          isSup() ? null : h("button", { class: "btn sm", text: "إضافة شفت", onclick: () => shiftForm() })),
          h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["الشفت", "الوقت", "أيام مختلفة", "العمل الفعلي", "الاستراحة"].map((t) => h("th", { text: t })))), shiftsBody))),
        h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "الإجازات الرسمية" }),
          isSup() ? null : h("button", { class: "btn sm", text: "إضافة إجازة رسمية", onclick: holidayForm })),
          h("p", { class: "small muted", text: "عيد الفطر 4 أيام، عيد الأضحى 4 أيام، اليوم الوطني، يوم التأسيس (المادة 112). من يداوم فيها تنحسب ساعاته أوفر تايم." }),
          h("div", { class: "table-wrap" }, h("table", null, holBody)))));
  }

  function editCell(row, c, shiftList) {
    const opts = [["", "راحة"], ...shiftList.filter((s) => s.active).map((s) => [s.id, `${s.name} (${s.start_time}–${s.end_time})`])];
    const sel = select("shift_id", opts, c.shift_id || "");
    const note = input("note", "");
    const repeat = select("repeat", [["1", "هذا اليوم فقط"], ["7", "نفس اليوم لمدة 4 أسابيع"]], "1");
    const cover = h("input", { type: "checkbox", name: "is_cover", checked: !!c.cover });
    const coverRow = h("label", { class: "check span-all" }, cover, "تغطية بدل زميل في يوم راحته (ساعاته كلها أوفر تايم، المادة 107)");
    const sync = () => coverRow.classList.toggle("hidden", !sel.value);
    sel.addEventListener("change", sync); sync();
    modal(`${row.name}، ${dayShort(c.date)}`, h("div", { class: "grid two" }, field("الشفت", sel), field("التكرار", repeat), field("ملاحظة", note), coverRow), [
      { label: "حفظ", kind: "primary", run: async () => {
        const dates = repeat.value === "7" ? [0, 7, 14, 21].map((k) => U.addDays(c.date, k)) : [c.date];
        await api("POST", "/api/admin/roster", { employee_id: row.employee_id, dates, shift_id: sel.value || null, note: note.value, is_cover: cover.checked });
        toast("تم تحديث الجدول"); route();
      } },
      c.source === "roster" ? { label: "رجّعه للجدول الافتراضي", run: async () => {
        await api("POST", "/api/admin/roster", { employee_id: row.employee_id, date: c.date, mode: "default" }); route();
      } } : null,
      { label: "إلغاء" },
    ].filter(Boolean));
  }

  // one shift (or rest) for several people over a date range, e.g. the Ramadan or Eid weeks
  function bulkSchedule(shiftList, from) {
    const opts = [["", "راحة"], ...shiftList.filter((s) => s.active).map((s) => [s.id, `${s.name} (${s.start_time}–${s.end_time})`]), ["__default", "رجوع للجدول الافتراضي"]];
    const people = h("div", { class: "grid", style: { gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))" } },
      (S.emps || []).filter((e) => e.status === "active").map((e) => h("label", { class: "check" }, h("input", { type: "checkbox", name: "e_" + e.id }), e.name_ar)));
    const days = h("div", { class: "btn-row" }, WEEK_ORDER.map((d) => h("label", { class: "check" }, h("input", { type: "checkbox", name: "d_" + d, checked: true }), WD[d])));
    const f = h("div", null,
      h("div", { class: "grid" }, field("من", input("from", from, { type: "date" })), field("إلى", input("to", U.addDays(from, 6), { type: "date" })),
        field("الشفت", select("shift_id", opts, ""))),
      h("h3", { style: { margin: "14px 0 6px" }, text: "الأيام" }), days,
      h("h3", { style: { margin: "14px 0 6px" }, text: "الموظفين" }), people);
    modal("جدولة لفترة", f, [{ label: "تطبيق", kind: "primary", run: async () => {
      const d = formData(f);
      const ids = Object.keys(d).filter((k) => k.startsWith("e_") && d[k]).map((k) => Number(k.slice(2)));
      if (!ids.length) throw new Error("اختر موظف واحد على الأقل");
      const wd = new Set(WEEK_ORDER.filter((x) => d["d_" + x]));
      const dates = [];
      for (let x = d.from; x <= d.to && dates.length < 93; x = U.addDays(x, 1)) {
        const js = U.parseD(x).getDay();            // 0 = Sunday
        if (wd.has((js + 6) % 7)) dates.push(x);    // backend weekday: 0 = Monday
      }
      if (!dates.length) throw new Error("ما فيه أيام في الفترة المختارة");
      for (const id of ids) {
        await api("POST", "/api/admin/roster", d.shift_id === "__default" ? { employee_id: id, dates, mode: "default" } : { employee_id: id, dates, shift_id: d.shift_id || null });
      }
      toast(`تم تحديث ${dates.length} يوم لـ ${ids.length} موظف`); route();
    } }, { label: "إلغاء" }], { wide: true });
  }

  function shiftForm(s) {
    s = s || { start_time: "08:00", end_time: "16:00", break_minutes: 0, color: "#6B5B4B", day_overrides: {}, active: 1 };
    const ovRows = WEEK_ORDER.map((d) => {
      const o = (s.day_overrides || {})[String(d)] || {};
      return h("tr", null, h("td", { text: WD[d] }), h("td", null, input("ovs_" + d, o.start_time || "", { type: "time" })),
        h("td", null, input("ove_" + d, o.end_time || "", { type: "time" })));
    });
    const f = h("div", null, h("div", { class: "grid" },
      field("اسم الشفت", input("name", s.name, { required: true })), field("الاسم بالإنجليزي", input("name_en", s.name_en, { dir: "ltr" })),
      field("البداية", input("start_time", s.start_time, { type: "time" })), field("النهاية", input("end_time", s.end_time, { type: "time" }), "لو النهاية بعد منتصف الليل اكتبها عادي، مثل 01:00"),
      field("الاستراحة (دقيقة)", input("break_minutes", s.break_minutes, { type: "number", min: 0 }), "ما تُحسب من ساعات العمل"),
      field("اللون", input("color", s.color, { type: "color" })),
      field("بداية رمضان", input("ram_start", ((s.day_overrides || {}).ramadan || {}).start_time || "", { type: "time" }), "اتركها فاضية لو نفس الوقت"),
      field("نهاية رمضان", input("ram_end", ((s.day_overrides || {}).ramadan || {}).end_time || "", { type: "time" }), "مثال: 21:00 إلى 03:00 بعد التراويح"),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "active", checked: !!s.active }), "الشفت مفعل")),
      h("h3", { style: { margin: "1rem 0 .4rem" }, text: "أيام لها وقت مختلف" }),
      h("p", { class: "small muted", text: "اتركها فاضية لو نفس الوقت. مثال: الليلي ينتهي الساعة 2 الخميس والجمعة." }),
      h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["اليوم", "البداية", "النهاية"].map((t) => h("th", { text: t })))), h("tbody", null, ovRows))));
    modal(s.id ? `تعديل شفت ${s.name}` : "إضافة شفت", f, [{ label: "حفظ", kind: "primary", run: async () => {
      const d = formData(f);
      const ov = {};
      WEEK_ORDER.forEach((day) => {
        const o = {};
        if (d["ovs_" + day]) o.start_time = d["ovs_" + day];
        if (d["ove_" + day]) o.end_time = d["ove_" + day];
        if (Object.keys(o).length) ov[String(day)] = o;
        delete d["ovs_" + day]; delete d["ove_" + day];
      });
      d.day_overrides = ov;
      if (d.ram_start && d.ram_end) d.ramadan = { start_time: d.ram_start, end_time: d.ram_end };
      delete d.ram_start; delete d.ram_end;
      await api(s.id ? "PUT" : "POST", s.id ? `/api/admin/shifts/${s.id}` : "/api/admin/shifts", d);
      toast("تم حفظ الشفت"); S.shifts = null; route();
    } }, { label: "إلغاء" }], { wide: true });
  }

  function holidayForm() {
    const f = h("div", { class: "grid" }, field("من", input("date", "", { type: "date" })), field("إلى", input("end_date", "", { type: "date" })),
      field("الاسم", input("name", "", { placeholder: "عيد الفطر" })));
    modal("إضافة إجازة رسمية", f, [{ label: "حفظ", kind: "primary", run: async () => {
      await api("POST", "/api/admin/holidays", formData(f)); toast("تمت الإضافة"); route();
    } }, { label: "إلغاء" }]);
  }

  // --------------------------------------------------------- attendance
  async function pageAttendance() {
    const params = new URLSearchParams(location.hash.split("?")[1] || "");
    let mode = params.get("employee") ? "employee" : "day";
    const wrap = h("div");
    const dayInput = input("day", params.get("date") || S.me.today || U.isoToday(), { type: "date" });
    const empSel = select("emp", empOptions(), params.get("employee") || (S.emps[0] && S.emps[0].id));
    const from = input("from", U.addDays(S.me.today || U.isoToday(), -13), { type: "date" });
    const to = input("to", S.me.today || U.isoToday(), { type: "date" });
    const out = h("div");
    const seg = h("div", { class: "seg" });
    const controls = h("div", { class: "btn-row", style: { margin: ".2rem 0 1rem" } });
    function drawControls() {
      clear(controls);
      if (mode === "day") controls.append(field("اليوم", dayInput));
      else controls.append(field("الموظف", empSel), field("من", from), field("إلى", to));
      controls.append(h("button", { class: "btn primary", style: { alignSelf: "end" }, text: "عرض", onclick: load }));
    }
    for (const [k, label] of [["day", "حسب اليوم"], ["employee", "حسب الموظف"]]) {
      seg.appendChild(h("button", { "aria-pressed": String(mode === k), text: label, onclick: (ev) => {
        mode = k; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        ev.currentTarget.setAttribute("aria-pressed", "true"); drawControls(); load();
      } }));
    }
    async function load() {
      clear(out).appendChild(h("div", { class: "loading", text: "جاري الحساب…" }));
      let url;
      if (mode === "day") url = `/api/admin/attendance?start=${dayInput.value}&end=${dayInput.value}`;
      else url = `/api/admin/attendance?start=${from.value}&end=${to.value}&employee_id=${empSel.value}`;
      const d = await api("GET", url);
      clear(out);
      if (mode === "day") {
        const tb = h("tbody");
        for (const e of d.employees) {
          const r = e.days[0];
          tb.appendChild(attRow(e, r, true));
        }
        out.appendChild(h("div", { class: "table-wrap" }, h("table", null, attHead(true), tb)));
      } else {
        const e = d.employees[0];
        const sm = e.summary;
        out.append(h("div", { class: "ledger" },
          h("div", null, h("b", { text: sm.present }), h("span", { text: "أيام حضور" })),
          h("div", { class: sm.absent ? "bad" : "" }, h("b", { text: sm.absent }), h("span", { text: "غياب" })),
          h("div", { class: sm.late ? "warn" : "" }, h("b", { text: hm(sm.late) }), h("span", { text: `تأخير في ${sm.late_days} يوم` })),
          h("div", null, h("b", { text: hm(sm.early) }), h("span", { text: "خروج مبكر" })),
          h("div", null, h("b", { text: hm(sm.ot + (sm.excess || 0)) }), h("span", { text: "أوفر تايم" })),
          h("div", { class: sm.missing_punch ? "warn" : "" }, h("b", { text: sm.missing_punch }), h("span", { text: "بصمة ناقصة" }))));
        const tb = h("tbody");
        for (const r of e.days.slice().reverse()) tb.appendChild(attRow(e, r, false));
        out.appendChild(h("div", { class: "table-wrap" }, h("table", null, attHead(false), tb)));
      }
    }
    drawControls();
    await load();
    wrap.append(head("الحضور والانصراف", "من جهاز البصمة مباشرة. اضغط على أي يوم لإضافة بصمة أو تسجيل عذر.",
      h("a", { class: "btn", href: "#/device", text: "استيراد ملف بصمات" })), seg, controls, out);
    return wrap;
  }
  function attHead(byDay) {
    return h("thead", null, h("tr", null, [byDay ? "الموظف" : "اليوم", "الشفت", "دخول", "خروج", "العمل", "تأخير", "خروج مبكر", "أوفر تايم", "الحالة"].map((t) => h("th", { text: t }))));
  }
  function attRow(e, r, byDay) {
    return h("tr", { class: "click", onclick: () => dayDetail(e, r) },
      h("td", null, byDay ? h("b", { text: e.name }) : h("span", { text: dayShort(r.date) })),
      h("td", { class: "small", text: r.shift_name ? `${r.shift_name} ${time(r.start)}–${time(r.end)}` : "—" }),
      h("td", { class: "tnum", text: r.in ? time(r.in) : "—" }), h("td", { class: "tnum", text: r.out ? time(r.out) : "—" }),
      h("td", { class: "tnum", text: r.worked ? hm(r.worked) : "—" }),
      h("td", { class: "tnum", style: { color: r.late ? "var(--orange)" : "" }, text: r.late ? hm(r.late) : "—" }),
      h("td", { class: "tnum", text: r.early ? hm(r.early) : "—" }),
      h("td", { class: "tnum" }, h("span", { style: { color: r.ot + (r.excess || 0) ? "var(--blue-text)" : "" }, text: r.ot + (r.excess || 0) ? hm(r.ot + (r.excess || 0)) : "—" }),
        r.flags.includes("ot_edited") ? h("div", { class: "edited-tag", text: "معدّل" }) : null),
      h("td", null, dayStatus(r), r.note ? h("div", { class: "small muted", text: r.note }) : null));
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

  function dayDetail(e, r) {
    let dlg;
    const done = (msg, res) => { toast(msg); retroNote(res); dlg.close(); route(); };
    const list = h("div");
    if (!r.punches.length) list.appendChild(h("p", { class: "muted", text: "ما فيه بصمات في هذا اليوم." }));
    r.punches.forEach((p, i) => {
      list.appendChild(h("div", { class: "alert-line" }, h("span", { class: "tnum", style: { minWidth: "90px" }, text: time(p) }),
        h("span", { class: "small muted", text: date(p.slice(0, 10)) }),
        (r.sources || [])[i] === "mobile" ? h("span", { class: "chip info", text: "من الجوال" }) : null,
        h("button", { class: "btn sm ghost danger", style: { marginInlineStart: "auto" }, text: "حذف", onclick: async () => {
          const note = await U.promptBox("حذف البصمة", "سبب الحذف", "", true);
          if (!note) return;
          done("تم حذف البصمة", await api("POST", "/api/admin/punches/delete", { employee_id: e.employee_id, ts: p, note }));
        } })));
    });
    const ts = input("ts", `${r.date}T${(r.start || r.date + " 08:30").slice(11, 16) || "08:30"}`, { type: "datetime-local" });
    const note = input("note", "", { placeholder: "مثال: نسي يبصم، أكده المشرف" });
    const exNote = input("exnote", r.note || "", { placeholder: "مثال: موعد مستشفى بعذر" });
    const quick = h("div", { class: "btn-row", style: { marginTop: ".4rem" } });
    const addAt = (label, at, why) => quick.appendChild(h("button", { class: "btn sm primary", text: label, onclick: async () => {
      done("تمت إضافة البصمة", await api("POST", "/api/admin/punches", { employee_id: e.employee_id, ts: at, note: note.value.trim() || why }));
    } }));
    if (r.start && !r.in) addAt(`دخل ${time(r.start)} (بداية الشفت)`, r.start, "نسي يبصم دخول، أُضيف على بداية الشفت");
    if (r.end && r.in && !r.out) addAt(`خرج ${time(r.end)} (نهاية الشفت)`, r.end, "نسي يبصم خروج، أُضيف على نهاية الشفت");
    const excused = r.flags.includes("excused") || r.status === "excused";
    const body = h("div", null,
      h("p", null, dayStatus(r), " ", r.shift_name ? `${r.shift_name} ${time(r.start)} – ${time(r.end)}` : "بدون شفت"),
      h("h3", { style: { margin: ".8rem 0 .3rem" }, text: "البصمات" }), list,
      h("h3", { style: { margin: "1rem 0 .3rem" }, text: "إضافة بصمة يدوية" }), quick.children.length ? quick : null,
      h("div", { class: "grid two", style: { marginTop: ".5rem" } }, field("وقت آخر", ts), field("السبب", note)),
      h("button", { class: "btn", style: { marginTop: ".6rem" }, text: "إضافة البصمة", onclick: async () => {
        if (!note.value.trim()) return toast("اكتب سبب إضافة البصمة", true);
        done("تمت إضافة البصمة", await api("POST", "/api/admin/punches", { employee_id: e.employee_id, ts: ts.value.replace("T", " "), note: note.value }));
      } }),
      h("h3", { style: { margin: "1.2rem 0 .3rem" }, text: "عذر مقبول" }),
      h("p", { class: "small muted", text: "يلغي خصم الغياب أو التأخير لهذا اليوم." }),
      h("div", { class: "btn-row" }, exNote,
        h("button", { class: "btn", text: excused ? "تحديث العذر" : "تسجيل عذر", onclick: async () => {
          if (!exNote.value.trim()) return toast("اكتب العذر", true);
          done("تم تسجيل العذر", await api("POST", "/api/admin/attendance/override", { employee_id: e.employee_id, date: r.date, status: "excused", note: exNote.value }));
        } }),
        r.status === "absent" && !r.flags.includes("confirmed") ? h("button", { class: "btn", text: "تأكيد الغياب", onclick: async () => {
          done("تم تأكيد الغياب", await api("POST", "/api/admin/attendance/override", { employee_id: e.employee_id, date: r.date, status: "confirmed", note: "غياب مؤكد" }));
        } }) : null,
        excused || r.flags.includes("confirmed") ? h("button", { class: "btn ghost", text: "إلغاء", onclick: async () => {
          done("تم الإلغاء", await api("POST", "/api/admin/attendance/override", { employee_id: e.employee_id, date: r.date, status: "clear" }));
        } }) : null));
    if (!isSup() && !["not_employed", "upcoming"].includes(r.status)) {
      const otNow = r.ot + (r.excess || 0), otEdited = r.flags.includes("ot_edited");
      const ot = hmInput(otNow, "أوفر تايم اليوم"), otNote = input("otnote", r.ot_note || "", { placeholder: "السبب (اختياري)" });
      const save = async (minutes) => {
        const res = await api("PUT", "/api/admin/attendance/overtime", { employee_id: e.employee_id, date: r.date, minutes, note: otNote.value });
        done(res.total_fixed ? "انحفظ، بس مجموع الأوفر تايم مثبّت يدويًا في المسير وهو اللي ينحسب" : "انحفظ الأوفر تايم", res);
      };
      body.append(h("h3", { style: { margin: "1.2rem 0 .3rem" }, text: "أوفر تايم هذا اليوم" }),
        h("p", { class: "small muted", text: `حساب النظام ${hm(r.ot_system)}. تقدر تزيده أو تنقصه أو تخليه صفر.` }),
        h("div", { class: "btn-row" }, ot.el, otNote, h("button", { class: "btn", text: "حفظ", onclick: () => save(ot.get()) }),
          otEdited ? h("button", { class: "btn ghost", text: "رجّع حساب النظام", onclick: () => save(null) }) : null));
    }
    dlg = modal(`${e.name}، ${dayShort(r.date)}`, body, [{ label: "إغلاق" }]).dlg;
  }

  // ----------------------------------------------------------- requests
  const CORR_KIND = { missing_in: "نسي بصمة الدخول", missing_out: "نسي بصمة الخروج", excuse: "عذر غياب أو تأخير" };
  function plural(k, one, two, few, many) {
    if (k === 1) return one;
    if (k === 2) return two;
    if (k >= 3 && k <= 10) return `${k} ${few}`;
    return `${k} ${many}`;
  }

  async function pageRequests() {
    const params = new URLSearchParams(location.hash.split("?")[1] || "");
    let tab = params.get("tab") || "leaves";
    if (isSup() && tab === "advances") tab = "leaves";
    let status = "pending";
    const out = h("div");
    const seg = h("div", { class: "seg" });
    const stSeg = h("div", { class: "seg" });
    const mk = (box, items, get, set) => {
      for (const [k, label] of items) {
        box.appendChild(h("button", { "aria-pressed": String(get() === k), text: label, onclick: (ev) => {
          set(k); box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
          ev.currentTarget.setAttribute("aria-pressed", "true"); load();
        } }));
      }
    };
    mk(seg, [["leaves", "الإجازات"], ["corrections", "تصحيح البصمة"], isSup() ? null : ["advances", "السلف"], ["swaps", "تبديل الشفتات"]].filter(Boolean),
      () => tab, (v) => { tab = v; });
    mk(stSeg, [["pending", "بانتظار القرار"], ["all", "الكل"]], () => status, (v) => { status = v; });
    const who = (r) => (r.decided_by_name && !r.status.startsWith("pending") ? h("div", { class: "small muted", text: `${r.decided_by_name}${r.decided_at ? `، ${date(r.decided_at.slice(0, 10), { day: "numeric", month: "short" })}` : ""}` }) : null);
    const table = (heads, tb) => cardify(h("table", null, h("thead", null, h("tr", null, heads.map((t) => h("th", { text: t })))), tb));
    async function load() {
      clear(out).appendChild(h("div", { class: "loading", text: "جاري التحميل…" }));
      if (tab === "leaves") {
        const d = await api("GET", `/api/admin/leaves?status=${status}`);
        const tb = h("tbody");
        for (const l of d.leaves) {
          tb.appendChild(h("tr", null, h("td", null, h("b", { text: l.name_ar }), h("div", { class: "small muted num", text: l.emp_no })),
            h("td", { text: l.type_ar }), h("td", { text: `${date(l.start_date)} – ${date(l.end_date)}` }), h("td", { class: "num", text: n(l.days) }),
            h("td", { class: "small", text: l.reason || "—" }),
            h("td", { class: "num", text: l.balance !== undefined ? n(l.balance) : "—" }),
            h("td", null, l.attachment && !isSup() ? h("a", { href: `/api/admin/leaves/${l.id}/file`, target: "_blank", rel: "noopener", text: "المرفق" }) : l.attachment ? "مرفق" : "—"),
            h("td", null, chip(REQ_ST, l.status), who(l), l.admin_note ? h("div", { class: "small muted", text: l.admin_note }) : null),
            h("td", null, decideButtons(l, d.types))));
        }
        if (!d.leaves.length) tb.appendChild(h("tr", null, h("td", { colspan: 9, class: "empty", text: "ما فيه طلبات" })));
        clear(out).append(h("div", { class: "table-wrap" }, table(["الموظف", "النوع", "الفترة", "الأيام", "السبب", "الرصيد", "مرفق", "الحالة", ""], tb)));
      } else if (tab === "corrections") {
        const d = await api("GET", `/api/admin/attendance-requests?status=${status}`);
        const tb = h("tbody");
        for (const r of d.requests) {
          tb.appendChild(h("tr", null, h("td", null, h("b", { text: r.name_ar }), h("div", { class: "small muted num", text: r.emp_no })),
            h("td", { text: dayShort(r.date) }),
            h("td", null, CORR_KIND[r.kind] || r.kind, r.time ? h("div", { class: "tnum small", text: r.time }) : null),
            h("td", { class: "small", text: r.note || "—" }),
            h("td", null, r.attachment && !isSup() ? h("a", { href: `/api/admin/attendance-requests/${r.id}/file`, target: "_blank", rel: "noopener", text: "المرفق" }) : "—"),
            h("td", null, chip(REQ_ST, r.status), who(r), r.admin_note ? h("div", { class: "small muted", text: r.admin_note }) : null),
            h("td", null, r.status === "pending" ? h("div", { class: "btn-row" },
              h("button", { class: "btn sm primary", text: "قبول", onclick: () => approveCorrection(r) }),
              h("button", { class: "btn sm danger", text: "رفض", onclick: () => decide(`/api/admin/attendance-requests/${r.id}/decide`, "rejected", true) })) : null)));
        }
        if (!d.requests.length) tb.appendChild(h("tr", null, h("td", { colspan: 7, class: "empty", text: "ما فيه طلبات تصحيح" })));
        clear(out).append(h("div", { class: "table-wrap" }, table(["الموظف", "اليوم", "الطلب", "السبب", "مرفق", "الحالة", ""], tb)),
          h("p", { class: "small muted", text: "القبول يضيف البصمة الناقصة، أو يسجل العذر على اليوم. لو اليوم داخل مسير معتمد ينضاف الفرق للمسير القادم." }));
      } else if (tab === "advances") {
        const d = await api("GET", `/api/admin/advances?status=${status}`);
        const tb = h("tbody");
        for (const a of d.advances) {
          tb.appendChild(h("tr", null, h("td", null, h("b", { text: a.name_ar }),
              a.outstanding ? h("div", { class: "small", style: { color: "var(--orange-text)" }, text: `عليه حاليًا ${money(a.outstanding)} ر.س` }) : null),
            h("td", null, sar(a.amount)), h("td", { class: "num", text: a.months }),
            h("td", null, a.monthly_installment ? sar(a.monthly_installment) : sar(a.amount / Math.max(a.months, 1))),
            h("td", { text: a.employee_consent ? "موافقة خطية" : "بدون موافقة (حد 10%)" }),
            h("td", { class: "small", text: a.reason || "—" }),
            h("td", null, chip(REQ_ST, a.status), who(a), a.balance !== null && a.balance !== undefined ? h("div", { class: "small muted" }, "المتبقي ", money(a.balance)) : null),
            h("td", null, a.status === "pending" ? h("div", { class: "btn-row" },
              h("button", { class: "btn sm primary", text: "قبول", onclick: () => approveAdvance(a, d.next_cycle_end) }),
              h("button", { class: "btn sm danger", text: "رفض", onclick: () => decide(`/api/admin/advances/${a.id}/decide`, "rejected", true) })) : null)));
        }
        if (!d.advances.length) tb.appendChild(h("tr", null, h("td", { colspan: 8, class: "empty", text: "ما فيه طلبات" })));
        clear(out).append(h("div", { class: "table-wrap" }, table(["الموظف", "المبلغ", "الأشهر", "القسط", "الحسم", "السبب", "الحالة", ""], tb)));
      } else {
        const d = await api("GET", "/api/admin/swaps");
        const tb = h("tbody");
        for (const w of d.swaps.filter((x) => status === "all" || x.status.startsWith("pending"))) {
          tb.appendChild(h("tr", null, h("td", { text: w.requester }), h("td", { text: w.target }), h("td", { text: dayShort(w.date) }),
            h("td", { class: "small", text: w.note || "—" }), h("td", null, chip(REQ_ST, w.status), who(w)),
            h("td", null, w.status.startsWith("pending") ? h("div", { class: "btn-row" },
              h("button", { class: "btn sm primary", text: "اعتماد التبديل", onclick: () => decide(`/api/admin/swaps/${w.id}/decide`, "approved") }),
              h("button", { class: "btn sm danger", text: "رفض", onclick: () => decide(`/api/admin/swaps/${w.id}/decide`, "rejected") })) : null)));
        }
        if (!tb.children.length) tb.appendChild(h("tr", null, h("td", { colspan: 6, class: "empty", text: "ما فيه طلبات" })));
        clear(out).append(h("div", { class: "table-wrap" }, table(["صاحب الطلب", "مع", "اليوم", "ملاحظة", "الحالة", ""], tb)),
          h("p", { class: "small muted", text: "الموظف يطلب التبديل، زميله يوافق من موقعه، وبعدها يعتمده أي واحد من الإدارة ويتعدل الجدول تلقائيًا." }));
      }
    }
    function decideButtons(l, types) {
      if (isSup()) return l.status === "pending" ? h("span", { class: "small muted", text: "بانتظار قرار المدير" }) : null;
      if (l.status === "pending") {
        return h("div", { class: "btn-row" },
          h("button", { class: "btn sm primary", text: "قبول", onclick: () => approveLeave(l, types) }),
          h("button", { class: "btn sm danger", text: "رفض", onclick: () => decide(`/api/admin/leaves/${l.id}/decide`, "rejected", true) }));
      }
      if (l.status === "approved") return h("button", { class: "btn sm ghost", text: "إلغاء الإجازة", onclick: () => decide(`/api/admin/leaves/${l.id}/decide`, "cancelled", true) });
      return null;
    }
    async function decide(url, decision, ask) {
      let note = null;
      if (ask) { note = await U.promptBox(decision === "rejected" ? "رفض الطلب" : "تأكيد", "ملاحظة للموظف (اختياري)"); if (note === null) return; }
      const r = await api("POST", url, { decision, note });
      toast(decision === "approved" ? "تم القبول" : "تم"); retroNote(r); refreshBadges(); load();
    }
    function approveLeave(l, types) {
      // the owner may approve under another type, e.g. an emergency leave taken from the annual balance
      const opts = Object.entries(types).filter(([, v]) => !v.gender || true).map(([k, v]) => [k, `${v.ar} (م ${v.article})`]);
      const type = select("leave_type", opts, l.leave_type);
      const note = input("note", "", { placeholder: "اختياري" });
      modal(`إجازة ${l.name_ar}`, h("div", null,
        h("p", { class: "small", text: `${date(l.start_date)} – ${date(l.end_date)}، ${n(l.days)} يوم${l.balance !== undefined ? `، رصيده السنوي ${n(l.balance)}` : ""}` }),
        h("div", { class: "grid two" }, field("تُعتمد كـ", type, "تقدر تغيّر النوع، مثل اضطرارية تنخصم من السنوية"), field("ملاحظة للموظف", note))), [
        { label: "اعتماد", kind: "primary", run: async () => {
          const r = await api("POST", `/api/admin/leaves/${l.id}/decide`, { decision: "approved", leave_type: type.value, note: note.value });
          toast("تم اعتماد الإجازة"); retroNote(r); refreshBadges(); load();
        } }, { label: "إلغاء" }]);
    }
    function approveCorrection(r) {
      const needsTime = r.kind !== "excuse";
      const t = input("time", r.time || "", { type: "time" });
      const note = input("note", "", { placeholder: "اختياري" });
      modal(`${r.name_ar}، ${dayShort(r.date)}`, h("div", null,
        h("p", { text: `${CORR_KIND[r.kind]}${r.note ? `: ${r.note}` : ""}` }),
        h("div", { class: "grid two" }, needsTime ? field("وقت البصمة", t, "عدّله لو تعرف الوقت الصحيح") : null, field("ملاحظة للموظف", note))), [
        { label: needsTime ? "إضافة البصمة" : "قبول العذر", kind: "primary", run: async () => {
          const res = await api("POST", `/api/admin/attendance-requests/${r.id}/decide`, { decision: "approved", time: t.value, note: note.value });
          toast("تم القبول"); retroNote(res); refreshBadges(); load();
        } }, { label: "إلغاء" }]);
    }
    function approveAdvance(a, nextEnd) {
      const f = h("div", { class: "grid two" },
        a.outstanding ? h("p", { class: "span-all small", style: { color: "var(--orange-text)" }, text: `عليه سلف متبقية ${money(a.outstanding)} ر.س` }) : null,
        field("المبلغ المعتمد", input("approved_amount", a.amount, { type: "number", step: "0.01" })),
        field("القسط الشهري", input("monthly_installment", Math.round(a.amount / a.months * 100) / 100, { type: "number", step: "0.01" }),
          a.employee_consent ? "الموظف وافق خطيًا على الحسم" : `بدون موافقة خطية الحد ${money(a.gross * 0.1)} ر.س (10% من الأجر، المادة 92)`),
        field("أول دورة يُحسم فيها", input("start_cycle", nextEnd, { type: "date" }), "تاريخ نهاية الدورة"));
      modal(`سلفة ${a.name_ar}`, f, [{ label: "اعتماد السلفة", kind: "primary", run: async () => {
        await api("POST", `/api/admin/advances/${a.id}/decide`, Object.assign({ decision: "approved" }, formData(f)));
        toast("تم اعتماد السلفة"); refreshBadges(); load();
      } }, { label: "إلغاء" }]);
    }
    await load();
    return h("div", null,
      head("الطلبات", "طلبات الموظفين من موقعهم، أو سجّلها أنت مباشرة",
        isSup() ? null : h("button", { class: "btn", text: "تسجيل إجازة", onclick: adminLeave }),
        isSup() ? null : h("button", { class: "btn", text: "تسجيل سلفة", onclick: adminAdvance })),
      h("div", { class: "btn-row", style: { justifyContent: "space-between", marginBottom: ".8rem" } }, seg, stSeg), out);
  }

  async function adminLeave() {
    const m = await meta();
    const fp = U.filePicker("إرفاق ملف (تقرير طبي مثلًا)");
    const common = ["annual", "sick", "emergency", "unpaid"];
    const types = Object.entries(m.leave_types).sort(([a], [b]) => (common.includes(a) ? common.indexOf(a) : 99) - (common.includes(b) ? common.indexOf(b) : 99));
    const f = h("div", { class: "grid two" },
      field("الموظف", select("employee_id", empOptions())),
      field("النوع", select("leave_type", types.map(([k, v]) => [k, `${v.ar} (م ${v.article})`]))),
      field("من", input("start_date", U.isoToday(), { type: "date" })), field("إلى", input("end_date", U.isoToday(), { type: "date" })),
      field("ملاحظة", input("reason", "")), h("div", { class: "field" }, fp.el));
    modal("تسجيل إجازة معتمدة", f, [{ label: "تسجيل", kind: "primary", run: async () => {
      const d = formData(f);
      d.file = await U.fileToB64(fp.input.files[0]);
      const r = await api("POST", "/api/admin/leaves", d);
      toast(r.notes && r.notes.length ? "سُجلت. تنبيه: " + r.notes.join("، ") : "تم تسجيل الإجازة", r.notes && r.notes.length);
      retroNote({ retro: r.retro && r.retro.length });
      route();
    } }, { label: "إلغاء" }]);
  }
  function adminAdvance() {
    const f = h("div", { class: "grid two" },
      field("الموظف", select("employee_id", empOptions())),
      field("المبلغ", input("amount", "", { type: "number", step: "0.01" })),
      field("عدد الأشهر", input("months", 1, { type: "number", min: 1, max: 36 })),
      field("أول دورة يُحسم فيها (نهاية الدورة)", input("start_cycle", "", { type: "date" })),
      field("السبب", input("reason", "")),
      h("label", { class: "check span-all" }, h("input", { type: "checkbox", name: "employee_consent" }), "عندي موافقة خطية من الموظف على الحسم (بدونها الحسم لا يتجاوز 10% من الأجر)"));
    modal("تسجيل سلفة", f, [{ label: "تسجيل", kind: "primary", run: async () => {
      await api("POST", "/api/admin/advances", formData(f)); toast("تم تسجيل السلفة"); route();
    } }, { label: "إلغاء" }]);
  }

  // ------------------------------------------------------------ payroll
  const notes = (k) => plural(k, "ملاحظة واحدة", "ملاحظتان", "ملاحظات", "ملاحظة");
  async function pagePayroll() {
    const d = await api("GET", "/api/admin/payroll");
    const st = S.meta.settings;
    const tb = h("tbody");
    for (const r of d.runs) {
      const t = r.totals || {};
      tb.appendChild(h("tr", { class: "click", onclick: () => { location.hash = `#/payroll/${r.id}`; } },
        h("td", { text: `${date(r.cycle_start)} – ${date(r.cycle_end)}` }), h("td", { text: date(r.pay_date) }),
        h("td", { class: "num", text: t.employees || 0 }), h("td", { class: "end" }, sar(t.gross)), h("td", { class: "end" }, sar(t.ot_pay)),
        h("td", { class: "end" }, sar(t.deductions)), h("td", { class: "end" }, h("b", null, sar(t.net))),
        h("td", null, chip(RUN_ST, r.status), t.warnings ? h("span", { class: "chip warn", style: { marginInlineStart: ".3rem" }, text: notes(t.warnings) }) : null)));
    }
    if (!d.runs.length) tb.appendChild(h("tr", null, h("td", { colspan: 8, class: "empty", text: "ما فيه مسيرات. احسب مسير الدورة السابقة أو الحالية." })));
    const compute = async (end) => {
      const r = await api("POST", "/api/admin/payroll/compute", { cycle_end: end });
      location.hash = `#/payroll/${r.id}`;
    };
    // a cycle already approved or published opens its run instead of recomputing
    const cycleBtn = (end, label, kind) => {
      const run = d.runs.find((x) => x.cycle_end === end);
      if (run && run.status !== "draft") return h("a", { class: "btn " + kind, href: `#/payroll/${run.id}`, text: `${label}: ${RUN_ST[run.status][0]}` });
      return h("button", { class: "btn " + kind, text: `${run ? "أعد حساب" : "احسب"} ${label} (${date(end)})`, onclick: () => compute(end) });
    };
    return h("div", null,
      head("الرواتب", `الدورة من يوم ${st.cycle_start_day} إلى يوم ${st.cycle_start_day - 1} من الشهر التالي، والصرف يوم ${st.pay_day}`,
        cycleBtn(d.previous.end, "الدورة السابقة", ""), cycleBtn(d.current.end, "الدورة الحالية", "primary")),
      h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null,
        ["الدورة", "الصرف", "الموظفين", "الإجمالي", "الأوفر تايم", "الحسميات", "الصافي", "الحالة"].map((t, i) => h("th", { class: i >= 3 && i <= 6 ? "end" : "", text: t })))), tb)),
      h("section", { class: "panel", style: { marginTop: "1rem" } }, h("h2", { text: "كيف ينحسب الراتب" }),
        h("ul", { class: "small", style: { margin: ".5rem 0 0", paddingInlineStart: "1.1rem" } },
          h("li", { text: `أجر اليوم = إجمالي الراتب ÷ ${st.day_divisor}. الغياب يُخصم بأجر يوم عن كل يوم.` }),
          h("li", { text: "الأوفر تايم = كل ساعات العمل في يوم الراحة أو الإجازة الرسمية أو التغطية، بأجر الساعة + 50% من أجر الساعة الأساسي (المادة 107)." }),
          h("li", { text: st.pay_structural_ot ? `الساعات المجدولة فوق ${st.daily_max_hours} ساعات في اليوم أو ${st.weekly_max_hours} ساعة في الأسبوع تُصرف أوفر تايم تلقائيًا (المادة 98).` : "الساعات المجدولة فوق الحد اليومي ما تُصرف تلقائيًا (فعّلها من الإعدادات)." }),
          h("li", { text: st.ot_after_shift ? `البقاء بعد نهاية الشفت ينحسب أوفر تايم إذا وصل ${st.ot_after_shift_min_minutes} دقيقة.` : "البقاء بعد نهاية الشفت ما ينحسب أوفر تايم (حسب إعداداتكم)." }),
          h("li", { text: `إذا تأخر أكثر من ${st.grace_late_minutes} دقائق ينخصم كل التأخير بأجر الدقيقة، ونفس الشي للخروج المبكر بعد ${st.grace_early_minutes} دقائق.` }),
          h("li", { text: "الإجازة المرضية: أول 30 يوم كامل، 60 يوم بثلاثة أرباع الأجر، 30 يوم بدون أجر خلال السنة (المادة 117)." }),
          h("li", { text: "قسط السلفة بدون موافقة خطية لا يتجاوز 10% من الأجر، ومجموع الحسميات لا يتجاوز نصف الأجر (المادتين 92 و93)." }))));
  }

  async function pageRun(id) {
    let r = await api("GET", `/api/admin/payroll/runs/${id}`);
    if (r.status === "draft" && r.lines.some((l) => l.ot_items === undefined)) {   // a draft from before edits existed
      await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end });
      r = await api("GET", `/api/admin/payroll/runs/${id}`);
    }
    const t = r.totals;
    const L = r.lines;
    const any = (f) => L.some((l) => f(l));
    const edited = (l, ...fields) => ((l.edits || []).some((e) => fields.includes(e.field)) ? h("div", { class: "edited-tag", text: "معدّل" }) : null);
    const qtyShown = (l, field) => !(l.by_amount || []).includes(field);
    // columns that are zero for everyone are left out, so the table stays readable on a phone
    const COLS = [
      ["الموظف", true, (l) => h("td", null, h("b", { text: l.name_ar }), h("div", { class: "small muted num", text: l.emp_no }))],
      ["المستحق", true, (l) => h("td", { class: "end" }, sar(l.earned), l.employed_days < l.cycle_days && qtyShown(l, "earned") ? h("div", { class: "small muted", text: `${l.employed_days} يوم` }) : null, edited(l, "earned"))],
      ["غياب", any((l) => l.absent_deduction || edited(l, "absent")), (l) => h("td", { class: "end" }, l.absent_deduction ? h("span", null, sar(l.absent_deduction, "−"), qtyShown(l, "absent") ? h("div", { class: "small muted", text: `${l.absent_days} يوم` }) : null) : "—", edited(l, "absent"))],
      ["تأخير", any((l) => l.late_deduction || edited(l, "late")), (l) => h("td", { class: "end" }, l.late_deduction ? h("span", null, sar(l.late_deduction, "−"), qtyShown(l, "late") ? h("div", { class: "small muted", text: hm(l.late_minutes + l.early_minutes) }) : null) : "—", edited(l, "late"))],
      ["إجازات", any((l) => l.unpaid_leave_deduction + l.sick_deduction || edited(l, "unpaid", "sick")), (l) => h("td", { class: "end" }, l.unpaid_leave_deduction + l.sick_deduction ? h("span", null, sar(l.unpaid_leave_deduction + l.sick_deduction, "−")) : "—", edited(l, "unpaid", "sick"))],
      ["أوفر تايم", any((l) => l.ot_pay || edited(l, "ot")), (l) => h("td", { class: "end" }, l.ot_pay ? h("span", { style: { color: "var(--blue-text)" } }, sar(l.ot_pay, "+"), qtyShown(l, "ot") ? h("div", { class: "small muted", text: hm(l.ot_minutes) }) : null) : "—", edited(l, "ot"))],
      ["سلف", any((l) => l.advance_deduction || edited(l, "advance")), (l) => h("td", { class: "end" }, l.advance_deduction ? h("span", null, sar(l.advance_deduction, "−")) : "—", edited(l, "advance"))],
      ["تأمينات", any((l) => l.gosi_employee || edited(l, "gosi")), (l) => h("td", { class: "end" }, l.gosi_employee ? h("span", null, sar(l.gosi_employee, "−")) : "—", edited(l, "gosi"))],
      ["إضافات وحسم", any((l) => l.additions.length || l.deductions.length), (l) => {
        const adds = l.additions.reduce((s, x) => s + x.amount, 0), deds = l.deductions.reduce((s, x) => s + x.amount, 0);
        return h("td", { class: "end" }, adds || deds ? h("span", null, adds ? h("div", { style: { color: "var(--green-text)" } }, sar(adds, "+")) : null, deds ? h("div", { style: { color: "var(--red-text)" } }, sar(deds, "−")) : null) : "—");
      }],
      ["الصافي", true, (l) => h("td", { class: "end" }, h("b", null, sar(l.net)), edited(l, "net"))],
      ["", any((l) => l.warnings.length), (l) => h("td", null, l.warnings.length ? h("span", { class: "chip warn", title: l.warnings.join("\n"), text: notes(l.warnings.length) }) : null)],
    ].filter((c) => c[1]);
    const tb = h("tbody");
    const draft = r.status === "draft";
    for (const l of L) tb.appendChild(h("tr", { class: "click", onclick: () => (draft ? lineEdit(r, l) : lineDetail(l)) }, COLS.map((c) => c[2](l))));
    const act = async (a, confirmText, body, okLabel) => {
      if (confirmText && !await U.confirmBox(okLabel || "تأكيد", confirmText, okLabel || "تأكيد")) return false;
      try { await api("POST", `/api/admin/payroll/runs/${r.id}/${a}`, body || {}); } catch (e) { toast(e.message, true); route(); return false; }
      toast("تم"); refreshBadges(); route(); return true;
    };
    // Two steps when an approver is set: one prepares and submits, the approver approves or returns it with a note.
    const ap = r.approver, sent = r.status === "submitted";
    const label = `مسير ${date(r.cycle_start)} – ${date(r.cycle_end)}`;
    const waText = `https://wa.me/?text=${encodeURIComponent(`${label} جاهز وينتظر موافقتك، والصافي ${money(t.net)} ريال.\n${location.origin}/admin#/payroll/${r.id}`)}`;
    const recalc = async () => { await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end }); toast("تحدثت الأرقام"); route(); };
    const submit = async () => {
      const ok = await act("submit", `${warnCount ? `فيه ${notes(warnCount)} في المسير. ` : ""}بيوصل المسير ${ap.name} للموافقة ويتقفل التعديل عليه. تقدر تسحبه قبل ما يوافق.`, null, "رفع المسير");
      if (ok) {
        modal("ارتفع المسير", h("div", null, h("p", { text: `بيطلع لـ ${ap.name} أول ما يفتح الداشبورد. لو تبيه يدري الحين أرسل له الرابط.` }),
          h("div", { class: "btn-row" }, h("a", { class: "btn primary", href: waText, target: "_blank", rel: "noopener", text: "أرسله بالواتساب" }))), [{ label: "تم" }]);
      }
    };
    const giveBack = async () => {
      const note = await U.promptBox("إرجاع المسير", "وش المطلوب تعديله؟", "", true);
      if (note) await act("return", null, { note });
    };
    const CAT = { bonus: "مكافأة", allowance: "بدل", penalty: "جزاء", damages: "تلفيات", consented: "بموافقة الموظف", court: "حكم قضائي", retro: "تسوية سابقة", other: "أخرى" };
    const adjBody = h("tbody");
    const recompute = async () => { await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end }); route(); };
    for (const l of L) {
      const undo = async (field) => { await api("PUT", `/api/admin/payroll/runs/${r.id}/lines/${l.employee_id}`, field === "ot" ? { ot_reset: true } : { overrides: { [field]: null } }); toast("رجع حساب النظام"); route(); };
      for (const e of l.edits || []) {
        adjBody.appendChild(h("tr", null, h("td", null, h("b", { text: l.name_ar })), h("td", { text: e.label }),
          h("td", null, sar(e.value), h("div", { class: "small muted" }, "حساب النظام ", sar(e.system))), h("td", { text: e.note || "—" }),
          h("td", { class: "end" }, draft ? h("button", { class: "btn sm ghost", text: "رجّع حساب النظام", onclick: () => undo(e.field) }) : null)));
      }
    }
    for (const a of r.adjustments) {
      adjBody.appendChild(h("tr", null, h("td", null, h("b", { text: a.name_ar })), h("td", { text: `${a.kind === "addition" ? "إضافة" : "حسم"}${a.category ? "، " + (CAT[a.category] || a.category) : ""}` }),
        h("td", null, h("span", { style: { color: a.kind === "addition" ? "var(--green-text)" : "var(--red-text)" } }, a.kind === "addition" ? "+" : sar(a.amount, "−"))), h("td", { text: a.note }),
        h("td", { class: "end" }, draft ? h("button", { class: "btn sm ghost", text: "حذف", onclick: async () => {
          await api("DELETE", `/api/admin/pay-adjustments/${a.id}`); await recompute();
        } }) : null)));
    }
    if (!adjBody.children.length) adjBody.appendChild(h("tr", null, h("td", { colspan: 5, class: "muted", text: "المسير كله على حساب النظام، ما فيه تعديلات ولا مكافآت" })));
    const warnCount = L.reduce((s, l) => s + l.warnings.length, 0);
    const steps = [["احسب المسودة", "done"], ["راجع وعدّل", draft ? "now" : "done"],
      ap || sent || r.submitted_at ? ["ارفعه", draft ? "" : "done"] : null,
      ap || r.submitted_at ? [`موافقة ${r.approved_by_name || (ap && ap.name)}`, draft ? "" : sent ? "now" : "done"] : ["اعتمد", draft ? "" : "done"],
      ["انشر القسائم", r.status === "approved" ? "now" : r.status === "published" ? "done" : ""], ["حوّل من البنك", r.status === "published" ? "now" : ""]].filter(Boolean);
    const banner = (cls, title, text, ...btns) => h("section", { class: "run-note " + cls }, h("div", null, h("b", { text: title }), text ? h("p", { text }) : null), btns.length ? h("div", { class: "btn-row" }, btns) : null);
    const when = (v) => (v ? dt(v) : "");
    const notesBox = [
      draft && r.return_note ? banner("warn", `رجّعه ${r.returned_by_name || ""}، ${when(r.returned_at)}`, r.return_note) : null,
      draft && ap && ap.me ? banner("", "المسير للحين مسودة", "بيوصلك للموافقة بعد ما يرتفع.") : null,
      draft && ap && !ap.active ? banner("warn", `حساب ${ap.name} موقوف`, "غيّر اللي يوافق على المسير من الإعدادات.") : null,
      sent && r.changed.length ? banner("warn", "تغيرت بيانات بعد ما ارتفع المسير", `الحضور أو الطلبات تغيرت لـ ${r.changed.join("، ")}. حدّث الأرقام وراجعها قبل الموافقة.`, h("button", { class: "btn sm primary", text: "تحديث الأرقام", onclick: recalc })) : null,
      sent ? banner("", `رفعه ${r.submitted_by_name}، ${when(r.submitted_at)}`, ap && ap.me ? "راجع الأرقام والتعديلات تحت، وبعدها وافق أو رجّعه بملاحظة." : `ينتظر موافقة ${ap ? ap.name : "الإدارة"}.`) : null,
      !draft && !sent && r.approved_by_name ? banner("ok", `وافق عليه ${r.approved_by_name}، ${when(r.approved_at)}`, r.submitted_by_name ? `رفعه ${r.submitted_by_name}` : null) : null];
    return h("div", null,
      h("a", { href: "#/payroll", class: "back" }, icon("chev", "ico back"), "الرواتب"),
      head(`مسير ${date(r.cycle_start)} – ${date(r.cycle_end)}`, `الصرف ${date(r.pay_date)}، وآخر حساب ${dt(r.computed_at)}`,
        chip(RUN_ST, r.status),
        draft ? h("button", { class: "btn", text: "أعد الحساب", onclick: async () => { await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end }); toast("تم إعادة الحساب"); route(); } }) : null,
        draft ? h("button", { class: "btn", text: "مكافأة أو حسم", onclick: () => adjForm(r) }) : null,
        draft && ap && !ap.me ? h("button", { class: "btn primary", text: `رفع المسير لـ ${ap.name}`, onclick: submit }) : null,
        sent && ap && ap.me ? h("button", { class: "btn primary", text: "موافقة", onclick: () => act("approve", `الصافي ${money(t.net)} ريال لـ ${plural(t.employees, "موظف واحد", "موظفين", "موظفين", "موظف")}. بعد الموافقة يتقفل المسير وتُسجل أقساط السلف.`, { seen: r.computed_at }, "موافقة") }) : null,
        sent && ap && ap.me ? h("button", { class: "btn", text: "إرجاع مع ملاحظة", onclick: giveBack }) : null,
        sent && !(ap && ap.me) ? h("button", { class: "btn", text: "سحب المسير", onclick: () => act("return", "يرجع المسير مسودة وتقدر تعدل عليه، وبعدها ترفعه من جديد.", null, "سحب المسير") }) : null,
        sent && ap && !ap.me ? h("a", { class: "btn", href: waText, target: "_blank", rel: "noopener", text: "ذكّره بالواتساب" }) : null,
        (draft || sent) && !ap ? h("button", { class: "btn primary", text: "اعتماد المسير", onclick: () => act("approve", `${warnCount ? `فيه ${notes(warnCount)} في المسير. ` : ""}بعد الاعتماد يتقفل المسير وتُسجل أقساط السلف. تقدر تعيد فتحه لو احتجت.`) }) : null,
        r.status === "approved" ? h("button", { class: "btn primary", text: "نشر القسائم للموظفين", onclick: () => act("publish", "كل موظف بيشوف قسيمة راتبه في موقع الموظفين.") }) : null,
        !draft && !sent ? h("button", { class: "btn", text: "إعادة فتح", onclick: () => act("reopen", `إعادة الفتح ترجع المسير مسودة وتلغي تسجيل أقساط السلف لهذه الدورة.${ap ? " وبعد التعديل يحتاج موافقة من جديد." : ""}`) }) : null,
        h("a", { class: "btn", href: `/api/admin/payroll/runs/${r.id}/export.xlsx`, text: "Excel" }),
        h("a", { class: "btn", href: `/api/admin/payroll/runs/${r.id}/export.docx`, text: "Word" })),
      h("div", { class: "stepper", "aria-label": "خطوات المسير" }, steps.map(([label, cls]) => h("span", { class: cls || null, text: label }))), notesBox,
      h("div", { class: "ledger" },
        h("div", null, h("span", { text: "إجمالي الرواتب" }), h("b", { class: "num", text: money(t.gross) })),
        h("div", null, h("span", { text: "أوفر تايم" }), h("b", { class: "num", text: money(t.ot_pay) })),
        t.additions ? h("div", null, h("span", { text: "مكافآت وإضافات" }), h("b", { class: "num", text: money(t.additions) })) : null,
        h("div", null, h("span", { text: "الحسميات" }), h("b", { class: "num", text: money(t.deductions) })),
        h("div", { class: "ok" }, h("span", { text: "صافي التحويل" }), h("b", { class: "num", text: money(t.net) })),
        h("div", null, h("span", { text: "تأمينات على المنشأة" }), h("b", { class: "num", text: money(t.gosi_employer) }))),
      h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null,
        COLS.map((c, i) => h("th", { class: i && i < COLS.length - 1 ? "end" : "", text: c[0] })))), tb)),
      h("p", { class: "small muted" }, draft ? "اضغط على أي موظف عشان تعدّل راتبه أو تضيف له مكافأة. " : sent ? "اضغط على أي موظف لتفاصيل حسابه. " : "المسير معتمد. أعد فتحه لو تبي تعدّل. اضغط على أي موظف لتفاصيل الحساب. ",
        "ملف Excel فيه ورقة للتحويل البنكي، ولو بنكك يطلب CSV نزّل ", h("a", { href: `/api/admin/payroll/runs/${r.id}/export.csv`, text: "ملف CSV" }), "."),
      h("section", { class: "panel", style: { marginTop: "1rem" } }, h("div", { class: "panel-head" }, h("h2", { text: "التعديلات والمكافآت في هذه الدورة" }),
        t.system_net && Math.abs(t.system_net - t.net) >= 0.01 ? h("span", { class: "small muted" }, "الصافي على حساب النظام ", sar(t.system_net)) : null),
        h("div", { class: "table-wrap" }, h("table", null, adjBody))));
  }

  function adjForm(r) {
    const kind = select("kind", [["addition", "إضافة"], ["deduction", "حسم"]]);
    const cat = select("category", []);
    const ref = input("reference", "", { placeholder: "رقم أو تاريخ المحضر" });
    const refField = field("مرجع التحقيق", ref, "الجزاء يحتاج تحقيق كتابي وإشعار الموظف (المادة 71)، وما يتجاوز أجر 5 أيام عن المخالفة الواحدة");
    const CATS = { addition: [["bonus", "مكافأة"], ["allowance", "بدل"], ["other", "أخرى"]],
      deduction: [["penalty", "جزاء (بعد تحقيق)"], ["damages", "تلفيات (المادة 91)"], ["consented", "بموافقة الموظف الخطية"], ["court", "حكم أو أمر قضائي"], ["other", "أخرى"]] };
    function sync() {
      const keep = cat.value;
      clear(cat);
      for (const [k, v] of CATS[kind.value]) cat.appendChild(h("option", { value: k, text: v }));
      if ([...cat.options].some((o) => o.value === keep)) cat.value = keep;
      refField.classList.toggle("hidden", cat.value !== "penalty");
    }
    kind.addEventListener("change", sync); cat.addEventListener("change", sync); sync();
    const f = h("div", { class: "grid two" },
      field("الموظف", select("employee_id", [["all", "كل الموظفين في المسير"]].concat(r.lines.map((l) => [l.employee_id, l.name_ar])), r.lines[0] && r.lines[0].employee_id)), field("النوع", kind), field("التصنيف", cat),
      field("المبلغ", input("amount", "", { type: "number", step: "0.01", min: "0", inputmode: "decimal" })), field("الاسم في القسيمة", input("note", "", { placeholder: "مثل: موظف الشهر" })), refField);
    modal("مكافأة أو حسم", f, [{ label: "حفظ وإعادة الحساب", kind: "primary", run: async () => {
      await api("POST", "/api/admin/pay-adjustments", Object.assign({ cycle_end: r.cycle_end }, formData(f)));
      await api("POST", "/api/admin/payroll/compute", { cycle_end: r.cycle_end });
      toast("تم"); route();
    } }, { label: "إلغاء" }]);
  }

  // The editable pay sheet: the system fills every figure, the owner changes what he wants and can always go back.
  function lineEdit(r, l) {
    const editOf = Object.fromEntries((l.edits || []).map((e) => [e.field, e]));
    const sys = (field, now) => (editOf[field] ? editOf[field].system : now);
    const val = (el) => { const v = parseFloat(String(el.value).replace(/,/g, "")); return Number.isFinite(v) ? v : 0; };
    const r2 = (v) => Math.round((v + Number.EPSILON) * 100) / 100;
    const inp = (v, label) => h("input", { type: "number", step: "0.01", min: "0", inputmode: "decimal", value: v, "aria-label": label, onfocus: (ev) => ev.target.select() });
    const FIELDS = [];
    // amount ↔ quantity stay linked: typing hours or days fills the amount, typing an amount clears them
    function line(field, label, now, opts) {
      opts = opts || {};
      const system = sys(field, now);
      const amount = inp(now, `${label}، المبلغ`);
      const byAmount = (l.by_amount || []).includes(field);
      const qty = opts.unit ? inp(byAmount ? "" : opts.qty, `${label}، ${opts.unit}`) : null;
      const st = { field, sign: opts.sign, system, amount, qty, mode: editOf[field] ? (editOf[field].qty != null ? "qty" : "amount") : "system", touched: false };
      const back = h("button", { type: "button", class: "back-sys", onclick: () => { st.mode = "system"; st.touched = true; amount.value = system; if (qty) qty.value = opts.sysQty == null ? "" : opts.sysQty; paint(); } });
      const hint = h("div", { class: "pe-hint" });
      const paint = () => {
        const changed = st.mode !== "system";
        row.classList.toggle("changed", changed);
        clear(hint);
        if (changed) hint.append(back);
        else if (opts.hint) hint.append(opts.hint);
        back.textContent = `حساب النظام ${money(system)}، رجّعه`;
        total();
      };
      amount.addEventListener("input", () => { st.touched = true; st.mode = r2(val(amount)) === system ? "system" : "amount"; if (qty) qty.value = st.mode === "system" && opts.sysQty != null ? opts.sysQty : ""; paint(); });
      if (qty) qty.addEventListener("input", () => { st.touched = true; st.mode = "qty"; amount.value = r2(opts.rate(val(qty))); paint(); });
      const row = h("div", { class: "pe-row" }, h("div", { class: "pe-label" }, h("span", { text: label }), hint),
        qty ? h("label", { class: "pe-qty" }, qty, h("span", { text: opts.unit })) : null,
        h("label", { class: "pe-amt" }, h("span", { class: "sign", text: opts.sign > 0 ? "+" : "−" }), amount));
      st.paint = paint;
      FIELDS.push(st);
      return row;
    }
    // Overtime: the total, and under it every day the system counted. Change either one; the days add up to the total.
    function otBlock() {
      const days = (l.ot_items || []).map((x) => Object.assign({}, x));
      const was = editOf.ot;
      const system = l.ot_system_minutes === undefined ? l.ot_minutes : l.ot_system_minutes;
      const st = { field: "ot", sign: 1, touched: false, mode: !was ? "system" : was.by_day ? "days" : was.qty != null ? "total" : "amount" };
      const amount = inp(l.ot_pay, "أوفر تايم، المبلغ");
      const sysPay = was ? was.system : l.ot_pay;
      const sum = () => days.reduce((s, x) => s + x.minutes, 0);
      const pay = (m) => r2(m / 60 * l.ot_rate);
      const tot = hmInput(l.ot_minutes, "مجموع الأوفر تايم", (m) => { st.mode = m === system && !days.some((x) => x.edited) ? "system" : "total"; amount.value = pay(m); changed(); });
      const hint = h("div", { class: "pe-hint" });
      const back = h("button", { type: "button", class: "back-sys", onclick: () => { st.mode = "system"; for (const x of days) { x.minutes = x.system; x.edited = false; } drawDays(); tot.set(system); amount.value = sysPay; changed(); } });
      const list = h("div", { class: "ot-days" });
      const count = h("span");
      const row = h("div", { class: "pe-row pe-ot" }, h("div", { class: "pe-label" }, h("span", { text: "أوفر تايم" }), hint), tot.el,
        h("label", { class: "pe-amt" }, h("span", { class: "sign", text: "+" }), amount));
      function changed() { st.touched = true; paint(); }
      function paint() {
        row.classList.toggle("changed", st.mode !== "system");
        clear(hint);
        back.textContent = `حساب النظام ${hm(system)} (${money(sysPay)})، رجّعه`;
        hint.append(st.mode === "system" ? `الساعة بـ ${money(l.ot_rate)}` : back);
        list.classList.toggle("off", st.mode === "total" || st.mode === "amount");
        count.textContent = st.mode === "total" || st.mode === "amount" ? "كتبت المجموع بنفسك، فالأيام ما تنحسب لين تعدّل واحد منها" : `${plural(days.filter((x) => !x.gone).length, "يوم واحد", "يومين", "أيام", "يوم")} فيها أوفر تايم، اضغط تعدّل كل يوم لحاله`;
        total();
      }
      function dayRow(x) {
        const sub = h("div", { class: "pe-hint" });
        const el = h("div", { class: "pe-row" });
        const set = (m, edited) => { x.minutes = m; x.edited = edited; st.mode = days.some((d) => d.edited) ? "days" : "system"; tot.set(sum()); amount.value = st.mode === "system" ? sysPay : pay(sum()); draw(); changed(); };
        const box = hmInput(x.minutes, otDayName(x), (m) => set(m, m !== x.system || x.kind === "manual"));
        function draw() {
          el.classList.toggle("changed", !!x.edited);
          clear(sub).append(otDayInfo(x), " ",
            x.edited && x.kind !== "manual" ? h("button", { type: "button", class: "back-sys", text: `حساب النظام ${hm(x.system)}، رجّعه`, onclick: () => { box.set(x.system); set(x.system, false); } })
              : x.kind === "manual" ? h("button", { type: "button", class: "back-sys", text: "احذفه", onclick: () => { x.gone = true; el.remove(); set(0, false); } })
                : x.minutes ? h("button", { type: "button", class: "back-sys", text: "لا تحسبه", onclick: () => { box.set(0); set(0, true); } }) : "");
        }
        el.append(h("div", { class: "pe-label" }, h("span", { text: otDayName(x) }), sub), box.el);
        x.box = box; draw();
        return el;
      }
      const add = h("input", { type: "date", min: l.cycle_start, max: l.cycle_end, "aria-label": "إضافة يوم أوفر تايم" });
      add.addEventListener("change", () => {
        const key = add.value;
        if (!key || key < l.cycle_start || key > l.cycle_end) return;
        let x = days.find((d) => d.key === key);
        if (x && x.gone) { x.gone = false; x.edited = true; drawDays(); }
        if (!x) { x = { key, kind: "manual", system: 0, minutes: 0, edited: true }; days.push(x); days.sort((a, b) => (a.key < b.key ? -1 : 1)); drawDays(); }
        add.value = ""; x.box.focus();
      });
      const addRow = h("label", { class: "pe-row ot-add" }, h("div", { class: "pe-label" }, h("span", { text: "إضافة يوم ما حسبه النظام" })), add);
      function drawDays() { clear(list).append(...days.filter((x) => !x.gone).map(dayRow), addRow); }
      amount.addEventListener("input", () => { st.mode = "amount"; changed(); });
      drawDays();
      const det = h("details", { class: "ot-box" }, h("summary", null, count), list);
      if (was && was.by_day) det.open = true;
      st.amount = amount; st.paint = paint;
      st.put = (send, noteChanged) => {
        if (!st.touched && !(noteChanged && st.mode !== "system")) return;
        if (st.mode === "system") { send.ot_reset = true; return; }
        if (st.mode === "days") {
          send.overrides.ot = null;
          send.ot_items = {};
          for (const x of days) {
            const before = (l.ot_items || []).find((d) => d.key === x.key);
            if (x.edited || (before && before.edited)) send.ot_items[x.key] = x.edited ? x.minutes : null;
          }
          return;
        }
        send.overrides.ot = st.mode === "amount" ? { amount: r2(val(amount)) } : { qty: tot.get() / 60 };
      };
      FIELDS.push(st);
      return [row, det];
    }
    const sysDays = editOf.earned ? editOf.earned.system_qty : l.employed_days, sysAbs = editOf.absent ? editOf.absent.system_qty : l.absent_days;
    const earnRows = [
      line("earned", "المستحق عن الدورة", l.earned, { sign: 1, unit: "يوم", qty: l.employed_days, sysQty: sysDays, hint: `إجمالي الراتب ${money(l.gross)}`,
        rate: (q) => (q >= l.cycle_days ? l.gross : Math.max(0, l.gross - l.gross / Number(S.meta.settings.day_divisor) * (l.cycle_days - q))) }),
      ...otBlock()];
    const dedRows = [
      line("absent", "غياب", l.absent_deduction, { sign: -1, unit: "يوم", qty: l.absent_days, sysQty: sysAbs, hint: `اليوم بـ ${money(l.daily_wage)}`, rate: (q) => q * l.gross / Number(S.meta.settings.day_divisor) }),
      line("late", "تأخير وخروج مبكر", l.late_deduction, { sign: -1, hint: l.late_minutes + l.early_minutes && !editOf.late ? hm(l.late_minutes + l.early_minutes) : null }),
      l.unpaid_leave_deduction || editOf.unpaid ? line("unpaid", "إجازة بدون أجر", l.unpaid_leave_deduction, { sign: -1 }) : null,
      l.sick_deduction || editOf.sick ? line("sick", "إجازة مرضية", l.sick_deduction, { sign: -1 }) : null,
      l.advance_balance || editOf.advance ? line("advance", "قسط السلفة", l.advance_deduction, { sign: -1, hint: `المتبقي عليه ${money(l.advance_balance)}` }) : null,
      l.gosi_employee || editOf.gosi ? line("gosi", "التأمينات", l.gosi_employee, { sign: -1 }) : null].filter(Boolean);

    // additions and deductions, typed straight into the sheet
    const ITEMS = [];
    const list = h("div", { class: "pe-list" });
    let itemsTouched = false;
    const CATS = [["penalty", "جزاء (بعد تحقيق)"], ["damages", "تلفيات (المادة 91)"], ["consented", "بموافقة الموظف الخطية"], ["court", "حكم أو أمر قضائي"], ["other", "أخرى"]];
    function item(a, fresh) {
      const add = a.kind === "addition", retro = a.category === "retro";
      const note = h("input", { type: "text", value: a.note || "", placeholder: add ? "اسمها، مثل: موظف الشهر" : "السبب، مثل: كسر أكواب", "aria-label": "الاسم في القسيمة", maxlength: 200, disabled: retro });
      const amount = inp(a.amount || "", "المبلغ");
      const cat = add || retro ? null : select("cat", CATS, a.category || "other", { "aria-label": "تصنيف الحسم" });
      const ref = add || retro ? null : h("input", { type: "text", placeholder: "رقم أو تاريخ محضر التحقيق", "aria-label": "مرجع التحقيق", maxlength: 80 });
      const it = { id: a.id, kind: a.kind, category: a.category || (add ? "bonus" : "other"), note, amount, cat, ref };
      const quick = add && fresh ? h("div", { class: "pe-quick" }, [["موظف الشهر", "bonus"], ["مكافأة أداء", "bonus"], ["عيدية", "bonus"], ["بدل إضافي", "allowance"]].map(([t, c]) =>
        h("button", { type: "button", text: t, onclick: () => { note.value = t; it.category = c; quick.remove(); amount.focus(); } }))) : null;
      const sub = cat ? h("div", { class: "pe-sub" }, cat, ref) : null;
      const syncCat = () => { if (cat) { it.category = cat.value; ref.classList.toggle("hidden", cat.value !== "penalty" || /مرجع:/.test(note.value)); } };
      const del = h("button", { type: "button", class: "pe-del", "aria-label": "حذف", text: "حذف", onclick: () => { ITEMS.splice(ITEMS.indexOf(it), 1); el.remove(); itemsTouched = true; total(); } });
      const el = h("div", { class: "pe-item" }, h("div", { class: "pe-row" }, note, h("label", { class: "pe-amt" }, h("span", { class: "sign", text: add ? "+" : "−" }), amount), del), quick, sub);
      el.addEventListener("input", () => { itemsTouched = true; syncCat(); total(); });
      el.addEventListener("change", syncCat);
      syncCat();
      ITEMS.push(it); list.appendChild(el);
      if (fresh) { itemsTouched = true; note.focus(); }
    }
    const netOut = h("b", { class: "num" }), netSub = h("div", { class: "pe-hint" });
    const fix = inp(editOf.net ? editOf.net.value : "", "الصافي الثابت");
    fix.placeholder = "اختياري";
    let fixTouched = false;
    fix.addEventListener("input", () => { fixTouched = true; total(); });
    function total() {
      if (!FIELDS.length || !netOut) return;
      let sum = FIELDS.reduce((s, f) => s + f.sign * val(f.amount), 0);
      for (const it of ITEMS) sum += (it.kind === "addition" ? 1 : -1) * val(it.amount);
      sum = r2(sum);
      const fixed = fix.value !== "" ? r2(val(fix)) : null;
      netOut.textContent = money(fixed === null ? sum : fixed);
      const parts = [];
      if (fixed !== null && fixed !== sum) parts.push(`بينضاف بند تسوية ${fixed > sum ? "+" : "−"}${money(Math.abs(fixed - sum))}`);
      if (Math.abs((fixed === null ? sum : fixed) - l.system_net) >= 0.01) parts.push(`حساب النظام ${money(l.system_net)}`);
      netSub.textContent = parts.join("، ");
    }
    const adjs = r.adjustments.filter((a) => a.employee_id === l.employee_id);
    const reason = input("note", (l.edits || []).map((e) => e.note).find(Boolean) || "", { placeholder: "مثل: كان في مهمة خارج المقهى", maxlength: 200 });
    const wasReason = reason.value;
    const body = h("div", { class: "pay-edit" },
      l.warnings.length ? h("ul", { class: "warn-list" }, l.warnings.map((w) => h("li", { text: w }))) : null,
      h("h3", { text: "المستحقات" }), h("div", { class: "pe-list" }, earnRows),
      h("h3", { text: "الحسميات" }), h("div", { class: "pe-list" }, dedRows),
      h("h3", { text: "مكافآت وحسميات إضافية" }), list,
      h("div", { class: "pe-add" }, h("button", { type: "button", class: "btn sm", text: "+ مكافأة أو إضافة", onclick: () => item({ kind: "addition" }, true) }),
        h("button", { type: "button", class: "btn sm", text: "− حسم", onclick: () => item({ kind: "deduction" }, true) })),
      h("div", { class: "pe-net" }, h("div", null, h("span", { text: "الصافي" }), netSub), netOut),
      h("div", { class: "pe-list" }, h("div", { class: "pe-row" }, h("div", { class: "pe-label" }, h("span", { text: "ثبّت الصافي على مبلغ معين" }), h("div", { class: "pe-hint", text: "الفرق ينزل في القسيمة باسم تسوية الصافي. امسح المبلغ لو ما تبيه." })), h("label", { class: "pe-amt" }, fix))),
      field("سبب التعديل", reason, "لك أنت بس، ما يطلع في قسيمة الموظف."),
      h("p", { class: "small muted", text: `حضور ${l.attendance.present} يوم، تأخير في ${l.attendance.late_days} يوم، داوم ${l.attendance.off_worked} يوم راحة.` }));
    for (const a of adjs) item(a);
    FIELDS.forEach((f) => f.paint());
    total();
    modal(l.name_ar, body, [{ label: "حفظ", kind: "primary", run: async () => {
      const send = { overrides: {}, note: reason.value.trim() };
      const noteChanged = reason.value.trim() !== wasReason;
      for (const f of FIELDS) {
        if (f.put) { f.put(send, noteChanged); continue; }
        if (!f.touched && !(noteChanged && f.mode !== "system")) continue;
        send.overrides[f.field] = f.mode === "system" ? null : f.mode === "qty" ? { qty: val(f.qty) } : { amount: r2(val(f.amount)) };
      }
      if (fixTouched || (noteChanged && fix.value !== "")) send.overrides.net = fix.value === "" ? null : { amount: r2(val(fix)) };
      if (itemsTouched) {
        for (const it of ITEMS) {
          if (!it.note.value.trim()) { it.note.focus(); throw new Error("اكتب اسم المكافأة أو سبب الحسم"); }
          if (!(val(it.amount) > 0)) { it.amount.focus(); throw new Error(`اكتب مبلغ "${it.note.value.trim()}"`); }
        }
        send.items = ITEMS.map((it) => ({ id: it.id, kind: it.kind, category: it.category, note: it.note.value.trim(), amount: r2(val(it.amount)), reference: it.ref && !it.ref.classList.contains("hidden") ? it.ref.value.trim() : "" }));
      }
      if (!Object.keys(send.overrides).length && !send.items && !send.ot_items && !send.ot_reset) return;
      const d = await api("PUT", `/api/admin/payroll/runs/${r.id}/lines/${l.employee_id}`, send);
      toast(`انحفظ. صافي ${l.name_ar} ${money(d.line.net)}`); route();
    } }, { label: "إلغاء" }]);
  }

  function lineDetail(l) {
    // zero lines are left out: the sheet shows only what changed this employee's pay
    const q = (field, withQty, plain) => ((l.by_amount || []).includes(field) ? plain : withQty);
    const row = (label, v, sign, always) => (!always && !v) ? null :
      h("tr", null, h("td", { text: label }), h("td", { class: "end" }, h("span", { class: "num" }, (sign || "") + money(v))));
    const rows = [
      row("الأساسي", l.basic, "", true), row("السكن", l.housing), row("النقل", l.transport), row("بدلات أخرى", l.other_allowance), row("إجمالي الراتب", l.gross, "", true),
      l.earned !== l.gross ? row(q("earned", `المستحق عن ${l.employed_days} من ${l.cycle_days} يوم`, "المستحق لهذه الدورة"), l.earned, "", true) : null,
      row(q("ot", `أوفر تايم ${hm(l.ot_minutes)} × ${money(l.ot_rate)} للساعة`, "أوفر تايم"), l.ot_pay, "+"),
      ...l.additions.map((a) => row(`إضافة: ${a.note}`, a.amount, "+")),
      row(q("absent", `غياب ${l.absent_days} يوم × ${money(l.daily_wage)}`, "غياب"), l.absent_deduction, "−"),
      row(q("late", `تأخير وخروج مبكر ${hm(l.late_minutes + l.early_minutes)}`, "تأخير وخروج مبكر"), l.late_deduction, "−"),
      row(`إجازة بدون أجر ${l.unpaid_leave_days} يوم`, l.unpaid_leave_deduction, "−"),
      row(`إجازة مرضية (¾ أجر: ${l.sick.three_quarters} يوم، بدون أجر: ${l.sick.unpaid})`, l.sick_deduction, "−"),
      ...l.advances.map((a) => row(`قسط سلفة (المتبقي بعده ${money(a.balance_after)})`, a.amount, "−")),
      ...l.deductions.map((a) => row(`حسم: ${a.note}`, a.amount, "−")),
      row(`التأمينات على الموظف (من ${money(l.gosi_base)})`, l.gosi_employee, "−"),
      h("tr", null, h("td", null, h("b", { text: "الصافي" })), h("td", { class: "end" }, h("b", { class: "num", text: money(l.net) }))),
      row("تأمينات على المنشأة (للعلم)", l.gosi_employer),
    ].filter(Boolean);
    modal(`${l.name_ar}، تفاصيل الراتب`, h("div", null,
      l.warnings.length ? h("ul", { class: "warn-list" }, l.warnings.map((w) => h("li", { text: w }))) : null,
      h("table", { class: "line-detail" }, h("tbody", null, rows)),
      (l.ot_items || []).length ? h("details", { class: "ot-box ro" }, h("summary", { text: `أيام الأوفر تايم (${l.ot_items.length})` }), h("div", { class: "ot-days" }, l.ot_items.map((x) =>
        h("div", { class: "pe-row" }, h("div", { class: "pe-label" }, h("span", { text: otDayName(x) }), h("div", { class: "pe-hint", text: otDayInfo(x) + (x.edited ? `، حساب النظام ${hm(x.system)}${x.note ? ` (${x.note})` : ""}` : "") })), h("b", { class: "tnum", text: hm(x.minutes) }), x.edited ? h("span", { class: "edited-tag", text: "معدّل" }) : null)))) : null,
      (l.edits || []).length ? h("ul", { class: "small muted", style: { paddingInlineStart: "18px" } }, l.edits.map((e) => h("li", { text: `${e.label}: حساب النظام ${money(e.system)}، والمعتمد ${money(e.value)}${e.note ? ` (${e.note})` : ""}` }))) : null,
      h("p", { class: "small muted", text: `حضور ${l.attendance.present} يوم، تأخير في ${l.attendance.late_days} يوم، داوم ${l.attendance.off_worked} يوم راحة.` })),
    [{ label: "إغلاق" }]);
  }

  // ---------------------------------------------------------- documents
  async function pageDocuments() {
    const d = await api("GET", "/api/admin/documents");
    let filter = "soon";
    const tb = h("tbody");
    const days = S.meta.settings.doc_alert_days;
    function draw() {
      clear(tb);
      const rows = d.documents.filter((x) => x.emp_status === "active" && (filter === "all" || (x.days_left !== null && x.days_left <= days)));
      for (const x of rows) {
        const l = x.days_left;
        tb.appendChild(h("tr", { class: "click", onclick: () => documentForm(x) },
          h("td", null, h("b", { text: x.name_ar })), h("td", { text: x.type_ar }), h("td", { class: "num", text: x.number || "—" }),
          h("td", { text: date(x.expiry_date) }),
          h("td", null, l === null ? "—" : chip({ x: [l < 0 ? `منتهية من ${-l} يوم` : `باقي ${l} يوم`, l < 0 ? "bad" : l <= 30 ? "warn" : "ok"] }, "x")),
          h("td", null, x.file_name ? h("a", { href: `/api/admin/documents/${x.id}/file`, target: "_blank", rel: "noopener", text: "الملف", onclick: (ev) => ev.stopPropagation() }) : "—")));
      }
      if (!rows.length) tb.appendChild(h("tr", null, h("td", { colspan: 6, class: "empty", text: filter === "soon" ? `ما فيه وثائق تنتهي خلال ${days} يوم` : "ما فيه وثائق" })));
    }
    const seg = h("div", { class: "seg" });
    for (const [k, label] of [["soon", `تنتهي خلال ${days} يوم`], ["all", "كل الوثائق"]]) {
      seg.appendChild(h("button", { "aria-pressed": String(k === filter), text: label, onclick: (ev) => {
        filter = k; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false")); ev.currentTarget.setAttribute("aria-pressed", "true"); draw();
      } }));
    }
    draw();
    return h("div", null,
      head("الوثائق", "الإقامات والشهادات الصحية والعقود، مع تنبيه قبل الانتهاء",
        h("button", { class: "btn primary", text: "إضافة وثيقة", onclick: () => documentForm({}) })),
      h("div", { style: { marginBottom: ".8rem" } }, seg),
      h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["الموظف", "النوع", "الرقم", "الانتهاء", "المتبقي", "الملف"].map((t) => h("th", { text: t })))), tb)));
  }

  async function documentForm(doc) {
    const m = await meta();
    const fp = U.filePicker(doc.file_name ? "استبدال الملف" : "إرفاق الملف (PDF أو صورة)");
    const fileInput = fp.input;
    const f = h("div", { class: "grid two" },
      field("الموظف", select("employee_id", empOptions(), doc.employee_id, doc.id ? { disabled: true } : null)),
      field("النوع", select("doc_type", Object.entries(m.doc_types), doc.doc_type || "iqama")),
      field("الرقم", input("number", doc.number, { dir: "ltr" })),
      field("تاريخ الإصدار", input("issue_date", doc.issue_date, { type: "date" })),
      field("تاريخ الانتهاء", input("expiry_date", doc.expiry_date, { type: "date" })),
      h("div", { class: "field" }, fp.el),
      h("label", { class: "field span-all" }, h("span", { text: "ملاحظة" }), input("note", doc.note)));
    modal(doc.id ? "تعديل وثيقة" : "إضافة وثيقة", f, [
      { label: "حفظ", kind: "primary", run: async () => {
        const d = formData(f);
        d.file = await U.fileToB64(fileInput.files[0]);
        if (!d.file) delete d.file;
        if (doc.id) await api("PUT", `/api/admin/documents/${doc.id}`, d);
        else await api("POST", "/api/admin/documents", d);
        toast("تم حفظ الوثيقة"); route(); refreshBadges();
      } },
      doc.id ? { label: "حذف", kind: "danger", run: async () => {
        if (!await U.confirmBox("حذف الوثيقة", "متأكد؟", "حذف", true)) return false;
        await api("DELETE", `/api/admin/documents/${doc.id}`); route();
      } } : null,
      { label: "إلغاء" }].filter(Boolean));
  }

  // ------------------------------------------------------------- device
  async function pageDevice() {
    const d = await api("GET", "/api/admin/devices");
    const host = location.hostname;
    const isDomain = !/^\d+\.\d+\.\d+\.\d+$/.test(host);
    const devBody = h("tbody");
    for (const x of d.devices) {
      const cmdSel = select("cmd", [["", "أمر للجهاز…"], ["resend_all", "إعادة إرسال كل السجلات"], ["query_all", "طلب سجلات الحضور (الأجهزة الحديثة)"],
        ["query_users", "طلب قائمة المستخدمين"], ["info", "تحديث معلومات الجهاز"], ["reboot", "إعادة تشغيل الجهاز"]]);
      cmdSel.addEventListener("change", async () => {
        if (!cmdSel.value) return;
        await api("POST", `/api/admin/devices/${x.id}/command`, { action: cmdSel.value });
        toast("أُرسل الأمر، الجهاز بينفذه خلال ثواني"); route();
      });
      const seen = x.last_seen ? Math.round((new Date() - new Date(x.last_seen.replace(" ", "T"))) / 60000) : null;
      const ipBox = x.new_ip ? h("div", { class: "sheet-err", style: { margin: ".4rem 0 0" } },
        `وصلت ${x.review_count} بصمة من عنوان إنترنت جديد ${x.new_ip}. لو غيّرتوا الراوتر أو شركة النت اقبله، وإذا ما تعرفه ارفضه.`,
        isSup() ? null : h("div", { class: "btn-row", style: { marginTop: ".4rem" } },
          h("button", { class: "btn sm primary", text: "قبول العنوان والبصمات", onclick: async () => { await api("POST", `/api/admin/devices/${x.id}/ip`, { decision: "accept" }); toast("تم القبول"); route(); } }),
          h("button", { class: "btn sm danger", text: "رفض البصمات", onclick: async () => {
            if (!await U.confirmBox("رفض البصمات", `بتنحذف ${x.review_count} بصمة وصلت من ${x.new_ip}.`, "رفض وحذف", true)) return;
            await api("POST", `/api/admin/devices/${x.id}/ip`, { decision: "reject" }); route();
          } }))) : null;
      devBody.appendChild(h("tr", null,
        h("td", null, h("b", { text: x.name }), h("div", { class: "small muted num", text: x.sn })),
        h("td", null, chip({ pending: ["ينتظر الاعتماد", "warn"], approved: ["معتمد", "ok"], blocked: ["محظور", "bad"] }, x.status)),
        h("td", null, seen === null ? "—" : seen < 3 ? chip({ x: ["متصل الآن", "ok"] }, "x") : h("span", { class: "small", text: `آخر اتصال ${dt(x.last_seen)}` }), ipBox),
        h("td", { class: "num", text: `${x.punches.n} بصمة` }), h("td", { class: "small tnum", text: dt(x.punches.last) }),
        h("td", null, isSup() ? null : h("div", { class: "btn-row" },
          x.status !== "approved" ? h("button", { class: "btn sm primary", text: "اعتماد", onclick: async () => { await api("PUT", `/api/admin/devices/${x.id}`, { status: "approved" }); toast("تم اعتماد الجهاز"); route(); } }) : cmdSel,
          x.status !== "blocked" ? h("button", { class: "btn sm ghost", text: "حظر", onclick: async () => { await api("PUT", `/api/admin/devices/${x.id}`, { status: "blocked" }); route(); } }) : null,
          h("button", { class: "btn sm ghost", text: "تسمية", onclick: async () => { const nm = await U.promptBox("تسمية الجهاز", "اسم الجهاز", x.name, true); if (nm) { await api("PUT", `/api/admin/devices/${x.id}`, { name: nm }); route(); } } })),
          x.commands.length ? h("div", { class: "small muted", style: { marginTop: ".3rem" } },
            x.commands.slice(0, 3).map((c) => h("div", { text: `${c.label || c.command.slice(0, 30)} — ${({ queued: "بالانتظار", sent: "أُرسل", done: "تم", failed: "فشل" })[c.status]}` }))) : null)));
    }
    if (!d.devices.length) devBody.appendChild(h("tr", null, h("td", { colspan: 6, class: "empty", text: "ما اتصل أي جهاز لسه. اتبع الخطوات تحت، وبيظهر الجهاز هنا أول ما يتصل." })));

    // import
    const fp = U.filePicker("اختيار ملف البصمات", ".dat,.txt,.csv,.xlsx");
    const fileIn = fp.input;
    const order = select("order", [["dmy", "يوم/شهر/سنة"], ["mdy", "شهر/يوم/سنة"]], "dmy");
    const impOut = h("div");
    async function doImport(preview) {
      const f = await U.fileToB64(fileIn.files[0]);
      if (!f) return toast("اختر الملف أولًا", true);
      const r = await api("POST", "/api/admin/import/punches", { file: f, date_order: order.value, preview });
      clear(impOut).appendChild(h("div", null,
        h("p", null, `${r.rows} بصمة من ${dt(r.from)} إلى ${dt(r.to)}` + (r.skipped ? `، و${r.skipped} سطر ما انقرأ` : "") + (preview ? "" : `، أُضيف منها ${r.added} جديدة`)),
        r.unknown_pins.length ? h("p", { class: "chip warn", text: `أرقام بصمة غير مربوطة بموظف: ${r.unknown_pins.join("، ")}` }) : null,
        preview ? h("button", { class: "btn primary", text: "تأكيد الاستيراد", onclick: () => doImport(false) }) : null));
      if (!preview) toast("تم الاستيراد");
    }

    const tokenEl = h("span", { class: "copy", text: "••••••••••••" });
    let shown = false;
    const unBody = h("tbody");
    for (const u of d.unmapped) {
      unBody.appendChild(h("tr", null, h("td", { class: "num", text: u.pin }), h("td", { text: u.device_name || "—" }),
        h("td", { class: "num", text: u.n }), h("td", { class: "small tnum", text: dt(u.last) }),
        h("td", null, isSup() ? null : h("button", { class: "btn sm", text: "ربط بموظف", onclick: () => linkPin(u.pin) }))));
    }
    if (!d.unmapped.length) unBody.appendChild(h("tr", null, h("td", { colspan: 5, class: "muted", text: "كل البصمات مربوطة بموظفين" })));

    return h("div", null,
      head("جهاز البصمة", "الأجهزة المرتبطة، وطرق نقل البصمات للنظام"),
      h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["الجهاز", "الحالة", "الاتصال", "البصمات", "آخر بصمة", ""].map((t) => h("th", { text: t })))), devBody)),
      h("div", { class: "split", style: { marginTop: "1rem" } },
        h("section", { class: "panel" }, h("h2", { text: "الطريقة 1: ربط مباشر (مثل جسر و ZenHR)" }),
          h("p", { class: "small muted", text: "للأجهزة اللي فيها خيار Cloud Server Setting أو ADMS. الجهاز يرسل كل بصمة للنظام فورًا عن طريق الإنترنت، بدون كمبيوتر في المقهى." }),
          h("ol", { class: "steps small" },
            h("li", null, "وصّل الجهاز بالإنترنت (كيبل الراوتر أو واي فاي)."),
            h("li", null, "في الجهاز: القائمة ← COMM ← Cloud Server Setting."),
            h("li", null, "Server Mode: ", h("b", { text: "ADMS" }), " (لو موجود)."),
            h("li", null, "Enable Domain Name: ", h("b", { text: isDomain ? "ON" : "OFF" }), "، وServer Address: ", h("span", { class: "copy", text: host })),
            h("li", null, "Server Port: ", h("span", { class: "copy", text: String(d.adms_port) }), "، وHTTPS: OFF، وEnable Proxy: OFF."),
            h("li", null, "احفظ وانتظر دقيقة، بيظهر الجهاز فوق كـ \"ينتظر الاعتماد\". اضغط اعتماد وتبدأ البصمات توصل."),
            h("li", null, "تأكد إن ساعة الجهاز مضبوطة على توقيت الرياض."))),
        h("section", { class: "panel" }, h("h2", { text: "الطريقة 2: برنامج الجسر" }),
          h("p", { class: "small muted", text: "للأجهزة القديمة اللي ما فيها Cloud Server. برنامج صغير يشتغل على أي كمبيوتر في المقهى على نفس الشبكة، يقرأ البصمات من الجهاز ويرسلها للنظام كل 5 دقائق." }),
          d.bridge_token ? h("p", { class: "small" }, "رمز الجسر: ", tokenEl, " ",
            h("button", { class: "btn sm ghost", text: "إظهار", onclick: (ev) => { shown = !shown; tokenEl.textContent = shown ? d.bridge_token : "••••••••••••"; ev.currentTarget.textContent = shown ? "إخفاء" : "إظهار"; } }),
            h("button", { class: "btn sm ghost", text: "نسخ", onclick: async () => { await navigator.clipboard.writeText(d.bridge_token); toast("تم النسخ"); } }),
            h("button", { class: "btn sm ghost", text: "رمز جديد", onclick: async () => {
              if (!await U.confirmBox("رمز جديد", "الجسر الحالي بيتوقف لين تحط الرمز الجديد في bridge.ini", "إصدار رمز جديد")) return;
              await api("POST", "/api/admin/bridge-token/rotate"); route();
            } })) : h("p", { class: "small muted", text: "رمز الجسر يشوفه المالك فقط." }),
          h("p", { class: "small muted", text: d.last_bridge ? `آخر بصمات وصلت من الجسر: ${dt(d.last_bridge)}` : "ما وصل شي من الجسر لسه." }),
          h("p", { class: "small", text: "خطوات التشغيل موجودة في ملف دليل التشغيل (مجلد bridge)." }))),
      h("section", { class: "panel", style: { marginTop: "1rem" } }, h("h2", { text: "الطريقة 3: استيراد ملف" }),
        h("p", { class: "small muted", text: "نزّل البصمات من الجهاز على فلاش (ملف attlog.dat)، أو صدّرها من برنامج ZKTime أو ZKBio Time كـ Excel أو CSV. البصمات المكررة تُتجاهل تلقائيًا." }),
        h("div", { class: "btn-row" }, fp.el, field("ترتيب التاريخ في الملف", order),
          h("button", { class: "btn", style: { alignSelf: "end" }, text: "معاينة", onclick: () => doImport(true) })), impOut,
        d.last_import ? h("p", { class: "small muted", text: `آخر استيراد: ${dt(d.last_import)}` }) : null),
      h("section", { class: "panel", style: { marginTop: "1rem" } }, h("h2", { text: "أرقام بصمة غير مربوطة (آخر 60 يوم)" }),
        h("p", { class: "small muted", text: "بصمات وصلت لرقم مو مسجل لأي موظف. اربطه بالموظف الصحيح عشان تنحسب له." }),
        h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, ["رقم البصمة", "الاسم في الجهاز", "عدد البصمات", "آخر بصمة", ""].map((t) => h("th", { text: t })))), unBody))));
  }

  function linkPin(pin) {
    const sel = select("employee_id", empOptions());
    modal(`ربط رقم البصمة ${pin}`, field("الموظف", sel, "رقم البصمة الحالي للموظف بيتغير لهذا الرقم"), [{ label: "ربط", kind: "primary", run: async () => {
      await api("PUT", `/api/admin/employees/${sel.value}`, { device_pin: pin });
      await emps(true); toast("تم الربط"); route();
    } }, { label: "إلغاء" }]);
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
      lat.value = a.toFixed(6); lng.value = b.toFixed(6);
      note.textContent = "تم تحديد موقع المقهى. اضغط حفظ الإعدادات تحت.";
    });
    const p0 = point();
    map.show(p0 ? p0.lat : 24.7422, p0 ? p0.lng : 46.5719);   // Malfa, Samhaniya, until a point is set
    for (const el of [lat, lng, radius]) el.addEventListener("input", () => map.redraw());
    const here = h("button", { class: "btn sm", type: "button", text: "استخدم موقعي الحالي", onclick: () => {
      if (!window.isSecureContext || !navigator.geolocation) { note.textContent = "تحديد الموقع يحتاج فتح الداشبورد من رابط https"; return; }
      here.disabled = true; note.textContent = "نحدد موقعك…";
      navigator.geolocation.getCurrentPosition((pos) => {
        lat.value = pos.coords.latitude.toFixed(6); lng.value = pos.coords.longitude.toFixed(6);
        map.show(pos.coords.latitude, pos.coords.longitude);
        here.disabled = false;
        note.textContent = `تم تحديد الموقع بدقة ${Math.round(pos.coords.accuracy)} م. اضغط حفظ الإعدادات تحت.`;
      }, (err) => {
        here.disabled = false;
        note.textContent = err.code === 1 ? "اسمح للمتصفح بالوصول لموقعك وحاول مرة ثانية" : "ما قدرنا نحدد موقعك. حاول مرة ثانية";
      }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
    } });
    const recenter = h("button", { class: "btn sm ghost", type: "button", text: "رجّع الخريطة للمقهى", onclick: () => {
      const p = point(); if (p) map.show(p.lat, p.lng);
    } });
    return h("section", { class: "section" }, h("div", { class: "group-title", text: "البصمة من الجوال" }), h("div", { class: "grid" },
      h("div", { class: "field span-all" }, chk("mobile_punch", "اسمح للموظفين يبصمون دخول وخروج من جوالاتهم في موقع الموظفين", s.mobile_punch),
        h("span", { class: "hint", text: "البصمة تنحسب فقط إذا كان الموظف داخل الدائرة اللي تحددها حول المقهى. نقرأ موقعه لحظة البصمة بس، ووقت البصمة من السيرفر مو من جواله. تقدر توقفها لأي موظف من صفحة تعديل بياناته." })),
      h("div", { class: "field span-all zone-field" }, map.el,
        h("span", { class: "hint", text: "اضغط على الخريطة في مكان المقهى. الدائرة البرتقالية هي المنطقة اللي تنقبل فيها البصمة. اسحب الخريطة عشان تتحرك، واستخدم + و − للتكبير." }),
        h("div", { class: "btn-row" }, here, recenter), note),
      field("المسافة المسموحة (متر)", radius, "تكبر الدائرة وتصغر على الخريطة. 50 إلى 100 متر مناسبة لأغلب المحلات"),
      field("خط العرض", lat), field("خط الطول", lng)));
  }

  async function pageSettings() {
    S.meta = null;
    const m = await meta();
    const s = m.settings;
    const g = s.gosi;
    const owner = S.me.role === "owner";
    const num_ = (name, v, extra) => input(name, v, Object.assign({ type: "number", step: "1", inputmode: "numeric" }, extra || {}));
    const chk = (name, label, v) => h("label", { class: "check" }, h("input", { type: "checkbox", name, checked: !!v }), label);
    const form = h("form", null,
      owner ? null : h("p", { class: "group-note", text: "الإعدادات يعدلها المالك فقط. تقدر تشوفها هنا." }),
      h("fieldset", { disabled: !owner }, h("section", { class: "section" }, h("div", { class: "group-title", text: "المنشأة والدورة" }), h("div", { class: "grid" },
        field("اسم المنشأة بالعربي", input("company_name_ar", s.company_name_ar)), field("بالإنجليزي", input("company_name_en", s.company_name_en, { dir: "ltr" })),
        field("بداية دورة الحضور (يوم)", num_("cycle_start_day", s.cycle_start_day, { min: 1, max: 28 }), "21 تعني من 21 الشهر الماضي إلى 20 هذا الشهر"),
        field("يوم صرف الرواتب", num_("pay_day", s.pay_day, { min: 1, max: 31 })),
        field("قسمة أجر اليوم على", num_("day_divisor", s.day_divisor, { min: 28, max: 31 })),
        field("ساعات اليوم لحساب أجر الساعة", num_("std_daily_hours", s.std_daily_hours, { min: 4, max: 12 }), "أجر الساعة = أجر اليوم ÷ هذا الرقم (المادة 98: 8 ساعات)"),
        field("نهاية يوم العمل (ساعة)", num_("day_boundary_hour", s.day_boundary_hour, { min: 0, max: 8 }), "البصمات قبل هذه الساعة تنحسب لليوم السابق، عشان شفت الليل"))),
      h("section", { class: "section" }, h("div", { class: "group-title", text: "ساعات العمل النظامية" }), h("div", { class: "grid" },
        field("الحد اليومي (ساعة)", num_("daily_max_hours", s.daily_max_hours, { min: 6, max: 12, step: "0.5" }), "8 ساعات عمومًا، و9 للمطاعم والمقاهي بالقرار الوزاري 2836"),
        field("الحد الأسبوعي (ساعة)", num_("weekly_max_hours", s.weekly_max_hours, { min: 30, max: 60 }), "48 ساعة (المادة 98)"),
        field("الحد اليومي في رمضان للمسلمين", num_("ramadan_daily_hours", s.ramadan_daily_hours, { min: 4, max: 8 })),
        field("الحد الأسبوعي في رمضان", num_("ramadan_weekly_hours", s.ramadan_weekly_hours, { min: 20, max: 48 })),
        field("رمضان من", input("ramadan_start", s.ramadan_start, { type: "date" })), field("رمضان إلى", input("ramadan_end", s.ramadan_end, { type: "date" })),
        h("div", { class: "field span-all" }, chk("pay_structural_ot", "اصرف الساعات المجدولة فوق الحد أوفر تايم تلقائيًا (المادتين 98 و107)", s.pay_structural_ot),
          h("span", { class: "hint", text: "مثال: شفت الليل الخميس والجمعة لين 02:00 فيه 9.5 ساعة عمل بعد الاستراحة، والحد 9، فتنصرف نص ساعة أوفر تايم في كل يوم منها." })))),
      h("section", { class: "section" }, h("div", { class: "group-title", text: "التأخير والأوفر تايم" }), h("div", { class: "grid" },
        field("سماح التأخير (دقيقة)", num_("grace_late_minutes", s.grace_late_minutes), `إذا تأخر أكثر من ${s.grace_late_minutes} دقائق ينخصم كل التأخير`),
        field("سماح الخروج المبكر (دقيقة)", num_("grace_early_minutes", s.grace_early_minutes)),
        h("div", { class: "field" }, chk("late_deduction", "خصم دقائق التأخير", s.late_deduction), chk("early_leave_deduction", "خصم دقائق الخروج المبكر", s.early_leave_deduction)),
        h("div", { class: "field" }, chk("ot_rest_days", "كل ساعات يوم الراحة والإجازة الرسمية أوفر تايم (المادة 107)", s.ot_rest_days),
          chk("ot_after_shift", "احسب البقاء بعد نهاية الشفت أوفر تايم", s.ot_after_shift),
          chk("flexible_rest_day", "يوم الراحة مرن: إذا داوم يوم راحته وارتاح يوم ثاني في نفس الأسبوع (الأحد إلى السبت) ينحسب تبديل، وما ينحسب أوفر تايم إلا إذا داوم الأسبوع كامل", s.flexible_rest_day)),
        field("أقل مدة بعد الشفت تنحسب (دقيقة)", num_("ot_after_shift_min_minutes", s.ot_after_shift_min_minutes), "تشتغل فقط لو فعّلت الخيار اللي قبله"))),
      h("section", { class: "section" }, h("div", { class: "group-title", text: "الإجازات والتنبيهات" }), h("div", { class: "grid" },
        field("أيام الإجازة السنوية تنحسب", select("annual_leave_basis", [["calendar", "أيام تقويمية (كل الأيام)"], ["working", "أيام عمل فقط"]], s.annual_leave_basis),
          "طابقها مع عقودكم في قوى. الإجازات الرسمية ما تنحسب في الحالتين"),
        field("تنبيه الوثائق قبل (يوم)", num_("doc_alert_days", s.doc_alert_days)), field("تنبيه نهاية العقد قبل (يوم)", num_("contract_alert_days", s.contract_alert_days)),
        field("بداية احتساب الحضور", input("tracking_start", s.tracking_start, { type: "date" }), "قبل هذا التاريخ ما يُحسب غياب ولا تأخير. خله يوم بدء تشغيل النظام"))),
      h("section", { class: "section" }, h("div", { class: "group-title", text: "التأمينات الاجتماعية" }), h("div", { class: "grid" },
        field("المعاشات - النظام السابق %", input("g_legacy_pension", g.legacy_pension, { type: "number", step: "0.25" }), "على كل طرف"),
        field("ساند %", input("g_saned", g.saned, { type: "number", step: "0.25" }), "على كل طرف"),
        field("الأخطار المهنية %", input("g_hazards", g.hazards, { type: "number", step: "0.25" }), "على المنشأة فقط"),
        field("الحد الأعلى للأجر الخاضع", input("g_base_cap", g.base_cap, { type: "number" }))),
        h("p", { class: "group-note" },
          "النظام الجديد (لمن سُجل أول مرة من 3 يوليو 2024): المعاشات " + g.new_pension_schedule.map(([d, r]) => `${r}% من ${date(d)}`).join("، ") + ". تأكد من النسب في منصة التأمينات قبل كل سنة.")),
      mobilePunchSection(s, chk),
      h("section", { class: "section" }, h("div", { class: "group-title", text: "جهاز البصمة" }), h("div", { class: "grid" },
        h("div", { class: "field span-all" }, chk("adms_lock_ip", "اربط الجهاز بعنوان الإنترنت اللي اعتمدته", s.adms_lock_ip),
          h("span", { class: "hint", text: "لو وصلت بصمات من عنوان جديد تنتظر موافقتك في صفحة الجهاز بدل ما تنحسب مباشرة" })))),
      owner ? h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "submit", text: "حفظ الإعدادات" })) : null));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const d = formData(form);
      const body = { gosi: {} };
      for (const [k, v] of Object.entries(d)) {
        if (k.startsWith("g_")) body.gosi[k.slice(2)] = v;
        else body[k] = v;
      }
      try { await api("PUT", "/api/admin/settings", body); S.meta = null; toast("تم حفظ الإعدادات"); } catch (e) { toast(e.message, true); }
    });

    const [comp, ann, adm, log] = await Promise.all([api("GET", "/api/admin/compliance").catch(() => ({ checks: [] })),
      api("GET", "/api/admin/announcements").catch(() => ({ announcements: [] })),
      isSup() ? null : api("GET", "/api/admin/admins").catch(() => null), isSup() ? null : api("GET", "/api/admin/audit").catch(() => null)]);
    const compBox = h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "فحص الالتزام بنظام العمل" })));
    if (!comp.checks.length) compBox.appendChild(h("p", { class: "muted", text: "ما فيه ملاحظات." }));
    for (const c of comp.checks) {
      compBox.appendChild(h("div", { class: "alert-line" }, h("span", { class: "chip " + (c.level === "warn" ? "warn" : "info"), text: c.article ? `م ${c.article}` : "تنبيه" }),
        c.employee_id ? h("a", { href: `#/employees/${c.employee_id}`, text: c.text }) : h("span", { text: c.text })));
    }
    const annBox = h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "إعلانات للموظفين" }),
      isSup() ? null : h("button", { class: "btn sm", text: "إعلان جديد", onclick: () => {
        const f = h("div", null, field("العنوان", input("title", "")), field("النص", h("textarea", { name: "body" })));
        modal("إعلان جديد", f, [{ label: "نشر", kind: "primary", run: async () => { await api("POST", "/api/admin/announcements", formData(f)); route(); } }, { label: "إلغاء" }]);
      } })));
    if (!ann.announcements.length) annBox.appendChild(h("p", { class: "muted", text: "ما فيه إعلانات." }));
    for (const a of ann.announcements) {
      annBox.appendChild(h("div", { class: "alert-line" }, h("div", null, h("b", { text: a.title }), h("div", { class: "small muted", text: a.body || "" })),
        isSup() ? null : h("button", { class: "btn sm ghost", style: { marginInlineStart: "auto" }, text: "حذف", onclick: async () => { await api("DELETE", `/api/admin/announcements/${a.id}`); route(); } })));
    }
    const ROLE = { owner: "المالك", admin: "مدير", supervisor: "مشرف" };
    const admBox = h("section", { class: "panel" }, h("div", { class: "panel-head" }, h("h2", { text: "مستخدمي الداشبورد" }),
      h("div", { class: "btn-row" },
        h("button", { class: "btn sm", text: "تغيير كلمة مروري", onclick: () => {
          const f = h("div", null, field("الحالية", input("current", "", { type: "password", autocomplete: "current-password" })),
            field("الجديدة (10 أحرف على الأقل)", input("new", "", { type: "password", autocomplete: "new-password" })));
          modal("تغيير كلمة المرور", f, [{ label: "حفظ", kind: "primary", run: async () => { await api("POST", "/api/admin/password", formData(f)); toast("تم تغيير كلمة المرور"); } }, { label: "إلغاء" }]);
        } }),
        owner ? h("button", { class: "btn sm", text: "إضافة مستخدم", onclick: () => {
          const f = h("div", null, field("اسم المستخدم (إنجليزي)", input("username", "", { dir: "ltr", autocapitalize: "off" })), field("الاسم", input("name", "")),
            field("الصلاحية", select("role", [["supervisor", "مشرف: الحضور والجدول والطلبات، بدون رواتب ولا وثائق"], ["admin", "مدير: كل شي ما عدا الإعدادات والمستخدمين"]], "supervisor")));
          modal("إضافة مستخدم", f, [{ label: "إضافة", kind: "primary", run: async () => {
            const r = await api("POST", "/api/admin/admins", formData(f));
            modal("كلمة المرور المؤقتة", h("p", null, "أعطها للمستخدم، وبيُطلب منه تغييرها: ", h("span", { class: "copy", text: r.password })), [{ label: "تم", kind: "primary", run: () => { route(); } }]);
          } }, { label: "إلغاء" }]);
        } }) : null)));
    for (const a of (adm && adm.admins) || []) {
      admBox.appendChild(h("div", { class: "alert-line" }, h("b", { class: "num", text: a.username }), h("span", { text: a.name || "" }),
        h("span", { class: "chip " + (a.active ? "ok" : ""), text: a.active ? ROLE[a.role] || a.role : "موقوف" }),
        owner && a.id !== S.me.id ? h("div", { class: "btn-row", style: { marginInlineStart: "auto" } },
          a.active ? h("button", { class: "btn sm ghost", text: "كلمة مرور جديدة", onclick: async () => {
            if (!await U.confirmBox("كلمة مرور جديدة", `بتطلع لك كلمة مرور مؤقتة ترسلها لـ ${a.name || a.username}، والقديمة بتتوقف.`, "إصدار")) return;
            const x = await api("POST", `/api/admin/admins/${a.id}/reset-password`);
            const copyText = `داشبورد ملفى: ${location.origin}/admin\nاسم المستخدم: ${x.username}\nكلمة المرور المؤقتة: ${x.password}\nأول ما تدخل بيطلب منك تغييرها.`;
            modal(`دخول ${a.name || a.username}`, h("div", null, h("p", null, "اسم المستخدم: ", h("span", { class: "copy", text: x.username })), h("p", null, "كلمة المرور المؤقتة: ", h("span", { class: "copy", text: x.password })),
              h("p", { class: "small muted", text: "ما بتطلع مرة ثانية. أول ما يدخل بيطلب منه النظام يغيّرها." }),
              h("div", { class: "btn-row" }, h("a", { class: "btn primary", href: `https://wa.me/?text=${encodeURIComponent(copyText)}`, target: "_blank", rel: "noopener", text: "أرسلها له بالواتساب" }))), [{ label: "تم" }]);
          } }) : null,
          h("button", { class: "btn sm ghost", text: a.active ? "إيقاف" : "تفعيل",
            onclick: async () => { try { await api("POST", `/api/admin/admins/${a.id}/toggle`); route(); } catch (e) { toast(e.message, true); } } })) : null));
    }
    const signers = ((adm && adm.admins) || []).filter((a) => a.active && a.role !== "supervisor");
    if (!isSup() && adm) {
      const cur = S.meta.settings.payroll_approver || "";
      const sel = select("payroll_approver", [["", "بدون، اللي يجهّزه يعتمده"]].concat(signers.map((a) => [a.id, a.name || a.username])), cur, { disabled: !owner });
      sel.addEventListener("change", async () => {
        try { await api("PUT", "/api/admin/settings", { payroll_approver: sel.value || 0 }); S.meta = null; await meta(); toast("انحفظ"); }
        catch (e) { toast(e.message, true); sel.value = cur; }
      });
      admBox.appendChild(h("div", { class: "grid", style: { marginTop: "14px" } }, field("مين يوافق على مسير الرواتب", sel, "واحد يجهّز المسير ويرفعه، وهذا الشخص يوافق عليه. الطلبات الثانية يعتمدها أي مدير أو مالك.")));
    }
    const logBody = h("tbody");
    for (const l of ((log && log.log) || []).slice(0, 120)) {
      logBody.appendChild(h("tr", null, h("td", { class: "small tnum", text: dt(l.ts) }), h("td", { class: "small", text: l.actor }),
        h("td", { class: "small", text: l.action }), h("td", { class: "small muted", text: (l.details || "").slice(0, 120) })));
    }
    return h("div", null, head("الإعدادات", "قواعد الحساب مأخوذة من نظام العمل بعد تعديلات 19 فبراير 2025، وتقدر تعدلها حسب لائحتكم"),
      form, h("div", { class: "split", style: { marginTop: "1rem" } }, compBox, h("div", null, annBox, admBox)),
      log ? h("section", { class: "panel", style: { marginTop: "1rem" } }, h("h2", { text: "سجل العمليات" }),
        h("p", { class: "small muted", text: "كل تعديل في النظام يتسجل هنا: مين سواه ومتى." }),
        h("div", { class: "table-wrap", style: { maxHeight: "420px" } }, h("table", { "data-nocard": "1" }, h("thead", null, h("tr", null, ["الوقت", "المستخدم", "العملية", "التفاصيل"].map((t) => h("th", { text: t })))), logBody))) : null);
  }

  boot();
})();
