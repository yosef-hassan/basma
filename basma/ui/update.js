/* تحديثات بصمة: فحص الإصدارات من GitHub، التنزيل، والتثبيت */
const UPD = { st: null, timer: null, hide: "", html: "" };  // hide: المرحلة اللي المستخدم أخفى نافذتها

async function updRefresh() {
  try { UPD.st = await api("/api/update"); } catch { return; }
  const ph = UPD.st.phase;
  renderUpdateBar();
  if ($("#updRow")) renderUpdateRow();
  clearTimeout(UPD.timer);
  if (["checking", "downloading", "installing"].includes(ph)) UPD.timer = setTimeout(updRefresh, ph === "downloading" ? 500 : 1200);
}

/* ملاحظات الإصدار مكتوبة بـ Markdown: بنعرض العناوين والنقاط، وبدون قسم التثبيت */
function updNotes(txt) {
  if (!txt) return "";
  const out = [];
  for (const l of txt.split(/\r?\n/)) {
    if (/^###\s*التثبيت/.test(l)) break;
    if (!l.trim() || /^##\s/.test(l)) continue;
    const t = esc(l.replace(/^(###|\s*-)\s*/, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
    out.push(/^###/.test(l) ? `<h4>${t}</h4>` : /^\s*-/.test(l) ? `<div class="li">${t}</div>` : `<p>${t}</p>`);
  }
  return out.length ? `<div class="updnotes">${out.join("")}</div>` : "";
}

function updAction(st) {
  const r = st.release || {};
  switch (st.phase) {
    case "available": return `<button class="btn sm" data-upd="download">${icon("download", "sm")} تنزيل الإصدار ${esc(r.version)} (${fmtSize(r.size)})</button>`;
    case "downloading": { const p = st.total ? Math.round(st.done / st.total * 100) : 0;
      return `<div class="updprog"><span class="bar"><i style="width:${p}%"></i></span><b>${p}%</b></div>`; }
    case "ready": return `<button class="btn sm" data-upd="install">${icon("check", "sm")} التثبيت وإعادة التشغيل</button>`;
    case "installing": return `<span class="small">جارٍ التثبيت...</span>`;
    case "checking": return `<span class="small">جارٍ التحقق...</span>`;
    default: return `<button class="btn ghost sm" data-upd="check">التحقق من وجود تحديثات</button>`;
  }
}

function updText(st) {
  const r = st.release || {};
  if (!st.enabled) return "لم يتم ربط البرنامج بمستودع التحديثات";
  switch (st.phase) {
    case "available": return `يتوفر الإصدار ${esc(r.version)}. إصدارك الحالي ${esc(st.current)}`;
    case "downloading": return `جارٍ تنزيل الإصدار ${esc(r.version)}`;
    case "ready": return `تم تنزيل الإصدار ${esc(r.version)} وهو جاهز للتثبيت`;
    case "none": return `أنت تستخدم أحدث إصدار (${esc(st.current)})`;
    case "error": return esc(st.error || "تعذر التحقق من التحديثات");
    default: return `الإصدار الحالي ${esc(st.current)}`;
  }
}

function renderUpdateRow() {
  const row = $("#updRow"); if (!row || !UPD.st) return;
  const st = UPD.st;
  row.innerHTML = `<div class="grow"><b>تحديثات البرنامج</b><span class="small">${updText(st)}</span>
    ${["available", "ready"].includes(st.phase) ? updNotes(st.release?.notes) : ""}</div>${updAction(st)}`;
}

/* نافذة بنص البرنامج والخلفية معتمة. أثناء التنزيل ممكن تتصغّر لبطاقة بالزاوية */
function renderUpdateBar() {
  const st = UPD.st, ph = st?.phase, on = ["available", "downloading", "ready", "installing"].includes(ph), hid = UPD.hide === ph;
  let win = $("#updWin"), bar = $("#updBar");
  if (!on || !hid || ph !== "downloading") { bar?.remove(); bar = null; }
  if (!on || hid) { win?.remove(); win = null; UPD.html = ""; }
  if (!on) return;
  if (hid) {
    if (ph !== "downloading") return;
    if (!bar) { bar = document.createElement("div"); bar.id = "updBar"; bar.className = "updbar"; document.body.appendChild(bar); }
    bar.innerHTML = `<div class="grow"><b>تحديث بصمة</b><span class="small">${updText(st)}</span></div>${updAction(st)}`;
    return;
  }
  const v = esc(st.release?.version || ""), fresh = !win;
  if (fresh) { win = document.createElement("div"); win.id = "updWin"; win.className = "overlay show upd"; document.body.appendChild(win); }
  const title = { available: "تحديث جديد لبصمة", downloading: "جارٍ تنزيل التحديث", ready: "التحديث جاهز للتثبيت", installing: "جارٍ تثبيت التحديث" }[ph];
  const later = { available: "لاحقاً", downloading: "المتابعة في الخلفية", ready: "لاحقاً" }[ph];
  const html = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="updT"><img src="/ui/logo.svg" alt="" class="updlogo"><h3 id="updT">${title}</h3>
    <p>${ph === "installing" ? "سيُغلق بصمة ثم يُفتح من جديد تلقائياً." : `الإصدار <b>${v}</b> · إصدارك الحالي ${esc(st.current)}`}</p>
    ${ph === "available" || ph === "ready" ? updNotes(st.release?.notes) : ""}
    ${ph === "downloading" ? `<div id="updPr"></div>` : ""}
    <div class="row">${ph === "available" || ph === "ready" ? updAction(st) : ""}${later ? `<button class="btn ghost" data-upd="later">${later}</button>` : ""}</div></div>`;
  if (html !== UPD.html) {
    UPD.html = html; win.innerHTML = html;
    if (!$("#modalBg").classList.contains("show")) win.querySelector(".btn")?.focus();
  }
  if (ph === "downloading") $("#updPr").innerHTML = updAction(st);
}

async function updDo(act) {
  try {
    if (act === "later") { UPD.hide = UPD.st.phase; return renderUpdateBar(); }
    if (act === "check") UPD.hide = "";
    if (act === "check") await api("/api/update/check", {});
    if (act === "download") await api("/api/update/download", {});
    if (act === "install") {
      const ok = await confirmBox("تثبيت التحديث؟", "<p>سيطلب ويندوز الموافقة على صلاحيات المسؤول، ثم يتم إغلاق بصمة وتثبيت الإصدار الجديد وإعادة تشغيله تلقائياً. لن تتأثر بياناتك أو سجل العمليات.</p>", "تثبيت");
      if (!ok) return;
      await api("/api/update/install", {});
      toast("جارٍ تثبيت التحديث...");
    }
  } catch (e) { toast(e.message, "x"); }
  updRefresh();
}

document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-upd]"); if (!t) return;
  updDo(t.dataset.upd);
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $("#updWin") && !$("#modalBg").classList.contains("show") && UPD.st.phase !== "installing") updDo("later");
});

// الفحص التلقائي بيبلش من الخادم عند التشغيل، فبنستنى شوي وبنقرا النتيجة
setTimeout(updRefresh, 1500);
setTimeout(updRefresh, 8000);
