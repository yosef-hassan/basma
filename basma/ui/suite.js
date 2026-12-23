"use strict";
/* إضافات 1.4: الاتصالات، أجهزة الشبكة، الذواكر، درع الفدية، كلمات المرور، ما تغيّر، النسخ الاحتياطي */

/* كل شاشة: تحميل دوري ما دامت مفتوحة، ورسم بس إذا تغيّر المحتوى (لحتى ما ينمسح اللي عم ينكتب) */
function suite(id, url, draw, every = 4000) {
  const x = { data: null, timer: null, html: "", every };
  x.load = async () => {
    clearTimeout(x.timer);
    try { x.data = await api(url); x.draw(); } catch (e) { if (!x.data) x.set(`<div class="glass empty">${esc(e.message)}</div>`); }
    clearTimeout(x.timer);
    if (S.screen === id) x.timer = setTimeout(x.load, typeof x.every === "function" ? x.every(x.data || {}) : x.every);
  };
  x.set = (h) => { if (h !== x.html) { x.html = h; $(`#${id}Body`).innerHTML = h; } };
  x.draw = () => { if (x.data) x.set(draw(x.data)); };
  /* فعل: بيعطّل الزر، بيبين الخطأ، وبيرجع يحمّل */
  x.act = async (btn, path, body, ok) => {
    if (btn) btn.disabled = true;
    try { const r = await api(path, body || {}); if (ok) toast(typeof ok === "function" ? ok(r) : ok); return r; }
    catch (e) { toast(e.message, "x"); return null; }
    finally { if (btn) btn.disabled = false; x.html = ""; await x.load(); }
  };
  SCREEN_HOOKS[id] = () => { x.html = ""; if (!x.data) x.set(loadingBox("جارٍ التحميل...")); else x.draw(); x.load(); };
  return x;
}
const suRow = (ic, h, b, s, end = "") => `<div class="setrow">${tile(ic, h)}<div class="grow minw"><b class="ell">${b}</b>${s ? `<span class="small">${s}</span>` : ""}</div>${end}</div>`;
const suNote = (k, ic, t, end = "") => `<div class="note ${k}">${icon(ic)}<div class="grow">${t}</div>${end}</div>`;
const suTag = (t, k = "") => `<span class="tag ${k}">${t}</span>`;
const suBtn = (t, at, cls = "") => `<button class="btn ghost sm ${cls}" ${at}>${t}</button>`;
const bdi = (s) => `<bdi>${esc(s)}</bdi>`;
const plural = (n, one, two, few, many) => n === 1 ? one : n === 2 ? two : n >= 3 && n <= 10 ? `${num(n)} ${few}` : `${num(n)} ${many}`;
async function askPath(title, exe) {
  if (!S.info.features.window) {
    if (!(await confirmBox(title, `<p>أدخل المسار:</p><input class="input ltr" id="manualPath" style="width:100%">`, "متابعة"))) return null;
    return $("#manualPath").value.trim() || null;
  }
  try { return (await api(exe ? "/api/pick_exe" : "/api/pick_folder", {})).path || null; } catch (e) { toast(e.message, "x"); return null; }
}

/* ================================================================ مراقب الاتصالات */
const spd = (b) => `<bdi>${b * 8 >= 1e6 ? (b * 8 / 1e6).toFixed(1) + " Mbps" : (b * 8 / 1e3).toFixed(0) + " Kbps"}</bdi>`;
const durT = (s) => s < 3600 ? plural(Math.max(1, Math.round(s / 60)), "دقيقة واحدة", "دقيقتين", "دقائق", "دقيقة") : plural(Math.round(s / 3600), "ساعة واحدة", "ساعتين", "ساعات", "ساعة");
const flow = (k, v, max, rate) => `<div class="flow ${k}" title="${k === "dn" ? "التنزيل" : "الرفع"}">${icon(k === "dn" ? "arrdn" : "arrup", "sm")}<b>${v ? fmtSize(v) : "—"}</b>
  <span class="fbar"><i style="width:${v ? Math.max(2, v / max * 100).toFixed(1) : 0}%"></i></span><span class="frate">${rate >= 125 ? spd(rate) : ""}</span></div>`;
const NM = suite("conn", "/api/conn", (d) => {
  const M = d.meter, live = d.apps.filter((a) => a.conns), blk = d.apps.filter((a) => a.blocked), odd = live.filter((a) => a.unsigned && !a.blocked);
  const has = M.on || M.down + M.up > 0, all = [...d.apps, ...d.idle], max = Math.max(1, ...all.map((a) => Math.max(a.down, a.up)));
  const row = (a) => `<div class="arow extrow cnrow">${appIcon({ ...a, id: "net|" + a.id })}<div class="cnm minw"><b class="ell" title="${esc(a.path || "")}">${esc(a.name)}</b>
      <span class="small ell">${a.missing ? "تغيّر مسار البرنامج، فلم يعد المنع يشمله" : a.conns ? plural(a.conns, "اتصال واحد", "اتصالان", "اتصالات", "اتصالاً") : "غير متصل"}</span>
      ${a.unsigned ? suTag("دون توقيع رقمي", "warn") : ""}</div>
      ${has ? `<div class="flows">${flow("dn", a.down, max, a.rate?.[0])}${flow("up", a.up, max, a.rate?.[1])}</div>` : `<div class="grow"></div>`}
      <div class="cnact">${a.blocked ? suTag("ممنوع", "bad") + suBtn("السماح", `data-cnoff="${esc(a.path)}"`) : a.can ? suBtn("منع", `data-cnon="${esc(a.path)}"`) : a.win ? `<span class="small">من ويندوز</span>` : ""}</div></div>`;
  const kp = (l, v, k) => `<div class="glass kpi4"><div class="l"><span>${l}</span>${k ? `<span class="fic ${k}">${icon(k === "dn" ? "arrdn" : "arrup", "sm")}</span>` : ""}</div><b>${v}</b></div>`;
  const ask = M.on ? "" : `<div class="glass" style="margin-bottom:18px"><div class="setrow">${tile("activity", "#22d3ee")}<div class="grow"><b>${has ? "قياس التنزيل والرفع متوقف" : "اعرف كم ينزّل كل برنامج ويرفع"}</b>
      <span class="small">${M.error ? `<span class="neg">${esc(M.error)}</span>` : "يعدّ بصمة حجم البيانات لحظياً دون قراءة محتواها. يطلب ويندوز موافقة المسؤول، ويتوقف القياس عند إغلاق بصمة"}</span></div>
      ${M.starting ? `<span class="small"><span class="spin xs"></span> جارٍ البدء...</span>` : `<button class="btn sm" data-cnmeter="1">بدء القياس</button>`}</div></div>`;
  return `${d.fw ? "" : suNote("warn", "alert", "جدار حماية ويندوز متوقف، فلن يعمل المنع. فعّله من شاشة «الأمان».")}
    ${odd.length ? suNote("warn", "alert", `${odd.map((a) => `<b>${esc(a.name)}</b>`).join("، ")}: ${odd.length === 1 ? "برنامج متصل دون توقيع رقمي" : "برامج متصلة دون توقيع رقمي"}. لا يعني ذلك أنه ضار، لكن راجعه إذا لم تكن تعرفه.`) : ""}
    <div class="kpis4">${kp("التنزيل الآن", d.rate ? spd(d.rate.down) : "—", "dn")}${kp("الرفع الآن", d.rate ? spd(d.rate.up) : "—", "up")}
      ${has ? kp("إجمالي التنزيل", fmtSize(M.down), "dn") + kp("إجمالي الرفع", fmtSize(M.up), "up") : kp("برامج متصلة", num(live.length)) + kp("برامج ممنوعة", num(blk.length))}</div>
    ${ask}
    ${blk.length ? `<div class="secttl"><h3>برامج ممنوعة من الاتصال</h3></div><div class="glass alist" style="margin-bottom:18px">${blk.map(row).join("")}</div>` : ""}
    <div class="secttl"><h3>متصلة الآن (${num(live.length)})</h3>${has ? `<span class="legend"><span class="dn">التنزيل</span><span class="up">الرفع</span></span>` : ""}</div>
    <div class="glass alist">${live.filter((a) => !a.blocked).map(row).join("") || `<div class="empty" style="padding:30px">لا يوجد برنامج متصل الآن</div>`}</div>
    ${d.idle.length ? `<div class="secttl" style="margin-top:18px"><h3>برامج أخرى استخدمت الإنترنت</h3></div><div class="glass alist">${d.idle.map((a) => row({ ...a, conns: 0 })).join("")}</div>` : ""}
    <p class="small" style="margin-top:12px">${has ? `الأرقام من آخر 24 ساعة، وتشمل مدة القياس فقط: ${durT(M.secs)}. لا يُحسب الاتصال داخل الشبكة المحلية. ` : ""}${M.on ? `<a data-cnmeter="" style="cursor:pointer;color:var(--a2)">إيقاف القياس</a> · ` : ""}يتطلب المنع والسماح موافقة المسؤول.</p>`;
}, (d) => d.meter?.on || d.meter?.starting ? 1500 : 3000);
$("#connBody").addEventListener("click", async (e) => {
  const m = e.target.closest("[data-cnmeter]"); if (m) return NM.act(m.tagName === "BUTTON" ? m : null, "/api/conn/measure", { on: !!m.dataset.cnmeter }, m.dataset.cnmeter ? null : "توقف القياس");
  const on = e.target.closest("[data-cnon]"), off = e.target.closest("[data-cnoff]"), b = on || off; if (!b) return;
  const path = on ? on.dataset.cnon : off.dataset.cnoff, a = NM.data.apps.find((x) => x.path === path);
  if (on && !(await confirmBox(`منع «${a.name}» من الاتصال؟`, `<p>لن يتمكن من استخدام الإنترنت، وقد تتوقف بعض ميزاته وتحديثاته. يمكنك السماح له في أي وقت.</p>
    <p class="small">إذا تغيّر مسار البرنامج بعد تحديثه، فستحتاج إلى منعه من جديد.</p>`, "منع", true))) return;
  NM.act(b, "/api/conn/block", { path, on: !!on }, on ? "مُنع البرنامج من الاتصال" : "سُمح للبرنامج بالاتصال");
});

/* ================================================================ الأجهزة على الشبكة */
const LN_IC = { router: "net", phone: "phone", tv: "screen", printer: "printer", pc: "desktop", other: "chip" };
const lnName = (d, me) => d.label || d.name || (d.kind === "router" ? "الراوتر" : d.random ? "هاتف أو جهاز محمول" : d.vendor ? `جهاز ${d.vendor}` : "جهاز غير معروف");
const LN = suite("lan", "/api/lan", (d) => {
  $("#lanGo").disabled = d.busy;
  const fresh = d.devices.filter((x) => !x.known), c = $("#cntLan"); c.hidden = !fresh.length; c.textContent = fresh.length;
  if (d.busy && !d.scan) return loadingBox("جارٍ البحث عن الأجهزة. يستغرق ذلك أقل من دقيقة...");
  if (!d.scan) return `${d.error ? suNote("warn", "alert", esc(d.error)) : ""}<div class="glass empty"><span class="t big" style="--h:#22d3ee">${icon("lan")}</span><h3>اعرف من يستخدم شبكتك</h3>
    <p class="small" style="margin-top:8px">يبحث بصمة عن الأجهزة المتصلة بالراوتر نفسه، ويتذكرها ليميّز الجديد منها. استخدمه على شبكتك فقط.</p></div>`;
  const row = (x) => `<div class="arow extrow">${tile(LN_IC[x.kind], x.known ? "#22d3ee" : "#ffb547")}<div class="grow minw"><b class="ell">${esc(lnName(x))}</b>
      <span class="small ell"><bdi>${esc(x.ip)}</bdi>${x.vendor && !lnName(x).includes(x.vendor) ? ` · ${bdi(x.vendor)}` : ""}${x.random ? " · يخفي عنوانه الحقيقي" : ""} · ${x.here ? `ظهر أول مرة ${ago(x.first)}` : `آخر ظهور ${ago(x.last)}`}</span></div>
      ${x.kind === "router" ? suTag("الراوتر") : ""}${x.known ? "" : suTag("جديد", "warn") + suBtn("أعرفه", `data-lnk="${x.mac}"`)}${suBtn("تسمية", `data-lnn="${x.mac}"`)}${x.here ? "" : suBtn("إزالة", `data-lnf="${x.mac}"`)}</div>`;
  const here = d.devices.filter((x) => x.here), away = d.devices.filter((x) => !x.here);
  return `${d.busy ? `<div class="note"><span class="spin sm"></span><div class="grow">جارٍ البحث عن الأجهزة...</div></div>` : d.error ? suNote("warn", "alert", esc(d.error)) : fresh.length ? suNote("warn", "alert", `${plural(fresh.length, "جهاز جديد", "جهازان جديدان", "أجهزة جديدة", "جهازاً جديداً")} على شبكتك. إذا لم تكن تعرفه، فغيّر كلمة مرور Wi-Fi من إعدادات الراوتر.`) : suNote("good", "check", "كل الأجهزة على شبكتك معروفة.")}
    <div class="glass" style="margin-bottom:16px"><div class="setrow">${tile("bell", d.watch ? "#34e3a1" : "#8a8fb0")}<div class="grow"><b>إشعار عند انضمام جهاز جديد</b><span class="small">يفحص هذه الشبكة وحدها كل 10 دقائق ما دام بصمة يعمل. فعّله على شبكتك فقط</span></div><span class="switch ${d.watch ? "on" : ""}" data-lnw></span></div></div>
    <div class="secttl"><h3>متصلة الآن (${num(here.length + 1)})</h3><span class="small">آخر فحص ${ago(d.scan)}</span></div>
    <div class="glass alist"><div class="arow">${tile("desktop", "#34e3a1")}<div class="grow minw"><b>هذا الجهاز</b><span class="small"><bdi>${esc(d.me.ip)}</bdi></span></div>${suTag("جهازك", "good")}</div>${here.map(row).join("")}</div>
    ${away.length ? `<div class="secttl" style="margin-top:18px"><h3>غير متصلة الآن</h3></div><div class="glass alist">${away.map(row).join("")}</div>` : ""}
    <p class="small" style="margin-top:12px">تغيّر بعض الهواتف عنوانها أحياناً، فتظهر كأنها أجهزة جديدة. قد لا يظهر جهاز في وضع السكون.</p>`;
}, (d) => d.busy ? 1000 : 8000);
$("#lanGo").addEventListener("click", (e) => LN.act(e.currentTarget, "/api/lan/scan"));
$("#lanBody").addEventListener("click", async (e) => {
  const g = (k) => e.target.closest(`[data-${k}]`);
  if (g("lnw")) return LN.act(null, "/api/lan/watch", { on: !LN.data.watch });
  if (g("lnk")) return LN.act(g("lnk"), "/api/lan/label", { mac: g("lnk").dataset.lnk, known: true });
  if (g("lnf")) return LN.act(g("lnf"), "/api/lan/label", { mac: g("lnf").dataset.lnf, forget: true });
  if (g("lnn")) {
    const x = LN.data.devices.find((d) => d.mac === g("lnn").dataset.lnn);
    if (await confirmBox("تسمية الجهاز", `<input class="input" id="lnName" maxlength="40" style="width:100%" value="${esc(x.label || x.name)}" placeholder="هاتف أحمد">`, "حفظ")) LN.act(null, "/api/lan/label", { mac: x.mac, name: $("#lnName").value });
  }
});

/* ================================================================ الذواكر الخارجية */
const US = suite("usb", "/api/usb", (d) => {
  const n = d.drives.reduce((a, x) => a + (x.res ? x.res.bad.length + x.res.threats.length : 0), 0), c = $("#cntUsb"); c.hidden = !n; c.textContent = n;
  const card = (x) => {
    const r = x.res, clean = r && !r.bad.length && !r.threats.length && !r.hidden.length && !r.stopped;
    return `<div class="glass subl" style="margin-bottom:16px"><div class="suhead">${tile("usb", r ? (clean ? "#34e3a1" : r.bad.length || r.threats.length ? "#ff5d73" : "#ffb547") : "#a78bfa")}
      <div class="grow minw"><b class="ell">${esc(x.name || "ذاكرة خارجية")} <bdi>(${x.id})</bdi></b><span class="small">${fmtSize(x.free)} متاحة من ${fmtSize(x.size)}</span></div>
      ${x.job ? `<span class="small"><span class="spin xs"></span> ${{ look: "جارٍ البحث عن الحيل المعروفة", files: "جارٍ فحص البرامج", full: "جارٍ الفحص الكامل" }[x.job]}...</span>${x.job === "look" ? "" : suBtn("إيقاف", `data-uss="${x.id}"`)}` : `${suBtn("فحص سريع", `data-usq="${x.id}"`)}${d.defender ? suBtn("فحص كامل", `data-usf="${x.id}"`) : ""}`}</div>
      ${!r ? `<div class="setrow small">لم تُفحص منذ توصيلها</div>` : `
      ${r.threats.length ? suRow("bug", "#ff5d73", "اكتشف Microsoft Defender تهديداً", r.threats.map(bdi).join("، "), suBtn("عرض في الأمان", `data-goto="security"`)) : ""}
      ${r.bad.map((b) => suRow("alert", "#ff5d73", bdi(baseName(b.path)), esc(b.why), suBtn("نقل إلى الحجر", `data-usb="${esc(b.path)}" data-d="${x.id}"`))).join("")}
      ${r.hidden.length ? suRow("eye", "#ffb547", plural(r.hidden.length, "عنصر مخفي واحد", "عنصران مخفيان", "عناصر مخفية", "عنصراً مخفياً"), r.hidden.slice(0, 5).map((h) => h.blank ? "مجلد دون اسم" : bdi(baseName(h.path))).join("، ") + (r.hidden.length > 5 ? ` و${num(r.hidden.length - 5)} غيرها` : ""), suBtn("إظهارها", `data-ush="${x.id}"`)) : ""}
      ${clean ? `<div class="setrow">${icon("check")}<div class="grow">لم يُعثر على اختصارات مزيفة أو ملفات مخفية${r.full ? "، ولم يكتشف Defender أي تهديد" : r.checked ? `، وفُحصت البرامج الظاهرة (${num(r.checked)})` : ""}.</div><span class="small">${ago(r.ts)}</span></div>` : ""}
      ${r.stopped ? `<div class="setrow small">أُوقف الفحص قبل اكتماله</div>` : ""}${r.errors ? `<div class="setrow small">تعذّر فحص ${plural(r.errors, "عنصر واحد", "عنصرين", "عناصر", "عنصراً")}</div>` : ""}`}</div>`;
  };
  return `${d.drives.map(card).join("") || `<div class="glass empty" style="margin-bottom:16px"><span class="t big" style="--h:#a78bfa">${icon("usb")}</span><h3>لا توجد ذاكرة خارجية موصولة</h3><p class="small" style="margin-top:8px">صِل ذاكرة ليفحصها بصمة ويعرض النتيجة هنا.</p></div>`}
    <div class="glass"><div class="setrow">${tile("shield", d.on ? "#34e3a1" : "#8a8fb0")}<div class="grow"><b>الفحص عند التوصيل</b><span class="small">يعمل ما دام بصمة قيد التشغيل${d.bg ? "، ولو كانت نافذته مغلقة" : ". لتشغيله دائماً، فعّل العمل في الخلفية من الإعدادات"}</span></div><span class="switch ${d.on ? "on" : ""}" data-uson></span></div></div>
    ${d.quarantine.length ? `<div class="secttl" style="margin-top:18px"><h3>الحجر</h3><span class="small">ملفات معزولة لا يمكن تشغيلها</span></div><div class="glass">${d.quarantine.map((q) => suRow("lock", "#8a8fb0", bdi(q.name), `نُقل ${ago(q.ts)} من <bdi>${esc(dirName(q.path) || q.path)}</bdi>`, suBtn("إرجاع", `data-uqr="${q.id}"`) + suBtn("حذف", `data-uqd="${q.id}"`, "dangtxt"))).join("")}</div>` : ""}`;
}, (d) => (d.drives || []).some((x) => x.job) ? 1000 : 3000);
$("#usbBody").addEventListener("click", async (e) => {
  const g = (k) => e.target.closest(`[data-${k}]`), t = g("goto");
  if (t) return go(t.dataset.goto);
  if (g("uson")) { const on = !US.data.on; S.settings.usb_guard = on; return US.act(null, "/api/usb/set", { on }); }
  if (g("usq")) return US.act(g("usq"), "/api/usb/scan", { id: g("usq").dataset.usq });
  if (g("usf")) return US.act(g("usf"), "/api/usb/scan", { id: g("usf").dataset.usf, full: true });
  if (g("uss")) return US.act(g("uss"), "/api/usb/stop", { id: g("uss").dataset.uss });
  if (g("usb")) return US.act(g("usb"), "/api/usb/quarantine", { id: g("usb").dataset.d, paths: [g("usb").dataset.usb] }, (r) => r.failed ? "تعذّر نقل الملف. قد تكون الذاكرة محمية من الكتابة" : "نُقل الملف إلى الحجر");
  if (g("ush")) {
    const id = g("ush").dataset.ush, h = US.data.drives.find((x) => x.id === id).res.hidden;
    if (!(await confirmBox("إظهار العناصر المخفية؟", `<div class="small" style="max-height:180px;overflow:auto">${h.map((x) => `<div class="ell">${x.blank ? "مجلد دون اسم" : bdi(baseName(x.path))}</div>`).join("")}</div><p class="small" style="margin-top:10px">لن يتغير محتواها. إذا كان بينها ما أخفيته بنفسك، فسيظهر أيضاً.</p>`, "إظهار"))) return;
    return US.act(null, "/api/usb/unhide", { id, paths: h.map((x) => x.path) }, (r) => r.failed ? `ظهر ${num(r.n)}، وتعذّر إظهار ${num(r.failed)}` : "ظهرت العناصر المخفية");
  }
  if (g("uqr")) { if (await confirmBox("إرجاع الملف إلى الذاكرة؟", "<p>أرجعه فقط إذا كنت متأكداً من أنه آمن.</p>", "إرجاع", true)) US.act(null, "/api/usb/q", { id: g("uqr").dataset.uqr, restore: true }, "أُعيد الملف إلى الذاكرة"); return; }
  if (g("uqd") && await confirmBox("حذف الملف من الحجر؟", "<p>لا يمكن التراجع عن ذلك.</p>", "حذف", true)) US.act(null, "/api/usb/q", { id: g("uqd").dataset.uqd }, "حُذف الملف من الحجر");
});

/* ================================================================ درع الفدية */
const RW = suite("ransom", "/api/ransom", (d) => {
  if (!d.ready) return loadingBox("جارٍ قراءة حالة الحماية...");
  if (!d.ok || !d.active) return suNote("warn", "alert", "لا تتوفر هذه الحماية إلا عندما يكون Microsoft Defender برنامج الحماية الأساسي وحمايته الفورية مفعّلة. إذا كنت تستخدم برنامج حماية آخر، فابحث فيه عن الحماية من برامج الفدية.");
  const on = d.mode === 1, L = d.lists;
  const ev = (x) => `<div class="arow extrow">${tile(x.allowed ? "check" : "ban", x.allowed ? "#34e3a1" : "#ff5d73")}<div class="grow minw"><b class="ell" title="${esc(x.path)}">${esc(x.name)}</b>
      <span class="small ell">مُنع ${plural(x.n, "مرة واحدة", "مرتين", "مرات", "مرة")} · آخرها ${ago(x.last)}${x.folders[0] ? ` · <bdi>${esc(x.folders[0])}</bdi>` : ""}${x.missing ? " · لم يعد البرنامج موجوداً" : ""}</span></div>
      ${x.me ? suTag("بصمة") : ""}${x.allowed ? suTag("مسموح", "good") : x.missing ? "" : suBtn("السماح له", `data-rsa="${esc(x.path)}"`)}</div>`;
  const list = (rows, act, ic) => rows.map((p) => suRow(ic, "#a78bfa", bdi(baseName(p.replace(/\\$/, ""))), `<bdi>${esc(p)}</bdi>`, suBtn("إزالة", `data-rsx="${act}" data-p="${esc(p)}"`))).join("");
  return `${on ? suNote("good", "check", "الحماية مفعّلة. لا يمكن للبرامج غير الموثوقة تعديل الملفات في مجلداتك المحمية.") : suNote("warn", "alert", d.mode === 2 ? "الحماية في وضع المراقبة: تُسجّل المحاولات دون منعها." : "الحماية متوقفة. يمكن لأي برنامج تعديل ملفاتك أو تشفيرها.")}
    <div class="glass" style="margin-bottom:16px"><div class="setrow">${tile("umbrella", on ? "#34e3a1" : "#8a8fb0")}<div class="grow"><b>حماية المجلدات</b><span class="small">تشمل المستندات والصور والفيديو والموسيقى وسطح المكتب، وما تضيفه. قد تمنع برامج سليمة من الحفظ حتى تسمح لها</span></div><span class="switch ${on ? "on" : ""}" data-rson></span></div></div>
    <div class="secttl"><h3>محاولات مُنعت خلال 30 يوماً</h3>${suBtn("تحديث", "data-rsr")}</div>
    <div class="glass alist">${d.events.map(ev).join("") || `<div class="empty" style="padding:30px">لم تُمنع أي محاولة</div>`}</div>
    ${L ? `<div class="secttl" style="margin-top:18px"><h3>مجلدات أضفتها</h3>${suBtn(icon("plus", "sm") + " إضافة مجلد", "data-rsf")}</div><div class="glass">${list(L.folders, "unprotect", "folder") || `<div class="setrow small">لم تُضف مجلدات. المجلدات الأساسية محمية تلقائياً.</div>`}</div>
      <div class="secttl" style="margin-top:18px"><h3>برامج مسموح لها</h3>${suBtn(icon("plus", "sm") + " إضافة برنامج", "data-rsp")}</div><div class="glass">${list(L.apps, "unallow", "apps") || `<div class="setrow small">لم تسمح لأي برنامج. يثق ويندوز بالبرامج المعروفة تلقائياً.</div>`}</div>
      <p class="small" style="margin-top:12px">القائمتان كما كانتا ${ago(L.ts)}. <a data-rsv style="cursor:pointer;color:var(--a2)">تحديثهما</a></p>`
    : `<div class="glass" style="margin-top:18px"><div class="setrow">${tile("lock", "#a78bfa")}<div class="grow"><b>المجلدات المحمية والبرامج المسموح لها</b><span class="small">يتطلب عرضهما وتغييرهما موافقة المسؤول</span></div>${suBtn("عرض وإدارة", "data-rsv")}</div></div>`}`;
}, (d) => d.busy ? 1000 : 15000);
$("#ransomBody").addEventListener("click", async (e) => {
  const g = (k) => e.target.closest(`[data-${k}]`), doIt = (act, path, ok, b) => RW.act(b, "/api/ransom/do", { act, path }, ok);
  if (g("rsr")) return RW.act(g("rsr"), "/api/ransom/refresh");
  if (g("rsv")) return doIt("view", null, null, g("rsv"));
  if (g("rson")) {
    const on = RW.data.mode !== 1;
    if (!(await confirmBox(on ? "تفعيل حماية المجلدات؟" : "إيقاف حماية المجلدات؟", on ? "<p>قد تُمنع بعض البرامج السليمة من الحفظ في مجلداتك. إذا حدث ذلك، فاسمح لها من هذه الشاشة.</p>" : "<p>سيتمكن أي برنامج من تعديل ملفاتك أو تشفيرها. إذا كان برنامج واحد هو المشكلة، فاسمح له بدلاً من إيقاف الحماية.</p>", on ? "تفعيل" : "إيقاف", !on))) return;
    return doIt(on ? "on" : "off", null, on ? "فُعّلت حماية المجلدات" : "أُوقفت حماية المجلدات");
  }
  if (g("rsa")) {
    const x = RW.data.events.find((v) => v.path === g("rsa").dataset.rsa);
    if (await confirmBox(`السماح لـ«${x.name}»؟`, `<p class="ltr small">${esc(x.path)}</p><p>سيتمكن من تعديل الملفات في كل مجلداتك المحمية. اسمح له فقط إذا كنت تعرفه.</p>${x.host ? `<p class="small neg">هذا البرنامج يشغّل ملفات أوامر، لذلك سيشمل السماح أي أمر يعمل من خلاله، بما في ذلك الضار.</p>` : ""}`, "السماح", x.host)) doIt("allow", x.path, "سُمح للبرنامج");
    return;
  }
  if (g("rsx")) { if (await confirmBox("إزالة العنصر من القائمة؟", `<p class="ltr small">${esc(g("rsx").dataset.p)}</p>`, "إزالة")) doIt(g("rsx").dataset.rsx, g("rsx").dataset.p, "أُزيل العنصر"); return; }
  if (g("rsf")) { const p = await askPath("إضافة مجلد إلى الحماية"); if (p) doIt("protect", p, "أُضيف المجلد إلى الحماية"); return; }
  if (g("rsp")) { const p = await askPath("السماح لبرنامج", true); if (p) doIt("allow", p, "سُمح للبرنامج"); }
});

/* ================================================================ كلمات المرور المسرّبة */
SCREEN_HOOKS.pwned = () => {
  if ($("#pwIn")) return $("#pwIn").focus();
  $("#pwnedBody").innerHTML = `<div class="glass pwbox"><div class="row"><input class="input" type="password" id="pwIn" placeholder="كلمة المرور" autocomplete="off" spellcheck="false" aria-label="كلمة المرور">
      <button type="button" class="btn ghost sm ic" data-eye="pwIn" title="إظهار أو إخفاء" aria-label="إظهار أو إخفاء">${icon("eye", "sm")}</button><button class="btn" id="pwGo">تحقق</button></div><div class="pwres" id="pwRes" role="status" hidden></div></div>
    <div class="glass" style="max-width:640px;margin-top:16px">${suRow("lock", "#34e3a1", "لا تُرسل كلمة المرور إلى الإنترنت", "تُرسل أول 5 خانات من بصمتها فقط إلى خدمة Have I Been Pwned، وتتم المطابقة على جهازك. لا يحفظ بصمة الكلمة")}
      ${suRow("key", "#a78bfa", "إذا ظهرت في تسريب", "غيّرها في كل موقع تستخدمها فيه، واستخدم كلمة مختلفة لكل حساب مهم")}</div>`;
  const run = async () => {
    const i = $("#pwIn"), r = $("#pwRes"), b = $("#pwGo"); r.hidden = false;
    if (!i.value) { r.innerHTML = `<span class="neg">أدخل كلمة المرور أولاً</span>`; return i.focus(); }
    b.disabled = true; r.innerHTML = `<span class="small"><span class="spin xs"></span> جارٍ التحقق...</span>`;
    try {
      const d = await api("/api/pwned", { pw: i.value }); i.value = ""; i.type = "password";
      r.innerHTML = d.count ? `<div class="note bad" style="margin:0">${icon("alert")}<div class="grow"><b>ظهرت هذه الكلمة في التسريبات ${num(d.count)} مرة.</b> لا تستخدمها، وغيّرها في كل حساب يستخدمها.</div></div>`
        : `<div class="note good" style="margin:0">${icon("check")}<div class="grow"><b>لم تظهر في التسريبات المعروفة.</b> لا يعني ذلك أنها قوية.${d.length < 12 ? " هذه الكلمة قصيرة، والأفضل 12 حرفاً أو أكثر." : ""}</div></div>`;
    } catch (e) { r.innerHTML = `<div class="note warn" style="margin:0">${icon("alert")}<div class="grow">${esc(e.message)}</div></div>`; }
    b.disabled = false;
  };
  $("#pwGo").onclick = run; $("#pwIn").onkeydown = (e) => { if (e.key === "Enter") run(); }; $("#pwIn").focus();
};

/* ================================================================ ما الذي تغيّر */
let chDays = 7, chAll = false;
const CH_T = {
  "app+": (x) => ["plus", "#7c5cff", `ثُبّت ${bdi(x.name)}`, [x.date ? fmtDate(new Date(x.date) / 1000) : "", x.size ? fmtSize(x.size) : ""].filter(Boolean).join(" · "), suBtn("عرض البرامج", `data-goto="apps"`)],
  "app-": (x) => ["trash", "#8a8fb0", `أُزيل ${bdi(x.name)}`, "", ""],
  "app~": (x) => ["refresh", "#22d3ee", `تحدّث ${bdi(x.name)}`, x.from && x.ver ? `من الإصدار ${bdi(x.from)} إلى ${bdi(x.ver)}` : x.ver ? `الإصدار ${bdi(x.ver)}` : "", ""],
  "start+": (x) => ["rocket", "#ffb547", `أصبح ${bdi(x.name)} يعمل مع ويندوز`, x.on ? "" : "معطّل حالياً", suBtn("إدارة", `data-goto="startup"`)],
  "start-": (x) => ["rocket", "#8a8fb0", `لم يعد ${bdi(x.name)} يعمل مع ويندوز`, "", ""],
  "start~": (x) => ["rocket", "#8a8fb0", `${x.on ? "فُعّل" : "عُطّل"} تشغيل ${bdi(x.name)} مع ويندوز`, "", suBtn("إدارة", `data-goto="startup"`)],
  dir: (x) => ["folder", x.diff > 0 ? "#ffb547" : "#34e3a1", `${x.diff > 0 ? "زاد" : "نقص"} حجم «${esc(x.name)}»`, `${fmtSize(Math.abs(x.diff))} · الحجم الآن ${fmtSize(x.size)}`, suBtn("تحليل المساحة", `data-goto="space"`)],
};
const CH = suite("changes", "/api/changes", (d) => {
  $("#chGo").disabled = d.busy;
  const busy = d.busy ? `<div class="note"><span class="spin sm"></span><div class="grow">جارٍ أخذ لقطة. قد يستغرق ذلك دقيقتين...</div></div>` : d.error ? suNote("warn", "alert", esc(d.error)) : "";
  if (d.n < 2) return `${busy}<div class="glass empty"><span class="t big" style="--h:#7c5cff">${icon("diff")}</span><h3>${d.n ? "أُخذت اللقطة الأولى" : "لا توجد لقطات بعد"}</h3>
    <p class="small" style="margin-top:8px">${d.n ? "تظهر التغييرات بعد أخذ اللقطة التالية. يأخذ بصمة لقطة واحدة يومياً ما دام يعمل." : "يأخذ بصمة لقطة يومية من البرامج وبدء التشغيل والمساحة، ثم يعرض ما تغيّر بينها. اللقطات تبقى على جهازك."}</p></div>`;
  const main = d.items.filter((x) => x.t !== "app~"), upd = d.items.filter((x) => x.t === "app~"), row = (x) => suRow(...CH_T[x.t](x));
  return `${busy}<div class="kpis4">${d.drives.map((v) => `<div class="glass kpi4"><div class="l"><span>المتاح على <bdi>${v.id}</bdi></span></div><b>${fmtSize(v.free)}</b><span class="small">${v.diff == null ? "" : Math.abs(v.diff) < 104857600 ? "دون تغيير يُذكر" : `<span class="${v.diff < 0 ? "neg" : "pos"}">${v.diff < 0 ? "نقص" : "زاد"} ${fmtSize(Math.abs(v.diff))}</span>`}</span></div>`).join("")}</div>
    <div class="secttl"><h3>منذ ${fmtDate(d.since)}</h3><div class="row">${d.exact ? "" : `<span class="small">أقرب لقطة متوفرة</span>`}<select class="input sel" id="chDays" aria-label="المدة">${[[1, "مقارنة بالأمس"], [7, "بالأسبوع الماضي"], [30, "بالشهر الماضي"]].map(([v, l]) => `<option value="${v}" ${v === chDays ? "selected" : ""}>${l}</option>`).join("")}</select></div></div>
    <div class="glass subl">${main.map(row).join("") || `<div class="empty" style="padding:30px">لا توجد تغييرات مهمة</div>`}</div>
    ${upd.length ? `<div class="secttl" style="margin-top:18px"><h3>برامج تحدّثت (${num(upd.length)})</h3>${upd.length > 5 ? suBtn(chAll ? "عرض أقل" : "عرض الكل", "data-chall") : ""}</div><div class="glass subl">${upd.slice(0, chAll ? 999 : 5).map(row).join("")}</div>` : ""}
    <p class="small" style="margin-top:12px">آخر لقطة ${ago(d.last)}. لا يحفظ بصمة أسماء ملفاتك، بل أحجام المجلدات فقط.</p>`;
}, (d) => d.busy ? 1500 : 30000);
CH.load = async () => {
  clearTimeout(CH.timer);
  try { CH.data = await api("/api/changes/view", { days: chDays }); CH.draw(); } catch { /* بنعيد بالمرة الجاية */ }
  clearTimeout(CH.timer);
  if (S.screen === "changes") CH.timer = setTimeout(CH.load, CH.every(CH.data || {}));
};
$("#chGo").addEventListener("click", (e) => CH.act(e.currentTarget, "/api/changes/take"));
$("#changesBody").addEventListener("change", (e) => { if (e.target.id === "chDays") { chDays = +e.target.value; CH.load(); } });
$("#changesBody").addEventListener("click", (e) => {
  const t = e.target.closest("[data-goto]"); if (t) return go(t.dataset.goto);
  if (e.target.closest("[data-chall]")) { chAll = !chAll; CH.draw(); }
});

/* ================================================================ النسخ الاحتياطي */
const bkSel = (id, v, opts) => `<select class="input sel" id="${id}">${opts.map(([a, b]) => `<option value="${a}" ${a === v ? "selected" : ""}>${b}</option>`).join("")}</select>`;
let bkSeen = null;
const BK = suite("backup", "/api/backup", (d) => {
  const j = d.job, run = j?.phase === "run", r = j?.res, late = d.dest && d.folders.length && (!d.last || Date.now() / 1000 - d.last.ts > 14 * 86400) && !run;
  $("#backupDot").hidden = !run; const c = $("#cntBackup"), warn = j?.res?.warn?.length || d.last?.warn; c.hidden = !(warn || (late && d.last)); c.textContent = "!";
  const g = $("#bkGo"); g.hidden = !(d.dest?.here && d.folders.length); g.disabled = run;
  let top = "";
  if (run) top = `<div class="glass shrun" style="margin-bottom:16px"><b>${j.kind === "restore" ? "جارٍ الاستعادة" : j.step === "scan" ? "جارٍ مقارنة الملفات" : "جارٍ النسخ"}...</b>
      ${j.step === "scan" ? `<span class="small">لا تفصل القرص</span>` : `<span class="small">${num(j.done)} من ${num(j.count)} · ${fmtSize(j.bytes)} من ${fmtSize(j.size)}</span><span class="small ell" style="max-width:100%"><bdi>${esc(j.cur)}</bdi></span>`}
      <div class="shbar"><i style="width:${j.size ? Math.min(100, j.bytes / j.size * 100).toFixed(1) : 0}%"></i></div><button class="btn ghost sm" data-bkstop>إيقاف</button></div>`;
  else if (j && bkSeen !== j.started) {
    const x = suBtn(icon("x", "sm"), `data-bkseen title="إخفاء" aria-label="إخفاء"`, "ic"), more = r?.failed_n ? `<div class="small" style="margin-top:4px">تعذّر نسخ ${shFiles(r.failed_n)}: ${r.failed.slice(0, 4).map((f) => `<bdi>${esc(baseName(f.name))}</bdi> (${esc(f.why)})`).join("، ")}${r.failed_n > 4 ? "…" : ""}</div>` : "";
    top = j.error ? suNote("bad", "alert", esc(j.error), x) : j.stopped ? suNote("warn", "alert", "أُوقف قبل اكتماله. الملفات التي نُسخت سليمة، ويمكنك المتابعة لاحقاً.", x)
      : j.kind === "restore" ? suNote(r.failed_n ? "warn" : "good", "check", `استُعيد ${shFiles(r.copied)} إلى <bdi>${esc(r.path)}</bdi>${more}`, x)
      : r.warn.length ? "" : suNote(r.failed_n || r.skipped.length ? "warn" : "good", r.failed_n || r.skipped.length ? "alert" : "check", `${r.copied || r.moved ? `نُسخ ${shFiles(r.copied)} (${fmtSize(r.size)})` : "كل ملفاتك محدّثة في النسخة"}. يمكنك فصل القرص.${r.skipped.length ? `<div class="small">لم يُعثر على: ${r.skipped.map(esc).join("، ")}. بقيت نسخها السابقة كما هي.</div>` : ""}${r.cloud ? `<div class="small">لم يُنسخ ${shFiles(r.cloud)} لأنها محفوظة في السحابة فقط.</div>` : ""}${more}`, x);
  }
  const big = !run && r?.warn?.length ? r.warn.map((w) => suNote("bad", "alert", `<b>تغيّر كبير في «${esc(w.name)}»، فلم يُنسخ.</b> اختفى ${num(w.gone)} وتعدّل ${num(w.changed)} من أصل ${num(w.total)} ملف. إذا لم تفعل ذلك بنفسك، فقد يكون بسبب برنامج فدية: لا تنسخ، وافحص جهازك.`, suBtn("فعلتُ ذلك، انسخ", `data-bkok="${esc(w.path)}"`))).join("") : "";
  const D = d.dest;
  return `${top}${big}${!run && late && d.last ? suNote("warn", "alert", `آخر نسخة ${ago(d.last.ts)}. ${D.here ? "انقر «نسخ الآن»." : "صِل قرص النسخ لتحديثها."}`) : ""}
    <div class="secttl"><h3>المجلدات</h3>${suBtn(icon("plus", "sm") + " إضافة مجلد", "data-bkadd")}</div>
    <div class="glass subl" style="margin-bottom:18px">${d.folders.map((f) => suRow("folder", f.missing ? "#ff5d73" : "#ffb547", esc(f.name), `<bdi>${esc(f.path)}</bdi>${f.missing ? " · غير موجود الآن" : ""}`, (D?.here && d.last ? suBtn("استعادة", `data-bkres="${esc(f.name)}"`) : "") + suBtn("إزالة", `data-bkdel="${esc(f.path)}"`))).join("") || `<div class="empty" style="padding:30px">اختر المجلدات التي لا تريد فقدانها، مثل المستندات والصور</div>`}</div>
    <div class="secttl"><h3>مكان النسخة</h3></div>
    <div class="glass subl" style="margin-bottom:18px">${D ? suRow("drive", D.here ? "#34e3a1" : "#8a8fb0", `${esc(D.label || "القرص")} ${D.here ? suTag("موصول", "good") : suTag("غير موصول")}`, `<bdi>${esc(D.path)}</bdi>${D.here ? ` · المتاح ${fmtSize(D.free)}` : ""} · ${d.last ? `آخر نسخة ${ago(d.last.ts)}` : "لم تكتمل أي نسخة بعد"}`, suBtn("تغيير", "data-bkdest"))
        + (D.same.length ? `<div class="setrow small neg">${icon("alert", "sm")} ${D.same.map((x) => `«${esc(x)}»`).join("، ")} على الحرف نفسه، فلن تفيدك النسخة إذا تعطل هذا القرص.</div>` : "")
      : suRow("drive", "#ffb547", "اختر قرصاً آخر", "الأفضل قرص خارجي تصله للنسخ ثم تفصله، ليبقى بعيداً عن الفيروسات والأعطال", suBtn("اختيار مكان", "data-bkdest"))}</div>
    ${D ? `<div class="secttl"><h3>استعادة ملف</h3></div><div class="glass pwbox" style="max-width:none;margin-bottom:18px"><div class="row"><input class="input" id="bkQ" placeholder="اسم الملف أو جزء منه" autocomplete="off" aria-label="اسم الملف"><button class="btn ghost" data-bkfind ${D.here ? "" : "disabled"}>بحث</button></div><div id="bkOut">${D.here ? "" : `<p class="small" style="margin-top:10px">صِل قرص النسخ للبحث فيه.</p>`}</div></div>` : ""}
    <div class="glass"><div class="setrow"><div class="grow"><b>نسخ تلقائي</b><span class="small">يبدأ عند توصيل القرص، ما دام بصمة يعمل${d.bg ? "" : ". لتشغيله دائماً، فعّل العمل في الخلفية من الإعدادات"}</span></div><span class="switch ${d.auto ? "on" : ""}" data-bkauto></span></div>
      <div class="setrow"><div class="grow"><b>إذا بقي القرص موصولاً</b><span class="small">يعيد النسخ دورياً</span></div>${bkSel("bkEvery", d.every, [[1, "كل ساعة"], [6, "كل 6 ساعات"], [24, "كل يوم"]])}</div>
      <div class="setrow"><div class="grow"><b>الاحتفاظ بالنسخ السابقة</b><span class="small">الملفات المعدّلة والمحذوفة تبقى هذه المدة قبل حذفها من القرص</span></div>${bkSel("bkKeep", d.keep, [[7, "7 أيام"], [30, "30 يوماً"], [90, "90 يوماً"], [365, "سنة"]])}</div></div>
    <p class="small" style="margin-top:12px">النسخة مجلد عادي غير مشفّر، ويمكن فتحها دون بصمة. لا تُنسخ الملفات المفتوحة في برنامج يمنع قراءتها، وتُنسخ في المرة التالية.</p>`;
}, (d) => d.job?.phase === "run" ? 700 : 5000);
/* نتائج البحث بتضل ظاهرة لما تنرسم الشاشة من جديد */
let bkQ = "", bkHtml = "";
const bkDraw = BK.draw; BK.draw = () => { const i = $("#bkQ"), f = i && document.activeElement === i; if (i) bkQ = i.value; bkDraw(); const n = $("#bkQ"); if (n && n !== i) { n.value = bkQ; if (bkHtml) $("#bkOut").innerHTML = bkHtml; if (f) n.focus(); } };
async function bkFind() {
  const o = $("#bkOut"); bkQ = $("#bkQ").value; o.innerHTML = `<p class="small" style="margin-top:10px"><span class="spin xs"></span> جارٍ البحث...</p>`;
  try {
    const r = await api("/api/backup/search", { q: bkQ });
    bkHtml = r.items.length ? `<div style="margin-top:12px">${r.items.map((x) => `<div class="setrow"><div class="grow minw"><b class="ell"><bdi>${esc(baseName(x.rel))}</bdi></b><span class="small ell"><bdi>${esc(dirName(x.rel))}</bdi></span></div>
      <select class="input sel" aria-label="النسخة">${x.vers.map((v) => `<option value="${esc(v.at)}">${v.cur ? "الأحدث" : "سابقة"} · ${fmtDate(v.mt)} ${fmtTime(v.mt)} · ${fmtSize(v.size)}</option>`).join("")}</select>${suBtn("استعادة", `data-bkget="${esc(x.rel)}"`)}</div>`).join("")}</div>${r.cut ? `<p class="small">توجد نتائج أخرى. اكتب اسماً أدق.</p>` : ""}` : `<p class="small" style="margin-top:10px">لم يُعثر على ملف بهذا الاسم.</p>`;
  } catch (e) { bkHtml = `<p class="small neg" style="margin-top:10px">${esc(e.message)}</p>`; }
  if ($("#bkOut")) $("#bkOut").innerHTML = bkHtml;
}
const bkRestore = async (at, rel) => { const folder = await askPath("اختر مجلداً لحفظ النسخة المستعادة"); if (folder) { bkSeen = null; BK.act(null, "/api/backup/restore", { at, rel, folder }); } };
$("#bkGo").addEventListener("click", (e) => BK.act(e.currentTarget, "/api/backup/run"));
$("#backupBody").addEventListener("click", async (e) => {
  const g = (k) => e.target.closest(`[data-${k}]`);
  if (g("bkadd")) { const p = await askPath("إضافة مجلد إلى النسخ"); if (p) BK.act(null, "/api/backup/add", { path: p }); return; }
  if (g("bkdest")) { const p = await askPath("اختر مكان النسخة"); if (p) BK.act(null, "/api/backup/dest", { path: p }, "حُدد مكان النسخة"); return; }
  if (g("bkdel")) { if (await confirmBox("إيقاف نسخ هذا المجلد؟", "<p>لن تتأثر ملفاتك، وستبقى نسختها الحالية على القرص.</p>", "إيقاف")) BK.act(null, "/api/backup/remove", { path: g("bkdel").dataset.bkdel }); return; }
  if (g("bkstop")) return BK.act(g("bkstop"), "/api/backup/cancel");
  if (g("bkseen")) { bkSeen = BK.data.job.started; return BK.draw(); }
  if (g("bkauto")) return BK.act(null, "/api/backup/opts", { auto: !BK.data.auto });
  if (g("bkfind")) return bkFind();
  if (g("bkget")) return bkRestore(g("bkget").closest(".setrow").querySelector("select").value, g("bkget").dataset.bkget);
  if (g("bkres")) return bkRestore("الحالي", g("bkres").dataset.bkres);
  if (g("bkok") && await confirmBox("نسخ التغييرات الكبيرة؟", "<p>ستنتقل الملفات القديمة إلى النسخ السابقة، وتبقى فيها المدة التي حددتها.</p>", "نسخ", true)) BK.act(null, "/api/backup/approve", { path: g("bkok").dataset.bkok });
});
$("#backupBody").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.id === "bkQ") bkFind(); });
$("#backupBody").addEventListener("change", (e) => { if (e.target.id === "bkEvery") BK.act(null, "/api/backup/opts", { every: +e.target.value }); if (e.target.id === "bkKeep") BK.act(null, "/api/backup/opts", { keep: +e.target.value }); });

/* ================================================================ الربط مع الجوال */
const PH = suite("phone", "/api/phone", (d) => {
  $("#phoneDot").hidden = !d.devices.some((x) => x.total);
  const P = d.pair, dev = (x) => {
    const s = x.status || {}, bits = [s.battery != null ? `البطارية ${num(s.battery)}%${s.charging ? " وتُشحن" : ""}` : "", s.temp ? `الحرارة ${num(Math.round(s.temp))}°` : "", s.total ? `المتاح ${fmtSize(s.free)} من ${fmtSize(s.total)}` : "", s.score != null ? `صحة الجوال ${num(s.score)} من 100` : ""].filter(Boolean);
    return `<div class="glass subl" style="margin-bottom:16px">${suRow("phone", "#ffb547", bdi(x.name), bits.length ? `${bits.join(" · ")}<br>آخر تحديث ${ago(s.ts)}` : "لم تصل حالة الجوال بعد", suBtn("إلغاء الربط", `data-phdel="${x.id}"`, "dangtxt"))}
      ${x.total ? `<div class="setrow"><div class="grow"><b>جارٍ النسخ...</b><span class="small">${num(x.done)} من ${num(x.total)}</span><div class="shbar" style="margin-top:8px"><i style="width:${(x.done / x.total * 100).toFixed(1)}%"></i></div></div></div>` : ""}
      ${suRow("folder", "#22d3ee", x.files ? `نُسخ ${shFiles(x.files)} (${fmtSize(x.bytes)})` : "لم تُنسخ أي ملفات بعد", `<bdi>${esc(x.folder)}</bdi>${x.synced ? ` · آخر نسخ ${ago(x.synced)}` : ""}`, (x.files ? suBtn("فتح المجلد", `data-phopen="${x.id}"`) : "") + suBtn("تغيير المكان", `data-phdir="${x.id}"`))}</div>`;
  };
  const pair = P ? `<div class="glass phpair"><div class="phqr" role="img" aria-label="رمز الربط">${P.svg}</div><div class="grow minw"><h3>امسح الرمز من جوالك</h3>
      <ol><li>صِل الجوال بشبكة هذا الكمبيوتر نفسها.</li><li>افتح بصمة على الجوال، ثم «الربط مع الكمبيوتر».</li><li>انقر «مسح الرمز» ووجّه الكاميرا إليه.</li></ol>
      <p class="small">يُستخدم الرمز مرة واحدة، وينتهي بعد ${P.left > 60 ? plural(Math.ceil(P.left / 60), "دقيقة واحدة", "دقيقتين", "دقائق", "دقيقة") : "أقل من دقيقة"}. لا تشاركه مع أحد.</p>
      <div class="row">${suBtn("نسخ الرمز نصاً", "data-phcopy")}${suBtn("إلغاء", "data-phstop")}</div></div></div>` : "";
  return `${d.error ? suNote("bad", "alert", esc(d.error)) : ""}${d.on && !d.ips.length ? suNote("warn", "alert", "الكمبيوتر غير متصل بشبكة محلية، فلن يصل إليه الجوال.") : ""}
    ${pair}${d.devices.map(dev).join("")}
    ${!P ? (d.devices.length ? `<div class="row" style="margin-bottom:18px">${suBtn(icon("plus", "sm") + " ربط جوال آخر", "data-phpair")}</div>` : `<div class="glass empty">${tile("phone", "#ffb547")}<h3 style="margin:14px 0 6px">لا يوجد جوال مربوط</h3><p class="small" style="margin-bottom:16px">تحتاج إلى تطبيق بصمة على جوال أندرويد</p><button class="btn" data-phpair>ربط جوال</button></div>`) : ""}
    <div class="glass" style="margin-top:18px"><div class="setrow"><div class="grow"><b>استقبال الملفات من الجوال</b><span class="small">يعمل ما دام بصمة مفتوحاً. قد يسألك ويندوز عن السماح لبصمة على الشبكة: اسمح له على الشبكات الخاصة</span></div><span class="switch ${d.on ? "on" : ""}" data-phon></span></div></div>
    <p class="small" style="margin-top:12px">ينتقل كل شيء مشفّراً بين الجهازين مباشرة دون المرور بالإنترنت. النسخ في اتجاه واحد: لا يُحذف شيء من الجوال، ولا يُستبدل أي ملف على الكمبيوتر.</p>`;
}, (d) => d.pair || d.devices?.some((x) => x.total) ? 1500 : 5000);
$("#phoneBody").addEventListener("click", async (e) => {
  const g = (k) => e.target.closest(`[data-${k}]`);
  if (g("phpair")) return PH.act(g("phpair"), "/api/phone/pair");
  if (g("phstop")) return PH.act(null, "/api/phone/unpair");
  if (g("phcopy")) { try { await navigator.clipboard.writeText(PH.data.pair.uri); toast("نُسخ الرمز. الصقه في بصمة على الجوال"); } catch { toast("تعذّر النسخ", "x"); } return; }
  if (g("phon")) return PH.act(null, "/api/phone/on", { on: !PH.data.on });
  if (g("phopen")) return PH.act(null, "/api/phone/open", { id: g("phopen").dataset.phopen });
  if (g("phdir")) { const p = await askPath("اختر مكان ملفات الجوال"); if (p) PH.act(null, "/api/phone/folder", { id: g("phdir").dataset.phdir, path: p }, "تغيّر المكان. ستُنسخ الملفات إليه من جديد"); return; }
  if (g("phdel") && await confirmBox("إلغاء ربط الجوال؟", "<p>لن يستطيع الجوال إرسال ملفات بعد ذلك. تبقى الملفات المنسوخة في مكانها.</p>", "إلغاء الربط", true)) PH.act(null, "/api/phone/forget", { id: g("phdel").dataset.phdel }, "أُلغي الربط");
});

/* التنبيهات على القائمة بدون ما نفتح الشاشات */
setTimeout(async () => { for (const x of [US, LN, BK]) { try { x.data = await api(x === US ? "/api/usb" : x === LN ? "/api/lan" : "/api/backup"); x.draw(); } catch { /* مش مهم */ } } }, 2500);
setInterval(async () => { if (S.screen === "usb" || document.hidden) return; try { US.data = await api("/api/usb"); US.draw(); } catch { /* مش مهم */ } }, 6000);
