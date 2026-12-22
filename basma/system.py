# -*- coding: utf-8 -*-
"""أقسام النظام: حالة الجهاز، صحة القطع والتعريفات، الملفات المؤقتة، وملفات النظام الكبيرة."""
import ctypes
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

from .engine import Job

CREATE_NO_WINDOW = 0x08000000
SYSDRIVE = (os.environ.get("SystemDrive") or "C:") + "\\"
WINDIR = os.environ.get("WINDIR") or r"C:\Windows"
LOCAL = os.environ.get("LOCALAPPDATA") or ""
ROAMING = os.environ.get("APPDATA") or ""
PROGDATA = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin():
    """بيفتح بصمة من جديد كمدير. بيرجع True إذا المستخدم وافق."""
    exe = sys.executable
    if getattr(sys, "frozen", False):
        args = f"--takeover {os.getpid()}"  # بدون --background و--do، لحتى تفتح النافذة وما يتكرر طلب قديم
        cwd = os.path.dirname(exe)
    else:
        w = exe.replace("python.exe", "pythonw.exe")
        exe = w if os.path.exists(w) else exe
        args = f"-m basma --takeover {os.getpid()}"
        cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, args, cwd, 1)
    return r > 32


def run_ps(script, timeout=90, env=None):
    """بيشغل PowerShell وبيرجع JSON. env: متغيرات إضافية لتمرير المسارات بأمان."""
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ErrorActionPreference='SilentlyContinue';" + script
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", full],
                       capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW,
                       env={**os.environ, **env} if env else None)
    out = r.stdout.decode("utf-8", "replace").strip()
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def run_cmd(args, timeout=600):
    r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
    txt = r.stdout.decode("utf-8", "replace") or r.stdout.decode("mbcs", "replace")
    return r.returncode, txt


def as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def folder_size(path, older_than=0, limit_time=20):
    """حجم وعدد الملفات بمجلد. older_than: بنحسب بس الملفات الأقدم من هالعدد من الثواني."""
    total = count = 0
    cutoff = time.time() - older_than
    t0 = time.time()
    stack = [path]
    while stack:
        if time.time() - t0 > limit_time:
            break
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    else:
                        st = e.stat(follow_symlinks=False)
                        if st.st_mtime <= cutoff:
                            total += st.st_size
                            count += 1
                except OSError:
                    continue
    return total, count


def delete_inside(path, older_than=0, on_file=None):
    """بيحذف الملفات جوا مجلد (مش المجلد نفسه). الملفات المستخدمة هلأ بنتخطاها.
    on_file(size, ok) بتنستدعى بعد كل ملف عشان نعرض التقدم."""
    freed = n = failed = 0
    cutoff = time.time() - older_than
    dirs = []
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                        dirs.append(e.path)
                        continue
                    st = e.stat(follow_symlinks=False)
                    if st.st_mtime > cutoff:
                        continue
                    try:
                        os.remove(e.path)
                    except PermissionError:
                        os.chmod(e.path, 0o666)
                        os.remove(e.path)
                    freed += st.st_size
                    n += 1
                    if on_file:
                        on_file(st.st_size, True)
                except OSError:
                    failed += 1
                    if on_file:
                        on_file(0, False)
    for d in sorted(dirs, key=len, reverse=True):
        try:
            os.rmdir(d)
        except OSError:
            pass
    return freed, n, failed


# ==================================================================== الملفات المؤقتة
def _browser_caches():
    out = []
    chromium = {"Google Chrome": r"Google\Chrome\User Data", "Microsoft Edge": r"Microsoft\Edge\User Data",
                "Brave": r"BraveSoftware\Brave-Browser\User Data", "Opera": None}
    for name, rel in chromium.items():
        if not rel:
            continue
        base = os.path.join(LOCAL, rel)
        for prof in glob.glob(os.path.join(base, "*")):
            for sub in ("Cache", "Code Cache", "GPUCache", os.path.join("Service Worker", "CacheStorage")):
                p = os.path.join(prof, sub)
                if os.path.isdir(p):
                    out.append(p)
    for p in glob.glob(os.path.join(LOCAL, r"Mozilla\Firefox\Profiles\*\cache2")):
        out.append(p)
    for p in (os.path.join(ROAMING, r"Opera Software\Opera Stable\Cache"),
              os.path.join(LOCAL, r"Opera Software\Opera Stable\Cache")):
        if os.path.isdir(p):
            out.append(p)
    return out


def _recycle_info():
    class Q(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]
    q = Q()
    q.cbSize = ctypes.sizeof(Q)
    try:
        ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(q))
        return q.i64Size, q.i64NumItems
    except Exception:
        return 0, 0


HOUR = 3600
# كل فئة: مفتاح، اسم، شرح، أيقونة، دالة بترجع المجلدات، عمر الملفات الأدنى، محددة من الأساس؟، بدها مدير؟
TEMP_CATS = [
    ("user_temp", "ملفات البرامج المؤقتة", "ملفات تتركها البرامج في مجلد Temp", "temp",
     lambda: [os.environ.get("TEMP", "")], 2 * HOUR, True, False),
    ("browser", "ذاكرة التخزين المؤقت للمتصفحات", "Chrome وEdge وFirefox وBrave. لا يشمل كلمات المرور أو جلسات تسجيل الدخول", "globe",
     _browser_caches, 0, True, False),
    ("thumbs", "الصور المصغرة", "يعيد ويندوز إنشاءها تلقائياً عند فتح المجلدات", "photo",
     lambda: [os.path.join(LOCAL, r"Microsoft\Windows\Explorer")], 0, True, False),
    ("crash", "تقارير الأعطال", "ملفات تُنشأ عند توقف برنامج عن الاستجابة أو إغلاقه بشكل مفاجئ", "bug",
     lambda: [os.path.join(LOCAL, "CrashDumps"), os.path.join(LOCAL, r"Microsoft\Windows\WER"),
              os.path.join(PROGDATA, r"Microsoft\Windows\WER\ReportArchive"),
              os.path.join(PROGDATA, r"Microsoft\Windows\WER\ReportQueue")], 0, True, False),
    ("win_temp", "ملفات ويندوز المؤقتة", "مجلد Temp الخاص بالنظام", "windows",
     lambda: [os.path.join(WINDIR, "Temp")], 2 * HOUR, True, True),
    ("updates", "ملفات تحديثات ويندوز المتبقية", "ملفات تحديثات تم تنزيلها وتثبيتها مسبقاً", "update",
     lambda: [os.path.join(WINDIR, r"SoftwareDistribution\Download"),
              os.path.join(WINDIR, r"ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache")],
     0, True, True),
    ("recycle", "سلة المحذوفات", "إفراغها نهائي ولا يمكن التراجع عنه، لذا لا تُحدد تلقائياً", "trash",
     None, 0, False, False),
]


def _only_thumbs(path):
    return [p for p in glob.glob(os.path.join(path, "thumbcache_*.db")) + glob.glob(os.path.join(path, "iconcache_*.db"))]


class TempJob(Job):
    def __init__(self):
        super().__init__()
        self.result = None
        self.cleaning = None  # تقدم التنظيف الحالي

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0, "current": ""}
        self.launch(self._scan)
        return True

    def _scan(self):
        cats = []
        admin = is_admin()
        for key, name, desc, ic, dirs_fn, age, default, need_admin in TEMP_CATS:
            self.check()
            self.set(current=name)
            if key == "recycle":
                size, count = _recycle_info()
            elif key == "thumbs":
                size = count = 0
                for d in dirs_fn():
                    for f in _only_thumbs(d):
                        try:
                            size += os.path.getsize(f)
                            count += 1
                        except OSError:
                            pass
            else:
                size = count = 0
                for d in dirs_fn():
                    if d and os.path.isdir(d):
                        s, c = folder_size(d, age)
                        size += s
                        count += c
            cats.append({"key": key, "name": name, "desc": desc, "icon": ic, "size": size, "count": count,
                         "default": default, "admin": need_admin, "locked": need_admin and not admin})
        with self.lock:
            self.result = {"cats": cats, "admin": admin, "ts": time.time()}
        self.set(phase="done", finished=time.time())

    def clean(self, keys, store):
        admin = is_admin()
        total = 0
        report = []
        todo = [c for c in TEMP_CATS if c[0] in keys and not (c[7] and not admin)]
        sizes = {c["key"]: c for c in (self.result or {}).get("cats", [])}
        cp = self.cleaning = {"target": sum(sizes.get(c[0], {}).get("size", 0) for c in todo),
                              "target_files": sum(sizes.get(c[0], {}).get("count", 0) for c in todo),
                              "freed": 0, "files": 0, "skipped": 0, "step": 0, "steps": len(todo),
                              "current": "", "started": time.time()}

        def tick(size, ok):
            if ok:
                cp["freed"] += size
                cp["files"] += 1
            else:
                cp["skipped"] += 1

        try:
            for i, (key, name, desc, ic, dirs_fn, age, default, need_admin) in enumerate(todo):
                cp["step"], cp["current"] = i + 1, name
                freed = n = failed = 0
                if key == "recycle":
                    size, count = _recycle_info()
                    # 0x7 = بدون تأكيد، بدون شريط تقدم، بدون صوت
                    if ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7) in (0, -2147418113):
                        freed, n = size, count
                        cp["freed"] += size
                        cp["files"] += count
                elif key == "thumbs":
                    for d in dirs_fn():
                        for f in _only_thumbs(d):
                            try:
                                s = os.path.getsize(f)
                                os.remove(f)
                                freed += s
                                n += 1
                                tick(s, True)
                            except OSError:
                                failed += 1
                                tick(0, False)
                else:
                    for d in dirs_fn():
                        if d and os.path.isdir(d):
                            a, b, c = delete_inside(d, age, tick)
                            freed += a
                            n += b
                            failed += c
                total += freed
                report.append({"key": key, "name": name, "freed": freed, "files": n, "skipped": failed})
                if freed:
                    store.add_history(name, freed, "clean", None, "temp")
        finally:
            self.cleaning = None
        self.start()  # نعيد الحساب
        return {"freed": total, "report": report}


# ==================================================================== ملفات النظام الكبيرة
def _root_file_size(name):
    try:
        with os.scandir(SYSDRIVE) as it:
            for e in it:
                if e.name.lower() == name:
                    return e.stat(follow_symlinks=False).st_size
    except OSError:
        pass
    return 0


def _shadow_storage():
    code, txt = run_cmd(["vssadmin", "list", "shadowstorage"], 30)
    used = 0
    for m in re.finditer(r"Used Shadow Copy Storage space:\s*([\d.,]+)\s*(\w+)", txt):
        n = float(m.group(1).replace(",", ""))
        unit = m.group(2).upper()
        used += n * {"B": 1, "BYTES": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4}.get(unit, 1)
    code, txt = run_cmd(["vssadmin", "list", "shadows", f"/for={SYSDRIVE.rstrip(chr(92))}"], 30)
    count = len(re.findall(r"Shadow Copy ID", txt))
    return int(used), count


class SysFilesJob(Job):
    def __init__(self):
        super().__init__()
        self.result = None
        self.busy = None

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._scan)
        return True

    def _scan(self):
        admin = is_admin()
        items = []
        hib = _root_file_size("hiberfil.sys")
        items.append({"key": "hiber", "name": "ملف السبات", "icon": "moon", "size": hib, "known": True,
                      "desc": "يحفظ فيه ويندوز محتوى الذاكرة عند الدخول في وضع السبات. إذا لم تكن تستخدم هذا الوضع، يمكنك تعطيله واستعادة مساحته بالكامل",
                      "action": "تعطيل السبات", "available": hib > 0, "admin": True})
        page = _root_file_size("pagefile.sys")
        items.append({"key": "pagefile", "name": "ملف الذاكرة الافتراضية", "icon": "chip", "size": page, "known": True,
                      "desc": "يستخدمه ويندوز عند امتلاء الذاكرة. لا يُنصح بتعديله، ويُعرض للاطلاع على توزيع المساحة فقط",
                      "action": None, "available": False, "admin": False})
        old = os.path.join(SYSDRIVE, "Windows.old")
        old_size = folder_size(old, limit_time=25)[0] if os.path.isdir(old) else 0
        items.append({"key": "winold", "name": "إصدار ويندوز السابق (Windows.old)", "icon": "windows", "size": old_size,
                      "known": True, "desc": "يُنشأ بعد ترقية ويندوز لإتاحة الرجوع إلى الإصدار السابق. إذا كان النظام يعمل بشكل سليم، فلا حاجة إليه",
                      "action": "حذف", "available": os.path.isdir(old), "admin": True})
        if admin:
            used, cnt = _shadow_storage()
            known = True
        else:
            used, cnt, known = 0, 0, False
        items.append({"key": "restore", "name": "نقاط الاستعادة", "icon": "history", "size": used, "known": known,
                      "count": cnt,
                      "desc": "نسخ يُنشئها ويندوز لإرجاع النظام إلى حالة سابقة. سيتم حذف القديمة منها والاحتفاظ بأحدثها",
                      "action": "حذف القديمة", "available": cnt > 1, "admin": True})
        items.append({"key": "winsxs", "name": "مخزن مكونات ويندوز (WinSxS)", "icon": "box", "size": 0, "known": False,
                      "desc": "يحتوي على إصدارات قديمة من مكونات النظام بعد التحديثات. يتم التنظيف بأداة ويندوز الرسمية (DISM) وقد يستغرق بضع دقائق",
                      "action": "تنظيف", "available": True, "admin": True})
        with self.lock:
            self.result = {"items": items, "admin": admin, "ts": time.time()}
        self.set(phase="done", finished=time.time())

    def act(self, key, store):
        if not is_admin():
            raise PermissionError("تتطلب هذه العملية تشغيل بصمة بصلاحيات المسؤول")
        if self.busy:
            raise RuntimeError("توجد عملية قيد التنفيذ، يُرجى الانتظار حتى تكتمل")
        before = shutil.disk_usage(SYSDRIVE).free
        self.busy = key
        try:
            if key == "hiber":
                code, txt = run_cmd(["powercfg", "/hibernate", "off"], 60)
            elif key == "winold":
                old = os.path.join(SYSDRIVE, "Windows.old")
                run_cmd(["takeown", "/F", old, "/R", "/A", "/D", "Y"], 1800)
                run_cmd(["icacls", old, "/grant", "*S-1-5-32-544:F", "/T", "/C", "/Q"], 1800)
                run_cmd(["cmd", "/c", "rd", "/s", "/q", old], 1800)
            elif key == "restore":
                _, cnt = _shadow_storage()
                for _ in range(max(0, cnt - 1)):
                    run_cmd(["vssadmin", "delete", "shadows", f"/for={SYSDRIVE.rstrip(chr(92))}", "/oldest", "/quiet"], 300)
            elif key == "winsxs":
                run_cmd(["dism", "/Online", "/Cleanup-Image", "/StartComponentCleanup"], 3600)
            else:
                raise ValueError("عملية غير معروفة")
        finally:
            self.busy = None
        freed = max(0, shutil.disk_usage(SYSDRIVE).free - before)
        names = {i["key"]: i["name"] for i in (self.result or {}).get("items", [])}
        if freed:
            store.add_history(names.get(key, key), freed, "clean", None, "system")
        self.start()
        return {"freed": freed}


# ==================================================================== صحة الجهاز
HEALTH_PS = r"""
$o = @{}
$o.disks = @(Get-PhysicalDisk | ForEach-Object {
  $r = $_ | Get-StorageReliabilityCounter
  $letters = @()
  try { $letters = @(Get-Disk -Number $_.DeviceId | Get-Partition | Where-Object DriveLetter | ForEach-Object { "$($_.DriveLetter):" }) } catch {}
  [pscustomobject]@{ name=$_.FriendlyName; media=[string]$_.MediaType; bus=[string]$_.BusType; health=[string]$_.HealthStatus;
    op=[string]($_.OperationalStatus -join ','); size=[int64]$_.Size; letters=$letters;
    temp=$r.Temperature; wear=$r.Wear; hours=$r.PowerOnHours; rerr=$r.ReadErrorsUncorrected; werr=$r.WriteErrorsUncorrected }
})
$o.gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object {
  $mem = 0
  try { $q = Get-ItemProperty ("HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\" + ('{0:D4}' -f [int]($_.PNPDeviceID -replace '.*\\',''))) -ErrorAction Stop } catch {}
  [pscustomobject]@{ name=$_.Name; driver=$_.DriverVersion; date=$(if($_.DriverDate){$_.DriverDate.ToString('yyyy-MM-dd')}else{''});
    ram=[int64]$_.AdapterRAM; status=$_.Status; err=$_.ConfigManagerErrorCode; w=$_.CurrentHorizontalResolution; h=$_.CurrentVerticalResolution; hz=$_.CurrentRefreshRate }
})
$o.drivers = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceClass -in @('DISPLAY','NET','MEDIA','BLUETOOTH','CAMERA','IMAGE','SCSIADAPTER','HDC','SYSTEM') -and $_.DriverProviderName -and $_.DriverProviderName -notmatch '^Microsoft' -and $_.DeviceName } | ForEach-Object {
  [pscustomobject]@{ name=$_.DeviceName; cls=[string]$_.DeviceClass; ver=$_.DriverVersion; date=$(if($_.DriverDate){([datetime]$_.DriverDate).ToString('yyyy-MM-dd')}else{''}); maker=$_.DriverProviderName; mfr=$_.Manufacturer }
})
$o.problems = @(Get-CimInstance Win32_PnPEntity -Filter "ConfigManagerErrorCode<>0" | ForEach-Object {
  [pscustomobject]@{ name=$_.Name; cls=$_.PNPClass; code=$_.ConfigManagerErrorCode; id=$_.DeviceID; hw=@($_.HardwareID)[0] }
})
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$o.cpu = @{ name=$cpu.Name.Trim(); cores=$cpu.NumberOfCores; threads=$cpu.NumberOfLogicalProcessors; mhz=$cpu.MaxClockSpeed }
$o.ram = @(Get-CimInstance Win32_PhysicalMemory | ForEach-Object { @{ size=[int64]$_.Capacity; speed=$_.Speed; type=$_.SMBIOSMemoryType; maker=$_.Manufacturer } })
$b = Get-CimInstance Win32_BaseBoard; $bios = Get-CimInstance Win32_BIOS; $cs = Get-CimInstance Win32_ComputerSystem
$o.board = @{ maker=$b.Manufacturer; product=$b.Product; bios=$bios.SMBIOSBIOSVersion; biosdate=$(if($bios.ReleaseDate){$bios.ReleaseDate.ToString('yyyy-MM-dd')}else{''}); model=$cs.Model; pcmaker=$cs.Manufacturer }
$os = Get-CimInstance Win32_OperatingSystem
$o.os = @{ name=$os.Caption; build=$os.BuildNumber; arch=$os.OSArchitecture; installed=$os.InstallDate.ToString('yyyy-MM-dd') }
$o.net = @(Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | ForEach-Object { @{ name=$_.InterfaceDescription; speed=$_.LinkSpeed; kind=$_.MediaType } })
$o.battery = @(Get-CimInstance Win32_Battery | ForEach-Object { @{ charge=$_.EstimatedChargeRemaining; status=$_.BatteryStatus } })
$o | ConvertTo-Json -Depth 5 -Compress
"""

DRIVER_UPD_PS = r"""
$s = New-Object -ComObject Microsoft.Update.Session
$q = $s.CreateUpdateSearcher()
$q.Online = $true
$r = $q.Search("IsInstalled=0 and Type='Driver'")
@($r.Updates | ForEach-Object { [pscustomobject]@{ title=$_.Title; model=$_.DriverModel; maker=$_.DriverManufacturer;
  cls=$_.DriverClass; ver=$_.DriverVerDate.ToString('yyyy-MM-dd'); size=[int64]$_.MaxDownloadSize } }) | ConvertTo-Json -Depth 3 -Compress
"""

DRIVER_INSTALL_PS = r"""
$s = New-Object -ComObject Microsoft.Update.Session
$q = $s.CreateUpdateSearcher()
$r = $q.Search("IsInstalled=0 and Type='Driver'")
$want = $env:BASMA_TITLES -split "`n"
$c = New-Object -ComObject Microsoft.Update.UpdateColl
foreach ($u in $r.Updates) { if ($want -contains $u.Title) { [void]$c.Add($u) } }
if ($c.Count -eq 0) { '{"ok":0}'; exit }
$d = $s.CreateUpdateDownloader(); $d.Updates = $c; [void]$d.Download()
$i = $s.CreateUpdateInstaller(); $i.Updates = $c; $res = $i.Install()
@{ ok=$c.Count; code=$res.ResultCode; reboot=$res.RebootRequired } | ConvertTo-Json -Compress
"""

CM_ERRORS = {1: "غير مُعدّ بشكل صحيح", 3: "برنامج التشغيل تالف أو ناقص", 10: "تعذّر تشغيل الجهاز", 12: "الموارد غير كافية",
             14: "يتطلب إعادة التشغيل", 18: "يلزم إعادة تثبيت برنامج التشغيل", 22: "الجهاز معطّل", 24: "الجهاز غير موجود أو يفتقد برنامج التشغيل",
             28: "برنامج التشغيل غير مثبت", 31: "برنامج التشغيل لا يعمل بشكل صحيح", 39: "برنامج التشغيل تالف", 43: "أوقف ويندوز الجهاز بعد إبلاغه عن مشكلة",
             45: "الجهاز غير متصل حالياً", 52: "برنامج التشغيل غير موقّع رقمياً"}
MEM_TYPES = {20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 30: "LPDDR4", 34: "DDR5", 35: "LPDDR5"}


# ---- مصادر التحديث الرسمية من الشركات المصنّعة
DRIVER_OLD_YEARS = 2
CLS_AR = {"DISPLAY": "الرسومات", "NET": "الشبكة", "MEDIA": "الصوت", "BLUETOOTH": "بلوتوث", "CAMERA": "الكاميرا",
          "IMAGE": "الكاميرا", "SCSIADAPTER": "التخزين", "HDC": "التخزين", "SYSTEM": "النظام"}
PF = os.environ.get("ProgramFiles") or r"C:\Program Files"
PF86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
# المعرّف: (الاسم، الوصف، مسارات الأداة المحتملة، الرابط الرسمي)
VENDORS = {
    "nvidia": ("NVIDIA", "تطبيق NVIDIA لتحديث برنامج تشغيل بطاقة الرسومات",
               [os.path.join(PF, r"NVIDIA Corporation\NVIDIA App\CEF\NVIDIA App.exe"),
                os.path.join(PF, r"NVIDIA Corporation\NVIDIA GeForce Experience\NVIDIA GeForce Experience.exe")],
               "https://www.nvidia.com/ar-me/software/nvidia-app/"),
    "amd": ("AMD", "برنامج AMD Software لتحديث برامج تشغيل AMD",
            [os.path.join(PF, r"AMD\CNext\CNext\RadeonSoftware.exe")],
            "https://www.amd.com/en/support/download/drivers.html"),
    "intel": ("Intel", "مساعد Intel لبرامج التشغيل والدعم (Intel DSA)",
              [os.path.join(PF86, r"Intel\Driver and Support Assistant\DSATray.exe"),
               os.path.join(PF, r"Intel\Driver and Support Assistant\DSATray.exe")],
              "https://www.intel.com/content/www/us/en/support/detect.html"),
    "realtek": ("Realtek", "برامج تشغيل الصوت والشبكة من Realtek", [], "https://www.realtek.com/Download/Index"),
    "acer": ("Acer", "صفحة دعم Acer الرسمية لبرامج تشغيل جهازك", [os.path.join(PF, r"Acer\Care Center\ACCStd.exe")],
             "https://www.acer.com/support"),
    "dell": ("Dell", "Dell SupportAssist لتحديث برامج تشغيل الجهاز",
             [os.path.join(PF, r"Dell\SupportAssistAgent\bin\SupportAssistLauncher.exe"), os.path.join(PF86, r"Dell\CommandUpdate\DellCommandUpdate.exe")],
             "https://www.dell.com/support/home"),
    "hp": ("HP", "HP Support Assistant لتحديث برامج تشغيل الجهاز",
           [os.path.join(PF86, r"Hewlett-Packard\HP Support Framework\HPSF.exe")], "https://support.hp.com/drivers"),
    "lenovo": ("Lenovo", "Lenovo Vantage أو صفحة دعم Lenovo", [], "https://pcsupport.lenovo.com"),
    "asus": ("ASUS", "MyASUS أو مركز تنزيلات ASUS", [], "https://www.asus.com/support/download-center/"),
    "msi": ("MSI", "MSI Center أو صفحة دعم MSI", [], "https://www.msi.com/support/download"),
    "gigabyte": ("GIGABYTE", "صفحة دعم GIGABYTE", [], "https://www.gigabyte.com/Support"),
    "samsung": ("Samsung", "صفحة دعم Samsung", [], "https://www.samsung.com/support/"),
    "microsoft": ("Microsoft Surface", "صفحة برامج تشغيل Surface", [], "https://support.microsoft.com/surface"),
}
MAKER_KEYS = [("nvidia", "nvidia"), ("killer", "intel"), ("rivet", "intel"), ("advanced micro", "amd"), ("amd", "amd"), ("intel", "intel"), ("realtek", "realtek"),
              ("acer", "acer"), ("dell", "dell"), ("hewlett", "hp"), ("hp", "hp"), ("lenovo", "lenovo"), ("asus", "asus"),
              ("micro-star", "msi"), ("msi", "msi"), ("gigabyte", "gigabyte"), ("samsung", "samsung"), ("microsoft", "microsoft")]


def vendor_of(text):
    t = (text or "").lower()
    for k, v in MAKER_KEYS:
        if k in t:
            return v
    return None


def _age_years(date):
    try:
        tm = time.strptime(date, "%Y-%m-%d")
        if tm.tm_year < 2000:  # تاريخ افتراضي من ويندوز، مش حقيقي
            return None
        return (time.time() - time.mktime(tm)) / (365.25 * 86400)
    except (ValueError, TypeError, OverflowError):
        return None


def _driver_list(raw):
    seen, out = set(), []
    for d in raw:
        key = (d.get("name"), d.get("ver"))
        if key in seen:
            continue
        seen.add(key)
        age = _age_years(d.get("date"))
        out.append({"name": d.get("name"), "cls": CLS_AR.get(d.get("cls"), d.get("cls")), "ver": d.get("ver"),
                    "date": d.get("date"), "maker": d.get("maker"), "vendor": vendor_of(d.get("maker")) or vendor_of(d.get("mfr")),
                    "age": round(age, 1) if age is not None else None, "old": bool(age and age > DRIVER_OLD_YEARS)})
    order = {"الرسومات": 0, "الشبكة": 1, "الصوت": 2, "بلوتوث": 3, "الكاميرا": 4, "التخزين": 5, "النظام": 6}
    out.sort(key=lambda d: (order.get(d["cls"], 9), -(d["age"] or 0)))
    return out[:40]


def vendor_sources(gpus, board, drivers):
    """الشركات المصنّعة لقطع الجهاز، مع أداة التحديث الرسمية إذا كانت مثبتة."""
    found = {}

    def add(key, why):
        if key and key in VENDORS:
            found.setdefault(key, set()).add(why)
    pc = vendor_of(board.get("pcmaker")) or vendor_of(board.get("maker"))
    add(pc, "الشركة المصنّعة للجهاز")
    for g in gpus:
        add(vendor_of(g["name"]), "بطاقة الرسومات")
    for d in drivers:
        if d["vendor"] and d["vendor"] != "microsoft":
            add(d["vendor"], d["cls"])
    out = []
    for key, why in found.items():
        name, desc, paths, url = VENDORS[key]
        tool = next((p for p in paths if os.path.isfile(p)), None)
        out.append({"id": key, "name": name, "desc": desc, "why": sorted(why), "tool": bool(tool), "url": url,
                    "pc": key == pc})
    out.sort(key=lambda v: (not v["pc"], v["name"]))
    return out


def open_vendor(vid):
    if vid not in VENDORS:
        raise ValueError("مصدر غير معروف")
    name, desc, paths, url = VENDORS[vid]
    tool = next((p for p in paths if os.path.isfile(p)), None)
    os.startfile(tool or url)  # noqa
    return {"tool": bool(tool)}


class HealthJob(Job):
    def __init__(self):
        super().__init__()
        self.result = None
        self.updates = None   # None = لسا ما انفحصت
        self.upd_state = "idle"
        self.upd_error = None
        self.install_state = None

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._scan)
        return True

    def _scan(self):
        raw = run_ps(HEALTH_PS, 120) or {}
        disks = []
        for d in as_list(raw.get("disks")):
            media = {"3": "HDD", "4": "SSD", "HDD": "HDD", "SSD": "SSD"}.get(str(d.get("media")), "")
            bus = str(d.get("bus") or "")
            if bus in ("17", "NVMe"):
                bus = "NVMe"
            issues = []
            health = str(d.get("health") or "")
            state = "good"
            if health not in ("0", "Healthy", ""):
                state = "bad" if health in ("2", "Unhealthy") else "warn"
                issues.append("يُبلغ ويندوز بأن القرص غير سليم")
            if (d.get("rerr") or 0) > 0 or (d.get("werr") or 0) > 0:
                state = "warn" if state == "good" else state
                issues.append(f"أخطاء قراءة/كتابة غير مصححة: {(d.get('rerr') or 0) + (d.get('werr') or 0)}")
            if d.get("wear") is not None and d["wear"] >= 80:
                state = "warn" if state == "good" else state
                issues.append(f"تم استهلاك {d['wear']}% من عمره الافتراضي")
            if d.get("temp") and d["temp"] >= 60:
                issues.append(f"درجة حرارة مرتفعة ({d['temp']}°)")
            disks.append({"name": (d.get("name") or "").strip(), "media": media, "bus": bus, "size": d.get("size") or 0,
                          "letters": as_list(d.get("letters")), "temp": d.get("temp"), "wear": d.get("wear"),
                          "hours": d.get("hours"), "errors": (d.get("rerr") or 0) + (d.get("werr") or 0),
                          "state": state, "issues": issues})
        gpus = []
        for g in as_list(raw.get("gpus")):
            name = g.get("name") or ""
            if "basic display" in name.lower() or "microsoft basic" in name.lower():
                state = "bad"
            elif g.get("err"):
                state = "warn"
            else:
                state = "good"
            gpus.append({"name": name, "driver": g.get("driver"), "date": g.get("date"), "ram": g.get("ram") or 0,
                         "state": state, "w": g.get("w"), "h": g.get("h"), "hz": g.get("hz")})
        problems = []
        for p in as_list(raw.get("problems")):
            code = p.get("code") or 0
            if code in (22, 45):  # موقوف بقصد أو مش موصول، مش مشكلة
                continue
            problems.append({"name": p.get("name") or "جهاز غير معروف", "cls": p.get("cls") or "",
                             "code": code, "why": CM_ERRORS.get(code, f"رمز الخطأ {code}"),
                             "missing": code in (1, 18, 28), "hw": p.get("hw") or "", "id": p.get("id") or ""})
        try:
            from . import devfix
            devfix.analyze(problems)
        except Exception:  # noqa: BLE001
            pass
        ram = as_list(raw.get("ram"))
        ram_total = sum(r.get("size") or 0 for r in ram)
        mt = next((MEM_TYPES.get(r.get("type")) for r in ram if MEM_TYPES.get(r.get("type"))), "")
        spd = max([r.get("speed") or 0 for r in ram] or [0])
        if psutil and not ram_total:
            ram_total = psutil.virtual_memory().total
        board = raw.get("board") or {}
        drivers = _driver_list(as_list(raw.get("drivers")))
        res = {
            "disks": disks, "gpus": gpus, "problems": problems, "drivers": drivers,
            "vendors": vendor_sources(gpus, board, drivers),
            "cpu": raw.get("cpu") or {}, "ram": {"total": ram_total, "type": mt, "speed": spd, "sticks": len(ram)},
            "board": raw.get("board") or {}, "os": raw.get("os") or {}, "net": as_list(raw.get("net")),
            "battery": as_list(raw.get("battery")), "admin": is_admin(), "ts": time.time(),
            "old_years": DRIVER_OLD_YEARS,
        }
        if psutil:
            try:
                b = psutil.sensors_battery()
                if b:
                    res["battery_now"] = {"percent": b.percent, "plugged": b.power_plugged}
            except Exception:
                pass
        with self.lock:
            self.result = res
        self.set(phase="done", finished=time.time())

    # ---- تحديثات التعريفات من ويندوز أبديت
    def check_updates(self):
        if self.upd_state == "checking":
            return
        self.upd_state = "checking"
        self.upd_error = None

        def work():
            try:
                data = run_ps(DRIVER_UPD_PS, 300)
                self.updates = as_list(data)
                self.upd_state = "done"
            except Exception as e:
                self.upd_error = str(e)
                self.upd_state = "error"
        threading.Thread(target=work, daemon=True).start()

    def install_updates(self, titles):
        if not is_admin():
            raise PermissionError("يتطلب تثبيت برامج التشغيل تشغيل بصمة بصلاحيات المسؤول")
        if self.install_state == "installing":
            raise RuntimeError("توجد عملية تثبيت قيد التنفيذ")
        self.install_state = "installing"

        def work():
            env = dict(os.environ, BASMA_TITLES="\n".join(titles))
            try:
                full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + DRIVER_INSTALL_PS
                r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", full],
                                   capture_output=True, timeout=3600, env=env, creationflags=CREATE_NO_WINDOW)
                out = json.loads(r.stdout.decode("utf-8", "replace").strip() or "{}")
                self.install_state = "reboot" if out.get("reboot") else "done"
            except Exception:
                self.install_state = "error"
            self.updates = None
            self.upd_state = "idle"
            self.check_updates()
            self.start()
        threading.Thread(target=work, daemon=True).start()

    def updates_status(self):
        return {"state": self.upd_state, "items": self.updates, "error": self.upd_error, "install": self.install_state}


# ==================================================================== لوحة حالة جهازك
def live():
    """أرقام بتتغير كل ثانية: المعالج والرام والأقراص."""
    out = {"cpu": None, "ram": None, "disks": [], "uptime": None}
    if psutil:
        out["cpu"] = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        out["ram"] = {"total": vm.total, "used": vm.total - vm.available, "percent": vm.percent}
        out["uptime"] = time.time() - psutil.boot_time()
    for L in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        p = f"{L}:\\"
        if os.path.isdir(p):
            try:
                u = shutil.disk_usage(p)
                out["disks"].append({"path": p, "total": u.total, "used": u.used, "free": u.free})
            except OSError:
                pass
    return out


def score(live_data, temp, health, dups_wasted, sysfiles):
    """علامة من 100 مع قائمة بأهم الأشياء اللي بدها انتباه."""
    pts = 100
    items = []

    def add(minus, sev, title, detail, go, size=None):
        nonlocal pts
        pts -= minus
        items.append({"sev": sev, "title": title, "detail": detail, "go": go, "size": size, "minus": minus})

    sysd = next((d for d in live_data["disks"] if d["path"].upper() == SYSDRIVE.upper()), None)
    if sysd and sysd["total"]:
        free = sysd["free"] / sysd["total"]
        if free < 0.08:
            add(20, "bad", "قرص النظام شبه ممتلئ", f"المساحة المتاحة {free * 100:.0f}% فقط، مما يؤثر على أداء النظام", "space")
        elif free < 0.15:
            add(10, "warn", "مساحة قرص النظام تتناقص", f"المساحة المتاحة {free * 100:.0f}%", "space")
    if health:
        for d in health["disks"]:
            if d["state"] != "good":
                add(20 if d["state"] == "bad" else 12, d["state"], f"القرص {d['name']} يتطلب الانتباه",
                    "، ".join(d["issues"]) or "تظهر عليه مؤشرات تدهور", "health")
        miss = [p for p in health["problems"]]
        if miss:
            add(min(15, 6 * len(miss)), "warn", f"{len(miss)} جهاز به مشكلة في برنامج التشغيل",
                miss[0]["name"] + " — " + miss[0]["why"], "health")
        old = [d for d in health.get("drivers", []) if d["old"]]
        if old:
            add(min(6, 2 * len(old)), "info", f"{len(old)} برامج تشغيل قديمة",
                f"أقدمها {old[0]['name']} من {old[0]['date']}", "health")
        for g in health["gpus"]:
            if g["state"] == "bad":
                add(10, "bad", "بطاقة الرسومات تعمل بدون برنامج تشغيل", g["name"], "health")
    if temp:
        junk = sum(c["size"] for c in temp["cats"] if c["default"] and not c["locked"])
        if junk > 5 * 1024 ** 3:
            add(12, "warn", "حجم كبير من الملفات المؤقتة", "يمكن تنظيفها بأمان", "temp", junk)
        elif junk > 1024 ** 3:
            add(6, "warn", "ملفات مؤقتة", "يمكن تنظيفها بأمان", "temp", junk)
        elif junk > 200 * 1024 ** 2:
            add(2, "info", "ملفات مؤقتة", "يمكن تنظيفها بأمان", "temp", junk)
    if dups_wasted > 1024 ** 3:
        add(8, "warn", "ملفات مكررة", "نسخ مكررة من الملفات نفسها", "home", dups_wasted)
    elif dups_wasted > 100 * 1024 ** 2:
        add(3, "info", "ملفات مكررة", "نسخ مكررة من الملفات نفسها", "home", dups_wasted)
    if sysfiles:
        for it in sysfiles["items"]:
            if it["key"] == "winold" and it["available"]:
                add(4, "info", "يوجد إصدار ويندوز سابق", "يشغل مجلد Windows.old مساحة كبيرة", "sysfiles", it["size"])
    if live_data.get("ram") and live_data["ram"]["percent"] > 90:
        add(4, "info", "الذاكرة شبه ممتلئة حالياً", "يُنصح بإغلاق البرامج غير المستخدمة", "health")
    items.sort(key=lambda x: -x["minus"])
    return max(0, min(100, pts)), items
