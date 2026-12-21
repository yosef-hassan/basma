"""مراقبة الأداء، والبطارية، والحرارة.

- الأداء: psutil (المعالج، الذاكرة، القرص، الشبكة، البرامج) ونوافذ «لا تستجيب».
- البطارية: تقرير ويندوز powercfg /batteryreport (السعة الأصلية والحالية والتاريخ).
- الحرارة: عداد ويندوز Thermal Zone (بدون صلاحيات)، و nvidia-smi لبطاقات NVIDIA.
"""
import ctypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from ctypes import wintypes

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

from .system import CREATE_NO_WINDOW

# برامج ما بنسمح بإنهائها لأنها جزء من ويندوز
PROTECTED = {"system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
             "services.exe", "lsass.exe", "svchost.exe", "fontdrvhost.exe", "dwm.exe", "memory compression",
             "secure system", "lsaiso.exe", "msmpeng.exe", "explorer.exe", "sihost.exe", "ctfmon.exe",
             "basma.exe", "msedgewebview2.exe", "audiodg.exe", "spoolsv.exe", "wudfhost.exe", "conhost.exe"}

# أسماء ودّية لبرامج شائعة
FRIENDLY = {"chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge", "firefox.exe": "Firefox", "brave.exe": "Brave",
            "opera.exe": "Opera", "msmpeng.exe": "Microsoft Defender", "explorer.exe": "مستكشف الملفات",
            "svchost.exe": "خدمات ويندوز", "dwm.exe": "مدير سطح المكتب", "discord.exe": "Discord", "code.exe": "Visual Studio Code",
            "teams.exe": "Microsoft Teams", "ms-teams.exe": "Microsoft Teams", "onedrive.exe": "OneDrive", "spotify.exe": "Spotify",
            "steam.exe": "Steam", "steamwebhelper.exe": "Steam", "whatsapp.exe": "WhatsApp", "telegram.exe": "Telegram",
            "photoshop.exe": "Adobe Photoshop", "winword.exe": "Microsoft Word", "excel.exe": "Microsoft Excel",
            "powerpnt.exe": "Microsoft PowerPoint", "outlook.exe": "Microsoft Outlook", "python.exe": "Python",
            "pythonw.exe": "Python", "node.exe": "Node.js", "claude.exe": "Claude", "msedgewebview2.exe": "Microsoft Edge WebView2",
            "searchhost.exe": "بحث ويندوز", "system": "النظام", "memory compression": "ضغط الذاكرة"}


def _hung_pids():
    """البرامج اللي عندها نافذة ظاهرة ما بتستجيب."""
    user32 = ctypes.windll.user32
    pids = set()
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        if user32.IsWindowVisible(h) and user32.IsHungAppWindow(h):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            pids.add(pid.value)
        return True

    user32.EnumWindows(proc(cb), 0)
    return pids


class Perf:
    def __init__(self):
        self.lock = threading.Lock()
        self.procs = {}  # pid -> Process (عشان cpu_percent يحسب من آخر مرة)
        self.last = None  # (time, disk, net)
        self.hist = {k: deque(maxlen=60) for k in ("cpu", "ram", "disk", "net")}
        self.ncpu = psutil.cpu_count() or 1 if psutil else 1
        if psutil:
            psutil.cpu_percent(None)

    def sample(self):
        if not psutil:
            return {"error": "مكتبة psutil غير متوفرة"}
        with self.lock:
            now = time.time()
            cpu = psutil.cpu_percent(None)
            vm = psutil.virtual_memory()
            dio = psutil.disk_io_counters()
            nio = psutil.net_io_counters()
            disk_rate = net_down = net_up = 0.0
            if self.last:
                dt = max(0.2, now - self.last[0])
                if dio and self.last[1]:
                    disk_rate = ((dio.read_bytes + dio.write_bytes) - (self.last[1].read_bytes + self.last[1].write_bytes)) / dt
                if nio and self.last[2]:
                    net_down = (nio.bytes_recv - self.last[2].bytes_recv) / dt
                    net_up = (nio.bytes_sent - self.last[2].bytes_sent) / dt
            self.last = (now, dio, nio)
            for k, v in (("cpu", cpu), ("ram", vm.percent), ("disk", disk_rate), ("net", net_down + net_up)):
                self.hist[k].append(round(v, 1))
            apps = self._apps()
            freq = psutil.cpu_freq()
            return {"cpu": cpu, "cores": psutil.cpu_count(False), "threads": self.ncpu,
                    "mhz": round(freq.current) if freq else 0,
                    "ram": {"used": vm.total - vm.available, "total": vm.total, "pct": vm.percent},
                    "disk": max(0, disk_rate), "down": max(0, net_down), "up": max(0, net_up),
                    "hist": {k: list(v) for k, v in self.hist.items()}, "apps": apps, "ts": now}

    def _apps(self):
        hung = _hung_pids()
        seen = set()
        groups = {}
        for p in psutil.process_iter(["name", "exe"]):
            pid = p.pid
            seen.add(pid)
            proc = self.procs.get(pid)
            if proc is None:
                proc = self.procs[pid] = p
                try:
                    proc.cpu_percent(None)
                except psutil.Error:
                    pass
                continue  # أول قراءة ما فيها نسبة
            try:
                c = proc.cpu_percent(None) / self.ncpu
                m = proc.memory_info().private if hasattr(proc.memory_info(), "private") else proc.memory_info().rss
            except psutil.Error:
                continue
            name = (p.info.get("name") or "").strip()
            if not name or pid in (0, 4):
                continue
            key = name.lower()
            g = groups.setdefault(key, {"name": FRIENDLY.get(key, re.sub(r"\.exe$", "", name, flags=re.I)), "exe": name,
                                        "cpu": 0.0, "mem": 0, "count": 0, "hung": False,
                                        "protected": key in PROTECTED or pid == os.getpid()})
            g["cpu"] += c
            g["mem"] += m
            g["count"] += 1
            g["hung"] = g["hung"] or pid in hung
            if pid == os.getpid() or pid == os.getppid():
                g["protected"] = True
        for pid in list(self.procs):
            if pid not in seen:
                self.procs.pop(pid, None)
        out = sorted(groups.values(), key=lambda g: (not g["hung"], -g["cpu"], -g["mem"]))[:12]
        for g in out:
            g["cpu"] = round(g["cpu"], 1)
        return out

    def kill(self, exe):
        """بينهي كل عمليات البرنامج اللي بهالاسم (للمستخدم الحالي)."""
        key = str(exe).lower()
        if not key or key in PROTECTED:
            raise PermissionError("لا يمكن إنهاء هذا البرنامج لأنه جزء من نظام ويندوز")
        procs = [p for p in psutil.process_iter(["name"]) if (p.info.get("name") or "").lower() == key
                 and p.pid not in (os.getpid(), os.getppid())]
        if not procs:
            raise ValueError("البرنامج لم يعد قيد التشغيل")
        for p in procs:
            try:
                p.terminate()
            except psutil.Error:
                pass
        gone, alive = psutil.wait_procs(procs, timeout=4)
        for p in alive:
            try:
                p.kill()
            except psutil.Error:
                pass
        gone2, alive2 = psutil.wait_procs(alive, timeout=3)
        if alive2:
            raise PermissionError("تعذر إنهاء بعض عمليات البرنامج. قد يتطلب ذلك صلاحيات المسؤول")
        return len(procs)


# ==================================================================== البطارية
def _dur(s):
    """P1DT2H3M4S -> ثواني."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (float(x) if x else 0 for x in m.groups())
    return int(d * 86400 + h * 3600 + mi * 60 + se)


def battery_report():
    out = os.path.join(tempfile.gettempdir(), "basma-battery.xml")
    try:
        subprocess.run(["powercfg", "/batteryreport", "/xml", "/output", out], capture_output=True, timeout=30,
                       creationflags=CREATE_NO_WINDOW)
        with open(out, encoding="utf-8", errors="ignore") as f:
            t = f.read()
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        try:
            os.remove(out)
        except OSError:
            pass

    def tag(k, src=t):
        m = re.search(r"<%s>([^<]*)</%s>" % (k, k), src)
        return m.group(1).strip() if m else ""

    bat = re.search(r"<Battery>(.*?)</Battery>", t, re.S)
    if not bat:
        return {"present": False}
    b = bat.group(1)
    design, full = int(tag("DesignCapacity", b) or 0), int(tag("FullChargeCapacity", b) or 0)
    hist = []
    for e in re.findall(r"<HistoryEntry(.*?)/>", t, re.S):
        a = dict(re.findall(r'(\w+)="([^"]*)"', e))
        if a.get("FullChargeCapacity") and a.get("DesignCapacity"):
            hist.append({"date": (a.get("LocalEndDate") or "")[:10], "full": int(a["FullChargeCapacity"]),
                         "cycles": int(a.get("CycleCount") or 0)})
    cycles = int(tag("CycleCount", b) or 0)
    if cycles <= 1 and hist:  # بعض الأجهزة بترجع 1 بالقيمة الحالية، فبناخد آخر قيمة بالتاريخ
        cycles = next((h["cycles"] for h in reversed(hist) if h["cycles"]), cycles)
    est = re.search(r"<RuntimeEstimates>(.*?)</RuntimeEstimates>", t, re.S)
    run_full = run_design = 0
    if est:
        mf = re.search(r"<FullChargeCapacity>.*?<ActiveRuntime>([^<]*)</ActiveRuntime>", est.group(1), re.S)
        md = re.search(r"<DesignCapacity>.*?<ActiveRuntime>([^<]*)</ActiveRuntime>", est.group(1), re.S)
        run_full, run_design = _dur(mf.group(1) if mf else ""), _dur(md.group(1) if md else "")
    health = round(full / design * 100) if design and full else None
    return {"present": True, "name": tag("Id", b), "maker": tag("Manufacturer", b), "chem": tag("Chemistry", b),
            "design": design, "full": full, "health": health, "cycles": cycles, "history": hist[-26:],
            "run_full": run_full, "run_design": run_design}


# ==================================================================== الحرارة
class _PDH_VALUE(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class _PDH_ITEM(ctypes.Structure):
    _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _PDH_VALUE)]


class Thermal:
    """حرارة المعالج من عداد Thermal Zone، وبطاقة NVIDIA من nvidia-smi."""

    def __init__(self):
        self.lock = threading.Lock()
        self.q = None
        self.c = None
        self.hist = deque(maxlen=120)  # كل 5 ثواني = 10 دقائق
        self.last = None
        self.hot_since = None
        self.smi = shutil.which("nvidia-smi") or (r"C:\Windows\System32\nvidia-smi.exe" if os.path.exists(r"C:\Windows\System32\nvidia-smi.exe") else None)
        self.thread = None

    def _cpu(self):
        pdh = ctypes.windll.pdh
        if self.q is None:
            q, c = wintypes.HANDLE(), wintypes.HANDLE()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0:
                return None
            path = r"\Thermal Zone Information(*)\High Precision Temperature"
            if pdh.PdhAddEnglishCounterW(q, path, 0, ctypes.byref(c)) != 0:
                path = r"\Thermal Zone Information(*)\Temperature"
                if pdh.PdhAddEnglishCounterW(q, path, 0, ctypes.byref(c)) != 0:
                    self.q = False
                    return None
            self.q, self.c, self.hp = q, c, "High" in path
        if not self.q:
            return None
        if pdh.PdhCollectQueryData(self.q) != 0:
            return None
        size, count = wintypes.DWORD(0), wintypes.DWORD(0)
        pdh.PdhGetFormattedCounterArrayW(self.c, 0x200, ctypes.byref(size), ctypes.byref(count), None)
        if not size.value:
            return None
        buf = (ctypes.c_byte * size.value)()
        if pdh.PdhGetFormattedCounterArrayW(self.c, 0x200, ctypes.byref(size), ctypes.byref(count), buf) != 0:
            return None
        items = ctypes.cast(buf, ctypes.POINTER(_PDH_ITEM))
        vals = []
        for i in range(count.value):
            k = items[i].FmtValue.doubleValue
            k = k / 10 if self.hp else k  # بعشر الكلفن
            c = k - 273.15
            if 5 < c < 125:
                vals.append(c)
        return round(max(vals), 1) if vals else None

    def _gpu(self):
        if not self.smi:
            return None
        try:
            r = subprocess.run([self.smi, "--query-gpu=temperature.gpu,utilization.gpu,name", "--format=csv,noheader,nounits"],
                               capture_output=True, timeout=5, creationflags=CREATE_NO_WINDOW)
            parts = [x.strip() for x in r.stdout.decode("utf-8", "ignore").splitlines()[0].split(",")]
            return {"temp": float(parts[0]), "load": float(parts[1]), "name": parts[2]}
        except (OSError, subprocess.SubprocessError, IndexError, ValueError):
            return None

    def read(self):
        with self.lock:
            cpu, gpu = self._cpu(), self._gpu()
            self.last = {"cpu": cpu, "gpu": gpu, "ts": time.time()}
            self.hist.append({"cpu": cpu, "gpu": gpu["temp"] if gpu else None})
            top = max([x for x in (cpu, gpu and gpu["temp"]) if x] or [0])
            if top >= 90:
                self.hot_since = self.hot_since or time.time()
            else:
                self.hot_since = None
            return self.last

    def ensure_running(self):
        """سحب قراءة كل 5 ثواني بالخلفية لحد ما يسكّر البرنامج، عشان يكون في تاريخ وتنبيه."""
        if self.thread and self.thread.is_alive():
            return

        def loop():
            while True:
                try:
                    self.read()
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(5)

        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()

    def state(self):
        hot = self.hot_since and time.time() - self.hot_since >= 180
        return {"now": self.last, "hist": list(self.hist), "hot": bool(hot),
                "hot_for": int(time.time() - self.hot_since) if self.hot_since else 0}
