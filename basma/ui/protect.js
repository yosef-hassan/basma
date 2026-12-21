"use strict";
/* شاشات الحماية: الخصوصية، الأمان، التنظيف المجدول */

/* ================================================================ الخصوصية */
const PR = { data: null, sel: null, timer: null };
async function loadPrivacy() {
  try { PR.data = await api("/api/privacy"); } catch { return; }
  const r = PR.data.result;
  if (r && !PR.sel) PR.sel = new Set(r.traces.filter((t) => t.default && !t.locked).map((t) => t.key));
  renderPrivacy(); updateProtectBadges();
  clearTimeout(PR.timer);
  if (PR.data.status.phase !== "done" && S.screen === "privacy") PR.timer = setTimeout(loadPrivacy, 1000);
}
function renderPrivacy() {
  const r = PR.data?.result;
  if (!r || PR.data.status.phase !== "done") { $("#prBody").innerHTML = loadingBox("جارٍ فحص آثار النشاط..."); $("#prClean").disabled = true; return; }
  [...PR.sel].forEach((k) => { const t = r.traces.find((x) => x.key === k); if (!t || t.locked) PR.sel.delete(k); });
  $("#prClean").disabled = !PR.sel.size;
  $("#prCleanLbl").textContent = PR.sel.size ? `مسح المحدد (${PR.sel.size})` : "مسح المحدد";
  const meta = (t) => t.locked ? `أغلق ${esc(t.browser)} أولاً` : t.count == null ? "" : t.count ? `${num(t.count)} عنصر${t.size ? " · " + fmtSize(t.size) : ""}` : "لا يوجد شيء لمسحه";
  const sys = r.traces.filter((t) => !t.browser), br = r.traces.filter((t) => t.browser);
  const card = (t) => `<div class="glass pcard ${PR.sel.has(t.key) ? "on" : ""} ${t.locked ? "locked" : ""}" data-pr="${t.key}">
      <span class="cb">${PR.sel.has(t.key) ? icon("check", "sm") : ""}</span>${tile(t.icon, t.warn ? "#ffb547" : "#22d3ee", "")}
      <div class="grow"><b>${esc(t.name)}</b><span class="small">${esc(t.desc)}</span><span class="meta">${meta(t)}</span></div></div>`;
  const on = r.settings.filter((s) => s.on).length;
  $("#prBody").innerHTML = `
    <div class="sech">${icon("history", "sm")} آثار النشاط <span class="small">يُحذف المحدد نهائياً ولا يمكن استعادته</span></div>
    <div class="pgrid">${sys.map(card).join("")}</div>
    ${br.length ? `<div class="sech">${icon("globe", "sm")} المتصفحات <span class="small">لا تُحدَّد تلقائياً، ولا تُمس الإشارات المرجعية أو كلمات المرور</span></div>
      <div class="pgrid">${br.map(card).join("")}</div>` : ""}
    <div class="sech">${icon("shield", "sm")} إعدادات الخصوصية في ويندوز <span class="small">${on} من ${r.settings.length} مفعّلة · يمكن التراجع عن أي إعداد بإيقافه</span></div>
    <div class="glass setlist">${r.settings.map((s) => `<div class="setrow"><div class="grow"><b>${esc(s.name)}</b><span class="small">${esc(s.desc)}</span></div>
      ${s.locked ? `<span class="tag warn">${icon("lock", "sm")} المسؤول</span>` : ""}
      <span class="small" style="min-width:52px">${s.on ? "محمي" : "غير محمي"}</span>
      <span class="switch ${s.on ? "on" : ""} ${s.locked ? "dis" : ""}" data-prset="${s.id}"></span></div>`).join("")}</div>`;
}
$("#prBody").addEventListener("click", async (e) => {
  const c = e.target.closest("[data-pr]");
  if (c) {
    const t = PR.data.result.traces.find((x) => x.key === c.dataset.pr);
    if (t.locked) return toast(`أغلق ${t.browser} أولاً ثم أعد الفحص`, "x");
    PR.sel.has(t.key) ? PR.sel.delete(t.key) : PR.sel.add(t.key); return renderPrivacy();
  }
  const sw = e.target.closest("[data-prset]"); if (!sw) return;
  const s = PR.data.result.settings.find((x) => x.id === sw.dataset.prset);
  if (s.locked) return elevate();
  try {
    await api("/api/privacy/set", { id: s.id, on: !s.on });
    s.on = !s.on; renderPrivacy(); updateProtectBadges();
    toast(s.on ? "تم تفعيل الحماية" : "أُعيد الإعداد إلى قيمة ويندوز الافتراضية");
  } catch (err) { toast(err.message, "x"); }
});
$("#prClean").addEventListener("click", async () => {
  const keys = [...PR.sel], r = PR.data.result;
  const names = keys.map((k) => r.traces.find((t) => t.key === k)?.name).filter(Boolean);
  const warn = keys.some((k) => k.startsWith("cook_"));
  if (!(await confirmBox("مسح آثار النشاط؟", `<p>سيُمسح نهائياً:</p><ul class="small" style="margin:8px 18px 0;line-height:1.9">${names.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
      ${warn ? `<p class="small" style="color:var(--amber);margin-top:10px">سيتم تسجيل خروجك من المواقع في المتصفحات المحددة.</p>` : ""}`, "مسح", true))) return;
  $("#prBody").innerHTML = loadingBox("جارٍ المسح...");
  try {
    const res = await api("/api/privacy/clean", { keys });
    const bad = res.report.filter((x) => !x.ok).length;
    toast(bad ? `تم المسح، وتعذّر ${bad} عنصر` : "تم مسح آثار النشاط" + (res.freed ? " · " + fmtSize(res.freed) : ""), bad ? "x" : "check");
  } catch (err) { toast(err.message, "x"); }
  PR.sel = null; PR.data.status.phase = "scanning"; loadPrivacy();
});
$("#prRe").addEventListener("click", async () => { await api("/api/privacy/scan", {}); PR.sel = null; PR.data.status.phase = "scanning"; renderPrivacy(); loadPrivacy(); });
SCREEN_HOOKS.privacy = loadPrivacy;

/* ================================================================ الأمان */
const SC = { data: null, timer: null };
async function loadSecurity() {
  try { SC.data = await api("/api/security"); } catch { return; }
  renderSecurity(); updateProtectBadges();
  clearTimeout(SC.timer);
  const busy = SC.data.status.phase !== "done" || SC.data.task.phase === "running";
  if (busy) SC.timer = setTimeout(loadSecurity, S.screen === "security" ? 1500 : 6000);
}
const SEC_TITLE = { good: ["جهازك محمي", "shield"], warn: ["الحماية جيدة مع بعض الملاحظات", "shield"], bad: ["جهازك يحتاج إلى انتباه", "alert"] };
function renderSecurity() {
  const d = SC.data, r = d?.result;
  if (!r || d.status.phase !== "done") { $("#secBody").innerHTML = loadingBox("جارٍ فحص حالة الحماية، ويستغرق ذلك بضع ثوانٍ..."); return; }
  const lvl = r.bad ? "bad" : r.warn ? "warn" : "good";
  const t = d.task, running = t.phase === "running";
  const el = running ? Math.round((Date.now() / 1000 - t.started)) : 0;
  const scans = [["quick", "zap", "فحص سريع", "يفحص الأماكن التي تختبئ فيها البرامج الضارة عادةً. دقائق قليلة"],
    ["full", "search", "فحص كامل", "يفحص جميع الملفات على جميع الأقراص. قد يستغرق ساعة أو أكثر"],
    ["custom", "folder", "فحص مجلد", "اختر مجلداً أو قرصاً لفحصه، مثل مجلد التنزيلات أو ذاكرة USB"],
    ["update", "update", "تحديث التعريفات", r.sig.date ? `الإصدار ${r.sig.version || ""} · ${r.sig.date}` : "تنزيل أحدث تعريفات الفيروسات"]];
  $("#secBody").innerHTML = `
    <div class="glass sechero ${lvl}"><div class="big">${icon(SEC_TITLE[lvl][1])}</div><div class="grow">
      <h2>${SEC_TITLE[lvl][0]}</h2><span class="small">${r.bad ? `${r.bad} ${r.bad === 1 ? "مشكلة مهمة" : "مشكلات مهمة"}` : ""}${r.bad && r.warn ? " · " : ""}${r.warn ? `${r.warn} ${r.warn === 1 ? "تنبيه" : "تنبيهات"}` : ""}${!r.bad && !r.warn ? "جميع وسائل الحماية الأساسية تعمل" : ""}</span></div>
      <button class="btn ghost sm" data-secfix="open:security">${icon("open", "sm")} أمان ويندوز</button></div>
    ${running ? `<div class="glass taskbox"><div class="spin"></div><div class="grow"><b>${esc(t.name)} قيد التشغيل</b>
        <span class="small">${t.path ? esc(t.path) + " · " : ""}منذ ${el < 60 ? el + " ثانية" : Math.floor(el / 60) + " دقيقة"}. يمكنك متابعة استخدام بصمة</span></div>
        ${t.kind !== "update" ? `<button class="btn ghost sm" id="secCancel">إيقاف الفحص</button>` : ""}</div>`
      : t.phase === "done" ? `<div class="glass taskbox ${t.ok ? (t.found ? "warn" : "ok") : "warn"}"><span class="t" style="--h:${t.ok && !t.found ? "#34e3a1" : "#ffb547"}">${icon(t.ok && !t.found ? "check" : "alert")}</span>
        <div class="grow"><b>${esc(t.name)}</b><span class="small">${esc(t.msg)}</span></div></div>` : ""}
    <div class="scanbtns">${scans.map(([k, ic, n, ds]) => `<button class="glass scanbtn" data-secrun="${k}" ${running || !r.has_defender ? "disabled" : ""}>
      <div class="row" style="gap:10px">${tile(ic === "zap" ? "sparkles" : ic, "#a78bfa", "")}<b>${n}</b></div><span class="small">${ds}</span></button>`).join("")}</div>
    <div class="sech">${icon("shield", "sm")} وسائل الحماية</div>
    <div class="glass" style="margin-bottom:18px">${r.checks.map((c) => `<div class="chk2"><span class="st ${c.state}"></span>
      <div class="grow"><b>${esc(c.title)}</b><span class="small">${esc(c.detail)}</span></div>
      ${c.fix ? (c.admin && !r.admin ? `<button class="btn ghost sm" data-elevate>${icon("lock", "sm")} ${esc(c.fix_label)} (المسؤول)</button>`
        : `<div class="row" style="gap:6px">${c.fix2 ? `<button class="btn ghost sm" data-secfix="${c.fix2}">${esc(c.fix2_label)}</button>` : ""}
           ${SC.removing && c.fix === "remove_threats" ? `<span class="small"><span class="spin xs"></span> جارٍ العزل...</span>`
             : `<button class="btn ${c.state === "bad" ? "" : "ghost"} sm" data-secfix="${c.fix}">${esc(c.fix_label)}</button>`}</div>`) : ""}</div>`).join("")}</div>
    <div class="sech">${icon("bug", "sm")} سجل التهديدات <span class="small">آخر ما اكتشفه Microsoft Defender</span></div>
    <div class="glass">${r.threats.length ? r.threats.map((x) => `<div class="thr"><div class="minw"><b class="ell" style="display:block">${esc(x.name)}</b><span class="small">${esc(x.time)}</span></div>
        <span class="small ell ltr" title="${esc(x.res)}">${esc(x.res)}</span>
        <span class="tag ${x.sev_id >= 4 ? "bad" : x.sev_id >= 2 ? "warn" : ""}">${esc(x.sev)}</span>
        <span class="tag ${x.done ? "good" : x.open ? "bad" : "warn"}">${esc(x.status)}</span></div>`).join("")
      : `<div class="empty" style="padding:30px"><div class="big">🛡️</div>لم يُكتشف أي تهديد</div>`}</div>`;
}
$("#secBody").addEventListener("click", async (e) => {
  if (e.target.closest("#secCancel")) { await api("/api/security/cancel", {}).catch(() => {}); return loadSecurity(); }
  const run = e.target.closest("[data-secrun]");
  if (run) {
    const kind = run.dataset.secrun;
    const go = async (path) => { try { await api("/api/security/run", { kind, path }); loadSecurity(); } catch (err) { toast(err.message, "x"); } };
    if (kind === "custom") return addFolder((p) => go(p));
    if (kind === "full" && !(await confirmBox("بدء فحص كامل؟", "<p>يفحص جميع الملفات على جميع الأقراص، وقد يستغرق ساعة أو أكثر ويبطئ الجهاز قليلاً أثناء ذلك.</p>", "بدء الفحص"))) return;
    return go();
  }
  const f = e.target.closest("[data-secfix]"); if (!f) return;
  if (f.dataset.secfix === "remove_threats") return removeThreats();
  try {
    const res = await api("/api/security/fix", { key: f.dataset.secfix });
    if (res.result === "fixed") { toast("تم تطبيق الإصلاح"); loadSecurity(); }
  } catch (err) { toast(err.message, "x"); }
});
async function removeThreats() {
  const c = SC.data.result.checks.find((x) => x.key === "threats"); if (!c) return;
  const files = c.files || [];
  const ok = await confirmBox("عزل التهديدات",
    `<p>سيعالج Microsoft Defender جميع التهديدات النشطة، فيعزل الملفات المصابة في الحجر الصحي أو يحذفها حسب نوع التهديد:</p>
     <div class="glass" style="max-height:180px;overflow:auto;padding:8px 12px;margin:8px 0">${files.map((x) => `<div class="small ltr ell" style="text-align:left" title="${esc(x)}">${esc(x)}</div>`).join("") || `<div class="small">—</div>`}</div>
     <p class="small">ستتوقف هذه الملفات عن العمل. يمكن استعادة الملفات المعزولة من «سجل الحماية» في أمان ويندوز إذا كانت آمنة. يتطلب ذلك صلاحيات المسؤول.</p>`,
    "عزل التهديدات", true);
  if (!ok) return;
  SC.removing = true; renderSecurity();
  try {
    const r = await api("/api/security/remove", {});
    toast(r.after ? `تمت معالجة ${num(r.before - r.after)} من ${num(r.before)} تهديد، ويتبقى ${num(r.after)}` : "تم عزل جميع التهديدات", r.after ? "alert" : "check");
  } catch (err) { toast(err.message, "x"); }
  SC.removing = false;
  loadSecurity();
}
$("#secRe").addEventListener("click", async () => { await api("/api/security/scan", {}); SC.data.status.phase = "scanning"; renderSecurity(); loadSecurity(); });
SCREEN_HOOKS.security = loadSecurity;

/* ================================================================ التنظيف المجدول */
const SH = { data: null, cfg: null, dirty: false };
const DAY_NAMES = ["الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"];
const FREQ = { daily: "يومياً", weekly: "أسبوعياً", monthly: "كل 4 أسابيع" };
async function loadSchedule() {
  try { SH.data = await api("/api/schedule"); } catch { return; }
  if (!SH.dirty) SH.cfg = JSON.parse(JSON.stringify(SH.data.config));
  renderSchedule(); updateProtectBadges();
}
function renderSchedule() {
  const d = SH.data, c = SH.cfg; if (!d) { $("#schBody").innerHTML = loadingBox("جارٍ التحميل..."); return; }
  const tk = d.task || {};
  const status = c.enabled && tk.exists ? `مفعّل · التشغيل القادم ${esc(tk.next || "—")}` : "متوقف";
  const opt = (list, kind) => list.map((x) => `<label class="optrow"><input type="checkbox" data-schopt="${kind}" value="${x.key}" ${c[kind].includes(x.key) ? "checked" : ""}>
      <div class="grow"><b>${esc(x.name)}</b><span class="small">${esc(x.desc)}</span></div></label>`).join("");
  $("#schBody").innerHTML = `
    <div class="glass sechero ${c.enabled && tk.exists ? "good" : "warn"}" style="margin-bottom:16px"><div class="big">${icon("calendar")}</div>
      <div class="grow"><h2>التنظيف التلقائي ${c.enabled && tk.exists ? "مفعّل" : "متوقف"}</h2><span class="small">${status}${tk.last ? ` · آخر تشغيل ${esc(tk.last)}` : ""}</span></div>
      <span class="switch ${c.enabled ? "on" : ""}" data-schon></span></div>
    <div class="schgrid">
      <div class="glass schcard"><h3>الموعد</h3>
        <div class="seg">${Object.entries(FREQ).map(([k, l]) => `<button class="${c.freq === k ? "on" : ""}" data-schfreq="${k}">${l}</button>`).join("")}</div>
        ${c.freq !== "daily" ? `<div class="daypick">${DAY_NAMES.map((n, i) => `<button class="${c.day === i ? "on" : ""}" data-schday="${i}">${n}</button>`).join("")}</div>` : ""}
        <label class="optrow" style="cursor:default"><span>الساعة</span><input type="time" class="timein" id="schTime" value="${esc(c.time)}"></label>
        <span class="small">إذا كان الجهاز مطفأً في الموعد، يعمل التنظيف عند تشغيله التالي.</span></div>
      <div class="glass schcard"><h3>ما يتم تنظيفه</h3>${opt(d.temp_cats, "temp")}${d.privacy_cats.length ? `<div class="small" style="margin-top:4px">آثار النشاط</div>${opt(d.privacy_cats, "privacy")}` : ""}
        <span class="small">لا يشمل التنظيف المجدول سلة المحذوفات أو ملفات النظام، ولا يحذف الملفات المؤقتة الأحدث من ساعتين.</span></div>
    </div>
    <div class="row" style="margin:14px 0 20px;gap:10px"><button class="btn" id="schSave" ${SH.dirty ? "" : "disabled"}>${icon("check", "sm")} حفظ الإعدادات</button>
      ${SH.dirty ? `<span class="small" style="color:var(--amber)">توجد تغييرات غير محفوظة</span>` : ""}</div>
    <div class="sech">${icon("history", "sm")} آخر عمليات التنظيف</div>
    <div class="glass schcard runlist">${d.runs.length ? d.runs.map((r) => `<div class="rr"><span>${new Date(r.ts * 1000).toLocaleString("en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" })} · ${r.source === "manual" ? "يدوي" : "مجدول"}</span><b>${fmtSize(r.freed)}</b></div>`).join("")
      : `<span class="small">لم يُشغَّل أي تنظيف بعد</span>`}</div>`;
}
function schChange(patch) { Object.assign(SH.cfg, patch); SH.dirty = true; renderSchedule(); }
$("#schBody").addEventListener("click", (e) => {
  if (e.target.closest("[data-schon]")) return schChange({ enabled: !SH.cfg.enabled });
  const f = e.target.closest("[data-schfreq]"); if (f) return schChange({ freq: f.dataset.schfreq });
  const dd = e.target.closest("[data-schday]"); if (dd) return schChange({ day: +dd.dataset.schday });
  if (e.target.closest("#schSave")) return schSave();
});
$("#schBody").addEventListener("change", (e) => {
  if (e.target.id === "schTime") return schChange({ time: e.target.value });
  const o = e.target.closest("[data-schopt]"); if (!o) return;
  const k = o.dataset.schopt, set = new Set(SH.cfg[k]);
  o.checked ? set.add(o.value) : set.delete(o.value); schChange({ [k]: [...set] });
});
async function schSave() {
  try {
    SH.data = await api("/api/schedule/save", { config: SH.cfg });
    SH.dirty = false; SH.cfg = JSON.parse(JSON.stringify(SH.data.config)); renderSchedule(); updateProtectBadges();
    toast(SH.cfg.enabled ? "تم حفظ الموعد وتفعيل التنظيف التلقائي" : "تم إيقاف التنظيف التلقائي");
  } catch (err) { toast(err.message, "x"); }
}
$("#schRun").addEventListener("click", async () => {
  if (SH.dirty) await schSave();
  if (!(await confirmBox("تشغيل التنظيف الآن؟", "<p>سيُنظَّف ما حددته في إعدادات التنظيف المجدول. يُحذف المحدد نهائياً.</p>", "تنظيف"))) return;
  $("#schBody").innerHTML = loadingBox("جارٍ التنظيف...");
  try { const r = await api("/api/schedule/run", {}); toast("اكتمل التنظيف · " + fmtSize(r.run.freed)); } catch (err) { toast(err.message, "x"); }
  loadSchedule();
});
SCREEN_HOOKS.schedule = () => { if (!SH.data) renderSchedule(); loadSchedule(); };

/* ================================================================ الشارات */
function updateProtectBadges() {
  const r = SC.data?.result;
  if (r) { const n = r.bad; $("#cntSec").hidden = !n; $("#cntSec").textContent = n; }
  $("#secDot").hidden = SC.data?.task?.phase !== "running";
  const p = PR.data?.result;
  if (p) { const n = p.settings.filter((s) => !s.on && !s.locked).length; $("#cntPriv").hidden = !n; $("#cntPriv").textContent = n; }
  if (SH.data) { const on = SH.data.config.enabled && SH.data.task?.exists; $("#cntSched").hidden = !on; $("#cntSched").textContent = "✓"; }
}
setTimeout(loadSecurity, 2500);
setTimeout(loadPrivacy, 3000);
setTimeout(loadSchedule, 3500);
setInterval(() => {
  if (SC.data && SC.data.status.phase !== "done" && S.screen !== "security") loadSecurity();
  if (PR.data && PR.data.status.phase !== "done" && S.screen !== "privacy") loadPrivacy();
}, 6000);
