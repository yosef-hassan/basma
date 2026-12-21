"use strict";
/* شاشات البرامج: البرامج المثبتة، بدء التشغيل، تحديثات البرامج */

const HUES = ["#7c5cff", "#22d3ee", "#34e3a1", "#ffb547", "#ff5d73", "#a78bfa", "#38bdf8", "#f472b6"];
const hueOf = (s) => HUES[[...String(s)].reduce((a, c) => a + c.charCodeAt(0), 0) % HUES.length];
const letterTile = (name) => `<span class="ltile" style="--h:${hueOf(name)}">${esc([...String(name).trim()][0] || "?")}</span>`;

/* ================================================================ البرامج المثبتة */
const AP = { data: null, q: "", kind: "all", sort: "name", timer: null };

async function loadApps(first) {
  if (first && !AP.data) await api("/api/apps/scan", {}).catch(() => {});
  try { AP.data = await api("/api/apps"); } catch { return; }
  renderApps(); renderAppTask(); updateProgBadges();
  clearTimeout(AP.timer);
  const busy = AP.data.status.phase !== "done" || ["running", "scanning"].includes(AP.data.task.phase);
  if (S.screen === "apps" && (busy || !AP.iconsDone)) AP.timer = setTimeout(loadApps, busy ? 1200 : 3000);
  if (AP.data.status.phase === "done" && AP.data.items.some((x) => x.icon)) AP.iconsDone = true;
}

function appIcon(a) {
  return a.icon ? `<img class="aicon" src="/api/appicon?id=${encodeURIComponent(a.id)}" alt="">` : letterTile(a.name);
}

function renderApps() {
  const d = AP.data; if (!d) return;
  if (!d.items.length) { $("#appsBody").innerHTML = loadingBox("جارٍ قراءة البرامج المثبتة..."); return; }
  const q = AP.q.trim().toLowerCase();
  let list = d.items.filter((a) => (AP.kind === "all" || a.kind === AP.kind) && (!q || a.name.toLowerCase().includes(q) || a.publisher.toLowerCase().includes(q)));
  if (AP.sort === "size") list.sort((a, b) => b.size - a.size);
  else if (AP.sort === "date") list.sort((a, b) => (b.date || "").localeCompare(a.date || ""));
  const total = list.reduce((s, a) => s + a.size, 0);
  const note = d.status.phase === "store" ? " · جارٍ قراءة تطبيقات المتجر..." : d.status.phase === "sizes" ? " · جارٍ حساب الأحجام..." : "";
  const busy = ["running", "scanning"].includes(d.task.phase);
  $("#appsBody").innerHTML = `<div class="small listhead">${num(list.length)} برنامج · ${fmtSize(total)}${note}</div>
    <div class="glass alist">${list.map((a) => `<div class="arow">
      ${appIcon(a)}
      <div class="grow minw"><b class="ell">${esc(a.name)}</b><span class="small ell">${esc(a.publisher || "ناشر غير معروف")}${a.version ? " · " + esc(a.version) : ""}</span></div>
      ${a.kind === "store" ? `<span class="tag">المتجر</span>` : ""}
      <span class="small acol">${a.date || ""}</span>
      <b class="acol sz">${a.size ? fmtSize(a.size) : "—"}</b>
      <button class="btn ghost sm" data-unin="${esc(a.id)}" ${busy ? "disabled" : ""}>${icon("trash", "sm")} إلغاء التثبيت</button>
    </div>`).join("") || `<div class="empty">لا توجد نتائج</div>`}</div>`;
}

function renderAppTask() {
  const t = AP.data?.task || {}, box = $("#appTask");
  if (!t.phase || t.phase === "idle") { box.innerHTML = ""; return; }
  if (t.phase === "running") {
    box.innerHTML = t.step === "restore"
      ? `<div class="glass taskbox"><div class="spin"></div><div class="grow"><b>جارٍ إنشاء نقطة استعادة قبل إلغاء تثبيت ${esc(t.name)}</b>
      <span class="small">وافق على طلب صلاحيات المسؤول. قد يستغرق ذلك دقيقة، ثم تبدأ أداة الإزالة</span></div></div>`
      : `<div class="glass taskbox"><div class="spin"></div><div class="grow"><b>جارٍ إلغاء تثبيت ${esc(t.name)}</b>
      <span class="small">أكمل الخطوات في نافذة أداة الإزالة الخاصة بالبرنامج. قد تكون النافذة خلف بصمة</span></div></div>`;
  } else if (t.phase === "kept") {
    box.innerHTML = `<div class="glass taskbox warn"><span class="t" style="--h:#ffb547">${icon("x")}</span><div class="grow"><b>لم يُلغَ تثبيت ${esc(t.name)}</b>
      <span class="small">أُغلقت أداة الإزالة دون حذف البرنامج، أو أنها ما زالت تعمل</span></div>
      <button class="btn ghost sm" data-atask="recheck">إعادة التحقق</button><button class="btn ghost sm" data-atask="dismiss">إغلاق</button></div>`;
  } else if (t.phase === "error") {
    box.innerHTML = `<div class="glass taskbox warn"><span class="t" style="--h:#ff5d73">${icon("x")}</span><div class="grow"><b>تعذّر إلغاء تثبيت ${esc(t.name)}</b>
      <span class="small">${esc(t.error || "")}</span></div><button class="btn ghost sm" data-atask="dismiss">إغلاق</button></div>`;
  } else if (t.phase === "scanning") {
    box.innerHTML = `<div class="glass taskbox"><div class="spin"></div><div class="grow"><b>تم إلغاء تثبيت ${esc(t.name)}</b>
      <span class="small">جارٍ البحث عن الآثار المتبقية: المجلدات، والاختصارات، ومفاتيح السجل، والمهام المجدولة، والخدمات...</span></div></div>`;
  } else if (t.phase === "removed") {
    const L = t.leftovers || [];
    if (!AP.leftSel || AP.leftFor !== t.started) { AP.leftSel = new Set(L.filter((x) => !x.locked).map((x) => x.id)); AP.leftFor = t.started; }
    const groups = Object.entries(LEFT_TYPES).map(([k, [lbl, ic]]) => [k, lbl, ic, L.filter((x) => x.type === k)]).filter((g) => g[3].length);
    const lsize = L.reduce((s, x) => s + x.size, 0), anyLock = L.some((x) => x.locked);
    box.innerHTML = `<div class="glass taskbox ok"><div class="row" style="width:100%"><span class="t" style="--h:#34e3a1">${icon("check")}</span>
      <div class="grow"><b>تم إلغاء تثبيت ${esc(t.name)}</b><span class="small">${L.length
        ? `عُثر على ${num(L.length)} ${L.length === 1 ? "أثر متبقٍّ" : "آثار متبقية"}${lsize ? " بحجم " + fmtSize(lsize) : ""}. تُنقل الملفات إلى سلة المحذوفات، ويُنسخ ما سواها احتياطياً قبل الحذف، ويمكن استعادة الجميع من السجل`
        : "لم يُعثر على أي آثار متبقية. أُزيل البرنامج بالكامل"}</span></div>
      ${L.length ? `<button class="btn sm" data-atask="clean" ${AP.leftSel.size ? "" : "disabled"}>${icon("trash", "sm")} إزالة المحدد (${AP.leftSel.size})</button>` : ""}<button class="btn ghost sm" data-atask="dismiss">إغلاق</button></div>
      ${anyLock ? `<div class="small lockhint">${icon("lock", "sm")} بعض العناصر تتطلب صلاحيات المسؤول. ${adminBtn("التشغيل كمسؤول")}</div>` : ""}
      ${groups.map(([k, lbl, ic, xs]) => `<div class="leftg"><div class="small lgh">${icon(ic, "sm")} ${lbl} (${xs.length})</div>
        ${xs.map((x) => `<label class="lrow ${x.locked ? "locked" : ""}"><input type="checkbox" data-left="${esc(x.id)}" ${AP.leftSel.has(x.id) ? "checked" : ""} ${x.locked ? "disabled" : ""}>
          <div class="grow minw"><span class="ltr ell">${esc(x.label)}</span><span class="small ell">${esc(x.detail || "")}</span></div>
          ${x.size ? `<span class="small">${fmtSize(x.size)}</span>` : ""}${x.locked ? `<span class="tag warn">${icon("lock", "sm")} المسؤول</span>` : ""}</label>`).join("")}</div>`).join("")}</div>`;
  }
}
const LEFT_TYPES = { folder: ["مجلدات وملفات", "folder"], shortcut: ["اختصارات", "open"], reg: ["مفاتيح السجل", "db"],
  run: ["عناصر بدء التشغيل", "rocket"], task: ["مهام مجدولة", "calendar"], service: ["خدمات ويندوز", "gauge"] };
$("#appTask").addEventListener("change", (e) => {
  const c = e.target.closest("[data-left]"); if (!c) return;
  c.checked ? AP.leftSel.add(c.dataset.left) : AP.leftSel.delete(c.dataset.left); renderAppTask();
});

$("#appsBody").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-unin]"); if (!b) return;
  const a = AP.data.items.find((x) => x.id === b.dataset.unin); if (!a) return;
  const body = a.kind === "store"
    ? `<p>سيُحذف تطبيق «${esc(a.name)}» وبياناته من هذا الحساب.</p>`
    : `<p>ستُفتح أداة الإزالة الخاصة بـ«${esc(a.name)}». اتبع خطواتها حتى النهاية.</p><p class="small">بعد انتهائها يبحث بصمة عن المجلدات المتبقية ويعرضها عليك قبل أي حذف.</p>`;
  if (!(await confirmBox("إلغاء تثبيت البرنامج؟", body, "إلغاء التثبيت", true))) return;
  try { await api("/api/apps/uninstall", { id: a.id }); } catch (err) { return toast(err.message, "x"); }
  loadApps();
});

$("#appTask").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-atask]"); if (!b) return;
  const act = b.dataset.atask;
  try {
    if (act === "clean") {
      const ids = [...AP.leftSel];
      if (!ids.length) return toast("لم يتم تحديد أي عنصر", "x");
      const r = await api("/api/apps/leftovers", { ids });
      r.done.forEach((i) => AP.leftSel.delete(i));
      toast(r.failed.length ? `أُزيل ${r.done.length}، وتعذّرت إزالة ${r.failed.length}: ${r.failed[0].error}` : "أُزيلت جميع الآثار المحددة، ويمكن استعادتها من السجل", r.failed.length ? "x" : "check");
    } else await api("/api/apps/" + act, {});
  } catch (err) { toast(err.message, "x"); }
  loadApps();
});

$("#appQ").addEventListener("input", (e) => { AP.q = e.target.value; renderApps(); });
$("#appKind").addEventListener("click", (e) => { const b = e.target.closest("[data-k]"); if (!b) return; AP.kind = b.dataset.k; $$("#appKind button").forEach((x) => x.classList.toggle("on", x === b)); renderApps(); });
$("#appSort").addEventListener("click", (e) => { const b = e.target.closest("[data-s]"); if (!b) return; AP.sort = b.dataset.s; $$("#appSort button").forEach((x) => x.classList.toggle("on", x === b)); renderApps(); });
$("#appsRe").addEventListener("click", async () => { AP.iconsDone = false; await api("/api/apps/scan", {}); AP.data.items = []; renderApps(); loadApps(); });
SCREEN_HOOKS.apps = () => loadApps(true);

/* ================================================================ بدء التشغيل */
const ST = { data: null, timer: null };
async function loadStartup() {
  try { ST.data = await api("/api/startup"); } catch { return; }
  renderStartup(); updateProgBadges();
  clearTimeout(ST.timer);
  if (S.screen === "startup" && ST.data.status.phase !== "done") ST.timer = setTimeout(loadStartup, 1000);
}
function renderStartup() {
  const d = ST.data;
  if (d.status.phase !== "done") { $("#stBody").innerHTML = loadingBox("جارٍ قراءة برامج بدء التشغيل..."); return; }
  const on = d.items.filter((x) => x.enabled).length;
  $("#stBody").innerHTML = `<div class="glass stsum"><span class="t" style="--h:#34e3a1">${icon("rocket")}</span><div class="grow">
      <b>${on} من ${d.items.length} ${d.items.length === 1 ? "برنامج يعمل" : "برامج تعمل"} عند بدء التشغيل</b>
      <span class="small">يُنصح بتعطيل البرامج التي لا تحتاجها فور تشغيل الجهاز. لا تعطّل برامج الحماية أو برامج تشغيل الصوت ولوحة اللمس</span></div></div>
    <div class="glass alist">${d.items.map((x) => {
      const title = x.desc && x.desc.length < 60 ? x.desc : x.name;
      const lock = x.admin && !d.admin;
      return `<div class="arow ${x.enabled ? "" : "off"}">${x.icon ? `<img class="aicon" src="/api/appicon?id=${encodeURIComponent(x.id)}" alt="">` : letterTile(title)}
        <div class="grow minw"><b class="ell">${esc(title)}</b><span class="small ell">${esc(x.company || "ناشر غير معروف")} · ${esc(x.where)}</span></div>
        ${x.missing ? `<span class="tag bad">الملف غير موجود</span>` : ""}
        ${lock ? `<span class="tag warn" title="يتطلب صلاحيات المسؤول">${icon("lock", "sm")} المسؤول</span>` : ""}
        <span class="small acol">${x.enabled ? "مفعّل" : "معطّل"}</span>
        ${x.missing ? "" : `<button class="btn ghost sm ic" data-streveal="${esc(x.id)}" title="فتح موقع الملف">${icon("folder", "sm")}</button>`}
        <span class="switch ${x.enabled ? "on" : ""} ${lock ? "dis" : ""}" data-sttog="${esc(x.id)}"></span></div>`;
    }).join("") || `<div class="empty">لا توجد برامج تعمل عند بدء التشغيل</div>`}</div>`;
}
$("#stBody").addEventListener("click", async (e) => {
  const r = e.target.closest("[data-streveal]");
  if (r) return api("/api/startup/reveal", { id: r.dataset.streveal }).catch((err) => toast(err.message, "x"));
  const t = e.target.closest("[data-sttog]"); if (!t) return;
  const x = ST.data.items.find((i) => i.id === t.dataset.sttog); if (!x) return;
  if (t.classList.contains("dis")) return elevate();
  try {
    const res = await api("/api/startup/toggle", { id: x.id, enabled: !x.enabled });
    x.enabled = res.enabled; renderStartup(); updateProgBadges();
    toast(x.enabled ? "تم التفعيل عند بدء التشغيل" : "تم التعطيل. سيظهر الأثر عند التشغيل القادم");
  } catch (err) { toast(err.message, "x"); }
});
$("#stRe").addEventListener("click", async () => { await api("/api/startup/scan", {}); ST.data.status.phase = "scanning"; renderStartup(); loadStartup(); });
SCREEN_HOOKS.startup = loadStartup;

/* ================================================================ تحديثات البرامج */
const SW = { data: null, sel: new Set(), timer: null, init: false };
const SW_STATE = { queued: ["في الانتظار", ""], running: ["جارٍ التحديث...", ""], done: ["تم التحديث", "good"], failed: ["تعذّر التحديث", "bad"] };
async function loadSwup() {
  try { SW.data = await api("/api/swupdates"); } catch { return; }
  if (!SW.init && SW.data.status.phase === "done") { SW.data.items.forEach((x) => SW.sel.add(x.id)); SW.init = true; }
  renderSwup(); updateProgBadges();
  clearTimeout(SW.timer);
  const busy = SW.data.status.phase === "scanning" || SW.data.busy;
  if (busy) SW.timer = setTimeout(loadSwup, S.screen === "swup" ? 1500 : 5000);
  else if (S.screen === "swup" && SW.data.items.some((x) => !x.icon) && (SW.iconTries = (SW.iconTries || 0) + 1) < 15)
    SW.timer = setTimeout(loadSwup, 4000);  // الأيقونات بتجهز بعد فحص البرامج المثبتة
}
function renderSwup() {
  const d = SW.data; if (!d) return;
  if (d.status.phase === "error") { $("#swBody").innerHTML = `<div class="glass empty">${esc(d.status.error)}</div>`; $("#swAll").disabled = true; return; }
  if (d.status.phase !== "done") { $("#swBody").innerHTML = loadingBox("جارٍ البحث عن تحديثات للبرامج المثبتة، وقد يستغرق ذلك دقيقة..."); $("#swAll").disabled = true; return; }
  const pending = d.items.filter((x) => x.state !== "done");
  [...SW.sel].forEach((id) => { if (!pending.some((x) => x.id === id)) SW.sel.delete(id); });
  $("#swAll").disabled = !SW.sel.size || d.busy;
  $("#swAllLbl").textContent = SW.sel.size ? `تحديث المحدد (${SW.sel.size})` : "تحديث المحدد";
  if (!d.items.length) { $("#swBody").innerHTML = `<div class="glass empty"><div class="big">✨</div>جميع البرامج محدّثة</div>`; return; }
  const all = pending.length && pending.every((x) => SW.sel.has(x.id));
  $("#swBody").innerHTML = `<div class="small listhead"><label class="chk"><input type="checkbox" id="swSelAll" ${all ? "checked" : ""}> تحديد الكل</label> · ${d.items.length} ${d.items.length === 1 ? "تحديث متاح" : "تحديثات متاحة"}</div>
    <div class="glass alist">${d.items.map((x) => {
      const [lbl, cls] = SW_STATE[x.state] || ["", ""];
      return `<div class="arow">
        ${x.state === "done" ? `<span class="t sm" style="--h:#34e3a1">${icon("check", "sm")}</span>` : `<input type="checkbox" data-swsel="${esc(x.id)}" ${SW.sel.has(x.id) ? "checked" : ""} ${x.state === "running" || x.state === "queued" ? "disabled" : ""}>`}
        ${x.icon ? `<img class="aicon" src="/api/appicon?id=${encodeURIComponent(x.icon)}" alt="">` : letterTile(x.name)}
        <div class="grow minw"><b class="ell">${esc(x.name)}</b><span class="small ell ltr" style="text-align:right">${esc(x.id)}</span>${x.msg ? `<span class="small" style="color:var(--red)">${esc(x.msg)}</span>` : ""}</div>
        ${x.source === "msstore" ? `<span class="tag">المتجر</span>` : ""}
        <span class="vers ltr"><span>${esc(x.version)}</span> → <b>${esc(x.available)}</b></span>
        ${lbl ? `<span class="tag ${cls}">${x.state === "running" ? `<span class="spin xs"></span>` : ""}${lbl}</span>`
          : `<button class="btn ghost sm" data-swone="${esc(x.id)}">${icon("download", "sm")} تحديث</button>`}
      </div>`;
    }).join("")}</div>
    <p class="small" style="margin-top:10px">قد يطلب ويندوز الموافقة على صلاحيات المسؤول لبعض البرامج. يُفضّل إغلاق البرنامج قبل تحديثه.</p>`;
}
async function swInstall(ids) {
  try { await api("/api/swupdates/install", { ids }); } catch (e) { return toast(e.message, "x"); }
  ids.forEach((i) => SW.sel.delete(i));
  loadSwup();
}
$("#swBody").addEventListener("click", (e) => {
  const one = e.target.closest("[data-swone]"); if (one) return swInstall([one.dataset.swone]);
});
$("#swBody").addEventListener("change", (e) => {
  if (e.target.id === "swSelAll") { SW.data.items.filter((x) => !x.state).forEach((x) => e.target.checked ? SW.sel.add(x.id) : SW.sel.delete(x.id)); return renderSwup(); }
  const c = e.target.closest("[data-swsel]"); if (!c) return;
  c.checked ? SW.sel.add(c.dataset.swsel) : SW.sel.delete(c.dataset.swsel); renderSwup();
});
$("#swAll").addEventListener("click", () => swInstall([...SW.sel]));
$("#swRe").addEventListener("click", async () => { await api("/api/swupdates/scan", {}); SW.data.status.phase = "scanning"; SW.init = false; SW.sel.clear(); renderSwup(); loadSwup(); });
SCREEN_HOOKS.swup = loadSwup;

/* ================================================================ شارات القائمة */
function updateProgBadges() {
  if (SW.data) {
    const n = SW.data.status.phase === "done" ? SW.data.items.filter((x) => x.state !== "done").length : 0;
    $("#cntSwup").hidden = !n; $("#cntSwup").textContent = n;
    $("#swupDot").hidden = !SW.data.busy;
  }
  if (ST.data?.status.phase === "done") { const n = ST.data.items.filter((x) => x.enabled).length; $("#cntStart").hidden = !n; $("#cntStart").textContent = n; }
  if (AP.data?.items.length) { $("#cntApps").hidden = false; $("#cntApps").textContent = AP.data.items.length; }
}
// قراءة أولية للشارات: فحص التحديثات وبدء التشغيل بيبلشوا مع البرنامج
setTimeout(loadStartup, 1500);
setTimeout(loadSwup, 2000);
setInterval(() => {
  if (SW.data?.status.phase === "scanning" && S.screen !== "swup") loadSwup();
  if (ST.data && ST.data.status.phase !== "done" && S.screen !== "startup") loadStartup();
}, 6000);
