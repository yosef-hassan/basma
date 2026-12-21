# -*- coding: utf-8 -*-
"""الإزالة العميقة: البحث عن كل أثر يتركه البرنامج بعد أداة الإزالة، وحذفه مع نسخة احتياطية.

الأنواع: مجلدات، اختصارات، مفاتيح سجل، عناصر بدء التشغيل، مهام مجدولة، خدمات.
المجلدات والاختصارات بتروح لسلة المحذوفات، والباقي بننسخه احتياطياً (.reg / .xml) قبل الحذف،
فكل اشي بيرجع من السجل.
"""
import json
import os
import re
import subprocess
import tempfile
import time
import uuid

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

from .engine import norm
from .space import is_protected
from .store import data_dir
from .system import CREATE_NO_WINDOW, as_list, folder_size, is_admin, run_ps

# مفاتيح بالسجل تحت Software ما بنلمسها أبداً حتى لو تطابق الاسم
REG_BLOCK = {"microsoft", "windows", "classes", "policies", "wow6432node", "clients", "registeredapplications",
             "odbc", "partner", "setup", "system", "intel", "nvidia", "amd", "realtek", "google", "mozilla", "oracle",
             "khronos", "python", "javasoft", "apple inc.", "adobe", "default", "description", "hardware", "sam", "security"}
# مجلدات عامة ما بنعتبرها مجلد تثبيت لبرنامج
GENERIC_DIRS = ("\\windows", "\\programdata\\package cache", "\\windows\\installer", "\\common files", "\\system32", "\\syswow64")
TYPE_ORDER = {"folder": 0, "shortcut": 1, "reg": 2, "run": 3, "task": 4, "service": 5}


def backup_dir():
    d = os.path.join(data_dir(), "backups")
    os.makedirs(d, exist_ok=True)
    return d


def _run(args, timeout=60):
    r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace") or (r.stdout + r.stderr).decode("mbcs", "replace")


def _blocked_dir(path):
    parts = [x for x in norm(path).split(os.sep) if x]
    if len(parts) >= 3 and parts[1].lower() in ("program files", "program files (x86)", "programdata"):
        return any(g in "\\" + "\\".join(parts[1:]).lower() for g in GENERIC_DIRS[1:])
    return is_protected(path)


def install_dirs(app):
    """مجلدات تثبيت البرنامج: من InstallLocation ومن مسار الأيقونة وأداة الإزالة."""
    from .apps import split_command
    dirs = set()
    cands = [app.get("location")]
    for raw in (app.get("icon_src"), split_command(app["uninstall"])[0] if app.get("uninstall") else None):
        if raw:
            cands.append(os.path.dirname(raw))
    for d in cands:
        if not d:
            continue
        d = os.path.normpath(os.path.expandvars(d.strip().strip('"')))
        low = d.lower()
        if any(g in low for g in GENERIC_DIRS) or _blocked_dir(d) or len([x for x in d.split(os.sep) if x]) < 3:
            continue
        dirs.add(d)
    return sorted(dirs)


def name_variants(app):
    from .apps import _clean_name
    names = {app["name"].strip(), _clean_name(app["name"])}
    pub = (app.get("publisher") or "").split(",")[0].strip()
    pub_short = re.sub(r"\b(inc|llc|ltd|corp|corporation|co|gmbh|software|technologies)\b\.?", "", pub, flags=re.I).strip(" ,.")
    pubs = {p for p in (pub, pub_short) if p and len(p) >= 3}
    # الاسم بدون اسم الشركة بأوله: "Basma QA Tool" -> "Tool"
    for n in list(names):
        for p in pubs:
            if n.lower().startswith(p.lower() + " ") and len(n) - len(p) > 3:
                names.add(n[len(p):].strip())
    return {n for n in names if len(n) >= 3}, pubs


def _inside(path, dirs):
    p = norm(path)
    return any(p == norm(d) or p.startswith(norm(d) + os.sep) for d in dirs)


# ------------------------------------------------------------------ المجلدات
def _folder_bases():
    env = os.environ
    user_sm = os.path.join(env.get("APPDATA") or "", r"Microsoft\Windows\Start Menu\Programs")
    common_sm = os.path.join(env.get("PROGRAMDATA") or "", r"Microsoft\Windows\Start Menu\Programs")
    return [p for p in {env.get("ProgramFiles"), env.get("ProgramFiles(x86)"), env.get("APPDATA"), env.get("LOCALAPPDATA"),
                        env.get("PROGRAMDATA"), os.path.join(env.get("LOCALAPPDATA") or "", "Programs"),
                        os.path.join(env.get("LOCALAPPDATA") or "", "Temp"), user_sm, common_sm,
                        os.path.join(env.get("USERPROFILE") or "", "AppData", "LocalLow")} if p and os.path.isdir(p)]


def find_folders(app, dirs, others):
    names, pubs = name_variants(app)
    cands = set(dirs)
    for base in _folder_bases():
        for n in names:
            cands.add(os.path.join(base, n))
            for p in pubs:
                cands.add(os.path.join(base, p, n))
    bases = {norm(b) for b in _folder_bases()}
    out = []
    for c in cands:
        nc = norm(c)
        if not os.path.isdir(c) or nc in bases or _blocked_dir(c) or len(nc.split(os.sep)) < 3:
            continue
        if any(norm(o) == nc or norm(o).startswith(nc + os.sep) or nc.startswith(norm(o) + os.sep) for o in others):
            continue  # مجلد بيستخدمه برنامج تاني لسا مثبت
        size, count = folder_size(c, 0, 10)
        out.append({"type": "folder", "path": c, "label": c, "size": size, "detail": f"{count} ملف"})
    # منشيل المجلدات الفرعية إذا أبوها موجود بالقائمة
    keep = []
    for x in sorted(out, key=lambda x: len(x["path"])):
        if not any(norm(x["path"]).startswith(norm(k["path"]) + os.sep) for k in keep):
            keep.append(x)
    return keep


# ------------------------------------------------------------------ الاختصارات
LNK_PS = r"""
$sh=New-Object -ComObject WScript.Shell; $res=@()
foreach($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('CommonDesktopDirectory'),
                [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('CommonPrograms'))){
  if(-not $d -or -not (Test-Path $d)){ continue }
  Get-ChildItem -LiteralPath $d -Filter *.lnk -Recurse -Depth 2 | %{ try { $t=$sh.CreateShortcut($_.FullName).TargetPath
    $res += [pscustomobject]@{ p=$_.FullName; t=$t; e=[bool]($t -and (Test-Path -LiteralPath $t)) } } catch {} } }
@($res) | ConvertTo-Json -Compress
"""


def find_shortcuts(app, dirs, folders):
    names, _ = name_variants(app)
    low = {n.lower() for n in names}
    out = []
    for s in as_list(run_ps(LNK_PS, timeout=60)):
        if not s or not s.get("p"):
            continue
        p, t = s["p"], s.get("t") or ""
        if _inside(p, [f["path"] for f in folders]):
            continue  # جوا مجلد رح ينحذف أصلاً
        stem = os.path.splitext(os.path.basename(p))[0].lower()
        if (t and _inside(t, dirs)) or (not s.get("e") and stem in low):
            out.append({"type": "shortcut", "path": p, "label": p, "size": 0, "detail": "يشير إلى: " + (t or "غير معروف")})
    return out


# ------------------------------------------------------------------ السجل
def _reg_roots():
    if winreg is None:
        return []
    H, M = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
    return [("HKCU", H, r"Software", 0), ("HKLM", M, r"SOFTWARE", winreg.KEY_WOW64_64KEY),
            ("HKLM", M, r"SOFTWARE\WOW6432Node", winreg.KEY_WOW64_64KEY)]


def _key_exists(hive, path, view):
    try:
        winreg.CloseKey(winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view))
        return True
    except OSError:
        return False


def _subkeys(hive, path, view):
    out = []
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumKey(k, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def find_registry(app):
    names, pubs = name_variants(app)
    out, seen = [], set()
    for tag, hive, base, view in _reg_roots():
        for n in names:
            paths = [] if n.lower() in REG_BLOCK else [f"{base}\\{n}"]
            for p in pubs:
                if p.lower() in REG_BLOCK and n.lower() in REG_BLOCK:
                    continue
                paths.append(f"{base}\\{p}\\{n}")
            for path in paths:
                full = f"{tag}\\{path}"
                if full.lower() in seen or not _key_exists(hive, path, view):
                    continue
                seen.add(full.lower())
                out.append({"type": "reg", "path": full, "label": full, "size": 0,
                            "detail": "إعدادات البرنامج في السجل", "admin": tag == "HKLM"})
        # مفتاح الشركة نفسه إذا ما ضل فيه غير مفاتيح هالبرنامج
        for p in pubs:
            if p.lower() in REG_BLOCK:
                continue
            path = f"{base}\\{p}"
            subs = _subkeys(hive, path, view)
            full = f"{tag}\\{path}"
            if subs and all(s.lower() in {n.lower() for n in names} for s in subs) and full.lower() not in seen:
                seen.add(full.lower())
                out = [x for x in out if not x["path"].lower().startswith(full.lower() + "\\")]
                out.append({"type": "reg", "path": full, "label": full, "size": 0,
                            "detail": "مفتاح الشركة المصنّعة، لا يحتوي إلا على هذا البرنامج", "admin": tag == "HKLM"})
    return out


# ------------------------------------------------------------------ بدء التشغيل، المهام، الخدمات
def find_run(app, dirs):
    from .startup import list_entries
    names, _ = name_variants(app)
    low = {n.lower() for n in names}
    out = []
    for e in list_entries():
        if e["src"] not in ("hkcu", "hklm", "hklm32"):
            continue
        tgt = os.path.expandvars(e["target"])
        if (dirs and _inside(tgt, dirs)) or (not os.path.exists(tgt) and e["name"].lower() in low):
            out.append({"type": "run", "path": e["id"], "label": e["name"], "size": 0,
                        "detail": "يعمل عند بدء التشغيل: " + e["cmd"][:120], "admin": e["admin"]})
    return out


TASK_PS = r"""
$dirs = Get-Content -Raw -Encoding UTF8 '%s' | ConvertFrom-Json
$res=@(); Get-ScheduledTask | %%{ $t=$_; foreach($a in $t.Actions){ $x=[Environment]::ExpandEnvironmentVariables(($a.Execute -replace '"',''))
  foreach($d in $dirs){ if($x -and $x.ToLower().StartsWith($d.ToLower())){ $res += [pscustomobject]@{ path=$t.TaskPath; name=$t.TaskName; exe=$x }; break } } } }
$svc=@(); Get-CimInstance Win32_Service | %%{ $pn=[string]$_.PathName; $x=($pn -replace '^"([^"]+)".*$','$1')
  foreach($d in $dirs){ if($x -and $x.ToLower().StartsWith($d.ToLower())){ $svc += [pscustomobject]@{ name=$_.Name; disp=$_.DisplayName; exe=$x; state=$_.State }; break } } }
@{ tasks=@($res); services=@($svc) } | ConvertTo-Json -Depth 3 -Compress
"""


def find_tasks_services(dirs):
    if not dirs:
        return []
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump([norm(d) + os.sep for d in dirs], f)
    try:
        r = run_ps(TASK_PS % path.replace("'", "''"), timeout=120) or {}
    finally:
        os.remove(path)
    out = []
    for t in as_list(r.get("tasks")):
        out.append({"type": "task", "path": (t["path"] or "\\") + t["name"], "label": t["name"], "size": 0,
                    "detail": "مهمة مجدولة تشغّل: " + t.get("exe", ""), "admin": False})
    for s in as_list(r.get("services")):
        out.append({"type": "service", "path": s["name"], "label": s.get("disp") or s["name"], "size": 0,
                    "detail": f"خدمة ({'تعمل' if s.get('state') == 'Running' else 'متوقفة'}) تشغّل: " + s.get("exe", ""), "admin": True})
    return out


def scan(app, dirs, others):
    folders = find_folders(app, dirs, others)
    items = folders + find_shortcuts(app, dirs, folders) + find_registry(app) + find_run(app, dirs) + find_tasks_services(dirs)
    admin = is_admin()
    for i, x in enumerate(items):
        x["id"] = f"t{i}"
        x.setdefault("admin", x["type"] in ("task", "service") or (x["type"] in ("folder", "shortcut") and _needs_admin(x["path"])))
        x["locked"] = bool(x["admin"]) and not admin
    items.sort(key=lambda x: (TYPE_ORDER[x["type"]], -x["size"]))
    return items


def _needs_admin(path):
    p = norm(path).lower()
    return any(p.startswith(norm(b).lower()) for b in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                                                       os.environ.get("PROGRAMDATA")) if b)


# ------------------------------------------------------------------ الحذف مع نسخة احتياطية
def _reg_export(key):
    dest = os.path.join(backup_dir(), f"reg-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.reg")
    code, out = _run(["reg", "export", key, dest, "/y", "/reg:64"])
    if code != 0 or not os.path.isfile(dest):
        raise OSError("تعذر إنشاء نسخة احتياطية من مفتاح السجل")
    return dest


def remove(item, recycle):
    """بيرجع (action, dest) للسجل."""
    t, p = item["type"], item["path"]
    if t in ("folder", "shortcut"):
        recycle(p)
        return "recycle", None
    if t == "reg":
        dest = _reg_export(p)
        code, out = _run(["reg", "delete", p, "/f", "/reg:64"])
        if code != 0:
            raise OSError("تعذر حذف مفتاح السجل" + (" (يتطلب صلاحيات المسؤول)" if "denied" in out.lower() else ""))
        return "regdel", dest
    if t == "run":
        from .startup import RUN
        src, name = p.split("|", 1)
        key = {"hkcu": "HKCU\\" + RUN, "hklm": "HKLM\\" + RUN, "hklm32": "HKLM\\SOFTWARE\\WOW6432Node\\" + RUN[len("Software\\"):]}[src]
        dest = _reg_export(key)
        code, out = _run(["reg", "delete", key, "/v", name, "/f", "/reg:64"])
        if code != 0:
            raise OSError("تعذر حذف عنصر بدء التشغيل")
        return "regdel", dest
    if t == "task":
        if not re.fullmatch(r"[\\\w .\-{}()]+", p):
            raise ValueError("اسم مهمة غير صالح")
        dest = os.path.join(backup_dir(), f"task-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.xml")
        code, out = _run(["schtasks", "/Query", "/TN", p, "/XML"])
        if code != 0:
            raise OSError("تعذر قراءة المهمة المجدولة")
        with open(dest, "w", encoding="utf-16") as f:
            f.write(out)
        code, out = _run(["schtasks", "/Delete", "/TN", p, "/F"])
        if code != 0:
            raise OSError("تعذر حذف المهمة المجدولة (يتطلب صلاحيات المسؤول)")
        return "taskdel", dest + "|" + p
    if t == "service":
        if not re.fullmatch(r"[\w .\-]+", p):
            raise ValueError("اسم خدمة غير صالح")
        dest = _reg_export(f"HKLM\\SYSTEM\\CurrentControlSet\\Services\\{p}")
        _run(["sc.exe", "stop", p], 30)
        code, out = _run(["sc.exe", "delete", p])
        if code != 0:
            raise OSError("تعذر حذف الخدمة (يتطلب صلاحيات المسؤول)")
        return "regdel", dest
    raise ValueError("نوع غير معروف")


def restore(action, dest):
    if action == "regdel":
        code, out = _run(["reg", "import", dest, "/reg:64"])
        if code != 0:
            raise OSError("تعذر استعادة مفتاح السجل" + (" (يتطلب صلاحيات المسؤول)" if "denied" in out.lower() else ""))
    elif action == "taskdel":
        xml, name = dest.split("|", 1)
        code, out = _run(["schtasks", "/Create", "/TN", name, "/XML", xml, "/F"])
        if code != 0:
            raise OSError("تعذر استعادة المهمة المجدولة (يتطلب صلاحيات المسؤول)")
