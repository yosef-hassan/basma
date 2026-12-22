"use strict";
/* فحص الإنترنت، الكاميرا والميكروفون، خزنة الملفات */

/* ================================================================ فحص الإنترنت */
const NT = { data: null, timer: null };
const NT_STEP = { adapter: "التعرف على اتصال الجهاز", router: "فحص الاتصال بالراوتر", isp: "فحص مزود الخدمة", net: "فحص الوصول إلى الإنترنت", down: "قياس سرعة التنزيل", up: "قياس سرعة الرفع" };
const NT_NODE = [["pc", "screen", "جهازك"], ["router", "net", "الراوتر"], ["isp", "board", "مزود الخدمة"], ["net", "globe", "الإنترنت"]];
const NT_ST = { good: ["#34e3a1", "good", "سليم"], warn: ["#ffb547", "warn", "ضعيف"], bad: ["#ff5d73", "bad", "المشكلة هنا"], off: ["#8a8fb0", "", "غير متصل"] };
async function loadNet() {
  clearTimeout(NT.timer);
  try { NT.data = await api("/api/net"); } catch { return; }
  renderNet();
  $("#netDot").hidden = NT.data.phase !== "running";
  if (NT.data.phase === "running") NT.timer = setTimeout(loadNet, 400);
}
const ntKpi = (l, v, u, cls = "") => `<div class="glass kpi4"><div class="l">${l}</div><b class="${cls}">${v ?? "—"}${v != null ? ` <span class="small"><bdi>${u}</bdi></span>` : ""}</b></div>`;
function renderNet() {
  const d = NT.data; if (!d) return;
  const run = d.phase === "running", r = d.result;
  $("#netGo").hidden = $("#netQuick").hidden = run;
  let html = "";
  if (run) {
    const sp = d.step === "down" || d.step === "up";
    html = `<div class="glass shrun"><b>${NT_STEP[d.step] || "جارٍ الفحص"}...</b>
      ${sp ? `<div class="ntlive"><b>${d.live != null ? num(d.live) : "—"}</b> <span class="small"><bdi>Mbps</bdi></span></div>` : ""}
      <div class="shbar"><i style="width:${d.pct}%"></i></div><button class="btn ghost sm" id="netStop">إيقاف</button></div>`;
  } else if (!r) {
    html = `<div class="glass empty"><span class="t big" style="--h:#22d3ee">${icon("globe")}</span><h3>اعرف أين تكمن المشكلة في اتصالك</h3>
      <p class="small" style="margin-top:8px">يفحص بصمة جهازك والراوتر ومزود الخدمة والإنترنت بالترتيب، ثم يقترح الحل.</p></div>`;
  } else {
    const g = r.diag;
    html = `<div class="glass sechero ${g.sev}"><div class="big">${icon(g.sev === "good" ? "check" : "alert")}</div>
        <div class="grow"><h2>${esc(g.title)}</h2><span class="small">آخر فحص ${agoT(r.ts)}${r.adapter?.desc ? ` · ${r.wifi ? "Wi-Fi" : "اتصال"} عبر <bdi>${esc(r.adapter.desc)}</bdi>` : ""}</span></div></div>
      <div class="glass ntpath">${NT_NODE.map(([k, ic, l], i) => {
        const [c, t, s] = NT_ST[g.nodes[k]] || NT_ST.good;
        const unk = g.nodes[k] === "good" && ((k === "router" && (!r.gw || r.gw.ms == null)) || (k === "isp" && !r.isp));
        return `${i ? `<i class="ln" style="background:${c}"></i>` : ""}<div class="nd"><span class="t md" style="--h:${c}">${icon(ic)}</span><b>${l}</b><span class="tag ${unk ? "" : t}">${unk ? "لا يرد على الفحص" : s}</span></div>`;
      }).join("")}</div>
      ${g.tips.length ? `<div class="glass" style="margin-bottom:16px"><div class="setrow"><div class="grow"><b>ما يمكنك فعله</b>${g.tips.map((t) => `<div class="small" style="margin-top:5px">• ${esc(t)}</div>`).join("")}</div></div></div>` : ""}
      <div class="kpis4">${ntKpi("التنزيل", r.down, "Mbps")}${ntKpi("الرفع", r.up, "Mbps")}${ntKpi("زمن الاستجابة", r.net?.ms, "ms")}${ntKpi("فقدان الحزم", r.net && r.net.ms != null ? r.net.loss : null, "%", r.net?.loss >= 3 ? "ntbad" : "")}</div>
      <div class="glass" style="margin-bottom:16px">
        ${r.gw?.ms != null ? `<div class="setrow"><div class="grow"><b>الاستجابة من الراوتر</b></div><span class="small"><bdi>${r.gw.ms} ms</bdi> · فقدان ${r.gw.loss}%</span></div>` : ""}
        ${r.signal != null ? `<div class="setrow"><div class="grow"><b>إشارة Wi-Fi</b></div><span class="small">${r.signal}%</span></div>` : ""}
        <div class="setrow"><div class="grow"><b>خادم DNS</b><span class="small">يحوّل أسماء المواقع إلى عناوين</span></div><span class="small">${r.dns.ok ? `يعمل · <bdi>${r.dns.ms} ms</bdi>` : "لا يستجيب"}</span></div>
        ${r.load_ms != null ? `<div class="setrow"><div class="grow"><b>الاستجابة أثناء التنزيل</b><span class="small">كلما اقتربت من الاستجابة العادية، كان اللعب والمكالمات أفضل أثناء التنزيل</span></div><span class="small"><bdi>${r.load_ms} ms</bdi></span></div>` : ""}
        ${r.speed_failed ? `<div class="setrow"><div class="grow small">تعذّر قياس السرعة هذه المرة. أعد الفحص بعد قليل.</div></div>` : r.used ? `<div class="setrow"><div class="grow"><b>البيانات المستهلكة في الفحص</b></div><span class="small">${fmtSize(r.used)}</span></div>` : ""}
      </div>`;
  }
  if (!run) {
    html += `<div class="secttl"><h3>إصلاحات سريعة</h3></div><div class="glass">
      <div class="setrow"><div class="grow"><b>مسح ذاكرة DNS</b><span class="small">يفيد عندما لا تفتح بعض المواقع بينما يعمل غيرها</span></div><button class="btn ghost sm" data-ntfix="dns">مسح</button></div>
      <div class="setrow"><div class="grow"><b>إعادة تشغيل محوّل الشبكة</b><span class="small">ينقطع الاتصال بضع ثوانٍ، ويتطلب صلاحيات المسؤول</span></div><button class="btn ghost sm" data-ntfix="adapter">إعادة التشغيل</button></div>
      <div class="setrow"><div class="grow"><b>إعدادات الشبكة في ويندوز</b></div><button class="btn ghost sm" data-ntfix="settings">فتح</button></div></div>
      ${d.log.length ? `<div class="secttl" style="margin-top:18px"><h3>الفحوصات السابقة</h3></div><div class="glass tbl">${d.log.map((x) => `<div class="setrow" style="padding:11px 18px"><span class="small" style="min-width:110px">${agoT(x.ts)}</span><div class="grow">${esc(x.diag.title)}</div>
        <span class="small">${x.down != null ? `<bdi>${num(x.down)}</bdi> تنزيل · <bdi>${num(x.up)}</bdi> رفع` : "بدون قياس السرعة"}</span></div>`).join("")}</div>` : ""}
      <p class="small" style="margin-top:12px">يستخدم قياس السرعة خوادم Cloudflare، التي يظهر لها عنوان اتصالك كأي موقع تزوره. يستهلك الفحص الكامل حتى 200 م.ب تقريباً، ولا يعمل إلا عندما تطلبه.</p>`;
  }
  $("#netBody").innerHTML = html;
}
const ntStart = (speed) => api("/api/net/start", { speed }).then(loadNet).catch((e) => toast(e.message, "x"));
$("#netGo").addEventListener("click", () => ntStart(true));
$("#netQuick").addEventListener("click", () => ntStart(false));
$("#netBody").addEventListener("click", async (e) => {
  if (e.target.closest("#netStop")) return api("/api/net/cancel", {});
  const f = e.target.closest("[data-ntfix]"); if (!f) return;
  const k = f.dataset.ntfix;
  if (k === "adapter" && !(await confirmBox("إعادة تشغيل محوّل الشبكة؟", "<p>سينقطع الاتصال بضع ثوانٍ، وقد تتوقف التنزيلات والمكالمات الجارية.</p>", "إعادة التشغيل"))) return;
  f.disabled = true;
  try { await api("/api/net/fix", { kind: k }); if (k !== "settings") toast(k === "dns" ? "مُسحت ذاكرة DNS. جرّب فتح الموقع الآن" : "أُعيد تشغيل محوّل الشبكة"); } catch (er) { toast(er.message, "x"); }
  f.disabled = false;
});
SCREEN_HOOKS.net = loadNet;

/* ================================================================ الكاميرا والميكروفون */
const CM = { data: null, timer: null, busy: null, checks: {} };
const CM_K = { cam: "الكاميرا", mic: "الميكروفون" };
async function loadCam() {
  clearTimeout(CM.timer);
  try { CM.data = await api("/api/cam"); renderCam(); } catch { return; }
  if (S.screen === "camera") CM.timer = setTimeout(loadCam, CM.data.icons_busy ? 800 : 4000);
}
const cmDur = (a, b) => { const s = Math.round(b - a); return s < 60 ? `${Math.max(1, s)} ثانية` : s < 3600 ? `${Math.round(s / 60)} دقيقة` : `${(s / 3600).toFixed(1)} ساعة`; };
const cmKinds = (k) => k.length === 2 ? "الكاميرا والميكروفون" : CM_K[k[0]];
function renderCam() {
  const d = CM.data; if (!d) return ($("#camBody").innerHTML = loadingBox("جارٍ التحميل..."));
  const live = d.apps.filter((a) => a.active.length), used = d.apps.filter((a) => a.last && !a.active.length), never = d.apps.filter((a) => !a.last);
  const row = (a) => {
    const ks = Object.keys(a.kinds).filter((k) => a.kinds[k].start), c = CM.checks[a.path];
    const off = Object.keys(a.kinds).filter((k) => !a.kinds[k].allow);
    const lk = ks.sort((x, y) => a.kinds[y].start - a.kinds[x].start)[0], l = lk && a.kinds[lk];
    return `<div class="arow extrow">${appIcon(a)}<div class="grow minw"><b class="ell" title="${esc(a.path || "")}">${esc(a.name)}</b>
      <span class="small ell">${a.active.length ? `يستخدم ${cmKinds(a.active)} الآن` : l ? `${cmKinds(ks)} · ${agoT(l.start)}${l.stop ? ` · لمدة ${cmDur(l.start, l.stop)}` : ""}` : "لم يُستخدم بعد"}${a.missing ? " · حُذف البرنامج" : ""}${c ? ` · ${esc(c.detail)}` : ""}</span></div>
      ${off.length ? `<span class="tag">ممنوع: ${cmKinds(off)}</span>` : ""}${a.new ? `<span class="tag warn">جديد</span>` : ""}
      ${c ? `<span class="tag ${(DG_STATE[c.state] || [""])[0]}">${(DG_STATE[c.state] || ["", ""])[1]}</span>` : ""}
      ${a.path && !a.missing ? `<button class="btn ghost sm" data-cmchk="${esc(a.path)}" ${CM.busy === a.path ? "disabled" : ""}>${CM.busy === a.path ? `<span class="spin xs"></span> جارٍ الفحص` : "فحص الملف"}</button>` : ""}
      <button class="btn ghost sm" data-cmset="${ks.includes("cam") || !ks.length && a.kinds.cam ? "cam" : "mic"}">إدارة الإذن</button></div>`;
  };
  $("#camBody").innerHTML = `
    ${live.length ? `<div class="note bad">${icon("alert")}<div class="grow"><b>${live.map((a) => `${esc(a.name)} يستخدم ${cmKinds(a.active)} الآن`).join("، ")}</b></div></div>`
      : `<div class="note good">${icon("check")}<div class="grow">لا يستخدم أي برنامج الكاميرا أو الميكروفون الآن.</div></div>`}
    <div class="glass" style="margin-bottom:16px"><div class="setrow">${tile("bell", d.on ? "#34e3a1" : "#8a8fb0")}<div class="grow"><b>إشعار عند أول استخدام من برنامج جديد</b><span class="small">يعمل ما دام بصمة قيد التشغيل${d.bg ? "، ولو كانت نافذته مغلقة" : ". لتشغيله دائماً، فعّل العمل في الخلفية من الإعدادات"}</span></div><span class="switch ${d.on ? "on" : ""}" id="cmOn"></span></div>
      ${["cam", "mic"].map((k) => `<div class="setrow"><div class="grow"><b>إذن ${CM_K[k]}</b><span class="small">تطبيقات المتجر: ${d.perm[k].apps ? "مسموح" : "ممنوع"} · برامج سطح المكتب: ${d.perm[k].desktop ? "مسموح" : "ممنوع"}</span></div><button class="btn ghost sm" data-cmset="${k}">إعدادات ويندوز</button></div>`).join("")}</div>
    ${live.length + used.length ? `<div class="secttl"><h3>البرامج التي استخدمتهما</h3></div><div class="glass alist">${[...live, ...used].map(row).join("")}</div>` : `<div class="glass empty">لا يوجد استخدام مسجّل على هذا الجهاز</div>`}
    ${never.length ? `<div class="secttl" style="margin-top:18px"><h3>لديها إذن ولم تستخدمه</h3></div><div class="glass alist">${never.map(row).join("")}</div>` : ""}
    ${d.log.length ? `<div class="secttl" style="margin-top:18px"><h3>سجل الاستخدام</h3></div><div class="glass">${d.log.slice(0, 15).map((x) => `<div class="setrow" style="padding:10px 18px"><span class="small" style="min-width:110px">${agoT(x.start)}</span><div class="grow">${esc(x.name)}</div><span class="small">${CM_K[x.kind]}${x.stop ? ` · ${cmDur(x.start, x.stop)}` : ""}</span></div>`).join("")}</div>` : ""}
    <p class="small" style="margin-top:12px">تأتي هذه المعلومات من سجل الأذونات في ويندوز. يمكن منع كل تطبيق من المتجر على حدة، أما برامج سطح المكتب فيمنعها ويندوز كلها معاً. قد لا يظهر برنامج يصل إلى الجهاز مباشرة دون المرور بويندوز.</p>`;
}
$("#camBody").addEventListener("click", async (e) => {
  const s = e.target.closest("[data-cmset]"), c = e.target.closest("[data-cmchk]");
  try {
    if (s) return await api("/api/cam/settings", { kind: s.dataset.cmset });
    if (e.target.closest("#cmOn")) { CM.data = await api("/api/cam/set", { on: !CM.data.on }); S.settings.cam_watch = CM.data.on; return renderCam(); }
    if (c && !CM.busy) { CM.busy = c.dataset.cmchk; renderCam(); try { CM.checks[CM.busy] = await api("/api/cam/check", { path: CM.busy }); } finally { CM.busy = null; renderCam(); } }
  } catch (er) { toast(er.message, "x"); }
});
SCREEN_HOOKS.camera = loadCam;

/* ================================================================ خزنة الملفات */
const VT = { t: null, st: null, v: null, at: "", q: "", sel: new Set(), timer: null, mode: "pw", seen: null };
const vt = (p, b = {}) => api("/api/vault/" + p, { ...b, t: VT.t }).catch((e) => { if (e.message === "الخزنة مقفلة") vtGone(); throw e; });
function vtGone() { if (VT.t) { VT.t = VT.v = null; VT.sel.clear(); VT.at = VT.q = ""; loadVault(); } }
const vtTry = (p) => p.catch((e) => toast(e.message, "x"));
async function loadVault() {
  clearTimeout(VT.timer);
  try {
    if (VT.t) VT.v = await vt("view", { at: VT.at, q: VT.q, poll: true });
    else VT.st = await api("/api/vault");
  } catch { if (VT.t) VT.timer = setTimeout(loadVault, 2000); return; }
  $("#vaultDot").hidden = !VT.t;
  renderVault();
  const run = VT.v?.job?.phase === "run";
  if (VT.t) VT.timer = setTimeout(loadVault, run ? 400 : S.screen === "vault" ? 2500 : 6000);
  else if (S.screen === "vault" && (VT.st.wait || VT.st.linger)) VT.timer = setTimeout(loadVault, 1000);
}
let vtLast = "";
function vtSet(html) {
  // ما منعيد الرسم إذا ما تغيّر إشي، لحتى ما ينمسح اللي عم ينكتب
  if (html === vtLast && $("#vtBody").childElementCount) return false;
  vtLast = html; $("#vtBody").innerHTML = html; return true;
}
const vtPwField = (id, ph, ac = "off") => `<div class="vtpw"><input class="input" type="password" id="${id}" placeholder="${ph}" autocomplete="${ac}" spellcheck="false"><button type="button" class="btn ghost sm ic" data-eye="${id}" title="إظهار أو إخفاء" aria-label="إظهار أو إخفاء">${icon("eye", "sm")}</button></div>`;
function renderVault() {
  const open = !!VT.t && VT.v;
  $("#vtLock").hidden = !open; $("#vtDrop").hidden = !open;
  if (open) return renderVaultOpen();
  const s = VT.st; if (!s) return;
  if (!s.exists) {
    vtSet(`<div class="glass vtbox"><span class="t big" style="--h:#7c5cff">${icon("lock")}</span><h2>أنشئ خزنتك</h2>
      <p class="small">تُشفّر ملفاتك بمعيار AES-256، ولا يمكن فتحها إلا بكلمة المرور أو مفتاح الاسترداد.</p>
      ${vtPwField("vtNew", "كلمة المرور (10 أحرف أو أكثر)", "new-password")}${vtPwField("vtNew2", "أعد كتابة كلمة المرور", "new-password")}
      <div class="small vthint" id="vtHint">الأفضل ثلاث كلمات أو أكثر غير مترابطة.</div>
      <div class="vtloc"><div class="grow minw"><b>مكان الحفظ</b><span class="small ell ltr" id="vtLoc">${esc(VT.parent || s.parent)}\\خزنة بصمة</span></div><button class="btn ghost sm" id="vtLocB">تغيير</button></div>
      <div class="vterr" id="vtErr" role="alert"></div><button class="btn" id="vtCreate">إنشاء الخزنة</button>
      <button class="btn ghost sm" id="vtAttach">لدي خزنة على هذا الجهاز أو على قرص آخر</button></div>`);
    return;
  }
  const why = { idle: "أُقفلت تلقائياً لعدم الاستخدام.", windows: "أُقفلت مع قفل ويندوز.", suspend: "أُقفلت مع دخول الجهاز في وضع السكون." }[s.why] || "";
  const rec = VT.mode === "rec";
  const changed = vtSet(`${s.linger ? `<div class="note warn">${icon("alert")}<div class="grow">${s.linger === 1 ? "ملف من الخزنة ما زال مفتوحاً" : `${num(s.linger)} من ملفات الخزنة ما زالت مفتوحة`} في برنامج آخر. أغلقه ليحفظ بصمة التعديلات ويمحو النسخة المفتوحة.</div></div>` : ""}
    ${s.left && !s.linger ? `<div class="note warn">${icon("alert")}<div class="grow">بقيت نسخ مفتوحة من جلسة سابقة لم تكتمل. افتح الخزنة ليحفظ بصمة تعديلاتها ويمحوها.</div></div>` : ""}
    <div class="glass vtbox"><span class="t big" style="--h:#7c5cff">${icon("lock")}</span><h2>الخزنة مقفلة</h2><p class="small">${why}</p>
    ${s.error ? `<div class="note bad">${icon("alert")}<div class="grow">${esc(s.error)}</div></div>` : rec
      ? `<input class="input ltr" id="vtSecret" placeholder="XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX" autocomplete="off" spellcheck="false" style="width:100%;text-align:center">` : vtPwField("vtSecret", "كلمة المرور", "off")}
    ${s.keyfile && !rec ? `<div class="small">${icon("drive", "sm")} صِل الذاكرة التي تحتوي على ملف المفتاح.</div>` : ""}
    <div class="vterr" id="vtErr" role="alert"></div>
    ${s.error ? "" : `<button class="btn" id="vtOpen">فتح الخزنة</button>
      ${s.hello && !rec ? `<button class="btn ghost" id="vtHello">${icon("finger", "sm")} الفتح عبر Windows Hello</button>` : ""}
      <button class="btn ghost sm" id="vtMode">${rec ? "استخدام كلمة المرور" : "نسيت كلمة المرور؟"}</button>`}
    <div class="row" style="justify-content:center"><button class="btn ghost sm" id="vtAttach">تحديد موقع الخزنة</button>${s.error ? `<button class="btn ghost sm" id="vtForget">إزالتها من بصمة</button>` : ""}</div></div>`);
  if (changed && S.screen === "vault") $("#vtSecret")?.focus();
  if (s.wait) $("#vtErr").textContent = `محاولات كثيرة غير صحيحة. حاول مجدداً بعد ${s.wait} ثانية`;
  else if ($("#vtErr")?.textContent.startsWith("محاولات")) $("#vtErr").textContent = "";
}
const VT_JOB = { add: ["جارٍ التشفير والتحقق...", "تمت إضافة"], extract: ["جارٍ إخراج الملفات...", "تم إخراج"], verify: ["جارٍ فحص سلامة الملفات...", "تم فحص"], backup: ["جارٍ تحديث النسخة الاحتياطية...", "تم نسخ"] };
function renderVaultOpen() {
  const v = VT.v, j = v.job, run = j?.phase === "run", parts = VT.at.split("/").filter(Boolean);
  const live = new Set([...v.files.map((f) => "f:" + f.id), ...v.dirs.map((d) => "d:" + d.name)]);
  VT.sel.forEach((k) => live.has(k) || VT.sel.delete(k));
  const key = j && j.phase === "done" ? j.kind + j.ok + j.count + j.failed_n + (j.error || "") : null;
  const done = j && !run && VT.seen !== key && (j.error || j.failed_n || j.note || j.kind !== "backup");
  const c = v.cfg, n = VT.sel.size;
  const chk = (k, l) => `<span class="cbx ${VT.sel.has(k) ? "on" : ""}" data-vtsel="${esc(k)}" role="checkbox" aria-label="${esc(l)}"></span>`;
  const keep = document.activeElement?.id === "vtQ" ? $("#vtQ").selectionStart : null;
  vtSet(`${v.warn ? `<div class="note bad">${icon("alert")}<div class="grow">${esc(v.warn)}</div></div>` : ""}
    ${run ? `<div class="glass shrun" style="margin-bottom:16px"><b>${VT_JOB[j.kind][0]}</b><span class="small">${num(j.done)} من ${num(j.count)}</span><div class="shbar"><i style="width:${j.size ? Math.min(100, j.bytes / j.size * 100).toFixed(1) : 0}%"></i></div><button class="btn ghost sm" id="vtStop">إيقاف</button></div>` : ""}
    ${done ? `<div class="note ${j.error || j.failed_n ? "warn" : "good"}">${icon(j.error || j.failed_n ? "alert" : "check")}<div class="grow">${j.error ? esc(j.error) : `${VT_JOB[j.kind][1]} ${shFiles(j.ok)}${j.stopped ? "، ثم أُوقف الإجراء" : j.kind === "verify" && !j.failed_n ? "، وكلها سليمة" : ""}`}
      ${j.note ? `<div class="small">${esc(j.note)}</div>` : ""}${j.failed.map((f) => `<div class="small"><b>${esc(f.name)}</b>: ${esc(f.why)}</div>`).join("")}${j.failed_n > j.failed.length ? `<div class="small">و${num(j.failed_n - j.failed.length)} غيرها</div>` : ""}</div><button class="btn ghost sm ic" id="vtSeen" title="إخفاء">${icon("x", "sm")}</button></div>` : ""}
    <div class="vtbar"><div class="vtpath"><button data-vtgo="">الخزنة</button>${parts.map((p, i) => `<span>‹</span><button data-vtgo="${esc(parts.slice(0, i + 1).join("/"))}">${esc(p)}</button>`).join("")}</div>
      <input class="input" id="vtQ" placeholder="بحث بالاسم" value="${esc(VT.q)}" autocomplete="off"></div>
    ${n ? `<div class="glass vtsel"><b class="grow">${num(n)} محدد</b><button class="btn ghost sm" data-vtdo="extract">${icon("open", "sm")} إخراج</button>${n === 1 ? `<button class="btn ghost sm" data-vtdo="rename">إعادة التسمية</button>` : ""}<button class="btn ghost sm dangtxt" data-vtdo="delete">${icon("trash", "sm")} حذف</button><button class="btn ghost sm" data-vtdo="none">إلغاء التحديد</button></div>` : ""}
    <div class="glass alist">${v.dirs.map((d) => `<div class="arow vtrow">${chk("d:" + d.name, d.name)}<span class="t" style="--h:#ffb547">${icon("folder", "sm")}</span><div class="grow minw vtname" data-vtgo="${esc([...parts, d.name].join("/"))}"><b class="ell">${esc(d.name)}</b><span class="small">${shFiles(d.n)} · ${fmtSize(d.size)}</span></div></div>`).join("")}
      ${v.files.map((f) => `<div class="arow vtrow">${chk("f:" + f.id, f.name)}<span class="t" style="--h:#7c5cff">${icon({ image: "photo", video: "video", audio: "music" }[catOf(f.name)] || "file", "sm")}</span><div class="grow minw"><b class="ell">${esc(f.name)}</b><span class="small">${fmtSize(f.size)} · ${fmtDate(f.mt)}</span></div>
        ${f.open ? `<span class="tag">مفتوح</span><button class="btn ghost sm" data-vtclose="${f.id}">حفظ وإغلاق</button>` : `<button class="btn ghost sm" data-vtopen="${f.id}">فتح</button>`}</div>`).join("")}
      ${v.files.length + v.dirs.length ? "" : `<div class="empty" style="padding:34px">${VT.q ? "لا توجد نتائج" : "لا توجد ملفات هنا"}</div>`}</div>
    ${v.more ? `<p class="small" style="margin-top:8px">و${num(v.more)} ملفاً آخر. استخدم البحث للوصول إليها.</p>` : ""}
    <div class="secttl" style="margin-top:22px"><h3>الحماية</h3><span class="small">${shFiles(v.count)} · ${fmtSize(v.size)}</span></div>
    <div class="glass">
      <div class="setrow"><div class="grow"><b>القفل التلقائي</b><span class="small">تُقفل أيضاً عند قفل ويندوز أو سكون الجهاز أو إغلاق بصمة</span></div><select class="input sel" id="vtIdle">${[1, 5, 15, 30].map((m) => `<option value="${m}" ${c.idle === m ? "selected" : ""}>بعد ${m === 1 ? "دقيقة" : m === 5 ? "5 دقائق" : m + " دقيقة"}</option>`).join("")}</select></div>
      <div class="setrow"><div class="grow"><b>النسخة الاحتياطية المشفّرة</b><span class="small">${!c.backup ? "احتفظ بنسخة على قرص آخر. التشفير لا يحمي من الحذف أو تعطل القرص" : `<bdi>${esc(c.backup)}</bdi> · ${c.backup_err ? esc(c.backup_err) : c.backup_ts ? "آخر تحديث " + agoT(c.backup_ts) : "لم تكتمل بعد"}${v.backup_here ? "" : " · القرص غير متصل"}${v.same_drive ? " · على قرص الخزنة نفسه، فلن تفيد إذا تعطل" : ""}`}</span></div>
        ${c.backup ? `<button class="btn ghost sm" id="vtBkNow">تحديث الآن</button><button class="btn ghost sm" id="vtBkOff">إيقاف</button>` : `<button class="btn ghost sm" id="vtBk">اختيار مكان</button>`}</div>
      <div class="setrow"><div class="grow"><b>Windows Hello</b><span class="small">${v.hello_can ? "افتح الخزنة ببصمة الإصبع أو الوجه أو رمز PIN على هذا الجهاز" : "غير مُعدّ على هذا الجهاز. فعّله من إعدادات ويندوز أولاً"}</span></div><span class="switch ${v.hello ? "on" : ""} ${v.hello_can || v.hello ? "" : "dis"}" id="vtHelloSw"></span></div>
      <div class="setrow"><div class="grow"><b>ملف مفتاح على ذاكرة خارجية</b><span class="small">لا تُفتح الخزنة بكلمة المرور إلا بوجود الذاكرة. يبقى مفتاح الاسترداد صالحاً دونها</span></div><span class="switch ${v.keyfile ? "on" : ""}" id="vtKeySw"></span></div>
      <div class="setrow"><div class="grow"><b>منع تصوير الشاشة</b><span class="small">لا تظهر نافذة بصمة في لقطات الشاشة أو عند مشاركتها ما دامت الخزنة مفتوحة</span></div><span class="switch ${c.shield ? "on" : ""}" id="vtShield"></span></div>
      <div class="setrow"><div class="grow"><b>فحص السلامة</b><span class="small">يكشف أي ملف تلف أو عُدّل من خارج بصمة</span></div><button class="btn ghost sm" id="vtVerify">فحص</button></div>
      <div class="setrow"><div class="grow"><b>كلمة المرور ومفتاح الاسترداد</b></div><button class="btn ghost sm" id="vtPw">تغيير كلمة المرور</button><button class="btn ghost sm" id="vtRec">مفتاح استرداد جديد</button></div>
      <div class="setrow"><div class="grow"><b>موقع الخزنة</b><span class="small ell"><bdi>${esc(c.dir)}</bdi></span></div></div></div>
    <p class="small" style="margin-top:12px">لا تحمي الخزنة ملفاتها من برنامج ضار يعمل على الجهاز أثناء فتحها. اقفلها عند الانتهاء.</p>`);
  if (keep !== null) { const q = $("#vtQ"); q.focus(); q.setSelectionRange(keep, keep); }
}
/* ------------------------------------------------ مربعات الحوار */
async function vtDialog(title, body, ok, run, danger) {
  const ask = confirmBox(title, body + `<div class="vterr" id="vtDErr" role="alert"></div>`, ok, danger);
  const b = $("#mOk"), pass = b.onclick; let out;
  const go1 = async () => {
    if (b.disabled) return;
    b.disabled = true; $("#vtDErr").textContent = "";
    try { out = await run(); pass(); } catch (e) { if ($("#vtDErr")) $("#vtDErr").textContent = e.message; } finally { b.disabled = false; }
  };
  b.onclick = go1;
  $("#mBody").onkeydown = (e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") go1(); };
  $("#mBody input:not([type=checkbox])")?.focus();
  const r = await ask;
  $("#mBody").onkeydown = null; $("#mBody").innerHTML = "";
  return r ? out ?? true : null;
}
const vtAskPw = (title, text, ok, run) => vtDialog(title, `<p>${text}</p>${vtPwField("vtDp", "كلمة مرور الخزنة")}`, ok, () => run($("#vtDp").value));
async function vtShowRec(key) {
  let saved = false;
  await vtDialog("احفظ مفتاح الاسترداد", `<p>هذا المفتاح هو الطريقة الوحيدة لفتح الخزنة إذا نسيت كلمة المرور. لن يُعرض مرة أخرى.</p>
    <div class="vtkey ltr" id="vtKeyT">${esc(key)}</div><div class="row" style="margin-top:12px"><button class="btn ghost sm" type="button" id="vtCopy">${icon("copy", "sm")} نسخ</button><button class="btn ghost sm" type="button" id="vtSaveR">${icon("download", "sm")} حفظ في ملف</button></div>
    <p class="small" style="margin-top:10px">احفظه على ورقة أو على ذاكرة خارجية، وليس على هذا الجهاز وحده.</p><label class="chk"><input type="checkbox" id="vtSaved"> حفظت المفتاح في مكان آمن</label>`, "تم", async () => {
    if (!$("#vtSaved").checked) throw new Error("أكّد أنك حفظت المفتاح أولاً"); saved = true;
  });
  if (!saved && !(await confirmBox("المتابعة دون حفظ المفتاح؟", "<p>إذا نسيت كلمة المرور، فلن يمكن استعادة ملفاتك. يمكنك إنشاء مفتاح جديد لاحقاً من قسم الحماية.</p>", "متابعة دون حفظ", true))) return vtShowRec(key);
}
document.addEventListener("click", async (e) => {
  const y = e.target.closest("[data-eye]");
  if (y) { const i = $("#" + y.dataset.eye); i.type = i.type === "password" ? "text" : "password"; return i.focus(); }
  if (e.target.closest("#vtCopy")) return navigator.clipboard.writeText($("#vtKeyT").textContent).then(() => toast("نُسخ المفتاح"), () => toast("تعذّر النسخ", "x"));
  if (e.target.closest("#vtSaveR") && S.info.features.window) {
    const key = $("#vtKeyT").textContent;
    try { const r = await api("/api/pick_folder", {}); if (r.path) { await vt("saverec", { folder: r.path, key }); toast("حُفظ المفتاح في ملف"); } } catch (er) { toast(er.message, "x"); }
  }
});
/* ------------------------------------------------ الأفعال */
async function vtUnlock(how) {
  const f = $("#vtSecret"), err = $("#vtErr");
  if (how !== "hello" && !f.value.trim()) { err.textContent = how === "rec" ? "أدخل مفتاح الاسترداد" : "أدخل كلمة المرور"; return f.focus(); }
  err.textContent = how === "hello" ? "أكمل التحقق في نافذة ويندوز..." : ""; $("#vtOpen").disabled = true;
  try {
    const secret = how === "hello" ? null : f.value, r = await api("/api/vault/unlock", { how, secret });
    VT.t = r.t; VT.mode = "pw"; vtLast = ""; VT.seen = null; await loadVault();
    if (how === "rec") vtChangePw(secret);
  } catch (e) { if ($("#vtErr")) $("#vtErr").textContent = e.message; if (f) f.value = ""; loadVault(); }
  finally { if ($("#vtOpen")) $("#vtOpen").disabled = false; }
}
async function vtCreate() {
  const p = $("#vtNew").value, err = $("#vtErr");
  if (p !== $("#vtNew2").value) return (err.textContent = "كلمتا المرور غير متطابقتين");
  err.textContent = ""; $("#vtCreate").disabled = true;
  try { const r = await api("/api/vault/create", { pw: p, parent: VT.parent }); VT.t = r.t; vtLast = ""; await loadVault(); await vtShowRec(r.recovery); }
  catch (e) { err.textContent = e.message; if ($("#vtCreate")) $("#vtCreate").disabled = false; }
}
async function vtChangePw(recovery) {
  const ok = await vtDialog(recovery ? "عيّن كلمة مرور جديدة" : "تغيير كلمة المرور", `${recovery ? "<p>فتحت الخزنة بمفتاح الاسترداد. عيّن كلمة مرور جديدة، أو ألغِ للاحتفاظ بالحالية.</p>" : vtPwField("vtDo", "كلمة المرور الحالية")}${vtPwField("vtDn", "كلمة المرور الجديدة", "new-password")}${vtPwField("vtDn2", "أعد كتابة كلمة المرور الجديدة", "new-password")}`, "حفظ", async () => {
    if ($("#vtDn").value !== $("#vtDn2").value) throw new Error("كلمتا المرور غير متطابقتين");
    await vt("password", { old: $("#vtDo")?.value, new: $("#vtDn").value, recovery });
  });
  if (ok) { toast("تغيّرت كلمة المرور"); loadVault(); }
}
async function vtAddPaths(paths) {
  if (!VT.t || !paths.length) return;
  const erase = await vtDialog("إضافة إلى الخزنة", `<div class="glass" style="max-height:120px;overflow:auto;padding:8px 12px;margin:4px 0 12px">${paths.map((p) => `<div class="small ell">${esc(baseName(p) || p)}</div>`).join("")}</div>
    <label class="chk"><input type="checkbox" id="vtErase" checked> محو الملفات الأصلية بعد التأكد من سلامة النسخة المشفّرة</label>
    <p class="small" style="margin-top:8px">إذا أبقيت الأصل، فسيظل ملفك مكشوفاً خارج الخزنة. قد تبقى نسخ سابقة منه في OneDrive أو نقاط الاستعادة، ولا يضمن قرص SSD محو كل أثر له.</p>`, "إضافة", async () => $("#vtErase").checked ? "erase" : "keep");
  if (!erase) return;
  await vtTry(vt("add", { paths, at: VT.q ? "" : VT.at, erase: erase === "erase" })); loadVault();
}
const vtFolder = (cb) => addFolder((p) => vtTry(Promise.resolve(cb(p))));
async function vtDo(act) {
  if (act === "none") { VT.sel.clear(); return renderVault(); }
  const ids = [], dirs = [], names = [];
  VT.sel.forEach((k) => { const v = k.slice(2); if (k[0] === "f") { ids.push(v); names.push(VT.v.files.find((f) => f.id === v)?.name); } else { dirs.push([VT.at, v].filter(Boolean).join("/")); names.push(v); } });
  if (act === "extract") return vtFolder(async (folder) => {
    const r = await vtDialog("إخراج من الخزنة", `<p>ستُحفظ نسخة غير مشفّرة في:</p><p class="ltr small">${esc(folder)}</p><label class="chk"><input type="checkbox" id="vtRm"> حذفها من الخزنة بعد إخراجها</label>`, "إخراج", async () => $("#vtRm").checked ? "rm" : "keep");
    if (!r) return; await vt("extract", { ids, dirs, folder, at: VT.at, remove: r === "rm" }); VT.sel.clear(); loadVault();
  });
  if (act === "delete") {
    if (!(await confirmBox("حذف من الخزنة نهائياً؟", `<p>لا يمكن التراجع عن الحذف، ولن تجد الملفات في سلة المحذوفات. ستُحذف أيضاً من النسخة الاحتياطية عند تحديثها.</p><p class="small">${names.slice(0, 6).map(esc).join("، ")}${names.length > 6 ? ` و${names.length - 6} غيرها` : ""}</p>`, "حذف نهائي", true))) return;
    await vtTry(vt("delete", { ids, dirs }).then((r) => toast(`حُذف ${shFiles(r.n)}`))); VT.sel.clear(); return loadVault();
  }
  if (act === "rename") {
    const base = names[0].split("/").pop();
    if (await vtDialog("إعادة التسمية", `<input class="input" id="vtNm" value="${esc(base)}" autocomplete="off" style="width:100%">`, "حفظ", () => vt("rename", { id: ids[0], path: dirs[0], name: $("#vtNm").value }))) { VT.sel.clear(); loadVault(); }
  }
}
$("#vtBody").addEventListener("click", async (e) => {
  const t = e.target, q = (s) => t.closest(s), d = (s, k) => q(`[data-${s}]`)?.dataset[k || s];
  if (q("#vtCreate")) return vtCreate();
  if (q("#vtOpen")) return vtUnlock(VT.mode);
  if (q("#vtHello")) return vtUnlock("hello");
  if (q("#vtMode")) { VT.mode = VT.mode === "rec" ? "pw" : "rec"; return renderVault(); }
  if (q("#vtLocB")) return addFolder((p) => { VT.parent = p.replace(/\\$/, ""); $("#vtLoc").textContent = VT.parent + "\\خزنة بصمة"; });
  if (q("#vtAttach")) return vtFolder(async (folder) => { await api("/api/vault/attach", { folder }); vtLast = ""; loadVault(); });
  if (q("#vtForget")) { if (await confirmBox("إزالة الخزنة من بصمة؟", "<p>لن تُحذف أي ملفات. يمكنك إضافتها مجدداً بتحديد موقعها.</p>", "إزالة")) { await vtTry(api("/api/vault/forget", {})); loadVault(); } return; }
  if (!VT.t) return;
  if (q("[data-vtsel]")) { const k = d("vtsel"); VT.sel.has(k) ? VT.sel.delete(k) : VT.sel.add(k); return renderVault(); }
  if (q("[data-vtgo]")) { VT.at = d("vtgo"); VT.q = ""; VT.sel.clear(); return loadVault(); }
  if (q("[data-vtdo]")) return vtDo(d("vtdo"));
  if (q("#vtSeen")) { const j = VT.v.job; VT.seen = j.kind + j.ok + j.count + j.failed_n + (j.error || ""); return renderVault(); }
  const act = q("[data-vtopen]") ? vt("open", { id: d("vtopen") }) : q("[data-vtclose]") ? vt("close", { id: d("vtclose") }).then(() => toast("حُفظ الملف ومُحيت نسخته المفتوحة"))
    : q("#vtStop") ? vt("cancel") : q("#vtVerify") ? vt("verify") : q("#vtBkNow") ? vt("backup")
    : q("#vtBkOff") ? vt("backup", { folder: null }).then(() => toast("أُوقف تحديث النسخة، وبقيت ملفاتها في مكانها"))
    : q("#vtShield") ? vt("opts", { shield: !VT.v.cfg.shield }) : null;
  if (act) { VT.seen = null; await vtTry(act); return loadVault(); }
  if (q("#vtBk")) return vtFolder(async (folder) => { await vt("backup", { folder }); loadVault(); });
  if (q("#vtPw")) return vtChangePw();
  if (q("#vtRec")) { const r = await vtAskPw("مفتاح استرداد جديد", "سيتوقف المفتاح الحالي عن العمل.", "إنشاء", (pw) => vt("recovery", { pw })); if (r) vtShowRec(r.recovery); return; }
  if (q("#vtHelloSw")) {
    if (q(".dis")) return toast("فعّل Windows Hello من إعدادات ويندوز أولاً", "x");
    const on = !VT.v.hello;
    if (await vtAskPw(on ? "تفعيل Windows Hello" : "إيقاف Windows Hello", on ? "أدخل كلمة المرور، ثم أكمل التحقق مرتين في نافذة ويندوز." : "أدخل كلمة المرور للمتابعة.", on ? "تفعيل" : "إيقاف", (pw) => vt("hello", { on, pw }))) toast(on ? "فُعّل Windows Hello" : "أُوقف Windows Hello");
    return loadVault();
  }
  if (q("#vtKeySw")) {
    const hel = VT.v.hello ? " سيتوقف Windows Hello، ويمكنك تفعيله من جديد." : "";
    if (VT.v.keyfile) { if (await vtAskPw("إلغاء ملف المفتاح", "ستُفتح الخزنة بكلمة المرور وحدها." + hel, "إلغاء الملف", (pw) => vt("keyfile", { folder: null, pw }))) toast("أُلغي ملف المفتاح"); return loadVault(); }
    return vtFolder(async (folder) => { if (await vtAskPw("إنشاء ملف المفتاح", `سيُحفظ الملف في <bdi>${esc(folder)}</bdi>. إذا فقدته، فلن تُفتح الخزنة إلا بمفتاح الاسترداد.${hel}`, "إنشاء", (pw) => vt("keyfile", { folder, pw }))) toast("أُنشئ ملف المفتاح"); loadVault(); });
  }
});
$("#vtBody").addEventListener("keydown", (e) => { if (e.key !== "Enter") return; if (e.target.id === "vtSecret") vtUnlock(VT.mode); if (e.target.id === "vtNew2") vtCreate(); });
$("#vtBody").addEventListener("input", (e) => {
  if (e.target.id === "vtNew") { const n = e.target.value.length; $("#vtHint").textContent = !n ? "الأفضل ثلاث كلمات أو أكثر غير مترابطة." : n < 10 ? `بقي ${10 - n} على الحد الأدنى` : n < 16 ? "مقبولة. كلما زاد طولها زادت قوتها." : "طول قوي."; }
  if (e.target.id === "vtQ") { VT.q = e.target.value; clearTimeout(VT.qt); VT.qt = setTimeout(loadVault, 250); }
});
$("#vtBody").addEventListener("change", (e) => { if (e.target.id === "vtIdle") vtTry(vt("opts", { idle: +e.target.value })).then(loadVault); });
$("#vtLock").addEventListener("click", async () => {
  try { const r = await api("/api/vault/lock", {}); toast(r.busy ? "أُقفلت الخزنة. أغلق الملفات المفتوحة ليمحو بصمة نسخها" : "أُقفلت الخزنة", "lock"); } catch (e) { toast(e.message, "x"); }
  VT.st = null; vtGone();
});
$("#vtFiles").addEventListener("click", () => vtTry(S.info.features.window ? vt("pick").then((r) => vtAddPaths(r.paths))
  : confirmBox("إضافة ملف", `<p>أدخل مسار الملف:</p><input class="input ltr" id="manualPath" style="width:100%">`, "إضافة").then((ok) => { const p = $("#manualPath").value.trim(); if (ok && p) vtAddPaths([p]); })));
$("#vtFolder").addEventListener("click", () => addFolder((p) => vtAddPaths([p])));
["dragover", "drop"].forEach((n) => window.addEventListener(n, (e) => $("#vtDrop").classList.toggle("over", n === "dragover" && !!e.target.closest?.("#vtDrop"))));
SCREEN_HOOKS.vault = loadVault;
