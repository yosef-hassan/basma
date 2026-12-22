# -*- coding: utf-8 -*-
"""حماية التنزيلات: بتراقب مجلد التنزيلات وبتفحص كل ملف جديد بـ Microsoft Defender أول ما يكمل تنزيله."""
import os
import re
import subprocess
import threading
import time

from .security import MPCMD
from .system import CREATE_NO_WINDOW, run_ps

# ملفات لسا عم تتنزل
PARTIAL = (".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload", ".!ut", ".aria2")
EXEC = {".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle", ".bat", ".cmd", ".com", ".scr", ".ps1", ".psm1",
        ".vbs", ".vbe", ".js", ".jse", ".wsf", ".hta", ".lnk", ".jar", ".dll", ".cpl", ".reg", ".iso", ".img", ".vhd", ".vhdx",
        ".pif", ".sys", ".apk"}
ARCHIVE = {".zip", ".rar", ".7z", ".cab", ".gz", ".tgz", ".tar", ".bz2", ".xz", ".arj", ".lzh", ".ace"}
MACRO = {".docm", ".xlsm", ".pptm", ".dotm", ".xltm", ".potm", ".doc", ".xls", ".ppt", ".rtf", ".one"}
SIGNED = {".exe", ".msi", ".msix", ".appx", ".dll", ".sys", ".cpl", ".scr", ".ps1"}

THREAT_RE = re.compile(r"Threat\s*:\s*(.+)", re.I)


def downloads_dir():
    """مسار التنزيلات الحقيقي من إعدادات ويندوز (ممكن يكون منقول لقرص تاني)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            v = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
            v = os.path.expandvars(v)
            if os.path.isdir(v):
                return v
    except OSError:
        pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


def kind_of(name):
    ext = os.path.splitext(name)[1].lower()
    if ext in EXEC:
        return "exec"
    if ext in ARCHIVE:
        return "archive"
    if ext in MACRO:
        return "macro"
    return "other"


def signature(path):
    """الناشر الموقّع إذا الملف موقّع رقمياً وتوقيعه صالح."""
    r = run_ps("$s=Get-AuthenticodeSignature -LiteralPath $env:BASMA_F; "
               "@{st=[string]$s.Status; who=[string]$s.SignerCertificate.Subject} | ConvertTo-Json -Compress",
               timeout=40, env={"BASMA_F": path})
    if not r:
        return None, ""
    who = ""
    m = re.search(r"CN=(\"[^\"]+\"|[^,]+)", r.get("who") or "")
    if m:
        who = m.group(1).strip('"')
    return r.get("st") == "Valid", who


class DownloadGuard:
    def __init__(self, store, notify=None):
        self.store = store
        self.notify = notify or (lambda *a, **k: None)
        self.lock = threading.Lock()
        self.thread = None
        self.stop_ev = threading.Event()
        self.seen = {}        # path -> (size, mtime)
        self.pending = {}     # path -> (size, mtime, عدد المرات اللي ضل فيها ثابت)
        self.scanning = None
        self.started = None

    # ------------------------------------------------------------ إعدادات
    def cfg(self):
        s = self.store.settings()
        folders = [f for f in (s.get("dl_folders") or []) if isinstance(f, str) and os.path.isdir(f)]
        return {"on": bool(s.get("dl_guard", True)), "archives": bool(s.get("dl_archives", True)),
                "all": bool(s.get("dl_all", False)), "folders": folders or [downloads_dir()]}

    def log(self):
        return self.store.get("dl_log") or []

    def state(self):
        c = self.cfg()
        return {"cfg": c, "running": self.running(), "scanning": self.scanning, "log": list(reversed(self.log()))[:30],
                "default_folder": downloads_dir(), "defender": os.path.isfile(MPCMD), "started": self.started}

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    # ------------------------------------------------------------ تشغيل
    def ensure(self):
        """بيشغّل أو بيوقف المراقبة حسب الإعداد."""
        on = self.cfg()["on"] and os.path.isfile(MPCMD)
        if on and not self.running():
            self.stop_ev.clear()
            self.seen, self.pending = {}, {}
            self.thread = threading.Thread(target=self._loop, daemon=True, name="dl-guard")
            self.thread.start()
            self.started = time.time()
        elif not on and self.running():
            self.stop_ev.set()

    def _list(self, folders):
        out = {}
        for d in folders:
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_file(follow_symlinks=False):
                                st = e.stat(follow_symlinks=False)
                                out[e.path] = (st.st_size, st.st_mtime)
                        except OSError:
                            continue
            except OSError:
                continue
        return out

    def _loop(self):
        first = True
        folders = None
        while not self.stop_ev.is_set():
            c = self.cfg()
            if folders != c["folders"]:
                # مجلد جديد: الملفات الموجودة فيه من قبل ما بنفحصها، بس الجديدة
                folders = c["folders"]
                first = True
            now = self._list(folders)
            if first:
                self.seen = now
                first = False
            else:
                for p, sig in now.items():
                    if self.seen.get(p) == sig and p not in self.pending:
                        continue
                    if p.lower().endswith(PARTIAL):
                        continue
                    old = self.pending.get(p)
                    if old and old[:2] == sig:
                        n = old[2] + 1
                        if n >= 1 and self._unlocked(p):
                            self.pending.pop(p, None)
                            self.seen[p] = sig
                            self._handle(p, sig[0], c)
                        else:
                            self.pending[p] = (*sig, n)
                    else:
                        self.pending[p] = (*sig, 0)
                for p in list(self.seen):
                    if p not in now:
                        self.seen.pop(p, None)
                for p in list(self.pending):
                    if p not in now:
                        self.pending.pop(p, None)
            self.stop_ev.wait(2.5)

    @staticmethod
    def _unlocked(p):
        try:
            with open(p, "rb"):
                return True
        except OSError:
            return False

    def _wanted(self, name, c):
        k = kind_of(name)
        if c["all"]:
            return True
        return k in ("exec", "macro") or (k == "archive" and c["archives"])

    def _handle(self, path, size, c):
        name = os.path.basename(path)
        if not self._wanted(name, c):
            return
        self.scan_file(path, size)

    def scan_file(self, path, size=None, log=True):
        name = os.path.basename(path)
        if size is None:
            try:
                size = os.path.getsize(path)
            except OSError:
                size = 0
        self.scanning = name
        ent = {"path": path, "name": name, "size": size, "ts": time.time(), "kind": kind_of(name)}
        try:
            r = subprocess.run([MPCMD, "-Scan", "-ScanType", "3", "-File", path], capture_output=True, timeout=600,
                               creationflags=CREATE_NO_WINDOW)
            out = r.stdout.decode("utf-8", "replace") or r.stdout.decode("mbcs", "replace")
            if r.returncode == 2:
                m = THREAT_RE.search(out)
                threat = m.group(1).strip() if m else "تهديد غير معروف"
                time.sleep(1.5)
                gone = not os.path.exists(path)
                ent.update(state="threat", threat=threat, isolated=gone,
                           detail=f"{threat} · {'تم عزله' if gone else 'اكتُشف ولم يُعزل بعد'}")
                self.notify("تم عزل ملف خطير من التنزيلات" if gone else "اكتُشف ملف خطير في التنزيلات",
                            f"الملف {name} يحتوي على {threat.split(':')[-1].split('/')[-1].split('!')[0]}."
                            + (" تم عزله قبل تشغيله." if gone else " افتح بصمة لمعالجته."), kind="threat")
            elif r.returncode == 0:
                ent.update(state="safe", detail="لم يُعثر على تهديد")
                ext = os.path.splitext(name)[1].lower()
                if ext in SIGNED:
                    ok, who = signature(path)
                    if ok:
                        ent.update(detail=f"موقّع من {who}" if who else "موقّع رقمياً")
                    elif ok is False:
                        ent.update(state="unsigned", detail="غير موقّع رقمياً، ولم يُكتشف فيه تهديد")
                elif ext in ARCHIVE:
                    ent.update(detail="فُحص الملف المضغوط بما فيه من ملفات")
                elif ext in MACRO:
                    ent.update(detail="فُحص المستند بما فيه من وحدات ماكرو")
            else:
                ent.update(state="error", detail="تعذر فحص الملف")
        except subprocess.TimeoutExpired:
            ent.update(state="error", detail="استغرق الفحص وقتاً أطول من المتوقع")
        except OSError as e:
            ent.update(state="error", detail=str(e))
        finally:
            self.scanning = None
        if not log:
            return ent
        with self.lock:
            rows = self.log()
            rows.append(ent)
            self.store.set("dl_log", rows[-60:])
        return ent
