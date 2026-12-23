"use strict";
/* ================================================================ أدوات عامة */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (n) => Number(n || 0).toLocaleString("en");

const ICONS = {
  usb: '<rect x="8" y="9" width="8" height="12" rx="2"/><path d="M9.5 9V4h5v5M11 6.5v.01M13 6.5v.01"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l8.5-8.5M16 7l2.5 2.5M13.5 9.5L16 12"/>',
  diff: '<path d="M7 4v16M7 4L4 7M7 4l3 3M17 20V4M17 20l-3-3M17 20l3-3"/>',
  lan: '<rect x="9" y="3.5" width="6" height="5" rx="1.2"/><rect x="3" y="15.5" width="6" height="5" rx="1.2"/><rect x="15" y="15.5" width="6" height="5" rx="1.2"/><path d="M12 8.5V12M6 15.5V12h12v3.5"/>',
  conn: '<path d="M4 17V9M4 9L2 11M4 9l2 2"/><path d="M9.5 7v10M9.5 17l-2-2M9.5 17l2-2"/><path d="M14 6h7v12h-7M16.5 9.5h2M16.5 13h2"/>',
  umbrella: '<path d="M12 3.5l7 2.5v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6z"/><rect x="9" y="11" width="6" height="4.5" rx="1"/><path d="M10.2 11V9.8a1.8 1.8 0 0 1 3.6 0V11"/>',
  backup: '<rect x="4" y="13" width="16" height="7" rx="2"/><path d="M7.5 16.5v.01M12 10V3.5M9 6.5l3-3 3 3"/>',
  phone: '<rect x="7" y="3" width="10" height="18" rx="2.5"/><path d="M11 18h2"/>',
  printer: '<path d="M7 9V4h10v5"/><rect x="4" y="9" width="16" height="8" rx="2"/><path d="M7 14h10v6H7z"/>',
  chev: '<path d="M14.5 7l-5 5 5 5"/>',
  arrdn: '<path d="M12 5v14"/><path d="M6 13l6 6 6-6"/>',
  arrup: '<path d="M12 19V5"/><path d="M6 11l6-6 6 6"/>',
  camera: '<rect x="3" y="7" width="12.5" height="10.5" rx="2.5"/><path d="M15.5 11.2l5-3v8.1l-5-3z"/>',
  gamepad: '<rect x="2" y="7" width="20" height="11" rx="5"/><path d="M7 10.5v4M5 12.5h4"/><path d="M15.5 11.5h.01M18 14h.01"/>',
  shred: '<path d="M6 11V5a2 2 0 0 1 2-2h6l4 4v4"/><path d="M3 11h18"/><path d="M7 15v5M12 15v6M17 15v5"/>',
  ban: '<circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  dlshield: '<path d="M12 3l8 3v6c0 5-3.5 8.5-8 9.5C7.5 20.5 4 17 4 12V6z"/><path d="M12 8v7M9 12.5l3 3 3-3"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  therm: '<path d="M14 14.8V4a2 2 0 0 0-4 0v10.8a4 4 0 1 0 4 0z"/>',
  wrench: '<path d="M14.7 6.3a4 4 0 0 0 5 5L22 14l-8 8-2.3-2.3a4 4 0 0 0-5-5L4 12l8-8z"/>',
  finger: '<path d="M12 11c0 3.5-1 6.5-2.5 9"/><path d="M8.5 7.5A5 5 0 0 1 17 11c0 2-.3 4-.8 5.8"/><path d="M6 10.5a6.5 6.5 0 0 1 .5-2.5"/><path d="M6.2 14.5c-.1-.5-.2-1-.2-1.5"/><path d="M14 11a2 2 0 0 0-4 0c0 2.5-.5 5-1.5 7"/><path d="M19.5 9.5A8 8 0 0 0 5 6"/>',
  home: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  tools: '<path d="M14 3v4a1 1 0 0 0 1 1h4"/><path d="M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2z"/><path d="M9 17v-4M12 17v-6M15 17v-2"/>',
  history: '<path d="M12 8v4l3 2"/><path d="M3.05 11a9 9 0 1 1 .5 4"/><path d="M3 4v5h5"/>',
  settings: '<path d="M10.3 4.3c.4-1.8 2.9-1.8 3.4 0a1.7 1.7 0 0 0 2.6 1.1c1.5-.9 3.3.8 2.4 2.4a1.7 1.7 0 0 0 1 2.5c1.8.4 1.8 2.9 0 3.4a1.7 1.7 0 0 0-1 2.6c.9 1.5-.8 3.3-2.4 2.4a1.7 1.7 0 0 0-2.6 1c-.4 1.8-2.9 1.8-3.4 0a1.7 1.7 0 0 0-2.6-1c-1.5.9-3.3-.8-2.4-2.4a1.7 1.7 0 0 0-1-2.6c-1.8-.4-1.8-2.9 0-3.4a1.7 1.7 0 0 0 1-2.5c-.9-1.6.8-3.3 2.4-2.4a1.7 1.7 0 0 0 2.6-1.1z"/><circle cx="12" cy="12" r="3"/>',
  drive: '<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M5 13l2-8h10l2 8"/><circle cx="17" cy="16.5" r=".8"/>',
  download: '<path d="M12 4v12M7 11l5 5 5-5"/><path d="M5 20h14"/>',
  photo: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-8 8"/>',
  video: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10l5-3v10l-5-3z"/>',
  music: '<circle cx="7" cy="17" r="3"/><circle cx="17" cy="15" r="3"/><path d="M10 17V5l10-2v12"/>',
  docs: '<path d="M14 3v4a1 1 0 0 0 1 1h4"/><path d="M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2z"/><path d="M9 13h6M9 17h4"/>',
  desktop: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  file: '<path d="M14 3v4a1 1 0 0 0 1 1h4"/><path d="M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2z"/>',
  box: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6"/><path d="M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12"/><path d="M9 7V4h6v3"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  sparkle: '<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  film: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M7 3v18M17 3v18M3 7.5h4M3 12h18M3 16.5h4M17 7.5h4M17 16.5h4"/>',
  pause: '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>',
  playc: '<path d="M8 5l11 7-11 7z"/>',
  undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  sheet: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 9h16M4 15h16M10 3v18"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>',
  open: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  check: '<path d="M5 12l5 5L20 7"/>',
  keep: '<path d="M12 21s-7-4.5-7-11a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 6.5-7 11-7 11z"/>',
  gauge: '<path d="M4.5 17a8.5 8.5 0 1 1 15 0"/><path d="M12 13.5l4-4.5"/><circle cx="12" cy="14" r="1.6"/>',
  heart: '<path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7a4.3 4.3 0 0 1 7.5 2.8C19.5 15.4 12 20 12 20z"/><path d="M6 12.5h3l1.5-2.5 2 4 1.5-1.5h4"/>',
  sparkles: '<path d="M9.5 3.5l1.3 3.4 3.4 1.3-3.4 1.3-1.3 3.4-1.3-3.4L4.8 8.2l3.4-1.3z"/><path d="M17 11l.9 2.3 2.3.9-2.3.9L17 17.4l-.9-2.3-2.3-.9 2.3-.9z"/><path d="M7 16.5l.6 1.5 1.5.6-1.5.6L7 20.7l-.6-1.5-1.5-.6 1.5-.6z"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="3"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  db: '<ellipse cx="12" cy="6" rx="7" ry="2.8"/><path d="M5 6v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6"/><path d="M5 12v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8v-6"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="3"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/><circle cx="12" cy="15.5" r="1.4"/>',
  pie: '<path d="M12 3.5a8.5 8.5 0 1 0 8.5 8.5H12z"/><path d="M15 3.8A8.6 8.6 0 0 1 20.2 9H15z"/>',
  bigfile: '<path d="M14 3.5H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-10z"/><path d="M14 3.5v5h5"/><path d="M12 17.5v-6M9.5 14l2.5-2.5 2.5 2.5"/>',
  compress: '<path d="M4 14h6v6"/><path d="M20 10h-6V4"/><path d="M14 10l6.5-6.5"/><path d="M3.5 20.5L10 14"/>',
  organize: '<path d="M3.5 7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/><path d="M8 13h8M8 16h5"/>',
  apps: '<rect x="4" y="4" width="6.5" height="6.5" rx="2"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="2"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="2"/><path d="M16.75 14v5.5M14 16.75h5.5"/>',
  rocket: '<path d="M5 19c.5-2.5 1.5-4 3-5"/><path d="M14.5 4.5c3.5-1 5 .5 4 4l-5.5 5.5-4-4z"/><path d="M9 10l-3 .5L4.5 12l3.5 1M14 15l-.5 3-1.5 1.5-1-3.5"/><circle cx="15" cy="9" r="1.2"/>',
  refresh: '<path d="M4.5 12a7.5 7.5 0 0 1 13-5.1L19.5 9"/><path d="M19.5 4.5V9H15"/><path d="M19.5 12a7.5 7.5 0 0 1-13 5.1L4.5 15"/><path d="M4.5 19.5V15H9"/>',
  shield: '<path d="M12 3.5l7 2.5v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6z"/><path d="M9 12l2.2 2.2L15.5 10"/>',
  calendar: '<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M8 3.5v3M16 3.5v3M4 10h16"/><path d="M12 13v2.5l1.8 1"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
  ram: '<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 11v2M11 11v2M15 11v2M6 17v2M10 17v2M14 17v2M18 17v2"/>',
  gpu: '<rect x="3" y="6" width="18" height="11" rx="2"/><circle cx="9" cy="11.5" r="2.5"/><path d="M15 9.5h3M15 13h3M6 17v2M10 17v2"/>',
  board: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="8" y="8" width="5" height="5" rx="1"/><path d="M16 8v.01M16 12v4h-4M8 16h1"/>',
  win: '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
  net: '<path d="M2.5 9a14 14 0 0 1 19 0"/><path d="M5.5 12.5a9.5 9.5 0 0 1 13 0"/><path d="M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r="1"/>',
  screen: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  battery: '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21 10.5v3"/><path d="M6 10v4M9 10v4"/>',
  alert: '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17v.01"/>',
  globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.5 3.5 5.5 3.5 8.5s-1 6-3.5 8.5c-2.5-2.5-3.5-5.5-3.5-8.5s1-6 3.5-8.5z"/>',
  temp: '<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1"/><circle cx="12" cy="12" r="3.5"/>',
  bug: '<rect x="7" y="8" width="10" height="12" rx="5"/><path d="M9 8a3 3 0 0 1 6 0M12 12v8M3 13h4M17 13h4M4 7l3 2M20 7l-3 2M4 19l3-2M20 19l-3-2"/>',
  windows: '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
  update: '<path d="M12 4v10M8 10l4 4 4-4"/><path d="M5 17v1.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V17"/>',
  moon: '<path d="M19.5 14.5A8 8 0 1 1 9.5 4.5a6.5 6.5 0 0 0 10 10z"/>',
  chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
};
function icon(name, size = "") {
  return `<svg class="i ${size}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;
}
function hydrateIcons(root = document) {
  $$("[data-icon]", root).forEach((el) => { el.outerHTML = icon(el.dataset.icon, el.dataset.size || ""); });
}

function fmtSize(b) {
  b = Number(b || 0);
  if (b < 1024) return b + " بايت";
  const u = ["ك.ب", "م.ب", "ج.ب", "ت.ب"]; let i = -1;
  do { b /= 1024; i++; } while (b >= 1024 && i < u.length - 1);
  return (b >= 100 ? b.toFixed(0) : b.toFixed(1)) + " " + u[i];
}
function fmtDur(s) {
  if (!s) return "";
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0");
}
function fmtDate(t) { const d = new Date(t * 1000); return d.toLocaleDateString("en-GB"); }
function fmtTime(t) { const d = new Date(t * 1000); return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }); }
function ago(t) {
  if (!t) return "";
  const s = Date.now() / 1000 - t;
  if (s < 3600) return "قبل " + Math.max(1, Math.round(s / 60)) + " دقيقة";
  if (s < 86400) return "قبل " + Math.round(s / 3600) + " ساعة";
  const d = Math.round(s / 86400);
  return d === 1 ? "أمس" : "قبل " + d + " أيام";
}
const baseName = (p) => p.split(/[\\/]/).pop();
const dirName = (p) => p.slice(0, Math.max(p.lastIndexOf("\\"), p.lastIndexOf("/")));
const shortDir = (p) => { const parts = dirName(p).split(/[\\/]/).filter(Boolean); return parts.length > 3 ? parts[0] + "\\…\\" + parts.slice(-2).join("\\") : parts.join("\\"); };

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-Basma": "1" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "حدث خطأ (" + r.status + ")");
  return data;
}
function toast(msg, ic = "check") {
  const t = $("#toast");
  t.innerHTML = icon(ic, "sm") + "<span>" + esc(msg) + "</span>";
  t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 3200);
}
function confirmBox(title, html, okText = "تأكيد", danger = false) {
  return new Promise((res) => {
    $("#mTitle").textContent = title; $("#mBody").innerHTML = html;
    const ok = $("#mOk"); ok.textContent = okText; ok.className = "btn" + (danger ? " danger" : "");
    $("#modalBg").classList.add("show");
    const done = (v) => { $("#modalBg").classList.remove("show"); ok.onclick = $("#mCancel").onclick = null; res(v); };
    ok.onclick = () => done(true); $("#mCancel").onclick = () => done(false);
  });
}

/* ================================================================ الحالة */
const S = {
  info: null, settings: null, screen: "home",
  groups: [], filter: "all", search: "", sort: "wasted", cur: null, sel: new Set(), shown: 200,
  tools: null, ttab: "large", tsel: new Set(),
  hist: [], hsel: new Set(),
};
const CAT = {
  image: { ic: "photo", label: "صور" }, video: { ic: "video", label: "فيديو" }, audio: { ic: "music", label: "صوت" },
  document: { ic: "docs", label: "مستندات" }, other: { ic: "box", label: "أخرى" },
};
const catOf = (p) => {
  const e = (p.match(/\.[^.\\/]+$/) || [""])[0].toLowerCase();
  if ([".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".heif"].includes(e)) return "image";
  if ([".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".3gp", ".mpg", ".mpeg"].includes(e)) return "video";
  if ([".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma", ".opus"].includes(e)) return "audio";
  return "other";
};
const thumbUrl = (p) => "/api/thumb?p=" + encodeURIComponent(p);
const mediaUrl = (p) => "/api/media?p=" + encodeURIComponent(p);

/* ================================================================ التنقل والثيم */
const SCREEN_HOOKS = {};  // شاشات النظام بتسجل حالها هون (system.js)
function go(id, navBtn) {
  if (id === "home" && S.scanning) id = "scan";  // أثناء الفحص، قسم المكررات = شاشة التقدم
  S.screen = id;
  $("#scanPill").hidden = !S.scanning || id === "scan";
  $$(".screen").forEach((s) => s.classList.toggle("on", s.id === id));
  const navId = ["scan", "results"].includes(id) ? "home" : id;
  $$(".nav[data-go]").forEach((b) => b.classList.toggle("on", navBtn ? b === navBtn : b.dataset.go === navId));
  if (id === "soon" && navBtn) {
    $("#soonTitle").textContent = navBtn.dataset.title;
    $("#soonIc").innerHTML = icon(navBtn.dataset.ic, "lg");
    $("#soonIc").style.setProperty("--h", navBtn.style.getPropertyValue("--h"));
  }
  if (id === "history") loadHistory();
  if (id === "settings") renderSettings();
  if (id === "results") renderResults();
  if (id === "tools") renderTools();
  SCREEN_HOOKS[id]?.();
  openGroup($(`.nav[data-go="${navId}"]`)?.closest(".ng")?.dataset.g);
  $(".main").scrollTop = 0;
  updateDock();
}
/* القائمة: عنوان واحد بيكون مفتوح، وتنبيهات اللي جواته بتبين عليه وهو مسكّر */
function openGroup(id, toggle) {
  const cur = $(".ng.open")?.dataset.g;
  if (!id && !toggle) return;  // شاشة برا العناوين: بنترك القائمة متل ما هي
  const next = toggle && cur === id ? null : id;
  if (next === cur) return;
  $$(".ng").forEach((g) => { const on = g.dataset.g === next; g.classList.toggle("open", on); $(".nhd", g).setAttribute("aria-expanded", on); $(".nsub", g).inert = !on; });
  try { localStorage.setItem("navGroup", next || ""); } catch { /* مش مهم */ }
}
function groupBadges(g) {
  const seen = (e) => !e.hidden, c = $(".gcnt", g);
  const al = $$(".nsub .cnt.warn, .nsub .cnt.bad", g).filter(seen), n = al.reduce((a, e) => a + (parseInt(e.textContent.replace(/,/g, "")) || 1), 0);
  if (c.textContent !== String(n)) c.textContent = n;
  c.hidden = !n; c.classList.toggle("bad", al.some((e) => e.classList.contains("bad"))); c.classList.toggle("warn", !al.some((e) => e.classList.contains("bad")));
  $(".gdot", g).hidden = !$$(".nsub .dotbadge", g).some(seen);
  g.classList.toggle("has", $$(".nsub .nav.on", g).length > 0);
}
$$(".ng").forEach((g) => {
  $(".nsub", g).inert = true;
  $(".nhd", g).addEventListener("click", () => openGroup(g.dataset.g, true));
  new MutationObserver(() => groupBadges(g)).observe($(".nsub", g), { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["hidden", "class"] });
});
try { openGroup(localStorage.getItem("navGroup")); } catch { /* مش مهم */ }
$$(".nav[data-go]").forEach((b) => b.addEventListener("click", () => go(b.dataset.go, b.dataset.go === "soon" ? b : null)));

const mq = matchMedia("(prefers-color-scheme: light)");
function applyTheme() {
  const t = S.settings?.theme || "system";
  document.documentElement.dataset.theme = t === "system" ? (mq.matches ? "light" : "dark") : t;
}
mq.addEventListener("change", applyTheme);

let saveT;
function saveSettings(patch) {
  Object.assign(S.settings, patch);
  clearTimeout(saveT);
  saveT = setTimeout(() => api("/api/settings", S.settings).catch(() => {}), 300);
}

/* ================================================================ الرئيسية */
function greet() {
  const h = new Date().getHours();
  $("#greet").textContent = h < 12 ? "صباح الخير" : h < 18 ? "مرحباً" : "مساء الخير";
}
function renderStats() {
  const st = S.info.stats;
  $("#stSaved").textContent = fmtSize(st.saved);
  $("#stRemoved").textContent = num(st.removed);
  $("#stRestored").textContent = num(st.restored);
  $("#stScans").textContent = num(st.scans);
  $("#stLast").textContent = st.last_scan
    ? `آخر فحص ${ago(st.last_scan)} — تحتفظ بصمة بـ ${num(S.info.cache)} بصمة ملف لتسريع الفحص التالي`
    : "لم يُجرَ أي فحص بعد. حدد المواقع أدناه ثم اضغط «ابدأ الفحص»";
}
function allPlaces() {
  const known = S.info.roots.map((r) => r.path.toLowerCase());
  const custom = S.settings.roots.filter((p) => !known.includes(p.toLowerCase())).map((p) => ({ path: p, label: baseName(p.replace(/[\\/]$/, "")) || p, kind: "custom" }));
  return [...S.info.roots, ...custom];
}
function renderPlaces() {
  const sel = new Set(S.settings.roots.map((p) => p.toLowerCase()));
  const html = allPlaces().map((r) => {
    const on = sel.has(r.path.toLowerCase());
    const ic = r.kind === "drive" ? "drive" : r.icon || "folder";
    let meta = "";
    if (r.kind === "drive") {
      const pct = r.total ? (r.used / r.total) * 100 : 0;
      meta = `<div class="meter"><i style="width:${pct.toFixed(0)}%"></i></div><div class="small">${fmtSize(r.used)} من ${fmtSize(r.total)}</div>`;
    } else {
      meta = `<div class="small ltr" style="margin-top:8px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.path)}</div>`;
    }
    return `<div class="glass place ${on ? "sel" : ""}" data-path="${esc(r.path)}">
      <span class="cbx ${on ? "on" : ""}"></span><div class="ic">${icon(ic)}</div><b>${esc(r.label)}</b>${meta}
      ${r.kind === "custom" ? `<span class="x" data-remove="${esc(r.path)}" title="إزالة من القائمة">${icon("x", "sm")}</span>` : ""}</div>`;
  }).join("");
  $("#places").innerHTML = html + `<div class="glass place add" id="addPlace"><div>${icon("plus", "lg")}<div style="margin-top:6px">إضافة مجلد</div></div></div>`;
  const n = S.settings.roots.length;
  $("#selCountLbl").textContent = n ? `${n} ${n === 1 ? "موقع محدد" : "مواقع محددة"}` : "حدد موقعاً أدناه";
}
$("#places").addEventListener("click", async (e) => {
  const rm = e.target.closest("[data-remove]");
  if (rm) { e.stopPropagation(); saveSettings({ roots: S.settings.roots.filter((p) => p !== rm.dataset.remove) }); return renderPlaces(); }
  if (e.target.closest("#addPlace")) return addFolder((p) => { if (!S.settings.roots.includes(p)) saveSettings({ roots: [...S.settings.roots, p] }); renderPlaces(); });
  const card = e.target.closest(".place[data-path]"); if (!card) return;
  const p = card.dataset.path;
  const has = S.settings.roots.some((x) => x.toLowerCase() === p.toLowerCase());
  saveSettings({ roots: has ? S.settings.roots.filter((x) => x.toLowerCase() !== p.toLowerCase()) : [...S.settings.roots, p] });
  renderPlaces();
});

async function addFolder(cb) {
  if (S.info.features.window) {
    try { const r = await api("/api/pick_folder", {}); if (r.path) cb(r.path); return; } catch (e) { /* نكمل بالطريقة اليدوية */ }
  }
  const ok = await confirmBox("إضافة مجلد", `<p>أدخل مسار المجلد:</p><input class="input ltr" id="manualPath" style="width:100%" placeholder="D:\\Photos">`, "إضافة");
  if (!ok) return;
  const r = await api("/api/validate", { path: $("#manualPath").value.trim() });
  if (!r.ok) return toast("المجلد غير موجود", "x");
  cb(r.path);
}

function renderTypes() {
  $("#types").innerHTML = Object.entries(CAT).map(([k, v]) =>
    `<span class="chip ${S.settings.types.includes(k) ? "on" : ""}" data-type="${k}">${icon(v.ic, "sm")} ${v.label}</span>`).join("");
  $("#minSize").value = String(S.settings.min_size);
}
$("#types").addEventListener("click", (e) => {
  const c = e.target.closest("[data-type]"); if (!c) return;
  const t = c.dataset.type, types = S.settings.types;
  saveSettings({ types: types.includes(t) ? types.filter((x) => x !== t) : [...types, t] });
  renderTypes();
});
$("#minSize").addEventListener("change", (e) => saveSettings({ min_size: +e.target.value }));

$("#startScan").addEventListener("click", async () => {
  if (!S.settings.roots.length) return toast("حدد موقعاً واحداً على الأقل", "x");
  if (!S.settings.types.length) return toast("حدد نوع ملفات واحداً على الأقل", "x");
  try {
    clearTimeout(saveT);
    await api("/api/scan", S.settings);
    S.sel.clear(); S.cur = null;
    go("scan"); pollScan();
  } catch (e) { toast(e.message, "x"); }
});
$("#openLast").addEventListener("click", () => go("results"));
$("#newScan").addEventListener("click", () => { S.screen = "home"; go("home"); });

/* ================================================================ الفحص */
const STEP = {
  scanning: "جمع الملفات", quick: "فحص سريع بالحجم والبصمة", full: "تأكيد التطابق الكامل",
  meta: "جمع البيانات الوصفية (الدقة والمدة)",
};
let scanTimer;
function setScanning(on) {
  S.scanning = on;
  $("#scanDot").hidden = !on;
  if (on) $("#cntDups").hidden = true;
  $("#scanPill").hidden = !on || S.screen === "scan";
}
$("#scanPill").addEventListener("click", () => go("scan"));
function pollScan() { setScanning(true); clearInterval(scanTimer); scanTimer = setInterval(tickScan, 400); tickScan(); }
async function tickScan() {
  let st; try { st = await api("/api/status"); } catch { return; }
  if (st.phase === "done" || st.phase === "cancelled" || st.phase === "error" || st.phase === "idle") {
    clearInterval(scanTimer);
    const wasWatching = S.screen === "scan";
    setScanning(false);
    if (st.phase === "done") {
      await loadResults(); refreshInfo();
      // ما منسحبك من الشاشة اللي أنت فيها، إلا إذا كنت عم تتابع الفحص
      if (wasWatching) { go("results"); toast("اكتمل الفحص"); }
      else toast(`اكتمل فحص الملفات المكررة — تم العثور على ${num(S.groups.length)} مجموعة في قسم الملفات المكررة`);
    } else {
      if (wasWatching) go("home");
      if (st.phase !== "idle") toast(st.phase === "cancelled" ? "تم إلغاء الفحص" : "حدث خطأ: " + (st.error || ""), "x");
    }
    return;
  }
  const steps = st.steps || [];
  const idx = Math.max(0, steps.indexOf(st.phase));
  const frac = st.phase === "scanning" ? 0 : st.total ? Math.min(1, st.done / st.total) : 1;
  const pct = Math.min(99, Math.round(((idx + frac) / steps.length) * 100));
  $("#prog").classList.toggle("indet", st.phase === "scanning");
  $("#arc").setAttribute("stroke-dashoffset", st.phase === "scanning" ? 560 : 729 * (1 - pct / 100));
  $("#pct").textContent = st.phase === "scanning" ? num(st.files_seen) : pct + "%";
  $("#pillPct").textContent = st.paused ? "متوقف" : st.phase === "scanning" ? num(st.files_seen) + " ملف" : pct + "%";
  $("#pillBar").style.width = (st.phase === "scanning" ? 5 : pct) + "%";
  $("#eta").textContent = st.paused ? "موقوف مؤقتاً" : st.phase === "scanning" ? "ملف حتى الآن" : st.phase === "full" && st.eta ? "الوقت المتبقي تقريباً " + (st.eta > 90 ? Math.round(st.eta / 60) + " دقيقة" : Math.max(1, Math.round(st.eta)) + " ثانية") : "\u00a0";
  $("#scanTitle").textContent = st.paused ? "الفحص متوقف مؤقتاً" : "جارٍ الفحص...";
  $("#steps").innerHTML = steps.map((k, i) => {
    const cls = i < idx ? "done" : i === idx ? "now" : "wait";
    let d = "";
    if (i === idx) {
      if (k === "scanning") d = `تم العثور على ${num(st.files_seen)} ملف في ${num(st.dirs_seen)} مجلد`;
      else if (k === "full") d = `${fmtSize(st.done)} من ${fmtSize(st.total)}`;
      else d = `${num(st.done)} من ${num(st.total)}` + (k === "quick" && st.cached ? ` — ${num(st.cached)} من الذاكرة المؤقتة` : "");
    } else if (i < idx) d = "مكتمل";
    else d = "بالانتظار";
    return `<div class="step ${cls}"><div class="dot">${i < idx ? icon("check", "sm") : i + 1}</div><div><b>${STEP[k]}</b><div class="small">${d}</div></div></div>`;
  }).join("");
  $("#lvWaste").textContent = fmtSize(st.found_wasted);
  $("#lvFiles").textContent = num(st.found_files);
  $("#lvGroups").textContent = num(st.found_groups);
  $("#lvSpeed").textContent = st.phase === "full" && st.speed ? fmtSize(st.speed) + "/ث" : "—";
  $("#ticker").textContent = st.current || "";
  $("#pauseBtn").innerHTML = st.paused ? icon("playc", "sm") + " استئناف" : icon("pause", "sm") + " إيقاف مؤقت";
  $("#pauseBtn").dataset.paused = st.paused ? "1" : "";
}
$("#pauseBtn").addEventListener("click", (e) => api(e.currentTarget.dataset.paused ? "/api/resume" : "/api/pause", {}).then(tickScan));
$("#cancelBtn").addEventListener("click", async () => {
  if (await confirmBox("إلغاء الفحص؟", "<p>ستبقى البصمات المحسوبة حتى الآن محفوظة، مما يسرّع الفحص القادم.</p>", "إلغاء الفحص", true)) api("/api/cancel", {});
});

/* ================================================================ النتائج */
async function loadResults() {
  const r = await api("/api/results");
  S.groups = r.groups; S.summary = r.summary; S.shown = 200;
  S.sel = new Set([...S.sel].filter((p) => S.groups.some((g) => g.files.some((f) => f.path === p))));
  if (S.cur === null || !S.groups.find((g) => g.id === S.cur)) S.cur = S.groups[0]?.id ?? null;
  $("#cntDups").hidden = !S.groups.length || S.scanning;
  $("#cntDups").textContent = num(S.groups.length);
  $("#openLast").hidden = !S.groups.length;
}
function visible() {
  const q = S.search.trim().toLowerCase();
  let list = S.groups.filter((g) => {
    if (S.filter !== "all" && g.category !== S.filter) return false;
    if (q && !g.files.some((f) => f.path.toLowerCase().includes(q))) return false;
    return true;
  });
  if (S.sort === "count") list = [...list].sort((a, b) => b.files.length - a.files.length);
  if (S.sort === "name") list = [...list].sort((a, b) => baseName(a.files[0].path).localeCompare(baseName(b.files[0].path)));
  return list;
}
function renderResults() {
  const exactWaste = S.groups.reduce((a, g) => a + g.wasted, 0);
  $("#rsWaste").textContent = fmtSize(exactWaste);
  const extra = S.groups.reduce((a, g) => a + g.files.length - 1, 0);
  $("#rsSub").textContent = S.groups.length
    ? `${num(extra)} نسخة مكررة في ${num(S.groups.length)} مجموعة` + (S.summary?.elapsed ? ` — مدة الفحص ${fmtDur(S.summary.elapsed)} دقيقة` : "")
    : "";
  if (!S.groups.length) {
    $("#resWrap").style.display = "none";
    let box = $("#resEmpty");
    if (!box) { box = document.createElement("div"); box.id = "resEmpty"; $("#results").appendChild(box); }
    box.className = "glass empty"; box.style.display = "";
    box.innerHTML = S.summary ? `<div class="big">🎉</div><h3>لا توجد ملفات مكررة</h3><p class="small" style="margin-top:6px">لم يُعثر على ملفات مكررة في المواقع المحددة.</p>`
      : `<div class="big">🔍</div><h3>لا توجد نتائج بعد</h3><p class="small" style="margin:6px 0 14px">ابدأ فحصاً من قسم الملفات المكررة.</p><button class="btn" onclick="go('home')">بدء فحص</button>`;
    return;
  }
  $("#resWrap").style.display = ""; if ($("#resEmpty")) $("#resEmpty").style.display = "none";
  const counts = { all: S.groups.length };
  S.groups.forEach((g) => { counts[g.category] = (counts[g.category] || 0) + 1; });
  const defs = [["all", "الكل"], ...Object.entries(CAT).map(([k, v]) => [k, v.label])];
  $("#filters").innerHTML = defs.filter(([k]) => k === "all" || counts[k]).map(([k, l]) =>
    `<span class="chip ${S.filter === k ? "on" : ""}" data-filter="${k}">${l} <span class="n">${num(counts[k])}</span></span>`).join("")
    + `<select class="input" id="sortSel" style="padding:5px 8px;font-size:12px;margin-right:auto"><option value="wasted">الأكبر هدراً</option><option value="count">الأكثر نسخاً</option><option value="name">بالاسم</option></select>`;
  $("#sortSel").value = S.sort;
  renderList(); renderDetail(); updateDock();
}
function stackHtml(g) {
  const fs = g.files.slice(0, 3);
  while (fs.length < 3) fs.unshift(fs[0]);
  const thumb = g.category === "image" || g.category === "video";
  return `<div class="stack">${fs.map((f) => thumb ? `<div class="t" style="background-image:url('${thumbUrl(f.path)}')"></div>` : `<div class="t">${icon(CAT[g.category].ic, "sm")}</div>`).join("")}</div>`;
}
function renderList() {
  const list = visible();
  if (!list.length) { $("#groups").innerHTML = `<div class="empty small">لا توجد نتائج مطابقة للتصفية</div>`; return; }
  $("#groups").innerHTML = list.slice(0, S.shown).map((g) => {
    const nsel = g.files.filter((f) => S.sel.has(f.path)).length;
    return `<div class="g ${g.id === S.cur ? "on" : ""}" data-gid="${g.id}">${stackHtml(g)}
      <div style="min-width:0"><div class="nm">${esc(baseName(g.files[0].path))}</div>
      <div class="row" style="gap:6px;margin-top:3px"><span class="tag">${CAT[g.category].label}</span>
      <span class="small">${g.files.length} نسخ × ${fmtSize(g.files[0].size)}</span>${nsel ? `<span class="sel">· ${nsel} محدد</span>` : ""}</div></div>
      <div class="w">${fmtSize(g.wasted)}</div></div>`;
  }).join("") + (list.length > S.shown ? `<button class="btn ghost sm" style="margin:10px auto;display:flex" id="moreG">عرض ${num(list.length - S.shown)} إضافية</button>` : "");
}
function fileCard(g, f, i) {
  const del = S.sel.has(f.path);
  const keepBest = i === g.keep;
  const cat = catOf(f.path);
  const thumb = g.category === "image" || g.category === "video";
  const facts = [];
  if (keepBest) facts.push(`<span class="fact best">الاقتراح</span>`);
  if (f.width) facts.push(`<span class="fact ltr">${f.width}×${f.height}</span>`);
  facts.push(`<span class="fact">${fmtDate(f.mtime)}</span>`);
  const canPlay = ["image", "video", "audio"].includes(cat);
  return `<div class="fcard ${del ? "del" : "keep"}">
    <div class="pv" data-view="${esc(f.path)}" style="${thumb ? `background-image:url('${thumbUrl(f.path)}')` : ""}">
      <span class="badge">${del ? "للحذف" : "يُحتفظ به"}</span>
      ${cat === "video" || cat === "audio" ? `<div class="play">${icon("playc", "sm")}</div>` : thumb ? "" : icon(CAT[g.category].ic, "lg")}
      ${f.duration ? `<span class="dur">${fmtDur(f.duration)}</span>` : ""}
    </div>
    <div class="finfo"><b class="ltr">${esc(baseName(f.path))}</b><div class="fpath ltr" title="${esc(f.path)}">${esc(shortDir(f.path))}</div><div class="facts">${facts.join("")}</div></div>
    <div class="factions">
      <button data-reveal="${esc(f.path)}">${icon("folder", "sm")} الموقع</button>
      ${canPlay ? `<button data-view="${esc(f.path)}">${icon("eye", "sm")} عرض</button>` : `<button data-openf="${esc(f.path)}">${icon("open", "sm")} فتح</button>`}
      <button class="tog" data-toggle="${esc(f.path)}">${del ? icon("keep", "sm") + " الاحتفاظ" : icon("trash", "sm") + " حذف"}</button>
    </div></div>`;
}
function renderDetail() {
  const g = S.groups.find((x) => x.id === S.cur);
  if (!g) { $("#detail").innerHTML = `<div class="empty small">اختر مجموعة من القائمة</div>`; return; }
  $("#detail").innerHTML = `
    <div class="dhead"><h2 class="ltr">${esc(baseName(g.files[0].path))}</h2>
      <span class="tag">${CAT[g.category].label} متطابق 100%</span>
      <span class="small" style="margin-right:auto">هدر <b style="color:var(--red)">${fmtSize(g.wasted)}</b></span></div>
    <div class="compare">${g.files.map((f, i) => fileCard(g, f, i)).join("")}</div>
    <div class="smart">${icon("sparkle", "lg")}
      <div><b>اقتراح بصمة:</b> <span class="small">الاحتفاظ بـ <b class="ltr">${esc(baseName(g.files[g.keep].path))}</b> — ${esc(g.reason)}، ونقل البقية إلى سلة المحذوفات.</span></div>
      <button class="btn sm" id="applySmart" style="margin-right:auto">تطبيق</button></div>`;
}
function selectedInfo(set, groups) {
  let size = 0;
  const sizes = new Map();
  groups.forEach((g) => g.files.forEach((f) => sizes.set(f.path, f.size)));
  set.forEach((p) => size += sizes.get(p) || 0);
  return size;
}
function toggleFile(g, path) {
  if (S.sel.has(path)) S.sel.delete(path);
  else {
    if (g.files.every((f) => f.path === path || S.sel.has(f.path))) return toast("يجب الاحتفاظ بنسخة واحدة على الأقل من كل مجموعة", "x");
    S.sel.add(path);
  }
  renderDetail(); renderList(); updateDock();
}
function applySmart(g) {
  g.files.forEach((f, i) => { if (i === g.keep) S.sel.delete(f.path); else S.sel.add(f.path); });
}
$("#filters").addEventListener("click", (e) => { const c = e.target.closest("[data-filter]"); if (!c) return; S.filter = c.dataset.filter; S.shown = 200; renderResults(); });
$("#filters").addEventListener("change", (e) => { if (e.target.id === "sortSel") { S.sort = e.target.value; renderList(); } });
let searchT;
$("#search").addEventListener("input", (e) => { clearTimeout(searchT); searchT = setTimeout(() => { S.search = e.target.value; renderList(); }, 200); });
$("#groups").addEventListener("click", (e) => {
  if (e.target.id === "moreG") { S.shown += 200; return renderList(); }
  const row = e.target.closest("[data-gid]"); if (!row) return;
  S.cur = +row.dataset.gid; renderList(); renderDetail();
});
$("#detail").addEventListener("click", (e) => {
  const g = S.groups.find((x) => x.id === S.cur); if (!g) return;
  const t = e.target.closest("[data-toggle],[data-view],[data-reveal],[data-openf],#applySmart"); if (!t) return;
  if (t.id === "applySmart") { applySmart(g); renderDetail(); renderList(); updateDock(); return toast("تم تطبيق الاقتراح على هذه المجموعة"); }
  if (t.dataset.toggle) return toggleFile(g, t.dataset.toggle);
  if (t.dataset.view) return openViewer(t.dataset.view);
  if (t.dataset.reveal) return api("/api/open", { path: t.dataset.reveal, mode: "folder" }).catch((er) => toast(er.message, "x"));
  if (t.dataset.openf) return api("/api/open", { path: t.dataset.openf }).catch((er) => toast(er.message, "x"));
});
$("#smartAll").addEventListener("click", () => {
  const list = visible();
  list.forEach(applySmart);
  renderList(); renderDetail(); updateDock();
  toast(`تم تحديد النسخ المكررة في ${num(list.length)} مجموعة مع الاحتفاظ بنسخة من كل منها`, "sparkle");
});
$("#clearSel").addEventListener("click", () => { S.sel.clear(); renderList(); renderDetail(); updateDock(); });
$("#exportBtn").addEventListener("click", async () => {
  try { const r = await api("/api/export", {}); toast("تم حفظ التقرير في مجلد المستندات"); } catch (e) { toast(e.message, "x"); }
});

/* ================================================================ شريط التحديد والعمليات */
function dockCtx() {
  if (S.screen === "results") return { set: S.sel, size: selectedInfo(S.sel, S.groups) };
  if (S.screen === "tools" && S.tools) {
    const sizes = new Map([...S.tools.large, ...(S.tools.old || [])].map((x) => [x.path, x.size]));
    let size = 0; S.tsel.forEach((p) => size += sizes.get(p) || 0);
    return { set: S.tsel, size };
  }
  return null;
}
function updateDock() {
  const c = dockCtx();
  const show = !!(c && c.set.size);
  $("#dock").classList.toggle("show", show);
  if (show) { $("#dkCount").textContent = num(c.set.size); $("#dkSize").textContent = fmtSize(c.size); }
}
async function act(action) {
  const c = dockCtx(); if (!c || !c.set.size) return;
  const paths = [...c.set];
  let dest = S.info.review_folder;
  let ok;
  if (action === "recycle") {
    ok = await confirmBox("نقل إلى سلة المحذوفات", `<p>سيتم نقل <b>${num(paths.length)}</b> عنصر إلى سلة المحذوفات (${fmtSize(c.size)}).</p>
      <p class="small">يمكن استعادتها في أي وقت من شاشة السجل أو من سلة المحذوفات. قد ينبهك ويندوز إلى أن الملفات الموجودة على وحدات تخزين خارجية ستُحذف نهائياً.</p>`, "نقل إلى السلة", true);
  } else {
    ok = await confirmBox("نقل إلى مجلد المراجعة", `<p>سيتم نقل <b>${num(paths.length)}</b> عنصر إلى المجلد التالي لمراجعتها لاحقاً:</p>
      <div class="excl ltr" id="destLbl">${esc(dest)}</div>${S.info.features.window ? `<button class="btn ghost sm" id="chDest" style="margin-top:8px">اختيار مجلد آخر</button>` : ""}`, "نقل");
  }
  if (!ok) return;
  if (action === "move") dest = $("#destLbl")?.dataset.path || dest;
  try {
    const r = await api("/api/act", { paths, action, dest });
    const gone = new Set(r.done);
    if (S.screen === "results") {
      S.groups.forEach((g) => { g.files = g.files.filter((f) => !gone.has(f.path)); });
      S.groups = S.groups.filter((g) => g.files.length > 1);
      await loadResults();
      gone.forEach((p) => S.sel.delete(p));
      renderResults();
    } else {
      S.tools.large = S.tools.large.filter((x) => !gone.has(x.path));
      S.tools.empty = S.tools.empty.filter((x) => !gone.has(x));
      if (S.tools.old) S.tools.old = S.tools.old.filter((x) => !gone.has(x.path));
      gone.forEach((p) => S.tsel.delete(p));
      renderTools();
    }
    updateDock(); refreshInfo();
    if (r.failed.length) toast(`نجح ${num(r.done.length)}، وتعذّر ${num(r.failed.length)}: ${r.failed[0].error}`, "x");
    else toast(action === "recycle" ? `تم نقل ${num(r.done.length)} عنصر إلى سلة المحذوفات — يمكن استعادتها من السجل` : `تم نقل ${num(r.done.length)} عنصر إلى مجلد المراجعة`);
  } catch (e) { toast(e.message, "x"); }
}
$("#dkRecycle").addEventListener("click", () => act("recycle"));
$("#dkMove").addEventListener("click", () => act("move"));
$("#mBody").addEventListener("click", async (e) => {
  if (e.target.id !== "chDest") return;
  try { const r = await api("/api/pick_folder", {}); if (r.path) { $("#destLbl").textContent = r.path; $("#destLbl").dataset.path = r.path; } } catch (er) { toast(er.message, "x"); }
});

/* ================================================================ العارض */
function openViewer(path) {
  const cat = catOf(path);
  let inner = "";
  if (cat === "image") inner = `<img src="${mediaUrl(path)}" onerror="this.src='${thumbUrl(path)}'">`;
  else if (cat === "video") inner = `<video src="${mediaUrl(path)}" controls autoplay onerror="this.outerHTML='<div class=&quot;modal&quot;><p>لا يمكن تشغيل هذه الصيغة داخل البرنامج.</p></div>'"></video>`;
  else if (cat === "audio") inner = `<div class="modal" style="text-align:center">${icon("music", "lg")}<p style="margin:10px 0" class="ltr">${esc(baseName(path))}</p><audio src="${mediaUrl(path)}" controls autoplay></audio></div>`;
  $("#viewer").innerHTML = `<button class="close" id="vClose">${icon("x", "sm")}</button>${inner}<div class="cap ltr">${esc(path)}</div>`;
  $("#viewerBg").classList.add("show");
}
function closeViewer() { $("#viewerBg").classList.remove("show"); $("#viewer").innerHTML = ""; }
$("#viewerBg").addEventListener("click", (e) => { if (e.target.id === "viewerBg" || e.target.closest("#vClose")) closeViewer(); });
document.addEventListener("keydown", (e) => {
  // نافذة البرنامج ما بتدعم F5 لحالها، فبنعمله إحنا (الفحص بيضل شغال بالخلفية)
  if (e.key === "F5" || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "r")) { e.preventDefault(); location.reload(); return; }
  if (e.key !== "Escape") return;
  if ($("#viewerBg").classList.contains("show")) closeViewer();
  else if ($("#modalBg").classList.contains("show")) $("#mCancel").click();
});

/* ================================================================ الأدوات */
let toolsTimer;
$("#toolsRun").addEventListener("click", async () => {
  if (!S.settings.roots.length) return toast("حدد المواقع أولاً من قسم الملفات المكررة", "x");
  try { await api("/api/tools/start", { ...S.settings, old_days: +$("#oldDays").value }); S.tsel.clear(); S.tools = null; toolsTimer = setInterval(tickTools, 400); tickTools(); }
  catch (e) { toast(e.message, "x"); }
});
async function tickTools() {
  const st = await api("/api/tools/status").catch(() => null); if (!st) return;
  if (st.phase === "scanning") {
    $("#toolsBody").innerHTML = `<div class="glass empty"><div class="prog indet" style="width:120px;height:120px"><svg viewBox="0 0 260 260"><circle cx="130" cy="130" r="116" stroke="url(#pg)" stroke-width="16" fill="none" stroke-linecap="round" stroke-dasharray="729" stroke-dashoffset="560"/></svg></div>
      <p style="margin-top:14px">تم فحص ${num(st.files_seen)} ملف...</p><p class="small ltr" style="margin-top:4px">${esc(st.current || "")}</p>
      <button class="btn ghost sm" style="margin-top:14px" onclick="api('/api/tools/cancel',{})">إلغاء</button></div>`;
    $("#toolsRun").disabled = true;
    return;
  }
  clearInterval(toolsTimer); $("#toolsRun").disabled = false;
  if (st.phase === "done") { S.tools = await api("/api/tools/result"); renderTools(); }
  else { S.tools = null; renderTools(); if (st.phase === "error") toast(st.error || "حدث خطأ", "x"); }
}
function renderTools() {
  $$("[data-ttab]").forEach((c) => c.classList.toggle("on", c.dataset.ttab === S.ttab));
  const t = S.tools;
  if (!t) {
    $("#toolsBody").innerHTML = `<div class="glass empty"><div class="big">🧰</div><h3>اضغط «فحص» للبدء</h3><p class="small" style="margin-top:6px">سيتم البحث في المواقع المحددة عن أكبر 200 ملف وعن المجلدات الفارغة.</p></div>`;
    return updateDock();
  }
  if (S.ttab === "large" || S.ttab === "old") {
    const L = S.ttab === "old" ? (t.old || []) : t.large;
    if (S.ttab === "old" && !L.length) { $("#toolsBody").innerHTML = `<div class="glass empty"><div class="big">✨</div><h3>لا توجد ملفات قديمة كبيرة</h3><p class="small" style="margin-top:6px">ملفات أكبر من 10 م.ب لم تُعدَّل منذ المدة المحددة.</p></div>`; return updateDock(); }
    if (!L.length) { $("#toolsBody").innerHTML = `<div class="glass empty small">لم يُعثر على ملفات</div>`; return updateDock(); }
    const max = L[0].size;
    $("#toolsBody").innerHTML = (S.ttab === "old" ? `<p class="small" style="margin-bottom:10px">ملفات أكبر من 10 م.ب لم تُعدَّل منذ ${esc($("#oldDays").selectedOptions[0].text)} أو أكثر. راجعها قبل حذفها، فقد تكون أرشيفاً مهماً.</p>` : "") + `<div class="glass tbl">${L.map((x) => {
      const on = S.tsel.has(x.path), th = x.category === "image" || x.category === "video";
      return `<div class="tr"><span class="cbx ${on ? "on" : ""}" data-tsel="${esc(x.path)}"></span>
        <div class="thumb" style="${th ? `background-image:url('${thumbUrl(x.path)}')` : ""}">${th ? "" : icon(CAT[x.category]?.ic || "file", "sm")}</div>
        <div style="min-width:0"><div class="nm ltr">${esc(baseName(x.path))}</div><div class="pth ltr" title="${esc(x.path)}">${esc(shortDir(x.path))}${S.ttab === "old" ? " · آخر تعديل " + fmtDate(x.mtime) : ""}</div><div class="sizebar" style="width:${Math.max(3, (x.size / max) * 100)}%"></div></div>
        <b style="white-space:nowrap">${fmtSize(x.size)}</b>
        <div class="row"><button class="btn ghost sm" data-treveal="${esc(x.path)}">${icon("folder", "sm")}</button>${["image", "video", "audio"].includes(catOf(x.path)) ? `<button class="btn ghost sm" data-tview="${esc(x.path)}">${icon("eye", "sm")}</button>` : ""}</div></div>`;
    }).join("")}</div>`;
  } else {
    if (!t.empty.length) { $("#toolsBody").innerHTML = `<div class="glass empty"><div class="big">✨</div><h3>لا توجد مجلدات فارغة</h3></div>`; return updateDock(); }
    $("#toolsBody").innerHTML = `<div class="row" style="margin-bottom:10px"><button class="btn ghost sm" id="selAllEmpty">حدد الكل (${num(t.empty.length)})</button><span class="small">يُعدّ المجلد فارغاً فقط إذا لم يحتوِ على أي ملف، بما في ذلك مجلداته الفرعية</span></div>
      <div class="glass tbl">${t.empty.map((d) => `<div class="tr"><span class="cbx ${S.tsel.has(d) ? "on" : ""}" data-tsel="${esc(d)}"></span><div class="thumb">${icon("folder", "sm")}</div>
        <div style="min-width:0"><div class="nm ltr">${esc(baseName(d))}</div><div class="pth ltr" title="${esc(d)}">${esc(shortDir(d))}</div></div><span></span>
        <button class="btn ghost sm" data-treveal="${esc(d)}">${icon("folder", "sm")}</button></div>`).join("")}</div>`;
  }
  updateDock();
}
$$("[data-ttab]").forEach((c) => c.addEventListener("click", () => { S.ttab = c.dataset.ttab; S.tsel.clear(); renderTools(); }));
$("#toolsBody").addEventListener("click", (e) => {
  const t = e.target.closest("[data-tsel],[data-treveal],[data-tview],#selAllEmpty"); if (!t) return;
  if (t.id === "selAllEmpty") { S.tools.empty.forEach((d) => S.tsel.add(d)); return renderTools(); }
  if (t.dataset.tsel) { S.tsel.has(t.dataset.tsel) ? S.tsel.delete(t.dataset.tsel) : S.tsel.add(t.dataset.tsel); return renderTools(); }
  if (t.dataset.treveal) return api("/api/open", { path: t.dataset.treveal, mode: "folder" }).catch((er) => toast(er.message, "x"));
  if (t.dataset.tview) return openViewer(t.dataset.tview);
});

/* ================================================================ السجل */
async function loadHistory() {
  const r = await api("/api/history").catch(() => null); if (!r) return;
  S.hist = r.items; S.hsel = new Set([...S.hsel].filter((id) => S.hist.some((h) => h.id === id && !h.restored)));
  renderHistory();
}
function renderHistory() {
  $("#restoreSel").disabled = !S.hsel.size;
  $("#restoreSel").innerHTML = icon("undo", "sm") + (S.hsel.size ? ` استعادة المحدد (${num(S.hsel.size)})` : " استعادة المحدد");
  if (!S.hist.length) { $("#histBody").innerHTML = `<div class="glass empty"><div class="big">🗂️</div><h3>السجل فارغ</h3><p class="small" style="margin-top:6px">ستظهر هنا جميع العمليات المنفذة، مع إمكانية استعادة الملفات.</p></div>`; return; }
  const days = new Map();
  S.hist.forEach((h) => { const d = new Date(h.ts * 1000).toLocaleDateString("ar-EG-u-nu-latn", { weekday: "long", day: "numeric", month: "long" }); if (!days.has(d)) days.set(d, []); days.get(d).push(h); });
  $("#histBody").innerHTML = `<div class="glass tbl">${[...days.entries()].map(([d, items]) => `<div class="day">${esc(d)}</div>` + items.map((h) => {
    const on = S.hsel.has(h.id);
    if (h.action === "clean") return `<div class="tr"><span></span><div class="thumb">${icon("sparkles", "sm")}</div>
      <div style="min-width:0"><div class="nm">تنظيف: ${esc(h.path)}</div><div class="small">حُذف نهائياً · ${fmtTime(h.ts)}</div></div>
      <b style="color:var(--green);white-space:nowrap">+${fmtSize(h.size)}</b><span></span></div>`;
    if (h.action === "shred") return `<div class="tr"><span></span><div class="thumb">${icon("shred", "sm")}</div>
      <div style="min-width:0"><div class="nm">حذف نهائي: ${shFiles(parseInt(h.path) || 0)}</div><div class="small">لا تُحفظ أسماء الملفات ولا يمكن استعادتها · ${fmtTime(h.ts)}</div></div>
      <b style="white-space:nowrap">${fmtSize(h.size)}</b><span></span></div>`;
    return `<div class="tr ${h.restored ? "dim" : ""}">${h.restored ? "<span></span>" : `<span class="cbx ${on ? "on" : ""}" data-hsel="${h.id}"></span>`}
      <div class="thumb">${icon({ recycle: "trash", compress: "compress", organize: "organize", regdel: "db", taskdel: "calendar" }[h.action] || "folder", "sm")}</div>
      <div style="min-width:0"><div class="nm ltr">${esc(baseName(h.path))}</div><div class="pth ltr" title="${esc(h.path)}">${esc(shortDir(h.path))}</div>
        <div class="small">${{ recycle: "نُقل إلى سلة المحذوفات", move: "نُقل إلى مجلد المراجعة", compress: "ضُغط، والأصل في سلة المحذوفات", organize: "نُقل بواسطة منظم الملفات", regdel: "حُذف من السجل، مع نسخة احتياطية", taskdel: "حُذفت المهمة المجدولة، مع نسخة احتياطية" }[h.action] || ""} · ${fmtTime(h.ts)}${h.size ? " · " + fmtSize(h.size) : ""}</div></div>
      <span>${h.restored ? `<span class="tag">تمت الاستعادة</span>` : ""}</span>
      ${h.restored ? "<span></span>" : `<button class="btn ghost sm" data-restore="${h.id}">${icon("undo", "sm")} استعادة</button>`}</div>`;
  }).join("")).join("")}</div>`;
}
async function restore(ids) {
  try {
    const r = await api("/api/restore", { ids });
    ids.forEach((id) => S.hsel.delete(id));
    await loadHistory(); refreshInfo();
    if (r.failed.length) toast(`تمت استعادة ${num(r.restored.length)}، وتعذّر ${num(r.failed.length)}: ${r.failed[0].error}`, "x");
    else toast(`تمت استعادة ${num(r.restored.length)} عنصر إلى موقعه الأصلي`, "undo");
  } catch (e) { toast(e.message, "x"); }
}
$("#histBody").addEventListener("click", (e) => {
  const t = e.target.closest("[data-hsel],[data-restore]"); if (!t) return;
  if (t.dataset.restore) return restore([+t.dataset.restore]);
  const id = +t.dataset.hsel; S.hsel.has(id) ? S.hsel.delete(id) : S.hsel.add(id); renderHistory();
});
$("#restoreSel").addEventListener("click", () => restore([...S.hsel]));

/* ================================================================ الإعدادات */
function renderSettings() {
  const s = S.settings;
  $("#aboutLine").textContent = `${S.info.name} — الإصدار ${S.info.version}`;
  $("#setBody").innerHTML = `
    <div class="setrow"><div class="grow"><b>المظهر</b><span class="small">خيار «النظام» يتبع إعدادات مظهر ويندوز تلقائياً</span></div>
      <div class="seg">${[["system", "النظام"], ["dark", "داكن"], ["light", "فاتح"]].map(([k, l]) => `<button class="${s.theme === k ? "on" : ""}" data-theme-set="${k}">${l}</button>`).join("")}</div></div>
    <div class="setrow"><div class="grow"><b>تجاهل مجلدات النظام والبرامج</b><span class="small">مثل Windows وProgram Files وAppData. يُنصح بإبقاء هذا الخيار مفعّلاً لتجنب حذف ملفات ضرورية للنظام</span></div>
      <span class="switch ${s.skip_system ? "on" : ""}" data-sw="skip_system"></span></div>
    <div class="setrow" style="align-items:flex-start"><div class="grow"><b>المجلدات المستثناة</b><span class="small">لن يشمل الفحص أي مجلد مدرج هنا</span>
      ${s.exclusions.map((p) => `<div class="excl"><span class="ltr grow">${esc(p)}</span><span style="cursor:pointer" data-unexcl="${esc(p)}">${icon("x", "sm")}</span></div>`).join("") || `<div class="small" style="margin-top:8px;color:var(--dim)">لا توجد استثناءات</div>`}</div>
      <button class="btn ghost sm" id="addExcl">${icon("plus", "sm")} إضافة</button></div>
    <div class="setrow"><div class="grow"><b>ذاكرة البصمات</b><span class="small">تحتفظ بصمة ببصمات ${num(S.info.cache)} ملف لتسريع الفحص. امسحها لإجراء فحص كامل من البداية</span></div>
      <button class="btn ghost sm" id="clearCache">مسح الذاكرة</button></div>
    <div class="setrow"><div class="grow"><b>التحقق من التحديثات تلقائياً</b><span class="small">يتحقق البرنامج من توفر إصدار جديد عند كل تشغيل</span></div>
      <span class="switch ${s.auto_update !== false ? "on" : ""}" data-sw="auto_update"></span></div>
    <div id="setExtra"></div>
    <div class="setrow" id="updRow" style="border-top:1px solid var(--line)"></div>`;
  if (window.renderUpdateRow) renderUpdateRow();
  if (window.renderExtraSettings) renderExtraSettings();
}
$("#setBody").addEventListener("click", async (e) => {
  const t = e.target.closest("[data-theme-set],[data-sw],[data-unexcl],#addExcl,#clearCache"); if (!t) return;
  if (t.dataset.sw === "auto_update") { saveSettings({ auto_update: S.settings.auto_update === false }); return renderSettings(); }
  if (t.dataset.themeSet) { saveSettings({ theme: t.dataset.themeSet }); applyTheme(); }
  else if (t.dataset.sw) saveSettings({ [t.dataset.sw]: !S.settings[t.dataset.sw] });
  else if (t.dataset.unexcl) saveSettings({ exclusions: S.settings.exclusions.filter((p) => p !== t.dataset.unexcl) });
  else if (t.id === "addExcl") return addFolder((p) => { if (!S.settings.exclusions.includes(p)) saveSettings({ exclusions: [...S.settings.exclusions, p] }); renderSettings(); });
  else if (t.id === "clearCache") {
    if (!(await confirmBox("مسح ذاكرة البصمات؟", "<p>سيعيد الفحص القادم حساب جميع البصمات، مما يستغرق وقتاً أطول. لن تتأثر ملفاتك.</p>", "مسح"))) return;
    await api("/api/clear_cache", {}); await refreshInfo(); toast("تم مسح الذاكرة");
  }
  renderSettings();
});

/* ================================================================ البداية */
async function refreshInfo() {
  S.info = await api("/api/info");
  if (!S.settings) S.settings = S.info.settings;
  renderStats();
}
async function init() {
  hydrateIcons();
  await refreshInfo();
  if (!S.settings.roots.length) {
    S.settings.roots = S.info.roots.filter((r) => r.kind === "folder" && ["download", "desktop", "photo", "docs"].includes(r.icon)).map((r) => r.path);
  }
  applyTheme(); greet(); renderPlaces(); renderTypes();
  const st = await api("/api/status");
  if (["scanning", "quick", "full", "meta"].includes(st.phase)) pollScan();
  else if (st.phase === "done") await loadResults();
  go("dash");
  shellTake();
}
/* بعد تحميل كل ملفات الواجهة: init بتستعمل دوال من الملفات اللي بعد هاد الملف */
document.addEventListener("DOMContentLoaded", () => init().catch((e) => toast("تعذّر الاتصال بالمحرك: " + e.message, "x")));
