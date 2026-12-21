# -*- coding: utf-8 -*-
"""الخصوصية: مسح آثار النشاط، وإعدادات الخصوصية في ويندوز.

الإعدادات كلها قابلة للتراجع: إيقاف الحماية بيرجّع قيمة ويندوز الافتراضية.
"""
import glob
import os
import subprocess
import time

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

from .engine import Job
from .system import CREATE_NO_WINDOW, LOCAL, ROAMING, is_admin, run_ps

EXPLORER = r"Software\Microsoft\Windows\CurrentVersion\Explorer"
RECENT = os.path.join(ROAMING, r"Microsoft\Windows\Recent")

# (المعرف، الاسم، مجلد User Data، اسم العملية)
CHROMIUM = [
    ("chrome", "Google Chrome", os.path.join(LOCAL, r"Google\Chrome\User Data"), "chrome.exe"),
    ("edge", "Microsoft Edge", os.path.join(LOCAL, r"Microsoft\Edge\User Data"), "msedge.exe"),
    ("brave", "Brave", os.path.join(LOCAL, r"BraveSoftware\Brave-Browser\User Data"), "brave.exe"),
    ("opera", "Opera", os.path.join(ROAMING, r"Opera Software\Opera Stable"), "opera.exe"),
]
FIREFOX = os.path.join(ROAMING, r"Mozilla\Firefox\Profiles")
HISTORY_FILES = ["History", "History-journal", "Visited Links", "Top Sites", "Top Sites-journal", "Shortcuts", "Shortcuts-journal"]
COOKIE_FILES = [r"Network\Cookies", r"Network\Cookies-journal", "Cookies", "Cookies-journal"]


def _running():
    names = set()
    if psutil:
        for p in psutil.process_iter(["name"]):
            try:
                names.add((p.info["name"] or "").lower())
            except Exception:
                pass
    return names


def _profiles(udata):
    if not os.path.isdir(udata):
        return []
    if os.path.isfile(os.path.join(udata, "History")):  # Opera: المجلد نفسه هو الملف الشخصي
        return [udata]
    return [p for p in glob.glob(os.path.join(udata, "*")) if os.path.isfile(os.path.join(p, "History"))]


def _files_size(files):
    size = 0
    for f in files:
        try:
            size += os.path.getsize(f)
        except OSError:
            pass
    return size


def _recent_files():
    out = glob.glob(os.path.join(RECENT, "*.lnk"))
    for sub in ("AutomaticDestinations", "CustomDestinations"):
        out += glob.glob(os.path.join(RECENT, sub, "*"))
    return out


def _reg_values(path):
    """قيم مفتاح بالسجل (HKCU)."""
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumValue(k, i)[0])
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


MRU_KEYS = [EXPLORER + r"\RunMRU", EXPLORER + r"\TypedPaths", EXPLORER + r"\WordWheelQuery"]


def traces_list():
    running = _running()
    items = []
    rf = _recent_files()
    items.append({"key": "recent", "name": "الملفات المفتوحة مؤخراً", "desc": "قائمة «الأخيرة» في المستكشف وقوائم الانتقال في شريط المهام",
                  "icon": "history", "count": len(rf), "size": _files_size(rf), "default": True})
    n = sum(len(_reg_values(k)) for k in MRU_KEYS)
    items.append({"key": "mru", "name": "سجل الأوامر والبحث", "desc": "سجل نافذة «تشغيل»، والمسارات المكتوبة في شريط العنوان، وعمليات البحث في المستكشف",
                  "icon": "search", "count": n, "size": 0, "default": True})
    items.append({"key": "clipboard", "name": "الحافظة وسجلها", "desc": "المحتوى المنسوخ حالياً وسجل الحافظة (Win+V). لا يشمل العناصر المثبّتة",
                  "icon": "copy", "count": None, "size": 0, "default": True})
    items.append({"key": "dns", "name": "ذاكرة DNS المؤقتة", "desc": "أسماء المواقع التي زرتها مؤخراً كما يحفظها ويندوز",
                  "icon": "net", "count": None, "size": 0, "default": True})
    for bid, bname, udata, exe in CHROMIUM:
        profs = _profiles(udata)
        if not profs:
            continue
        locked = exe in running
        hist = [os.path.join(p, f) for p in profs for f in HISTORY_FILES if os.path.isfile(os.path.join(p, f))]
        cook = [os.path.join(p, f) for p in profs for f in COOKIE_FILES if os.path.isfile(os.path.join(p, f))]
        items.append({"key": f"hist_{bid}", "name": f"سجل التصفح في {bname}", "browser": bname,
                      "desc": "المواقع التي زرتها واقتراحات شريط العنوان. لا يشمل الإشارات المرجعية أو كلمات المرور",
                      "icon": "globe", "count": len(hist), "size": _files_size(hist), "default": False, "locked": locked})
        items.append({"key": f"cook_{bid}", "name": f"ملفات تعريف الارتباط في {bname}", "browser": bname,
                      "desc": "ستُسجَّل خارج المواقع التي سجّلت الدخول إليها", "icon": "lock",
                      "count": len(cook), "size": _files_size(cook), "default": False, "locked": locked, "warn": True})
    ff = glob.glob(os.path.join(FIREFOX, "*", "cookies.sqlite"))
    if ff:
        items.append({"key": "cook_firefox", "name": "ملفات تعريف الارتباط في Firefox", "browser": "Firefox",
                      "desc": "ستُسجَّل خارج المواقع التي سجّلت الدخول إليها", "icon": "lock", "count": len(ff),
                      "size": _files_size(ff), "default": False, "locked": "firefox.exe" in running, "warn": True})
    for it in items:
        it.setdefault("locked", False)
    return items


def _rm(files):
    freed = n = 0
    for f in files:
        try:
            s = os.path.getsize(f)
            os.remove(f)
            freed += s
            n += 1
        except OSError:
            pass
    return freed, n


def clean_traces(keys):
    running = _running()
    report = []
    for key in keys:
        freed = n = 0
        ok = True
        if key == "recent":
            freed, n = _rm(_recent_files())
        elif key == "mru":
            for path in MRU_KEYS:
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS) as k:
                        for v in _reg_values(path):
                            try:
                                winreg.DeleteValue(k, v)
                                n += 1
                            except OSError:
                                pass
                except OSError:
                    pass
        elif key == "clipboard":
            r = run_ps("[Windows.ApplicationModel.DataTransfer.Clipboard,Windows.ApplicationModel.DataTransfer,ContentType=WindowsRuntime] | Out-Null;"
                       "[Windows.ApplicationModel.DataTransfer.Clipboard]::ClearHistory() | Out-Null;"
                       "Set-Clipboard -Value $null; @{ok=$true} | ConvertTo-Json", timeout=30)
            ok = bool(r)
        elif key == "dns":
            ok = subprocess.run(["ipconfig", "/flushdns"], capture_output=True, creationflags=CREATE_NO_WINDOW).returncode == 0
        elif key.startswith(("hist_", "cook_")):
            bid = key.split("_", 1)[1]
            if bid == "firefox":
                if "firefox.exe" in running:
                    ok = False
                else:
                    freed, n = _rm(glob.glob(os.path.join(FIREFOX, "*", "cookies.sqlite*")))
            else:
                b = next((x for x in CHROMIUM if x[0] == bid), None)
                if not b or b[3] in running:
                    ok = False
                else:
                    names = HISTORY_FILES if key.startswith("hist_") else COOKIE_FILES
                    freed, n = _rm([os.path.join(p, f) for p in _profiles(b[2]) for f in names if os.path.isfile(os.path.join(p, f))])
        report.append({"key": key, "freed": freed, "count": n, "ok": ok})
    return report


# ------------------------------------------------------------------ إعدادات الخصوصية
CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
HKCU, HKLM = ("HKCU", "HKLM")
# كل إعداد: (الخلية، المسار، اسم القيمة، القيمة الخاصة، القيمة الافتراضية أو None يعني حذفها)
SETTINGS = [
    ("adid", "معرّف الإعلانات", "يمنع التطبيقات من استخدام معرّف إعلاني لتتبعك وعرض إعلانات مخصصة", False,
     [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", 0, 1)]),
    ("tailored", "التجارب المخصصة", "يمنع مايكروسوفت من استخدام بيانات التشخيص لعرض نصائح وإعلانات مخصصة لك", False,
     [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", 0, 1)]),
    ("suggest", "الاقتراحات والإعلانات في ويندوز", "يوقف التطبيقات المقترحة في قائمة ابدأ، والمحتوى المقترح في الإعدادات، والنصائح", False,
     [(HKCU, CDM, "SystemPaneSuggestionsEnabled", 0, 1), (HKCU, CDM, "SubscribedContent-338388Enabled", 0, 1),
      (HKCU, CDM, "SubscribedContent-338389Enabled", 0, 1), (HKCU, CDM, "SubscribedContent-338393Enabled", 0, 1),
      (HKCU, CDM, "SubscribedContent-353694Enabled", 0, 1), (HKCU, CDM, "SubscribedContent-353696Enabled", 0, 1),
      (HKCU, CDM, "SoftLandingEnabled", 0, 1), (HKCU, CDM, "SilentInstalledAppsEnabled", 0, 1)]),
    ("lang", "مشاركة قائمة اللغات مع المواقع", "يمنع المواقع من قراءة قائمة لغاتك لتخصيص المحتوى", False,
     [(HKCU, r"Control Panel\International\User Profile", "HttpAcceptLanguageOptOut", 1, None)]),
    ("track", "تتبع تشغيل التطبيقات", "يمنع ويندوز من تسجيل التطبيقات التي تفتحها لتحسين قائمة ابدأ ونتائج البحث", False,
     [(HKCU, EXPLORER + r"\Advanced", "Start_TrackProgs", 0, 1)]),
    ("bing", "نتائج الويب في بحث ويندوز", "يجعل البحث في قائمة ابدأ مقتصراً على جهازك دون إرسال ما تكتبه إلى Bing", False,
     [(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Search", "BingSearchEnabled", 0, None),
      (HKCU, r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", 1, None)]),
    ("activity", "سجل النشاط", "يمنع ويندوز من جمع سجل الأنشطة وإرساله إلى مايكروسوفت", True,
     [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\System", "PublishUserActivities", 0, None),
      (HKLM, r"SOFTWARE\Policies\Microsoft\Windows\System", "UploadUserActivities", 0, None)]),
    ("telemetry", "بيانات التشخيص الاختيارية", "يقتصر ما يُرسل إلى مايكروسوفت على البيانات المطلوبة فقط", True,
     [(HKLM, r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", 1, None)]),
]


def _hive(tag):
    return winreg.HKEY_CURRENT_USER if tag == HKCU else winreg.HKEY_LOCAL_MACHINE


def _get(tag, path, name):
    try:
        with winreg.OpenKey(_hive(tag), path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def settings_list():
    admin = is_admin()
    out = []
    for sid, name, desc, need_admin, vals in SETTINGS:
        on = all(_get(t, p, n) == want for t, p, n, want, _ in vals)
        out.append({"id": sid, "name": name, "desc": desc, "admin": need_admin, "locked": need_admin and not admin, "on": on})
    return out


def set_setting(sid, protect):
    s = next((x for x in SETTINGS if x[0] == sid), None)
    if not s:
        raise ValueError("إعداد غير معروف")
    if s[3] and not is_admin():
        raise PermissionError("يتطلب هذا الإعداد صلاحيات المسؤول")
    for tag, path, name, want, default in s[4]:
        with winreg.CreateKeyEx(_hive(tag), path, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
            if protect:
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, want)
            elif default is None:
                try:
                    winreg.DeleteValue(k, name)
                except OSError:
                    pass
            else:
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, default)
    return protect


class PrivacyJob(Job):
    def __init__(self):
        super().__init__()
        self.result = None

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._scan)
        return True

    def _scan(self):
        res = {"traces": traces_list(), "settings": settings_list(), "admin": is_admin()}
        with self.lock:
            self.result = res
        self.set(phase="done", finished=time.time())
