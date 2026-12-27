/* Malfa HR — employee site (Arabic / English), iPhone-style */
(function () {
  "use strict";
  const U = window.MalfaUI;
  const { h, api, toast, modal, field, input, select, formData, money, n, date, dayShort, time, hm, clear, icon, chev } = U;

  const T = {
    pin: ["الرمز", "PIN"], enter: ["دخول", "Sign in"], forgot: ["نسيت الرمز؟ اطلب رمز جديد من الإدارة.", "Forgot your PIN? Ask the manager for a new one."],
    newpin_title: ["اختر رمزك", "Choose your PIN"], 
    current_pin: ["الرمز الحالي", "Current PIN"], 
    home: ["الرئيسية", "Home"], attendance: ["حضوري", "Attendance"], schedule: ["جدولي", "Schedule"], requests: ["طلباتي", "Requests"], account: ["حسابي", "Account"],
    hello: ["هلا {0}", "Hi {0}"], 
    in: ["دخول", "In"], out: ["خروج", "Out"], worked: ["العمل", "Worked"], 
    this_week: ["هذا الأسبوع", "This week"], off: ["راحة", "Off"], leave: ["إجازة", "Leave"],
    present_days: ["أيام الحضور", "Days present"], ot_total: ["أوفر تايم", "Overtime"], absent_days: ["الغياب", "Absent"],
    leave_balance: ["رصيد الإجازة السنوية", "Annual leave balance"], days: ["يوم", "days"], 
    expired: ["منتهية", "Expired"], left_days: ["باقي {0}", "{0} left"],
    st_present: ["حاضر", "Present"], st_late: ["متأخر", "Late"], st_absent: ["غائب", "Absent"], st_not_in_yet: ["ما بصمت لسه", "Not clocked in"],
    st_upcoming: ["ما بدأ الدوام", "Not started"], st_in_progress: ["على رأس العمل", "On shift"], st_off: ["راحة", "Day off"],
    st_off_worked: ["داومت يوم راحتك", "Worked on day off"], st_holiday: ["إجازة رسمية", "Public holiday"], st_holiday_worked: ["داومت في إجازة رسمية", "Worked on holiday"],
    st_leave: ["إجازة", "Leave"], st_missing_punch: ["بصمة ناقصة", "Missing punch"], st_excused: ["غياب بعذر", "Excused"], st_not_employed: ["—", "—"], st_untracked: ["—", "—"],
    st_unscheduled: ["بدون جدول", "No schedule"], st_exempt: ["معفى من البصمة", "Exempt from punching"],
    prev: ["الدورة السابقة", "Previous cycle"], next: ["الدورة التالية", "Next cycle"], late_by: ["تأخير {0}", "Late {0}"], ot_by: ["أوفر تايم {0}", "OT {0}"],
    early_by: ["خروج مبكر {0}", "Left early {0}"],
    swap_with: ["تبديل {0}", "Swap {0}"], note: ["ملاحظة", "Note"],
    send: ["إرسال", "Send"], cancel: ["إلغاء", "Cancel"], close: ["إغلاق", "Close"], sent: ["تم إرسال الطلب", "Request sent"],
    new_leave: ["طلب إجازة", "Leave"], new_advance: ["طلب سلفة", "Advance"], new_swap: ["تبديل شفت", "Swap shift"], payslip_q: ["قسيمة الراتب", "Payslip"],
    leave_title: ["طلب إجازة", "Request leave"], advance_title: ["طلب سلفة", "Request an advance"],
    type: ["النوع", "Type"], from: ["من", "From"], to: ["إلى", "To"], reason: ["السبب", "Reason"], optional: ["اختياري", "Optional"],
    attach_report: ["إرفاق التقرير الطبي", "Attach the medical report"], attach_file: ["إرفاق ملف", "Attach a file"],
    sick_hint: ["أرفق التقرير الطبي: صوّره بالكاميرا، أو اختر الصورة أو ملف PDF من جوالك. الطلب بدون تقرير ممكن ينرفض.", "Attach the medical report: take a photo, or choose a photo or PDF from your phone. A request without it may be refused."],
    amount: ["المبلغ", "Amount"], months: ["السداد على", "Repay over"], months_n: ["{0} أشهر", "{0} months"], month_1: ["شهر واحد", "1 month"], month_2: ["شهرين", "2 months"],
    months_11: ["{0} شهر", "{0} months"],
    consent: ["أوافق على حسم الأقساط من راتبي", "Deduct the installments from my salary"],
    inst_preview: ["ينخصم منك كل شهر تقريبًا {0} ر.س", "About SAR {0} taken from each salary"],
    none: ["ما فيه شي", "Nothing yet"],
    rq_pending: ["قيد المراجعة", "Pending"], rq_approved: ["مقبول", "Approved"], rq_rejected: ["مرفوض", "Rejected"], rq_cancelled: ["ملغي", "Cancelled"],
    rq_paid_off: ["مسددة", "Repaid"], rq_pending_colleague: ["بانتظار الزميل", "Waiting for colleague"], rq_pending_admin: ["بانتظار الإدارة", "Waiting for manager"],
    rq_declined: ["رفضه الزميل", "Declined"], accept: ["موافق", "Accept"], decline: ["رفض", "Decline"], 
    installment: ["القسط {0}", "Installment {0}"], with_: ["مع {0}", "with {0}"], asks_you: ["{0} يبي يبدّل معك", "{0} wants to swap with you"],
    cancel_req: ["إلغاء الطلب", "Cancel request"], cancel_q: ["تلغي الطلب؟", "Cancel this request?"], keep: ["لا", "Keep it"],
    payslips: ["قسائم الراتب", "Payslips"], documents: ["وثائقي", "My documents"], change_pin: ["تغيير الرمز", "Change PIN"],
    language: ["اللغة", "Language"], lang_name: ["العربية", "English"], switch_to: ["English", "العربية"], logout: ["تسجيل الخروج", "Sign out"],
    print: ["طباعة", "Print"], earnings: ["المستحقات", "Earnings"], deductions_t: ["الحسميات", "Deductions"],
    total_earn: ["مجموع المستحقات", "Total earnings"], total_ded: ["مجموع الحسميات", "Total deductions"], salary_of: ["راتب {0}", "{0} salary"],
    basic: ["الأساسي", "Basic"], housing: ["بدل السكن", "Housing"], transport: ["بدل النقل", "Transport"], other: ["بدلات أخرى", "Other allowances"],
    earned: ["المستحق عن {0} يوم", "Earned for {0} days"], earned_plain: ["المستحق لهذه الدورة", "Earned this cycle"], ot_plain: ["أوفر تايم", "Overtime"],
    absent_plain: ["غياب", "Absence"], late_plain: ["تأخير وخروج مبكر", "Late / early leave"], ot_line: ["أوفر تايم ({0})", "Overtime ({0})"], 
    late_line: ["تأخير وخروج مبكر ({0})", "Late / early leave ({0})"], unpaid_line: ["إجازة بدون أجر", "Unpaid leave"], sick_line: ["إجازة مرضية", "Sick leave"],
    advance_line: ["قسط سلفة", "Advance installment"], gosi_line: ["التأمينات الاجتماعية", "GOSI"], addition: ["إضافة: {0}", "Addition: {0}"],
    deduction: ["حسم: {0}", "Deduction: {0}"], no_payslips: ["ما فيه قسائم منشورة لسه", "No payslips yet"], no_docs: ["ما فيه وثائق مسجلة", "No documents on file"],
    expiry: ["تنتهي {0}", "Expires {0}"], pin_saved: ["تم حفظ الرمز", "PIN saved"], period: ["الفترة", "Period"], 
    sar: ["ر.س", "SAR"], employee_no: ["رقم الموظف {0}", "Employee no. {0}"], net_error: ["تعذر الاتصال بالخادم", "Can't reach the server"],
    balance_note: ["المتاح الآن، ويزيد كل يوم", "Available now, grows daily"], ok: ["تم", "OK"],
    day_off_short: ["راحة", "Off"], 
    fix_title: ["تصحيح {0}", "Fix {0}"], fix_in: ["نسيت أبصم دخول", "I forgot to punch in"],
    fix_out: ["نسيت أبصم خروج", "I forgot to punch out"], fix_excuse: ["عندي عذر للغياب أو التأخير", "I have an excuse for absence or lateness"],
    fix_hint: ["الإدارة تراجع الطلب، ولو انقبل يتعدل حضورك وراتبك.", "The manager reviews it. If accepted, your attendance and pay are corrected."],
    fix_req: ["طلب تصحيح", "Request a fix"], 
    k_missing_both: ["دخول وخروج", "Punch in and out"], k_missing_in: ["بصمة دخول", "Punch in"], k_missing_out: ["بصمة خروج", "Punch out"], k_excuse: ["عذر", "Excuse"],
    salary_cert: ["تعريف بالراتب", "Salary certificate"], salary_cert_sub: ["للبنك أو السفارة، جاهز للطباعة", "For a bank or embassy, ready to print"],
    privacy_title: ["خصوصية بياناتك", "Your data and privacy"], privacy_ok: ["فهمت، متابعة", "Got it, continue"],
    after_leave: ["رصيدك بعدها {0} يوم", "Balance after: {0} days"], over_balance: ["أكثر من رصيدك ({0} يوم)", "More than your balance ({0} days)"],
    end_before: ["تاريخ النهاية قبل البداية", "The end date is before the start date"], 
    
    mp_locating: ["نحدد موقعك…", "Finding your location…"], mp_sending: ["نسجل بصمتك…", "Saving your punch…"],
    
    mp_unavail: ["ما قدرنا نحدد موقعك. شغّل الموقع (GPS) وحاول مرة ثانية", "We couldn't get your location. Turn on Location (GPS) and try again"],
    mp_timeout: ["تحديد الموقع أخذ وقت طويل. حاول مرة ثانية قرب الباب أو الشباك", "Getting your location took too long. Try again near a door or window"],
    mp_insecure: ["البصمة تحتاج الرابط الآمن. افتح الموقع من {0}", "Punching needs the secure link. Open {0}"],
    mp_from_phone: ["من الجوال", "from phone"],
    mp_how: ["طريقة تفعيل الموقع", "How to turn on location"],
    hs_title: ["خلّ ملفى على شاشتك الرئيسية", "Put Malfa on your home screen"],
    hs_sub: ["تفتحها مثل التطبيق، وتوصلك الإشعارات. أول مرة تفتحها من الأيقونة تدخل رقمك ورمزك مرة وحدة، وبعدها تبقى داخل.",
             "Open it like an app and get notifications. The first time you open it from the icon, sign in once; after that you stay signed in."],
    hs_ios: [["اضغط زر المشاركة في Safari (المربع اللي فيه سهم لفوق).", "اختر \"إضافة إلى الشاشة الرئيسية\".", "اضغط \"إضافة\"."],
             ["Tap Share in Safari (the square with an arrow).", "Choose \"Add to Home Screen\".", "Tap \"Add\"."]],
    hs_android: [["اضغط ⋮ فوق في كروم.", "اختر \"إضافة إلى الشاشة الرئيسية\" أو \"تثبيت التطبيق\".", "اضغط \"إضافة\"."],
                 ["Tap ⋮ at the top of Chrome.", "Choose \"Add to Home screen\" or \"Install app\".", "Tap \"Add\"."]],
    nt_title: ["الإشعارات", "Notifications"], nt_on: ["شغالة", "On"], nt_off: ["مو مفعلة", "Off"], nt_enable: ["فعّل الإشعارات", "Turn on notifications"], nt_disable: ["أوقف الإشعارات", "Turn off notifications"],
    nt_card: ["يوصلك الخبر على جوالك", "Get the news on your phone"], nt_later: ["مو الحين", "Not now"],
    nt_what: ["إشعار إذا انرد على طلبك، أو تغيّر جدولك، أو نزلت قسيمتك. المبالغ ما تظهر فيه.", "A notification when a request is answered, your schedule changes or your payslip is ready. It never shows amounts."],
    nt_is_on: ["توصلك على هذا الجوال أخبار طلباتك وجدولك وقسيمتك والإعلانات.", "This phone gets news about your requests, schedule, payslips and announcements."],
    nt_done: ["اشتغلت، وأرسلنا لك إشعار تجربة", "They're on. We sent you a test"], nt_silent: ["تفعّلت، لكن إشعار التجربة ما انرسل. أوقفها وفعّلها مرة ثانية بعد شوي.", "They're on, but the test didn't go out. Turn them off and on again in a while."], nt_stopped: ["وقفت الإشعارات", "Notifications are off"],
    nt_denied: ["جوالك مانع إشعارات ملفى. اسمح لها من الإعدادات وارجع هنا.", "Your phone blocks Malfa's notifications. Allow them in Settings, then come back here."],
    nt_deny_ios: [["افتح إعدادات الآيفون ثم الإشعارات.", "اختر ملفى.", "فعّل \"السماح بالإشعارات\"."], ["Open iPhone Settings, then Notifications.", "Choose Malfa.", "Turn on \"Allow Notifications\"."]],
    nt_deny_android: [["اضغط الرمز اللي على يسار عنوان الموقع فوق.", "اختر الأذونات ثم الإشعارات.", "اسمح بها."], ["Tap the symbol beside the site address at the top.", "Choose Permissions, then Notifications.", "Allow them."]],
    nt_ios: ["على الآيفون تشتغل الإشعارات من أيقونة ملفى على الشاشة الرئيسية. أضفها أول، ثم افتح الموقع منها وفعّل الإشعارات.", "On iPhone, notifications work from the Malfa icon on the home screen. Add it first, then open the site from it and turn them on."],
    nt_no: ["متصفحك ما يدعم الإشعارات. افتح الموقع من Chrome.", "Your browser doesn't support notifications. Open the site in Chrome."],
    hs_install: ["أضفها الحين", "Add it now"], hs_done: ["تم، لا تذكرني", "Done, don't remind me"],
    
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
    // the shift card
    sc_before: ["شفتك {0}", "Shift at {0}"], sc_in: ["يبدأ بعد {0}", "Starts in {0}"],
    sc_late: ["شفتك بدأ {0}", "Shift started {0}"], sc_ago: ["قبل {0}. ابصم دخولك الحين", "{0} ago. Punch in now"], sc_now: ["ابصم دخولك الحين", "Punch in now"],
    sc_on: ["داخل من {0}", "In since {0}"], sc_left: ["باقي {0} على نهاية الشفت", "{0} left in your shift"], sc_sofar: ["اشتغلت {0}", "{0} so far"],
    sc_ends: ["شفتك ينتهي {0}", "Shift ends {0}"], sc_ended: ["شفتك خلص {0}", "Shift ended {0}"],
    sc_dont: ["لا تنسى تبصم خروجك", "Don't forget to punch out"], sc_lastout: ["آخر خروج مسجل {0}", "Last punch out {0}"],
    sc_done: ["يعطيك العافية", "Done for today"], sc_sum: ["من {0} إلى {1}، المجموع {2}", "{0} to {1}, {2} in total"],
    sc_missed: ["ما فيه بصمة اليوم", "No punches today"], sc_was: ["شفتك كان {0} – {1}", "Your shift was {0} – {1}"],
    sc_off: ["اليوم راحة", "Day off"], sc_next: ["دوامك الجاي {0}، {1}", "Next shift {0}, {1}"], sc_nonext: ["ما عندك دوام هالأسبوع", "No shifts this week"],
    sc_exempt: ["ما عليك بصمة", "No punching for you"], sc_exempt2: ["حسابك معفى من الحضور والانصراف", "Your account is exempt from attendance"],
    sc_nosched: ["ما عندك جدول لسه", "No schedule yet"], sc_nosched2: ["اسأل الإدارة عن شفتك", "Ask the manager about your shift"],
    sc_span: ["الشفت من {0} إلى {1}", "Shift from {0} to {1}"],
    p_in: ["بصمة دخول", "Punch in"], p_out: ["بصمة خروج", "Punch out"], p_offin: ["تداوم اليوم؟ ابصم دخول", "Working today? Punch in"],
    p_again: ["لسه تشتغل؟ ابصم خروج لما تمشي", "Still working? Punch out when you leave"], p_back: ["رجعت تشتغل؟ ابصم دخول", "Working again? Punch in"], p_retry: ["حاول مرة ثانية", "Try again"],
    p_fix: ["أرسل تصحيح", "Send a correction"], p_device: ["ابصم من جهاز المقهى", "Punch on the device at the café"],
    p_note: ["البصمة تنحسب داخل المقهى. نقرأ موقعك وقتها بس.", "Counts at the café only. We read your location just then."],
    p_done_in: ["انسجل دخولك {0}", "You're in, {0}"], p_done_out: ["انسجل خروجك {0}", "You're out, {0}"],
    p_not: ["ما انسجلت بصمتك", "Your punch was not saved"], p_already: ["بصمتك مسجلة", "Your punch is already saved"],
    mp_off: ["الموقع مقفل على هذي الصفحة", "Location is off for this page"], mp_blocked2: ["الجوال مانع الموقع، والبصمة تحتاجه عشان نتأكد إنك في المقهى.", "Your phone is blocking location. Punching needs it to check you are at the café."],
    p_net: ["ما فيه اتصال. شيّك على النت وحاول مرة ثانية.", "No connection. Check your internet and try again."],
    p_early_q: ["شفتك ينتهي {0}. تسجل خروجك الحين؟", "Your shift ends at {0}. Punch out now?"], p_early_t: ["باقي {0} على نهايته.", "{0} to go."],
    p_yes_out: ["سجّل خروجي", "Punch out"], p_not_yet: ["لا، مكمّل", "Not yet"],
    // new for you
    nw_title: ["جديد لك", "New for you"], nw_ok: ["تمام", "OK"], nw_all: ["عرض الكل ({0})", "Show all ({0})"], nw_reason: ["السبب: {0}", "Reason: {0}"],
    nw_yes: ["{0}: مقبولة", "{0}: approved"], nw_no: ["{0}: مرفوضة", "{0}: not approved"],
    nw_adv: ["سلفة {0} ر.س", "Advance of SAR {0}"], nw_swap: ["تبديل {0} مع {1}", "Swap {0} with {1}"], nw_fix: ["تصحيح {0}", "Correction for {0}"],
    nw_slip: ["قسيمة راتب {0} جاهزة", "Your {0} payslip is ready"], nw_shift: ["شفتك يوم {0} تغيّر", "Your shift on {0} changed"],
    nw_miss_in: ["ما بصمت دخول {0}", "No punch in on {0}"], nw_miss_out: ["ما بصمت خروج {0}", "No punch out on {0}"],
    nw_doc: ["{0} تنتهي {1}", "{0} expires {1}"], nw_doc_past: ["{0} انتهت {1}", "{0} expired {1}"], nw_doc_sub: ["جددها وأعط الإدارة النسخة الجديدة", "Renew it and give the manager the new copy"],
    nw_cancel: ["{0}: ألغتها الإدارة", "{0}: cancelled by the manager"], nw_declined: ["{0}: زميلك اعتذر", "{0}: your colleague declined"],
    nw_miss_sub: ["ما تأثر على راتبك، بس صحّحها عشان ينحسب دوامك", "Your pay is not affected. Fix it so your hours are counted"],
    fix_it: ["صحّح", "Fix"], see: ["شوف", "View"], shortcuts: ["طلب سريع", "Shortcuts"], cyc: ["هذه الدورة", "This cycle"], pays: ["الراتب ينزل {0}", "Salary is paid on {0}"],
    late_early: ["تأخير وخروج مبكر", "Late / left early"], request_it: ["اطلب", "Request"], booked: ["منها {0} محجوزة لإجازة قادمة", "{0} of them booked for coming leave"],
    // attendance
    plan: ["الشفت", "Shift"], late_w: ["التأخير", "Late"], early_w: ["خروج مبكر", "Left early"], fix_both: ["داومت ونسيت أبصم كله", "I worked but did not punch at all"],
    t_in: ["وقت الدخول", "Time in"], t_out: ["وقت الخروج", "Time out"], fix_pending: ["التصحيح قيد المراجعة", "Correction under review"], no_days: ["ما فيه أيام لسه", "No days yet"],
    // schedule and swap
    this_wk: ["هذا الأسبوع", "This week"], next_wk: ["الأسبوع الجاي", "Next week"], after_wk: ["اللي بعده", "Week after"],
    sched_sub: ["اضغط على أي يوم قادم عشان تبدّله مع زميل", "Tap any coming day to swap it with a colleague"],
    swap_who: ["مع مين تبدّل؟", "Who do you want to swap with?"], swap_none: ["ما فيه زميل على شفت مختلف هذا اليوم", "Nobody is on a different shift that day"],
    swap_you: ["أنت", "You"], swap_flow: ["يوافق زميلك أول، وبعدها الإدارة.", "Your colleague accepts first, then the manager approves."],
    swap_send: ["أرسل لزميلك", "Send to colleague"],
    // requests
    waiting_you: ["ينتظر ردك", "Waiting for you"], under_review: ["قيد المراجعة", "Under review"], earlier: ["السابقة", "Earlier"], no_requests: ["ما أرسلت أي طلب لسه", "You haven't sent any requests yet"],
    adv_w: ["سلفة {0} ر.س", "Advance, SAR {0}"], swap_w: ["تبديل شفت", "Shift swap"], over_months: ["على {0}", "over {0}"],
    amount_need: ["اكتب المبلغ", "Enter the amount"], adv_max: ["حتى {0} ر.س", "Up to SAR {0}"], adv_over: ["أكبر سلفة تقدر تطلبها {0} ر.س", "The most you can ask for is SAR {0}"],
    adv_inst: ["القسط أكثر من نصف راتبك. زد عدد الأشهر", "The installment is more than half your salary. Add more months"],
    other_leave: ["نوع ثاني", "Another type"], unpaid_cost: ["ينخصم تقريبًا {0} ر.س", "About SAR {0} less"], when: ["المدة", "Dates"],
    // account and pay
    since_d: ["في ملفى من {0}", "At Malfa since {0}"], pay_docs: ["الراتب والوثائق", "Pay and documents"], settings: ["الإعدادات", "Settings"],
    ot_week: ["زيادة الأسبوع المنتهي {0}", "Week ending {0}"], paid_on: ["تحوّل {0}", "Transferred {0}"], why: ["السبب: {0}", "Reason: {0}"],
    vs_up: ["أكثر من الشهر الماضي بـ {0} ر.س", "SAR {0} more than last month"], vs_down: ["أقل من الشهر الماضي بـ {0} ر.س", "SAR {0} less than last month"],
    monthly: ["الراتب الشهري {0} ر.س", "Monthly salary SAR {0}"], seg: ["{0} على راتب {1}", "{0} at SAR {1} a month"], ot_rate: ["{0} ر.س للساعة", "SAR {0} an hour"], pay_date: ["يوم الصرف", "Pay date"],
    adv_left: ["المتبقي عليك {0} ر.س", "SAR {0} left to repay"],
    // sign in and first PIN
    id_label: ["رقم الموظف أو الجوال", "Employee or mobile number"], pin_label: ["الرمز، 6 أرقام", "6-digit PIN"], show_pin: ["إظهار الرمز", "Show PIN"],
    pin_new_sub: ["6 أرقام ما يعرفها غيرك. تدخل فيها كل مرة.", "6 digits only you know. You will use them to sign in."],
    pin_rep: ["اكتبه مرة ثانية", "Type it again"], pin_rep_sub: ["عشان نتأكد إنه صح.", "To make sure it is right."],
    pin_diff: ["الرمزين مو متطابقين. ابدأ من جديد.", "The two PINs are not the same. Start again."], pin_same: ["اختر رمز غير اللي عطتك الإدارة.", "Choose a PIN different from the one you were given."],
    pin_easy: ["سهل ينعرف. اختر رمز أصعب.", "Too easy to guess. Choose another PIN."], pin_cur_sub: ["اكتب رمزك الحالي.", "Type your current PIN."],
    // document names in English readers' words
    dt_iqama: ["الإقامة", "Iqama"], dt_national_id: ["الهوية الوطنية", "National ID"], dt_passport: ["الجواز", "Passport"], dt_health_card: ["الشهادة الصحية", "Health certificate"],
    dt_contract: ["عقد العمل", "Work contract"], dt_medical_insurance: ["التأمين الطبي", "Medical insurance"], dt_work_permit: ["رخصة العمل", "Work permit"], dt_other: ["وثيقة أخرى", "Other document"],
  };
  let lang = localStorage.getItem("mhr_lang") || "ar";
  const t = (k, ...a) => { let s = (T[k] || [k, k])[lang === "en" ? 1 : 0]; a.forEach((v, i) => { s = s.replace(`{${i}}`, v); }); return s; };
  const SEP = () => (lang === "en" ? ", " : "، ");
  const pick = (ar, en) => (lang === "en" ? (en || ar) : (ar || en));
  const errText = (m) => { const p = String(m).split(" | "); return p.length > 1 ? (lang === "en" ? p[1] : p[0]) : m; };
  const daysLabel = (k) => (lang === "en" ? `${n(k)} ${k === 1 ? "day" : "days"}` : k === 1 ? "يوم واحد" : k === 2 ? "يومين" : k >= 3 && k <= 10 ? `${n(k)} أيام` : `${n(k)} يوم`);
  const monthsLabel = (x) => (x === 1 ? t("month_1") : x === 2 ? t("month_2") : x <= 10 ? t("months_n", x) : t("months_11", x));
  function applyLang() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "en" ? "ltr" : "rtl";
    document.title = lang === "en" ? "Malfa: Staff" : "ملفى: بوابة الموظفين";
    U.netError = t("net_error"); U.cancelLabel = t("cancel"); U.okLabel = t("ok"); U.closeLabel = t("close");
    U.reqLabel = lang === "en" ? "Required" : "مطلوب"; U.optLabel = t("optional");
    U.errText = errText;
    U.words = lang === "en" ? { undo: "Undo", more: "More", leave_q: "Leave without sending?", leave_text: "What you filled in was not sent.", leave_yes: "Leave", leave_no: "Keep editing", prev: "Previous", next: "Next" }
      : { leave_q: "تطلع بدون إرسال؟", leave_text: "اللي كتبته ما انرسل.", leave_yes: "اطلع", leave_no: "كمّل" };
  }
  applyLang();
  const store = {   // small things this phone remembers; never anything about pay
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* storage off */ } },
  };
  const say = (e) => toast(errText(e.message), true);
  const typeName = (k) => (S.types && S.types[k] ? pick(S.types[k].ar, S.types[k].en) : k);
  const docName = (k, ar) => (T["dt_" + k] ? t("dt_" + k) : ar || k);

  const root = document.getElementById("app");
  const S = { me: null, types: null, balance: null, tempPin: null };
  U.onAuthError = (err) => { if (err.status === 401) { S.me = null; renderLogin(); } };

  async function setLang(l) {
    lang = l; store.set("mhr_lang", l); applyLang();
    if (S.me) { api("POST", "/api/portal/lang", { lang: l }).catch(() => {}); shell(); route(); } else renderLogin();
  }

  // ---------------------------------------------------------------- pieces
  // A colour only when something is out of the ordinary: a normal day needs no label.
  const ST_CLS = { in_progress: "ok", late: "warn", absent: "bad", not_in_yet: "warn", missing_punch: "warn", off_worked: "info",
    holiday_worked: "info", leave: "info", holiday: "adobe", unscheduled: "warn" };
  function stKey(r) { return r.flags && r.flags.includes("missing_punch") && r.status !== "missing_punch" ? "missing_punch" : r.status; }
  function stChip(r) {
    const key = stKey(r);
    return h("span", { class: "chip " + (ST_CLS[key] || ""), text: key === "leave" ? typeName(r.leave_type) : t("st_" + key) });
  }
  const rqChip = (s) => h("span", { class: "chip " + ({ approved: "ok", paid_off: "ok", rejected: "bad", declined: "bad" }[s] || ""), text: t("rq_" + s) });
  // a grouped-list row: a link, a button, or plain text
  const row = (attrs, ...kids) => {
    const a = Object.assign({}, attrs || {});
    const cls = a.cls; delete a.cls;
    a.class = "row" + (a.href || a.onclick ? " link" : "") + (cls ? " " + cls : "");
    if (a.onclick && !a.href) a.type = "button";
    return h(a.href ? "a" : a.onclick ? "button" : "div", a, kids);
  };
  const main = (title, sub) => h("span", { class: "rm" }, h("span", { class: "m", text: title }), sub ? h("span", { class: "s", text: sub }) : null);
  const sec = (label, extra) => h("div", { class: "sec" }, h("h2", { text: label }), extra || null);
  const list = (...rows) => h("div", { class: "list" }, rows);
  const none = (text) => list(row(null, h("p", { class: "empty muted", text })));
  const ico = (name, cls) => h("span", { class: "rico" + (cls ? " " + cls : "") }, icon(name));
  const hhmm = (s) => time("x " + s).replace(" ", "\u00a0");
  const range = (a, b) => `${hhmm(a)} – ${hhmm(b)}`;
  const cap = (s) => String(s).replace(/^ال/, "");
  const shiftIcon = (st) => { const hr = Number(String(st || "12").slice(0, 2)); return hr >= 15 || hr < 4 ? "moon" : "sun"; };
  const dates = (a, b) => (a === b ? dayShort(a) : `${date(a, { day: "numeric", month: "short" })} – ${date(b, { day: "numeric", month: "short" })}`);
  const cancelBtn = (onYes, label) => h("button", { class: "btn sm quiet", type: "button", "aria-label": `${t("cancel_req")}: ${label || ""}`, text: t("cancel"), onclick: async (ev) => {
    ev.stopPropagation();
    if (!await U.confirmBox(t("cancel_q"), label || "", t("cancel_req"), true, t("keep"))) return;
    try { await onYes(); toast(t("rq_cancelled")); route(); } catch (e) { say(e); }
  } });
  // one choice out of a few, each with its own line of explanation (instead of a closed menu)
  function choice(name, options, value, onpick) {
    const box = h("div", { class: "list choice", role: "radiogroup" });
    for (const [v, title, sub] of options) {
      const inp = h("input", { type: "radio", name, value: v, checked: String(v) === String(value) });
      inp.addEventListener("change", () => onpick && onpick(v));
      box.appendChild(h("label", { class: "row link" }, main(title, sub), inp));
    }
    box.value = () => { const c = box.querySelector("input:checked"); return c ? c.value : null; };
    return box;
  }
  // Six dots like the phone's own lock screen. The real field sits on top, so keyboards, password managers and screen readers work as usual.
  function pinField(name, label, auto) {
    const inp = h("input", { name, type: "password", inputmode: "numeric", autocomplete: auto || "off", maxlength: 6, pattern: "[0-9]*", "aria-label": label });
    const dots = [...Array(6)].map(() => h("i"));
    const eye = h("button", { class: "eye", type: "button", "aria-label": t("show_pin"), "aria-pressed": "false" }, icon("eye"));
    const box = h("div", { class: "pinbox" }, h("span", { class: "dots", "aria-hidden": "true", dir: "ltr" }, dots), inp, eye);
    const draw = () => dots.forEach((d, i) => { const c = inp.value[i]; d.className = c ? "on" : i === inp.value.length ? "next" : ""; d.textContent = c && inp.type === "text" ? c : ""; });
    inp.addEventListener("input", () => { inp.value = inp.value.replace(/[٠-٩]/g, (x) => x.charCodeAt(0) - 1632).replace(/\D/g, ""); draw(); if (inp.value.length === 6 && box.onfull) box.onfull(); });
    eye.addEventListener("click", () => { const on = inp.type === "password"; inp.type = on ? "text" : "password"; eye.setAttribute("aria-pressed", String(on)); draw(); inp.focus(); });
    draw();
    return Object.assign(box, { input: inp, reset() { inp.value = ""; draw(); inp.focus(); }, shake() { box.classList.remove("shake"); void box.offsetWidth; box.classList.add("shake"); } });
  }

  // ---------------------------------------------------------------- login
  function loginShell(...kids) {
    const langBtn = h("button", { class: "langbtn", type: "button", lang: lang === "en" ? "ar" : "en", text: t("switch_to"), onclick: () => setLang(lang === "en" ? "ar" : "en") });
    clear(root).appendChild(h("main", { class: "login-p" }, langBtn, h("div", { class: "box" }, kids), h("div", { class: "palace", "aria-hidden": "true" }, h("i", { class: "base" }), h("i", { class: "lit win" }))));
  }
  function renderLogin() {
    S.tempPin = null;
    const id = input("login", store.get("mhr_no") || "", { autocomplete: "username", inputmode: "numeric", dir: "ltr", required: true, id: "login-id" });
    const pin = pinField("pin", t("pin_label"), "current-password");
    const err = h("p", { class: "err", role: "alert" });
    const btn = h("button", { class: "btn primary block", type: "submit", text: t("enter") });
    const form = h("form", { novalidate: true },
      h("div", { class: "lf" }, h("label", { for: "login-id", text: t("id_label") }), id),
      h("div", { class: "lf" }, h("span", { class: "lb", "aria-hidden": "true", text: t("pin_label") }), pin), err, btn,
      h("p", { class: "foot", text: t("forgot") }));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault(); err.textContent = "";
      if (!id.value.trim()) return id.focus();
      if (pin.input.value.length < 6) return pin.input.focus();
      btn.disabled = true;
      try {
        const r = await api("POST", "/api/portal/login", { login: id.value, pin: pin.input.value });
        store.set("mhr_no", id.value.trim()); S.fresh = true;
        if (r.must_change_pin) S.tempPin = pin.input.value;
        if (r.lang && r.lang !== lang && !store.get("mhr_lang")) { lang = r.lang; applyLang(); }
        boot();
      } catch (e) {
        btn.disabled = false;
        err.textContent = errText(e.message);
        if (e.status === 401) { pin.shake(); pin.reset(); }
      }
    });
    loginShell(h("h1", { class: "sr-only", text: lang === "en" ? "Malfa staff portal" : "ملفى: بوابة الموظفين" }),
      h("img", { class: "login-logo", src: "/static/shared/brand/malfa-logo-primary-black.svg", alt: "", width: 132, height: 101 }), form);
    if (matchMedia("(hover: hover)").matches) (id.value ? pin.input : id).focus();
  }

  // Choosing a PIN: one question on the screen at a time, moving on by itself after the sixth digit.
  function pinSteps(host, opts) {
    let cur = opts.current || null, first = null, step = opts.first ? "new" : "cur";
    const title = h("h1", { tabindex: "-1" }), sub = h("p", { class: "lead-text" }), err = h("p", { class: "err", role: "alert" });
    const dots = h("span", { class: "steps", "aria-hidden": "true" }, h("i"), h("i"));
    const slot = h("div", { class: "lf" });
    const show = (msg) => {
      const T3 = { cur: [opts.curTitle, opts.curSub], new: [t("newpin_title"), t("pin_new_sub")], rep: [t("pin_rep"), t("pin_rep_sub")] }[step];
      title.textContent = T3[0]; sub.textContent = T3[1]; err.textContent = msg || "";
      dots.className = "steps " + step;
      const box = pinField(step, T3[0], step === "cur" ? "current-password" : "new-password");
      box.onfull = () => next(box);
      clear(slot).appendChild(box); box.input.focus();
      if (msg) box.shake();
    };
    const next = async (box) => {
      const v = box.input.value;
      if (step === "cur") { cur = v; step = "new"; return show(); }
      if (step === "new") {
        if (v === cur) return show(t("pin_same"));
        if (/^(\d)\1{5}$/.test(v) || v === "123456" || v === "654321") return show(t("pin_easy"));
        first = v; step = "rep"; return show();
      }
      if (v !== first) { step = "new"; return show(t("pin_diff")); }
      try { await api("POST", "/api/portal/pin", { current: cur, new: v }); toast(t("pin_saved")); S.fresh = true; PUSH.sync(true); opts.done(); }
      catch (e) { step = opts.first ? "new" : "cur"; show(errText(e.message)); }
    };
    host.append(title, sub, slot, err, dots);
    setTimeout(show, 0);
    return host;
  }
  function renderNewPin() {
    const box = h("div", { class: "newpin" });
    loginShell(U.mark("pin-mark"), box);
    pinSteps(box, { first: true, current: S.tempPin, done: () => { S.tempPin = null; boot(); } });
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
    clear(root).appendChild(h("div", { class: "privacy" }, U.mark("privacy-mark"),
      h("h1", { text: t("privacy_title") }), h("ul", null, (lang === "en" ? en : ar).map((x) => h("li", { text: x }))), gap(10), btn));
  }

  const setBalance = (l) => { S.balance = l.balance - (l.upcoming || 0); };
  const SENT = /^#id=([\w.-]{1,40})(&en)?$/;
  async function boot() {
    // One round trip instead of three: who I am, the leave types and the home page are asked for together.
    const first = !S.me && !(location.hash || "#/").replace("#/", "") ? api("GET", "/api/portal/home").catch(() => null) : null;
    const types = S.types ? null : api("GET", "/api/portal/leave-types").catch(() => null);
    // the link in the message from the management carries his number, so the sign-in opens with it filled in
    const sent = SENT.exec(location.hash); if (sent) { store.set("mhr_no", sent[1]); if (sent[2]) { store.set("mhr_lang", "en"); lang = "en"; applyLang(); } history.replaceState(null, "", "#/"); }
    try { S.me = await api("GET", "/api/portal/me"); } catch (e) { return renderLogin(); }
    if (!store.get("mhr_lang") && S.me.lang !== lang) { lang = S.me.lang; applyLang(); }
    else if (S.me.lang !== lang) api("POST", "/api/portal/lang", { lang }).catch(() => {});        // chosen before signing in: the notices follow it too
    if (S.me.must_change_pin) return renderNewPin();
    if (!S.me.privacy_ack) return renderPrivacy();
    shell(); PUSH.sync(S.fresh); S.fresh = false;
    if (types) { const r = await types || await api("GET", "/api/portal/leave-types"); S.types = r.types; S.limits = r; setBalance(r.leave); }
    S.first = first ? await first : null;
    route();
  }

  // ---------------------------------------------------------------- shell
  const TABS = [["home", "house"], ["attendance", "clock"], ["schedule", "calendar"], ["requests", "tray"], ["account", "person"]];
  let mainEl, tabEl, navEl, navTitle, navLead;
  function shell() {
    clear(root);
    navTitle = h("span", { class: "t", "aria-hidden": "true" });
    navLead = h("span", { class: "lead" });
    navEl = h("header", { class: "navbar no-print" }, navLead, navTitle, h("span", { class: "trail" }));
    mainEl = h("main", { class: "wrap", id: "main" }, h("div", { class: "skel", "aria-hidden": "true" }, h("i"), h("i"), h("i")));
    tabEl = h("nav", { class: "tabbar no-print", "aria-label": lang === "en" ? "Sections" : "الأقسام" });
    for (const [k, ic] of TABS) tabEl.appendChild(h("a", { href: k === "home" ? "#/" : `#/${k}`, "data-tab": k }, icon(ic), h("span", { text: t(k) })));
    root.append(navEl, mainEl, tabEl);
  }
  // The number on the Requests tab: answers not seen yet, and colleagues waiting for an answer.
  function badge(count) {
    const a = tabEl && tabEl.querySelector("[data-tab=requests]"); if (!a) return;
    const old = a.querySelector(".badge"); if (old) old.remove();
    if (count) a.appendChild(h("span", { class: "badge", text: count, "aria-label": `${count} ${lang === "en" ? "new" : "جديد"}` }));
  }
  window.addEventListener("scroll", () => { if (navEl) navEl.classList.toggle("scrolled", window.scrollY > 36); }, { passive: true });
  window.addEventListener("hashchange", () => (SENT.test(location.hash) ? boot() : route(true)));
  // Opened again from the home screen after a while: the page may be from yesterday, so read it again.
  let leftAt = 0;
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { leftAt = Date.now(); return; }
    if (S.me && !S.me.must_change_pin && mainEl && Date.now() - leftAt > 30000 && !document.querySelector("dialog[open]")) route();
  });

  function page(title, extra, ...kids) {
    navTitle.textContent = title;
    return h("div", null, h("div", { class: "page-top" }, h("h1", { class: "large", tabindex: "-1", text: title }), extra || null), kids);
  }
  function backTo(href, label) {
    navEl.classList.add("has-back");
    clear(navLead).appendChild(h("a", { class: "navbtn", href }, icon("chev", "ico back"), h("span", { text: label })));
  }

  let routeSeq = 0;
  async function route(moved) {
    if (!S.me || !mainEl) return;
    const seq = ++routeSeq;
    const parts = (location.hash || "#/").split("?")[0].slice(2).split("/");
    const tab = { payslips: "account", documents: "account", more: "account" }[parts[0]] || parts[0] || "home";
    tabEl.querySelectorAll("a").forEach((a, i) => { if (TABS[i][0] === tab) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    clearInterval(S.tick);
    const slow = setTimeout(() => { mainEl.classList.add("busy"); }, 250);   // a quick answer never flashes the page
    try {
      const fn = { "": pHome, attendance: pAttendance, schedule: pSchedule, requests: pRequests, account: pAccount, more: pAccount,
        payslips: parts[1] ? pPayslip : pPayslips, documents: pDocuments }[parts[0]] || pHome;
      navEl.classList.remove("has-back"); clear(navLead);
      const view = await fn(parts[1]);
      if (seq !== routeSeq) return;
      clear(mainEl).appendChild(view);
      const h1 = view.querySelector("h1");
      if (h1) document.title = `${h1.textContent}, ${lang === "en" ? "Malfa" : "ملفى"}`;
      if (moved) { window.scrollTo(0, 0); if (h1) h1.focus({ preventScroll: true }); }   // a new page starts at its top and is read from its title
      navEl.classList.toggle("scrolled", window.scrollY > 36);
    } catch (e) {
      if (seq !== routeSeq || e.status === 401) return;
      clear(mainEl).appendChild(h("div", { class: "failed" }, icon("alert"), h("p", { text: errText(e.message) }), h("button", { class: "btn primary", type: "button", text: lang === "en" ? "Try again" : "إعادة المحاولة", onclick: () => route() })));
    } finally { clearTimeout(slow); mainEl.classList.remove("busy"); }
  }

  // ----------------------------------------------------------------- home
  async function pHome() {
    const d = S.first || await api("GET", "/api/portal/home"), sm = d.cycle.summary; S.first = null;
    setBalance(d.leave);
    navTitle.textContent = t("home");
    const card = shiftCard(d);
    const act = (label, ic, onclick) => h("button", { type: "button", onclick }, icon(ic), h("span", { text: label }));
    const figure = (label, val, cls) => h("div", { class: cls || (val === 0 || val === hm(0) ? "zero" : "") }, h("dt", { text: label }), h("dd", { text: val }));
    return h("div", { class: "home" },
      h("div", { class: "hello" }, h("div", null, h("h1", { tabindex: "-1", text: t("hello", pick(S.me.name_ar, S.me.name_en).split(" ")[0]) }),
        h("p", { text: date(d.date, { weekday: "long", day: "numeric", month: "long" }) })),
        h("button", { class: "langbtn", type: "button", lang: lang === "en" ? "ar" : "en", "aria-label": t("switch_to"), text: lang === "en" ? "ع" : "EN", onclick: () => setLang(lang === "en" ? "ar" : "en") })),
      card,
      newsSection(d.news), noticesCard(),
      sec(t("this_week")), weekStrip(d.upcoming),
      sec(t("shortcuts")),
      h("div", { class: "quick" }, act(t("new_leave"), "leaf", () => leaveForm()), act(t("new_advance"), "money", advanceForm),
        act(t("new_swap"), "swap", () => { location.hash = "#/schedule"; }), act(t("payslip_q"), "doc", () => { location.hash = "#/payslips"; })),
      sec(t("cyc"), h("span", { class: "s", text: dates(d.cycle.start, d.cycle.end) })),
      h("a", { class: "figures", href: "#/attendance" }, h("dl", null,
        figure(t("present_days"), sm.present), figure(t("absent_days"), sm.absent, sm.absent ? "bad" : "zero"),
        figure(t("late_early"), hm(sm.late + (sm.early || 0))), figure(t("ot_total"), hm(sm.ot + (sm.excess || 0))))),
      h("p", { class: "foot", text: t("pays", date(d.cycle.pay_date, { day: "numeric", month: "long" })) }),
      sec(t("leave_balance")),
      list(row({ onclick: () => leaveForm() }, main(daysLabel(Math.floor(S.balance * 2) / 2), d.leave.upcoming ? t("booked", daysLabel(d.leave.upcoming)) : t("balance_note")),
        h("span", { class: "go", text: t("request_it") }), chev())),
      homeScreenCard());
  }

  function weekStrip(days) {
    return h("a", { class: "week", href: "#/schedule", "aria-label": t("schedule") }, days.map((u, i) => h("span", { class: "d" + (i === 0 ? " today" : "") + (u.shift && !u.leave && !u.holiday ? "" : " free") },
      h("span", { class: "w", text: cap(U.dayName(u.date)) }), h("b", { text: U.parseD(u.date).getDate() }),
      h("span", { class: "h", text: u.leave ? t("leave") : u.holiday || !u.shift ? t("day_off_short") : hhmm(u.start).replace(":00", "") }))));
  }

  // ---------------------------------------------------------------- the shift card
  // One card answers three questions: what is my shift, where do I stand, what do I press now.
  // Salwa Palace is its clock: the drawing and its windows light up from the start of the shift to this minute.
  const MIN = 60000, DUE = 10 * MIN, SOON = 120 * MIN, EARLY = 30 * MIN;
  const stamp = (ts) => new Date(String(ts).replace(" ", "T"));
  function span(u) {
    const at = (x) => { const v = U.parseD(u.date), [hh, mm] = x.split(":").map(Number); v.setHours(hh, mm, 0, 0); return v; };
    const a = at(u.start), b = at(u.end); if (b <= a) b.setDate(b.getDate() + 1);
    return [a, b];
  }
  const clock = (d) => [d.getHours(), d.getMinutes()].map((x) => String(x).padStart(2, "0")).join(":");
  const mins = (ms) => hm(Math.max(0, Math.round(ms / MIN)));

  /** What the card says and which button it shows, from the server's answer and the clock. Buttons: main | quiet | link | fix | null */
  function readShift(d, now) {
    const u = d.upcoming[0] || {}, r = d.today || {}, mp = d.mobile_punch || {};
    const P = r.punches || [], on = !!u.shift && !u.leave && !u.holiday;
    // on a shift the first punch is in and the last one is out; on a rest day they alternate, so an odd number means he is in
    const open = !on && P.length % 2 === 1, first = (open ? P[P.length - 1] : P[0]) || null, last = !open && P.length > 1 ? P[P.length - 1] : null;
    const [a, b] = u.shift ? span(u) : [null, null];
    const nx = d.upcoming.slice(1).find((x) => x.shift && !x.leave && !x.holiday);
    const next = nx ? t("sc_next", U.dayName(nx.date, true), hhmm(nx.start)) : t("sc_nonext");
    const s = { shift: on ? u : null, a, b, from: 0, to: 0, now: null, kind: on ? (first ? "out" : "in") : open ? "out" : "in" };
    const pct = (x) => Math.max(0, Math.min(1, (x - a) / (b - a)));
    if (on && first) { s.from = pct(stamp(first)); s.to = last ? pct(stamp(last)) : pct(now); }
    if (on && !last && now >= a && now <= b) s.now = pct(now);
    const set = (state, head, sub, btn, label) => Object.assign(s, { state, head, sub, btn: mp.enabled || btn === "fix" ? btn : null, label, device: !mp.enabled && !!btn });
    if (r.status === "exempt" || (!mp.enabled && !on && !u.leave && !u.holiday && r.status !== "off")) return set("exempt", t("sc_exempt"), t("sc_exempt2"), null);
    if (first && on && now >= b - DUE && (!last || stamp(last) < b - EARLY))
      return set("due", now < b ? t("sc_ends", hhmm(u.end)) : t("sc_ended", hhmm(u.end)), last ? t("sc_lastout", time(last)) : t("sc_dont"), "main", t("p_out"));
    if (last) return set("done", t("sc_done"), t("sc_sum", time(first), time(last), mins(stamp(last) - stamp(first))), "link", t(on ? "p_again" : "p_back"));
    if (first) return set("on", t("sc_on", time(first)), on ? t("sc_left", mins(b - now)) : t("sc_sofar", mins(now - stamp(first))), "quiet", t("p_out"));
    if (on && now < a) return set("before", t("sc_before", hhmm(u.start)), t("sc_in", mins(a - now)), a - now <= SOON ? "main" : "quiet", t("p_in"));
    if (on && now < b) return set("late", t("sc_late", hhmm(u.start)), now - a < 60000 ? t("sc_now") : t("sc_ago", mins(now - a)), "main", t("p_in"));
    if (on) return set("missed", t("sc_missed"), t("sc_was", hhmm(u.start), hhmm(u.end)), "fix", t("p_fix"));
    if (u.leave) return set("leave", typeName(u.leave), next, "link", t("p_offin"));
    if (u.holiday) return set("holiday", u.holiday, next, "link", t("p_offin"));
    if (r.status === "unscheduled") return set("nosched", t("sc_nosched"), t("sc_nosched2"), "quiet", t("p_in"));
    return set("off", t("sc_off"), next, "link", t("p_offin"));
  }

  const position = (opts) => new Promise((ok, no) => navigator.geolocation.getCurrentPosition(ok, no, opts));
  const isIOS = U.isIOS;
  let askedLocation = false;

  function shiftCard(d) {
    const el = h("section", { class: "shift", "aria-labelledby": "sh-head" });
    const live = h("p", { class: "sr-only", role: "status" });
    let sig = "", busy = false, s, btn, note, palace;

    function paint(force) {
      if (busy && !force) return;
      s = readShift(d, new Date());
      const key = [s.state, s.head, s.sub, s.btn].join("|");
      if (key !== sig || force) {
        const had = btn && document.activeElement === btn;
        sig = key; el.dataset.state = s.state;
        const name = s.shift ? h("p", { class: "sh-name" }, icon(shiftIcon(s.shift.start)), h("span", { text: pick(s.shift.shift.name, s.shift.shift.name_en) }),
          h("span", { class: "sr-only", text: t("sc_span", hhmm(s.shift.start), hhmm(s.shift.end)) })) : null;
        palace = h("div", { class: "palace", "aria-hidden": "true" }, h("i", { class: "base" }), h("i", { class: "lit" }), h("i", { class: "lit win" }), h("span", { class: "now" }));
        const axis = s.shift ? h("div", { class: "axis", "aria-hidden": "true" }, h("span", { text: hhmm(s.shift.start) }), h("span", { text: hhmm(s.shift.end) })) : null;
        btn = s.btn ? h("button", { class: `punch ${s.btn}`, type: "button", onclick: s.btn === "fix" ? () => fixForm(d.today) : press },
          s.btn === "link" ? null : icon(s.btn === "fix" ? "clock" : "finger"), h("span", { text: s.label })) : null;
        note = h("div", { class: "sh-note" }, s.device ? h("p", { text: t("p_device") }) : s.btn === "main" || s.btn === "quiet" ? h("p", { text: t("p_note") }) : null);
        clear(el).append(...[name, h("h2", { id: "sh-head", text: s.head }), h("p", { class: "sh-sub", text: s.sub }), palace, axis, btn, note, live].filter(Boolean));
        if (had && btn) btn.focus({ preventScroll: true });
      }
      // the first window lights at the punch itself, not an hour later
      light(s.from, s.state === "on" ? Math.min(1, Math.max(s.to, s.from + 0.12)) : s.to, s.now);
    }
    // from/to/now are shares of the shift; the lit part starts on the side the language starts on
    function light(from, to, now) {
      const rtl = document.documentElement.dir === "rtl", x = `${(from * 100).toFixed(2)}%`, y = `${((1 - to) * 100).toFixed(2)}%`;
      palace.style.setProperty("--l", rtl ? y : x); palace.style.setProperty("--r", rtl ? x : y);
      palace.classList.toggle("dark", to <= from);
      palace.classList.toggle("at", now !== null); if (now !== null) palace.style.setProperty("--n", `${(now * 100).toFixed(2)}%`);
    }
    const label = (text, ic) => { clear(btn).append(...[ic ? icon(ic) : null, h("span", { text })].filter(Boolean)); };
    const wait = (text) => { busy = true; btn.classList.add("busy"); btn.setAttribute("aria-disabled", "true"); label(text, "pin"); live.textContent = text; };
    function refuse(title, text, how, quiet) {
      busy = false; btn.classList.remove("busy"); btn.removeAttribute("aria-disabled");
      if (s.btn === "link") btn.className = "punch quiet";
      live.textContent = "";
      if (!quiet) { label(t("p_retry"), "finger"); btn.focus({ preventScroll: true }); }
      clear(note).appendChild(h("div", { class: "refused", role: "alert" }, icon("alert"), h("div", null, h("b", { text: title }), h("p", { text }),
        how ? h("button", { class: "howto", type: "button", text: t("mp_how"), onclick: locationHelp }) : null)));
      if (!quiet) note.scrollIntoView({ block: "nearest" });
    }
    async function press() {
      if (busy) return;
      const now = new Date(), sure = (end) => U.alertBox(t("p_early_q", hhmm(clock(end))), t("p_early_t", mins(end - new Date())), t("p_yes_out"), { cancel: t("p_not_yet") });
      let confirm = false;
      if (s.kind === "out" && s.shift && now < s.b - EARLY / 2) { if (!await sure(s.b)) return; confirm = true; }
      if (!window.isSecureContext || !navigator.geolocation) return refuse(t("p_not"), t("mp_insecure", "https://" + location.host));
      wait(t("mp_locating"));
      let pos;
      try { pos = await position({ enableHighAccuracy: true, timeout: 20000, maximumAge: 0 }); }
      catch (err) { return refuse(t("p_not"), t(err.code === 1 ? "mp_blocked2" : err.code === 3 ? "mp_timeout" : "mp_unavail"), err.code !== 3); }
      wait(t("mp_sending"));
      let r;
      const send = () => api("POST", "/api/portal/punch", { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy, confirm });
      try {
        r = await send();
        if (r.needs_confirm) {      // the server asks too, in case this page was opened before the shift changed
          if (!await sure(stamp(r.shift_end))) { busy = false; return paint(true); }
          confirm = true; r = await send();
        }
      }
      catch (e) { return e.status === 429 ? refuse(t("p_already"), errText(e.message)) : refuse(t("p_not"), e.status ? errText(e.message) : t("p_net")); }
      if (navigator.vibrate) navigator.vibrate(40);
      done(r.kind, r.ts);
    }
    // The calm moment: the button says it is saved, and the palace lights up from end to end.
    async function done(kind, ts) {
      const text = t(kind === "out" ? "p_done_out" : "p_done_in", time(ts));
      btn.className = "punch saved"; btn.removeAttribute("aria-disabled"); label(text, "check"); live.textContent = text;
      note.style.minHeight = `${note.offsetHeight}px`; clear(note).appendChild(h("p", { text: "\u00a0" })); el.querySelector(".sh-sub").textContent = "\u00a0";
      light(s.from, 1, null);
      store.set("mhr_punched", "1");
      const [fresh] = await Promise.all([api("GET", "/api/portal/home").catch(() => null), new Promise((ok) => setTimeout(ok, 2200))]);
      busy = false;
      if (!el.isConnected) return;
      if (fresh) { d = fresh; paint(true); live.textContent = text; } else route();
    }
    paint(true);
    clearInterval(S.tick);
    S.tick = setInterval(() => { if (!document.hidden) paint(); }, 15000);

    // Ask for location when the page opens, so the phone's own question comes before the first punch, not in the middle of it.
    if (s.btn && s.btn !== "fix" && window.isSecureContext && navigator.geolocation) {
      const blocked = () => { if (!busy) refuse(t("mp_off"), t("mp_blocked2"), true, true); };
      const ask = () => { if (askedLocation) return; askedLocation = true; position({ enableHighAccuracy: false, timeout: 15000, maximumAge: 600000 }).catch((err) => { if (err.code === 1) blocked(); }); };
      const q = navigator.permissions && navigator.permissions.query ? navigator.permissions.query({ name: "geolocation" }) : Promise.reject();
      q.then((st) => { st.onchange = () => { if (el.isConnected && st.state === "granted") paint(true); }; if (st.state === "prompt") ask(); else if (st.state === "denied") setTimeout(blocked, 0); }).catch(ask);
    }
    return el;
  }
  function locationHelp() {
    const steps = T[isIOS() ? "mp_ios" : "mp_android"][lang === "en" ? 1 : 0];
    modal(t("mp_how"), h("ol", { class: "steps-list" }, steps.map((x) => h("li", { text: x }))), [{ label: t("close") }]);
  }

  // ---------------------------------------------------------------- new for you
  // What waits for him, then what was decided or changed. The server keeps the list, so both his phones agree on what he has put away.
  const putAway = (keys) => (keys.length ? api("POST", "/api/portal/news-seen", { keys }).catch(() => {}) : null);
  const ANSWERS = ["swap_ask", "leave", "advance", "swap", "correction"];
  function newsItem(x) {
    const st = { approved: "nw_yes", rejected: "nw_no", cancelled: "nw_cancel", declined: "nw_declined" }[x.status];
    const why = x.admin_note ? (x.status === "approved" ? x.admin_note : t("nw_reason", x.admin_note)) : null;
    const said = (what, icon_, more) => ({ icon: icon_, title: t(st, what), body: why || more || null });
    switch (x.kind) {
      case "missing": return { icon: "clock", title: t(x.day.in ? "nw_miss_out" : "nw_miss_in", dayShort(x.day.date)), body: t("nw_miss_sub"), act: { label: t("fix_it"), run: () => fixForm(x.day) }, tone: "act" };
      case "swap_ask": return { icon: "swap", title: t("asks_you", pick(x.requester_ar, x.requester_en)), body: dayShort(x.date), act: { label: t("see"), run: () => answerSwap(x) }, tone: "act" };
      case "leave": return said(`${typeName(x.leave_type)} ${dates(x.start_date, x.end_date)}`, "leaf");
      case "correction": return said(t("nw_fix", dayShort(x.date)), "clock");
      case "advance": return said(t("nw_adv", n(x.approved_amount || x.amount)), "money", x.monthly_installment ? t("installment", n(x.monthly_installment)) : null);
      case "swap": return said(t("nw_swap", dayShort(x.date), x.mine ? pick(x.target_ar, x.target_en) : pick(x.requester_ar, x.requester_en)), "swap");
      case "payslip": return { icon: "money", title: t("nw_slip", date(x.cycle_end, { month: "long" })), act: { label: t("see"), href: `#/payslips/${x.id}` } };
      case "schedule": return { icon: "calendar", title: t("nw_shift", dayShort(x.date)), body: x.shift ? `${pick(x.shift.name, x.shift.name_en)} ${range(x.start, x.end)}` : t("off") };
      case "document": return { icon: "doc", title: t(x.days_left < 0 ? "nw_doc_past" : "nw_doc", docName(x.type, x.type_ar), date(x.expiry_date, { day: "numeric", month: "long" })), body: t("nw_doc_sub"), tone: x.days_left < 0 ? "act" : null };
      default: return { icon: "bell", title: pick(x.title, x.title_en), body: pick(x.body, x.body_en) };
    }
  }
  function newsSection(news) {
    const items = news.map((x) => Object.assign({ key: x.key, kind: x.kind }, newsItem(x))), LIMIT = 3;
    const count = () => badge(items.filter((x) => ANSWERS.includes(x.kind)).length);
    count();
    if (!items.length) return null;
    const box = list(), wrap = h("section", { class: "news" }, sec(t("nw_title")), box);
    const draw = (limit) => {
      clear(box);
      for (const x of items.slice(0, limit)) {
        const finish = () => {
          putAway([x.key]);
          const i = items.indexOf(x); items.splice(i, 1); count();
          if (!items.length) return wrap.remove();
          draw(Math.max(LIMIT, limit - 1));
          const b = box.querySelectorAll("button, a")[Math.min(i, items.length - 1)]; if (b) b.focus({ preventScroll: true });
        };
        const b = !x.act ? h("button", { class: "btn sm quiet", type: "button", text: t("nw_ok"), onclick: finish })
          : x.act.href ? h("a", { class: "btn sm", href: x.act.href, text: x.act.label, onclick: () => putAway([x.key]) }) : h("button", { class: "btn sm", type: "button", text: x.act.label, onclick: x.act.run });
        b.setAttribute("aria-label", `${b.textContent}: ${x.title}`);
        box.appendChild(row({ cls: x.tone || "" }, ico(x.icon), main(x.title, x.body), b));
      }
      if (items.length > limit) box.appendChild(row({ cls: "center", onclick: () => draw(99) }, h("span", { text: t("nw_all", items.length) })));
    };
    draw(LIMIT);
    return wrap;
  }

  // Notifications: offered once on the home page, and always found under the account.
  const PUSH = U.notices("/api/portal/push");
  PUSH.onOpen((hash) => { if (location.hash === hash) route(true); else location.hash = hash; });
  async function turnOn() {
    const r = await PUSH.enable();
    if (r === "on") toast(t("nt_done")); else if (r === "silent") toast(t("nt_silent"), true, { ms: 7000 }); else if (r === "denied") noticesSheet();
    return r === "on" || r === "silent";
  }
  function noticesSheet() {
    const st = PUSH.state(), ios = isIOS(), again = () => { if ((location.hash || "").startsWith("#/account")) route(); };
    const steps = (k) => h("ol", { class: "steps-list" }, T[k][lang === "en" ? 1 : 0].map((x) => h("li", { text: x })));
    const lead = (k) => h("p", { class: "prose", text: t(k) });
    if (st === "on") modal(t("nt_title"), lead("nt_is_on"), [{ label: t("close") }, { label: t("nt_disable"), kind: "danger", run: async () => { await PUSH.disable(); toast(t("nt_stopped")); again(); } }]);
    else if (st === "off") modal(t("nt_title"), lead("nt_what"), [{ label: t("nt_enable"), kind: "primary", run: async () => { await turnOn(); again(); } }], { guard: false });
    else modal(t("nt_title"), h("div", null, lead(st === "install" ? "nt_ios" : st === "denied" ? "nt_denied" : "nt_no"), st === "no" ? null : [gap(14), steps(st === "install" ? "hs_ios" : ios ? "nt_deny_ios" : "nt_deny_android")]), [{ label: t("close") }]);
  }
  function noticesCard() {
    if (!S.me.push || PUSH.state() !== "off" || store.get("mhr_nt_later") === "1") return null;
    const card = h("section", { class: "hs-card nt-card" }, h("div", { class: "hs-head" }, ico("bell"), h("div", null, h("h2", { text: t("nt_card") }), h("p", { text: t("nt_what") }))),
      h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "button", text: t("nt_enable"), onclick: async (ev) => { const b = ev.currentTarget; b.disabled = true; try { if (await turnOn()) card.remove(); } catch (e) { say(e); } b.disabled = false; } }),
        h("button", { class: "btn quiet", type: "button", text: t("nt_later"), onclick: () => { store.set("mhr_nt_later", "1"); card.remove(); } })));
    return card;
  }

  // Offered once, after the first punch has worked: how to keep the site as an app icon.
  let installEvent = null;
  window.addEventListener("beforeinstallprompt", (ev) => { ev.preventDefault(); installEvent = ev; });
  function homeScreenCard() {
    if (U.standalone() || store.get("mhr_hs_done") === "1" || (store.get("mhr_punched") !== "1" && !(S.me.push && PUSH.state() === "install"))) return null;
    const ios = isIOS(), steps = T[ios ? "hs_ios" : "hs_android"][lang === "en" ? 1 : 0];
    const card = h("section", { class: "hs-card" },
      h("div", { class: "hs-head" }, U.appIcon(), h("div", null, h("h2", { text: t("hs_title") }), h("p", { text: t("hs_sub") }))),
      h("ol", { class: "steps-list" }, steps.map((x) => h("li", { text: x }))),
      h("div", { class: "btn-row" },
        !ios && installEvent ? h("button", { class: "btn primary", type: "button", text: t("hs_install"), onclick: async () => {
          installEvent.prompt(); await installEvent.userChoice.catch(() => null); installEvent = null; done();
        } }) : null,
        h("button", { class: "btn quiet", type: "button", text: t("hs_done"), onclick: () => done() })));
    const done = () => { store.set("mhr_hs_done", "1"); card.remove(); };
    return card;
  }

  // ------------------------------------------------------------ attendance
  let cycleEnd = null;
  const needsFix = (r) => ["absent", "late", "missing_punch"].includes(stKey(r)) || r.early > 0;
  const canFix = (r) => r.date >= U.addDays(U.isoToday(), -45) && r.date <= U.isoToday() && (needsFix(r) || ["off", "off_worked", "holiday", "unscheduled"].includes(r.status));
  async function pAttendance() {
    const [d, fx] = await Promise.all([api("GET", "/api/portal/attendance" + (cycleEnd ? `?cycle_end=${cycleEnd}` : "")),
      api("GET", "/api/portal/attendance-requests").catch(() => ({ requests: [] }))]);
    const sm = d.summary, today = U.isoToday();
    const pending = new Map(fx.requests.filter((x) => x.status === "pending").map((x) => [x.date, x]));
    const days = list();
    for (const r of d.days.slice().reverse()) {
      if (["not_employed", "untracked", "upcoming", "exempt"].includes(r.status)) continue;
      const key = stKey(r), bits = [];
      if (r.late) bits.push(t("late_by", hm(r.late)));
      if (r.early) bits.push(t("early_by", hm(r.early)));
      if (r.ot + (r.excess || 0)) bits.push(t("ot_by", hm(r.ot + (r.excess || 0))));
      if (pending.has(r.date)) bits.push(t("fix_pending"));
      const title = r.in || r.out ? `${r.in ? time(r.in) : "؟"} – ${r.out ? time(r.out) : r.status === "in_progress" ? "…" : "؟"}`.replace(/؟/g, lang === "en" ? "?" : "؟") : key === "leave" ? typeName(r.leave_type) : t("st_" + key);
      const fixable = ["absent", "missing_punch"].includes(key) && !pending.has(r.date);
      days.appendChild(row({ onclick: () => dayDetail(r, pending.get(r.date)), cls: "day" + (r.in || r.out ? "" : " still") }, dayCol(r.date, r.date === today), main(title, bits.join(SEP())),
        fixable ? h("span", { class: "chip " + ST_CLS[key], text: key === "absent" ? t("st_absent") : t("fix_it") }) : (r.in || r.out) && !["present", "late"].includes(key) ? stChip(r) : null, chev()));
    }
    const arrow = (end, label, back) => h("button", { class: "round", type: "button", "aria-label": label, disabled: !end, onclick: () => { cycleEnd = end; route(); } }, icon("chev", back ? "ico back" : "ico fwd"));
    const fig = (label, val, cls) => h("div", { class: cls || (val === 0 || val === hm(0) ? "zero" : "") }, h("dt", { text: label }), h("dd", { text: val }));
    return page(t("attendance"), null,
      h("div", { class: "cycle" }, arrow(d.prev_end, t("prev"), true), h("b", { text: dates(d.start, d.end) }), arrow(d.next_end, t("next"), false)),
      h("div", { class: "figures" }, h("dl", null, fig(t("present_days"), sm.present), fig(t("absent_days"), sm.absent, sm.absent ? "bad" : "zero"),
        fig(t("late_early"), hm(sm.late + (sm.early || 0))), fig(t("ot_total"), hm(sm.ot + (sm.excess || 0))))),
      gap(16), days.children.length ? days : none(t("no_days")));
  }
  const gap = (px) => h("div", { style: { height: px + "px" } });
  const dayCol = (iso, today) => h("span", { class: "date" + (today ? " today" : "") }, h("b", { text: U.parseD(iso).getDate() }), h("span", { text: cap(U.dayName(iso)) }));
  const kv = (k, v, cls) => (v ? row({ cls }, main(k), h("span", { class: "val", text: v })) : null);

  function dayDetail(r, sent) {
    const mobile = (i) => ((r.sources || [])[i] === "mobile" ? ` (${t("mp_from_phone")})` : ""), key = stKey(r), P = r.punches || [];
    const body = h("div", null, ["present", "in_progress"].includes(key) ? null : h("p", { class: "lead-chip" }, stChip(r)),
      list(kv(t("plan"), r.start ? `${pick(r.shift_name, r.shift_name_en) || ""} ${time(r.start)} – ${time(r.end)}`.trim() : t("off")),
        kv(t("in"), r.in ? time(r.in) + mobile(0) : r.start ? "—" : null), kv(t("out"), r.out ? time(r.out) + mobile(P.length - 1) : r.start ? "—" : null),
        kv(t("late_w"), r.late ? hm(r.late) : null), kv(t("early_w"), r.early ? hm(r.early) : null),
        kv(t("ot_total"), r.ot + (r.excess || 0) ? hm(r.ot + (r.excess || 0)) : null), kv(t("worked"), r.worked ? hm(r.worked) : null)),
      sent ? h("p", { class: "group-note", text: `${t("fix_pending")}: ${t("k_" + sent.kind)}${sent.time ? " " + hhmm(sent.time) : ""}` }) : null);
    const m = modal(dayShort(r.date), body, [
      canFix(r) && !sent ? { label: t("fix_req"), kind: "primary", run: () => { m.close(); fixForm(r); return false; } } : null,
      { label: t("close") }].filter(Boolean));
  }

  function fixForm(r) {
    const key = stKey(r), empty = !r.in && !r.out, worked = ["off", "off_worked", "holiday", "unscheduled"].includes(r.status), kinds = [];
    if (empty) kinds.push(["missing_both", t("fix_both")]);
    if (!r.in) kinds.push(["missing_in", t("fix_in")]);
    if (!r.out && !(empty && worked)) kinds.push(["missing_out", t("fix_out")]);
    if (!worked) kinds.push(["excuse", t("fix_excuse")]);
    const first = key === "missing_punch" ? (r.in ? "missing_out" : "missing_in") : key === "late" || r.early ? "excuse" : kinds[0][0];
    const tin = input("tin", r.start ? r.start.slice(11, 16) : "", { type: "time" }), tout = input("tout", r.end ? r.end.slice(11, 16) : "", { type: "time" });
    const fin = field(t("t_in"), tin), fout = field(t("t_out"), tout), fp = U.filePicker(t("attach_file")), fileWrap = h("div", { class: "field" }, fp.el);
    const kind = choice("kind", kinds, first, () => sync());
    const sync = () => {
      const k = kind.value();
      fin.classList.toggle("hidden", !["missing_both", "missing_in"].includes(k)); fout.classList.toggle("hidden", !["missing_both", "missing_out"].includes(k));
      fileWrap.classList.toggle("hidden", k !== "excuse");
    };
    sync();
    const f = h("div", null, r.start ? h("p", { class: "sheet-lead", text: t("sc_was", time(r.start), time(r.end)) }) : null, kind, gap(16),
      h("div", { class: "grid" }, fin, fout, field(t("reason"), input("note", "", { placeholder: t("optional") })), fileWrap),
      h("p", { class: "group-note", text: t("fix_hint") }));
    modal(t("fix_title", dayShort(r.date)), f, [{ label: t("send"), kind: "primary", run: async () => {
      const k = kind.value(), note = f.querySelector("[name=note]").value, send = (kd, tm, file) => api("POST", "/api/portal/attendance-requests", { date: r.date, kind: kd, time: tm, time_out: kd === "missing_both" ? tout.value : null, note, file });
      await send(k, k === "missing_out" ? tout.value : k === "excuse" ? null : tin.value, k === "excuse" ? await U.fileToB64(fp.input.files[0]) : null);
      toast(t("sent")); route();
    } }, { label: t("cancel") }]);
  }

  // -------------------------------------------------------------- schedule
  async function pSchedule() {
    const d = await api("GET", "/api/portal/schedule");
    const today = d.days.length ? d.days[0].date : U.isoToday();
    const out = h("div"); let box = null, week = -1;
    // weeks run Sunday to Saturday, like the café's own rest-day rule
    d.days.forEach((u) => {
      const w = Math.round((U.parseD(u.date) - U.parseD(today)) / 864e5 + U.parseD(today).getDay()), k = Math.floor(w / 7);
      if (k !== week) { week = k; box = list(); out.append(sec(t(["this_wk", "next_wk", "after_wk"][k] || "after_wk")), box); }
      const on = u.shift && !u.leave && !u.holiday, can = u.date > today && !u.leave;
      box.appendChild(row({ onclick: can ? () => swapForm(u) : null, cls: "day" + (on ? "" : " still") }, dayCol(u.date, u.date === today),
        main(on ? range(u.start, u.end) : u.leave ? typeName(u.leave) : u.holiday || t("off"), on ? pick(u.shift.name, u.shift.name_en) : null),
        on ? icon(shiftIcon(u.start), "ico sh") : null, can ? chev() : h("span", { class: "chev" })));
    });
    return page(t("schedule"), null, h("p", { class: "subtitle", text: t("sched_sub") }), out);
  }
  const shiftWord = (sh, st, en) => (sh ? pick(sh.name, sh.name_en) + (st ? ` ${range(st, en)}` : "") : t("off"));

  async function swapForm(u) {
    const others = (await api("GET", `/api/portal/colleagues?date=${u.date}`)).colleagues, times = (sh) => shiftWord(sh, sh && sh.start, sh && sh.end);   // only people on another shift
    if (!others.length) return modal(t("swap_with", dayShort(u.date)), none(t("swap_none")), [{ label: t("close") }]);
    const after = h("div", { class: "summary-row stack" });
    const who = choice("target_id", others.map((x) => [x.id, pick(x.name_ar, x.name_en), times(x.shift)]), null, (id) => {
      const x = others.find((y) => String(y.id) === String(id));
      clear(after).append(trade(t("swap_you"), shiftWord(u.shift), shiftWord(x.shift)), trade(pick(x.name_ar, x.name_en).split(" ")[0], shiftWord(x.shift), shiftWord(u.shift)));
    });
    const f = h("div", null, h("p", { class: "sheet-lead", text: `${t("swap_you")}: ${shiftWord(u.shift, u.start, u.end)}` }), h("h3", { class: "q", text: t("swap_who") }), who, after,
      gap(16), h("div", { class: "grid" }, field(t("note"), input("note", "", { placeholder: t("optional") }))), h("p", { class: "group-note", text: t("swap_flow") }));
    modal(t("swap_with", dayShort(u.date)), f, [{ label: t("swap_send"), kind: "primary", run: async () => {
      if (!who.value()) throw new Error(t("swap_who"));
      await api("POST", "/api/portal/swaps", { date: u.date, target_id: who.value(), note: f.querySelector("[name=note]").value });
      toast(t("sent")); location.hash = "#/requests";
    } }, { label: t("cancel") }]);
  }
  // "Fahad: Night → Off", the arrow pointing the way the language reads
  const trade = (name, a, b) => h("div", { class: "trade" }, h("b", { text: name }), h("span", { text: a }), icon("chev", "ico fwd"), h("span", { text: b }));

  // The colleague sees what he gives and what he gets before he answers.
  function answerSwap(w) {
    const name = pick(w.requester_ar, w.requester_en), a = (sh) => shiftWord(sh, sh && sh.start, sh && sh.end);
    const reply = (accept) => async () => { await api("POST", `/api/portal/swaps/${w.id}/respond`, { accept }); toast(t(accept ? "rq_pending_admin" : "rq_declined")); route(); };
    modal(dayShort(w.date), h("div", null, h("p", { class: "sheet-lead", text: t("asks_you", name) }),
      h("div", { class: "summary-row stack" }, trade(t("swap_you"), a(w.mine), a(w.theirs)), trade(name.split(" ")[0], a(w.theirs), a(w.mine))),
      w.note ? h("p", { class: "quote", text: w.note }) : null, h("p", { class: "group-note", text: t("swap_flow") })),
    [{ label: t("accept"), kind: "primary", run: reply(true) }, { label: t("decline"), kind: "danger", run: reply(false) }, { label: t("close") }]);
  }

  // -------------------------------------------------------------- requests
  async function pRequests() {
    const [d, fx] = await Promise.all([api("GET", "/api/portal/requests"), api("GET", "/api/portal/attendance-requests").catch(() => ({ requests: [] }))]);
    const items = [];
    const put = (kind, x, ic, title, sub, cancel) => items.push({ kind, x, ic, title, sub, cancel, open: x.status.startsWith("pending") });
    for (const l of d.leaves) put("leave", l, "leaf", typeName(l.leave_type), `${dates(l.start_date, l.end_date)} (${daysLabel(l.days)})`, () => api("POST", `/api/portal/leaves/${l.id}/cancel`));
    for (const x of fx.requests) put("fix", x, "clock", `${t("k_" + x.kind)}${x.time ? " " + hhmm(x.time) : ""}${x.time_out ? " – " + hhmm(x.time_out) : ""}`, dayShort(x.date), () => api("POST", `/api/portal/attendance-requests/${x.id}/cancel`));
    for (const w of d.swaps) {
      const other = w.incoming ? pick(w.requester_ar, w.requester_en) : pick(w.target_ar, w.target_en);
      put("swap", w, "swap", `${t("swap_w")} ${t("with_", other)}`, dayShort(w.date), w.incoming ? null : () => api("POST", `/api/portal/swaps/${w.id}/cancel`));
    }
    for (const a of d.advances) put("adv", a, "money", t("adv_w", n(a.approved_amount || a.amount)),
      [a.monthly_installment ? t("installment", n(a.monthly_installment)) : t("over_months", monthsLabel(a.months)), a.balance ? t("adv_left", n(a.balance)) : null].filter(Boolean).join(SEP()), () => api("POST", `/api/portal/advances/${a.id}/cancel`));
    items.sort((a, b) => (a.x.created_at < b.x.created_at ? 1 : a.x.created_at > b.x.created_at ? -1 : 0));
    const forMe = items.filter((i) => i.kind === "swap" && i.x.incoming && i.x.status === "pending_colleague"), rest = items.filter((i) => !forMe.includes(i));
    const note = (i) => (i.x.admin_note ? (i.x.status === "approved" ? i.x.admin_note : t("nw_reason", i.x.admin_note)) : null);
    const line = (i) => row(null, ico(i.ic), h("span", { class: "rm" }, h("span", { class: "m", text: i.title }), h("span", { class: "s", text: i.sub }),
      i.open && i.x.status !== "pending" ? h("span", { class: "s", text: t("rq_" + i.x.status) }) : null, note(i) ? h("span", { class: "s why", text: note(i) }) : null),
      i.open ? (i.cancel ? cancelBtn(i.cancel, i.title) : null) : rqChip(i.x.status));
    const block = (title, arr, make) => (arr.length ? [sec(title), list(arr.map(make))] : null);
    putAway(items.filter((i) => !i.open && (i.x.decided_at || i.x.created_at) >= U.addDays(U.isoToday(), -14)).map((i) => `${i.kind}:${i.x.id}:${i.x.status}`).slice(0, 60));
    badge(forMe.length);
    const act = (label, ic, onclick) => h("button", { type: "button", onclick }, icon(ic), h("span", { text: label }));
    return page(t("requests"), null,
      h("div", { class: "quick three" }, act(t("new_leave"), "leaf", () => leaveForm()), act(t("new_advance"), "money", advanceForm), act(t("new_swap"), "swap", () => { location.hash = "#/schedule"; })),
      block(t("waiting_you"), forMe, (i) => row({ onclick: () => answerSwap(i.x), cls: "act" }, ico("swap"), main(t("asks_you", pick(i.x.requester_ar, i.x.requester_en)), i.sub), chev())),
      block(t("under_review"), rest.filter((i) => i.open), line), block(t("earlier"), rest.filter((i) => !i.open).slice(0, 30), line),
      items.length ? null : [gap(16), none(t("no_requests"))]);
  }

  const COMMON = ["annual", "sick", "emergency", "unpaid"];
  const leaveEffect = (k) => { const v = S.types[k] || {}; return pick(v.note_ar, v.note_en); };
  function leaveForm() {
    const rest = Object.keys(S.types).filter((k) => !COMMON.includes(k));
    let type = "annual";
    const more = select("other", rest.map((k) => [k, pick(S.types[k].ar, S.types[k].en)]), rest[0], { "aria-label": t("other_leave") });
    const moreBox = h("div", { class: "grid hidden", style: { marginTop: "10px" } }, field(t("type"), more)), moreNote = h("p", { class: "group-note hidden" });
    const types = choice("leave_type", COMMON.filter((k) => S.types[k]).map((k) => [k, pick(S.types[k].ar, S.types[k].en), leaveEffect(k)]).concat(rest.length ? [["_", t("other_leave")]] : []), "annual", () => refresh());
    const fp = U.filePicker(t("attach_report")), today = U.isoToday();
    const from = input("start_date", today, { type: "date", min: U.addDays(today, -30) }), to = input("end_date", today, { type: "date" });
    const summary = h("div", { class: "summary-row", role: "status" });
    const fileBox = h("div", null, h("div", { class: "grid" }, h("div", { class: "field" }, fp.el)), h("p", { class: "group-note", text: t("sick_hint") }), gap(16));
    let asked = 0;
    async function refresh(ev) {
      asked += 1;
      const v = types.value(); type = v === "_" ? more.value : v;
      moreBox.classList.toggle("hidden", v !== "_"); moreNote.classList.toggle("hidden", v !== "_"); moreNote.textContent = leaveEffect(type);
      fileBox.classList.toggle("hidden", type !== "sick");
      if (ev && ev.target === from && to.value < from.value) to.value = from.value;
      clear(summary);
      if (!from.value || !to.value) return;
      if (to.value < from.value) { summary.append(h("span", { class: "bad", text: t("end_before") })); return; }
      const days = Math.round((U.parseD(to.value) - U.parseD(from.value)) / 864e5) + 1;
      summary.append(h("b", { text: daysLabel(days) }));
      if (type === "annual" && S.balance !== null) {
        const after = Math.floor((S.balance - days) * 2) / 2;
        summary.append(after < 0 ? h("span", { class: "bad", text: t("over_balance", n(Math.floor(S.balance * 2) / 2)) }) : h("span", { text: t("after_leave", n(after)) }));
      } else if ((S.types[type] || {}).paid === "none") {
        const my = ++asked, c = await api("GET", `/api/portal/leave-cost?start_date=${from.value}&end_date=${to.value}`).catch(() => null);
        if (c && my === asked) summary.append(h("span", { class: "bad", text: t("unpaid_cost", n(Math.round(c.amount))) }));
      }
    }
    [more, from, to].forEach((x) => x.addEventListener("change", refresh));
    refresh();
    const f = h("div", null, types, moreBox, moreNote, h("h3", { class: "q", text: t("when") }), h("div", { class: "grid" }, field(t("from"), from), field(t("to"), to)), summary, gap(16),
      fileBox, h("div", { class: "grid" }, field(t("reason"), input("reason", "", { placeholder: t("optional") }))));
    modal(t("leave_title"), f, [{ label: t("send"), kind: "primary", run: async () => {
      await api("POST", "/api/portal/leaves", { leave_type: type, start_date: from.value, end_date: to.value, reason: f.querySelector("[name=reason]").value, file: type === "sick" ? await U.fileToB64(fp.input.files[0]) : null });
      toast(t("sent")); if (location.hash === "#/requests") route(); else location.hash = "#/requests";
    } }, { label: t("cancel") }]);
  }
  function advanceForm() {
    const amount = input("amount", "", { type: "text", inputmode: "decimal", placeholder: "1000", dir: "ltr" });
    const months = select("months", [1, 2, 3, 4, 5, 6, 9, 12].map((x) => [x, monthsLabel(x)]), 1);
    const preview = h("div", { class: "summary-row hidden", role: "status" });
    const lim = S.limits, wrong = () => { const a = Number(amount.value); return a > lim.max_advance ? t("adv_over", n(lim.max_advance)) : a / Number(months.value) > lim.max_installment ? t("adv_inst") : null; };
    const sync = () => {
      const a = Number(amount.value), bad = wrong();
      preview.classList.toggle("hidden", !(a > 0));
      clear(preview).append(h("span", { class: bad ? "bad" : null, text: bad || t("inst_preview", n(Math.round(a / Number(months.value)))) }));
    };
    amount.addEventListener("input", sync); months.addEventListener("change", sync);
    const f = h("div", null,
      h("div", { class: "grid" }, field(`${t("amount")} (${t("sar")})`, amount, t("adv_max", n(lim.max_advance))), field(t("months"), months), field(t("reason"), input("reason", "", { placeholder: t("optional") }))), preview, gap(16),
      h("div", { class: "grid" }, h("label", { class: "check" }, h("input", { type: "checkbox", name: "consent" }), h("span", { text: t("consent") }))));
    modal(t("advance_title"), f, [{ label: t("send"), kind: "primary", run: async () => {
      if (!(Number(amount.value) > 0)) { amount.focus(); throw new Error(t("amount_need")); }
      if (wrong()) throw new Error(wrong());
      await api("POST", "/api/portal/advances", formData(f)); toast(t("sent")); if (location.hash === "#/requests") route(); else location.hash = "#/requests";
    } }, { label: t("cancel") }]);
  }

  // --------------------------------------------------------------- account
  async function pAccount() {
    const name = pick(S.me.name_ar, S.me.name_en), item = (ic, attrs, label, sub, val) => row(attrs, ico(ic), main(label, sub), val ? h("span", { class: "val", text: val }) : null, chev());
    return page(t("account"), null,
      h("section", { class: "idcard" }, h("span", { class: "initial", "aria-hidden": "true", text: name.slice(0, 1) }),
        h("div", null, h("h2", { text: name }), h("p", { text: [pick(S.me.job_title, S.me.job_title_en), t("employee_no", S.me.emp_no)].filter(Boolean).join(SEP()) }),
          S.me.hire_date ? h("p", { text: t("since_d", date(S.me.hire_date, { day: "numeric", month: "long", year: "numeric" })) }) : null)),
      sec(t("pay_docs")),
      list(item("money", { href: "#/payslips" }, t("payslips")), item("doc", { href: "#/documents" }, t("documents")), item("share", { onclick: salaryCert }, t("salary_cert"), t("salary_cert_sub"))),
      sec(t("settings")),
      list(item("globe", { onclick: () => setLang(lang === "en" ? "ar" : "en") }, t("language"), null, t("lang_name")), S.me.push ? item("bell", { onclick: noticesSheet }, t("nt_title"), null, t(PUSH.state() === "on" ? "nt_on" : "nt_off")) : null, item("lock", { onclick: pinForm }, t("change_pin")), item("person", { onclick: renderPrivacyInfo }, t("privacy_title"))),
      gap(20),
      list(row({ cls: "danger", onclick: async () => { await PUSH.disable().catch(() => {}); await api("POST", "/api/portal/logout").catch(() => {}); S.me = null; renderLogin(); } }, h("span", { text: t("logout") }))),
      h("div", { class: "brand-foot" }, h("div", { class: "salwa", "aria-hidden": "true" }), U.wordmark("brand-wordmark", "ملفى")));
  }
  function renderPrivacyInfo() {
    modal(t("privacy_title"), h("p", { class: "prose", text: lang === "en"
      ? "We keep your details, punch times, schedule, leave, advances, salary and documents only for attendance, payroll and legal requirements. Your fingerprint stays on the device. Ask the manager for a copy of your data or to correct it."
      : "نحفظ بياناتك وأوقات البصمة والجدول والإجازات والسلف والراتب والوثائق لحساب الحضور والراتب والمتطلبات النظامية فقط. بصمة الإصبع تبقى في الجهاز. تقدر تطلب نسخة من بياناتك أو تصحيحها من الإدارة." }), [{ label: t("close") }]);
  }
  async function salaryCert() {
    try { U.printNode(U.salaryDoc(await api("GET", "/api/portal/certificate"))); } catch (e) { say(e); }
  }
  function pinForm() {
    const box = h("div", { class: "newpin sheet" });
    const m = modal(t("change_pin"), box, [{ label: t("cancel") }]);
    pinSteps(box, { curTitle: t("current_pin"), curSub: t("pin_cur_sub"), done: () => m.close() });
  }

  const monthTitle = (p) => t("salary_of", date(p.cycle_end, { month: "long", year: "numeric" }));
  async function pPayslips() {
    backTo("#/account", t("account"));
    const d = await api("GET", "/api/portal/payslips");
    if (!d.payslips.length) return page(t("payslips"), null, none(t("no_payslips")));
    return page(t("payslips"), null, list(d.payslips.map((p) => row({ href: `#/payslips/${p.id}` }, main(date(p.cycle_end, { month: "long", year: "numeric" }), `${t("pay_date")} ${date(p.pay_date, { day: "numeric", month: "long" })}`),
      h("span", { class: "val num", text: money(p.net) }), chev()))));
  }

  async function pPayslip(id) {
    backTo("#/payslips", t("payslips"));
    const [d, rq] = await Promise.all([api("GET", `/api/portal/payslips/${id}`), api("GET", "/api/portal/requests").catch(() => ({ advances: [] }))]);
    const l = d.line, run = d.run, diff = d.previous ? l.net - d.previous.net : 0;
    const why = (k) => (l.reasons[k] ? t("why", l.reasons[k]) : null), named = (a, plain) => pick(a.note, a.note_en || a.note) || plain;
    const q = (key, withQty, plain) => ((l.by_amount || []).includes(key) ? plain : withQty);      // a figure set by hand has no hours or days behind it
    const lates = (x) => [x.late ? t("late_by", hm(x.late)) : null, x.early ? t("early_by", hm(x.early)) : null].filter(Boolean).join(SEP());
    // a line with days behind it opens the list of those days, as they were when the payslip was made
    const line = (label, v, sign, sub, days) => {
      if (!Number(v)) return null;
      const has = days && days.length;
      return row(has ? { onclick: () => modal(label, list(days.map(([day, text]) => (day.startsWith("week:") ? row(null, main(t("ot_week", dayShort(day.slice(5))), text)) : row({ cls: "day" }, dayCol(day), main(text))))), [{ label: t("close") }]) } : null,
        main(label, sub), h("span", { class: "val num", text: (sign || "") + money(v) }), has ? chev() : h("span", { class: "chev" }));
    };
    const total = (label, v) => row({ cls: "total" }, main(label), h("b", { class: "num", text: money(v) }), h("span", { class: "chev" }));
    const part = l.earned !== l.gross;                                     // a partial month lists only what was earned, so the column adds up
    const earnRows = [...(part ? [line(q("earned", t("earned", n(l.employed_days)), t("earned_plain")), l.earned, "", why("earned") || (l.segments && l.segments.length ? l.segments.map((x) => t("seg", daysLabel(x.days), money(x.gross))).join(SEP()) : t("monthly", money(l.gross))))] :
      [line(t("basic"), l.basic), line(t("housing"), l.housing), line(t("transport"), l.transport), line(t("other"), l.other_allowance)]),
      line(q("ot", t("ot_line", hm(l.ot_minutes)), t("ot_plain")), l.ot_pay, "+", why("ot") || ((l.segments || []).length || (l.by_amount || []).includes("ot") ? null : t("ot_rate", money(l.ot_rate))), l.ot_days.map((x) => [x.key, hm(x.minutes)])),
      ...l.additions.map((a) => line(named(a, t("addition", "")), a.amount, "+"))].filter(Boolean);
    const earnTotal = l.earned + l.ot_pay + l.additions.reduce((s, a) => s + a.amount, 0), adv = rq.advances.find((a) => a.balance);
    const ded = [[q("absent", `${t("absent_plain")} (${daysLabel(l.absent_days)})`, t("absent_plain")), l.absent_deduction, null, (l.absent_dates || []).map((x) => [x, t("st_absent")])],
      [q("late", t("late_line", hm(l.late_minutes + l.early_minutes)), t("late_plain")), l.late_deduction, null, (l.late_dates || []).map((x) => [x.date, lates(x)])],
      [t("unpaid_line"), l.unpaid_leave_deduction], [t("sick_line"), l.sick_deduction], ...l.advances.map((a) => [t("advance_line"), a.amount, adv ? t("adv_left", money(adv.balance)) : null]),
      ...l.deductions.map((a) => [named(a, t("deduction", "")), a.amount]), [t("gosi_line"), l.gosi_employee]];
    const dedRows = ded.map(([k, v, sub, days]) => line(k, v, "−", sub, days)).filter(Boolean), dedTotal = ded.reduce((s, [, v]) => s + Number(v || 0), 0);
    navTitle.textContent = monthTitle(run);
    return h("div", null,
      h("section", { class: "slip-top" }, U.wordmark("doc-mark print-only", "ملفى"),
        h("h1", { tabindex: "-1", text: monthTitle(run) }),
        h("p", { class: "net num" }, h("b", { text: money(l.net) }), h("span", { text: t("sar") })),
        Math.abs(diff) >= 1 ? h("p", { class: "vs", text: t(diff > 0 ? "vs_up" : "vs_down", money(Math.abs(diff))) }) : null,
        h("dl", null, h("div", null, h("dt", { text: t("period") }), h("dd", { text: dates(run.cycle_start, run.cycle_end) })),
          h("div", null, h("dt", { text: t("pay_date") }), h("dd", { text: run.paid_at ? t("paid_on", date(run.paid_at.slice(0, 10))) : date(run.pay_date) }))),
        h("p", { class: "who", text: `${pick(l.name_ar, l.name_en)}${SEP()}${t("employee_no", l.emp_no)}` }), h("p", { class: "co", text: pick(d.company_ar, d.company_en) })),
      sec(t("earnings")), list(earnRows, total(t("total_earn"), earnTotal)),
      dedRows.length ? [sec(t("deductions_t")), list(dedRows, total(t("total_ded"), dedTotal))] : null,
      h("div", { class: "btn-row no-print", style: { marginTop: "20px" } }, h("button", { class: "btn quiet block", type: "button", text: t("print"), onclick: () => window.print() })));
  }

  async function pDocuments() {
    backTo("#/account", t("account"));
    const d = await api("GET", "/api/portal/documents");
    if (!d.documents.length) return page(t("documents"), null, none(t("no_docs")));
    return page(t("documents"), null, list(d.documents.map((x) => {
      const left = x.days_left, tone = left === null ? "" : left < 0 ? "bad" : left <= 60 ? "warn" : "";
      return row(x.has_file ? { href: `/api/portal/documents/${x.id}/file`, target: "_blank", rel: "noopener" } : null, ico("doc"),
        main(docName(x.doc_type, x.type_ar), x.expiry_date ? t("expiry", date(x.expiry_date)) : null),
        tone ? h("span", { class: "chip " + tone, text: left < 0 ? t("expired") : t("left_days", daysLabel(left)) }) : null, x.has_file ? chev() : null);
    })), d.documents.some((x) => x.days_left !== null && x.days_left <= 60) ? h("p", { class: "group-note", text: t("nw_doc_sub") }) : null);
  }

  boot();
})();
