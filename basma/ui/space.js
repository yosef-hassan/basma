"use strict";
/* المرحلة الثانية: محلل المساحة، الضاغط، منظم الملفات */

const CAT_COLOR = { image: "#22d3ee", video: "#7c5cff", audio: "#34e3a1", document: "#ffb547", other: "#8a8fb0" };
const CAT_AR = { image: "الصور", video: "الفيديو", audio: "الصوت", document: "المستندات", other: "أخرى" };
const pct = (a, b) => (b ? (a / b) * 100 : 0);

function placeOptions(sel, withDrives = true) {
  const roots = S.info.roots.filter((r) => withDrives || r.kind !== "drive");
  sel.innerHTML = roots.map((r) => `<option value="${esc(r.path)}">${esc(r.label)}${r.kind === "drive" ? " — " + fmtSize(r.total) : ""}</option>`).join("")
    + `<option value="__pick">مجلد آخر...</option>`;
}
async function pickInto(sel) {
  return new Promise((res) => addFolder((p) => {
    if (![...sel.options].some((o) => o.value === p)) sel.insertAdjacentHTML("afterbegin", `<option value="${esc(p)}">${esc(baseName(p) || p)}</option>`);
    sel.value = p; res(p);
  }));
}

/* ================================================================ محلل المساحة */
let SP = null, spTimer, spPath = null, spSel = new Set();
async function loadSpace() {
  if (!$("#spaceRoot").options.length) placeOptions($("#spaceRoot"));
  try { SP = await api("/api/space" + (spPath ? "?p=" + encodeURIComponent(spPath) : "")); } catch { return; }
  renderSpace();
  clearTimeout(spTimer);
  if (SP.status.phase === "scanning" && S.screen === "space") spTimer = setTimeout(loadSpace, 700);
}
$("#spaceRoot").addEventListener("change", async (e) => { if (e.target.value === "__pick") { e.target.selectedIndex = 0; await pickInto(e.target); } });
$("#spaceRun").addEventListener("click", async () => {
  try { await api("/api/space/scan", { path: $("#spaceRoot").value }); spPath = null; spSel.clear(); loadSpace(); } catch (e) { toast(e.message, "x"); }
});

// التصميم ج: ملخص دائري للمساحة، وبطاقة لكل مجلد كبير
const SP_COLORS = ["#7c5cff", "#22d3ee", "#34e3a1", "#ffb547", "#ff5d8f", "#a78bfa", "#38bdf8", "#f472b6", "#4ade80", "#fb923c"];
const spShade = (hex, k) => `color-mix(in srgb, ${hex} ${k}%, #0c0e1a)`;
const spPcs = (a, b) => { const p = pct(a, b); return p < 1 ? "<1%" : Math.round(p) + "%"; };
function spArc(r0, r1, a0, a1) {
  const p = (r, a) => [(r * Math.sin(a)).toFixed(2), (-r * Math.cos(a)).toFixed(2)];
  if (a1 - a0 >= Math.PI * 2 - 0.02) a1 = a0 + Math.PI * 2 - 0.02;
  const big = a1 - a0 > Math.PI ? 1 : 0;
  const [x0, y0] = p(r1, a0), [x1, y1] = p(r1, a1), [x2, y2] = p(r0, a1), [x3, y3] = p(r0, a0);
  return `M${x0} ${y0} A${r1} ${r1} 0 ${big} 1 ${x1} ${y1} L${x2} ${y2} A${r0} ${r0} 0 ${big} 0 ${x3} ${y3}Z`;
}
function spOverview(v, items) {
  const T = v.size || items.reduce((a, i) => a + i.size, 0);
  if (!T) return "";
  // أكبر 9 عناصر بلون خاص، والباقي بيتجمعوا بـ«عناصر أخرى»
  const segs = items.slice(0, 9).map((it, n) => ({ ...it, color: SP_COLORS[n % SP_COLORS.length] }));
  const rest = T - segs.reduce((a, i) => a + i.size, 0);
  if (rest > T * 0.002) segs.push({ name: "عناصر أخرى", size: rest, color: "#5d6284", other: true });
  let a = 0, svg = "";
  segs.forEach((s) => {
    const span = (s.size / T) * Math.PI * 2;
    if (span > 0.004) {
      const gap = span > 0.03 ? 0.008 : 0;
      svg += `<path d="${spArc(84, 126, a + gap, a + span - gap)}" fill="${s.color}" ${s.dir ? `data-sp="${esc(s.deep || s.path)}"` : ""}><title>${esc(s.name)} — ${fmtSize(s.size)} (${spPcs(s.size, T)})</title></path>`;
    }
    a += span;
  });
  const fullName = (i) => esc(i.name) + (i.via && i.via.length ? `<span class="spvia"> › ${esc(i.via.join(" › "))}</span>` : "");
  const cards = segs.filter((s) => s.dir && s.kids && s.kids.length).slice(0, 6).map((s) => {
    const ks = s.kids.slice(0, 4);
    return `<div class="glass spcard" style="--c:${s.color}" data-sp="${esc(s.deep || s.path)}">
      <div class="sptop"><div class="t md" style="--h:${s.color}">${icon("folder")}</div>
        <div style="min-width:0;flex:1"><b class="ltr spnm">${s.protected ? icon("lock", "sm") + " " : ""}${fullName(s)}</b><span class="small">${spPcs(s.size, T)} من ${esc(v.crumbs[v.crumbs.length - 1].name)}</span></div>
        <button class="btn ghost sm" data-spopen="${esc(s.deep || s.path)}" title="إظهار في المستكشف">${icon("open", "sm")}</button></div>
      <div class="spsz">${fmtSize(s.size)}</div>
      <div class="spmini">${ks.map((k, j) => `<i style="width:${pct(k.size, s.size)}%;background:${spShade(s.color, 95 - j * 15)}"></i>`).join("")}</div>
      <div class="spks">${ks.map((k, j) => `<div data-sp="${esc(k.path)}"><span class="ltr"><span class="sev" style="background:${spShade(s.color, 95 - j * 15)}"></span> ${esc(k.name)}</span><b>${fmtSize(k.size)}</b></div>`).join("")}</div></div>`;
  }).join("");
  return `<div class="spdc ${cards ? "" : "solo"}">
    <div class="glass spdonut"><div class="spring"><svg viewBox="-135 -135 270 270">${svg}</svg>
      <div class="spcc"><b>${fmtSize(T)}</b><span class="small">${esc(v.crumbs[v.crumbs.length - 1].name)}</span></div></div>
      <div class="spleg">${segs.slice(0, 8).map((s) => `<div ${s.dir ? `data-sp="${esc(s.deep || s.path)}"` : ""}><span class="sev" style="background:${s.color}"></span><span class="ltr">${esc(s.name)}</span><b>${spPcs(s.size, T)}</b></div>`).join("")}</div></div>
    ${cards ? `<div class="spcards">${cards}</div>` : ""}
  </div>`;
}

function renderSpace() {
  const st = SP.status;
  if (st.phase === "scanning") {
    $("#spaceRun").disabled = true;
    $("#spaceBody").innerHTML = `<div class="glass empty"><div class="spin" style="margin:0 auto 14px;width:40px;height:40px"></div>
      <h3>جارٍ تحليل ${esc(st.root || "")}</h3><p class="small" style="margin-top:6px">${num(st.files_seen)} ملف في ${num(st.dirs_seen)} مجلد · ${fmtSize(st.bytes)}</p>
      <p class="small ltr" style="margin-top:4px">${esc(st.current || "")}</p><button class="btn ghost sm" style="margin-top:14px" id="spCancel">إلغاء</button></div>`;
    return;
  }
  $("#spaceRun").disabled = false;
  const v = SP.view;
  if (!v) {
    $("#spaceBody").innerHTML = `<div class="glass empty"><div class="t big" style="--h:#ffb547">${icon("pie", "lg")}</div><h3>اختر قرصاً أو مجلداً ثم اضغط «تحليل»</h3>
      <p class="small" style="margin-top:6px">يحسب البرنامج حجم كل مجلد ويعرضه بشكل مرئي، ويمكنك التنقل داخل المجلدات.</p></div>`;
    return;
  }
  const items = v.items.filter((i) => i.size > 0);
  const top = items.slice(0, 60);
  const cats = Object.entries(v.cats).sort((a, b) => b[1].size - a[1].size);
  const catTotal = cats.reduce((a, [, c]) => a + c.size, 0);
  const selSize = items.filter((i) => spSel.has(i.path)).reduce((a, i) => a + i.size, 0);
  $("#spaceBody").innerHTML = `
    <div class="crumbs">${v.crumbs.map((c, i) => `<span class="crumb ${i === v.crumbs.length - 1 ? "on" : ""}" data-sp="${esc(c.path)}">${esc(c.name)}</span>`).join(`<span class="small">‹</span>`)}
      <span class="small" style="margin-right:auto">${fmtSize(v.size)} · ${num(v.files)} ملف${SP.status.denied ? ` · ${num(SP.status.denied)} مجلد تعذّر الوصول إليه` : ""}</span></div>
    <div class="catbar">${cats.map(([k, c]) => `<i style="width:${pct(c.size, catTotal)}%;background:${CAT_COLOR[k]}" title="${CAT_AR[k]}: ${fmtSize(c.size)}"></i>`).join("")}</div>
    <div class="row" style="margin:8px 0 14px;gap:14px">${cats.map(([k, c]) => `<span class="small"><span class="sev" style="display:inline-block;background:${CAT_COLOR[k]}"></span> ${CAT_AR[k]} ${fmtSize(c.size)}</span>`).join("")}</div>
    ${spOverview(v, items)}
    <h3 class="sph">كل العناصر</h3>
    <div class="glass tbl splist">${items.slice(0, 200).map((i) => {
        const can = !i.protected;
        return `<div class="tr" ${i.dir ? `data-sp="${esc(i.path)}"` : ""} style="${i.dir ? "cursor:pointer" : ""}">
          ${can ? `<span class="cbx ${spSel.has(i.path) ? "on" : ""}" data-spsel="${esc(i.path)}"></span>` : `<span title="محمي">${icon("lock", "sm")}</span>`}
          <div class="thumb" style="color:${i.dir ? "var(--amber)" : CAT_COLOR[i.cat] || "var(--mut)"}">${icon(i.dir ? "folder" : CAT[i.cat]?.ic || "file", "sm")}</div>
          <div style="min-width:0"><div class="nm ltr" style="text-align:right">${esc(i.name)}</div><div class="sizebar" style="width:${Math.max(2, pct(i.size, v.size))}%"></div></div>
          <span class="small">${pct(i.size, v.size).toFixed(1)}%</span><b style="white-space:nowrap">${fmtSize(i.size)}</b>
          <button class="btn ghost sm" data-spopen="${esc(i.path)}" title="إظهار في المستكشف">${icon("open", "sm")}</button></div>`;
      }).join("")}${v.more ? `<div class="small" style="padding:10px 16px">و${num(v.more)} عنصر أصغر</div>` : ""}</div>
    ${spSel.size ? `<div class="glass selbar"><b>${num(spSel.size)}</b> عنصر محدد · <b class="gtext">${fmtSize(selSize)}</b>
      <button class="btn danger sm" id="spRecycle" style="margin-right:auto">${icon("trash", "sm")} نقل إلى سلة المحذوفات</button><button class="btn ghost sm" id="spClear">إلغاء التحديد</button></div>` : ""}
    <p class="small" style="margin-top:10px">${icon("lock", "sm")} مجلدات النظام والبرامج محمية ولا يمكن حذفها من هنا.</p>`;
}
$("#spaceBody").addEventListener("click", async (e) => {
  const t = e.target.closest("[data-spsel],[data-spopen],#spRecycle,#spClear,#spCancel,[data-sp]"); if (!t) return;
  if (t.id === "spCancel") return api("/api/space/cancel", {});
  if (t.id === "spClear") { spSel.clear(); return renderSpace(); }
  if (t.dataset.spsel) { e.stopPropagation(); spSel.has(t.dataset.spsel) ? spSel.delete(t.dataset.spsel) : spSel.add(t.dataset.spsel); return renderSpace(); }
  if (t.dataset.spopen) { e.stopPropagation(); return api("/api/open", { path: t.dataset.spopen, mode: "folder" }).catch((er) => toast(er.message, "x")); }
  if (t.id === "spRecycle") {
    const paths = [...spSel];
    const size = SP.view.items.filter((i) => spSel.has(i.path)).reduce((a, i) => a + i.size, 0);
    if (!(await confirmBox("نقل إلى سلة المحذوفات", `<p>سيتم نقل <b>${num(paths.length)}</b> عنصر (${fmtSize(size)}) إلى سلة المحذوفات.</p><p class="small">يمكن استعادتها من شاشة السجل. تأكد من أنها لا تخص برنامجاً تستخدمه.</p>`, "نقل إلى السلة", true))) return;
    try {
      const r = await api("/api/space/recycle", { paths });
      spSel.clear(); loadSpace(); refreshInfo();
      toast(r.failed.length ? `نجح ${num(r.done.length)}، وتعذّر ${num(r.failed.length)}: ${r.failed[0].error}` : `تم نقل ${num(r.done.length)} عنصر إلى سلة المحذوفات`, r.failed.length ? "x" : "check");
    } catch (er) { toast(er.message, "x"); }
    return;
  }
  if (t.dataset.sp) { spPath = t.dataset.sp; spSel.clear(); loadSpace(); }
});
SCREEN_HOOKS.space = loadSpace;

/* ================================================================ الضاغط */
let CP = null, cpTimer;
const cpOpt = { kinds: ["image", "video"], level: "medium", max_dim: 0, max_h: 0, folders: null };
const cpSel = new Set();
async function loadComp() {
  if (!cpOpt.folders) cpOpt.folders = S.info.roots.filter((r) => ["photo", "video", "desktop", "download"].includes(r.icon)).map((r) => r.path);
  try { CP = await api("/api/compress"); } catch { return; }
  renderComp();
  clearTimeout(cpTimer);
  const busy = ["finding", "compressing"].includes(CP.status.phase);
  $("#compDot").hidden = !(busy && CP.status.phase === "compressing");
  if (busy) cpTimer = setTimeout(loadComp, 600);
}
function renderComp() {
  const st = CP.status, ff = S.info.features.ffmpeg;
  const places = [...new Set([...S.info.roots.filter((r) => r.kind === "folder").map((r) => r.path), ...cpOpt.folders])];
  const label = (p) => S.info.roots.find((r) => r.path === p)?.label || baseName(p) || p;
  const est = (x) => x.size * (1 - ({ image: { high: .7, medium: .5, small: .35 }, video: { high: .6, medium: .4, small: .25 } }[x.kind][cpOpt.level]));
  let body = `
    <div class="glass card" style="margin-bottom:16px">
      <div class="setrow" style="padding:6px 0 12px"><div class="grow"><b>مواقع البحث</b></div>
        <div class="opts">${places.map((p) => `<span class="chip ${cpOpt.folders.includes(p) ? "on" : ""}" data-cpf="${esc(p)}">${esc(label(p))}</span>`).join("")}<span class="chip" id="cpAdd">${icon("plus", "sm")} مجلد</span></div></div>
      <div class="setrow" style="padding:12px 0"><div class="grow"><b>نوع الملفات</b></div>
        <div class="opts"><span class="chip ${cpOpt.kinds.includes("image") ? "on" : ""}" data-cpk="image">${icon("photo", "sm")} الصور (أكبر من 1 م.ب)</span>
        <span class="chip ${cpOpt.kinds.includes("video") ? "on" : ""}" data-cpk="video">${icon("video", "sm")} الفيديو (أكبر من 50 م.ب)</span></div></div>
      <div class="setrow" style="padding:12px 0"><div class="grow"><b>مستوى الضغط</b><span class="small">كلما زاد الضغط صغر الحجم وانخفضت الجودة قليلاً</span></div>
        <div class="seg">${[["high", "جودة عالية"], ["medium", "متوازن"], ["small", "أصغر حجم"]].map(([k, l]) => `<button class="${cpOpt.level === k ? "on" : ""}" data-cpl="${k}">${l}</button>`).join("")}</div></div>
      <div class="setrow" style="padding:12px 0 4px;border:none"><div class="grow"><b>تصغير الأبعاد</b><span class="small">اختياري. يقلل الحجم بشكل كبير</span></div>
        <span class="small">الصور</span><select class="input" id="cpDim">${[[0, "الأصلية"], [3840, "4K (3840)"], [2560, "2560"], [1920, "Full HD (1920)"]].map(([v, l]) => `<option value="${v}" ${cpOpt.max_dim == v ? "selected" : ""}>${l}</option>`).join("")}</select>
        <span class="small">الفيديو</span><select class="input" id="cpH">${[[0, "الأصلية"], [1080, "1080p"], [720, "720p"]].map(([v, l]) => `<option value="${v}" ${cpOpt.max_h == v ? "selected" : ""}>${l}</option>`).join("")}</select></div>
      <div class="row" style="margin-top:12px"><button class="btn" id="cpFind" ${["finding", "compressing"].includes(st.phase) ? "disabled" : ""}>${icon("search", "sm")} البحث عن الملفات</button>
        ${ff ? "" : `<span class="small" style="color:var(--amber)">ضغط الفيديو غير متاح: أداة ffmpeg غير موجودة</span>`}</div>
    </div>`;
  if (st.phase === "finding") body += loadingBox(`جارٍ البحث... ${num(st.files_seen || 0)} ملف`);
  else if (st.phase === "compressing") {
    const p = st.total ? ((st.done + (st.frac || 0)) / st.total) * 100 : 0;
    body += `<div class="glass card"><div class="row"><div class="spin"></div><div class="grow"><b>جارٍ الضغط ${num(st.done + 1)} من ${num(st.total)}</b>
      <div class="small ltr" style="text-align:right">${esc(baseName(st.current || ""))}</div></div><b class="gtext">وفّرت ${fmtSize(st.saved)}</b>
      <button class="btn ghost sm" id="cpCancel">إيقاف</button></div><div class="meter big"><i style="width:${p.toFixed(1)}%"></i></div></div>`;
  } else if (CP.found) {
    if (st.phase === "done" && CP.results.length) {
      const ok = CP.results.filter((r) => r.status === "ok"), sk = CP.results.filter((r) => r.status === "skip"), er = CP.results.filter((r) => r.status === "error");
      body += `<div class="note">${icon("sparkles")}<div class="grow">تم ضغط ${num(ok.length)} ملف ووفّرت <b>${fmtSize(st.saved)}</b>.${sk.length ? ` ${num(sk.length)} ملف تُرك كما هو لأن التوفير كان ضئيلاً.` : ""}${er.length ? ` تعذّر ضغط ${num(er.length)}: ${esc(er[0].error)}` : ""} الأصول في سلة المحذوفات ويمكن استعادتها من السجل.</div></div>`;
    }
    const list = CP.found;
    if (!list.length) body += `<div class="glass empty"><div class="big">✨</div><h3>لا توجد ملفات كبيرة تحتاج إلى ضغط</h3></div>`;
    else {
      const sel = list.filter((x) => cpSel.has(x.path));
      const selSize = sel.reduce((a, x) => a + x.size, 0), selEst = sel.reduce((a, x) => a + est(x), 0);
      body += `<div class="secttl"><h3>${num(list.length)} ملف قابل للضغط</h3><div class="row">
          <button class="btn ghost sm" id="cpAll">${cpSel.size === list.length ? "إلغاء تحديد الكل" : "تحديد الكل"}</button>
          <button class="btn sm" id="cpRun" ${cpSel.size ? "" : "disabled"}>${icon("compress", "sm")} ضغط ${num(cpSel.size)} ملف${cpSel.size ? ` — توفير متوقع ~${fmtSize(selEst)}` : ""}</button></div></div>
        <div class="glass tbl">${list.slice(0, 300).map((x) => {
          const disabled = x.kind === "video" && !ff;
          return `<div class="tr ${disabled ? "dim" : ""}">${disabled ? "<span></span>" : `<span class="cbx ${cpSel.has(x.path) ? "on" : ""}" data-cps="${esc(x.path)}"></span>`}
          <div class="thumb" style="background-image:url('${thumbUrl(x.path)}')"></div>
          <div style="min-width:0"><div class="nm ltr" style="text-align:right">${esc(baseName(x.path))}</div><div class="pth ltr" title="${esc(x.path)}">${esc(shortDir(x.path))}</div></div>
          <span class="small" style="white-space:nowrap">~${fmtSize(x.size - est(x))} بعد الضغط</span><b style="white-space:nowrap">${fmtSize(x.size)}</b></div>`;
        }).join("")}</div>`;
    }
  } else body += `<div class="glass empty"><div class="t big" style="--h:#ffb547">${icon("compress", "lg")}</div><h3>حدد المواقع ثم اضغط «البحث عن الملفات»</h3>
    <p class="small" style="margin-top:6px">تُعرض الملفات مرتبة من الأكبر، مع التوفير المتوقع لكل منها.</p></div>`;
  $("#compBody").innerHTML = body;
}
$("#compBody").addEventListener("click", async (e) => {
  const t = e.target.closest("[data-cpf],[data-cpk],[data-cpl],[data-cps],#cpAdd,#cpFind,#cpRun,#cpAll,#cpCancel"); if (!t) return;
  if (t.dataset.cpf) { const p = t.dataset.cpf; cpOpt.folders = cpOpt.folders.includes(p) ? cpOpt.folders.filter((x) => x !== p) : [...cpOpt.folders, p]; return renderComp(); }
  if (t.dataset.cpk) { const k = t.dataset.cpk; cpOpt.kinds = cpOpt.kinds.includes(k) ? cpOpt.kinds.filter((x) => x !== k) : [...cpOpt.kinds, k]; return renderComp(); }
  if (t.dataset.cpl) { cpOpt.level = t.dataset.cpl; return renderComp(); }
  if (t.dataset.cps) { cpSel.has(t.dataset.cps) ? cpSel.delete(t.dataset.cps) : cpSel.add(t.dataset.cps); return renderComp(); }
  if (t.id === "cpAdd") return addFolder((p) => { if (!cpOpt.folders.includes(p)) cpOpt.folders.push(p); renderComp(); });
  if (t.id === "cpAll") { const all = CP.found.filter((x) => x.kind === "image" || S.info.features.ffmpeg); if (cpSel.size === all.length) cpSel.clear(); else all.forEach((x) => cpSel.add(x.path)); return renderComp(); }
  if (t.id === "cpCancel") return api("/api/compress/cancel", {});
  if (t.id === "cpFind") {
    if (!cpOpt.folders.length || !cpOpt.kinds.length) return toast("حدد موقعاً ونوع ملفات واحداً على الأقل", "x");
    try { await api("/api/compress/find", cpOpt); cpSel.clear(); loadComp(); } catch (er) { toast(er.message, "x"); }
    return;
  }
  if (t.id === "cpRun") {
    const vids = CP.found.filter((x) => cpSel.has(x.path) && x.kind === "video").length;
    if (!(await confirmBox("ضغط الملفات", `<p>سيتم ضغط <b>${num(cpSel.size)}</b> ملف بمستوى «${{ high: "جودة عالية", medium: "متوازن", small: "أصغر حجم" }[cpOpt.level]}».</p>
      <p class="small">تحل النسخة المضغوطة محل الأصل في الموقع نفسه، ويُنقل الأصل إلى سلة المحذوفات لإمكانية استعادته. إذا كان التوفير ضئيلاً يُترك الملف كما هو.${vids ? " ضغط الفيديو قد يستغرق عدة دقائق لكل مقطع." : ""}</p>`, "بدء الضغط"))) return;
    try { await api("/api/compress/run", { paths: [...cpSel], level: cpOpt.level, max_dim: cpOpt.max_dim, max_h: cpOpt.max_h }); cpSel.clear(); loadComp(); } catch (er) { toast(er.message, "x"); }
  }
});
$("#compBody").addEventListener("change", (e) => {
  if (e.target.id === "cpDim") cpOpt.max_dim = +e.target.value;
  if (e.target.id === "cpH") cpOpt.max_h = +e.target.value;
});
SCREEN_HOOKS.compress = loadComp;

/* ================================================================ منظم الملفات */
const og = { folder: null, mode: "type", recent: true, plan: null, last: null };
async function loadOrg() {
  if (!og.folder) og.folder = S.info.roots.find((r) => r.icon === "download")?.path || S.info.roots.find((r) => r.kind === "folder")?.path;
  renderOrg();
  try { og.plan = await api("/api/organize/plan", { folder: og.folder, mode: og.mode, min_age: og.recent ? 86400 : 0 }); } catch (e) { og.plan = { error: e.message }; }
  renderOrg();
}
function renderOrg() {
  const places = S.info.roots.filter((r) => r.kind === "folder");
  const custom = places.some((r) => r.path === og.folder) ? [] : [{ path: og.folder, label: baseName(og.folder) }];
  const p = og.plan;
  let body = `<div class="glass card" style="margin-bottom:16px">
    <div class="setrow" style="padding:6px 0 12px"><div class="grow"><b>المجلد</b><span class="small ltr" style="text-align:right">${esc(og.folder || "")}</span></div>
      <div class="opts">${[...places, ...custom].map((r) => `<span class="chip ${r.path === og.folder ? "on" : ""}" data-ogf="${esc(r.path)}">${esc(r.label)}</span>`).join("")}<span class="chip" id="ogAdd">${icon("plus", "sm")} مجلد</span></div></div>
    <div class="setrow" style="padding:12px 0"><div class="grow"><b>طريقة الترتيب</b></div>
      <div class="seg">${[["type", "حسب النوع"], ["date", "حسب التاريخ"], ["type_date", "النوع ثم السنة"]].map(([k, l]) => `<button class="${og.mode === k ? "on" : ""}" data-ogm="${k}">${l}</button>`).join("")}</div></div>
    <div class="setrow" style="padding:12px 0 4px;border:none"><div class="grow"><b>تجاهل الملفات الحديثة</b><span class="small">عدم نقل الملفات التي أُنشئت أو عُدّلت خلال آخر 24 ساعة</span></div>
      <span class="switch ${og.recent ? "on" : ""}" id="ogRecent"></span></div></div>`;
  if (og.last) body += `<div class="note">${icon("check")}<div class="grow">تم ترتيب ${num(og.last.done)} ملف.${og.last.failed.length ? ` تعذّر نقل ${num(og.last.failed.length)}.` : ""}</div><button class="btn ghost sm" id="ogUndo">${icon("undo", "sm")} تراجع</button></div>`;
  if (!p) body += loadingBox("جارٍ تجهيز المعاينة...");
  else if (p.error) body += `<div class="glass empty small">${esc(p.error)}</div>`;
  else if (!p.total) body += `<div class="glass empty"><div class="big">✨</div><h3>المجلد مرتب</h3><p class="small" style="margin-top:6px">لا توجد ملفات تحتاج إلى نقل في هذا المجلد.</p></div>`;
  else {
    body += `<div class="secttl"><h3>معاينة: سيتم نقل ${num(p.total)} ملف إلى ${num(p.summary.length)} مجلد</h3>
      <button class="btn" id="ogApply">${icon("organize", "sm")} ترتيب الآن</button></div>
      <div class="ogcards">${p.summary.map((s) => `<div class="glass ogc">${icon("folder")}<div style="min-width:0"><b>${esc(s.sub.replace(/\\/g, " ‹ "))}</b><span class="small">${num(s.count)} ملف · ${fmtSize(s.size)}</span></div></div>`).join("")}</div>
      <div class="glass tbl" style="margin-top:14px">${p.moves.slice(0, 150).map((m) => `<div class="tr" style="grid-template-columns:48px minmax(0,1fr) auto auto">
        <div class="thumb">${icon(CAT[catOf(m.name)]?.ic || "file", "sm")}</div><div class="nm ltr" style="text-align:right">${esc(m.name)}</div>
        <span class="small">← ${esc(m.sub.replace(/\\/g, " ‹ "))}</span><span class="small">${fmtSize(m.size)}</span></div>`).join("")}
        ${p.total > 150 ? `<div class="small" style="padding:10px 16px">و${num(p.total - 150)} ملف آخر</div>` : ""}</div>`;
  }
  $("#orgBody").innerHTML = body;
}
$("#orgBody").addEventListener("click", async (e) => {
  const t = e.target.closest("[data-ogf],[data-ogm],#ogAdd,#ogRecent,#ogApply,#ogUndo"); if (!t) return;
  if (t.dataset.ogf) { og.folder = t.dataset.ogf; og.plan = null; return loadOrg(); }
  if (t.dataset.ogm) { og.mode = t.dataset.ogm; og.plan = null; return loadOrg(); }
  if (t.id === "ogRecent") { og.recent = !og.recent; og.plan = null; return loadOrg(); }
  if (t.id === "ogAdd") return addFolder((p) => { og.folder = p; og.plan = null; loadOrg(); });
  if (t.id === "ogApply") {
    if (!(await confirmBox("ترتيب المجلد", `<p>سيتم نقل <b>${num(og.plan.total)}</b> ملف إلى مجلدات فرعية داخل «${esc(baseName(og.folder))}».</p><p class="small">يمكنك التراجع عن الترتيب بالكامل بنقرة واحدة، أو استعادة أي ملف من شاشة السجل.</p>`, "ترتيب"))) return;
    try { og.last = await api("/api/organize/apply", { folder: og.folder, mode: og.mode, min_age: og.recent ? 86400 : 0 }); toast(`تم ترتيب ${num(og.last.done)} ملف`, "organize"); refreshInfo(); }
    catch (er) { toast(er.message, "x"); }
    og.plan = null; return loadOrg();
  }
  if (t.id === "ogUndo") {
    try { const r = await api("/api/organize/undo", { batch: og.last.batch }); toast(`تمت إعادة ${num(r.restored)} ملف إلى مكانه`, "undo"); og.last = null; }
    catch (er) { toast(er.message, "x"); }
    og.plan = null; return loadOrg();
  }
});
SCREEN_HOOKS.organize = loadOrg;
