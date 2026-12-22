# -*- coding: utf-8 -*-
"""البرامج غير المرغوب فيها: قائمة مدمجة بالبرامج والإضافات المعروفة، بتتحدث مع تحديثات بصمة."""
import json
import os
import re
import subprocess

# (نمط الاسم، الوصف، الوسم، الخطورة: ads|nag|mislead|hijack|spy|risk)
PROGRAMS = [
    (r"\bweb\s*companion\b", "يغيّر صفحة البداية ومحرك البحث في المتصفحات", "إعلانات", "ads"),
    (r"\bwebdiscover\b", "متصفح وشريط بحث يُثبَّت مع برامج أخرى ويعرض الإعلانات", "إعلانات", "ads"),
    (r"\bwave\s*browser\b", "متصفح يُثبَّت دون انتباه ويعيد توجيه عمليات البحث", "خاطف للمتصفح", "hijack"),
    (r"\bonelaunch\b", "شريط على سطح المكتب يعرض الإعلانات ويعمل عند بدء التشغيل", "إعلانات", "ads"),
    (r"\bshift\s*browser\b|\bshift\s*-\s*browser\b", "متصفح يُثبَّت مع برامج أخرى ويغيّر الإعدادات الافتراضية", "خاطف للمتصفح", "hijack"),
    (r"\bpc\s*app\s*store\b", "يعرض نوافذ منبثقة وعروضاً ويعمل عند بدء التشغيل", "مزعج", "nag"),
    (r"\bdriver\s*booster\b", "«محدّث تعريفات» يبالغ في عرض المشكلات لدفعك إلى الشراء", "مضلِّل", "mislead"),
    (r"\badvanced\s*systemcare\b", "«منظّف» يبالغ في عرض المشكلات ويعمل في الخلفية باستمرار", "مضلِّل", "mislead"),
    (r"\biobit\s*(uninstaller|smart\s*defrag|malware\s*fighter|software\s*updater)\b", "يُثبَّت مع منتجات IObit الأخرى ويعرض عروضاً متكررة", "مزعج", "nag"),
    (r"\b(reimage|restoro|fortect)\b", "«أداة إصلاح» تعرض مشكلات مبالغاً فيها وتطلب الدفع لإصلاحها", "مضلِّل", "mislead"),
    (r"\bpc\s*(accelerate|optimizer\s*pro|cleaner\s*pro|speed\s*maximizer|health\s*boost)\b", "«مسرّع» يبالغ في عرض المشكلات لدفعك إلى الشراء", "مضلِّل", "mislead"),
    (r"\bslimcleaner\b|\bmypc\s*backup\b|\bsystweak\b|\badvanced\s*system\s*optimizer\b", "برنامج تنظيف يعرض نتائج مبالغاً فيها", "مضلِّل", "mislead"),
    (r"\b(winzip|auslogics|avast|avg|smart|outbyte|ashampoo)\s*driver\s*(updater|care)\b|\bdriver\s*(easy|reviver|support|updater\s*pro)\b",
     "«محدّث تعريفات» من طرف ثالث. ويندوز يحدّث التعريفات تلقائياً، ويمكنك ذلك من «صحة الجهاز»", "مضلِّل", "mislead"),
    (r"\boutbyte\s*pc\s*repair\b|\bpc\s*repair\s*kit\b", "«أداة إصلاح» تعرض مشكلات مبالغاً فيها وتطلب الدفع لإصلاحها", "مضلِّل", "mislead"),
    (r"\b(segurazo|santivirus|bytefence|total\s*av)\b", "برنامج حماية يُثبَّت مع برامج أخرى ويعرض تنبيهات مزعجة", "مزعج", "nag"),
    (r"\bsearch\s*(protect|manager|baron)\b|\bconduit\b|\bmindspark\b|\bmyway\b", "يعيد توجيه عمليات البحث ويغيّر صفحة البداية", "خاطف للمتصفح", "hijack"),
    (r"\bbabylon\b|\bask\s*toolbar\b|\byahoo!?\s*toolbar\b|\bdelta\s*toolbar\b", "شريط أدوات قديم يغيّر محرك البحث ويعرض الإعلانات", "إعلانات", "ads"),
    (r"\bmcafee\s*web\s*advisor\b|\bmcafee\s*security\s*scan\b", "إضافة تُثبَّت مع برامج أخرى مثل Adobe Reader دون أن تطلبها", "مُرفق", "nag"),
    (r"\brelevant\s*knowledge\b|\bpremier\s*opinion\b|\bwajam\b|\bcyti\s*web\b", "يجمع بيانات تصفحك ويرسلها لجهات تسويقية", "يجمع البيانات", "spy"),
    (r"\bkms\s*(pico|auto|tools)\b|\bkmspico\b|\bauto\s*kms\b", "أداة تفعيل غير رسمية. كثيراً ما تحمل برمجيات خبيثة", "خطر", "risk"),
    (r"\bhola\b.*\bvpn\b|\bhola\s*(better\s*internet)?$", "VPN مجاني يستخدم اتصالك كنقطة خروج لمستخدمين آخرين", "يجمع البيانات", "spy"),
    (r"\bcoupon\s*(server|printer)\b|\bshopping\s*(helper|assistant)\b|\bsavings?\s*bull\b", "يعرض إعلانات وكوبونات أثناء التصفح", "إعلانات", "ads"),
    (r"\bopencandy\b|\binstallcore\b|\bsoftonic\b", "مثبّت يحمّل برامج إضافية لم تطلبها", "مُرفق", "nag"),
]

# إضافات المتصفحات المعروفة بالاسم
EXTENSIONS = [
    (r"search\s*(manager|baron|protect|quick)|safe\s*search\s*(plus|tool)|search\s*for\s*chrome|search\s*conversion", "تعيد توجيه عمليات البحث", "خاطفة للمتصفح", "hijack"),
    (r"web\s*companion|webdiscover|wave\s*browser", "تغيّر صفحة البداية ومحرك البحث", "إعلانات", "ads"),
    (r"hola\s*(free\s*)?vpn", "VPN مجاني يستخدم اتصالك كنقطة خروج لمستخدمين آخرين", "يجمع البيانات", "spy"),
    (r"savefrom", "أُبلغ عنها بتتبّع التصفح وإدراج الإعلانات في الصفحات", "يجمع البيانات", "spy"),
    (r"coupon|shopping\s*(helper|assistant)|price\s*comparison|deal\s*finder", "تعرض إعلانات وكوبونات أثناء التصفح", "إعلانات", "ads"),
    (r"pdf\s*(converter|maker|viewer)\s*(online|pro|hq)?\s*(search|tab)|(converter|weather|maps?|recipe|games?)\s*(search|tab|new\s*tab)", "إضافة «أداة مجانية» تستبدل الصفحة الجديدة ومحرك البحث", "خاطفة للمتصفح", "hijack"),
]

BROWSERS = [
    ("Google Chrome", r"Google\Chrome\User Data", "chrome.exe"),
    ("Microsoft Edge", r"Microsoft\Edge\User Data", "msedge.exe"),
    ("Brave", r"BraveSoftware\Brave-Browser\User Data", "brave.exe"),
    ("Vivaldi", r"Vivaldi\User Data", "vivaldi.exe"),
    ("Opera", r"..\Roaming\Opera Software\Opera Stable", "opera.exe"),
]

SEV_ORDER = {"risk": 0, "hijack": 1, "spy": 2, "mislead": 3, "ads": 4, "nag": 5, "review": 6}


def match_programs(items):
    out = []
    for a in items:
        nm = a.get("name") or ""
        for pat, why, tag, sev in PROGRAMS:
            if re.search(pat, nm, re.I):
                out.append({**{k: a.get(k) for k in ("id", "name", "publisher", "version", "size", "date", "kind", "icon")},
                            "why": why, "tag": tag, "sev": sev})
                break
    out.sort(key=lambda x: SEV_ORDER.get(x["sev"], 9))
    return out


def _msg(ext_dir, key, locale):
    """اسم الإضافة إذا كان مترجم (__MSG_name__)."""
    m = re.fullmatch(r"__MSG_(.+)__", key or "")
    if not m:
        return key
    k = m.group(1).lower()
    for loc in [locale, "en", "en_US", "ar"]:
        if not loc:
            continue
        p = os.path.join(ext_dir, "_locales", loc, "messages.json")
        try:
            with open(p, encoding="utf-8-sig") as f:
                d = {kk.lower(): v for kk, v in json.load(f).items()}
            if k in d:
                return d[k].get("message") or key
        except (OSError, ValueError):
            continue
    return key


def _profiles(root):
    try:
        names = os.listdir(root)
    except OSError:
        return []
    out = [n for n in names if n == "Default" or n.startswith("Profile ")]
    if os.path.isdir(os.path.join(root, "Extensions")):  # أوبرا: الملف الشخصي هو نفس المجلد
        out.append("")
    return out


def list_extensions():
    local = os.environ.get("LOCALAPPDATA", "")
    out = []
    for bname, rel, exe in BROWSERS:
        root = os.path.normpath(os.path.join(local, rel))
        for prof in _profiles(root):
            ext_root = os.path.join(root, prof, "Extensions")
            try:
                ids = os.listdir(ext_root)
            except OSError:
                continue
            for eid in ids:
                d = os.path.join(ext_root, eid)
                try:
                    vers = sorted(os.listdir(d))
                except OSError:
                    continue
                if not vers:
                    continue
                vd = os.path.join(d, vers[-1])
                try:
                    with open(os.path.join(vd, "manifest.json"), encoding="utf-8-sig") as f:
                        man = json.load(f)
                except (OSError, ValueError):
                    continue
                name = _msg(vd, man.get("name"), man.get("default_locale"))
                if not name or name.startswith("__MSG_"):
                    continue
                ov = man.get("chrome_settings_overrides") or {}
                out.append({"id": eid, "name": name, "browser": bname, "exe": exe, "profile": prof or "Default",
                            "version": man.get("version", ""), "search": bool(ov.get("search_provider")),
                            "home": bool(ov.get("homepage") or ov.get("startup_pages")),
                            "newtab": bool((man.get("chrome_url_overrides") or {}).get("newtab"))})
    return out


def match_extensions(exts):
    out = []
    for e in exts:
        hit = None
        for pat, why, tag, sev in EXTENSIONS:
            if re.search(pat, e["name"], re.I):
                hit = (why, tag, sev)
                break
        if not hit and (e["search"] or e["home"]):
            hit = ("تغيّر محرك البحث أو صفحة البداية في المتصفح. تأكد من أنك ثبّتها بنفسك", "تغيّر الإعدادات", "review")
        if hit:
            out.append({**e, "why": hit[0], "tag": hit[1], "sev": hit[2]})
    out.sort(key=lambda x: SEV_ORDER.get(x["sev"], 9))
    return out


def _browser_exe(exe):
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths\\" + exe) as k:
                p = winreg.QueryValueEx(k, "")[0]
                if p and os.path.isfile(p):
                    return p
        except OSError:
            continue
    return None


def open_extensions(exe, eid=None):
    """بيفتح صفحة الإضافات بالمتصفح نفسه (ما بنقدر نفتح chrome:// من الشل)."""
    p = _browser_exe(exe)
    if not p:
        raise RuntimeError("لم يُعثر على المتصفح")
    scheme = {"msedge.exe": "edge", "brave.exe": "brave", "vivaldi.exe": "vivaldi", "opera.exe": "opera"}.get(exe, "chrome")
    url = f"{scheme}://extensions/" + (f"?id={eid}" if eid and re.fullmatch(r"[a-p]{32}", eid) else "")
    subprocess.Popen([p, url], close_fds=True)


# ------------------------------------------------------------------ تعطيل وإزالة الإضافات
# التعطيل: سياسة ExtensionInstallBlocklist الرسمية تبع المتصفح (بمستخدم ويندوز الحالي).
# المتصفح بيوقف الإضافة فوراً وما بيخلي حدا يفعّلها، ولما تنشال السياسة بترجع متل ما كانت.
POLICY_KEYS = {
    "chrome.exe": r"Software\Policies\Google\Chrome",
    "msedge.exe": r"Software\Policies\Microsoft\Edge",
    "brave.exe": r"Software\Policies\BraveSoftware\Brave",
}
POLICY_ROOT = None  # للتجارب: مفتاح بديل بدل Software\Policies
EXT_ID = re.compile(r"[a-p]{32}")


def _bl_path(exe):
    base = POLICY_KEYS.get(exe)
    if not base:
        return None
    if POLICY_ROOT:
        base = POLICY_ROOT + "\\" + base.split("\\", 2)[2]
    return base + r"\ExtensionInstallBlocklist"


def can_block(exe):
    return exe in POLICY_KEYS


def blocked_ids(exe):
    import winreg
    path = _bl_path(exe)
    out = {}
    if not path:
        return out
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                out[str(val).strip()] = name
                i += 1
    except OSError:
        pass
    return out


def set_blocked(exe, eid, block):
    """بيضيف الإضافة لقائمة الحظر أو بيشيلها منها. بيرجع True إذا تغيّر اشي."""
    import winreg
    if not EXT_ID.fullmatch(eid or ""):
        raise ValueError("معرّف الإضافة غير صالح")
    path = _bl_path(exe)
    if not path:
        raise RuntimeError("هذا المتصفح لا يدعم تعطيل الإضافات من خارجه. استخدم صفحة الإضافات")
    cur = blocked_ids(exe)
    if block:
        if eid in cur or "*" in cur:
            return False
        names = set(cur.values())
        n = 1
        while str(n) in names:
            n += 1
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, str(n), 0, winreg.REG_SZ, eid)
        return True
    if eid not in cur:
        return False
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
        winreg.DeleteValue(k, cur[eid])
        left = winreg.QueryInfoKey(k)[1]
    if not left:  # ما ضل اشي: بنشيل المفتاح الفاضي عشان يختفي «تتم إدارته بواسطة مؤسستك»
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
        except OSError:
            pass
    return True


def _root(exe):
    rel = next((r for _, r, x in BROWSERS if x == exe), None)
    return os.path.normcase(os.path.normpath(os.path.join(os.environ.get("LOCALAPPDATA", ""), rel))) if rel else None


def _mains(exe, procs=None):
    """العمليات الرئيسية اللي ماسكة ملف المستخدم الشخصي (مش عمليات فرعية، ولا نسخة ببيانات منفصلة)."""
    import psutil
    out = []
    for p in procs if procs is not None else psutil.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower() != exe:
                continue
            args = p.cmdline()
        except psutil.NoSuchProcess:
            continue
        except (psutil.Error, OSError):
            out.append(p)  # ما قدرنا نقرأها: بنعتبرها شغالة
            continue
        line = " ".join(args)
        if "--type=" in line:
            continue
        m = re.search(r'--user-data-dir=(?:"([^"]+)"|(.+?)(?= --|$))', line)
        if m and os.path.normcase(os.path.normpath((m.group(1) or m.group(2)).strip())) != _root(exe):
            continue
        out.append(p)
    return out


def _window_pids():
    import ctypes
    import ctypes.wintypes as w
    u, out = ctypes.windll.user32, set()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)
    def cb(h, _):
        if u.IsWindowVisible(w.HWND(h)) and u.GetWindowTextLengthW(w.HWND(h)):
            pid = w.DWORD()
            u.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(pid))
            out.add(pid.value)
        return True
    u.EnumWindows(cb, 0)
    return out


def browser_state(exe, procs=None, windows=None):
    """off: مسكّر، bg: شغال بالخلفية بدون نافذة (متل Edge بعد تسكيره)، window: إله نافذة مفتوحة."""
    m = _mains(exe, procs)
    if not m:
        return "off"
    wins = _window_pids() if windows is None else windows
    return "window" if any(p.pid in wins for p in m) else "bg"


def stop_background(exe, timeout=8):
    """بيوقف المتصفح بس إذا ما إله ولا نافذة. بيرجع True إذا صار مسكّر."""
    import psutil
    if browser_state(exe) == "window":
        return False
    procs = _mains(exe)
    for p in procs:
        try:
            p.terminate()
        except (psutil.Error, OSError):
            pass
    psutil.wait_procs(procs, timeout=timeout)
    return browser_state(exe) == "off"


def ext_dirs(e):
    """مجلدات الإضافة بالملف الشخصي: ملفاتها وبياناتها المحلية."""
    local = os.environ.get("LOCALAPPDATA", "")
    rel = next((r for b, r, x in BROWSERS if x == e["exe"]), None)
    if not rel or not EXT_ID.fullmatch(e["id"]):
        return []
    prof = os.path.join(os.path.normpath(os.path.join(local, rel)), "" if e["profile"] == "Default" and e["exe"] == "opera.exe" else e["profile"])
    out = []
    for sub in ("Extensions", "Local Extension Settings", "Sync Extension Settings"):
        d = os.path.join(prof, sub, e["id"])
        if os.path.isdir(d):
            out.append(d)
    return out
