/* تحديثات بصمة: فحص الإصدارات من GitHub، التنزيل، والتثبيت */
const UPD = { st: null, timer: null, dismissed: false };

async function updRefresh() {
  try { UPD.st = await api("/api/update"); } catch { return; }
  const ph = UPD.st.phase;
  renderUpdateBar();
  if ($("#updRow")) renderUpdateRow();
  clearTimeout(UPD.timer);
  if (["checking", "downloading", "installing"].includes(ph)) UPD.timer = setTimeout(updRefresh, ph === "downloading" ? 500 : 1200);
}

function updNotes(txt) {
  if (!txt) return "";
  return `<div class="updnotes">${esc(txt).replace(/\n/g, "<br>")}</div>`;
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

function renderUpdateBar() {
  let bar = $("#updBar");
  const st = UPD.st;
  const show = st && ["available", "downloading", "ready", "installing"].includes(st.phase) && !UPD.dismissed;
  if (!show) { if (bar) bar.remove(); return; }
  if (!bar) { bar = document.createElement("div"); bar.id = "updBar"; bar.className = "updbar"; document.body.appendChild(bar); }
  bar.innerHTML = `<div class="t" style="--h:150">${icon("download")}</div>
    <div class="grow"><b>تحديث جديد لبصمة</b><span class="small">${updText(st)}</span></div>
    ${st.phase === "available" ? `<span class="x" data-upd="later" title="لاحقاً">${icon("x", "sm")}</span>` : ""}${updAction(st)}`;
}

async function updDo(act) {
  try {
    if (act === "later") { UPD.dismissed = true; return renderUpdateBar(); }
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

// الفحص التلقائي بيبلش من الخادم عند التشغيل، فبنستنى شوي وبنقرا النتيجة
setTimeout(updRefresh, 1500);
setTimeout(updRefresh, 8000);
