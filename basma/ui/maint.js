/* شاشات الإصدار 1.1: الأداء، البطارية والحرارة، إصلاح النظام، نقاط الاستعادة */

// خط بياني صغير من مصفوفة قيم
function sparkSvg(vals, color, max, h = 54) {
  const v = (vals || []).filter((x) => x != null);
  if (v.length < 2) return `<svg class="spark" viewBox="0 0 200 ${h}" preserveAspectRatio="none"></svg>`;
  const top = max || Math.max(...v, 1) * 1.15;
  const pts = v.map((x, i) => `${(i / (v.length - 1) * 200).toFixed(1)} ${(h - Math.min(x, top) / top * (h - 4) - 2).toFixed(1)}`);
  const d = "M" + pts.join(" L");
  return `<svg class="spark" viewBox="0 0 200 ${h}" preserveAspectRatio="none" style="height:${h}px">
    <path d="${d} L200 ${h} L0 ${h}Z" fill="${color}" opacity=".14"/><path d="${d}" fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}
const rate = (b) => fmtSize(b) + "/ث";

/* ================================================================ الأداء */
const PF = { data: null, timer: null };
async function loadPerf() {
  clearTimeout(PF.timer);
  try { PF.data = await api("/api/perf"); renderPerf(); } catch { /* نكمل */ }
  if (S.screen === "perf") PF.timer = setTimeout(loadPerf, 1000);
}
function renderPerf() {
  const d = PF.data; if (!d) return ($("#perfBody").innerHTML = loadingBox("جارٍ القياس..."));
  if (d.error) return ($("#perfBody").innerHTML = `<div class="note">${icon("alert")} ${esc(d.error)}</div>`);
  const cards = [
    ["cpu", "#7c5cff", "المعالج", `${d.cores} أنوية · ${d.threads} مسارات${d.mhz ? " · " + (d.mhz / 1000).toFixed(1) + " GHz" : ""}`, `${Math.round(d.cpu)}<small>%</small>`, d.hist.cpu, 100],
    ["ram", "#22d3ee", "الذاكرة", `${Math.round(d.ram.pct)}% مستخدمة`, `${(d.ram.used / 2 ** 30).toFixed(1)}<small> / ${fmtSize(d.ram.total)}</small>`, d.hist.ram, 100],
    ["db", "#ffb547", "الأقراص", "قراءة وكتابة", `${fmtSize(d.disk).replace(" ", "<small> ")}/ث</small>`, d.hist.disk, 0],
    ["net", "#34e3a1", "الشبكة", `↑ ${rate(d.up)}`, `${fmtSize(d.down).replace(" ", "<small> ")}/ث ↓</small>`, d.hist.net, 0],
  ];
  const hung = d.apps.filter((a) => a.hung);
  $("#perfBody").innerHTML = `
    ${hung.length ? `<div class="note warn">${icon("alert")}<div class="grow">${hung.length === 1 ? `البرنامج <b>${esc(hung[0].name)}</b> لا يستجيب.` : `${hung.length} برامج لا تستجيب.`} يمكنك إنهاؤه من القائمة أدناه.</div></div>` : ""}
    <div class="kpis4">${cards.map(([ic, h, n, s, v, hist, max]) => `<div class="glass kpi4 pfk">
      <div class="row" style="flex-wrap:nowrap">${tile(ic, h)}<div class="grow" style="min-width:0"><b>${n}</b><div class="small ell">${s}</div></div></div>
      <div class="pfv">${v}</div>${sparkSvg(hist, h, max)}</div>`).join("")}</div>
    <div class="secttl"><h3>البرامج الأكثر استهلاكاً <span class="small" style="font-weight:400">مرتبة حسب استخدام المعالج</span></h3></div>
    <div class="glass tbl pftbl">
      <div class="tr th"><span></span><span>البرنامج</span><span>المعالج</span><span>الذاكرة</span><span>الحالة</span><span></span></div>
      ${d.apps.map((a) => `<div class="tr">
        <span class="t" style="--h:${a.hung ? "#ff5d73" : "#7c5cff"};font-weight:700">${esc((a.name || "?").trim()[0] || "?")}</span>
        <div style="min-width:0"><div class="nm ell">${esc(a.name)}${a.count > 1 ? ` <span class="small">(${num(a.count)})</span>` : ""}</div><div class="small ltr ell" style="text-align:right">${esc(a.exe)}</div></div>
        <div class="row" style="flex-wrap:nowrap"><div class="meter grow" style="margin:0"><i style="width:${Math.min(100, a.cpu)}%${a.cpu > 25 ? ";background:linear-gradient(90deg,#ffb547,#ff5d73)" : ""}"></i></div><b class="pfn">${a.cpu.toFixed(1)}%</b></div>
        <div class="row" style="flex-wrap:nowrap"><div class="meter grow" style="margin:0"><i style="width:${Math.min(100, a.mem / d.ram.total * 100 * 3)}%"></i></div><b class="pfn">${fmtSize(a.mem)}</b></div>
        <span class="tag ${a.hung ? "bad" : "good"}">${a.hung ? "لا يستجيب" : "يعمل"}</span>
        ${a.protected ? `<span class="small" title="جزء من نظام ويندوز">${icon("lock", "sm")}</span>` : `<button class="btn ${a.hung ? "danger" : "ghost"} sm" data-kill="${esc(a.exe)}" data-nm="${esc(a.name)}" data-n="${a.count}">إنهاء</button>`}
      </div>`).join("")}</div>`;
}
$("#perfBody").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-kill]"); if (!b) return;
  const n = +b.dataset.n;
  if (!(await confirmBox("إنهاء البرنامج", `<p>سيتم إغلاق <b>${esc(b.dataset.nm)}</b>${n > 1 ? ` (${num(n)} عمليات)` : ""} فوراً.</p><p class="small">ستفقد أي عمل غير محفوظ فيه.</p>`, "إنهاء", true))) return;
  try { await api("/api/perf/kill", { exe: b.dataset.kill }); toast(`تم إنهاء ${b.dataset.nm}`); } catch (er) { toast(er.message, "x"); }
  loadPerf();
});
SCREEN_HOOKS.perf = () => { PF.data ? renderPerf() : renderPerf(); loadPerf(); };

/* ================================================================ البطارية والحرارة */
const PW = { data: null, timer: null, warned: false };
async function loadPower() {
  clearTimeout(PW.timer);
  try { PW.data = await api("/api/power"); renderPower(); updatePowerBadge(); } catch { /* نكمل */ }
  if (S.screen === "power") PW.timer = setTimeout(loadPower, 5000);
}
const hrs = (s) => (s ? `${Math.floor(s / 3600)} ساعة${s % 3600 >= 60 ? ` و${Math.round((s % 3600) / 60)} دقيقة` : ""}` : "—");
function gauge(val, label, max = 100) {
  const pct = val == null ? 0 : Math.min(1, val / max);
  const col = val == null ? "var(--line2)" : val >= 90 ? "#ff5d73" : val >= 75 ? "#ffb547" : "url(#gl)";
  return `<div class="gauge"><svg viewBox="0 0 150 150"><circle cx="75" cy="75" r="62" fill="none" stroke="var(--line2)" stroke-width="12" stroke-dasharray="292 400" stroke-linecap="round"/>
    <circle cx="75" cy="75" r="62" fill="none" stroke="${col}" stroke-width="12" stroke-dasharray="${(292 * pct).toFixed(0)} 400" stroke-linecap="round"/></svg>
    <div class="c"><div><b style="${val >= 90 ? "color:var(--red)" : val >= 75 ? "color:var(--amber)" : ""}">${val == null ? "—" : Math.round(val) + "°"}</b><span class="small">${esc(label)}</span></div></div></div>`;
}
function renderPower() {
  const d = PW.data; if (!d) return ($("#powerBody").innerHTML = loadingBox("جارٍ قراءة البطارية والحساسات..."));
  const b = d.battery, lv = d.live, th = d.thermal, now = th.now || {};
  let bat;
  if (!b || !b.present) bat = `<div class="glass card"><div class="row">${tile("battery", "#8a8fb0")}<div class="grow"><b>لا توجد بطارية</b><div class="small">هذا الجهاز يعمل على الكهرباء مباشرة</div></div></div></div>`;
  else {
    const st = b.health >= 80 ? ["good", "جيدة"] : b.health >= 60 ? ["warn", "متوسطة"] : ["bad", "ضعيفة"];
    const h = b.history.map((x) => x.full / b.design * 100);
    bat = `<div class="glass card">
      <div class="row">${tile("battery", "#34e3a1")}<div class="grow"><b>صحة البطارية</b><div class="small ltr" style="text-align:right">${esc([b.name, b.maker, b.chem].filter(Boolean).join(" · "))}</div></div><span class="tag ${st[0]}">${st[1]}</span></div>
      <div class="row" style="margin-top:14px;align-items:flex-end"><div class="bigpct gtext">${b.health ?? "—"}%</div><div class="small" style="padding-bottom:10px">من السعة الأصلية</div></div>
      <div class="meter big"><i style="width:${b.health || 0}%"></i></div>
      <div class="kpis" style="margin-top:12px">
        <div class="kpi"><span>السعة الأصلية</span><b class="ltr">${num(b.design)} mWh</b></div>
        <div class="kpi"><span>السعة الحالية</span><b class="ltr">${num(b.full)} mWh</b></div>
        <div class="kpi"><span>دورات الشحن</span><b>${b.cycles ? num(b.cycles) : "—"}</b></div></div>
      ${h.length > 1 ? `<div class="small" style="margin:16px 0 4px">السعة خلال الفترة الماضية (${esc(b.history[0].date)} ← ${esc(b.history[b.history.length - 1].date)})</div>${sparkSvg(h, "#34e3a1", 100, 80)}` : ""}
      <div class="small" style="margin-top:8px">${lv ? `الشحن الآن <b style="color:var(--text)">${Math.round(lv.pct)}%</b> · ${lv.plugged ? "موصول بالكهرباء" : lv.left ? "متبقٍ " + hrs(lv.left) : "يعمل على البطارية"} · ` : ""}
        مدة التشغيل المتوقعة بالشحن الكامل: <b style="color:var(--text)">${hrs(b.run_full)}</b>${b.run_design ? ` (كانت ${hrs(b.run_design)} بالسعة الأصلية)` : ""}</div></div>`;
  }
  const gpu = now.gpu;
  const hist = th.hist || [];
  const thermal = `<div class="glass card">
    <div class="row">${tile("therm", "#ff5d73")}<div class="grow"><b>درجات الحرارة</b><div class="small">تتحدث كل 5 ثوانٍ</div></div>${th.hot ? `<span class="tag bad">مرتفعة</span>` : ""}</div>
    <div class="g2" style="margin-top:6px">${gauge(now.cpu, "حرارة النظام")}${gauge(gpu ? gpu.temp : null, gpu ? gpu.name.replace(/NVIDIA GeForce |Laptop GPU/g, "").trim() : "بطاقة الرسومات")}</div>
    ${gpu ? `<div class="small" style="text-align:center;margin-top:-4px">حِمل بطاقة الرسومات ${Math.round(gpu.load)}%</div>` : ""}
    <div class="row small" style="margin:14px 0 4px;gap:16px"><span><i class="lg" style="background:#7c5cff"></i>النظام</span><span><i class="lg" style="background:#ffb547"></i>بطاقة الرسومات</span><span class="grow"></span><span>آخر ${Math.max(1, Math.round(hist.length * 5 / 60))} دقيقة</span></div>
    ${dualLine(hist.map((x) => x.cpu), hist.map((x) => x.gpu))}
    <div class="setrow" style="padding:12px 0 0;border:0"><div class="grow"><b>تنبيه عند ارتفاع الحرارة</b><span class="small">إذا تجاوزت 90° لأكثر من 3 دقائق متواصلة أثناء عمل بصمة</span></div>
      <span class="switch ${d.alert ? "on" : ""}" id="tempAlertSw"></span></div>
    ${now.cpu == null ? `<div class="small" style="margin-top:8px">لا يوفّر هذا الجهاز قراءة لحرارة النظام عبر ويندوز.</div>` : `<div class="small" style="margin-top:8px;color:var(--dim)">حرارة النظام هي قراءة منطقة الحرارة الرئيسية في اللوحة الأم كما يوفرها ويندوز.</div>`}
  </div>`;
  $("#powerBody").innerHTML = `${th.hot ? `<div class="note warn">${icon("alert")}<div class="grow">الحرارة مرتفعة منذ ${Math.round(th.hot_for / 60)} دقائق. تأكد من أن فتحات التهوية غير مسدودة وأغلق البرامج الثقيلة غير الضرورية.</div></div>` : ""}
    <div class="g2">${bat}${thermal}</div>`;
}
function dualLine(a, b) {
  const all = [...a, ...b].filter((x) => x != null);
  if (all.length < 3) return `<div class="small" style="padding:20px 0;text-align:center">جارٍ جمع القراءات...</div>`;
  const lo = Math.max(0, Math.min(...all) - 5), hi = Math.max(...all) + 5, H = 70;
  const p = (arr) => { const v = arr.map((x, i) => [i, x]).filter(([, x]) => x != null); return v.length < 2 ? "" : "M" + v.map(([i, x]) => `${(i / (arr.length - 1) * 400).toFixed(1)} ${(H - (x - lo) / (hi - lo) * (H - 4) - 2).toFixed(1)}`).join(" L"); };
  return `<svg class="spark" viewBox="0 0 400 ${H}" preserveAspectRatio="none" style="height:${H}px"><path d="${p(a)}" fill="none" stroke="#7c5cff" stroke-width="2" vector-effect="non-scaling-stroke"/><path d="${p(b)}" fill="none" stroke="#ffb547" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}
$("#powerBody").addEventListener("click", (e) => {
  if (!e.target.closest("#tempAlertSw")) return;
  saveSettings({ temp_alert: !PW.data.alert }); PW.data.alert = !PW.data.alert; renderPower();
});
function updatePowerBadge() {
  const hot = PW.data && PW.data.thermal.hot && PW.data.alert;
  const c = $("#cntPower"); c.hidden = !hot; c.textContent = "!";
  if (hot && !PW.warned) { PW.warned = true; toast("حرارة الجهاز مرتفعة منذ أكثر من 3 دقائق", "alert"); }
  if (!hot) PW.warned = false;
}
// فحص الحرارة بالخلفية كل 30 ثانية للتنبيه
(function powerLoop() {
  if (S.screen !== "power") api("/api/power").then((d) => { PW.data = d; updatePowerBadge(); }).catch(() => {});
  setTimeout(powerLoop, 30000);
})();
SCREEN_HOOKS.power = () => { renderPower(); loadPower(); };

/* ================================================================ إصلاح النظام */
const RPR = { data: null, timer: null };
const REPAIR_STEPS = [
  [1, "فحص سلامة صورة النظام", "DISM /CheckHealth", "يتحقق من وجود تلف في مخزن مكونات ويندوز. أقل من دقيقة"],
  [2, "فحص ملفات النظام وإصلاحها", "sfc /scannow", "يتحقق من جميع ملفات ويندوز المحمية ويستبدل التالف منها. من 10 إلى 20 دقيقة"],
  [3, "إصلاح صورة النظام عند الحاجة", "DISM /RestoreHealth", "يعمل فقط إذا عُثر على تلف تعذّر إصلاحه، ويتطلب اتصالاً بالإنترنت، ثم يعيد فحص الملفات"],
];
async function loadRepair() {
  clearTimeout(RPR.timer);
  try { RPR.data = await api("/api/repair"); renderRepair(); } catch { /* نكمل */ }
  $("#repairDot").hidden = !(RPR.data && RPR.data.phase === "running");
  if (RPR.data && RPR.data.phase === "running") RPR.timer = setTimeout(loadRepair, 1500);
}
function renderRepair() {
  const d = RPR.data; if (!d) return ($("#repairBody").innerHTML = loadingBox("جارٍ التحميل..."));
  const run = d.phase === "running", res = d.phase === "done" ? d.result : null;
  const step = run ? (d.step === 4 ? 3 : d.step) : 0;
  const stepState = (n) => {
    if (run) return n < step ? "ok" : n === step ? "run" : "wait";
    if (res) return n === 1 ? (res.dism === "ok" ? "ok" : res.dism === "unknown" ? "ok" : "warn") : n === 2 ? (res.cant ? "warn" : "ok") : res.restore === "skipped" ? "skip" : res.restore === "ok" ? "ok" : "warn";
    return "wait";
  };
  const el = run && d.elapsed ? (d.elapsed < 60 ? `${Math.round(d.elapsed)} ثانية` : `${Math.floor(d.elapsed / 60)} دقيقة`) : "";
  $("#repairBody").innerHTML = `
    ${run ? "" : S.settings.auto_restore !== false ? `<div class="note">${icon("undo")}<div class="grow">سيتم إنشاء نقطة استعادة تلقائياً قبل بدء الإصلاح.</div></div>` : ""}
    ${d.phase === "error" ? `<div class="note warn">${icon("alert")}<div class="grow">${esc(d.error)}</div></div>` : ""}
    <div class="glass">${REPAIR_STEPS.map(([n, t, cmd, ds]) => { const s = stepState(n); return `<div class="rstep">
      <span class="n ${s}">${s === "ok" ? icon("check", "sm") : s === "warn" ? "!" : s === "skip" ? "–" : n}</span>
      <div class="grow"><b>${t}</b><div class="small ltr" style="text-align:right">${cmd}</div>
        ${s === "run" ? `<div class="row" style="margin-top:10px;flex-wrap:nowrap"><div class="meter big grow" style="margin:0"><i style="width:${d.pct ?? 2}%"></i></div><b>${d.pct != null ? Math.round(d.pct) + "%" : ""}</b></div>
          <div class="small" style="margin-top:4px">${d.step === 0 ? "جارٍ إنشاء نقطة استعادة..." : d.step === 4 ? "جارٍ إعادة فحص الملفات بعد الإصلاح..." : "قيد التشغيل"} · منذ ${el}</div>` : `<div class="small" style="margin-top:4px">${ds}</div>`}</div>
      <span class="tag ${s === "ok" ? "good" : s === "warn" ? "warn" : ""}">${s === "ok" ? "تم" : s === "run" ? "قيد التشغيل" : s === "warn" ? "يحتاج انتباه" : s === "skip" ? "لم يلزم" : "بالانتظار"}</span></div>`; }).join("")}</div>
    <div class="row" style="margin:16px 0">${run ? `<span class="small">${icon("shield", "sm")} يمكنك متابعة استخدام الجهاز أثناء الإصلاح، لكن لا تطفئه.</span>`
      : `<button class="btn" id="repairGo">${icon("wrench", "sm")} ${res ? "إعادة الفحص" : "بدء الفحص والإصلاح"}</button><span class="small">يتطلب صلاحيات المسؤول، ويطلب الموافقة مرة واحدة.</span>`}</div>
    ${d.last ? `<div class="secttl"><h3>آخر نتيجة</h3></div>
      <div class="glass card row" style="flex-wrap:nowrap">${tile(d.last.state === "bad" ? "alert" : "check", d.last.state === "bad" ? "#ff5d73" : d.last.state === "fixed" ? "#ffb547" : "#34e3a1")}
        <div class="grow"><b>${esc(d.last.time)}</b><div class="small">${esc(d.last.msg)}</div></div></div>` : ""}`;
}
$("#repairBody").addEventListener("click", async (e) => {
  if (!e.target.closest("#repairGo")) return;
  if (!(await confirmBox("إصلاح ملفات النظام", `<p>سيتم فحص ملفات ويندوز الأساسية وإصلاح أي تلف فيها باستخدام أدوات ويندوز الرسمية.</p>
    <p class="small">قد يستغرق ذلك من 10 إلى 30 دقيقة. سيطلب ويندوز الموافقة على صلاحيات المسؤول.</p>`, "بدء الإصلاح"))) return;
  try { await api("/api/repair/start", {}); } catch (er) { toast(er.message, "x"); }
  loadRepair();
});
SCREEN_HOOKS.repair = loadRepair;

/* ================================================================ نقاط الاستعادة */
const RS = { data: null };
const RP_TYPE = { 0: "تثبيت برنامج", 1: "إزالة برنامج", 7: "نقطة النظام", 10: "برنامج تشغيل", 12: "إعدادات", 13: "إلغاء", 17: "تحديث ويندوز" };
async function loadRestore() {
  try { RS.data = await api("/api/restore"); } catch { return; }
  renderRestore();
  if (RS.data.busy) setTimeout(() => S.screen === "restore" && loadRestore(), 1500);
}
function renderRestore() {
  const d = RS.data; if (!d) return ($("#restoreBody").innerHTML = loadingBox("جارٍ التحميل..."));
  const i = d.info;
  const last = d.last && d.last.time ? `آخر نقطة أنشأتها بصمة: ${esc(d.last.desc)} · ${new Date(d.last.time * 1000).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}` : "لم تُنشئ بصمة أي نقطة استعادة بعد";
  let list;
  if (d.busy === "load") list = loadingBox("جارٍ قراءة نقاط الاستعادة...");
  else if (d.busy === "create") list = loadingBox("جارٍ إنشاء نقطة الاستعادة... قد يستغرق ذلك دقيقة");
  else if (!i) list = `<div class="glass empty" style="padding:34px"><div class="t big" style="--h:#8a8fb0">${icon("undo")}</div>
      <b>عرض نقاط الاستعادة</b><p class="small" style="margin:6px 0 14px">يتطلب الاطلاع على نقاط الاستعادة صلاحيات المسؤول</p>
      <button class="btn ghost sm" id="rpLoad">${icon("lock", "sm")} عرض النقاط</button></div>`;
  else list = `<div class="glass tbl rptbl">
      <div class="tr th"><span>الوصف</span><span>التاريخ</span><span>النوع</span><span></span></div>
      ${i.points.length ? i.points.map((p) => { const mine = /^بصمة/.test(p.desc); return `<div class="tr"><b class="ell">${esc(p.desc)}</b><span class="small">${esc(p.time)}</span>
        <span class="tag" ${mine ? 'style="background:rgba(124,92,255,.15);color:#a78bfa"' : ""}>${mine ? "بصمة" : RP_TYPE[p.type] || "تلقائية"}</span>
        <button class="btn ghost sm" data-rpgo>استعادة</button></div>`; }).join("")
        : `<div class="empty" style="padding:30px">لا توجد نقاط استعادة على هذا الجهاز</div>`}</div>`;
  $("#restoreBody").innerHTML = `
    <div class="glass" style="margin-bottom:16px">
      <div class="setrow"><div class="grow"><b>إنشاء نقطة استعادة تلقائياً قبل الإجراءات الكبيرة</b><span class="small">قبل إصلاح الأجهزة وبرامج التشغيل، وإلغاء تثبيت البرامج، وإصلاح النظام. نقطة واحدة كحد أقصى كل ساعة</span></div>
        <span class="switch ${d.auto ? "on" : ""}" id="rpAuto"></span></div>
      <div class="setrow">${tile("db", i && !i.enabled ? "#ffb547" : "#34e3a1")}<div class="grow"><b>${!i ? "حماية النظام" : i.enabled ? "حماية النظام مفعّلة على القرص C:" : "حماية النظام متوقفة على القرص C:"}</b>
        <span class="small">${i && i.max ? `المساحة المخصصة ${fmtSize(i.max)} · مستخدم منها ${fmtSize(i.used)}` : last}</span></div>
        ${i && !i.enabled ? `<button class="btn sm" id="rpEnable">تفعيل الحماية</button>` : ""}</div>
    </div>
    ${list}
    <p class="small" style="margin-top:12px">الاستعادة تفتح معالج ويندوز الرسمي لاختيار النقطة، وتعيد تشغيل الجهاز. لا تؤثر على ملفاتك الشخصية، لكنها تزيل البرامج وبرامج التشغيل المثبتة بعد تاريخ النقطة.</p>`;
}
async function rpCreate(enable) {
  const desc = enable ? "بصمة: نقطة بعد تفعيل الحماية" : await promptDesc(); if (desc == null) return;
  RS.data.busy = "create"; renderRestore();
  const p = api("/api/restore/create", { desc, enable });
  setTimeout(loadRestore, 500);
  try { await p; toast("تم إنشاء نقطة الاستعادة"); } catch (er) { toast(er.message, "x"); }
  loadRestore();
}
async function promptDesc() {
  const ok = await confirmBox("إنشاء نقطة استعادة", `<p class="small" style="margin-bottom:8px">اكتب وصفاً يساعدك على تمييز النقطة لاحقاً:</p>
    <input id="rpDesc" class="input" style="width:100%" value="بصمة: نقطة يدوية" maxlength="120">`, "إنشاء");
  return ok ? ($("#rpDesc")?.value || "بصمة: نقطة يدوية") : null;
}
$("#rpNew").addEventListener("click", () => rpCreate(false));
$("#restoreBody").addEventListener("click", async (e) => {
  if (e.target.closest("#rpAuto")) { saveSettings({ auto_restore: !RS.data.auto }); RS.data.auto = !RS.data.auto; return renderRestore(); }
  if (e.target.closest("#rpEnable")) return rpCreate(true);
  if (e.target.closest("#rpLoad")) {
    RS.data.busy = "load"; renderRestore();
    try { await api("/api/restore/load", {}); } catch (er) { toast(er.message, "x"); }
    return loadRestore();
  }
  if (e.target.closest("[data-rpgo]")) {
    if (!(await confirmBox("استعادة النظام", `<p>سيُفتح معالج «استعادة النظام» في ويندوز لاختيار النقطة وتأكيدها.</p><p class="small">يُنصح بحفظ عملك وإغلاق البرامج قبل المتابعة، لأن الجهاز سيُعاد تشغيله.</p>`, "فتح المعالج"))) return;
    api("/api/restore/open", {}).catch((er) => toast(er.message, "x"));
  }
});
SCREEN_HOOKS.restore = loadRestore;
