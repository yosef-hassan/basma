# -*- coding: utf-8 -*-
"""الحذف النهائي: بنكتب فوق محتوى الملف، بنغيّر اسمه، وبعدها بنحذفه بدون سلة المحذوفات.

الضمان بيختلف حسب القرص: على HDD الكتابة فوق المحتوى مرة وحدة بتكفي، أما على SSD والفلاش
القرص نفسه بيوزّع الكتابة، فما منقدر نوعد إنه ما ضل نسخة قديمة. لهيك النتيجة بتوضّح هالاشي.
"""
import ctypes
import os
import re
import stat
import sys
import threading
import time
import uuid
from ctypes import wintypes

from .elevate import run_admin_ps
from .space import is_protected
from .store import data_dir
from .system import is_admin, run_ps

WORD = "حذف"
MAX_FILES = 200_000
CHUNK = 4 * 1024 * 1024
TAG_LINKS = {0xA000000C, 0xA0000003}  # رابط رمزي ونقطة وصل: بنشيل الرابط بس
ATTR_COMPRESSED, ATTR_SPARSE = 0x800, 0x200
ATTR_CLOUD = 0x1000 | 0x40000 | 0x400000  # ملف موجود بالسحابة بس

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
k32.CreateFileW.restype = wintypes.HANDLE
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
k32.FindFirstStreamW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
k32.FindFirstStreamW.restype = wintypes.HANDLE
k32.FindNextStreamW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
k32.FindClose.argtypes = [wintypes.HANDLE]
INVALID = ctypes.c_void_p(-1).value
GUARDED = {"vault": None}  # مجلد خزنة بصمة


def _lp(p):
    """بادئة المسارات الطويلة، وكمان بتمنع ويندوز يغيّر أسماء بتنتهي بنقطة أو فراغ."""
    return p if p.startswith("\\\\") else "\\\\?\\" + p


# ------------------------------------------------------------------ القرص
def drive_kind(letter):
    """HDD أو SSD أو USB (فلاش) أو NET أو فاضي إذا مش معروف. ما بدها صلاحيات."""
    t = k32.GetDriveTypeW(letter + "\\")
    if t == 4:
        return "NET"
    if t == 2:
        return "USB"
    h = k32.CreateFileW("\\\\.\\" + letter, 0, 3, None, 3, 0, None)
    if h == INVALID:
        return ""
    try:
        query = (wintypes.DWORD * 3)(7, 0, 0)  # StorageDeviceSeekPenaltyProperty
        out = (ctypes.c_ubyte * 12)()
        got = wintypes.DWORD()
        if not k32.DeviceIoControl(h, 0x2D1400, query, 12, out, 12, ctypes.byref(got), None) or got.value < 9:
            return ""
        return "HDD" if out[8] else "SSD"
    finally:
        k32.CloseHandle(h)


def bitlocker(letters):
    """حالة التشفير بدون صلاحيات المسؤول: {"C:": True/False}."""
    letters = [x for x in letters if re.fullmatch(r"[A-Z]:", x)]
    if not letters:
        return {}
    arr = ",".join(f"'{x}'" for x in letters)
    r = run_ps("$s = New-Object -ComObject Shell.Application; $o = @{}; foreach ($d in @(" + arr + ")) {"
               " $o[$d] = [int]$s.NameSpace($d).Self.ExtendedProperty('System.Volume.BitLockerProtection') };"
               " $o | ConvertTo-Json -Compress", 30) or {}
    # 1 مفعّل، 2 معطّل، والباقي حالات وسط أو غير معروفة
    return {k: v == 1 for k, v in r.items() if v in (1, 2)}


# ------------------------------------------------------------------ الحماية من الغلط
def canon(path):
    """المسار الحقيقي بدون ما نتبع آخر جزء (عشان الرابط ينعامل كرابط)."""
    p = str(path).strip().strip('"')
    if p.startswith("\\\\?\\") and not p.startswith("\\\\?\\UNC"):
        p = p[4:]
    if not p or not os.path.isabs(p):
        raise ValueError("المسار غير صالح")
    p = os.path.abspath(p)
    parent, name = os.path.split(p)
    if not name:
        return p
    parent = os.path.realpath(parent)
    if parent.startswith("\\\\?\\") and not parent.startswith("\\\\?\\UNC"):
        parent = parent[4:]
    # الاسم الطويل الحقيقي بدل الاسم المختصر (PROGRA~1)
    buf = ctypes.create_unicode_buffer(32768)
    full = os.path.join(parent, name)
    if k32.GetLongPathNameW(full, buf, 32768):
        full = buf.value
    return full


def _known_folders():
    out = [os.path.expanduser("~"), data_dir()]
    for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "PUBLIC", "OneDrive",
              "OneDriveConsumer", "OneDriveCommercial"):
        out.append(os.environ.get(v))
    if getattr(sys, "frozen", False):
        out.append(os.path.dirname(sys.executable))
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            i = 0
            while True:
                try:
                    out.append(os.path.expandvars(str(winreg.EnumValue(k, i)[1])))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return {os.path.normcase(os.path.realpath(x)).rstrip("\\") for x in out if x and os.path.isabs(x)}


def why_blocked(p):
    """سبب المنع أو None. المنع بيشمل المجلد نفسه وأي مجلد فوقه، ومجلدات بصمة وويندوز بكل ما فيها."""
    if p.startswith("\\\\"):
        return "المواقع الشبكية غير مدعومة"
    n = os.path.normcase(p).rstrip("\\")
    parts = n.split("\\")
    if len(parts) <= 1:
        return "لا يمكن حذف قرص كامل"
    if is_protected(p):
        return "مجلد يحتاجه ويندوز أو البرامج"
    if parts[1] == "users" and len(parts) <= 3:
        return "مجلد حساب مستخدم"
    for g in _known_folders():
        if n == g or g.startswith(n + "\\"):
            return "مجلد أساسي في ويندوز أو يحتوي عليه"
    v = GUARDED["vault"]
    if v:
        v = os.path.normcase(os.path.realpath(v)).rstrip("\\")
        if n == v or n.startswith(v + "\\") or v.startswith(n + "\\"):
            return "يحتوي على خزنة بصمة"
    own = [data_dir()] + ([os.path.dirname(sys.executable)] if getattr(sys, "frozen", False) else [])
    for g in own + [os.environ.get("SystemRoot") or "C:\\Windows"]:
        g = os.path.normcase(os.path.realpath(g)).rstrip("\\")
        if n.startswith(g + "\\"):
            return "ملفات يحتاجها ويندوز أو بصمة"
    return None


# ------------------------------------------------------------------ محو ملف واحد
def _open_exclusive(path):
    """بنفتح الملف لحالنا. إذا برنامج تاني فاتحه بيفشل هون قبل ما نغيّر فيه اشي."""
    import msvcrt
    # GENERIC_READ | GENERIC_WRITE | DELETE، بدون مشاركة، وبكتابة مباشرة للقرص
    h = k32.CreateFileW(path, 0xC0010000, 0, None, 3, 0x80000000, None)
    if h == INVALID:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(h, os.O_RDWR | os.O_BINARY), "r+b", buffering=0)


def _fill(f, n, tick=None):
    while n > 0:
        w = f.write(os.urandom(min(CHUNK, n)))
        n -= w
        if tick:
            tick(w)


def overwrite(path, tick=None, keep=False):
    """كتابة فوق المحتوى كله، وبعدها فوق بقية آخر كتلة، وبعدها تصفير الحجم."""
    with _open_exclusive(path) as f:
        size = os.fstat(f.fileno()).st_size
        _fill(f, size, tick)
        os.fsync(f.fileno())  # الملفات الصغيرة محفوظة بجدول القرص نفسه، فلازم تنكتب بحجمها أول
        if keep:
            return size
        if size % 4096:
            _fill(f, 4096 - size % 4096)
            os.fsync(f.fileno())
        f.truncate(0)
        os.fsync(f.fileno())
    return size


class _STREAM(ctypes.Structure):
    _fields_ = [("size", ctypes.c_longlong), ("name", ctypes.c_wchar * 296)]


def _streams(path):
    """البيانات الجانبية المرتبطة بالملف (متل رابط التنزيل Zone.Identifier)."""
    d = _STREAM()
    h = k32.FindFirstStreamW(path, 0, ctypes.byref(d), 0)
    out = []
    if h == INVALID:
        return out
    try:
        while True:
            if d.name != "::$DATA":
                out.append(d.name)
            if not k32.FindNextStreamW(h, ctypes.byref(d)):
                return out
    finally:
        k32.FindClose(h)


def _rand_name(path):
    d = os.path.dirname(path)
    new = os.path.join(d, uuid.uuid4().hex[:12])
    try:
        os.rename(path, new)
        return new
    except OSError:
        return path


def _tag(st):
    return getattr(st, "st_reparse_tag", 0) or 0


def shred_file(path, tick=None):
    """بيرجّع full إذا انكتب فوق المحتوى، أو weak إذا انحذف بدون ضمان الكتابة فوقه."""
    p = _lp(path)
    st = os.lstat(p)
    attrs = st.st_file_attributes
    if _tag(st) in TAG_LINKS:
        os.unlink(p)
        return "full"
    if attrs & stat.FILE_ATTRIBUTE_READONLY:
        os.chmod(p, stat.S_IWRITE)
    # رابط ثابت: نفس المحتوى إله اسم تاني بمكان تاني، والكتابة فوقه بتخرّب هداك الملف
    if st.st_nlink > 1 or attrs & ATTR_CLOUD:
        os.unlink(p)
        return "weak"
    for s in _streams(p):
        try:
            overwrite(p + s.removesuffix(":$DATA"))
        except OSError:
            pass
    overwrite(p, tick)
    os.unlink(_rand_name(p))
    return "weak" if attrs & (ATTR_COMPRESSED | ATTR_SPARSE) else "full"


def _err(e):
    code = getattr(e, "winerror", 0)
    if code in (32, 33):
        return "الملف مفتوح في برنامج آخر"
    if code == 5:
        return "لا توجد صلاحية للوصول إليه"
    if code in (2, 3):
        return "لم يعد موجوداً"
    if code == 145:
        return "المجلد يحتوي على ملفات لم تُحذف"
    return "تعذّر الحذف" + (f" (الرمز {code})" if code else "")


# ------------------------------------------------------------------ آثار الملفات الأخيرة
_RECENT_PS = r"""
$sh = New-Object -ComObject WScript.Shell
@(Get-ChildItem -LiteralPath $env:BASMA_RECENT -Filter *.lnk -File -Force | ForEach-Object {
  try { @{ l=$_.FullName; t=$sh.CreateShortcut($_.FullName).TargetPath } } catch {} }) | ConvertTo-Json -Compress
"""


def clean_recent(gone):
    """بيشيل اختصارات «الملفات الأخيرة» اللي بتأشر على اللي انحذف."""
    folder = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Recent")
    rows = run_ps(_RECENT_PS, 60, env={**os.environ, "BASMA_RECENT": folder}) or []
    if isinstance(rows, dict):
        rows = [rows]
    gone = {os.path.normcase(x) for x in gone}
    n = 0
    for r in rows:
        t = os.path.normcase(r.get("t") or "")
        while t:
            if t in gone:
                try:
                    os.remove(r["l"])
                    n += 1
                except OSError:
                    pass
                break
            up = os.path.dirname(t)
            if up == t:
                break
            t = up
    return n


def retrim(letters):
    letters = [x[0] for x in letters if re.fullmatch(r"[A-Z]:", x)]
    if not letters:
        return "none"
    cmd = "; ".join(f"Optimize-Volume -DriveLetter {x} -ReTrim -ErrorAction Stop" for x in letters)
    if is_admin():
        r = run_ps("try { " + cmd + "; @{ok=$true} | ConvertTo-Json } catch { @{ok=$false} | ConvertTo-Json }", 900)
    else:
        try:
            r = run_admin_ps(cmd + "; Done @{ ok = $true }")
        except PermissionError:
            return "denied"
        except (OSError, TimeoutError):
            return "failed"
    return "ok" if (r or {}).get("ok") else "failed"


# ------------------------------------------------------------------ المهمة
class Shredder:
    def __init__(self, store):
        self.store = store
        self.lock = threading.RLock()
        self.items = []      # العناصر الجاهزة للحذف
        self.queue = []      # مسارات بانتظار الحساب
        self.rejected = []   # عناصر ممنوعة مع السبب
        self.rev = 0
        self.phase = "idle"  # idle | scanning | running | trim | done
        self.prog = {}
        self.result = None
        self.locked = {}     # حالة BitLocker
        self.stop = False

    # ------------------------------------------------ الاختيار
    def add(self, paths):
        with self.lock:
            if self.phase in ("running", "trim"):
                raise RuntimeError("يوجد حذف قيد التنفيذ. انتظر حتى ينتهي")
            if self.phase == "done":
                self.result = None
                self.phase = "idle"
            if not self.queue and self.phase == "idle":
                self.rejected = []
            self.queue += [str(p) for p in paths][:5000]
            if self.phase != "scanning":
                self.phase = "scanning"
                threading.Thread(target=self._scan, daemon=True).start()

    def remove(self, iid):
        with self.lock:
            if self.phase in ("running", "trim"):
                return
            self.items = [x for x in self.items if x["id"] != iid] if iid else []
            if not iid:
                self.queue, self.rejected, self.result = [], [], None
                if self.phase == "done":
                    self.phase = "idle"
            self.rev += 1

    def _scan(self):
        while True:
            with self.lock:
                if not self.queue:
                    self.phase = "idle"
                    need = {x["drive"] for x in self.items if x["kind"] == "SSD"} - set(self.locked)
                    break
                raw = self.queue.pop(0)
            name = os.path.basename(raw.rstrip("\\")) or raw
            try:
                p = canon(raw)
                why = why_blocked(p)
                it = None if why else self._measure(p)
            except FileNotFoundError:
                why = "غير موجود"
            except (OSError, ValueError) as e:
                why = str(e) if isinstance(e, ValueError) else _err(e)
            with self.lock:
                if why:
                    if not any(r["name"] == name and r["why"] == why for r in self.rejected):
                        self.rejected.append({"name": name, "why": why})
                    continue
                n = os.path.normcase(p)
                if any(n == x["n"] or n.startswith(x["n"] + "\\") for x in self.items):
                    continue
                self.items = [x for x in self.items if not x["n"].startswith(n + "\\")] + [it]
                self.rev += 1
        if need:
            try:
                self.locked.update(bitlocker(sorted(need)))
            except Exception:  # noqa: BLE001
                pass

    def _measure(self, p):
        st = os.lstat(_lp(p))
        drive = p[:2].upper()
        link = _tag(st) in TAG_LINKS
        is_dir = stat.S_ISDIR(st.st_mode) and not link
        files, dirs, size, hidden = [], [], 0, 0
        if not is_dir:
            files = [p]
            size = 0 if link else st.st_size
        else:
            todo = [p]
            while todo:
                d = todo.pop()
                dirs.append(d)
                try:
                    with os.scandir(_lp(d)) as sc:
                        entries = list(sc)
                except OSError:
                    hidden += 1
                    continue
                for e in entries:
                    try:
                        s = e.stat(follow_symlinks=False)
                    except OSError:
                        hidden += 1
                        continue
                    child = os.path.join(d, e.name)
                    if stat.S_ISDIR(s.st_mode) and _tag(s) not in TAG_LINKS:
                        todo.append(child)
                    else:
                        files.append(child)
                        size += s.st_size
                if len(files) > MAX_FILES:
                    raise ValueError(f"يحتوي على أكثر من {MAX_FILES:,} ملف. اختر مجلدات أصغر")
        low = os.path.normcase(p)
        notes = []
        for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            r = os.environ.get(v)
            if r and low.startswith(os.path.normcase(r) + "\\"):
                notes.append("onedrive")
                break
        if drive == (os.environ.get("SystemDrive") or "C:").upper():
            notes.append("restore")
        if os.path.isfile(os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Microsoft\Windows\FileHistory\Configuration\Config1.xml")):
            notes.append("history")
        return {"id": uuid.uuid4().hex[:10], "path": p, "n": low.rstrip("\\"), "name": os.path.basename(p), "dir": is_dir,
                "link": link, "files": files, "dirs": dirs, "size": size, "hidden": hidden, "drive": drive,
                "kind": drive_kind(drive), "notes": notes}

    # ------------------------------------------------ الحالة
    def state(self):
        with self.lock:
            items = [{k: x[k] for k in ("id", "path", "name", "dir", "link", "size", "drive", "kind", "notes", "hidden")}
                     | {"count": len(x["files"])} for x in self.items]
            return {"phase": self.phase, "items": items, "rejected": self.rejected[-20:], "rev": self.rev,
                    "count": sum(x["count"] for x in items), "size": sum(x["size"] for x in items),
                    "prog": dict(self.prog), "result": self.result, "admin": is_admin(),
                    "unlocked": sorted({x["drive"] for x in items if self.locked.get(x["drive"]) is False})}

    def cancel(self):
        self.stop = True  # بيوقف بعد الملف الحالي، عشان ما يضل ملف نصه ممحي

    # ------------------------------------------------ التنفيذ
    def run(self, rev, word, traces=True, trim=True):
        with self.lock:
            if self.phase != "idle" or not self.items:
                raise RuntimeError("لا توجد ملفات جاهزة للحذف")
            if str(word).strip() != WORD:
                raise ValueError(f"اكتب كلمة «{WORD}» للمتابعة")
            if rev != self.rev:
                raise RuntimeError("تغيّرت القائمة. راجعها ثم أعد المحاولة")
            items, self.items = self.items, []
            self.rev += 1
            self.stop = False
            self.phase = "running"
            self.prog = {"done": 0, "bytes": 0, "count": sum(len(x["files"]) for x in items), "size": sum(x["size"] for x in items)}
        threading.Thread(target=self._run, args=(items, traces, trim), daemon=True).start()

    def _run(self, items, traces, trim):
        drives, failed, gone, left = {}, [], [], []
        ok_files = ok_bytes = n_traces = 0
        trim_state = "off"

        def tick(n):
            self.prog["bytes"] += n
        try:
            for it in items:
                bad = 0
                dr = drives.setdefault(it["drive"], {"drive": it["drive"], "kind": it["kind"], "count": 0, "weak": 0})
                for f in it["files"]:
                    if self.stop:
                        break
                    before = self.prog["bytes"]
                    try:
                        sz = os.lstat(_lp(f)).st_size
                        if shred_file(f, tick) == "weak":
                            dr["weak"] += 1
                        dr["count"] += 1
                        ok_files += 1
                        ok_bytes += sz
                        gone.append(f)
                        self.prog["bytes"] = before + sz
                    except OSError as e:
                        bad += 1
                        failed.append({"name": os.path.basename(f), "why": _err(e)})
                    self.prog["done"] += 1
                if self.stop:
                    left.append(it["path"])
                    continue
                # من الأعمق للأعلى. إذا ضل اشي جوا المجلد ما بينحذف
                for d in sorted(it["dirs"], key=lambda x: -x.count("\\")):
                    try:
                        q = _lp(d)
                        if os.lstat(q).st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
                            os.chmod(q, stat.S_IWRITE)
                        with os.scandir(q) as sc:
                            if any(True for _ in sc):
                                raise OSError(None, "", d, 145)
                        os.rmdir(_rand_name(q))
                        gone.append(d)
                    except OSError as e:
                        if not bad:
                            failed.append({"name": os.path.basename(d), "why": _err(e)})
                            bad += 1
            self._forget(gone)
            if traces and gone:
                try:
                    n_traces = clean_recent(gone)
                except Exception:  # noqa: BLE001
                    n_traces = -1
            ssd = [d["drive"] for d in drives.values() if d["kind"] == "SSD" and d["count"]]
            if trim and ssd:
                with self.lock:
                    self.phase = "trim"
                try:
                    trim_state = retrim(ssd)
                except Exception:  # noqa: BLE001
                    trim_state = "failed"
            if ok_files:
                # بدون أسماء: السجل ما لازم يكشف شو انحذف
                self.store.add_history(f"{ok_files} ملف", ok_bytes, "shred")
        finally:
            with self.lock:
                self.result = {"count": ok_files, "bytes": ok_bytes, "drives": [d for d in drives.values() if d["count"]],
                               "failed": failed[:50], "failed_n": len(failed), "traces": n_traces, "trim": trim_state,
                               "cancelled": self.stop}
                self.phase = "done"

    def _forget(self, gone):
        """بنشيل الملفات المحذوفة من بيانات بصمة نفسه (بصمات المكررات وسجل التنزيلات)."""
        low = {os.path.normcase(x) for x in gone}
        try:
            for x in gone:
                self.store.forget(os.path.normcase(x))
            log = self.store.get("dl_log") or []
            keep = [r for r in log if os.path.normcase(str(r.get("path", ""))) not in low]
            if len(keep) != len(log):
                self.store.set("dl_log", keep)
        except Exception:  # noqa: BLE001
            pass
