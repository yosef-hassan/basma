# -*- coding: utf-8 -*-
"""خادم بصمة المحلي: بيربط الواجهة بالمحرك. بيسمع على 127.0.0.1 بس."""
import json
import mimetypes
import os
import shutil
import string
import time
import uuid
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import backup, camwatch, changes, game, guard, lan, maint, netmon, nettest, perf, phone, pup, pwned, ransom, shellmenu, shred, tray as traymod, usbguard, weekly
import threading
from . import vault as vaultmod
from .elevate import run_admin_ps
from . import actions, apps, compress, privacy, schedule, security, traces, media, organize, space, startup, swupdate, system, updater
from .engine import ALL_CATS, EXT_TO_CAT, Scanner, ToolsJob, norm
from .store import Store, data_dir

APP_NAME = "بصمة"
VERSION = "1.5.0"
UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")

STORE = Store()
SCANNER = Scanner(STORE)
TOOLS = ToolsJob()
TEMP = system.TempJob()
SYSF = system.SysFilesJob()
HEALTH = system.HealthJob()
SPACE = space.SpaceJob()
COMP = compress.CompressJob(STORE)
UPDATER = updater.Updater(VERSION)
RESTORE = maint.Restore(STORE)
REPAIR = maint.RepairJob(STORE, RESTORE)
PERF = perf.Perf()
THERMAL = perf.Thermal()
_BAT = {"data": None, "ts": 0}


def _rp_before_uninstall(name):
    desc = RESTORE.auto_desc(f"إلغاء تثبيت {name}")
    if not desc:
        return None
    r = run_admin_ps(maint.RP_FUNCS + "\n$r = New-BasmaRP $P.rp\nDone @{ ok = $true; rp = $r }", {"rp": desc}, timeout=600)
    RESTORE.mark_auto(desc, r.get("rp"))
    return r.get("rp")

APPS = apps.AppsJob()
SHRED = shred.Shredder(STORE)
APPS.before_hook = _rp_before_uninstall
STARTUP = startup.StartupJob()
SWUP = swupdate.SwUpdateJob()
PRIV = privacy.PrivacyJob()
SEC = security.SecurityJob()
WINDOW = {"w": None, "show": None, "tray": None}  # بيتعبوا من __main__ لما تكون النافذة والأيقونة شغالين


def notify(title, msg, kind="info", progress=None):
    """إشعار ويندوز الحديث بشعار بصمة، وإذا ما توفر بنرجع لبالون أيقونة الساعة."""
    from . import toast
    t = WINDOW.get("tray")
    if t:
        t.log = (t.log + [{"ts": time.time(), "title": title, "msg": msg}])[-20:]

    def run():
        try:
            if toast.show(title, msg, kind, progress, on_open=WINDOW.get("show")):
                return
        except Exception:  # noqa: BLE001
            pass
        if t:
            t.notify(title, msg)
    threading.Thread(target=run, daemon=True).start()


def _sw_items():
    """عناصر التحديثات مع أيقونة البرنامج المثبت المطابق بالاسم."""
    items = SWUP.get_items()
    if not items:
        return items
    if APPS.get().get("phase") == "idle" and not APPS.get_items():
        APPS.start()  # الأيقونات بتيجي من قائمة البرامج المثبتة
    with APPS.lock:
        known = [(apps.norm_name(a["name"]), a["id"]) for a in APPS.items if a["id"] in APPS.icons]
    for x in items:
        n = apps.norm_name(x["name"])
        tail = apps.norm_name(x["id"].split(".")[-1]) if "." in x["id"] else ""
        hit = next((i for an, i in known if an == n), None) \
            or next((i for an, i in known if n and (an.startswith(n) or n.startswith(an)) and min(len(an), len(n)) >= 4), None) \
            or next((i for an, i in known if tail and len(tail) >= 4 and an.startswith(tail)), None)
        x["icon"] = hit
    return items


def _collect():
    """حالة الجهاز للتقرير الأسبوعي والإشعارات."""
    out = {"threats": (SEC.result or {}).get("open_threats") or 0,
           "updates": len(SWUP.items) if SWUP.get().get("phase") == "done" else None}
    if HEALTH.result:
        out["disks_bad"] = [(d["name"] or "") + (" (" + ", ".join(d["letters"]) + ")" if d["letters"] else "")
                            for d in HEALTH.result["disks"] if d["state"] == "bad"]
        out["problems"] = len(HEALTH.result["problems"])
    if TEMP.result is not None and HEALTH.result is not None:
        try:
            out["score"] = dashboard()["score"]
        except Exception:  # noqa: BLE001
            pass
    return out


GUARD = guard.DownloadGuard(STORE, notify)
GAME = game.GameMode(STORE, notify)
WEEKLY = weekly.Weekly(STORE, notify, _collect)
NET = nettest.NetTest(STORE)
CAM = camwatch.CamWatch(STORE, notify)
VAULT = vaultmod.Vault(STORE, notify)
NETMON = netmon.NetMon(STORE)
LAN = lan.Lan(STORE, notify)
USB = usbguard.UsbGuard(STORE, notify)
RANSOM = ransom.Ransom(STORE)
CHANGES = changes.Changes()
BACKUP = backup.Backup(STORE, notify)
PHONE = phone.PhoneLink(data_dir(), os.environ.get("BASMA_PHONE_DIR") or os.path.join(os.path.expanduser("~"), "Pictures", "Basma"))
THUMBS = OrderedDict()


def _vault_shield(is_open):
    """والخزنة مفتوحة: نافذة بصمة ما بتبين بلقطات الشاشة ولا بمشاركتها."""
    try:
        vaultmod.shield(is_open and VAULT.cfg()["shield"])
    except OSError:
        pass


VAULT.on_change = _vault_shield


def user_folder(name):
    home = os.path.expanduser("~")
    for base in (home, os.path.join(home, "OneDrive")):
        p = os.path.join(base, name)
        if os.path.isdir(p):
            return p
    return os.path.join(home, name)


def list_roots():
    roots = []
    if os.name == "nt":
        for L in string.ascii_uppercase:
            p = f"{L}:\\"
            if os.path.isdir(p):
                try:
                    u = shutil.disk_usage(p)
                    roots.append({"path": p, "label": f"القرص {L}:", "kind": "drive", "total": u.total, "used": u.used})
                except OSError:
                    pass
    for folder, label, icon in [("Desktop", "سطح المكتب", "desktop"), ("Documents", "المستندات", "docs"),
                                ("Downloads", "التنزيلات", "download"), ("Pictures", "الصور", "photo"),
                                ("Videos", "الفيديوهات", "video"), ("Music", "الموسيقى", "music")]:
        p = user_folder(folder)
        if os.path.isdir(p):
            roots.append({"path": p, "label": label, "kind": "folder", "icon": icon})
    return roots


def dedupe_roots(paths):
    uniq = {}
    for p in paths:
        full = os.path.abspath(p).rstrip("\\/") + os.sep
        uniq.setdefault(os.path.normcase(full), full)
    keys, keep = [], []
    for k in sorted(uniq, key=len):
        if not any(k.startswith(x) for x in keys):
            keys.append(k)
            keep.append(uniq[k])
    return keep


def allowed(path):
    return isinstance(path, str) and bool(path) and (SCANNER.is_allowed(path) or TOOLS.is_allowed(path)
                                                     or SPACE.contains(path) or norm(path) in COMP.allowed)


def export_excel(groups):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "المكررات"
    ws.sheet_view.rightToLeft = True
    head = ["المجموعة", "النوع", "الملف", "المجلد", "الحجم (م.ب)", "التاريخ", "الدقة", "المدة (ث)", "الاقتراح"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="5B3FD9")
        c.alignment = Alignment(horizontal="center")
    labels = {"image": "صور", "video": "فيديو", "audio": "صوت", "document": "مستندات", "other": "أخرى"}
    keep_fill = PatternFill("solid", fgColor="D9F7EA")
    for g in groups:
        for i, f in enumerate(g["files"]):
            res = f"{f['width']}×{f['height']}" if f.get("width") else ""
            ws.append([g["id"] + 1, labels.get(g["category"], ""), 
                       os.path.basename(f["path"]), os.path.dirname(f["path"]), round(f["size"] / 1048576, 2),
                       time.strftime("%Y-%m-%d %H:%M", time.localtime(f["mtime"])), res,
                       round(f["duration"], 1) if f.get("duration") else "",
                       "يُحتفظ بها" if i == g.get("keep") else "مكررة"])
            if i == g.get("keep"):
                for c in ws[ws.max_row]:
                    c.fill = keep_fill
    for col, w in zip("ABCDEFGHI", [10, 10, 38, 60, 12, 18, 12, 10, 10]):
        ws.column_dimensions[col].width = w
    folder = os.path.join(user_folder("Documents"), "تقارير بصمة")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime("تقرير-%Y-%m-%d-%H%M.xlsx"))
    wb.save(path)
    return path


class Handler(BaseHTTPRequestHandler):
    server_version = "Basma/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # ---------------------------------------------------------------- helpers
    def _host_ok(self):
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 50_000_000:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "forbidden"}, 403)
        u = urlparse(self.path)
        q = parse_qs(u.query)
        p = u.path
        if p == "/" or p.startswith("/ui/"):
            return self._static("index.html" if p == "/" else p[4:])
        if p == "/api/info":
            return self._json({
                "name": APP_NAME, "version": VERSION, "pid": os.getpid(), "roots": list_roots(), "settings": STORE.settings(),
                "stats": STORE.stats(), "cache": STORE.cache_count(),
                "features": {"pil": media.HAS_PIL, "cv": media.HAS_CV, "window": WINDOW["w"] is not None,
                             "ffmpeg": bool(compress.ffmpeg_path())}, "admin": system.is_admin(),
                "review_folder": os.path.join(user_folder("Documents"), "بصمة - للمراجعة"),
            })
        if p == "/api/status":
            return self._json(SCANNER.get())
        if p == "/api/results":
            return self._json(SCANNER.results())
        if p == "/api/history":
            return self._json({"items": STORE.list_history(), "stats": STORE.stats()})
        if p == "/api/tools/status":
            return self._json(TOOLS.get())
        if p == "/api/tools/result":
            return self._json(TOOLS.result or {"large": [], "empty": []})
        if p == "/api/dashboard":
            return self._json(dashboard())
        if p == "/api/live":
            return self._json(system.live())
        if p == "/api/health":
            return self._json({"status": HEALTH.get(), "result": HEALTH.result, "updates": HEALTH.updates_status()})
        if p == "/api/temp":
            return self._json({"status": TEMP.get(), "result": TEMP.result, "cleaning": TEMP.cleaning})
        if p == "/api/sysfiles":
            return self._json({"status": SYSF.get(), "result": SYSF.result, "busy": SYSF.busy})
        if p == "/api/space":
            return self._json({"status": SPACE.get(), "view": SPACE.view(q.get("p", [None])[0]) if SPACE.get().get("phase") == "done" else None})
        if p == "/api/compress":
            with COMP.lock:
                found, results = COMP.found, list(COMP.results)
            return self._json({"status": COMP.get(), "found": found, "results": results})
        if p == "/api/apps":
            return self._json({"status": APPS.get(), "items": APPS.get_items(), "task": APPS.task})
        if p == "/api/appicon":
            key = q.get("id", [""])[0]
            data = APPS.icons.get(key) or STARTUP.icons.get(key) or CAM.icons.get(key) or NETMON.icons.get(key)
            if not data:
                return self._json({"error": "not found"}, 404)
            return self._send(200, data, "image/png", {"Cache-Control": "max-age=86400"})
        if p == "/api/startup":
            return self._json({"status": STARTUP.get(), "items": STARTUP.get_items(), "admin": system.is_admin()})
        if p == "/api/swupdates":
            return self._json({"status": SWUP.get(), "items": _sw_items(), "busy": SWUP.busy()})
        if p == "/api/privacy":
            return self._json({"status": PRIV.get(), "result": PRIV.result})
        if p == "/api/perf":
            return self._json(PERF.sample())
        if p == "/api/power":
            return self._json(r_power())
        if p == "/api/restore":
            return self._json(RESTORE.state())
        if p == "/api/guard":
            return self._json(GUARD.state())
        if p == "/api/game":
            return self._json(GAME.state())
        if p == "/api/net":
            return self._json(NET.state())
        if p in SUITE_GET:
            r = _suite(lambda b: SUITE_GET[p]())({})
            return self._json(*r) if isinstance(r, tuple) else self._json(r)
        if p == "/api/cam":
            return self._json(CAM.state())
        if p == "/api/vault":
            return self._json({**VAULT.state(), "hello_can": vaultmod.hello_supported()})
        if p == "/api/shred":
            return self._json(SHRED.state())
        if p == "/api/pup":
            return self._json(r_pup())
        if p == "/api/weekly":
            return self._json({**WEEKLY.summary(), "cfg": WEEKLY.cfg()})
        if p == "/api/bg":
            return self._json({"autostart": traymod.get_autostart(), "can": traymod.autostart_cmd() is not None,
                               "tray": WINDOW.get("tray") is not None, "game": GAME.active(),
                               "shell_can": shellmenu.installed(), "win11": shellmenu.is_win11(), "classic": shellmenu.classic_on(), "intent": bool(INTENT["list"])})
        if p == "/api/repair":
            return self._json(REPAIR.state())
        if p == "/api/security":
            return self._json({"status": SEC.get(), "result": SEC.result, "task": SEC.task})
        if p == "/api/schedule":
            return self._json(r_schedule_get())
        if p == "/api/update":
            return self._json(UPDATER.status())
        if p == "/api/thumb":
            return self._thumb(q.get("p", [""])[0])
        if p == "/api/media":
            return self._media(q.get("p", [""])[0])
        return self._json({"error": "not found"}, 404)

    def _static(self, name):
        full = os.path.normpath(os.path.join(UI_DIR, name))
        if not full.startswith(UI_DIR) or not os.path.isfile(full):
            return self._json({"error": "not found"}, 404)
        with open(full, "rb") as f:
            data = f.read()
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, data, ctype, {"Cache-Control": "no-cache"})

    def _thumb(self, path):
        if not allowed(path) or not os.path.isfile(path):
            return self._json({"error": "not allowed"}, 404)
        cat = EXT_TO_CAT.get(os.path.splitext(path)[1].lower(), "other")
        key = norm(path)
        data = THUMBS.get(key)
        if data is None:
            try:
                data = media.thumbnail(path, cat)
            except Exception:
                data = None
            if not data:
                return self._json({"error": "no thumb"}, 404)
            THUMBS[key] = data
            while len(THUMBS) > 400:
                THUMBS.popitem(last=False)
        self._send(200, data, "image/jpeg", {"Cache-Control": "max-age=3600"})

    def _media(self, path):
        """تشغيل الفيديو والصوت جوا البرنامج، مع دعم التقديم (Range)."""
        if not allowed(path) or not os.path.isfile(path):
            return self._json({"error": "not allowed"}, 404)
        size = os.path.getsize(path)
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        code = 200
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].partition("-")
            if a:
                start = int(a)
                end = int(b) if b else size - 1
            elif b:
                start = max(0, size - int(b))
            end = min(end, size - 1)
            code = 206
        length = end - start + 1
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(512 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (ConnectionError, OSError):
            pass

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Basma") != "1":
            return self._json({"error": "forbidden"}, 403)
        try:
            body = self._body()
        except Exception:
            return self._json({"error": "bad json"}, 400)
        p = urlparse(self.path).path
        try:
            handler = ROUTES.get(p)
            if not handler:
                return self._json({"error": "not found"}, 404)
            res = handler(body)
            if isinstance(res, tuple):
                return self._json(res[0], res[1])
            return self._json(res)
        except Exception as e:
            return self._json({"error": str(e)}, 500)


# -------------------------------------------------------------------- routes
def r_settings(b):
    return {"settings": STORE.save_settings(b)}


def _scan_opts(b):
    s = STORE.settings()
    roots = [p for p in b.get("roots", s["roots"]) if isinstance(p, str) and os.path.isdir(p)]
    if not roots:
        raise ValueError("حدد موقعاً واحداً على الأقل")
    types = [t for t in b.get("types", s["types"]) if t in ALL_CATS]
    if not types:
        raise ValueError("حدد نوع ملفات واحداً على الأقل")
    return {
        "roots": dedupe_roots(roots), "types": types,
        "min_size": int(b.get("min_size", s["min_size"])),
        "skip_system": bool(b.get("skip_system", s["skip_system"])),
        "exclusions": s["exclusions"],
    }


def r_scan(b):
    try:
        opts = _scan_opts(b)
    except ValueError as e:
        return {"error": str(e)}, 400
    if not b.get("once"):  # فحص مجلد من الزر اليمين ما بيغيّر المواقع المحفوظة
        STORE.save_settings({k: b[k] for k in ("roots", "types", "min_size", "skip_system") if k in b})
    if not SCANNER.start(opts):
        return {"error": "يوجد فحص قيد التشغيل حالياً"}, 409
    return {"ok": True}


def r_tools_start(b):
    try:
        opts = _scan_opts(b)
    except ValueError as e:
        return {"error": str(e)}, 400
    opts["top"] = int(b.get("top", 200))
    opts["old_days"] = int(b.get("old_days", 365))
    if not TOOLS.start(opts):
        return {"error": "يوجد فحص قيد التشغيل حالياً"}, 409
    return {"ok": True}


def r_open(b):
    path = b.get("path", "")
    if not allowed(path) or not os.path.exists(path):
        return {"error": "not allowed"}, 403
    (actions.reveal if b.get("mode") == "folder" else actions.open_file)(path)
    return {"ok": True}


def r_act(b):
    """recycle أو move لمجموعة ملفات/مجلدات."""
    if SCANNER.running() or TOOLS.running():
        return {"error": "يُرجى الانتظار حتى اكتمال الفحص"}, 409
    paths = [x for x in b.get("paths", []) if isinstance(x, str)]
    action = b.get("action", "recycle")
    if action not in ("recycle", "move"):
        return {"error": "bad action"}, 400
    bad = [x for x in paths if not allowed(x)]
    if bad:
        return {"error": "بعض الملفات ليست من نتائج الفحص"}, 403
    if not SCANNER.guard(paths):
        return {"error": "يجب الاحتفاظ بنسخة واحدة على الأقل من كل مجموعة"}, 400
    dest = b.get("dest") or os.path.join(user_folder("Documents"), "بصمة - للمراجعة")
    batch = uuid.uuid4().hex[:10]
    done, failed = [], []
    for x in paths:
        try:
            size = os.path.getsize(x) if os.path.isfile(x) else 0
            if action == "recycle":
                actions.send_to_recycle_bin(x)
                STORE.add_history(x, size, "recycle", None, batch)
            else:
                to = actions.move_to_folder(x, dest)
                STORE.add_history(x, size, "move", to, batch)
            STORE.forget(norm(x))
            done.append(x)
        except Exception as e:
            failed.append({"path": x, "error": str(e)})
    SCANNER.remove_paths(done)
    TOOLS.remove_paths(done)
    return {"done": done, "failed": failed, "dest": dest if action == "move" else None}


def r_restore(b):
    ok, failed = [], []
    for hid in b.get("ids", []):
        h = STORE.get_history(int(hid))
        if not h or h["restored"]:
            continue
        try:
            if h["action"] == "recycle":
                actions.restore_from_recycle_bin(h["path"])
            elif h["action"] == "compress":
                # منبعد النسخة المضغوطة باسم مؤقت، منرجّع الأصل (آخر ملف انحذف بهالاسم)، وبعدين المضغوطة للسلة
                comp = h["dest"] if h["dest"] and os.path.exists(h["dest"]) else None
                aside = None
                if comp:
                    aside = comp + ".basma-old"
                    os.replace(comp, aside)
                try:
                    actions.restore_from_recycle_bin(h["path"])
                except Exception:
                    if aside:
                        os.replace(aside, comp)
                    raise
                if aside:
                    actions.send_to_recycle_bin(aside)
            elif h["action"] in ("regdel", "taskdel"):
                traces.restore(h["action"], h["dest"])
            elif h["action"] == "clean":
                raise OSError("لا يمكن استعادة الملفات المحذوفة نهائياً")
            else:
                actions.move_back(h["dest"], h["path"])
            STORE.mark_restored(h["id"])
            ok.append(h["id"])
        except Exception as e:
            failed.append({"id": h["id"], "path": h["path"], "error": str(e)})
    return {"restored": ok, "failed": failed}


def r_export(b):
    groups = SCANNER.results()["groups"]
    if not groups:
        return {"error": "لا توجد نتائج للتصدير"}, 400
    path = export_excel(groups)
    actions.reveal(path)
    return {"path": path}


def r_validate(b):
    p = b.get("path", "")
    return {"ok": isinstance(p, str) and os.path.isdir(p), "path": os.path.abspath(p) if p else ""}


def r_pick_folder(b):
    w = WINDOW["w"]
    if w is None:
        return {"error": "يُرجى إدخال المسار يدوياً"}, 400
    import webview
    res = w.create_file_dialog(webview.FOLDER_DIALOG)
    return {"path": res[0] if res else None}


def r_clear_cache(b):
    with STORE.lock:
        STORE.db.execute("DELETE FROM files")
    return {"ok": True}


def dashboard():
    lv = system.live()
    wasted = SCANNER.results()["summary"]["wasted"] if SCANNER.groups else int(STORE.get("last_wasted", 0) or 0)
    pts, items = system.score(lv, TEMP.result, HEALTH.result, wasted, SYSF.result)
    sec = SEC.result
    if sec:
        if sec.get("open_threats"):
            pts -= 20
            items.insert(0, {"sev": "bad", "title": "تهديدات أمنية تحتاج إلى إجراء",
                             "detail": f"اكتشف Microsoft Defender {sec['open_threats']} تهديد لم يُعالَج بعد", "go": "security", "minus": 20})
        for c in sec["checks"]:
            if c["key"] != "threats" and c["state"] == "bad":
                pts -= 12
                items.insert(0, {"sev": "bad", "title": c["title"], "detail": c["detail"], "go": "security", "minus": 12})
        pts = max(0, pts)
    ready = {"temp": TEMP.result is not None, "health": HEALTH.result is not None, "sysfiles": SYSF.result is not None}
    return {"score": pts, "items": items, "live": lv, "ready": ready, "admin": system.is_admin(),
            "stats": STORE.stats(), "dups": {"wasted": wasted, "groups": len(SCANNER.groups)},
            "health": HEALTH.result and {"disks": HEALTH.result["disks"], "gpus": HEALTH.result["gpus"],
                                          "problems": len(HEALTH.result["problems"]), "cpu": HEALTH.result["cpu"]}}


def r_temp_clean(b):
    keys = [k for k in b.get("keys", []) if isinstance(k, str)]
    if not keys:
        return {"error": "حدد عنصراً واحداً على الأقل للتنظيف"}, 400
    if TEMP.running():
        return {"error": "يُرجى الانتظار حتى اكتمال الحساب"}, 409
    return TEMP.clean(set(keys), STORE)


def r_sys_act(b):
    try:
        return SYSF.act(b.get("key", ""), STORE)
    except (PermissionError, RuntimeError, ValueError) as e:
        return {"error": str(e)}, 400


def r_elevate(b):
    if system.is_admin():
        return {"ok": True, "already": True}
    if not system.relaunch_as_admin():
        return {"error": "لم تتم الموافقة على صلاحيات المسؤول"}, 400
    # النسخة الجديدة اشتغلت كمدير، فبنسكّر هاي
    import threading
    def leave():
        # النسخة الجديدة بتستنى لحد ما هاي تسكّر، فبنقفل الخزنة ونحفظ على مهلنا
        try:
            VAULT.lock_now("exit")
            STORE.flush()
            if WINDOW["tray"]:
                WINDOW["tray"].stop()
        finally:
            os._exit(0)
    threading.Timer(0.5, leave).start()
    return {"ok": True}


def r_apps_uninstall(b):
    try:
        APPS.uninstall(str(b.get("id", "")))
    except (ValueError, RuntimeError) as e:
        return {"error": str(e)}, 400
    return {"ok": True}


def r_apps_leftovers(b):
    ids = [x for x in b.get("ids", []) if isinstance(x, str)]
    if not ids:
        return {"error": "لم يتم تحديد أي عنصر"}, 400
    batch = uuid.uuid4().hex[:10]
    done, failed = APPS.remove_traces(ids, actions.send_to_recycle_bin,
                                      lambda path, size, action, dest: STORE.add_history(path, size, action, dest, batch))
    return {"done": done, "failed": failed}


def r_startup_toggle(b):
    try:
        e = STARTUP.toggle(str(b.get("id", "")), bool(b.get("enabled")))
    except (ValueError, PermissionError) as ex:
        return {"error": str(ex)}, 400
    except OSError:
        return {"error": "تعذر تغيير حالة العنصر"}, 400
    return {"ok": True, "enabled": e["enabled"]}


def r_startup_reveal(b):
    e = next((x for x in STARTUP.get_items() if x["id"] == b.get("id")), None)
    if not e or e.get("missing") or not os.path.exists(e["path"]):
        return {"error": "الملف غير موجود"}, 404
    actions.reveal(e["path"])
    return {"ok": True}


def r_swup_install(b):
    try:
        ids = SWUP.install([x for x in b.get("ids", []) if isinstance(x, str)])
    except ValueError as e:
        return {"error": str(e)}, 400
    return {"ok": True, "ids": ids}


def r_privacy_clean(b):
    keys = [k for k in b.get("keys", []) if isinstance(k, str)]
    if not keys:
        return {"error": "حدد عنصراً واحداً على الأقل"}, 400
    rep = privacy.clean_traces(keys)
    freed = sum(x["freed"] for x in rep)
    if freed:
        STORE.add_history("آثار النشاط", freed, "clean", None, "privacy")
    PRIV.start()
    return {"report": rep, "freed": freed}


def r_privacy_set(b):
    try:
        privacy.set_setting(str(b.get("id", "")), bool(b.get("on")))
    except (ValueError, PermissionError) as e:
        return {"error": str(e)}, 400
    except OSError:
        return {"error": "تعذر تغيير الإعداد"}, 400
    with PRIV.lock:
        if PRIV.result:
            PRIV.result["settings"] = privacy.settings_list()
    return {"ok": True}


def r_security_run(b):
    try:
        SEC.run(str(b.get("kind", "")), b.get("path") if isinstance(b.get("path"), str) else None)
    except (ValueError, RuntimeError) as e:
        return {"error": str(e)}, 400
    return {"ok": True}


def r_power():
    if time.time() - _BAT["ts"] > 600:
        _BAT["data"], _BAT["ts"] = perf.battery_report(), time.time()
    live = None
    try:
        sb = perf.psutil.sensors_battery() if perf.psutil else None
        if sb:
            live = {"pct": sb.percent, "plugged": bool(sb.power_plugged),
                    "left": sb.secsleft if sb.secsleft not in (perf.psutil.POWER_TIME_UNLIMITED, perf.psutil.POWER_TIME_UNKNOWN) else None}
    except Exception:  # noqa: BLE001
        pass
    THERMAL.ensure_running()
    if THERMAL.last is None:
        THERMAL.read()
    return {"battery": _BAT["data"], "live": live, "thermal": THERMAL.state(),
            "alert": STORE.settings().get("temp_alert", True)}


def _guard(fn):
    try:
        return fn()
    except PermissionError as e:
        return {"error": str(e)}, 400
    except (OSError, RuntimeError, TimeoutError, ValueError) as e:
        return {"error": str(e)}, 500


def r_perf_kill(b):
    return _guard(lambda: {"ok": True, "n": PERF.kill(str(b.get("exe", "")))})


def r_restore_create(b):
    desc = str(b.get("desc") or "").strip() or "بصمة: نقطة يدوية"
    return _guard(lambda: {"ok": True, "info": RESTORE.create(desc, bool(b.get("enable")))})


def r_restore_open(b):
    return _guard(lambda: (RESTORE.open_wizard(), {"ok": True})[-1])


def r_repair_start(b):
    if not REPAIR.start():
        return {"error": "الإصلاح قيد التشغيل بالفعل"}, 409
    return {"ok": True}


def r_device_fix(b):
    from . import devfix
    did = str(b.get("id", ""))
    dev = next((p for p in (HEALTH.result or {}).get("problems", []) if p.get("id") == did), None)
    if not dev:
        return {"error": "لم يُعثر على الجهاز، يُرجى إعادة الفحص"}, 404
    try:
        rp = RESTORE.auto_desc(f"إصلاح {dev.get('name') or 'جهاز'}")
        res = devfix.apply_fix(dev, rp)
        if rp:
            RESTORE.mark_auto(rp, res.get("rp"))
    except PermissionError as e:
        return {"error": str(e)}, 400
    except (OSError, RuntimeError, TimeoutError) as e:
        return {"error": str(e)}, 500
    HEALTH.start()
    return res


def r_threats_remove(b):
    try:
        res = security.remove_threats()
    except PermissionError as e:
        return {"error": str(e)}, 400
    except (OSError, RuntimeError, TimeoutError) as e:
        return {"error": str(e)}, 500
    SEC.start()
    return res


def r_security_fix(b):
    try:
        res = security.fix(str(b.get("key", "")))
    except (ValueError, PermissionError, RuntimeError) as e:
        return {"error": str(e)}, 400
    except (OSError, KeyError):
        return {"error": "تعذر فتح الإعداد"}, 400
    if res == "fixed":
        SEC.start()
    return {"ok": True, "result": res}


def r_schedule_get():
    cfg = {**schedule.DEFAULT, **(STORE.get("schedule") or {})}
    return {"config": cfg, "task": schedule.task_info(), "runs": list(reversed(STORE.get("schedule_runs") or []))[:10],
            "temp_cats": [{"key": k, "name": n, "desc": d, "icon": ic} for k, n, d, ic, *_ , adm in system.TEMP_CATS if k in schedule.ALLOWED_TEMP],
            "privacy_cats": [{"key": t["key"], "name": t["name"], "desc": t["desc"], "icon": t["icon"]}
                             for t in (PRIV.result or {}).get("traces", []) if t["key"] in schedule.ALLOWED_PRIV]}


def r_schedule_save(b):
    c = b.get("config") or {}
    cfg = {**schedule.DEFAULT, **(STORE.get("schedule") or {})}
    if c.get("freq") in ("daily", "weekly", "monthly"):
        cfg["freq"] = c["freq"]
    if isinstance(c.get("day"), int) and 0 <= c["day"] <= 6:
        cfg["day"] = c["day"]
    import re as _re
    if isinstance(c.get("time"), str) and _re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", c["time"]):
        cfg["time"] = c["time"]
    if isinstance(c.get("temp"), list):
        cfg["temp"] = [k for k in c["temp"] if k in schedule.ALLOWED_TEMP]
    if isinstance(c.get("privacy"), list):
        cfg["privacy"] = [k for k in c["privacy"] if k in schedule.ALLOWED_PRIV]
    if "enabled" in c:
        cfg["enabled"] = bool(c["enabled"])
    try:
        schedule.apply(cfg)
    except RuntimeError as e:
        return {"error": str(e)}, 400
    STORE.set("schedule", cfg)
    return r_schedule_get()


def r_schedule_run(b):
    run = schedule.run_clean(STORE, "manual")
    TEMP.start()
    return {"run": run}


def r_update_install(b):
    VAULT.lock_now("exit")  # بنحفظ الملفات المفتوحة قبل ما ينقفل بصمة
    STORE.flush()
    try:
        ok = UPDATER.install(lambda: os._exit(0))
    except (PermissionError, OSError) as e:
        return {"error": str(e)}, 400
    if not ok:
        return {"error": "التحديث غير جاهز للتثبيت"}, 400
    return {"ok": True}


def r_drivers_install(b):
    titles = [x for x in b.get("titles", []) if isinstance(x, str)]
    try:
        HEALTH.install_updates(titles)
    except (PermissionError, RuntimeError) as e:
        return {"error": str(e)}, 400
    return {"ok": True}


def r_devmgmt(b):
    import subprocess
    subprocess.Popen(["mmc", "devmgmt.msc"], shell=False)
    return {"ok": True}


def r_space_scan(b):
    path = b.get("path", "")
    if not isinstance(path, str) or not os.path.isdir(path):
        return {"error": "المسار غير موجود"}, 400
    if not SPACE.start(os.path.abspath(path)):
        return {"error": "يوجد تحليل قيد التشغيل حالياً"}, 409
    return {"ok": True}


def r_space_recycle(b):
    paths = [x for x in b.get("paths", []) if isinstance(x, str)]
    if SPACE.running():
        return {"error": "يُرجى الانتظار حتى اكتمال التحليل"}, 409
    bad = [x for x in paths if not SPACE.contains(x) or space.is_protected(x)]
    if bad:
        return {"error": "لا يمكن حذف ملفات النظام أو البرامج من هنا"}, 403
    batch = uuid.uuid4().hex[:10]
    done, failed = [], []
    for x in paths:
        try:
            isdir = os.path.isdir(x)
            size = os.path.getsize(x) if not isdir else (SPACE.nodes.get(norm(x)) or [0])[0]
            actions.send_to_recycle_bin(x)
            STORE.add_history(x, size, "recycle", None, batch)
            SPACE.forget(x) if isdir else SPACE.forget_file(x, size)
            done.append(x)
        except Exception as e:
            failed.append({"path": x, "error": str(e)})
    return {"done": done, "failed": failed}


def r_compress_find(b):
    folders = [f for f in b.get("folders", []) if isinstance(f, str) and os.path.isdir(f)]
    files = [f for f in b.get("files", []) if isinstance(f, str) and os.path.isfile(f)]
    if not folders and not files:
        return {"error": "حدد مجلداً واحداً على الأقل"}, 400
    kinds = [k for k in b.get("kinds", ["image", "video"]) if k in ("image", "video")]
    if not COMP.find({"folders": folders, "files": files, "kinds": kinds, "min_image": int(b.get("min_image", 1048576)),
                      "min_video": int(b.get("min_video", 52428800))}):
        return {"error": "توجد عملية قيد التنفيذ"}, 409
    return {"ok": True}


def r_compress_run(b):
    level = b.get("level", "medium")
    if level not in compress.LEVELS:
        return {"error": "مستوى غير صالح"}, 400
    paths = [x for x in b.get("paths", []) if isinstance(x, str)]
    if not paths:
        return {"error": "حدد ملفاً واحداً على الأقل"}, 400
    if not COMP.run(paths, level, int(b.get("max_dim") or 0), int(b.get("max_h") or 0)):
        return {"error": "توجد عملية قيد التنفيذ"}, 409
    return {"ok": True}


def r_organize_plan(b):
    folder = b.get("folder", "")
    if not isinstance(folder, str) or not os.path.isdir(folder):
        return {"error": "المجلد غير موجود"}, 400
    mode = b.get("mode", "type") if b.get("mode") in ("type", "date", "type_date") else "type"
    return organize.plan(folder, mode, int(b.get("min_age", 0)))


def r_organize_apply(b):
    folder = b.get("folder", "")
    if not isinstance(folder, str) or not os.path.isdir(folder):
        return {"error": "المجلد غير موجود"}, 400
    if os.path.normcase(os.path.abspath(folder)).rstrip("\\") in [os.path.normcase(r["path"]).rstrip("\\") for r in list_roots() if r["kind"] == "drive"]:
        return {"error": "لا يمكن ترتيب جذر القرص مباشرة"}, 400
    mode = b.get("mode", "type") if b.get("mode") in ("type", "date", "type_date") else "type"
    return organize.apply(folder, mode, STORE, int(b.get("min_age", 0)))


def r_vendor_open(b):
    try:
        return system.open_vendor(b.get("id", ""))
    except (ValueError, OSError) as e:
        return {"error": str(e)}, 400


def r_pup():
    if APPS.get().get("phase") == "idle" and not APPS.get_items():
        APPS.start()
    st = APPS.get()
    try:
        exts = pup.match_extensions(pup.list_extensions())
    except OSError:
        exts = []
    blocked = {}
    for e in exts:
        if e["exe"] not in blocked:
            blocked[e["exe"]] = pup.blocked_ids(e["exe"])
        e["blocked"] = e["id"] in blocked[e["exe"]]
        e["can_block"] = pup.can_block(e["exe"])
    removed = [r for r in (STORE.get("ext_removed") or []) if r["id"] in pup.blocked_ids(r["exe"])]
    return {"ready": st.get("phase") == "done" or bool(APPS.get_items()), "programs": pup.match_programs(APPS.get_items()),
            "extensions": exts, "removed": removed, "task": APPS.task, "known": len(pup.PROGRAMS) + len(pup.EXTENSIONS)}


def r_pup_openext(b):
    try:
        pup.open_extensions(str(b.get("exe", "")), str(b.get("id") or "") or None)
    except (RuntimeError, OSError) as e:
        return {"error": str(e)}, 400
    return {"ok": True}


def r_pup_ext(b):
    """تعطيل إضافة أو تفعيلها أو إزالتها. الإزالة بتنقل ملفاتها لسلة المحذوفات."""
    act, exe, eid = str(b.get("action", "")), str(b.get("exe", "")), str(b.get("id", ""))
    if act == "unblock":  # إلغاء حظر إضافة أُزيلت
        pup.set_blocked(exe, eid, False)
        STORE.set("ext_removed", [r for r in (STORE.get("ext_removed") or []) if not (r["id"] == eid and r["exe"] == exe)])
        return {"ok": True}
    e = next((x for x in pup.list_extensions() if x["id"] == eid and x["exe"] == exe
              and x["profile"] == b.get("profile", x["profile"])), None)
    if not e:
        return {"error": "لم يُعثر على الإضافة. أعد الفحص"}, 404
    try:
        if act in ("disable", "enable"):
            pup.set_blocked(exe, eid, act == "disable")
            return {"ok": True}
        if act != "remove":
            return {"error": "إجراء غير معروف"}, 400
        st = pup.browser_state(exe)
        if st == "window":
            return {"error": f"أغلق كل نوافذ {e['browser']} أولاً ثم أعد المحاولة", "running": True}, 409
        if st == "bg" and not pup.stop_background(exe):  # بيضل شغال بالخلفية بعد تسكير نوافذه
            return {"error": f"تعذّر إيقاف {e['browser']} في الخلفية. أنهِه من شاشة «الأداء» ثم أعد المحاولة", "running": True}, 409
        if pup.can_block(exe):  # الحظر بيمنع المزامنة ترجّعها
            pup.set_blocked(exe, eid, True)
        moved = 0
        for d in pup.ext_dirs(e):
            actions.send_to_recycle_bin(d)
            moved += 1
        if pup.can_block(exe):
            lst = [r for r in (STORE.get("ext_removed") or []) if not (r["id"] == eid and r["exe"] == exe)]
            lst.append({"id": eid, "name": e["name"], "browser": e["browser"], "exe": exe, "time": time.time()})
            STORE.set("ext_removed", lst[-30:])
        return {"ok": True, "moved": moved}
    except (ValueError, RuntimeError, OSError) as er:
        return {"error": str(er)}, 400


GUARD_KEYS = {"dl_guard", "dl_archives", "dl_all"}
GAME_KEYS = {"game_power", "game_dnd", "game_defer", "game_auto"}


def r_guard_set(b):
    STORE.save_settings({k: bool(v) for k, v in b.items() if k in GUARD_KEYS})
    GUARD.ensure()
    return GUARD.state()


def r_guard_folder(b):
    s = STORE.settings()
    cur = [f for f in (s.get("dl_folders") or []) if isinstance(f, str)] or [guard.downloads_dir()]
    p = str(b.get("path") or "")
    if b.get("remove"):
        cur = [f for f in cur if f != p]
    elif os.path.isdir(p) and p not in cur:
        cur.append(p)
    STORE.save_settings({"dl_folders": cur})
    return GUARD.state()


def r_game_set(b):
    patch = {k: bool(v) for k, v in b.items() if k in GAME_KEYS}
    if isinstance(b.get("apps"), list):
        patch["game_apps"] = [x for x in b["apps"] if isinstance(x, str) and x.lower().endswith(".exe")][:40]
    if isinstance(b.get("exes"), list):
        patch["game_exes"] = [x for x in b["exes"] if isinstance(x, str) and x.lower().endswith(".exe")][:40]
    STORE.save_settings(patch)
    GAME.ensure_watch()
    return GAME.state()


def r_game_toggle(b):
    GAME.toggle()
    t = WINDOW.get("tray")
    if t:
        t.refresh()
    return GAME.state()


def r_bg_autostart(b):
    try:
        traymod.set_autostart(bool(b.get("on")))
    except (RuntimeError, OSError) as e:
        return {"error": str(e)}, 400
    STORE.save_settings({"run_background": bool(b.get("on"))})
    return {"ok": True, "autostart": traymod.get_autostart()}


def r_weekly_set(b):
    patch = {}
    if isinstance(b.get("day"), int) and 0 <= b["day"] <= 6:
        patch["report_day"] = b["day"]
    if isinstance(b.get("hour"), int) and 0 <= b["hour"] <= 23:
        patch["report_hour"] = b["hour"]
    for k in ("weekly_report", "notify_alerts"):
        if k in b:
            patch[k] = bool(b[k])
    STORE.save_settings(patch)
    return {"ok": True, "cfg": WEEKLY.cfg()}


def r_weekly_test(b):
    rep = WEEKLY.make_report(show=True)
    if not rep:
        return {"error": "لم يكتمل فحص الجهاز بعد، حاول بعد قليل"}, 409
    return {"ok": True, "tray": WINDOW.get("tray") is not None}


INTENT = {"list": []}  # طلبات الزر اليمين بانتظار الواجهة


def shell_open(b):
    verb, path = str(b.get("verb", "")), str(b.get("path", ""))
    if verb not in shellmenu.VERBS or not os.path.lexists(path):
        return False
    if verb == "shred":
        try:
            SHRED.add([path])
        except RuntimeError:
            pass
    INTENT["list"] = (INTENT["list"] + [{"verb": verb, "path": path, "dir": os.path.isdir(path)}])[-50:]
    return True


def r_shell_open(b):
    if not shell_open(b):
        return {"error": "طلب غير صالح"}, 400

    def front():
        f, w = WINDOW.get("show"), WINDOW.get("w")
        if f:
            f()
        if w:
            try:
                w.evaluate_js("shellTake()")
            except Exception:  # noqa: BLE001
                pass
    threading.Thread(target=front, daemon=True).start()
    return {"ok": True}


def r_shell_take(b):
    out, INTENT["list"] = INTENT["list"], []
    return {"list": out}


def r_shell_set(b):
    try:
        shellmenu.set_on(bool(b.get("on")))
    except (RuntimeError, OSError) as e:
        return {"error": str(e)}, 400
    STORE.save_settings({"shell_menu": bool(b.get("on"))})
    return {"ok": True}


def r_shell_classic(b):
    if not shellmenu.is_win11():
        return {"error": "هذا الخيار مخصص لويندوز 11"}, 400
    try:
        shellmenu.set_classic(bool(b.get("on")))
    except OSError as e:
        return {"error": str(e)}, 400
    return {"ok": True, "classic": shellmenu.classic_on()}


def r_shell_restart(b):
    threading.Thread(target=shellmenu.restart_explorer, daemon=True).start()
    return {"ok": True}


def r_shred_add(b):
    paths = [x for x in b.get("paths", []) if isinstance(x, str) and x.strip()]
    try:
        SHRED.add(paths)
    except RuntimeError as e:
        return {"error": str(e)}, 409
    return {"ok": True}


def r_shred_pick(b):
    w = WINDOW["w"]
    if w is None:
        return {"error": "أدخل المسار يدوياً", "manual": True}, 400
    import webview
    res = w.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True)
    return r_shred_add({"paths": list(res)}) if res else {"ok": True}


def r_shred_run(b):
    try:
        SHRED.run(b.get("rev"), b.get("word", ""), bool(b.get("traces", True)), bool(b.get("trim", True)))
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 400
    return {"ok": True}


def r_net_start(b):
    return _guard(lambda: (NET.start(bool(b.get("speed", True))), {"ok": True})[-1])


def r_net_fix(b):
    return _guard(lambda: NET.fix(str(b.get("kind"))))


def r_cam_set(b):
    STORE.save_settings({"cam_watch": bool(b.get("on"))})
    CAM.ensure()
    return CAM.state()


def r_cam_settings(b):
    os.startfile(camwatch.SETTINGS["mic" if b.get("kind") == "mic" else "cam"])
    return {"ok": True}


def r_cam_check(b):
    """فحص ملف برنامج من القائمة: التوقيع الرقمي، والتهديدات عبر Defender."""
    path = str(b.get("path") or "")
    if not CAM.known_path(path):
        return {"error": "البرنامج غير موجود في القائمة"}, 400
    if not os.path.isfile(path):
        return {"error": "لم يعد ملف البرنامج موجوداً"}, 404
    if b.get("reveal"):
        actions.reveal(path)
        return {"ok": True}
    r = GUARD.scan_file(path, log=False)
    return {"ok": True, "state": r.get("state"), "detail": r.get("detail")}


def _vault(fn, auth=True):
    """كل طلب على خزنة مفتوحة بده رمز الجلسة اللي طلع عند فتحها."""
    def run(b):
        try:
            if auth:
                VAULT.auth(b.get("t"), touch=not b.get("poll"))
            r = fn(b)
            return r if isinstance(r, dict) else {"ok": True}
        except PermissionError as e:
            return {"error": str(e), "locked": True}, 403
        except vaultmod.VaultError as e:
            return {"error": str(e)}, 400
        except OSError as e:
            return {"error": shred._err(e).replace("الحذف", "تنفيذ الإجراء")}, 500
    return run


def _noret(_r):
    return None


def _suite(fn):
    """إضافات 1.4: الأخطاء المتوقعة برسالتها، وغيرها برسالة عامة."""
    def run(b):
        try:
            r = fn(b)
            return r if isinstance(r, dict) else {"ok": True}
        except (backup.BackupError, ValueError, RuntimeError, PermissionError, TimeoutError) as e:
            return {"error": str(e) or "تعذّر تنفيذ الإجراء"}, 400
        except OSError as e:
            return {"error": "تعذّر تنفيذ الإجراء: " + backup.why(e).replace("تعذّر النسخ", "خطأ من ويندوز")}, 500
    return run


SUITE_GET = {"/api/conn": lambda: NETMON.state(), "/api/lan": lambda: LAN.state(), "/api/usb": lambda: USB.state(),
             "/api/ransom": lambda: RANSOM.state(), "/api/changes": lambda: CHANGES.state(), "/api/backup": lambda: BACKUP.state(),
             "/api/phone": lambda: PHONE.state()}


def r_usb_set(b):
    STORE.save_settings({"usb_guard": bool(b.get("on"))})
    USB.ensure()


def r_phone_open(b):
    d = PHONE.st["devices"].get(str(b.get("id")))
    if not d or not os.path.isdir(d["folder"]):
        raise ValueError("لم تُنسخ أي ملفات بعد")
    os.startfile(d["folder"])


def r_pick_exe(b):
    w = WINDOW["w"]
    if w is None:
        return {"error": "يُرجى إدخال المسار يدوياً", "manual": True}, 400
    import webview
    res = w.create_file_dialog(webview.OPEN_DIALOG, file_types=("البرامج (*.exe)",))
    return {"path": res[0] if res else None}


def _strs(b, k):
    return [x for x in (b.get(k) or []) if isinstance(x, str) and x.strip()]


def r_vault_pick(b):
    w = WINDOW["w"]
    if w is None:
        raise vaultmod.VaultError("أدخل المسار يدوياً")
    import webview
    return {"paths": list(w.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True) or [])}


def r_vault_save_rec(b):
    """حفظ مفتاح الاسترداد كملف نصي بمكان بيختاره المستخدم."""
    folder, key = str(b.get("folder") or ""), str(b.get("key") or "")
    vaultmod._norm_recovery(key)
    if not os.path.isdir(folder) or vaultmod._inside(folder, VAULT.dir):
        raise vaultmod.VaultError("اختر مجلداً خارج الخزنة")
    p = os.path.join(folder, "مفتاح استرداد خزنة بصمة.txt")
    if os.path.exists(p):
        raise vaultmod.VaultError("يوجد ملف مفتاح سابق في هذا المجلد. اختر مجلداً آخر")
    with open(p, "x", encoding="utf-8-sig") as f:
        f.write(f"مفتاح استرداد خزنة بصمة\n\n{key}\n\nيفتح هذا المفتاح الخزنة دون كلمة المرور. احفظه بعيداً عن هذا الجهاز.\n")
    return {"path": p}


def r_vault_opts(b):
    VAULT.set_opts(b)
    _vault_shield(True)


def r_window_show(b):
    f = WINDOW.get("show")
    if f:
        f()
    return {"ok": True}


ROUTES = {
    "/api/guard/set": r_guard_set,
    "/api/guard/folder": r_guard_folder,
    "/api/game/toggle": r_game_toggle,
    "/api/game/set": r_game_set,
    "/api/pup/openext": r_pup_openext,
    "/api/pup/ext": r_pup_ext,
    "/api/bg/autostart": r_bg_autostart,
    "/api/weekly/set": r_weekly_set,
    "/api/weekly/test": r_weekly_test,
    "/api/window/show": r_window_show,
    "/api/net/start": r_net_start,
    "/api/net/cancel": lambda b: (NET.cancel(), {"ok": True})[-1],
    "/api/net/fix": r_net_fix,
    "/api/conn/meter": lambda b: NETMON.feed(b),
    "/api/conn/measure": _suite(lambda b: _noret(NETMON.meter(bool(b.get("on"))))),
    "/api/conn/block": _suite(lambda b: NETMON.block(str(b.get("path") or ""), bool(b.get("on")))),
    "/api/lan/scan": _suite(lambda b: LAN.start()),
    "/api/lan/label": _suite(lambda b: LAN.label(str(b.get("mac")), b.get("name"), b.get("known"), bool(b.get("forget")))),
    "/api/lan/watch": _suite(lambda b: LAN.watch(bool(b.get("on")))),
    "/api/usb/set": _suite(r_usb_set),
    "/api/usb/scan": _suite(lambda b: threading.Thread(target=USB.check, args=(str(b.get("id")), False, bool(b.get("full"))), daemon=True).start()),
    "/api/usb/stop": _suite(lambda b: USB.stop(str(b.get("id")))),
    "/api/usb/unhide": _suite(lambda b: USB.unhide(str(b.get("id")), _strs(b, "paths"))),
    "/api/usb/quarantine": _suite(lambda b: USB.quarantine(str(b.get("id")), _strs(b, "paths"))),
    "/api/usb/q": _suite(lambda b: USB.q_do(str(b.get("id")), bool(b.get("restore")))),
    "/api/ransom/refresh": _suite(lambda b: RANSOM.refresh(True)),
    "/api/ransom/do": _suite(lambda b: RANSOM.do(str(b.get("act")), b.get("path"))),
    "/api/pwned": _suite(lambda b: pwned.check(b.get("pw"))),
    "/api/changes/take": _suite(lambda b: CHANGES.start()),
    "/api/changes/view": _suite(lambda b: CHANGES.state(int(b.get("days") or 7))),
    "/api/backup/add": _suite(lambda b: BACKUP.add_folder(b.get("path"))),
    "/api/backup/remove": _suite(lambda b: BACKUP.remove_folder(str(b.get("path")))),
    "/api/backup/dest": _suite(lambda b: {"path": BACKUP.set_dest(b.get("path"))}),
    "/api/backup/forget": _suite(lambda b: BACKUP.forget()),
    "/api/backup/opts": _suite(lambda b: BACKUP.opts(b)),
    "/api/backup/run": _suite(lambda b: _noret(BACKUP.run())),
    "/api/backup/approve": _suite(lambda b: _noret(BACKUP.approve(str(b.get("path"))))),
    "/api/backup/cancel": _suite(lambda b: BACKUP.cancel()),
    "/api/backup/search": _suite(lambda b: BACKUP.search(b.get("q"))),
    "/api/backup/restore": _suite(lambda b: _noret(BACKUP.restore(b.get("at"), b.get("rel"), b.get("folder")))),
    "/api/phone/on": _suite(lambda b: PHONE.set_on(bool(b.get("on")))),
    "/api/phone/pair": _suite(lambda b: PHONE.begin_pair()),
    "/api/phone/unpair": _suite(lambda b: PHONE.cancel_pair()),
    "/api/phone/forget": _suite(lambda b: PHONE.forget(str(b.get("id")))),
    "/api/phone/folder": _suite(lambda b: PHONE.set_folder(str(b.get("id")), str(b.get("path") or ""))),
    "/api/phone/open": _suite(r_phone_open),
    "/api/pick_exe": r_pick_exe,
    "/api/cam/set": r_cam_set,
    "/api/cam/settings": r_cam_settings,
    "/api/cam/check": r_cam_check,
    "/api/vault/create": _vault(lambda b: VAULT.create(b.get("pw"), b.get("parent") or None), False),
    "/api/vault/attach": _vault(lambda b: VAULT.attach(str(b.get("folder") or "")), False),
    "/api/vault/forget": _vault(lambda b: VAULT.forget(), False),
    "/api/vault/unlock": _vault(lambda b: VAULT.unlock(str(b.get("how")), b.get("secret")), False),
    "/api/vault/lock": _vault(lambda b: VAULT.lock_now("user"), False),
    "/api/vault/view": _vault(lambda b: VAULT.view(str(b.get("at") or ""), str(b.get("q") or ""))),
    "/api/vault/pick": _vault(r_vault_pick),
    "/api/vault/add": _vault(lambda b: VAULT.add(_strs(b, "paths"), str(b.get("at") or ""), bool(b.get("erase", True)))),
    "/api/vault/extract": _vault(lambda b: VAULT.extract(_strs(b, "ids"), _strs(b, "dirs"), str(b.get("folder") or ""), str(b.get("at") or ""), bool(b.get("remove")))),
    "/api/vault/delete": _vault(lambda b: {"n": VAULT.delete(_strs(b, "ids"), _strs(b, "dirs"))}),
    "/api/vault/rename": _vault(lambda b: VAULT.rename(b.get("id"), str(b.get("path") or ""), b.get("name"))),
    "/api/vault/open": _vault(lambda b: VAULT.open_file(str(b.get("id")))),
    "/api/vault/close": _vault(lambda b: VAULT.close_file(str(b.get("id")))),
    "/api/vault/verify": _vault(lambda b: VAULT.verify()),
    "/api/vault/cancel": _vault(lambda b: VAULT.cancel()),
    "/api/vault/backup": _vault(lambda b: VAULT.set_backup(b["folder"]) if "folder" in b else VAULT.backup()),
    "/api/vault/opts": _vault(r_vault_opts),
    "/api/vault/password": _vault(lambda b: VAULT.change_pw(b.get("old"), b.get("new"), b.get("recovery"))),
    "/api/vault/recovery": _vault(lambda b: {"recovery": VAULT.new_rec(b.get("pw"))}),
    "/api/vault/saverec": _vault(r_vault_save_rec),
    "/api/vault/hello": _vault(lambda b: VAULT.set_hello(bool(b.get("on")), b.get("pw"))),
    "/api/vault/keyfile": _vault(lambda b: VAULT.set_keyfile(b.get("folder"), b.get("pw"))),
    "/api/shell/open": r_shell_open,
    "/api/shell/take": r_shell_take,
    "/api/shell/set": r_shell_set,
    "/api/shell/classic": r_shell_classic,
    "/api/shell/restart": r_shell_restart,
    "/api/shred/add": r_shred_add,
    "/api/shred/pick": r_shred_pick,
    "/api/shred/remove": lambda b: (SHRED.remove(str(b.get("id") or "")), {"ok": True})[-1],
    "/api/shred/run": r_shred_run,
    "/api/shred/cancel": lambda b: (SHRED.cancel(), {"ok": True})[-1],
    "/api/space/scan": r_space_scan,
    "/api/space/cancel": lambda b: (SPACE.cancel(), {"ok": True})[-1],
    "/api/space/recycle": r_space_recycle,
    "/api/compress/find": r_compress_find,
    "/api/compress/run": r_compress_run,
    "/api/compress/cancel": lambda b: (COMP.cancel(), {"ok": True})[-1],
    "/api/organize/plan": r_organize_plan,
    "/api/organize/apply": r_organize_apply,
    "/api/organize/undo": lambda b: organize.undo(str(b.get("batch", "")), STORE),
    "/api/vendor/open": r_vendor_open,
    "/api/temp/scan": lambda b: (TEMP.start(), {"ok": True})[-1],
    "/api/temp/clean": r_temp_clean,
    "/api/sysfiles/scan": lambda b: (SYSF.start(), {"ok": True})[-1],
    "/api/sysfiles/act": r_sys_act,
    "/api/health/scan": lambda b: (HEALTH.start(), {"ok": True})[-1],
    "/api/health/updates": lambda b: (HEALTH.check_updates(), {"ok": True})[-1],
    "/api/health/install": r_drivers_install,
    "/api/devmgmt": r_devmgmt,
    "/api/elevate": r_elevate,
    "/api/apps/scan": lambda b: (APPS.start(), {"ok": True})[-1],
    "/api/apps/uninstall": r_apps_uninstall,
    "/api/apps/recheck": lambda b: (APPS.recheck(), {"ok": True})[-1],
    "/api/apps/leftovers": r_apps_leftovers,
    "/api/apps/dismiss": lambda b: (APPS.task.update(phase="idle") if APPS.task.get("phase") != "running" else None, {"ok": True})[-1],
    "/api/startup/scan": lambda b: (STARTUP.start(), {"ok": True})[-1],
    "/api/startup/toggle": r_startup_toggle,
    "/api/startup/reveal": r_startup_reveal,
    "/api/swupdates/scan": lambda b: (SWUP.start(), {"ok": True})[-1],
    "/api/swupdates/install": r_swup_install,
    "/api/privacy/scan": lambda b: (PRIV.start(), {"ok": True})[-1],
    "/api/privacy/clean": r_privacy_clean,
    "/api/privacy/set": r_privacy_set,
    "/api/security/scan": lambda b: (SEC.start(), {"ok": True})[-1],
    "/api/security/run": r_security_run,
    "/api/security/cancel": lambda b: (SEC.cancel_scan(), {"ok": True})[-1],
    "/api/security/fix": r_security_fix,
    "/api/security/remove": r_threats_remove,
    "/api/health/devfix": r_device_fix,
    "/api/perf/kill": r_perf_kill,
    "/api/restore/load": lambda b: _guard(lambda: {"ok": True, "info": RESTORE.load()}),
    "/api/restore/create": r_restore_create,
    "/api/restore/open": r_restore_open,
    "/api/repair/start": r_repair_start,
    "/api/schedule/save": r_schedule_save,
    "/api/schedule/run": r_schedule_run,
    "/api/update/check": lambda b: (UPDATER.check(), {"ok": True})[-1],
    "/api/update/download": lambda b: {"ok": UPDATER.download()},
    "/api/update/install": r_update_install,
    "/api/settings": r_settings,
    "/api/scan": r_scan,
    "/api/pause": lambda b: (SCANNER.pause(), TOOLS.pause(), {"ok": True})[-1],
    "/api/resume": lambda b: (SCANNER.resume(), TOOLS.resume(), {"ok": True})[-1],
    "/api/cancel": lambda b: (SCANNER.cancel(), {"ok": True})[-1],
    "/api/tools/start": r_tools_start,
    "/api/tools/cancel": lambda b: (TOOLS.cancel(), {"ok": True})[-1],
    "/api/open": r_open,
    "/api/act": r_act,
    "/api/restore": r_restore,
    "/api/export": r_export,
    "/api/validate": r_validate,
    "/api/pick_folder": r_pick_folder,
    "/api/clear_cache": r_clear_cache,
}


class Server(ThreadingHTTPServer):
    # على ويندوز SO_REUSEADDR بيخلي نسختين يمسكوا نفس المنفذ، فبنمنعه
    allow_reuse_address = False
    daemon_threads = True


def make_server():
    for port in range(8765, 8800):
        try:
            s = Server(("127.0.0.1", port), Handler)
            NETMON.port = port
            return s
        except OSError:
            continue
    raise OSError("لا يوجد منفذ متاح")
