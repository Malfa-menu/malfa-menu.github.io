/* Malfa HR — employee site (Arabic / English), iPhone-style */
(function () {
  "use strict";
  const U = window.MalfaUI;
  const { h, api, toast, modal, field, input, select, formData, money, n, date, dayShort, time, hm, clear, icon, tile, chev } = U;

  const T = {
    staff: ["بوابة الموظفين", "Staff portal"], login_id: ["رقم الموظف", "Employee no."], id_ph: ["أو رقم الجوال", "or mobile number"],
    pin: ["الرمز", "PIN"], enter: ["دخول", "Sign in"], forgot: ["نسيت الرمز؟ اطلب رمز جديد من الإدارة.", "Forgot your PIN? Ask the manager for a new one."],
    newpin_title: ["اختر رمزك", "Choose your PIN"], newpin_sub: ["أول دخول: اختر رمز من 6 أرقام ما يعرفه غيرك.", "First sign-in: choose a 6-digit PIN only you know."],
    current_pin: ["الرمز الحالي", "Current PIN"], new_pin: ["الرمز الجديد", "New PIN"], save_pin: ["حفظ", "Save"],
    home: ["الرئيسية", "Home"], attendance: ["حضوري", "Attendance"], schedule: ["جدولي", "Schedule"], requests: ["طلباتي", "Requests"], account: ["حسابي", "Account"],
    hello: ["هلا {0}", "Hi {0}"], today_shift: ["شفت اليوم", "Today's shift"], no_shift: ["ما عندك دوام اليوم", "No shift today"],
    enjoy: ["يوم راحة، استمتع", "Day off. Enjoy it"], on_leave: ["أنت في إجازة اليوم", "You're on leave today"], holiday_today: ["إجازة رسمية", "Public holiday"],
    in: ["دخول", "In"], out: ["خروج", "Out"], worked: ["العمل", "Worked"], since: ["منذ {0}", "since {0}"],
    this_week: ["هذا الأسبوع", "This week"], off: ["راحة", "Off"], leave: ["إجازة", "Leave"],
    this_cycle: ["دورة الحضور", "Attendance cycle"], cycle_range: ["من {0} إلى {1}، والراتب ينزل {2}", "{0} to {1}, salary paid {2}"],
    present_days: ["أيام الحضور", "Days present"], late_total: ["التأخير", "Late"], ot_total: ["أوفر تايم", "Overtime"], absent_days: ["الغياب", "Absent"],
    leave_balance: ["رصيد الإجازة السنوية", "Annual leave balance"], days: ["يوم", "days"], announcements: ["إعلانات", "Announcements"],
    docs_alert: ["وثائق قربت تنتهي", "Documents expiring soon"], expired: ["منتهية", "Expired"], left_days: ["باقي {0} يوم", "{0} days left"],
    swap_incoming: ["عندك {0} طلب تبديل شفت من زميل", "{0} shift swap request(s) for you"], view: ["عرض", "View"],
    st_present: ["حاضر", "Present"], st_late: ["متأخر", "Late"], st_absent: ["غائب", "Absent"], st_not_in_yet: ["ما بصمت لسه", "Not clocked in"],
    st_upcoming: ["ما بدأ الدوام", "Not started"], st_in_progress: ["على رأس العمل", "On shift"], st_off: ["راحة", "Day off"],
    st_off_worked: ["داومت يوم راحتك", "Worked on day off"], st_holiday: ["إجازة رسمية", "Public holiday"], st_holiday_worked: ["داومت في إجازة رسمية", "Worked on holiday"],
    st_leave: ["إجازة", "Leave"], st_missing_punch: ["بصمة ناقصة", "Missing punch"], st_excused: ["غياب بعذر", "Excused"], st_not_employed: ["—", "—"], st_untracked: ["—", "—"],
    st_unscheduled: ["بدون جدول", "No schedule"], st_exempt: ["معفى من البصمة", "Exempt from punching"],
    prev: ["الدورة السابقة", "Previous cycle"], next: ["الدورة التالية", "Next cycle"], late_by: ["تأخير {0}", "Late {0}"], ot_by: ["أوفر تايم {0}", "OT {0}"],
    early_by: ["خروج مبكر {0}", "Left early {0}"],
    missing_note: ["عندك بصمة ناقصة. اضغط على اليوم وأرسل طلب تصحيح.", "You have a missing punch. Tap the day to send a correction."],
    request_swap: ["تبديل", "Swap"], swap_with: ["تبديل {0}", "Swap {0}"], colleague: ["الزميل", "Colleague"], note: ["ملاحظة", "Note"],
    send: ["إرسال", "Send"], cancel: ["إلغاء", "Cancel"], close: ["إغلاق", "Close"], sent: ["تم إرسال الطلب", "Request sent"],
    new_leave: ["طلب إجازة", "Leave"], new_advance: ["طلب سلفة", "Advance"], new_swap: ["تبديل شفت", "Swap shift"], payslip_q: ["قسيمة الراتب", "Payslip"],
    leave_title: ["طلب إجازة", "Request leave"], advance_title: ["طلب سلفة", "Request an advance"],
    type: ["النوع", "Type"], from: ["من", "From"], to: ["إلى", "To"], reason: ["السبب", "Reason"], optional: ["اختياري", "Optional"],
    attach_report: ["إرفاق التقرير الطبي", "Attach the medical report"], attach_file: ["إرفاق ملف", "Attach a file"],
    sick_hint: ["التقرير الطبي مطلوب للإجازة المرضية. تقدر تصوره بالكاميرا.", "A medical report is required for sick leave. You can take a photo."],
    amount: ["المبلغ", "Amount"], months: ["السداد على", "Repay over"], months_n: ["{0} أشهر", "{0} months"], month_1: ["شهر واحد", "1 month"], month_2: ["شهرين", "2 months"],
    months_11: ["{0} شهر", "{0} months"],
    consent: ["أوافق على حسم الأقساط من راتبي", "Deduct the installments from my salary"],
    consent_hint: ["النظام يشترط موافقتك الخطية على الحسم (المادة 92)", "Required by the Labor Law (Art. 92)"],
    inst_preview: ["القسط الشهري تقريبًا {0} ر.س", "Monthly installment about SAR {0}"],
    my_leaves: ["الإجازات", "Leave"], my_advances: ["السلف", "Advances"], my_swaps: ["التبديل", "Swaps"], my_fixes: ["التصحيح", "Fixes"], none: ["ما فيه شي", "Nothing yet"],
    rq_pending: ["قيد المراجعة", "Pending"], rq_approved: ["مقبول", "Approved"], rq_rejected: ["مرفوض", "Rejected"], rq_cancelled: ["ملغي", "Cancelled"],
    rq_paid_off: ["مسددة", "Repaid"], rq_pending_colleague: ["بانتظار الزميل", "Waiting for colleague"], rq_pending_admin: ["بانتظار الإدارة", "Waiting for manager"],
    rq_declined: ["رفضه الزميل", "Declined"], accept: ["موافق", "Accept"], decline: ["رفض", "Decline"], remaining: ["المتبقي {0}", "Remaining {0}"],
    installment: ["القسط {0}", "Installment {0}"], with_: ["مع {0}", "with {0}"], asks_you: ["{0} يبي يبدّل معك", "{0} wants to swap with you"],
    cancel_req: ["إلغاء الطلب", "Cancel request"], cancel_q: ["تلغي الطلب؟", "Cancel this request?"], keep: ["لا", "Keep it"],
    payslips: ["قسائم الراتب", "Payslips"], documents: ["وثائقي", "My documents"], change_pin: ["تغيير الرمز", "Change PIN"],
    language: ["اللغة", "Language"], lang_name: ["العربية", "English"], switch_to: ["English", "العربية"], logout: ["تسجيل الخروج", "Sign out"],
    net: ["صافي الراتب", "Net pay"], print: ["طباعة", "Print"], earnings: ["المستحقات", "Earnings"], deductions_t: ["الحسميات", "Deductions"],
    total_earn: ["مجموع المستحقات", "Total earnings"], total_ded: ["مجموع الحسميات", "Total deductions"], salary_of: ["راتب {0}", "{0} salary"],
    basic: ["الأساسي", "Basic"], housing: ["بدل السكن", "Housing"], transport: ["بدل النقل", "Transport"], other: ["بدلات أخرى", "Other allowances"],
    earned: ["المستحق عن {0} يوم", "Earned for {0} days"], earned_plain: ["المستحق لهذه الدورة", "Earned this cycle"], ot_plain: ["أوفر تايم", "Overtime"],
    absent_plain: ["غياب", "Absence"], late_plain: ["تأخير وخروج مبكر", "Late / early leave"], ot_line: ["أوفر تايم ({0})", "Overtime ({0})"], absent_line: ["غياب ({0} يوم)", "Absence ({0} days)"],
    late_line: ["تأخير وخروج مبكر ({0})", "Late / early leave ({0})"], unpaid_line: ["إجازة بدون أجر", "Unpaid leave"], sick_line: ["إجازة مرضية", "Sick leave"],
    advance_line: ["قسط سلفة", "Advance installment"], gosi_line: ["التأمينات الاجتماعية", "GOSI"], addition: ["إضافة: {0}", "Addition: {0}"],
    deduction: ["حسم: {0}", "Deduction: {0}"], no_payslips: ["ما فيه قسائم منشورة لسه", "No payslips yet"], no_docs: ["ما فيه وثائق مسجلة", "No documents on file"],
    expiry: ["تنتهي {0}", "Expires {0}"], file: ["الملف", "File"], pin_saved: ["تم حفظ الرمز", "PIN saved"], period: ["الفترة", "Period"], paid_on: ["الصرف", "Paid"],
    sar: ["ر.س", "SAR"], employee_no: ["رقم الموظف {0}", "Employee no. {0}"], net_error: ["تعذر الاتصال بالخادم", "Can't reach the server"],
    swap_hint: ["اضغط تبديل على أي يوم قادم، وإذا وافق زميلك تعتمده الإدارة", "Tap Swap on an upcoming day. Once your colleague accepts, the manager approves"],
    same_shift: ["نفس شفتك", "same shift"], balance_note: ["المتاح الآن، ويزيد كل يوم", "Available now, grows daily"], ok: ["تم", "OK"],
    day_off_short: ["راحة", "Off"], gross: ["إجمالي الراتب", "Gross salary"],
    fix_title: ["تصحيح {0}", "Fix {0}"], fix_kind: ["وش صار؟", "What happened?"], fix_in: ["نسيت أبصم دخول", "I forgot to punch in"],
    fix_out: ["نسيت أبصم خروج", "I forgot to punch out"], fix_excuse: ["عندي عذر للغياب أو التأخير", "I have an excuse for absence or lateness"],
    fix_time: ["الوقت الصحيح", "Actual time"], fix_hint: ["الإدارة تراجع الطلب، ولو انقبل يتعدل حضورك وراتبك.", "The manager reviews it. If accepted, your attendance and pay are corrected."],
    fix_req: ["طلب تصحيح", "Request a fix"], fix_sent: ["أرسلت طلب تصحيح لهذا اليوم", "You sent a fix for this day"],
    my_fixes_title: ["طلبات التصحيح", "Correction requests"], k_missing_in: ["بصمة دخول", "Punch in"], k_missing_out: ["بصمة خروج", "Punch out"], k_excuse: ["عذر", "Excuse"],
    day_details: ["تفاصيل اليوم", "Day details"], punches: ["البصمات", "Punches"], no_punches: ["ما فيه بصمات", "No punches"],
    salary_cert: ["تعريف بالراتب", "Salary certificate"], salary_cert_sub: ["للبنك أو السفارة، جاهز للطباعة", "For a bank or embassy, ready to print"],
    privacy_title: ["خصوصية بياناتك", "Your data and privacy"], privacy_ok: ["فهمت، متابعة", "Got it, continue"],
    a2hs: ["أضف ملفى للشاشة الرئيسية: اضغط مشاركة ثم \"إضافة إلى الشاشة الرئيسية\"", "Add Malfa to your Home Screen: tap Share, then \"Add to Home Screen\""],
    days_n: ["{0} يوم", "{0} days"], after_leave: ["رصيدك بعدها {0} يوم", "Balance after: {0} days"], over_balance: ["أكثر من رصيدك ({0} يوم)", "More than your balance ({0} days)"],
    end_before: ["تاريخ النهاية قبل البداية", "The end date is before the start date"], hours_left: ["باقي {0}", "{0} to go"],
    mp_title: ["البصمة من الجوال", "Punch from your phone"], mp_in: ["بصمة دخول", "Punch in"], mp_out: ["بصمة خروج", "Punch out"],
    mp_hint: ["لازم تكون في المقهى. نتحقق من موقعك وقت البصمة بس، وما نتابعه.", "You need to be at the café. We check your location only when you punch, never in between."],
    mp_last: ["آخر بصمة {0}", "Last punch {0}"], mp_locating: ["نحدد موقعك…", "Finding your location…"], mp_sending: ["نسجل بصمتك…", "Saving your punch…"],
    mp_done_in: ["تم تسجيل دخولك {0}", "Punched in at {0}"], mp_done_out: ["تم تسجيل خروجك {0}", "Punched out at {0}"],
    mp_denied: ["اسمح للموقع بالوصول لموقعك: من إعدادات المتصفح أو الجوال، ثم حاول مرة ثانية", "Allow location for this site in your browser or phone settings, then try again"],
    mp_unavail: ["ما قدرنا نحدد موقعك. شغّل الموقع (GPS) وحاول مرة ثانية", "We couldn't get your location. Turn on Location (GPS) and try again"],
    mp_timeout: ["تحديد الموقع أخذ وقت طويل. حاول مرة ثانية قرب الباب أو الشباك", "Getting your location took too long. Try again near a door or window"],
    mp_insecure: ["البصمة تحتاج الرابط الآمن. افتح الموقع من {0}", "Punching needs the secure link. Open {0}"],
    mp_from_phone: ["من الجوال", "from phone"],
    mp_how: ["طريقة تفعيل الموقع", "How to turn on location"],
    hs_title: ["خلّ ملفى على شاشتك الرئيسية", "Put Malfa on your home screen"],
    hs_sub: ["تفتحها مثل التطبيق وتبصم بضغطة. أول مرة تفتحها من الأيقونة تدخل رقمك ورمزك مرة وحدة، وبعدها تبقى داخل.",
             "Open it like an app and punch in one tap. The first time you open it from the icon, sign in once; after that you stay signed in."],
    hs_ios: [["اضغط زر المشاركة في Safari (المربع اللي فيه سهم لفوق).", "اختر \"إضافة إلى الشاشة الرئيسية\".", "اضغط \"إضافة\"."],
             ["Tap Share in Safari (the square with an arrow).", "Choose \"Add to Home Screen\".", "Tap \"Add\"."]],
    hs_android: [["اضغط ⋮ فوق في كروم.", "اختر \"إضافة إلى الشاشة الرئيسية\" أو \"تثبيت التطبيق\".", "اضغط \"إضافة\"."],
                 ["Tap ⋮ at the top of Chrome.", "Choose \"Add to Home screen\" or \"Install app\".", "Tap \"Add\"."]],
    hs_install: ["أضفها الحين", "Add it now"], hs_done: ["تم، لا تذكرني", "Done, don't remind me"],
    mp_ok: ["الموقع مسموح، تقدر تبصم", "Location is allowed, you can punch"],
    mp_blocked: ["الجوال رافض يعطي الموقع لهذي الصفحة، فالبصمة ما راح تشتغل لين تفعّله", "Your phone is blocking location for this page, so punching won't work until you allow it"],
    mp_ios: [["الإعدادات ← الخصوصية والأمان ← خدمات الموقع: تأكد إنها شغالة.",
              "في نفس الصفحة انزل لـ \"مواقع Safari\" واختر \"أثناء استخدام التطبيق\"، وفعّل \"الموقع الدقيق\".",
              "الإعدادات ← التطبيقات ← Safari ← الموقع: اختر \"اسأل\" أو \"السماح\".",
              "في Safari على هذي الصفحة: اضغط زر إعدادات الصفحة جنب الرابط ← إعدادات موقع الويب ← الموقع ← السماح.",
              "حدّث الصفحة واضغط البصمة مرة ثانية، وإذا سألك وافق."],
             ["Settings → Privacy & Security → Location Services: make sure it is on.",
              "On the same screen, open \"Safari Websites\", choose \"While Using the App\" and turn on \"Precise Location\".",
              "Settings → Apps → Safari → Location: choose \"Ask\" or \"Allow\".",
              "In Safari on this page: tap the page settings button next to the address → Website Settings → Location → Allow.",
              "Reload the page and tap the punch button again; allow it if asked."]],
    mp_android: [["اسحب من أعلى الشاشة وشغّل \"الموقع\".",
                  "في كروم اضغط على الأيقونة جنب الرابط ← الأذونات ← الموقع ← السماح.",
                  "حدّث الصفحة واضغط البصمة مرة ثانية، وإذا سألك وافق."],
                 ["Swipe down from the top of the screen and turn on Location.",
                  "In Chrome, tap the icon next to the address → Permissions → Location → Allow.",
                  "Reload the page and tap the punch button again; allow it if asked."]],
  };
  let lang = localStorage.getItem("mhr_lang") || "ar";
  const t = (k, ...a) => { let s = (T[k] || [k, k])[lang === "en" ? 1 : 0]; a.forEach((v, i) => { s = s.replace(`{${i}}`, v); }); return s; };
  const SEP = () => (lang === "en" ? ", " : "، ");
  const pick = (ar, en) => (lang === "en" ? (en || ar) : (ar || en));
  const errText = (m) => { const p = String(m).split(" | "); return p.length > 1 ? (lang === "en" ? p[1] : p[0]) : m; };
  const daysLabel = (k) => (lang === "en" ? `${n(k)} ${k === 1 ? "day" : "days"}` : k === 1 ? "يوم واحد" : k === 2 ? "يومين" : k >= 3 && k <= 10 ? `${k} أيام` : `${n(k)} يوم`);
  const monthsLabel = (x) => (x === 1 ? t("month_1") : x === 2 ? t("month_2") : x <= 10 ? t("months_n", x) : t("months_11", x));
  function applyLang() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "en" ? "ltr" : "rtl";
    document.title = lang === "en" ? "Malfa: Staff" : "ملفى: بوابة الموظفين";
    U.netError = t("net_error"); U.cancelLabel = t("cancel"); U.okLabel = t("ok"); U.closeLabel = t("close");
    U.reqLabel = lang === "en" ? "Required" : "مطلوب"; U.optLabel = t("optional");
    U.errText = errText;
  }
  applyLang();
  const say = (e) => toast(errText(e.message), true);
  const typeName = (k) => (S.types && S.types[k] ? pick(S.types[k].ar, S.types[k].en) : k);

  const root = document.getElementById("app");
  const S = { me: null, types: null, balance: null };
  U.onAuthError = (err) => { if (err.status === 401) { S.me = null; renderLogin(); } };

  async function setLang(l) {
    lang = l; localStorage.setItem("mhr_lang", l); applyLang();
    if (S.me) { api("POST", "/api/portal/lang", { lang: l }).catch(() => {}); shell(); route(); } else renderLogin();
  }
  const ST_CLS = { present: "ok", in_progress: "ok", late: "warn", absent: "bad", not_in_yet: "warn", missing_punch: "warn", off_worked: "info",
    holiday_worked: "info", leave: "info", holiday: "adobe", unscheduled: "warn" };
  function stKey(r) { return r.flags && r.flags.includes("missing_punch") && r.status !== "missing_punch" ? "missing_punch" : r.status; }
  function stChip(r) {
    const key = stKey(r);
    return h("span", { class: "chip " + (ST_CLS[key] || ""), text: key === "leave" ? typeName(r.leave_type) : t("st_" + key) });
  }
  const rqChip = (s) => h("span", { class: "chip " + ({ approved: "ok", paid_off: "ok", rejected: "bad", declined: "bad" }[s] || (s.startsWith("pending") ? "warn" : "")), text: t("rq_" + s) });
  const row = (attrs, ...kids) => {
    const a = Object.assign({}, attrs || {});
    const cls = a.cls; delete a.cls;
    a.class = "row" + (a.href || a.onclick ? " link" : "") + (cls ? " " + cls : "");
    return h(a.href ? "a" : "div", a, kids);
  };
  const main = (title, sub) => h("div", { class: "main" }, h("div", { text: title }), sub ? h("div", { class: "s", text: sub }) : null);
  const sec = (label, extra) => h("div", { class: "sec" }, h("span", { text: label }), extra || null);
  const hhmm = (s) => time("x " + s);
  const gap = (px) => h("div", { style: { height: (px || 18) + "px" } });
  const stat = (label, val, ic, color) => h("div", { class: "stat" }, h("div", { class: "top", style: { color } }, icon(ic), h("span", { text: label })), h("b", { text: val }));
  const cancelBtn = (onYes, label) => h("button", { class: "btn sm ghost", type: "button", text: t("cancel"), onclick: async (ev) => {
    ev.stopPropagation();
    if (!await U.confirmBox(t("cancel_q"), label || "", t("cancel_req"), true)) return;
    try { await onYes(); toast(t("ok")); route(); } catch (e) { say(e); }
  } });

  // ---------------------------------------------------------------- login
  function loginShell(...kids) {
    const langBtn = h("button", { class: "btn sm langbtn", type: "button", text: t("switch_to"), onclick: () => setLang(lang === "en" ? "ar" : "en") });
    clear(root).appendChild(h("div", { class: "login-p" }, h("div", { class: "salwa", "aria-hidden": "true" }), langBtn, h("div", { class: "box" }, kids)));
  }
  function renderLogin() {
    const id = input("login", "", { autocomplete: "username", inputmode: "numeric", dir: "ltr", placeholder: t("id_ph"), required: true });
    const pin = input("pin", "", { type: "password", inputmode: "numeric", autocomplete: "current-password", maxlength: 6, class: "pin", placeholder: "••••••", required: true });
    const err = h("div", { class: "err", role: "alert" });
    const btn = h("button", { class: "btn primary block", type: "submit", text: t("enter") });
    const form = h("form", null, h("div", { class: "grid" }, field(t("login_id"), id), field(t("pin"), pin)), err, btn,
      h("p", { class: "foot", style: { textAlign: "center" }, text: t("forgot") }));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault(); err.textContent = ""; btn.disabled = true;
      try {
        const r = await api("POST", "/api/portal/login", { login: id.value, pin: pin.value });
        if (r.lang && r.lang !== lang && !localStorage.getItem("mhr_lang")) { lang = r.lang; applyLang(); }
        boot();
      } catch (e) { err.textContent = errText(e.message); btn.disabled = false; }
    });
    loginShell(h("h1", { class: "sr-only", text: lang === "en" ? "Malfa staff portal" : "ملفى: بوابة الموظفين" }),
      h("img", { class: "login-logo", src: "/static/shared/brand/malfa-logo-primary-white.svg", alt: "ملفى Coffee House Samhaniya" }),
      h("p", { class: "lead-text", text: t("staff") }), form);
    id.focus();
  }
  function renderNewPin() {
    const cur = input("current", "", { type: "password", inputmode: "numeric", maxlength: 6, class: "pin", placeholder: "••••••" });
    const nw = input("new", "", { type: "password", inputmode: "numeric", maxlength: 6, class: "pin", placeholder: "••••••", autocomplete: "new-password" });
    const err = h("div", { class: "err", role: "alert" });
    const form = h("form", null, h("div", { class: "grid" }, field(t("current_pin"), cur), field(t("new_pin"), nw)), err,
      h("button", { class: "btn primary block", type: "submit", text: t("save_pin") }));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try { await api("POST", "/api/portal/pin", { current: cur.value, new: nw.value }); toast(t("pin_saved")); boot(); }
      catch (e) { err.textContent = errText(e.message); }
    });
    loginShell(h("div", { class: "appicon" }, icon("lock")), h("h1", { text: t("newpin_title") }), h("p", { class: "lead-text", text: t("newpin_sub") }), form);
  }

  // Personal Data Protection Law: tell staff what is kept and why, once.
  function renderPrivacy() {
    const ar = [
      "نحفظ في هذا النظام: بياناتك الأساسية، بصمات الحضور والانصراف، الجدول، الإجازات والسلف، الراتب والقسائم، ووثائقك مثل الإقامة والشهادة الصحية.",
      "نستخدمها فقط لحساب الحضور والراتب، وللالتزام بنظام العمل والتأمينات وأنظمة البلدية.",
      "يطلع عليها مالك المنشأة ومن يفوضه فقط، وكل اطلاع على الملفات يتسجل.",
      "بصمة الإصبع نفسها تبقى في الجهاز، والنظام يستلم وقت البصمة ورقمك فقط.",
      "تقدر تطلب نسخة من بياناتك أو تصحيحها من الإدارة في أي وقت.",
    ];
    const en = [
      "We keep: your basic details, clock-in and clock-out times, schedule, leave and advances, salary and payslips, and documents such as your iqama and health certificate.",
      "They are used only for attendance and payroll, and to meet Labor Law, GOSI and municipality requirements.",
      "Only the owner and people they authorize can see them, and every file view is logged.",
      "Your fingerprint stays on the device. The system only receives the punch time and your number.",
      "You can ask the manager for a copy of your data or to correct it at any time.",
    ];
    const btn = h("button", { class: "btn primary block", type: "button", text: t("privacy_ok"), onclick: async () => {
      btn.disabled = true;
      try { await api("POST", "/api/portal/privacy-ack"); S.me.privacy_ack = true; boot(); } catch (e) { say(e); btn.disabled = false; }
    } });
    clear(root).appendChild(h("div", { class: "privacy" }, h("div", { class: "appicon", style: { marginBottom: "16px" } }, icon("lock")),
      h("h1", { text: t("privacy_title") }), h("ul", null, (lang === "en" ? en : ar).map((x) => h("li", { text: x }))), gap(10), btn));
  }

  async function boot() {
    try { S.me = await api("GET", "/api/portal/me"); } catch (e) { return renderLogin(); }
    if (!localStorage.getItem("mhr_lang") && S.me.lang !== lang) { lang = S.me.lang; applyLang(); }
    if (S.me.must_change_pin) return renderNewPin();
    if (!S.me.privacy_ack) return renderPrivacy();
    if (!S.types) S.types = (await api("GET", "/api/portal/leave-types")).types;
    shell();
    route();
  }

  // ---------------------------------------------------------------- shell
  const TABS = [["home", "house"], ["attendance", "clock"], ["schedule", "calendar"], ["requests", "tray"], ["account", "person"]];
  let mainEl, tabEl, navEl, navTitle, navLead;
  function shell() {
    clear(root);
    navTitle = h("span", { class: "t" });
    navLead = h("span", { class: "lead" });
    navEl = h("header", { class: "navbar no-print" }, navLead, navTitle,
      h("span", { class: "trail" }, h("button", { class: "navbtn", type: "button", "aria-label": t("language"), onclick: () => setLang(lang === "en" ? "ar" : "en") },
        icon("globe"), h("span", { text: lang === "en" ? "ع" : "EN" }))));
    mainEl = h("main", { class: "wrap", id: "main" });
    tabEl = h("nav", { class: "tabbar no-print", "aria-label": "menu" });
    for (const [k, ic] of TABS) tabEl.appendChild(h("a", { href: k === "home" ? "#/" : `#/${k}` }, icon(ic), h("span", { text: t(k) })));
    root.append(navEl, mainEl, tabEl);
  }
  window.addEventListener("scroll", () => { if (navEl) navEl.classList.toggle("scrolled", window.scrollY > 30); }, { passive: true });
  window.addEventListener("hashchange", () => route());

  function page(title, subtitle, ...kids) {
    navTitle.textContent = title;
    return h("div", null, h("h1", { class: "large", text: title }), subtitle ? h("p", { class: "subtitle", text: subtitle }) : gap(14), kids);
  }
  function backTo(href, label) {
    clear(navLead).appendChild(h("a", { class: "navbtn", href }, icon("chev", "ico back"), h("span", { text: label })));
  }

  let routeSeq = 0;
  async function route() {
    if (!S.me || !mainEl) return;
    const seq = ++routeSeq;
    const parts = (location.hash || "#/").split("?")[0].slice(2).split("/");
    const tab = { payslips: "account", documents: "account", more: "account" }[parts[0]] || parts[0] || "home";
    tabEl.querySelectorAll("a").forEach((a, i) => { if (TABS[i][0] === tab) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    clear(navLead);
    if (tab === "home") navLead.appendChild(U.mark("nav-mark", "ملفى"));
    if (!mainEl.firstChild) mainEl.appendChild(h("div", { class: "loading" }));
    mainEl.style.opacity = ".55";
    try {
      const fn = { "": pHome, attendance: pAttendance, schedule: pSchedule, requests: pRequests, account: pAccount, more: pAccount,
        payslips: parts[1] ? pPayslip : pPayslips, documents: pDocuments }[parts[0]] || pHome;
      const view = await fn(parts[1]);
      if (seq !== routeSeq) return;
      mainEl.style.opacity = "";
      clear(mainEl).appendChild(view);
      window.scrollTo(0, 0);
      navEl.classList.remove("scrolled");
    } catch (e) {
      if (seq !== routeSeq || e.status === 401) return;
      mainEl.style.opacity = "";
      clear(mainEl).appendChild(h("div", { class: "empty" }, h("p", { text: errText(e.message) }), h("button", { class: "btn", text: lang === "en" ? "Try again" : "إعادة المحاولة", onclick: route })));
    }
  }

  // ----------------------------------------------------------------- home
  function a2hsHint() {
    const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
    const standalone = window.navigator.standalone || window.matchMedia("(display-mode: standalone)").matches;
    let seen = false;
    try { seen = localStorage.getItem("mhr_a2hs") === "1"; } catch (e) { seen = true; }
    if (!ios || standalone || seen) return null;
    const box = h("div", { class: "a2hs" }, icon("share"), h("span", { text: t("a2hs") }),
      h("button", { class: "btn sm ghost x", type: "button", "aria-label": t("close"), text: "×", onclick: () => { try { localStorage.setItem("mhr_a2hs", "1"); } catch (e) { /* private mode */ } box.remove(); } }));
    return box;
  }

  async function pHome() {
    const d = await api("GET", "/api/portal/home");
    S.balance = d.leave.balance;
    const r = d.today, u0 = d.upcoming[0];
    const first = pick(S.me.name_ar, S.me.name_en).split(" ")[0];
    let g = "g-blue", big = "", sub = "", pill = null;
    if (u0 && u0.leave) { g = "g-teal"; big = t("on_leave"); sub = typeName(u0.leave); }
    else if (u0 && u0.holiday) { g = "g-purple"; big = t("holiday_today"); sub = u0.holiday; }
    else if (u0 && u0.shift) {
      big = `${hhmm(u0.start)} – ${hhmm(u0.end)}`; sub = pick(u0.shift.name, u0.shift.name_en);
      const key = r ? stKey(r) : "upcoming";
      g = { present: "g-green", in_progress: "g-green", late: "g-orange", absent: "g-red", missing_punch: "g-orange" }[key] || "g-blue";
      let live = "";
      if (key === "in_progress" && r.in) {
        const mins = Math.max(0, Math.round((Date.now() - new Date(r.in.replace(" ", "T"))) / 60000));
        live = `${t("st_in_progress")} ${t("since", time(r.in))} (${hm(mins)})`;
      }
      pill = h("span", { class: "pill" }, h("span", { class: "dot" }), live || t("st_" + key), r && r.late ? SEP() + t("late_by", hm(r.late)) : "");
    } else { g = "g-purple"; big = t("no_shift"); sub = t("enjoy"); }
    const widget = h("section", { class: "widget " + g }, h("div", { class: "salwa", "aria-hidden": "true" }),
      h("div", { class: "lbl" }, h("span", { text: t("today_shift") }), h("span", { text: U.dayName(d.date, true) })),
      h("div", { class: "time", text: big }), h("div", { class: "sub", text: sub }), pill,
      r && r.in ? h("div", { class: "punches" },
        h("div", null, h("span", { text: t("in") }), h("b", { text: time(r.in) })),
        h("div", null, h("span", { text: t("out") }), h("b", { text: r.out ? time(r.out) : "—" })),
        h("div", null, h("span", { text: t("worked") }), h("b", { text: r.worked ? hm(r.worked) : "—" }))) : null);

    const punchCard = d.mobile_punch && d.mobile_punch.enabled ? mobilePunchCard(d.mobile_punch) : null;
    const act = (label, ic, color, fn) => h("button", { type: "button", onclick: fn }, h("span", { class: "circ", style: { background: color } }, icon(ic)), h("span", { text: label }));
    const actions = h("div", { class: "actions" },
      act(t("new_leave"), "leaf", "var(--green)", leaveForm),
      act(t("new_advance"), "money", "var(--orange)", advanceForm),
      act(t("new_swap"), "swap", "var(--indigo)", () => { location.hash = "#/schedule"; }),
      act(t("payslip_q"), "doc", "var(--blue)", () => { location.hash = "#/payslips"; }));

    const week = h("div", { class: "week" });
    d.upcoming.forEach((u, i) => {
      const mark = u.leave ? [h("i", { style: { background: "var(--teal)" } }), t("leave")] :
        u.shift ? [h("i", { style: { background: u.shift.color } }), hhmm(u.start).replace(":00", "")] : [t("day_off_short")];
      week.appendChild(h("div", { class: "d" + (i === 0 ? " today" : "") }, h("span", { text: U.dayName(u.date) }),
        h("span", { class: "n", text: U.parseD(u.date).getDate() }), h("span", { class: "m" }, mark)));
    });
    const sm = d.cycle.summary;
    const docs = d.documents.length ? [sec(t("docs_alert")), h("div", { class: "list" }, d.documents.map((x) =>
      row({ href: "#/documents", cls: "with-tile" }, tile("doc", x.days_left < 0 ? "var(--red)" : "var(--orange)"),
        main(lang === "en" ? x.type.replace("_", " ") : x.type_ar, x.days_left < 0 ? t("expired") : t("left_days", x.days_left)), chev())))] : [];
    const ann = d.announcements.length ? [sec(t("announcements")), h("div", { class: "list" }, d.announcements.map((a) =>
      row({ cls: "with-tile" }, tile("bell", "var(--red)"), main(a.title, a.body))))] : [];
    return page(t("hello", first), date(d.date, { weekday: "long", day: "numeric", month: "long" }),
      punchCard,
      homeScreenCard(),
      widget,
      d.incoming_swaps ? h("div", { class: "banner" }, icon("swap"), h("span", { text: t("swap_incoming", d.incoming_swaps) }), h("a", { href: "#/requests?tab=swaps", text: t("view") })) : null,
      sm.missing_punch ? h("div", { class: "banner" }, icon("alert"), h("span", { text: t("missing_note") }), h("a", { href: "#/attendance", text: t("view") })) : null,
      actions,
      sec(t("this_week")), week,
      sec(t("this_cycle")),
      h("div", { class: "stats" },
        stat(t("present_days"), sm.present, "check", "var(--green)"), stat(t("absent_days"), sm.absent, "alert", "var(--red)"),
        stat(t("late_total"), hm(sm.late), "clock", "var(--orange)"), stat(t("ot_total"), hm(sm.ot + (sm.excess || 0)), "plus", "var(--blue)")),
      h("p", { class: "foot", text: t("cycle_range", date(d.cycle.start), date(d.cycle.end), date(d.cycle.pay_date)) }),
      sec(t("leave_balance")),
      h("div", { class: "list" }, row({ onclick: leaveForm, cls: "with-tile" }, tile("leaf", "var(--green)"),
        main(`${n(Math.floor(d.leave.balance * 2) / 2)} ${t("days")}`, t("balance_note")), h("span", { class: "val", text: t("new_leave") }), chev())),
      docs, ann, a2hsHint());
  }

  // Once, until dismissed: how to keep the site as an app icon. Hidden when already opened from the icon.
  let installEvent = null;
  window.addEventListener("beforeinstallprompt", (ev) => { ev.preventDefault(); installEvent = ev; });
  function homeScreenCard() {
    const standalone = (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone;
    let dismissed = false;
    try { dismissed = localStorage.getItem("mhr_hs_done") === "1"; } catch (e) { /* storage off */ }
    if (standalone || dismissed) return null;
    const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const steps = T[ios ? "hs_ios" : "hs_android"][lang === "en" ? 1 : 0];
    const card = h("section", { class: "hs-card" },
      h("div", { class: "hs-head" }, U.mark("hs-mark"), h("b", { text: t("hs_title") })),
      h("p", { class: "hs-sub", text: t("hs_sub") }),
      h("ol", null, steps.map((x) => h("li", { text: x }))),
      h("div", { class: "hs-actions" },
        !ios && installEvent ? h("button", { class: "btn primary sm", type: "button", text: t("hs_install"), onclick: async () => {
          installEvent.prompt(); await installEvent.userChoice.catch(() => null); installEvent = null; done();
        } }) : null,
        h("button", { class: "btn sm", type: "button", text: t("hs_done"), onclick: () => done() })));
    const done = () => { try { localStorage.setItem("mhr_hs_done", "1"); } catch (e) { /* storage off */ } card.remove(); };
    return card;
  }

  // Punch from the phone: the location is read once, at the moment of the punch, and the server decides.
  let askedLocation = false;
  function mobilePunchCard(mp) {
    const out = mp.next === "out";
    const status = h("p", { class: "mp-status", role: "status", "aria-live": "polite", text: mp.last ? t("mp_last", time(mp.last)) : t("mp_hint") });
    const btn = h("button", { class: "mp-btn " + (out ? "out" : "in"), type: "button" }, icon("finger"), h("span", { text: t(out ? "mp_out" : "mp_in") }));
    const busy = (on, msg) => { btn.disabled = on; btn.classList.toggle("busy", on); if (msg) status.textContent = msg; };
    btn.addEventListener("click", () => {
      if (!window.isSecureContext || !navigator.geolocation) {
        status.textContent = t("mp_insecure", "https://" + location.host);
        return;
      }
      busy(true, t("mp_locating"));
      navigator.geolocation.getCurrentPosition(async (pos) => {
        busy(true, t("mp_sending")); setPerm("granted");
        try {
          const r = await api("POST", "/api/portal/punch", { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy });
          toast(t(r.kind === "out" ? "mp_done_out" : "mp_done_in", time(r.ts)));
          if (navigator.vibrate) navigator.vibrate(40);
          route();
        } catch (e) {
          busy(false, errText(e.message));
          status.classList.add("err");
        }
      }, (err) => {
        busy(false, t(err.code === 1 ? "mp_denied" : err.code === 3 ? "mp_timeout" : "mp_unavail"));
        status.classList.add("err");
        if (err.code === 1) setPerm("denied"); else if (err.code === 2) showHelp();
      }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
    });
    // Location refused or off: the steps for this kind of phone, opened right away.
    const help = h("div");
    const showHelp = () => {
      const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
      const steps = (T[ios ? "mp_ios" : "mp_android"] || [[], []])[lang === "en" ? 1 : 0];
      clear(help).appendChild(h("details", { class: "mp-help", open: true }, h("summary", { text: t("mp_how") }),
        h("ol", null, steps.map((x) => h("li", { text: x })))));
    };
    // Ask for location as soon as the home screen opens, so the phone shows its "allow" prompt before the first punch.
    const perm = h("p", { class: "mp-perm", role: "status" });
    const setPerm = (state) => {
      perm.className = "mp-perm " + state;
      perm.textContent = state === "granted" ? t("mp_ok") : state === "denied" ? t("mp_blocked") : "";
      if (state === "denied") showHelp(); else if (state === "granted") clear(help);
    };
    const ask = () => navigator.geolocation.getCurrentPosition(() => setPerm("granted"),
      (err) => setPerm(err.code === 1 ? "denied" : ""), { enableHighAccuracy: false, timeout: 15000, maximumAge: 600000 });
    if (window.isSecureContext && navigator.geolocation) {
      const q = navigator.permissions && navigator.permissions.query ? navigator.permissions.query({ name: "geolocation" }) : Promise.reject();
      q.then((st) => {
        st.onchange = () => setPerm(st.state);
        if (st.state === "prompt") { if (!askedLocation) { askedLocation = true; ask(); } } else setPerm(st.state);
      }).catch(() => { if (!askedLocation) { askedLocation = true; ask(); } });
    }
    return h("section", { class: "mp-card" },
      h("div", { class: "mp-head" }, icon("pin"), h("span", { text: t("mp_title") })), btn, status, perm, help);
  }

  // ------------------------------------------------------------ attendance
  let cycleEnd = null;
  const needsFix = (r) => ["absent", "late", "missing_punch"].includes(stKey(r)) || r.early > 0;
  async function pAttendance() {
    const [d, fx] = await Promise.all([api("GET", "/api/portal/attendance" + (cycleEnd ? `?cycle_end=${cycleEnd}` : "")),
      api("GET", "/api/portal/attendance-requests").catch(() => ({ requests: [] }))]);
    const sm = d.summary;
    const sentFor = new Set(fx.requests.filter((x) => x.status === "pending").map((x) => x.date));
    const list = h("div", { class: "list" });
    for (const r of d.days.slice().reverse()) {
      if (r.status === "not_employed" || r.status === "untracked") continue;
      const p = U.parseD(r.date);
      const bits = [r.in ? `${time(r.in)} – ${r.out ? time(r.out) : "…"}` : "—"];
      if (r.late) bits.push(t("late_by", hm(r.late)));
      if (r.early) bits.push(t("early_by", hm(r.early)));
      if (r.ot + (r.excess || 0)) bits.push(t("ot_by", hm(r.ot + (r.excess || 0))));
      if (sentFor.has(r.date)) bits.push(t("rq_pending"));
      list.appendChild(row({ onclick: () => dayDetail(r, sentFor.has(r.date)) }, h("div", { class: "date" }, h("b", { text: p.getDate() }), h("span", { text: U.dayName(r.date) })),
        main(bits[0], bits.slice(1).join(SEP())), stChip(r), chev()));
    }
    if (!list.children.length) list.appendChild(row(null, h("div", { class: "empty muted", text: t("none") })));
    const fixes = fx.requests.slice(0, 6).map((x) => row(null, main(`${dayShort(x.date)}${SEP()}${t("k_" + x.kind)}${x.time ? " " + x.time : ""}`, x.admin_note || x.note || null),
      x.status === "pending" ? cancelBtn(() => api("POST", `/api/portal/attendance-requests/${x.id}/cancel`), dayShort(x.date)) : null, rqChip(x.status)));
    return page(t("attendance"), `${date(d.start)} – ${date(d.end)}`,
      h("div", { class: "btn-row", style: { justifyContent: "space-between", marginBottom: "14px" } },
        h("button", { class: "btn sm", text: t("prev"), onclick: () => { cycleEnd = d.prev_end; route(); } }),
        h("button", { class: "btn sm", text: t("next"), disabled: !d.next_end, onclick: () => { cycleEnd = d.next_end; route(); } })),
      h("div", { class: "stats" },
        stat(t("present_days"), sm.present, "check", "var(--green)"), stat(t("absent_days"), sm.absent, "alert", "var(--red)"),
        stat(t("late_total"), hm(sm.late), "clock", "var(--orange)"), stat(t("ot_total"), hm(sm.ot + (sm.excess || 0)), "plus", "var(--blue)")),
      sm.missing_punch ? h("div", { class: "banner" }, icon("alert"), h("span", { text: t("missing_note") })) : null,
      fixes.length ? [sec(t("my_fixes_title")), h("div", { class: "list" }, fixes)] : null,
      sec(t("attendance")), list);
  }

  function dayDetail(r, alreadySent) {
    const punches = (r.punches || []).map((p, i) => row(null, main(time(p), (r.sources || [])[i] === "mobile" ? t("mp_from_phone") : null),
      h("span", { class: "val", text: dayShort(p.slice(0, 10)) })));
    const body = h("div", null,
      h("p", null, stChip(r), " ", r.shift_name ? `${pick(r.shift_name, r.shift_name_en)} ${time(r.start)} – ${time(r.end)}` : ""),
      sec(t("punches")), h("div", { class: "list" }, punches.length ? punches : row(null, h("div", { class: "muted", text: t("no_punches") }))),
      alreadySent ? h("p", { class: "group-note", text: t("fix_sent") }) : null);
    const m = modal(dayShort(r.date), body, [
      needsFix(r) && !alreadySent ? { label: t("fix_req"), kind: "primary", run: () => { m.close(); fixForm(r); return false; } } : null,
      { label: t("close") }].filter(Boolean));
  }

  function fixForm(r) {
    const kinds = [];
    if (!r.in || stKey(r) === "absent") kinds.push(["missing_in", t("fix_in")]);
    if (r.in && !r.out || stKey(r) === "absent") kinds.push(["missing_out", t("fix_out")]);
    kinds.push(["excuse", t("fix_excuse")]);
    const kind = select("kind", kinds, kinds[0][0]);
    const tm = input("time", "", { type: "time" });
    const fp = U.filePicker(t("attach_file"));
    const timeField = field(t("fix_time"), tm);
    const fileWrap = h("div", { class: "field" }, fp.el);
    const sync = () => {
      timeField.classList.toggle("hidden", kind.value === "excuse");
      fileWrap.classList.toggle("hidden", kind.value !== "excuse");
      tm.value = kind.value === "missing_in" ? (r.start ? r.start.slice(11, 16) : "") : kind.value === "missing_out" ? (r.end ? r.end.slice(11, 16) : "") : "";
    };
    kind.addEventListener("change", sync); sync();
    const f = h("div", null, h("div", { class: "grid" }, field(t("fix_kind"), kind), timeField, field(t("reason"), input("note", "", { placeholder: t("optional") })), fileWrap),
      h("p", { class: "group-note", text: t("fix_hint") }));
    modal(t("fix_title", dayShort(r.date)), f, [{ label: t("send"), kind: "primary", run: async () => {
      const d = formData(f);
      d.date = r.date;
      d.file = kind.value === "excuse" ? await U.fileToB64(fp.input.files[0]) : null;
      await api("POST", "/api/portal/attendance-requests", d);
      toast(t("sent")); route();
    } }, { label: t("cancel") }]);
  }

  // -------------------------------------------------------------- schedule
  async function pSchedule() {
    const d = await api("GET", "/api/portal/schedule");
    const today = d.days.length ? d.days[0].date : U.isoToday();
    const list = h("div", { class: "list" });
    d.days.forEach((u, i) => {
      const p = U.parseD(u.date);
      const desc = u.leave ? typeName(u.leave) : u.holiday ? u.holiday : u.shift ? `${hhmm(u.start)} – ${hhmm(u.end)}` : t("off");
      const canSwap = !u.leave && u.date > today;
      list.appendChild(row(null, h("div", { class: "date" }, h("b", { text: p.getDate(), style: i === 0 ? { color: "var(--tint)" } : null }), h("span", { text: U.dayName(u.date) })),
        h("span", { class: "bar", style: { background: u.leave ? "var(--teal)" : u.shift ? u.shift.color : "var(--fill-3)" } }),
        main(u.shift && !u.leave ? pick(u.shift.name, u.shift.name_en) : (u.leave ? t("leave") : t("off")), u.shift && !u.leave ? desc : (u.leave || u.holiday ? desc : null)),
        canSwap ? h("button", { class: "btn sm", text: t("request_swap"), onclick: () => swapForm(u) }) : null));
    });
    return page(t("schedule"), t("swap_hint"), list);
  }

  async function swapForm(u) {
    const c = await api("GET", `/api/portal/colleagues?date=${u.date}`);
    const mine = u.shift ? u.shift.id : null;
    const opts = c.colleagues.map((x) => [x.id, `${pick(x.name_ar, x.name_en)}: ${x.shift ? pick(x.shift.name, x.shift.name_en) : t("off")}${(x.shift ? x.shift.id : null) === mine ? ` (${t("same_shift")})` : ""}`]);
    const f = h("div", { class: "grid" }, field(t("colleague"), select("target_id", opts)), field(t("note"), input("note", "", { placeholder: t("optional") })));
    modal(t("swap_with", dayShort(u.date)), f, [{ label: t("send"), kind: "primary", run: async () => {
      await api("POST", "/api/portal/swaps", Object.assign({ date: u.date }, formData(f))); toast(t("sent"));
    } }, { label: t("cancel") }]);
  }

  // -------------------------------------------------------------- requests
  let reqTab = "leaves";
  async function pRequests() {
    const q = new URLSearchParams((location.hash.split("?")[1]) || "");
    if (q.get("tab")) reqTab = q.get("tab");
    const [d, fx] = await Promise.all([api("GET", "/api/portal/requests"), api("GET", "/api/portal/attendance-requests").catch(() => ({ requests: [] }))]);
    const out = h("div");
    const seg = h("div", { class: "seg", style: { display: "flex", margin: "0 0 4px" } });
    const tabs = [["leaves", t("my_leaves")], ["fixes", t("my_fixes")], ["swaps", t("my_swaps")], ["advances", t("my_advances")]];
    const respond = async (w, accept) => {
      try { await api("POST", `/api/portal/swaps/${w.id}/respond`, { accept }); toast(t("ok")); route(); } catch (e) { say(e); }
    };
    const draw = () => {
      clear(out);
      const list = h("div", { class: "list" });
      if (reqTab === "leaves") {
        for (const l of d.leaves) {
          list.appendChild(row(null, main(typeName(l.leave_type), `${date(l.start_date)} – ${date(l.end_date)} (${n(l.days)} ${t("days")})` + (l.admin_note ? SEP() + l.admin_note : "")),
            l.status === "pending" ? cancelBtn(() => api("POST", `/api/portal/leaves/${l.id}/cancel`), typeName(l.leave_type)) : null, rqChip(l.status)));
        }
      } else if (reqTab === "fixes") {
        for (const x of fx.requests) {
          list.appendChild(row(null, main(`${dayShort(x.date)}${SEP()}${t("k_" + x.kind)}${x.time ? " " + x.time : ""}`, x.admin_note || x.note || null),
            x.status === "pending" ? cancelBtn(() => api("POST", `/api/portal/attendance-requests/${x.id}/cancel`), dayShort(x.date)) : null, rqChip(x.status)));
        }
      } else if (reqTab === "advances") {
        for (const a of d.advances) {
          list.appendChild(row(null, main(`${money(a.approved_amount || a.amount)} ${t("sar")}`,
            (a.monthly_installment ? t("installment", money(a.monthly_installment)) : monthsLabel(a.months)) + (a.balance !== undefined && a.balance !== null ? SEP() + t("remaining", money(a.balance)) : "")), rqChip(a.status)));
        }
      } else {
        for (const w of d.swaps) {
          const other = w.incoming ? pick(w.requester_ar, w.requester_en) : pick(w.target_ar, w.target_en);
          const acts = w.incoming && w.status === "pending_colleague" ? h("div", { class: "btn-row" },
            h("button", { class: "btn sm primary", text: t("accept"), onclick: () => respond(w, true) }),
            h("button", { class: "btn sm", text: t("decline"), onclick: () => respond(w, false) })) :
            h("div", { class: "act" }, !w.incoming && w.status.startsWith("pending") ? cancelBtn(() => api("POST", `/api/portal/swaps/${w.id}/cancel`), dayShort(w.date)) : null, rqChip(w.status));
          list.appendChild(row(null, main(dayShort(w.date), w.incoming ? t("asks_you", other) : t("with_", other)), acts));
        }
      }
      if (!list.children.length) list.appendChild(row(null, h("div", { class: "empty muted", text: t("none") })));
      out.appendChild(list);
    };
    for (const [k, label] of tabs) {
      seg.appendChild(h("button", { "aria-pressed": String(k === reqTab), style: { flex: "1" }, text: label, onclick: (ev) => {
        reqTab = k; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false")); ev.currentTarget.setAttribute("aria-pressed", "true"); draw();
      } }));
    }
    draw();
    return page(t("requests"), null,
      h("div", { class: "actions", style: { gridTemplateColumns: "repeat(3, 1fr)", marginTop: 0 } },
        h("button", { type: "button", onclick: leaveForm }, h("span", { class: "circ", style: { background: "var(--green)" } }, icon("leaf")), h("span", { text: t("new_leave") })),
        h("button", { type: "button", onclick: advanceForm }, h("span", { class: "circ", style: { background: "var(--orange)" } }, icon("money")), h("span", { text: t("new_advance") })),
        h("button", { type: "button", onclick: () => { location.hash = "#/schedule"; } }, h("span", { class: "circ", style: { background: "var(--indigo)" } }, icon("swap")), h("span", { text: t("new_swap") }))),
      gap(10), seg, gap(12), out);
  }

  function leaveForm() {
    const opts = Object.entries(S.types).map(([k, v]) => [k, pick(v.ar, v.en)]);
    const typeSel = select("leave_type", opts, "annual");
    const note = h("p", { class: "group-note" });
    const fp = U.filePicker(t("attach_report"));
    fp.input.setAttribute("capture", "environment");
    const today = U.isoToday();
    const from = input("start_date", today, { type: "date" });
    const to = input("end_date", today, { type: "date" });
    const summary = h("div", { class: "summary-row" });
    const fileBox = h("div", null, h("div", { class: "grid" }, h("div", { class: "field" }, fp.el)), h("p", { class: "group-note", text: t("sick_hint") }));
    function refresh() {
      const v = S.types[typeSel.value];
      note.textContent = lang === "en" ? (v.max_days ? `Up to ${v.max_days} days (Labor Law art. ${v.article})` : `Labor Law art. ${v.article}`) : (v.note_ar || (v.max_days ? `حتى ${v.max_days} أيام (المادة ${v.article})` : `المادة ${v.article}`));
      fileBox.classList.toggle("hidden", typeSel.value !== "sick");
      clear(summary);
      if (!from.value || !to.value) return;
      if (to.value < from.value) { summary.append(h("span", { style: { color: "var(--red-text)" }, text: t("end_before") })); return; }
      const days = Math.round((U.parseD(to.value) - U.parseD(from.value)) / 864e5) + 1;
      summary.append(h("span", { text: daysLabel(days) }));
      if (typeSel.value === "annual" && S.balance !== null) {
        const after = Math.floor((S.balance - days) * 2) / 2;
        summary.append(after < 0 ? h("b", { style: { color: "var(--red-text)" }, text: t("over_balance", n(Math.floor(S.balance * 2) / 2)) }) : h("b", { text: t("after_leave", n(after)) }));
      }
    }
    [typeSel, from, to].forEach((x) => x.addEventListener("change", refresh));
    refresh();
    const f = h("div", null,
      h("div", { class: "grid" }, field(t("type"), typeSel)), note, gap(),
      h("div", { class: "grid" }, field(t("from"), from), field(t("to"), to)), summary, gap(),
      h("div", { class: "grid" }, field(t("reason"), input("reason", "", { placeholder: t("optional") }))), gap(10), fileBox);
    modal(t("leave_title"), f, [{ label: t("send"), kind: "primary", run: async () => {
      const d = formData(f); d.file = typeSel.value === "sick" ? await U.fileToB64(fp.input.files[0]) : null;
      await api("POST", "/api/portal/leaves", d); toast(t("sent")); location.hash = "#/requests?tab=leaves"; route();
    } }, { label: t("cancel") }]);
  }
  function advanceForm() {
    const amount = input("amount", "", { type: "number", inputmode: "decimal", min: 50, placeholder: "1000" });
    const months = select("months", [1, 2, 3, 4, 5, 6, 9, 12].map((x) => [x, monthsLabel(x)]), 1);
    const preview = h("div", { class: "summary-row hidden" });
    const sync = () => {
      const a = Number(amount.value), m = Number(months.value);
      preview.classList.toggle("hidden", !(a > 0));
      clear(preview).append(h("span", { text: t("inst_preview", money(a / m)) }));
    };
    amount.addEventListener("input", sync); months.addEventListener("change", sync);
    const f = h("div", null,
      h("div", { class: "grid" },
        field(`${t("amount")} (${t("sar")})`, amount), field(t("months"), months),
        field(t("reason"), input("reason", "", { placeholder: t("optional") }))), preview,
      gap(),
      h("div", { class: "grid" }, h("label", { class: "check" }, h("input", { type: "checkbox", name: "consent" }), t("consent"))),
      h("p", { class: "group-note", text: t("consent_hint") }));
    modal(t("advance_title"), f, [{ label: t("send"), kind: "primary", run: async () => {
      await api("POST", "/api/portal/advances", formData(f)); toast(t("sent")); location.hash = "#/requests?tab=advances"; route();
    } }, { label: t("cancel") }]);
  }

  // --------------------------------------------------------------- account
  async function pAccount() {
    const name = pick(S.me.name_ar, S.me.name_en);
    return page(t("account"), null,
      h("div", { class: "list" }, row({ cls: "with-tile" }, h("div", { class: "appicon", style: { width: "52px", height: "52px", fontSize: "22px", borderRadius: "50%", boxShadow: "none" }, text: name.slice(0, 1) }),
        main(name, `${S.me.job_title || ""}${S.me.job_title ? SEP() : ""}${t("employee_no", S.me.emp_no)}`))),
      gap(22),
      h("div", { class: "list" },
        row({ href: "#/payslips", cls: "with-tile" }, tile("money", "var(--green)"), main(t("payslips")), chev()),
        row({ href: "#/documents", cls: "with-tile" }, tile("doc", "var(--orange)"), main(t("documents")), chev()),
        row({ cls: "with-tile", onclick: salaryCert }, tile("doc", "var(--blue)"), main(t("salary_cert"), t("salary_cert_sub")), chev())),
      gap(22),
      h("div", { class: "list" },
        row({ cls: "with-tile", onclick: () => setLang(lang === "en" ? "ar" : "en") }, tile("globe", "var(--blue)"), main(t("language")), h("span", { class: "val", text: t("lang_name") }), chev()),
        row({ cls: "with-tile", onclick: pinForm }, tile("lock", "var(--gray)"), main(t("change_pin")), chev()),
        row({ cls: "with-tile", onclick: renderPrivacyInfo }, tile("lock", "var(--teal)"), main(t("privacy_title")), chev())),
      gap(22),
      h("div", { class: "list" }, row({ cls: "danger", onclick: async () => {
        await api("POST", "/api/portal/logout").catch(() => {}); S.me = null; renderLogin();
      } }, h("span", { text: t("logout") }))),
      h("div", { class: "brand-foot" }, h("div", { class: "salwa", "aria-hidden": "true" }), U.wordmark("brand-wordmark", "ملفى")));
  }
  function renderPrivacyInfo() {
    const body = h("div", null, h("p", { class: "small", text: lang === "en"
      ? "We keep your details, punch times, schedule, leave, advances, salary and documents only for attendance, payroll and legal requirements. Your fingerprint stays on the device. Ask the manager for a copy of your data or to correct it."
      : "نحفظ بياناتك وأوقات البصمة والجدول والإجازات والسلف والراتب والوثائق لحساب الحضور والراتب والمتطلبات النظامية فقط. بصمة الإصبع تبقى في الجهاز. تقدر تطلب نسخة من بياناتك أو تصحيحها من الإدارة." }));
    modal(t("privacy_title"), body, [{ label: t("close") }]);
  }
  async function salaryCert() {
    try {
      const c = await api("GET", "/api/portal/certificate");
      const tr = (k, v) => (v ? h("tr", null, h("td", { text: k }), h("td", { style: { textAlign: "left" }, text: money(v) })) : null);
      const doc = h("div", { class: "doc-print" },
        h("div", { class: "bi", style: { borderBottom: "2px solid #000", paddingBottom: "10px", marginBottom: "16px" } },
          h("div", null, h("h1", { text: "تعريف بالراتب" }), h("div", { text: c.company_ar })), h("div", null, h("h1", { text: "Salary Certificate" }), h("div", { text: c.company_en }))),
        h("div", { class: "bi" },
          h("div", null, h("p", { text: `تشهد ${c.company_ar} بأن ${c.name_ar}، رقم الهوية أو الإقامة ${c.id_number || "—"}، يعمل لديها بوظيفة ${c.job_title || "—"} منذ ${c.hire_date}، ويتقاضى راتبًا شهريًا إجماليًا قدره ${money(c.gross)} ر.س. أُعطي هذا التعريف بناءً على طلبه دون أدنى مسؤولية.` })),
          h("div", null, h("p", { text: `${c.company_en} certifies that ${c.name_en || c.name_ar}, ID ${c.id_number || "—"}, has been employed as ${c.job_title || "—"} since ${c.hire_date}, with a total monthly salary of SAR ${money(c.gross)}. Issued at the employee's request without liability.` }))),
        h("table", null, h("tbody", null, tr("الأساسي / Basic", c.basic), tr("السكن / Housing", c.housing), tr("النقل / Transport", c.transport), tr("أخرى / Other", c.other_allowance), tr("الإجمالي / Total", c.gross))),
        h("p", { style: { marginTop: "18px" }, text: `${c.date}` }),
        h("div", { class: "sign" }, h("div", { text: "" }), h("div", { text: "صاحب العمل والختم / Authorized signature" })));
      U.printNode(doc);
    } catch (e) { say(e); }
  }
  function pinForm() {
    const cur = input("current", "", { type: "password", inputmode: "numeric", maxlength: 6, class: "pin", placeholder: "••••••" });
    const nw = input("new", "", { type: "password", inputmode: "numeric", maxlength: 6, class: "pin", placeholder: "••••••", autocomplete: "new-password" });
    modal(t("change_pin"), h("div", { class: "grid" }, field(t("current_pin"), cur), field(t("new_pin"), nw)), [{ label: t("save_pin"), kind: "primary", run: async () => {
      await api("POST", "/api/portal/pin", { current: cur.value, new: nw.value }); toast(t("pin_saved"));
    } }, { label: t("cancel") }]);
  }

  const monthTitle = (p) => t("salary_of", date(p.cycle_end, { month: "long", year: "numeric" }));
  async function pPayslips() {
    backTo("#/account", t("account"));
    const d = await api("GET", "/api/portal/payslips");
    const list = h("div", { class: "list" });
    for (const p of d.payslips) {
      list.appendChild(row({ href: `#/payslips/${p.id}`, cls: "with-tile" }, tile("money", "var(--green)"),
        main(monthTitle(p), `${date(p.cycle_start, { day: "numeric", month: "short" })} – ${date(p.cycle_end)}${SEP()}${t("paid_on")} ${date(p.pay_date)}`),
        h("span", { class: "val num", text: money(p.net) }), chev()));
    }
    if (!d.payslips.length) list.appendChild(row(null, h("div", { class: "empty muted", text: t("no_payslips") })));
    return page(t("payslips"), null, list);
  }

  async function pPayslip(id) {
    backTo("#/payslips", t("payslips"));
    const d = await api("GET", `/api/portal/payslips/${id}`);
    const l = d.line;
    const q = (field, withQty, plain) => ((l.by_amount || []).includes(field) ? plain : withQty);
    const line = (label, v, sign) => (Number(v) ? row(null, main(label), h("span", { class: "val num", text: (sign || "") + money(v) })) : null);
    const total = (label, v) => row({ cls: "total" }, main(label), h("b", { class: "num", text: money(v) }));
    const earnRows = [line(t("basic"), l.basic), line(t("housing"), l.housing), line(t("transport"), l.transport), line(t("other"), l.other_allowance),
      l.earned !== l.gross ? line(q("earned", t("earned", l.employed_days), t("earned_plain")), l.earned) : null,
      line(q("ot", t("ot_line", hm(l.ot_minutes)), t("ot_plain")), l.ot_pay, "+"), ...l.additions.map((a) => line(t("addition", a.note), a.amount, "+"))].filter(Boolean);
    const earnTotal = l.earned + l.ot_pay + l.additions.reduce((s, a) => s + a.amount, 0);
    const dedItems = [[q("absent", t("absent_line", l.absent_days), t("absent_plain")), l.absent_deduction], [q("late", t("late_line", hm(l.late_minutes + l.early_minutes)), t("late_plain")), l.late_deduction],
      [t("unpaid_line"), l.unpaid_leave_deduction], [t("sick_line"), l.sick_deduction], ...l.advances.map((a) => [t("advance_line"), a.amount]),
      ...l.deductions.map((a) => [t("deduction", a.note), a.amount]), [t("gosi_line"), l.gosi_employee]];
    const dedRows = dedItems.map(([k, v]) => line(k, v, "−")).filter(Boolean);
    const dedTotal = dedItems.reduce((s, [, v]) => s + Number(v || 0), 0);
    navTitle.textContent = monthTitle(d.run);
    return h("div", null,
      h("div", { class: "btn-row no-print", style: { justifyContent: "flex-end", margin: "4px 0 14px" } },
        h("button", { class: "btn sm", text: t("print"), onclick: () => window.print() })),
      h("section", { class: "slip-top" },
        h("div", { class: "co" }, h("span", { class: "appicon" }, U.mark("appicon-mark")), h("span", { text: pick(d.company_ar, d.company_en) })),
        h("div", { class: "small", style: { marginTop: "12px", fontWeight: 600 }, text: monthTitle(d.run) }),
        h("div", { class: "muted small", style: { marginTop: "4px" }, text: t("net") }),
        h("div", { class: "net num", text: money(l.net) }), h("div", { class: "muted small", text: t("sar") }),
        h("div", { class: "small", style: { marginTop: "10px" }, text: `${pick(l.name_ar, l.name_en)}${SEP()}${t("employee_no", l.emp_no)}` }),
        h("div", { class: "muted small", text: `${t("period")} ${date(d.run.cycle_start)} – ${date(d.run.cycle_end)}${SEP()}${t("paid_on")} ${date(d.run.pay_date)}` })),
      sec(t("earnings")), h("div", { class: "list" }, earnRows, total(t("total_earn"), earnTotal)),
      dedRows.length ? [sec(t("deductions_t")), h("div", { class: "list" }, dedRows, total(t("total_ded"), dedTotal))] : null);
  }

  async function pDocuments() {
    backTo("#/account", t("account"));
    const d = await api("GET", "/api/portal/documents");
    const list = h("div", { class: "list" });
    for (const x of d.documents) {
      const color = x.days_left === null ? "var(--gray)" : x.days_left < 0 ? "var(--red)" : x.days_left <= 60 ? "var(--orange)" : "var(--green)";
      list.appendChild(row(x.has_file ? { href: `/api/portal/documents/${x.id}/file`, target: "_blank", rel: "noopener", cls: "with-tile" } : { cls: "with-tile" },
        tile("doc", color), main(lang === "en" ? x.doc_type.replace("_", " ") : x.type_ar, x.expiry_date ? t("expiry", date(x.expiry_date)) : (x.number || "")),
        x.days_left !== null ? h("span", { class: "chip " + (x.days_left < 0 ? "bad" : x.days_left <= 60 ? "warn" : "ok"), text: x.days_left < 0 ? t("expired") : t("left_days", x.days_left) }) : null,
        x.has_file ? chev() : null));
    }
    if (!d.documents.length) list.appendChild(row(null, h("div", { class: "empty muted", text: t("no_docs") })));
    return page(t("documents"), null, list);
  }

  boot();
})();
