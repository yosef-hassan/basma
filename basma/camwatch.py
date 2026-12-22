# -*- coding: utf-8 -*-
"""الكاميرا والميكروفون: مين استخدمهم وإيمتى، من سجل الأذونات اللي ويندوز نفسه بيكتبه."""
import ctypes
import os
import re
import threading
import time
import winreg

BASE = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
KINDS = {"cam": "webcam", "mic": "microphone"}
SETTINGS = {"cam": "ms-settings:privacy-webcam", "mic": "ms-settings:privacy-microphone"}
NAMES = {
    "microsoft.windowscamera": "الكاميرا", "microsoft.windowssoundrecorder": "مسجل الصوت", "msteams": "Microsoft Teams",
    "microsoft.skypeapp": "Skype", "microsoft.xboxgamingoverlay": "Xbox Game Bar", "microsoft.screensketch": "أداة القطع",
    "microsoft.windows.cortana": "Cortana", "microsoft.copilot": "Copilot", "microsoft.yourphone": "ربط الهاتف",
    "clipchamp.clipchamp": "Clipchamp", "microsoft.microsoftedge.stable": "Microsoft Edge", "microsoft.windows.search": "بحث ويندوز",
    "windows.immersivecontrolpanel": "إعدادات ويندوز", "microsoft.lockapp": "شاشة القفل", "microsoft.bioenrollment": "إعداد Windows Hello", "microsoft.microsoftedge": "Microsoft Edge",
}
SAME_RUN = 5  # ثواني


def _ft(v):
    """وقت ويندوز (100 نانوثانية من 1601) لثواني."""
    return v / 1e7 - 11644473600 if v else 0


def _subs(key):
    i = 0
    while True:
        try:
            yield winreg.EnumKey(key, i)
        except OSError:
            return
        i += 1


def _val(key, name, default=None):
    try:
        return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


_DESC = {}


def exe_name(path):
    """الاسم المكتوب جوا الملف التنفيذي، وإذا ما في فاسم الملف."""
    if path in _DESC:
        return _DESC[path]
    out = ""
    try:
        v = ctypes.windll.version
        n = v.GetFileVersionInfoSizeW(path, None)
        if n:
            buf = ctypes.create_string_buffer(n)
            v.GetFileVersionInfoW(path, 0, n, buf)
            p, ln = ctypes.c_void_p(), ctypes.c_uint()
            langs = []
            if v.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(p), ctypes.byref(ln)) and ln.value >= 4:
                a = ctypes.cast(p, ctypes.POINTER(ctypes.c_ushort))
                langs.append(f"{a[0]:04x}{a[1]:04x}")
            for lg in langs + ["040904b0"]:
                if v.VerQueryValueW(buf, f"\\StringFileInfo\\{lg}\\FileDescription", ctypes.byref(p), ctypes.byref(ln)) and ln.value > 1:
                    out = ctypes.wstring_at(p.value).strip()
                    break
    except (OSError, ValueError):
        pass
    _DESC[path] = out or os.path.splitext(os.path.basename(path))[0]
    return _DESC[path]


PKGS = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
_PKG = {}


def _store_names():
    """أسماء تطبيقات المتجر متل ما بتبين بقائمة ابدأ: {العائلة: الاسم}."""
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PKGS) as k:
            for full in list(_subs(k)):
                part = full.split("_")
                try:
                    with winreg.OpenKey(k, full) as q:
                        n = str(_val(q, "DisplayName", "") or "")
                except OSError:
                    continue
                if n.startswith("@"):
                    buf = ctypes.create_unicode_buffer(512)
                    n = buf.value if ctypes.windll.shlwapi.SHLoadIndirectString(n, buf, 512, None) == 0 else ""
                if n and not n.startswith("ms-resource"):
                    out[f"{part[0]}_{part[-1]}".lower()] = n
    except OSError:
        pass
    return out


def pkg_name(fam):
    base = fam.rsplit("_", 1)[0]
    hit = NAMES.get(base.lower())
    if hit:
        return hit
    if fam.lower() not in _PKG:
        _PKG.update({fam.lower(): None, **_store_names()})
    if _PKG[fam.lower()]:
        return _PKG[fam.lower()]
    tail = base.split(".")[-1]
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tail) or fam


def _roots():
    """مجلد تثبيت كل تطبيق متجر: {العائلة: المجلد}."""
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PKGS) as k:
            for full in list(_subs(k)):
                part = full.split("_")
                try:
                    with winreg.OpenKey(k, full) as q:
                        root = _val(q, "PackageRootFolder")
                except OSError:
                    continue
                if root and os.path.isdir(root):
                    out[f"{part[0]}_{part[-1]}".lower()] = root
    except OSError:
        pass
    return out


def _logo_rank(name):
    """أنسب نسخة من شعار التطبيق: بدون خلفية وقريبة من 48 بكسل."""
    n = name.lower()
    m = re.search(r"targetsize-(\d+)", n)
    s = re.search(r"scale-(\d+)", n)
    px = int(m.group(1)) if m else 44 * int(s.group(1)) // 100 if s else 44
    return ("contrast" in n, "lightunplated" in n, "unplated" not in n, px < 32, abs(px - 48))


def store_logo(root):
    """شعار تطبيق المتجر (PNG) من ملف تعريفه، أو None."""
    try:
        with open(os.path.join(root, "AppxManifest.xml"), encoding="utf-8-sig") as f:
            x = f.read()
        for rel in re.findall(r'Square44x44Logo="([^"]+)"', x):
            stem, ext = os.path.splitext(os.path.normpath(os.path.join(root, rel)))
            d, base = os.path.split(stem)
            if not os.path.isdir(d):
                continue
            hits = [n for n in os.listdir(d) if n.lower().endswith(ext.lower()) and (n.lower() == (base + ext).lower() or n.lower().startswith(base.lower() + "."))]
            if hits:
                with open(os.path.join(d, min(hits, key=_logo_rank)), "rb") as f:
                    data = f.read()
                if data.startswith(b"\x89PNG"):
                    return data
    except (OSError, ValueError):
        pass
    return None


def solid(data):
    """شعار أبيض بخلفية شفافة ما بيبين بالمظهر الفاتح: بنحطه على خلفية غامقة."""
    import io
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        seen = [p for p in im.getdata() if p[3] > 128]
        if not seen or len(seen) > im.width * im.height * 0.9 or sum(min(p[:3]) > 225 for p in seen) < len(seen) * 0.95:
            return data
        w, h = im.size
        bg = Image.new("RGBA", (w, h), "#202123")
        im.thumbnail((w * 3 // 4, h * 3 // 4))
        bg.paste(im, ((w - im.width) // 2, (h - im.height) // 2), im)
        out = io.BytesIO()
        bg.save(out, "PNG")
        return out.getvalue()
    except (OSError, ValueError):
        return data


def _root_exe(root):
    """تطبيق بدون ملف تعريف: البرنامج الموجود بمجلده."""
    try:
        exes = [os.path.join(root, n) for n in os.listdir(root) if n.lower().endswith(".exe")]
        return max(exes, key=os.path.getsize) if exes else None
    except OSError:
        return None


def read(base=BASE, root=winreg.HKEY_CURRENT_USER):
    """كل البرامج اللي إلها سجل: [{id, kind, name, path, allow, start, stop}]."""
    out = []
    for kind, sub in KINDS.items():
        try:
            k = winreg.OpenKey(root, base + "\\" + sub)
        except OSError:
            continue
        with k:
            for s in list(_subs(k)):
                try:
                    with winreg.OpenKey(k, s) as q:
                        if s != "NonPackaged":
                            out.append(_entry(q, s, kind, None))
                            continue
                        for n in list(_subs(q)):
                            with winreg.OpenKey(q, n) as z:
                                out.append(_entry(z, n, kind, n.replace("#", "\\")))
                except OSError:
                    continue
    return out


def _entry(key, raw, kind, path):
    return {"id": raw.lower(), "kind": kind, "path": path, "name": exe_name(path) if path else pkg_name(raw),
            "allow": _val(key, "Value", "Allow") == "Allow",
            "start": _ft(_val(key, "LastUsedTimeStart", 0)), "stop": _ft(_val(key, "LastUsedTimeStop", 0))}


def globals_state():
    """الإذن العام: للجهاز، ولتطبيقات المتجر، ولبرامج سطح المكتب كلها سوا."""
    out = {}
    for kind, sub in KINDS.items():
        g = {"machine": True, "user": True, "desktop": True}
        for name, root, path in (("machine", winreg.HKEY_LOCAL_MACHINE, sub), ("user", winreg.HKEY_CURRENT_USER, sub),
                                 ("desktop", winreg.HKEY_CURRENT_USER, sub + r"\NonPackaged")):
            try:
                with winreg.OpenKey(root, BASE + "\\" + path) as k:
                    g[name] = _val(k, "Value", "Allow") == "Allow"
            except OSError:
                pass
        out[kind] = {"apps": g["machine"] and g["user"], "desktop": g["machine"] and g["user"] and g["desktop"]}
    return out


def _running():
    import psutil
    out = set()
    for p in psutil.process_iter(["exe"]):
        if p.info["exe"]:
            out.add(os.path.normcase(p.info["exe"]))
    return out


class CamWatch:
    def __init__(self, store, notify=None, reader=read):
        self.store, self.notify, self.reader = store, notify or (lambda *a, **k: None), reader
        self.thread = None
        self.stop_ev = threading.Event()
        self.lock = threading.Lock()
        self.last = {}
        self.icons, self.tried, self.icon_job = {}, set(), None

    def on(self):
        return bool(self.store.settings().get("cam_watch", True))

    def ensure(self):
        if self.on() and not (self.thread and self.thread.is_alive()):
            self.stop_ev.clear()
            self.thread = threading.Thread(target=self._loop, daemon=True, name="cam-watch")
            self.thread.start()
        elif not self.on():
            self.stop_ev.set()

    def _loop(self):
        while not self.stop_ev.is_set():
            try:
                self.check()
            except Exception:  # noqa: BLE001
                pass
            self.stop_ev.wait(3)

    def check(self):
        """بيقارن مع آخر قراءة: بيسجل كل استخدام، وبيشعر بس عند أول استخدام من برنامج جديد."""
        rows = [r for r in self.reader() if r["start"]]
        with self.lock:
            now = {(r["kind"], r["id"]): (r["start"], r["stop"]) for r in rows}
            if now == self.last:
                return []
            known = self.store.get("cam_known")
            first = known is None  # أول تشغيل: كل اللي موجود بنعتبره معروف
            known = set(known or [])
            log = self.store.get("cam_log") or []
            idx = {(e["kind"], e["id"], round(e["start"])): e for e in log}
            fresh = []
            for r in rows:
                stop = r["stop"] if r["stop"] >= r["start"] else 0
                e = idx.get((r["kind"], r["id"], round(r["start"])))
                if e:
                    e["stop"] = stop or e["stop"]
                else:
                    log.append({k: r[k] for k in ("id", "kind", "name", "path", "start")} | {"stop": stop, "new": not first and f"{r['kind']}|{r['id']}" not in known})
                key = f"{r['kind']}|{r['id']}"
                if key not in known:
                    known.add(key)
                    if not first:
                        fresh.append(r)
            log.sort(key=lambda e: e["start"])
            self.store.set("cam_log", log[-150:])
            self.store.set("cam_known", sorted(known))
            self.last = now
        by = {}
        for r in fresh:
            by.setdefault(r["id"], {"name": r["name"], "kinds": set()})["kinds"].add(r["kind"])
        for x in by.values():
            what = "الكاميرا والميكروفون" if len(x["kinds"]) == 2 else "الكاميرا" if "cam" in x["kinds"] else "الميكروفون"
            self.notify(f"استخدم برنامج جديد {what}", f"{x['name']} استخدم {what} لأول مرة على هذا الجهاز.\nإذا لم تكن تعرفه، فافتح بصمة لمراجعته.")
        return fresh

    def _load_icons(self, todo):
        from .apps import extract_icons
        exes = []
        roots = _roots() if any(not p for _, p in todo) else {}
        for i, path in todo:
            if not path:
                root = roots.get(i)
                data = store_logo(root) if root else None
                if data:
                    self.icons[i] = solid(data)
                    continue
                path = _root_exe(root) if root else None
            if path and os.path.isfile(path):
                exes.append({"i": i, "p": path})
        try:
            self.icons.update(extract_icons(exes))
        except Exception:  # noqa: BLE001
            pass

    def _ensure_icons(self, rows):
        with self.lock:
            if self.icon_job and self.icon_job.is_alive():
                return True
            todo = [(i, p) for i, p in {r["id"]: r["path"] for r in rows}.items() if i not in self.tried]
            if not todo:
                return False
            self.tried.update(i for i, _ in todo)
            self.icon_job = threading.Thread(target=self._load_icons, args=(todo,), daemon=True, name="cam-icons")
            self.icon_job.start()
            return True

    def state(self):
        try:
            self.check()
        except Exception:  # noqa: BLE001
            pass
        rows = self.reader()
        busy = self._ensure_icons(rows)
        exes = _running() if any(r["start"] and not r["stop"] and r["path"] for r in rows) else set()
        apps = {}
        for r in rows:
            a = apps.setdefault(r["id"], {"id": r["id"], "name": r["name"], "path": r["path"], "kinds": {}, "last": 0, "active": []})
            live = bool(r["start"] and r["stop"] < r["start"])
            if live and r["path"]:  # البرنامج ممكن يكون انقفل فجأة بدون ما ويندوز يسجّل وقت الانتهاء
                live = os.path.normcase(r["path"]) in exes
            a["kinds"][r["kind"]] = {"allow": r["allow"], "start": r["start"], "stop": r["stop"] if r["stop"] >= r["start"] else 0}
            a["last"] = max(a["last"], r["start"])
            if live:
                a["active"].append(r["kind"])
        log = self.store.get("cam_log") or []
        new = {e["id"] for e in log if e.get("new") and time.time() - e["start"] < 7 * 86400}
        for a in apps.values():
            a["new"] = a["id"] in new
            a["icon"] = a["id"] in self.icons
            a["missing"] = bool(a["path"]) and not os.path.isfile(a["path"])
        items = sorted(apps.values(), key=lambda a: (-len(a["active"]), -a["last"], a["name"]))
        return {"on": self.on(), "apps": items, "log": list(reversed(log))[:40], "perm": globals_state(), "icons_busy": busy,
                "bg": bool(self.store.settings().get("run_background"))}

    def known_path(self, path):
        return any(r["path"] and os.path.normcase(r["path"]) == os.path.normcase(path) for r in self.reader())
