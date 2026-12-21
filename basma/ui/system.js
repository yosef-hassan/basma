"use strict";
/* شاشات النظام: حالة جهازك، صحة الجهاز، الملفات المؤقتة، ملفات النظام */

const SEVTXT = { bad: "مهم", warn: "تنبيه", info: "اقتراح", good: "سليم" };
const loadingBox = (txt) => `<div class="glass loading"><div class="spin"></div><span>${txt}</span></div>`;
const tile = (ic, h, cls = "md") => `<span class="t ${cls}" style="--h:${h}">${icon(ic)}</span>`;
const fmtUptime = (s) => { const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600); return d ? `${d} يوم و${h} ساعة` : `${h} ساعة و${Math.floor((s % 3600) / 60)} دقيقة`; };

async function elevate() {
  const ok = await confirmBox("التشغيل بصلاحيات المسؤول", `<p>تتطلب بعض الميزات، مثل التفاصيل الكاملة لحالة الأقراص وتنظيف ملفات النظام وتحديث برامج التشغيل، صلاحيات المسؤول.</p>
    <p class="small">سيطلب ويندوز موافقتك، ثم يُعاد تشغيل بصمة بصلاحيات المسؤول.</p>`, "متابعة");
  if (!ok) return;
  try { const r = await api("/api/elevate", {}); if (r.already) toast("بصمة يعمل بصلاحيات المسؤول بالفعل"); else toast("جارٍ إعادة التشغيل بصلاحيات المسؤول..."); }
  catch (e) { toast(e.message, "x"); }
}
const adminBtn = (txt = "التشغيل كمسؤول") => `<button class="btn sm" data-elevate>${icon("shield", "sm")} ${txt}</button>`;
document.addEventListener("click", (e) => { if (e.target.closest("[data-elevate]")) elevate(); });

/* ================================================================ حالة جهازك */
let dashTimer, D = null;
async function loadDash() {
  try { D = await api("/api/dashboard"); } catch { return; }
  renderDash();
  const ready = D.ready.temp && D.ready.health && D.ready.sysfiles;
  clearTimeout(dashTimer);
  if (S.screen === "dash") dashTimer = setTimeout(loadDash, ready ? 3000 : 1200);
  updateBadges();
}
function renderDash() {
  const ready = D.ready.temp && D.ready.health;
  $("#adminChip").innerHTML = D.admin ? `<span class="tag good">${icon("shield", "sm")} يعمل بصلاحيات المسؤول</span>` : adminBtn();
  const arc = $("#scoreArc");
  if (ready) {
    const s = D.score;
    $("#scoreNum").textContent = s;
    arc.setAttribute("stroke-dashoffset", 540 * (1 - s / 100));
    $("#scoreTitle").textContent = s >= 90 ? "حالة الجهاز ممتازة" : s >= 75 ? "حالة الجهاز جيدة" : s >= 55 ? "يحتاج الجهاز إلى بعض الصيانة" : "يحتاج الجهاز إلى صيانة";
    $("#scoreSub").textContent = D.items.length ? `${D.items.length === 1 ? "عنصر واحد" : D.items.length + " عناصر"} يمكن معالجتها لرفع التقييم` : "لا توجد عناصر تتطلب الانتباه";
  } else {
    $("#scoreNum").textContent = "…";
    $("#scoreTitle").textContent = "جارٍ فحص الجهاز...";
    $("#scoreSub").textContent = "جارٍ فحص الأقراص وبرامج التشغيل والملفات المؤقتة، ويستغرق ذلك أقل من دقيقة";
  }
  $("#todoHint").textContent = ready ? "" : "جارٍ جمع البيانات";
  $("#todoList").innerHTML = !ready ? `<div class="loading" style="padding:30px"><div class="spin"></div></div>`
    : D.items.length ? D.items.map((it) => `<div class="ti"><span class="sev ${it.sev}"></span><div class="grow"><b>${esc(it.title)}</b>
        <span class="small">${esc(it.detail)}${it.size ? " · " + fmtSize(it.size) : ""}</span></div>
        <button class="btn ghost sm" data-goto="${it.go}">${it.go === "temp" || it.go === "home" ? "تنظيف" : "عرض"}</button></div>`).join("")
    : `<div class="empty" style="padding:30px"><div class="big">✨</div>لا توجد مشكلات</div>`;
  const lv = D.live;
  const sysd = lv.disks.find((d) => d.path.toUpperCase() === "C:\\") || lv.disks[0];
  const k = [
    ["المعالج", "cpu", "#7c5cff", lv.cpu != null ? Math.round(lv.cpu) + "%" : "—", D.health?.cpu?.name ? D.health.cpu.name.replace(/\(R\)|\(TM\)|CPU|@.*$/g, "").trim() : "الاستخدام الحالي"],
    ["الذاكرة", "ram", "#22d3ee", lv.ram ? Math.round(lv.ram.percent) + "%" : "—", lv.ram ? `${fmtSize(lv.ram.used)} من ${fmtSize(lv.ram.total)}` : ""],
    ["قرص النظام", "db", "#ffb547", sysd ? fmtSize(sysd.free) : "—", "متاح من " + (sysd ? fmtSize(sysd.total) : "")],
    ["مدة التشغيل", "gauge", "#34e3a1", lv.uptime ? fmtUptime(lv.uptime).split(" و")[0] : "—", lv.uptime ? "منذ آخر تشغيل: " + fmtUptime(lv.uptime) : ""],
  ];
  $("#liveKpis").innerHTML = k.map(([l, ic, h, v, s]) => `<div class="glass kpi4"><div class="l"><span>${l}</span>${tile(ic, h, "")}</div><b>${v}</b><div class="small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(s)}</div></div>`).join("");
  const hd = D.health?.disks || [];
  $("#dashDrives").innerHTML = lv.disks.map((d) => {
    const pct = d.total ? (d.used / d.total) * 100 : 0;
    const phys = hd.find((x) => x.letters.includes(d.path.slice(0, 2)));
    const cls = pct > 92 ? "red" : pct > 85 ? "amber" : "";
    return `<div class="glass drv"><div class="row">${tile("db", phys?.media === "HDD" ? "#ffb547" : "#22d3ee", "")}<div class="grow"><b>القرص ${d.path.slice(0, 2)}</b>
      <div class="small">${phys ? esc(phys.media + (phys.bus ? " · " + phys.bus : "")) : ""}</div></div>
      ${phys ? `<span class="tag ${phys.state}">${SEVTXT[phys.state] || ""}</span>` : ""}</div>
      <div class="meter big ${cls}"><i style="width:${pct.toFixed(0)}%"></i></div>
      <div class="small">متاح ${fmtSize(d.free)} من ${fmtSize(d.total)}</div></div>`;
  }).join("");
}
$("#todoList").addEventListener("click", (e) => { const b = e.target.closest("[data-goto]"); if (b) go(b.dataset.goto); });
SCREEN_HOOKS.dash = () => { greet(); loadDash(); };

function updateBadges() {
  if (!D) return;
  const h = D.health;
  const nH = h ? h.problems + h.disks.filter((d) => d.state !== "good").length + h.gpus.filter((g) => g.state === "bad").length : 0;
  $("#cntHealth").hidden = !nH; $("#cntHealth").textContent = nH;
  const t = T?.result?.cats;
  if (t) { const junk = t.filter((c) => c.default && !c.locked).reduce((a, c) => a + c.size, 0); $("#cntTemp").hidden = junk < 50 * 1048576; $("#cntTemp").textContent = fmtSize(junk); }
}

/* ================================================================ صحة الجهاز */
let H = null, healthTimer;
async function loadHealth() {
  try { H = await api("/api/health"); } catch { return; }
  renderHealth();
  clearTimeout(healthTimer);
  const busy = H.status.phase === "scanning" || H.updates.state === "checking" || H.updates.install === "installing";
  if (busy && S.screen === "health") healthTimer = setTimeout(loadHealth, 1500);
}
function renderHealth() {
  const r = H.result;
  if (!r) { $("#healthBody").innerHTML = loadingBox("جارٍ فحص المكونات وبرامج التشغيل... يستغرق ذلك نحو نصف دقيقة"); return; }
  const dBad = r.disks.filter((d) => d.state !== "good");
  const gpu = r.gpus.find((g) => !/intel|basic/i.test(g.name)) || r.gpus[0];
  const missing = r.problems.filter((p) => p.missing);
  const U = H.updates;
  const upd = U.items || [];
  const k = [
    ["الأقراص", "db", "#22d3ee", dBad.length ? `<span style="color:var(--amber)">تنبيه</span>` : `<span style="color:var(--green)">سليمة</span>`, `${r.disks.length} ${r.disks.length === 1 ? "قرص" : "أقراص"}${dBad.length ? "، " + dBad.length + " تتطلب الانتباه" : " سليمة"}`],
    ["بطاقة الرسومات", "gpu", "#7c5cff", gpu ? (gpu.state === "good" ? `<span style="color:var(--green)">يعمل</span>` : `<span style="color:var(--red)">مشكلة</span>`) : "—", gpu ? `تاريخ برنامج التشغيل ${gpu.date || "—"}` : ""],
    ["أجهزة بها مشكلات", "alert", "#ff5d73", `<span style="color:${r.problems.length ? "var(--red)" : "var(--green)"}">${r.problems.length}</span>`, missing.length ? `${missing.length} بدون برنامج تشغيل` : r.problems.length ? "برنامج تشغيل لا يعمل بشكل صحيح" : "جميع برامج التشغيل تعمل"],
    ["تحديثات برامج التشغيل", "update", "#ffb547", U.state === "done" ? `<span style="color:${upd.length ? "var(--amber)" : "var(--green)"}">${upd.length}</span>` : "؟", U.state === "done" ? (upd.length ? "عبر Windows Update" : "جميعها محدّثة") : U.state === "checking" ? "جارٍ البحث..." : "لم يتم البحث بعد"],
  ];
  const disks = r.disks.map((d) => {
    const det = [d.media, d.bus, fmtSize(d.size), d.letters.length ? "محرك الأقراص " + d.letters.join(" ") : ""].filter(Boolean).join(" · ");
    const extra = [d.hours != null ? `${num(d.hours)} ساعة تشغيل` : "", d.temp ? `${d.temp}°` : "", d.wear != null ? `نسبة الاستهلاك ${d.wear}%` : ""].filter(Boolean).join(" · ");
    return `<div class="ti">${tile("db", d.state === "good" ? "#34e3a1" : "#ffb547")}<div class="grow"><b class="ltr" style="text-align:right">${esc(d.name)}</b><span class="small">${esc(det)}</span>
      ${d.issues.length ? `<div class="small" style="color:var(--amber)">${esc(d.issues.join("، "))}</div>` : ""}</div>
      <div class="side2"><span class="tag ${d.state}">${d.state === "good" ? "سليم" : d.state === "bad" ? "حرج" : "تنبيه"}</span>${extra ? `<div class="small" style="margin-top:4px">${esc(extra)}</div>` : ""}</div></div>`;
  }).join("");
  const gpus = r.gpus.map((g) => `<div class="ti">${tile("gpu", g.state === "good" ? "#7c5cff" : "#ff5d73")}<div class="grow"><b class="ltr" style="text-align:right">${esc(g.name)}</b>
      <span class="small">إصدار برنامج التشغيل <span class="ltr">${esc(g.driver || "—")}</span> · ${esc(g.date || "")}${g.ram > 0 ? " · الذاكرة " + fmtSize(g.ram) : ""}</span></div>
      <div class="side2"><span class="tag ${g.state}">${g.state === "good" ? "يعمل" : g.state === "bad" ? "بدون برنامج تشغيل" : "به مشكلة"}</span></div></div>`).join("");
  const probRows = r.problems.map((p) => `<div class="tr"><div class="thumb">${icon("alert", "sm")}</div><div style="min-width:0"><div class="nm">${esc(p.name)}</div><div class="pth ltr">${esc(p.hw)}</div></div>
      <span class="small">${esc(p.why)}</span><span class="tag ${p.missing ? "bad" : "warn"}">${p.missing ? "مفقود" : "مشكلة"}</span>
      <div class="row" style="gap:6px;justify-content:flex-end">${devFixBtn(p)}<button class="btn ghost sm" data-devmgmt>إدارة الأجهزة</button></div></div>`).join("");
  const updRows = upd.map((u) => `<div class="tr"><div class="thumb">${icon("update", "sm")}</div><div style="min-width:0"><div class="nm ltr" style="text-align:right">${esc(u.model || u.title)}</div><div class="small">${esc(u.maker || "")} ${u.cls ? "· " + esc(u.cls) : ""}</div></div>
      <span class="small">الإصدار ${esc(u.ver || "")}</span><span class="tag warn">يتوفر تحديث</span>
      ${r.admin ? `<button class="btn ghost sm" data-install="${esc(u.title)}">تحديث</button>` : "<span></span>"}</div>`).join("");
  let updHead;
  if (U.install === "installing") updHead = `<div class="loading"><div class="spin"></div>جارٍ تنزيل برامج التشغيل وتثبيتها عبر Windows Update... قد يستغرق ذلك بضع دقائق</div>`;
  else if (U.state === "checking") updHead = `<div class="loading"><div class="spin"></div>جارٍ البحث عن تحديثات برامج التشغيل عبر Windows Update...</div>`;
  else if (U.state !== "done") updHead = `<div class="ti" style="padding:14px 16px"><div class="grow"><b>تحديثات برامج التشغيل</b><span class="small">البحث عبر Windows Update عن إصدارات أحدث من برامج تشغيل مكونات الجهاز</span></div><button class="btn sm" id="chkUpd">${icon("search", "sm")} البحث الآن</button></div>`;
  else updHead = "";
  const installMsg = U.install === "reboot" ? `<div class="note">${icon("refresh")} تم تثبيت برامج التشغيل. يلزم إعادة تشغيل الجهاز لتفعيلها.</div>` : U.install === "error" ? `<div class="note">${icon("alert")} تعذّر تثبيت برامج التشغيل. يمكنك المحاولة من إعدادات Windows Update.</div>` : "";
  const cpu = r.cpu || {}, b = r.board || {}, os = r.os || {}, ram = r.ram || {};
  const scr = r.gpus.find((g) => g.w);
  const net = r.net[0];
  const specs = [
    ["cpu", "#7c5cff", "المعالج", (cpu.name || "").replace(/\(R\)|\(TM\)/g, ""), cpu.cores ? `${cpu.cores} أنوية · ${cpu.threads} مسارات · ${(cpu.mhz / 1000).toFixed(1)} GHz` : ""],
    ["ram", "#22d3ee", "الذاكرة", fmtSize(ram.total) + (ram.type ? " " + ram.type : ""), [ram.speed ? ram.speed + " MHz" : "", ram.sticks ? `${ram.sticks} ${ram.sticks === 1 ? "وحدة" : "وحدات"}` : ""].filter(Boolean).join(" · ")],
    ["board", "#ffb547", "الطراز واللوحة الأم", [b.pcmaker, b.model].filter(Boolean).join(" "), [b.maker, b.product].filter(Boolean).join(" ") + (b.bios ? ` · BIOS ${b.bios}` : "")],
    ["windows", "#22d3ee", "نظام التشغيل", (os.name || "").replace(/Microsoft\s*|[\u200e\u200f]/g, ""), `الإصدار ${os.build || ""} · ${os.arch || ""}${os.installed ? " · تاريخ التثبيت " + os.installed : ""}`],
    ["screen", "#34e3a1", "الشاشة", scr ? `${scr.w}×${scr.h}` : "—", scr?.hz ? `${scr.hz} Hz` : ""],
    ["net", "#a78bfa", "الشبكة", net ? net.name : "غير متصل بشبكة سلكية", net ? net.speed : ""],
  ];
  if (r.battery_now) specs.push(["battery", "#34e3a1", "البطارية", r.battery_now.percent + "%", r.battery_now.plugged ? "قيد الشحن" : "تعمل على البطارية"]);
  S.specsText = specs.map(([, , l, v, s]) => `${l}: ${v}${s ? " (" + s + ")" : ""}`).join("\n") + "\n" + r.gpus.map((g) => `بطاقة الرسومات: ${g.name} (برنامج التشغيل ${g.driver})`).join("\n") + "\n" + r.disks.map((d) => `قرص: ${d.name} ${d.media} ${fmtSize(d.size)}`).join("\n");

  $("#healthBody").innerHTML = `
    ${r.admin ? "" : `<div class="note">${icon("shield")}<div class="grow">تتطلب بعض التفاصيل، مثل حرارة الأقراص ونسبة استهلاكها وساعات تشغيلها، وكذلك تثبيت برامج التشغيل، تشغيل بصمة بصلاحيات المسؤول.</div>${adminBtn()}</div>`}
    ${installMsg}
    <div class="kpis4">${k.map(([l, ic, h, v, s]) => `<div class="glass kpi4"><div class="l"><span>${l}</span>${tile(ic, h, "")}</div><b>${v}</b><div class="small">${esc(s)}</div></div>`).join("")}</div>
    <div class="two"><div class="glass card"><h3>${tile("db", "#22d3ee", "")} حالة الأقراص</h3>${disks}</div>
      <div class="glass card"><h3>${tile("gpu", "#7c5cff", "")} بطاقة الرسومات</h3>${gpus}</div></div>
    <div class="secttl"><h3>برامج التشغيل</h3>${upd.length && r.admin ? `<button class="btn sm" id="installAll">${icon("update", "sm")} تحديث الكل (${upd.length})</button>` : U.state === "done" ? `<button class="btn ghost sm" id="chkUpd">${icon("refresh", "sm")} إعادة البحث</button>` : ""}</div>
    <div class="glass tbl dtbl" style="margin-bottom:18px">${updHead}${probRows}${updRows}
      ${U.state === "done" && !upd.length && !r.problems.length ? `<div class="ti" style="padding:14px 16px"><span class="sev good"></span><div class="grow"><b>جميع برامج التشغيل سليمة</b><span class="small">لا توجد أجهزة بدون برامج تشغيل، ولا تحديثات متاحة عبر Windows Update</span></div></div>` : ""}</div>
    ${(r.vendors || []).length ? `<div class="secttl"><h3>مصادر التحديث الرسمية</h3><span class="small">أدوات الشركات المصنّعة لقطع جهازك، تكمّل Windows Update</span></div>
    <div class="vendors">${r.vendors.map((v) => `<div class="glass vend"><div class="hd">${tile(v.pc ? "board" : "update", v.pc ? "#ffb547" : "#7c5cff")}<b>${esc(v.name)}</b>
        ${v.tool ? `<span class="tag good" style="margin-right:auto">مثبتة</span>` : ""}</div>
      <p>${esc(v.desc)}<br><span class="small">لـ: ${esc(v.why.join("، "))}</span></p>
      <button class="btn ghost sm" data-vendor="${v.id}">${icon("open", "sm")} ${v.tool ? "فتح الأداة" : "فتح الصفحة الرسمية"}</button></div>`).join("")}</div>` : ""}
    ${(r.drivers || []).length ? `<div class="secttl"><h3>برامج التشغيل الرئيسية</h3><span class="small">يُعدّ برنامج التشغيل قديماً إذا مضى على إصداره أكثر من ${r.old_years} سنوات</span></div>
    <div class="glass tbl drvtbl" style="margin-bottom:18px">${r.drivers.map((d) => `<div class="tr"><span class="tag">${esc(d.cls)}</span>
      <div style="min-width:0"><div class="nm ltr" style="text-align:right">${esc(d.name)}</div><div class="small">${esc(d.maker || "")}</div></div>
      <span class="small ltr" style="text-align:right">${esc(d.ver || "")}</span><span class="small">${esc(d.date || "—")}</span>
      ${d.old ? `<span class="tag warn">قديم (${d.age} سنة)</span>` : `<span class="tag good">حديث</span>`}</div>`).join("")}</div>` : ""}
    <div class="secttl"><h3>مواصفات الجهاز</h3></div>
    <div class="glass card"><div class="specs">${specs.map(([ic, h, l, v, s]) => `<div class="spec">${tile(ic, h)}<div style="min-width:0"><span class="small">${l}</span><b>${esc(v || "—")}</b><span class="small">${esc(s || "")}</span></div></div>`).join("")}</div></div>`;
}
// زر إصلاح الجهاز: تعريف متوافق من مخزن التعريفات، أو إعادة تشغيل الجهاز
function devFixBtn(p) {
  if (!p.id || p.missing || !p.fix) return "";
  if (S.devBusy === p.id) return `<span class="small"><span class="spin xs"></span> جارٍ الإصلاح...</span>`;
  const dis = S.devBusy ? "disabled" : "";
  return p.fix.kind === "driver"
    ? `<button class="btn sm" data-devfix="${esc(p.id)}" ${dis}>${icon("check", "sm")} استخدام برنامج التشغيل المتوافق</button>`
    : `<button class="btn ghost sm" data-devfix="${esc(p.id)}" ${dis}>${icon("refresh", "sm")} إعادة تشغيل الجهاز</button>`;
}
async function devFix(id) {
  const p = H.result.problems.find((x) => x.id === id); if (!p) return;
  const f = p.fix;
  const body = f.kind === "driver"
    ? `<p>برنامج التشغيل الحالي لـ <b>${esc(p.name)}</b> (الإصدار <span class="ltr">${esc(f.cur || "")}</span>) لا يتوافق مع برنامج تشغيل المكوّن الرئيسي المرتبط به.</p>
       <p>سيتم تثبيت الإصدار المتوافق <b class="ltr">${esc(f.ver)}</b> الموجود مسبقاً في مخزن برامج التشغيل على جهازك.</p>
       <p class="small">يتطلب ذلك صلاحيات المسؤول. قد يتوقف الصوت أو الجهاز لثوانٍ أثناء التثبيت، ويمكن الرجوع إلى الإصدار السابق من «إدارة الأجهزة».</p>`
    : `<p>سيتم إيقاف <b>${esc(p.name)}</b> ثم تشغيله من جديد، وهو ما يحل كثيراً من مشكلات بدء تشغيل الأجهزة.</p>
       <p class="small">يتطلب ذلك صلاحيات المسؤول، وقد يتوقف الجهاز لثوانٍ.</p>`;
  if (!(await confirmBox(f.kind === "driver" ? "إصلاح برنامج التشغيل" : "إعادة تشغيل الجهاز", body, f.kind === "driver" ? "تثبيت" : "إعادة التشغيل"))) return;
  S.devBusy = id; renderHealth();
  try {
    const r = await api("/api/health/devfix", { id });
    toast(r.msg, r.working ? "check" : "alert");
  } catch (er) { toast(er.message, "x"); }
  S.devBusy = null;
  renderHealthLoading(); H = null; loadHealth();
}
$("#healthBody").addEventListener("click", async (e) => {
  const df = e.target.closest("[data-devfix]"); if (df) return devFix(df.dataset.devfix);
  const t = e.target.closest("#chkUpd,#installAll,[data-install],[data-devmgmt],[data-vendor]"); if (!t) return;
  if (t.dataset.vendor) return api("/api/vendor/open", { id: t.dataset.vendor }).then((r) => toast(r.tool ? "تم فتح الأداة" : "تم فتح الصفحة الرسمية في المتصفح", "open")).catch((er) => toast(er.message, "x"));
  if (t.id === "chkUpd") { await api("/api/health/updates", {}); return loadHealth(); }
  if (t.dataset.devmgmt !== undefined) return api("/api/devmgmt", {});
  const titles = t.id === "installAll" ? H.updates.items.map((u) => u.title) : [t.dataset.install];
  if (!(await confirmBox("تحديث برامج التشغيل", `<p>سيتم تنزيل ${titles.length === 1 ? "برنامج التشغيل" : titles.length + " برامج تشغيل"} وتثبيتها عبر Windows Update.</p><p class="small">قد يلزم إعادة تشغيل الجهاز بعد التثبيت.</p>`, "تحديث"))) return;
  try { await api("/api/health/install", { titles }); loadHealth(); } catch (er) { toast(er.message, "x"); }
});
$("#healthRe").addEventListener("click", async () => { await api("/api/health/scan", {}); H = null; renderHealthLoading(); loadHealth(); });
function renderHealthLoading() { $("#healthBody").innerHTML = loadingBox("جارٍ فحص المكونات وبرامج التشغيل... يستغرق ذلك نحو نصف دقيقة"); }
$("#copySpecs").addEventListener("click", async () => {
  if (!S.specsText) return toast("يُرجى الانتظار حتى اكتمال الفحص", "x");
  try { await navigator.clipboard.writeText(S.specsText); toast("تم نسخ المواصفات"); }
  catch { const ta = document.createElement("textarea"); ta.value = S.specsText; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); toast("تم نسخ المواصفات"); }
});
SCREEN_HOOKS.health = loadHealth;

/* ================================================================ الملفات المؤقتة */
let T = null, tempTimer;
const TEMP_H = { user_temp: "#22d3ee", browser: "#7c5cff", thumbs: "#ffb547", crash: "#ff5d73", win_temp: "#22d3ee", updates: "#34e3a1", recycle: "#8a8fb0" };
async function loadTemp() {
  try { T = await api("/api/temp"); } catch { return; }
  if (T.result && !S.tempSel) S.tempSel = new Set(T.result.cats.filter((c) => c.default && !c.locked).map((c) => c.key));
  renderTemp(); updateBadges();
  clearTimeout(tempTimer);
  if (T.status.phase === "scanning" && S.screen === "temp") tempTimer = setTimeout(loadTemp, 1000);
}
function renderTemp() {
  const r = T.result;
  if (!r || T.status.phase === "scanning") {
    $("#tempBody").innerHTML = loadingBox("جارٍ حساب حجم الملفات المؤقتة" + (T.status.current ? ": " + esc(T.status.current) : "...")); $("#tempClean").disabled = true; return;
  }
  const sel = S.tempSel;
  const total = r.cats.filter((c) => sel.has(c.key)).reduce((a, c) => a + c.size, 0);
  $("#tempClean").disabled = !total;
  $("#tempCleanLbl").textContent = total ? `تنظيف ${fmtSize(total)}` : "تنظيف";
  const all = r.cats.filter((c) => !c.locked).reduce((a, c) => a + c.size, 0);
  $("#tempBody").innerHTML = `
    <div class="glass card" style="display:flex;align-items:center;gap:18px;margin-bottom:16px">${tile("sparkles", "#22d3ee")}
      <div class="grow"><b style="font-size:20px">${fmtSize(all)}</b><div class="small">ملفات مؤقتة قابلة للتنظيف</div></div>
      ${r.admin ? "" : `<span class="small">تتوفر ملفات نظام إضافية تتطلب صلاحيات المسؤول</span>${adminBtn()}`}</div>
    <div class="glass tbl ctbl">${r.cats.map((c) => `<div class="tr ${c.locked ? "off" : ""}">
      ${c.locked ? "<span></span>" : `<span class="cbx ${sel.has(c.key) ? "on" : ""}" data-tc="${c.key}"></span>`}
      ${tile(c.icon, TEMP_H[c.key] || "#7c5cff")}
      <div style="min-width:0"><div class="nm">${esc(c.name)}</div><div class="small">${esc(c.desc)}</div></div>
      ${c.locked ? `<span class="lockchip">تتطلب صلاحيات المسؤول</span>` : `<span class="small">${num(c.count)} ${c.key === "recycle" ? "عنصر" : "ملف"}</span>`}
      <b style="white-space:nowrap;min-width:80px;text-align:left">${c.locked ? "—" : fmtSize(c.size)}</b></div>`).join("")}</div>
    <p class="small" style="margin-top:12px">لا يتم حذف الملفات المؤقتة التي أُنشئت خلال الساعتين الأخيرتين لاحتمال استخدامها من برامج قيد التشغيل، ويتم تخطي أي ملف مقفل.</p>`;
}
$("#tempBody").addEventListener("click", (e) => {
  const c = e.target.closest("[data-tc]"); if (!c) return;
  const k = c.dataset.tc; S.tempSel.has(k) ? S.tempSel.delete(k) : S.tempSel.add(k); renderTemp();
});
$("#tempRe").addEventListener("click", async () => { await api("/api/temp/scan", {}); T.status.phase = "scanning"; renderTemp(); loadTemp(); });
$("#tempClean").addEventListener("click", async () => {
  const keys = [...S.tempSel];
  const cats = T.result.cats.filter((c) => S.tempSel.has(c.key));
  const total = cats.reduce((a, c) => a + c.size, 0);
  const hasBin = S.tempSel.has("recycle");
  if (!(await confirmBox("تنظيف الملفات المؤقتة", `<p>سيتم حذف <b>${fmtSize(total)}</b> من العناصر التالية:</p><p class="small">${cats.map((c) => esc(c.name)).join("، ")}</p>
    <p class="small">الحذف نهائي، علماً أن هذه الملفات غير ضرورية ويُعاد إنشاؤها تلقائياً عند الحاجة.${hasBin ? ` <b style="color:var(--amber)">سيتم إفراغ سلة المحذوفات ولا يمكن استعادة محتوياتها.</b>` : ""}</p>`, "تنظيف", hasBin))) return;
  $("#tempBody").innerHTML = cleanBox(null, total);
  $("#tempClean").disabled = true;
  // نسأل الخادم عن التقدم كل نص ثانية لحد ما يخلص التنظيف
  let done = false;
  (async function poll() {
    if (done) return;
    try { const st = await api("/api/temp"); if (!done && st.cleaning) $("#tempBody").innerHTML = cleanBox(st.cleaning, total); } catch { /* نكمل */ }
    if (!done) setTimeout(poll, 500);
  })();
  try {
    const r = await api("/api/temp/clean", { keys }).finally(() => { done = true; });
    const skipped = r.report.reduce((a, x) => a + x.skipped, 0);
    toast(`تم تنظيف ${fmtSize(r.freed)}` + (skipped ? ` — وتم تخطي ${num(skipped)} ملف قيد الاستخدام` : ""), "sparkles");
    refreshInfo();
  } catch (er) { toast(er.message, "x"); }
  loadTemp();
});
function cleanBox(c, total) {
  const target = (c && c.target) || total || 0;
  const pct = c && target ? Math.min(100, Math.round((c.freed / target) * 100)) : 0;
  return `<div class="glass card cleanprog">
    <div style="display:flex;align-items:center;gap:14px"><div class="spin"></div>
      <div class="grow"><b>جارٍ التنظيف${c && c.current ? ": " + esc(c.current) : "..."}</b>
        <div class="small">${c ? `المرحلة ${num(c.step)} من ${num(c.steps)}` : "جارٍ التحضير"}</div></div>
      <b class="gtext" style="font-size:22px">${pct}%</b></div>
    <div class="meter big"><i style="width:${pct}%"></i></div>
    <div class="small" style="display:flex;gap:18px;flex-wrap:wrap">
      <span>تم تحرير <b>${fmtSize(c ? c.freed : 0)}</b> من ${fmtSize(target)}</span>
      <span>${num(c ? c.files : 0)} ملف محذوف</span>
      ${c && c.skipped ? `<span>${num(c.skipped)} ملف قيد الاستخدام تم تخطيه</span>` : ""}</div></div>`;
}
SCREEN_HOOKS.temp = loadTemp;

/* ================================================================ ملفات النظام */
let Y = null, sysTimer;
const SYS_H = { hiber: "#7c5cff", pagefile: "#8a8fb0", winold: "#22d3ee", restore: "#ffb547", winsxs: "#34e3a1" };
async function loadSys() {
  try { Y = await api("/api/sysfiles"); } catch { return; }
  renderSys();
  clearTimeout(sysTimer);
  if ((Y.status.phase === "scanning" || Y.busy) && S.screen === "sysfiles") sysTimer = setTimeout(loadSys, 1500);
}
function renderSys() {
  const r = Y.result;
  if (!r || Y.status.phase === "scanning") { $("#sysBody").innerHTML = loadingBox(Y.busy ? "جارٍ التنفيذ... قد يستغرق ذلك بضع دقائق" : "جارٍ الحساب..."); return; }
  $("#sysBody").innerHTML = `
    ${r.admin ? "" : `<div class="note">${icon("shield")}<div class="grow">يتطلب تنظيف ملفات النظام صلاحيات المسؤول. يمكنك الاطلاع على الأحجام الآن، وللتنظيف شغّل بصمة بصلاحيات المسؤول.</div>${adminBtn()}</div>`}
    <div class="sysgrid">${r.items.map((it) => {
      const size = it.known ? (it.size ? fmtSize(it.size) : "لا يوجد") : r.admin || it.key === "winsxs" ? "؟" : "يتطلب صلاحيات";
      let btn = "";
      if (it.action) {
        if (!it.available) btn = `<span class="tag good">${it.key === "restore" && it.count === 1 ? "توجد نقطة واحدة فقط" : "لا يوجد ما يُحذف"}</span>`;
        else if (!r.admin) btn = adminBtn("التشغيل كمسؤول للتنظيف");
        else btn = `<button class="btn ${it.key === "winsxs" ? "" : "danger"} sm" data-sys="${it.key}" ${Y.busy ? "disabled" : ""}>${Y.busy === it.key ? "جارٍ التنفيذ..." : esc(it.action)}</button>`;
      } else btn = `<span class="small">${icon("eye", "sm")} للاطلاع فقط</span>`;
      return `<div class="glass sysc"><div class="hd">${tile(it.icon, SYS_H[it.key])}<b>${esc(it.name)}</b></div>
        <div class="sz ${it.known && it.size ? "gtext" : ""}" style="margin:0">${size}${it.count ? `<span class="small"> · ${it.count} نقاط</span>` : ""}</div>
        <p>${esc(it.desc)}</p><div>${btn}</div></div>`;
    }).join("")}</div>`;
}
const SYS_CONFIRM = {
  hiber: ["تعطيل السبات", `<p>سيُحذف ملف السبات وتُستعاد مساحته. سيبقى وضع السكون (Sleep) متاحاً، لكن سيتعطل وضع السبات (Hibernate) وقد تتوقف ميزة بدء التشغيل السريع.</p><p class="small">يمكن إعادة تفعيله في أي وقت بالأمر <span class="ltr">powercfg /h on</span>.</p>`],
  winold: ["حذف Windows.old", `<p>لن تتمكن بعد الحذف من الرجوع إلى إصدار ويندوز السابق. إذا كان النظام يعمل بشكل سليم بعد الترقية، فلا داعي للاحتفاظ به.</p><p class="small">الحذف نهائي وقد يستغرق بضع دقائق.</p>`],
  restore: ["حذف نقاط الاستعادة القديمة", `<p>سيتم حذف جميع نقاط الاستعادة باستثناء أحدثها.</p><p class="small">الحذف نهائي.</p>`],
  winsxs: ["تنظيف مخزن مكونات ويندوز", `<p>سيتم تشغيل أداة ويندوز الرسمية (DISM) لإزالة الإصدارات القديمة من مكونات النظام بعد التحديثات.</p><p class="small">الإجراء آمن، وقد يستغرق من 5 إلى 20 دقيقة. يُرجى عدم إيقاف تشغيل الجهاز أثناء التنفيذ.</p>`],
};
$("#sysBody").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-sys]"); if (!b) return;
  const k = b.dataset.sys, [title, body] = SYS_CONFIRM[k];
  if (!(await confirmBox(title, body, "تنفيذ", k !== "winsxs"))) return;
  const p = api("/api/sysfiles/act", { key: k });
  setTimeout(loadSys, 300);
  try { const r = await p; toast(r.freed ? `تمت استعادة ${fmtSize(r.freed)}` : "اكتملت العملية", "sparkles"); refreshInfo(); }
  catch (er) { toast(er.message, "x"); }
  loadSys();
});
$("#sysRe").addEventListener("click", async () => { await api("/api/sysfiles/scan", {}); Y.status.phase = "scanning"; renderSys(); loadSys(); });
SCREEN_HOOKS.sysfiles = loadSys;

// العدادات بالقائمة الجانبية بتتحدث حتى لو ما فتحت الشاشات
(async function badgeLoop() {
  try {
    if (!T || T.status.phase === "scanning") T = await api("/api/temp");
    if (!D || !D.ready.health) { D = await api("/api/dashboard"); if (S.screen === "dash") renderDash(); }
    updateBadges();
  } catch { /* نكمل */ }
  setTimeout(badgeLoop, (D && D.ready.health && T && T.status.phase !== "scanning") ? 15000 : 2500);
})();
