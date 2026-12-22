# -*- coding: utf-8 -*-
"""حماية الذواكر الخارجية: أول ما توصل ذاكرة بندوّر على حيل الفيروسات المعروفة (اختصارات مزيفة وملفات مخفية)."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from ctypes import wintypes

from .guard import EXEC
from .security import MPCMD
from .shred import INVALID, k32
from .store import data_dir
from .system import CREATE_NO_WINDOW, run_ps

HID, SYS, REP = 0x2, 0x4, 0x400
SKIP = {"system volume information", "$recycle.bin", "recycler", "found.000", "desktop.ini", "thumbs.db", "autorun.ico", ".trashes", ".spotlight-v100",
        ".fseventsd", ".ds_store", "bootmgr", "bootsect.bak", "msdownld.tmp", "wpsettings.dat", "indexervolumeguid", "android", "lost.dir"}
RUNNERS = {"cmd.exe", "powershell.exe", "pwsh.exe", "wscript.exe", "cscript.exe", "mshta.exe", "rundll32.exe", "regsvr32.exe", "msiexec.exe", "conhost.exe", "forfiles.exe"}
LNK_PS = ("$w=New-Object -ComObject WScript.Shell; $o=@{}; foreach($p in ($env:BASMA_F | ConvertFrom-Json)){ try { $s=$w.CreateShortcut($p);"
          " $o[$p]=@{ t=[string]$s.TargetPath; a=[string]$s.Arguments } } catch {} }; $o | ConvertTo-Json -Compress")


def is_usb(letter):
    """ذاكرة أو قرص موصول بـ USB (حتى لو ويندوز بيعتبره قرص ثابت)."""
    t = k32.GetDriveTypeW(letter + "\\")
    if t == 2:
        return True
    if t != 3:
        return False
    h = k32.CreateFileW("\\\\.\\" + letter, 0, 3, None, 3, 0, None)
    if h == INVALID:
        return False
    try:
        q, out, got = (wintypes.DWORD * 3)(0, 0, 0), (ctypes.c_ubyte * 1024)(), wintypes.DWORD()
        if not k32.DeviceIoControl(h, 0x2D1400, q, 12, out, 1024, ctypes.byref(got), None):
            return False
        return int.from_bytes(bytes(out[28:32]), "little") == 7  # BusTypeUsb
    finally:
        k32.CloseHandle(h)


def volume(letter):
    """الاسم والرقم التسلسلي، أو None إذا القرص مش جاهز."""
    name, serial = ctypes.create_unicode_buffer(261), wintypes.DWORD()
    old = ctypes.c_uint()
    k32.SetThreadErrorMode(1, ctypes.byref(old))  # بدون رسالة «أدخل قرصاً»
    try:
        if not k32.GetVolumeInformationW(letter + "\\", name, 261, ctypes.byref(serial), None, None, None, 0):
            return None
    finally:
        k32.SetThreadErrorMode(old.value, None)
    return {"name": name.value, "serial": f"{serial.value:08X}"}


def drives(test=is_usb):
    mask = k32.GetLogicalDrives()
    out = {}
    sysd = (os.environ.get("SystemDrive") or "C:").upper()
    for i in range(2, 26):
        d = chr(65 + i) + ":"
        if mask >> i & 1 and d != sysd and test(d):
            v = volume(d)
            if v:
                out[d] = v
    return out


def links(paths):
    return run_ps(LNK_PS, 60, {"BASMA_F": json.dumps(paths, ensure_ascii=False)}) or {} if paths else {}


def attrs(p):
    a = k32.GetFileAttributesW(p)
    return 0 if a in (-1, 0xFFFFFFFF) else a


def look(root, resolve=links):
    """بيرجّع اللي بيخوّف: اختصارات مزيفة، مشغّل تلقائي، برامج مخفية، وملفات المستخدم المخفية."""
    bad, hidden, risky, lnk = [], [], [], []
    names = {}
    level = [(root, 0)]
    while level:
        d, depth = level.pop()
        try:
            with os.scandir(d) as it:
                rows = list(it)[:5000]
        except OSError:
            continue
        for e in rows:
            low = e.name.lower()
            if low in SKIP:
                continue
            a, p = attrs(e.path), e.path
            if a & REP:
                continue
            isdir, ext = bool(a & 0x10), os.path.splitext(low)[1]
            blank = isdir and not e.name.strip(" \u00a0\u2000\u200b\u3000.")  # مجلد بدون اسم ظاهر
            if depth == 0:
                names[low] = p
            if depth == 0 and low == "autorun.inf" and not isdir:
                try:
                    with open(p, "rb") as f:
                        txt = f.read(65536).decode("utf-8", "ignore").lower()
                except OSError:
                    txt = ""
                if re.search(r"^\s*(open|shellexecute|shell\\\w+\\command)\s*=", txt, re.M):
                    bad.append({"path": p, "kind": "autorun", "why": "يطلب من ويندوز تشغيل برنامج عند فتح الذاكرة"})
            elif not isdir and ext == ".lnk":
                lnk.append((p, depth))
            elif not isdir and ext in EXEC:
                if a & HID:
                    bad.append({"path": p, "kind": "hiddenexe", "why": "برنامج أو سكربت مخفي"})
                risky.append(p)
            elif depth == 0 and (a & HID or blank) and not (low.startswith(".") and not a & SYS):
                hidden.append({"path": p, "dir": isdir, "blank": blank})
            if isdir and depth == 0:
                level.append((p, 1))
    info = resolve([p for p, _ in lnk[:300]])
    hid = {os.path.splitext(os.path.basename(h["path"]))[0].lower() for h in hidden}
    for p, depth in lnk:
        r = info.get(p) or {}
        t, args = (r.get("t") or ""), (r.get("a") or "")
        base = os.path.splitext(os.path.basename(p))[0].lower()
        exe = os.path.basename(t).lower()
        why = None
        if exe in RUNNERS:
            why = "اختصار يشغّل أوامر بدلاً من فتح ملف"
        elif os.path.splitext(exe)[1] in EXEC and (t.lower().startswith(root.lower()) or args):
            why = "اختصار يشغّل برنامجاً من الذاكرة نفسها"
        elif base in hid or (depth == 0 and base in names and not base.endswith(".lnk")):
            why = "اختصار يحمل اسم ملف أو مجلد مخفي"
        if why:
            bad.append({"path": p, "kind": "lnk", "why": why})
    return {"bad": bad, "hidden": hidden, "risky": risky[:40]}


def mp_scan(path, timeout=600, holder=None):
    """فحص Defender: safe أو threat أو error."""
    if not os.path.isfile(MPCMD):
        return "error"
    try:
        p = subprocess.Popen([MPCMD, "-Scan", "-ScanType", "3", "-File", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        if holder is not None:
            holder["p"] = p
        return {0: "safe", 2: "threat"}.get(p.wait(timeout), "error")
    except subprocess.TimeoutExpired:
        p.kill()
        return "error"
    except OSError:
        return "error"


class UsbGuard:
    def __init__(self, store, notify=None, lister=drives, scan=mp_scan, resolve=links):
        self.store, self.notify, self.lister, self.scan, self.resolve = store, notify or (lambda *a, **k: None), lister, scan, resolve
        self.lock = threading.Lock()
        self.cur, self.res, self.jobs = {}, {}, {}
        self.thread, self.stop_ev = None, threading.Event()

    def on(self):
        return bool(self.store.settings().get("usb_guard", True))

    def ensure(self):
        if self.on() and not (self.thread and self.thread.is_alive()):
            self.stop_ev = threading.Event()
            self.thread = threading.Thread(target=self._loop, args=(self.stop_ev,), daemon=True, name="usb-guard")
            self.thread.start()
        elif not self.on():
            self.stop_ev.set()

    def _loop(self, ev):
        first = True
        while not ev.is_set():
            try:
                self.poll(quiet=first)
            except Exception:  # noqa: BLE001
                pass
            first = False
            ev.wait(3)

    def poll(self, quiet=False):
        now = self.lister()
        with self.lock:
            new = [d for d, v in now.items() if (self.cur.get(d) or {}).get("serial") != v["serial"]]
            for d in list(self.res):
                if d not in now or d in new:
                    self.res.pop(d)
            self.cur = now
        if not quiet:
            for d in new:
                threading.Thread(target=self.check, args=(d, True), daemon=True).start()
        return new

    def check(self, d, auto=False, full=False):
        """فحص سريع للحيل، وبعده Defender للبرامج الظاهرة. full: كل الذاكرة بـ Defender."""
        with self.lock:
            v = self.cur.get(d)
            if not v or d in self.jobs:
                return
            job = self.jobs[d] = {"stage": "look", "stop": False}
        try:
            r = look(d + "\\", self.resolve)
            threats, errs = [], 0
            job["stage"] = "full" if full else "files"
            for p in [d + "\\"] if full else r["risky"]:
                if job["stop"]:
                    break
                st = self.scan(p, 7200 if full else 300, job)
                if st == "threat":
                    threats.append(p)
                elif st == "error" and not job["stop"]:
                    errs += 1
            out = {"bad": [b for b in r["bad"] if os.path.exists(b["path"])], "hidden": r["hidden"], "threats": [os.path.basename(t) or "الذاكرة" for t in threats],
                   "checked": len(r["risky"]), "full": full and not job["stop"], "errors": errs, "stopped": job["stop"], "ts": time.time()}
            with self.lock:
                if (self.cur.get(d) or {}).get("serial") == v["serial"]:
                    self.res[d] = out
            if auto:
                nm = f"{v['name'] or 'الذاكرة'} ({d})"
                if out["bad"] or threats:
                    self.notify("اكتُشف خطر في ذاكرة خارجية", f"لا تفتح {nm} قبل مراجعتها في بصمة.", kind="threat")
                elif out["hidden"]:
                    self.notify("ملفات مخفية في ذاكرة خارجية", f"تحتوي {nm} على ملفات مخفية. راجعها في بصمة.")
            return out
        finally:
            with self.lock:
                self.jobs.pop(d, None)

    def stop(self, d):
        j = self.jobs.get(d)
        if j:
            j["stop"] = True
            if j.get("p"):
                try:
                    j["p"].kill()
                except OSError:
                    pass

    def _known(self, d, paths, kind):
        """بس المسارات اللي لقيناها إحنا بالفحص."""
        have = {x["path"] for x in (self.res.get(d) or {}).get(kind, [])}
        out = [p for p in paths if p in have]
        if not out:
            raise ValueError("لم يعد العنصر موجوداً. أعد الفحص")
        return out

    def unhide(self, d, paths):
        n, fail = 0, 0
        for p in self._known(d, paths, "hidden"):
            a = attrs(p)
            ok = a and k32.SetFileAttributesW(p, (a & ~(HID | SYS)) or 0x80)
            if ok and not os.path.basename(p).strip(" \u00a0\u2000\u200b\u3000."):
                try:  # مجلد بدون اسم: بنعطيه اسم ليبين
                    os.rename("\\\\?\\" + p, self._free(os.path.join(os.path.dirname(p), "ملفات مستعادة")))
                except OSError:
                    pass
            n, fail = n + bool(ok), fail + (not ok)
        self._drop(d, paths, "hidden")
        return {"n": n, "failed": fail}

    @staticmethod
    def _free(p):
        b, e = os.path.splitext(p)
        i, q = 2, p
        while os.path.exists(q):
            q, i = f"{b} ({i}){e}", i + 1
        return q

    def _drop(self, d, paths, kind):
        with self.lock:
            r = self.res.get(d)
            if r:
                r[kind] = [x for x in r[kind] if x["path"] not in paths or (kind == "bad" and os.path.exists(x["path"]))]

    @staticmethod
    def qdir():
        p = os.path.join(data_dir(), "quarantine")
        os.makedirs(p, exist_ok=True)
        return p

    def quarantine(self, d, paths):
        """نقل للحجر باسم ما بيشتغل، مع إمكانية الإرجاع."""
        rows, n, fail = self.store.get("usb_q") or [], 0, 0
        for p in self._known(d, paths, "bad"):
            qid = uuid.uuid4().hex
            dst = os.path.join(self.qdir(), qid + ".quarantine")
            try:
                a = attrs(p)
                size = os.path.getsize(p)
                shutil.copyfile(p, dst)
                if os.path.getsize(dst) != size:
                    raise OSError("نسخة ناقصة")
                k32.SetFileAttributesW(p, 0x80)
                try:
                    os.remove(p)
                except OSError:
                    k32.SetFileAttributesW(p, a or 0x80)
                    raise
                rows.append({"id": qid, "path": p, "vol": self.cur.get(d, {}).get("serial"), "size": size, "ts": time.time()})
                n += 1
            except OSError:
                fail += 1
                if os.path.exists(p) and os.path.exists(dst):
                    os.remove(dst)
        self.store.set("usb_q", rows[-300:])
        self._drop(d, paths, "bad")
        return {"n": n, "failed": fail}

    def q_do(self, qid, restore):
        rows = self.store.get("usb_q") or []
        r = next((x for x in rows if x["id"] == qid), None)
        if not r:
            raise ValueError("العنصر غير موجود في الحجر")
        f = os.path.join(self.qdir(), re.sub(r"\W", "", qid) + ".quarantine")
        if restore:
            if (self.cur.get(r["path"][:2]) or {}).get("serial") != r["vol"]:
                raise ValueError("صِل الذاكرة نفسها أولاً لإرجاع الملف إليها")
            if not os.path.isfile(f):
                raise ValueError("لم يعد الملف موجوداً في الحجر")
            shutil.move(f, self._free(r["path"]))
        elif os.path.isfile(f):
            os.remove(f)
        self.store.set("usb_q", [x for x in rows if x["id"] != qid])

    def state(self):
        if not self.on():
            self.poll(quiet=True)
        out = []
        for d, v in self.cur.items():
            try:
                u = shutil.disk_usage(d + "\\")
                size, free = u.total, u.free
            except OSError:
                size = free = 0
            j = self.jobs.get(d)
            out.append({"id": d, **v, "size": size, "free": free, "job": j["stage"] if j else None, "res": self.res.get(d)})
        q = [{"id": r["id"], "name": os.path.basename(r["path"]), "path": r["path"], "ts": r["ts"], "size": r["size"]} for r in reversed(self.store.get("usb_q") or [])]
        return {"on": self.on(), "drives": out, "quarantine": q[:60], "defender": os.path.isfile(MPCMD), "bg": bool(self.store.settings().get("run_background"))}
