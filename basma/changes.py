# -*- coding: utf-8 -*-
"""ما الذي تغيّر: لقطة يومية (برامج، بدء التشغيل، مساحة) ومقارنتها بلقطة أقدم."""
import datetime
import json
import os
import threading
import time

from .store import data_dir

DAY = 86400
KEEP = 35
BUDGET = 120  # أقصى مدة لحساب أحجام المجلدات بالثواني


def user_dirs():
    import winreg
    ids = {"سطح المكتب": "Desktop", "المستندات": "Personal", "الصور": "My Pictures", "الفيديو": "My Video", "الموسيقى": "My Music",
           "التنزيلات": "{374DE290-123F-4565-9164-39C4925E467B}"}
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            for n, v in ids.items():
                try:
                    p = os.path.expandvars(winreg.QueryValueEx(k, v)[0])
                except OSError:
                    continue
                if os.path.isdir(p):
                    out[n] = p
    except OSError:
        pass
    loc = os.environ.get("LOCALAPPDATA")
    if loc:
        out["بيانات البرامج"] = loc
    return out


def tree_size(root, deadline, stop=lambda: False):
    total, stack, n = 0, [root], 0
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                        if st.st_file_attributes & 0x400:
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += st.st_size
                    except OSError:
                        continue
                    n += 1
                    if n % 2000 == 0:
                        if time.monotonic() > deadline or stop():
                            return None
                        time.sleep(0.002)  # بدون ما نثقّل القرص
        except OSError:
            continue
    return total


def collect():
    import psutil
    from . import apps, startup
    a = {}
    for x in apps.list_win32():
        a[x["id"]] = {"n": x["name"], "v": x["version"], "s": x["size"], "d": x["date"]}
    for x in apps.list_store():
        q = x["id"][5:].split("_")
        a[f"APPX|{q[0]}_{q[-1]}"] = {"n": x["name"], "v": x["version"], "s": 0, "d": x["date"]}
    st = {x["id"]: {"n": x["name"], "on": bool(x["enabled"])} for x in startup.list_entries()}
    dr = {}
    for p in psutil.disk_partitions():
        if "fixed" in p.opts and "removable" not in p.opts:
            try:
                u = psutil.disk_usage(p.mountpoint)
                dr[p.mountpoint[:2]] = [u.free, u.total]
            except OSError:
                pass
    end = time.monotonic() + BUDGET
    dirs = {}
    for n, p in user_dirs().items():
        s = tree_size(p, end)
        if s is not None:
            dirs[n] = [p, s]
    return {"ts": time.time(), "apps": a, "start": st, "drives": dr, "dirs": dirs}


def compare(old, new):
    out = []
    since = datetime.date.fromtimestamp(old["ts"]).isoformat()
    for k, x in new["apps"].items():
        o = old["apps"].get(k)
        if not o:
            out.append({"t": "app+", "name": x["n"], "size": x["s"], "date": x["d"] if x["d"] >= since else "", "ver": x["v"]})
        elif o["v"] != x["v"]:
            out.append({"t": "app~", "name": x["n"], "from": o["v"], "ver": x["v"]})
    for k, o in old["apps"].items():
        if k not in new["apps"]:
            out.append({"t": "app-", "name": o["n"]})
    for k, x in new["start"].items():
        o = old["start"].get(k)
        if not o:
            out.append({"t": "start+", "id": k, "name": x["n"], "on": x["on"]})
        elif o["on"] != x["on"]:
            out.append({"t": "start~", "id": k, "name": x["n"], "on": x["on"]})
    for k, o in old["start"].items():
        if k not in new["start"]:
            out.append({"t": "start-", "name": o["n"]})
    for n, (p, s) in new["dirs"].items():
        o = old["dirs"].get(n)
        if o and o[0] == p and abs(s - o[1]) >= 200 * 1048576:
            out.append({"t": "dir", "name": n, "path": p, "diff": s - o[1], "size": s})
    order = {"start+": 0, "app+": 1, "app-": 2, "start~": 3, "start-": 4, "dir": 5, "app~": 6}
    out.sort(key=lambda e: (order[e["t"]], -abs(e.get("diff", 0)), e["name"].lower()))
    dr = [{"id": d, "free": f, "total": t, "diff": f - old["drives"][d][0] if d in old["drives"] else None} for d, (f, t) in new["drives"].items()]
    return {"items": out, "drives": dr}


class Changes:
    def __init__(self, collector=collect, path=None):
        self.collector, self.path = collector, path or os.path.join(data_dir(), "changes.json")
        self.lock = threading.Lock()
        self.busy, self.err, self.thread = False, None, None

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                r = json.load(f)
            return [x for x in r if isinstance(x, dict) and "apps" in x and "ts" in x]
        except (OSError, ValueError):
            return []

    def ensure(self, delay=150):
        if self.thread and self.thread.is_alive():
            return

        def loop():
            time.sleep(delay)
            while True:
                s = self._load()
                if not s or time.time() - s[-1]["ts"] > 20 * 3600:
                    self.take()
                time.sleep(3600)
        self.thread = threading.Thread(target=loop, daemon=True, name="changes")
        self.thread.start()

    def start(self):
        if not self.busy:
            threading.Thread(target=self.take, daemon=True).start()

    def take(self):
        with self.lock:
            if self.busy:
                return
            self.busy = True
        try:
            self.err = None
            snap = self.collector()
            rows = self._load()
            day = datetime.date.fromtimestamp
            # آخر لقطة باليوم بس، إلا أول لقطة إلنا على الإطلاق
            rows = [r for i, r in enumerate(rows) if i == 0 or day(r["ts"]) != day(snap["ts"])] + [snap]
            rows = rows[-KEEP:]
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.path)
        except Exception:  # noqa: BLE001
            self.err = "تعذّر أخذ لقطة جديدة. أعد المحاولة"
        finally:
            self.busy = False

    def state(self, days=7):
        rows = self._load()
        out = {"busy": self.busy, "error": self.err, "n": len(rows), "last": rows[-1]["ts"] if rows else None, "days": days}
        if len(rows) < 2:
            return out
        new, target = rows[-1], rows[-1]["ts"] - days * DAY
        old = min(rows[:-1], key=lambda r: abs(r["ts"] - target))
        return {**out, "since": old["ts"], "exact": abs(old["ts"] - target) < 1.5 * DAY, **compare(old, new)}
