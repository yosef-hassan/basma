"use strict";
/* شاشات إضافية: حماية التنزيلات، البرامج غير المرغوب فيها، وضع الألعاب، التقرير الأسبوعي، التشغيل بالخلفية */

const agoT = (ts) => {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return "الآن";
  if (s < 3600) return `منذ ${Math.round(s / 60)} دقيقة`;
  const d = new Date(ts * 1000), t = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const today = new Date(); today.setHours(0, 0, 0, 0);
  if (d >= today) return "اليوم " + t;
  if (d >= today - 86400000) return "أمس " + t;
  return d.toLocaleDateString("en-GB") + " " + t;
};
const SEV_PUP = { risk: ["bad", "#ff5d73"], hijack: ["bad", "#ff5d73"], spy: ["warn", "#ffb547"], mislead: ["warn", "#ffb547"], ads: ["warn", "#ffb547"], nag: ["", "#8a8fb0"], review: ["", "#8a8fb0"] };

/* ================================================================ حالة الخلفية (لكل الشاشات) */
const BG = { data: null };
async function loadBg() {
  try { BG.data = await api("/api/bg"); } catch { return; }
  const dot = $("#gameDot"); if (dot) dot.hidden = !BG.data.game;
}
setInterval(loadBg, 15000); setTimeout(loadBg, 1500);

/* ================================================================ حماية التنزيلات */
const DG = { data: null, timer: null };
async function loadGuard() {
  clearTimeout(DG.timer);
  try { DG.data = await api("/api/guard"); renderGuard(); } catch { return; }
  if (S.screen === "dlguard") DG.timer = setTimeout(loadGuard, 3000);
}
const DG_STATE = { safe: ["good", "آمن"], threat: ["bad", "تهديد"], unsigned: ["warn", "غير موقّع"], error: ["", "تعذّر الفحص"] };
const DG_KIND = { exec: "apps", archive: "box", macro: "docs", other: "file" };
function renderGuard() {
  const d = DG.data; if (!d) return ($("#dlBody").innerHTML = loadingBox("جارٍ التحميل..."));
  const c = d.cfg, bgOn = S.settings.run_background;
  $("#dlBody").innerHTML = `
    ${!d.defender ? `<div class="note warn">${icon("alert")}<div class="grow">لم يُعثر على Microsoft Defender على هذا الجهاز، ولا يمكن فحص التنزيلات.</div></div>` : ""}
    <div class="glass" style="margin-bottom:16px">
      <div class="setrow">${tile("dlshield", c.on ? "#34e3a1" : "#8a8fb0")}<div class="grow"><b>مراقبة مجلد التنزيلات</b>
        <span class="small">${c.on ? (d.scanning ? `جارٍ فحص ${esc(d.scanning)}...` : d.running ? "تعمل الآن · يُفحص كل ملف جديد فور اكتمال تنزيله" : "جارٍ البدء...") : "متوقفة. لن تُفحص الملفات الجديدة تلقائياً"}</span></div>
        <span class="switch ${c.on ? "on" : ""}" data-dg="dl_guard"></span></div>
      ${c.folders.map((f) => `<div class="setrow" style="padding-top:6px;padding-bottom:6px">${icon("folder", "sm")}<span class="ltr grow" style="text-align:right">${esc(f)}</span>
        ${c.folders.length > 1 ? `<button class="btn ghost sm" data-dgrm="${esc(f)}">${icon("x", "sm")}</button>` : ""}</div>`).join("")}
      <div class="setrow" style="padding-top:4px"><span class="grow"></span><button class="btn ghost sm" id="dgAdd">${icon("plus", "sm")} إضافة مجلد</button></div>
      <div class="setrow"><div class="grow"><b>فحص الملفات المضغوطة</b><span class="small">ZIP و RAR و 7z، بما فيها الملفات الموجودة داخلها</span></div>
        <span class="switch ${c.archives ? "on" : ""}" data-dg="dl_archives"></span></div>
      <div class="setrow"><div class="grow"><b>فحص كل أنواع الملفات</b><span class="small">بشكل افتراضي يتم فحص البرامج والمضغوطات والمستندات التي قد تحتوي على وحدات ماكرو فقط</span></div>
        <span class="switch ${c.all ? "on" : ""}" data-dg="dl_all"></span></div>
    </div>
    <div class="secttl"><h3>آخر الملفات التي تم فحصها</h3></div>
    <div class="glass tbl dgtbl">${d.log.length ? d.log.map((x) => {
      const [cls, lbl] = DG_STATE[x.state] || ["", ""];
      return `<div class="tr"><div class="thumb" style="color:${x.state === "threat" ? "var(--red)" : "var(--mut)"}">${icon(DG_KIND[x.kind] || "file", "sm")}</div>
        <div class="minw"><b class="ltr ell" style="display:block;text-align:right">${esc(x.name)}</b><span class="small ell">${esc(x.detail || "")}</span></div>
        <span class="small">${fmtSize(x.size)}</span><span class="small">${agoT(x.ts)}</span>
        <span class="tag ${cls}">${lbl}${x.state === "threat" && x.isolated ? " · معزول" : ""}</span></div>`;
    }).join("") : `<div class="empty" style="padding:30px">لم يُفحص أي ملف بعد. نزّل ملفاً وسيظهر هنا خلال ثوانٍ</div>`}</div>
    ${!bgOn ? `<div class="note" style="margin-top:14px">${icon("alert")}<div class="grow">تعمل المراقبة ما دام بصمة مفتوحاً. لتعمل دائماً، فعّل «تشغيل بصمة في الخلفية عند بدء ويندوز» من الإعدادات.</div>
      <button class="btn ghost sm" data-goto="settings">الإعدادات</button></div>`
      : `<p class="small" style="margin-top:12px">${icon("check", "sm")} المراقبة تعمل في الخلفية حتى لو كانت نافذة بصمة مغلقة (الأيقونة بجانب الساعة).</p>`}`;
}
$("#dlBody").addEventListener("click", async (e) => {
  const t = e.target.closest("[data-dg],[data-dgrm],#dgAdd,[data-goto]"); if (!t) return;
  if (t.dataset.goto) return go(t.dataset.goto);
  try {
    if (t.dataset.dg) { const k = t.dataset.dg; S.settings[k] = !DG.data.cfg[{ dl_guard: "on", dl_archives: "archives", dl_all: "all" }[k]]; DG.data = await api("/api/guard/set", { [k]: S.settings[k] }); }
    else if (t.dataset.dgrm) DG.data = await api("/api/guard/folder", { path: t.dataset.dgrm, remove: true });
    else if (t.id === "dgAdd") return addFolder(async (p) => { DG.data = await api("/api/guard/folder", { path: p }); renderGuard(); });
  } catch (er) { toast(er.message, "x"); }
  renderGuard();
});
SCREEN_HOOKS.dlguard = loadGuard;

/* ================================================================ البرامج غير المرغوب فيها */
const PU = { data: null, timer: null };
async function loadPup() {
  clearTimeout(PU.timer);
  try { PU.data = await api("/api/pup"); renderPup(); } catch { return; }
  if (S.screen === "pup" && !PU.data.ready) PU.timer = setTimeout(loadPup, 1500);
}
function renderPup() {
  const d = PU.data; if (!d || !d.ready) return ($("#pupBody").innerHTML = loadingBox("جارٍ فحص البرامج المثبتة وإضافات المتصفحات..."));
  const n = d.programs.length, bad = d.extensions.filter((x) => x.sev !== "review");
  const busy = ["running", "scanning"].includes(d.task.phase);
  const cnt = $("#cntPup"); if (cnt) { cnt.hidden = !(n + bad.length); cnt.textContent = n + bad.length; }
  const tagOf = (x) => { const [c] = SEV_PUP[x.sev] || [""]; return `<span class="tag ${c}">${esc(x.tag)}</span>`; };
  $("#pupBody").innerHTML = `
    ${n ? `<div class="note warn">${icon("alert")}<div class="grow">عُثر على ${n === 1 ? "برنامج واحد غير مرغوب فيه" : `${num(n)} برامج غير مرغوب فيها`}. تتم إزالتها من جذورها مع آثارها كما في «البرامج المثبتة»، وتُنشأ نقطة استعادة قبل الإزالة.</div></div>`
      : `<div class="note good">${icon("check")}<div class="grow">لم يُعثر على أي برنامج غير مرغوب فيه من البرامج المعروفة.</div></div>`}
    ${n ? `<div class="glass alist">${d.programs.map((a) => `<div class="arow">${appIcon(a)}
      <div class="grow minw"><b class="ell">${esc(a.name)}</b><span class="small ell">${esc(a.why)}${a.date ? " · ثُبّت " + esc(a.date) : ""}</span></div>
      ${tagOf(a)}<b class="acol sz">${a.size ? fmtSize(a.size) : "—"}</b>
      <button class="btn ghost sm" data-pupun="${esc(a.id)}" ${busy ? "disabled" : ""}>${icon("trash", "sm")} إزالة</button></div>`).join("")}</div>` : ""}
    <div class="secttl"><h3>إضافات المتصفحات</h3><span class="small">${d.extensions.length ? "" : "لا توجد إضافات مشبوهة"}</span></div>
    ${d.extensions.length ? `<div class="glass alist">${d.extensions.map((x) => `<div class="arow extrow ${x.blocked ? "off" : ""}">${letterTile(x.name)}
      <div class="grow minw"><b class="ell ltr" style="text-align:right">${esc(x.name)}</b><span class="small ell">${esc(x.browser)} · ${x.blocked ? "معطّلة بواسطة بصمة" : esc(x.why)}</span></div>
      ${x.blocked ? `<span class="tag">معطّلة</span>` : tagOf(x)}
      <button class="btn ghost sm ic" data-pupext="${esc(x.exe)}" data-id="${esc(x.id)}" title="فتح صفحة الإضافات في المتصفح">${icon("open", "sm")}</button>
      ${x.can_block ? `<button class="btn ghost sm" data-extact="${x.blocked ? "enable" : "disable"}" data-k="${esc(x.exe + "|" + x.id + "|" + x.profile)}">${icon(x.blocked ? "check" : "ban", "sm")} ${x.blocked ? "تفعيل" : "تعطيل"}</button>` : ""}
      <button class="btn ghost sm dangtxt" data-extact="remove" data-k="${esc(x.exe + "|" + x.id + "|" + x.profile)}">${icon("trash", "sm")} إزالة</button></div>`).join("")}</div>`
      : `<div class="glass empty" style="padding:26px"><span class="small">فُحصت إضافات Chrome و Edge و Brave و Vivaldi و Opera</span></div>`}
    ${(d.removed || []).length ? `<div class="secttl"><h3>إضافات أُزيلت ومحظورة</h3><span class="small">لن تعود إلى المتصفح ما دامت محظورة</span></div>
      <div class="glass alist">${d.removed.map((r) => `<div class="arow off">${letterTile(r.name)}
        <div class="grow minw"><b class="ell ltr" style="text-align:right">${esc(r.name)}</b><span class="small ell">${esc(r.browser)} · أُزيلت ${agoT(r.time)}</span></div>
        <button class="btn ghost sm" data-extact="unblock" data-k="${esc(r.exe + "|" + r.id + "|")}">${icon("undo", "sm")} إلغاء الحظر</button></div>`).join("")}</div>` : ""}
    <p class="small" style="margin-top:12px">قائمة مدمجة في بصمة تضم ${num(d.known)} نمطاً للبرامج والإضافات المعروفة، وتتحدث مع تحديثات بصمة. يعتمد التعطيل على سياسات المتصفح الرسمية، لذا قد يعرض المتصفح عبارة «تتم إدارته بواسطة مؤسستك» ما دامت إضافة محظورة.</p>`;
}
$("#pupBody").addEventListener("click", async (e) => {
  const u = e.target.closest("[data-pupun]"), x = e.target.closest("[data-pupext]");
  const ea = e.target.closest("[data-extact]");
  if (ea) return extAction(ea.dataset.extact, ...ea.dataset.k.split("|"));
  if (x) return api("/api/pup/openext", { exe: x.dataset.pupext, id: x.dataset.id }).then(() => toast("فُتحت صفحة الإضافات في المتصفح")).catch((er) => toast(er.message, "x"));
  if (!u) return;
  const a = PU.data.programs.find((p) => p.id === u.dataset.pupun); if (!a) return;
  if (!(await confirmBox("إزالة البرنامج؟", `<p>ستُفتح أداة الإزالة الخاصة بـ«${esc(a.name)}». اتبع خطواتها حتى النهاية.</p><p class="small">${esc(a.why)}. بعد الإزالة يبحث بصمة عن الآثار المتبقية ويعرضها عليك.</p>`, "إزالة", true))) return;
  try { await api("/api/apps/uninstall", { id: a.id }); } catch (er) { return toast(er.message, "x"); }
  go("apps");
});
async function extAction(act, exe, id, profile) {
  const x = PU.data.extensions.find((i) => i.id === id && i.exe === exe) || (PU.data.removed || []).find((i) => i.id === id && i.exe === exe);
  const nm = x ? esc(x.name) : "الإضافة", br = x ? esc(x.browser) : "المتصفح";
  if (act === "disable" && !(await confirmBox("تعطيل الإضافة؟", `<p>ستتوقف «${nm}» عن العمل في ${br} فوراً، ولن يمكن تفعيلها من المتصفح إلا من هنا.</p><p class="small">تبقى ملفات الإضافة كما هي، ويمكنك إعادة تفعيلها من بصمة في أي وقت. قد يعرض المتصفح عبارة «تتم إدارته بواسطة مؤسستك» ما دامت معطّلة.</p>`, "تعطيل"))) return;
  if (act === "remove" && !(await confirmBox("إزالة الإضافة؟", `<p>ستُنقل ملفات «${nm}» وبياناتها إلى سلة المحذوفات، وتُحظر في ${br} حتى لا تعود عبر المزامنة.</p><p class="small">يجب إغلاق ${br} قبل الإزالة. يمكنك إلغاء الحظر لاحقاً من هذه الشاشة ثم تثبيتها من جديد إن احتجت إليها.</p>`, "إزالة", true))) return;
  try {
    const r = await api("/api/pup/ext", { action: act, exe, id, profile: profile || undefined });
    toast({ disable: "عُطّلت الإضافة", enable: "فُعّلت الإضافة من جديد", remove: "أُزيلت الإضافة ونُقلت ملفاتها إلى سلة المحذوفات", unblock: "أُلغي الحظر. يمكنك تثبيت الإضافة من متجر المتصفح" }[act]);
  } catch (er) { return toast(er.message, "x"); }
  loadPup();
}
$("#pupRe").addEventListener("click", async () => { await api("/api/apps/scan", {}).catch(() => {}); PU.data = null; renderPup(); loadPup(); });
SCREEN_HOOKS.pup = loadPup;

/* ================================================================ وضع الألعاب */
const GM = { data: null, timer: null };
async function loadGame() {
  clearTimeout(GM.timer);
  try { GM.data = await api("/api/game"); renderGame(); } catch { return; }
  const dot = $("#gameDot"); if (dot) dot.hidden = !GM.data.state.active;
  if (S.screen === "game") GM.timer = setTimeout(loadGame, 5000);
}
function renderGame() {
  const d = GM.data; if (!d) return ($("#gameBody").innerHTML = loadingBox("جارٍ التحميل..."));
  const c = d.cfg, st = d.state, on = st.active;
  const mins = on ? Math.max(1, Math.round((Date.now() / 1000 - st.started) / 60)) : 0;
  const closed = (st.closed || []).map((x) => x.name);
  const runMem = d.apps.filter((a) => a.on && a.running).reduce((s, a) => s + a.mem, 0);
  const last = st.last;
  $("#gameBody").innerHTML = `
    <div class="glass gmhero ${on ? "on" : ""}">
      <div class="t big" style="--h:${on ? "#34e3a1" : "#7c5cff"};margin:0">${icon("gamepad")}</div>
      <div class="grow"><h2>${on ? "وضع الألعاب مفعّل" : "وضع الألعاب متوقف"}</h2>
        <p class="small">${on ? `منذ ${mins} دقيقة${st.game ? ` · ${esc(st.game)}` : ""} · تم تحرير ${fmtSize(st.freed || 0)} من الذاكرة${st.prev_overlay ? " · وضع الطاقة: أفضل أداء" : ""}`
          : last && last.ended ? `آخر جلسة: ${agoT(last.ended)} · حُرّر ${fmtSize(last.freed || 0)} من الذاكرة` : runMem ? `سيُحرَّر نحو ${fmtSize(runMem)} من الذاكرة بإغلاق البرامج المحددة` : "تفريغ موارد الجهاز للعبة أو لبرنامج ثقيل بضغطة واحدة"}</p></div>
      ${on ? `<span class="tag good">● يعمل</span>` : ""}
      <button class="btn ${on ? "ghost" : ""}" id="gmToggle">${on ? "إيقاف وإرجاع كل شيء" : `${icon("gamepad", "sm")} تفعيل الآن`}</button></div>
    <div class="secttl"><h3>ما الذي يتم عند التفعيل</h3></div>
    <div class="glass">
      <div class="setrow" style="align-items:flex-start">${tile("x", "#ff5d8f")}<div class="grow"><b>إغلاق البرامج في الخلفية</b>
        <span class="small">تُعاد البرامج المغلقة إلى العمل عند الإيقاف. اضغط على البرنامج لاستثنائه</span>
        <div class="gmapps">${d.apps.map((a) => `<span class="chip ${a.on ? "on" : ""}" data-gmapp="${esc(a.name)}">${a.running ? `<i class="sev good"></i>` : ""}${esc(a.label)}${a.running && a.mem ? ` <small>${fmtSize(a.mem)}</small>` : ""}</span>`).join("")}</div>
        ${on && closed.length ? `<div class="small" style="margin-top:6px">أُغلق: ${closed.map(esc).join("، ")}</div>` : ""}</div></div>
      <div class="setrow">${tile("gauge", "#7c5cff")}<div class="grow"><b>التبديل إلى وضع الطاقة «أفضل أداء»</b><span class="small">يعود وضع الطاقة السابق عند الإيقاف</span></div>
        <span class="switch ${c.power ? "on" : ""}" data-gm="game_power"></span></div>
      <div class="setrow">${tile("bell", "#ffb547")}<div class="grow"><b>إيقاف الإشعارات مؤقتاً</b><span class="small">إيقاف إشعارات التطبيقات في ويندوز حتى انتهاء اللعب</span></div>
        <span class="switch ${c.dnd ? "on" : ""}" data-gm="game_dnd"></span></div>
      <div class="setrow">${tile("calendar", "#22d3ee")}<div class="grow"><b>تأجيل المهام المجدولة</b><span class="small">يتأجل التنظيف المجدول في بصمة إلى موعده التالي</span></div>
        <span class="switch ${c.defer ? "on" : ""}" data-gm="game_defer"></span></div>
      <div class="setrow" style="align-items:flex-start">${tile("rocket", "#34e3a1")}<div class="grow"><b>التفعيل تلقائياً عند تشغيل لعبة</b>
        <span class="small">ألعاب Steam و Epic Games و Xbox و Riot و EA و Ubisoft، أو أي برنامج تحدده</span>
        ${c.auto ? `<div class="gmapps">${c.exes.map((x) => `<span class="chip on ltr">${esc(x)} <i data-gmrm="${esc(x)}" style="cursor:pointer">✕</i></span>`).join("")}
          <span class="chip" id="gmAddExe">${icon("plus", "sm")} إضافة برنامج</span></div>` : ""}
        ${c.auto && d.game ? `<div class="small" style="margin-top:6px">${icon("check", "sm")} قيد التشغيل الآن: ${esc(d.game)}</div>` : ""}</div>
        <span class="switch ${c.auto ? "on" : ""}" data-gm="game_auto"></span></div>
    </div>
    <p class="small" style="margin-top:12px">يوجد أيضاً زر سريع لوضع الألعاب في قائمة أيقونة بصمة بجانب الساعة.</p>`;
}
$("#gameBody").addEventListener("click", async (e) => {
  const t = e.target.closest("#gmToggle,[data-gm],[data-gmapp],[data-gmrm],#gmAddExe"); if (!t) return;
  const c = GM.data.cfg;
  try {
    if (t.id === "gmToggle") {
      t.disabled = true; t.innerHTML = `<span class="spin sm"></span>`;
      GM.data = await api("/api/game/toggle", {});
      toast(GM.data.state.active ? "تم تفعيل وضع الألعاب" : "تم إيقاف وضع الألعاب وإرجاع كل شيء كما كان");
      setTimeout(loadGame, 3500);
    } else if (t.dataset.gm) GM.data = await api("/api/game/set", { [t.dataset.gm]: !c[t.dataset.gm.slice(5)] });
    else if (t.dataset.gmapp) {
      const n = t.dataset.gmapp, apps = c.apps.includes(n) ? c.apps.filter((x) => x !== n) : [...c.apps, n];
      GM.data = await api("/api/game/set", { apps });
    } else if (t.dataset.gmrm) GM.data = await api("/api/game/set", { exes: c.exes.filter((x) => x !== t.dataset.gmrm) });
    else if (t.id === "gmAddExe") {
      const ok = await confirmBox("إضافة برنامج", `<p class="small" style="margin-bottom:8px">اكتب اسم ملف البرنامج كما يظهر في إدارة المهام، مثل <span class="ltr">game.exe</span>:</p>
        <input id="gmExe" class="input ltr" style="width:100%" placeholder="game.exe" maxlength="80">`, "إضافة");
      const v = ok && ($("#gmExe")?.value || "").trim();
      if (!v) return;
      if (!/^[^\\/:*?"<>|]+\.exe$/i.test(v)) return toast("اكتب اسم ملف ينتهي بـ .exe", "x");
      GM.data = await api("/api/game/set", { exes: [...new Set([...c.exes, v])] });
    }
  } catch (er) { toast(er.message, "x"); }
  renderGame();
  const dot = $("#gameDot"); if (dot) dot.hidden = !GM.data.state.active;
});
SCREEN_HOOKS.game = loadGame;

/* ================================================================ هذا الأسبوع (حالة جهازك) */
let wkAt = 0;
async function loadWeek(force) {
  if (!force && Date.now() - wkAt < 30000) return;
  wkAt = Date.now();
  let w; try { w = await api("/api/weekly"); } catch { return; }
  const box = $("#weekBox"); if (!box) return;
  const delta = w.delta == null ? "" : w.delta > 0 ? `<span class="tag good">+${w.delta} نقاط</span>` : w.delta < 0 ? `<span class="tag bad">${w.delta} نقاط</span>` : `<span class="tag">بدون تغيير</span>`;
  const cells = [
    ["sparkles", "#22d3ee", "مساحة محررة", fmtSize(w.freed)],
    ["shield", w.threats ? "#ff5d73" : "#34e3a1", "تهديدات مفتوحة", num(w.threats)],
    ["dlshield", w.blocked ? "#ff5d73" : "#a78bfa", "تنزيلات مفحوصة", w.scanned ? `${num(w.scanned)}${w.blocked ? ` · ${num(w.blocked)} معزول` : ""}` : "0"],
    ["refresh", w.updates ? "#ffb547" : "#34e3a1", "تحديثات متاحة", w.updates == null ? "—" : num(w.updates)],
  ];
  $("#weekHint").innerHTML = delta;
  box.innerHTML = cells.map(([ic, h, l, v]) => `<div class="glass wkc">${tile(ic, h)}<div><span class="small">${l}</span><b>${v}</b></div></div>`).join("");
}
const _dashHook = SCREEN_HOOKS.dash;
SCREEN_HOOKS.dash = () => { _dashHook(); loadWeek(true); };
setInterval(() => S.screen === "dash" && loadWeek(), 30000);
setTimeout(() => S.screen === "dash" && loadWeek(true), 2000);
$("#liveKpis").addEventListener("click", (e) => {
  const k = e.target.closest(".kpi4"); if (!k) return;
  const i = [...k.parentNode.children].indexOf(k);
  if (i < 2) go("perf");
});

/* ================================================================ الإعدادات: الخلفية والإشعارات */
const WK_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"];
window.renderExtraSettings = async function () {
  const box = $("#setExtra"); if (!box) return;
  const s = S.settings, b = BG.data || {};
  box.innerHTML = `
    <div class="setgrp">${icon("bell", "sm")} الإشعارات والتقرير الأسبوعي</div>
    <div class="setrow"><div class="grow"><b>تشغيل بصمة في الخلفية عند بدء ويندوز</b><span class="small">مطلوب للإشعارات وحماية التنزيلات. لا يفتح النافذة، ويبقى بصمة بجانب الساعة عند إغلاق نافذته${b.can === false ? " · يتوفر في النسخة المثبتة فقط" : ""}</span></div>
      <span class="switch ${s.run_background ? "on" : ""} ${b.can === false ? "dis" : ""}" id="bgAuto"></span></div>
    <div class="setrow"><div class="grow"><b>التقرير الأسبوعي</b><span class="small">ملخص لحالة جهازك كل أسبوع، يظهر عند أول تشغيل للجهاز بعد الموعد</span></div>
      ${s.weekly_report ? `<select class="input sel" id="repDay">${WK_DAYS.map((d, i) => `<option value="${i}" ${s.report_day === i ? "selected" : ""}>${d}</option>`).join("")}</select>
      <select class="input sel" id="repHour">${Array.from({ length: 24 }, (_, h) => `<option value="${h}" ${s.report_hour === h ? "selected" : ""}>${String(h).padStart(2, "0")}:00</option>`).join("")}</select>
      <button class="btn ghost sm" id="repTest">معاينة</button>` : ""}
      <span class="switch ${s.weekly_report ? "on" : ""}" data-sw="weekly_report"></span></div>
    <div class="setrow"><div class="grow"><b>إشعارات فورية للمشكلات المهمة</b><span class="small">تهديد جديد، أو قرص قد يتعطل، أو جهاز توقف عن العمل</span></div>
      <span class="switch ${s.notify_alerts ? "on" : ""}" data-sw="notify_alerts"></span></div>`;
};
$("#setBody").addEventListener("click", async (e) => {
  const t = e.target.closest("#bgAuto,#repTest"); if (!t) return;
  if (t.id === "bgAuto") {
    if (t.classList.contains("dis")) return toast("يتوفر هذا الخيار في النسخة المثبتة من بصمة فقط", "x");
    const on = !S.settings.run_background;
    try { await api("/api/bg/autostart", { on }); S.settings.run_background = on; toast(on ? "سيعمل بصمة في الخلفية عند بدء ويندوز" : "لن يعمل بصمة عند بدء ويندوز"); }
    catch (er) { toast(er.message, "x"); }
    renderSettings();
  } else if (t.id === "repTest") {
    try { const r = await api("/api/weekly/test", {}); toast(r.tray ? "أُرسل التقرير كإشعار ويندوز" : "أُنشئ التقرير، لكن أيقونة الإشعارات غير متاحة"); }
    catch (er) { toast(er.message, "x"); }
  }
});
$("#setBody").addEventListener("change", (e) => {
  if (e.target.id === "repDay") saveSettings({ report_day: +e.target.value });
  if (e.target.id === "repHour") saveSettings({ report_hour: +e.target.value });
});
