# -*- coding: utf-8 -*-
"""قائمة «بصمة» بالزر اليمين بويندوز، لمستخدم ويندوز الحالي بس.

كل خيار بيشغّل Basma.exe --do <الخيار> "<المسار>"، وهاي بتسلّم الطلب للنسخة الشغالة وبتطلع.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes

from .compress import IMG_EXTS, VID_EXTS
from .system import CREATE_NO_WINDOW

# الخيار: (الاسم، هل بيشتغل على أكتر من عنصر محدد)
VERBS = {
    "scan": ("فحص بحثاً عن تهديدات", False),
    "space": ("تحليل المساحة", False),
    "dups": ("البحث عن الملفات المكررة", False),
    "organize": ("تنظيم الملفات", False),
    "compress": ("ضغط لتوفير المساحة", True),
    "shred": ("حذف نهائي", True),
}
CLASSES = r"Software\Classes"


def _targets():
    out = {"*": ["scan", "shred"], "Directory": ["scan", "space", "dups", "organize", "compress", "shred"]}
    for e in sorted(IMG_EXTS | VID_EXTS):
        out["SystemFileAssociations\\" + e] = ["scan", "compress", "shred"]
    return out


def installed():
    """النسخة المثبتة بس (مش نسخة التطوير ولا نسخة البناء التجريبية)."""
    return bool(getattr(sys, "frozen", False)) and os.path.isfile(os.path.join(os.path.dirname(sys.executable), "unins000.exe"))


def _drop(root, path):
    import winreg
    try:
        with winreg.OpenKey(root, path) as k:
            subs = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return
    for s in subs:
        _drop(root, path + "\\" + s)
    winreg.DeleteKey(root, path)


def remove():
    import winreg
    for t in _targets():
        _drop(winreg.HKEY_CURRENT_USER, f"{CLASSES}\\{t}\\shell\\Basma")
    _notify()


def add(exe):
    import winreg
    H, SZ = winreg.HKEY_CURRENT_USER, winreg.REG_SZ
    for t, verbs in _targets().items():
        base = f"{CLASSES}\\{t}\\shell\\Basma"
        _drop(H, base)
        with winreg.CreateKey(H, base) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, SZ, "بصمة")
            winreg.SetValueEx(k, "Icon", 0, SZ, f'"{exe}",0')
            winreg.SetValueEx(k, "SubCommands", 0, SZ, "")
            winreg.SetValueEx(k, "MultiSelectModel", 0, SZ, "Document")
        for i, v in enumerate(verbs):
            name, multi = VERBS[v]
            sub = f"{base}\\shell\\{i + 1}_{v}"
            with winreg.CreateKey(H, sub) as k:
                winreg.SetValueEx(k, "MUIVerb", 0, SZ, name)
                winreg.SetValueEx(k, "MultiSelectModel", 0, SZ, "Document" if multi else "Single")
                if v == "shred":
                    winreg.SetValueEx(k, "CommandFlags", 0, winreg.REG_DWORD, 0x20)  # خط فاصل قبله
            with winreg.CreateKey(H, sub + r"\command") as k:
                winreg.SetValueEx(k, None, 0, SZ, f'"{exe}" --do {v} "%1"')
    _notify()


def _notify():
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED


def is_on():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLASSES + r"\*\shell\Basma") as k:
            return sys.executable.lower() in str(winreg.QueryValueEx(k, "Icon")[0]).lower()
    except OSError:
        return False


def set_on(on):
    if not installed():
        raise RuntimeError("يتوفر هذا الخيار في النسخة المثبتة من بصمة فقط")
    add(sys.executable) if on else remove()


def sync(want):
    """عند التشغيل: القائمة بتصير متل الإعداد، وبس بالنسخة المثبتة."""
    if installed():
        try:
            set_on(bool(want))
        except OSError:
            pass


# ------------------------------------------------------------------ القائمة الكاملة بويندوز 11
# مفتاح فاضي لمستخدم ويندوز الحالي بيخلي المستكشف يفتح القائمة الكاملة بدل المختصرة
CLASSIC = r"\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"


def is_win11():
    return sys.getwindowsversion().build >= 22000


def classic_on():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLASSES + CLASSIC + r"\InprocServer32"):
            return True
    except OSError:
        return False


def set_classic(on):
    import winreg
    H = winreg.HKEY_CURRENT_USER
    if not on:
        return _drop(H, CLASSES + CLASSIC)
    if classic_on():
        return
    with winreg.CreateKey(H, CLASSES + CLASSIC) as k:
        winreg.SetValueEx(k, "Basma", 0, winreg.REG_DWORD, 1)  # علامة إنه بصمة اللي عملها
    with winreg.CreateKey(H, CLASSES + CLASSIC + r"\InprocServer32") as k:
        winreg.SetValueEx(k, None, 0, winreg.REG_SZ, "")


def undo_classic():
    """عند إلغاء التثبيت: بنرجّع القائمة المختصرة بس إذا بصمة اللي غيّرها."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLASSES + CLASSIC) as k:
            winreg.QueryValueEx(k, "Basma")
    except OSError:
        return
    set_classic(False)


def restart_explorer():
    """ويندوز بيرجّع المستكشف لحاله بعد الإغلاق، وإذا ما رجع بنشغّله إحنا."""
    sid = wintypes.DWORD()
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
    subprocess.run(["taskkill", "/F", "/IM", "explorer.exe", "/FI", f"SESSION eq {sid.value}"],
                   capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
    for _ in range(12):
        time.sleep(0.5)
        if ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None):
            return
    subprocess.Popen(["explorer.exe"])


# ------------------------------------------------------------------ تسليم الطلب للنسخة الشغالة
def parse(argv):
    """(الخيار، المسار) من سطر الأوامر، أو None."""
    if "--do" not in argv:
        return None
    a = argv[argv.index("--do") + 1:]
    if len(a) < 2 or a[0] not in VERBS:
        return None
    p = a[1].rstrip('"')  # "%1" لجذر القرص بتوصل C:"
    return a[0], (p + "\\" if len(p) == 2 and p[1] == ":" else p)


def send(port, verb, path):
    # بنسمح للنسخة الشغالة تطلع لقدام
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    except OSError:
        pass
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/shell/open", method="POST",
                                 data=json.dumps({"verb": verb, "path": path}).encode("utf-8"),
                                 headers={"X-Basma": "1", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except OSError:
        return False


class LaunchLock:
    """لما ينحدد أكتر من ملف، ويندوز بيشغّل نسخة لكل ملف. بنخليهم بالدور عشان تفتح نافذة وحدة."""

    def __init__(self):
        k = ctypes.WinDLL("kernel32")
        k.CreateMutexW.restype = wintypes.HANDLE
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.ReleaseMutex.argtypes = k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.k = k
        self.h = k.CreateMutexW(None, False, "Local\\BasmaShellLaunch")
        k.WaitForSingleObject(self.h, 60000)

    def release(self):
        if self.h:
            self.k.ReleaseMutex(self.h)
            self.k.CloseHandle(self.h)
            self.h = None
