# -*- coding: utf-8 -*-
"""البرامج المثبتة: القائمة، إلغاء التثبيت عبر أداة الشركة نفسها، والمخلفات بعده."""
import base64
import ctypes
import json
import os
import re
import tempfile
import threading
import time
from ctypes import wintypes

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

from .engine import Job, norm
from . import traces
from .system import as_list, folder_size, run_ps

UNINST = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
SKIP_RELEASE = {"update", "hotfix", "security update", "service pack"}

def _views():
    if winreg is None:
        return []
    return [(winreg.HKEY_LOCAL_MACHINE, "HKLM", winreg.KEY_WOW64_64KEY),
            (winreg.HKEY_LOCAL_MACHINE, "HKLM32", winreg.KEY_WOW64_32KEY),
            (winreg.HKEY_CURRENT_USER, "HKCU", 0)]


def _val(k, name):
    try:
        return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _open(hive_tag, sub):
    for hive, tag, view in _views():
        if tag == hive_tag:
            return winreg.OpenKey(hive, sub, 0, winreg.KEY_READ | view)
    raise OSError("hive")


def key_exists(app_id):
    hive_tag, sub = app_id.split("|", 1)
    try:
        winreg.CloseKey(_open(hive_tag, UNINST + "\\" + sub))
        return True
    except OSError:
        return False


def _icon_path(raw):
    if not raw:
        return None
    p = raw.strip().strip('"')
    p = re.sub(r",\s*-?\d+$", "", p).strip('"')
    p = os.path.expandvars(p)
    return p if os.path.isfile(p) and p.lower().endswith((".exe", ".ico", ".dll")) else None


def _clean_name(n):
    n = re.sub(r"\s*\(?(x64|x86|64-bit|32-bit|version [\d.]+)\)?", "", n, flags=re.I)
    n = re.sub(r"\s+v?\d+(\.\d+)+.*$", "", n)
    return n.strip(" -_")


def list_win32():
    items, seen = [], set()
    for hive, tag, view in _views():
        try:
            root = winreg.OpenKey(hive, UNINST, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                try:
                    k = winreg.OpenKey(root, sub)
                except OSError:
                    continue
                with k:
                    name = _val(k, "DisplayName")
                    unin = _val(k, "UninstallString")
                    if not name or not unin or _val(k, "SystemComponent") == 1 or _val(k, "ParentKeyName"):
                        continue
                    if str(_val(k, "ReleaseType") or "").lower() in SKIP_RELEASE:
                        continue
                    ver = str(_val(k, "DisplayVersion") or "")
                    dk = (name.lower(), ver)
                    if dk in seen:
                        continue
                    seen.add(dk)
                    loc = _val(k, "InstallLocation") or ""
                    loc = loc.strip().strip('"') if isinstance(loc, str) else ""
                    size = _val(k, "EstimatedSize")
                    date = str(_val(k, "InstallDate") or "")
                    items.append({
                        "id": f"{tag}|{sub}", "kind": "win32", "name": name.strip(), "version": ver,
                        "publisher": str(_val(k, "Publisher") or "").strip(),
                        "size": int(size) * 1024 if isinstance(size, int) and size > 0 else 0,
                        "date": f"{date[:4]}-{date[4:6]}-{date[6:8]}" if re.fullmatch(r"\d{8}", date) else "",
                        "location": loc if loc and os.path.isdir(loc) else "",
                        "icon_src": _icon_path(_val(k, "DisplayIcon")),
                        "uninstall": unin, "quiet": _val(k, "QuietUninstallString") or "",
                        "system": tag != "HKCU",
                    })
    return items


STORE_PS = r"""
$start=@{}; Get-StartApps | ?{ $_.AppID -like '*!*' } | %{ $f=$_.AppID.Split('!')[0]; if(-not $start.ContainsKey($f)){ $start[$f]=$_.Name } }
$out = Get-AppxPackage | ?{ -not $_.IsFramework -and -not $_.NonRemovable -and $_.SignatureKind -eq 'Store' -and $start.ContainsKey($_.PackageFamilyName) } | %{
  $logo=$null; try { $m=[xml](Get-Content (Join-Path $_.InstallLocation 'AppxManifest.xml') -Raw); $l=$m.Package.Properties.Logo
    if($l){ $b=Join-Path $_.InstallLocation $l; $d=Split-Path $b; $n=[IO.Path]::GetFileNameWithoutExtension($b)
      $c=Get-ChildItem $d -Filter ($n+'*.png') | Sort-Object Length | Select-Object -Last 1; if($c){ $logo=$c.FullName } } } catch {}
  [pscustomobject]@{ full=$_.PackageFullName; name=$start[$_.PackageFamilyName]; ver=$_.Version.ToString(); pub=$_.PublisherId; loc=$_.InstallLocation; logo=$logo; date=$_.InstallDate } }
@($out) | ConvertTo-Json -Depth 3 -Compress
"""


def list_store():
    raw = as_list(run_ps(STORE_PS, timeout=120))
    items = []
    for r in raw:
        if not r or not r.get("name"):
            continue
        items.append({"id": "APPX|" + r["full"], "kind": "store", "name": r["name"], "version": r.get("ver") or "",
                      "publisher": "Microsoft Store", "size": 0, "date": str(r.get("date") or "")[:10],
                      "location": r.get("loc") or "", "icon_src": r.get("logo"), "uninstall": "", "quiet": "",
                      "system": False})
    return items


ICON_PS = r"""
Add-Type -AssemblyName System.Drawing
$list = Get-Content -Raw -Encoding UTF8 '%s' | ConvertFrom-Json
$res=@{}
foreach($it in $list){ try {
  if($it.p -like '*.png'){ $bmp=[Drawing.Image]::FromFile($it.p) } else { $ico=[Drawing.Icon]::ExtractAssociatedIcon($it.p); $bmp=$ico.ToBitmap() }
  $s=New-Object Drawing.Bitmap 32,32; $g=[Drawing.Graphics]::FromImage($s); $g.InterpolationMode='HighQualityBicubic'; $g.DrawImage($bmp,0,0,32,32)
  $ms=New-Object IO.MemoryStream; $s.Save($ms,[Drawing.Imaging.ImageFormat]::Png); $res[$it.i]=[Convert]::ToBase64String($ms.ToArray())
  $g.Dispose(); $s.Dispose(); $bmp.Dispose() } catch {} }
$res | ConvertTo-Json -Compress
"""


def extract_icons(todo):
    """بتاخد [{"i": معرف, "p": مسار}] وبترجع {معرف: صورة PNG بحجم 32}."""
    out = {}
    if not todo:
        return out
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(todo, f, ensure_ascii=False)
    try:
        res = run_ps(ICON_PS % path.replace("'", "''"), timeout=180) or {}
        for k, v in res.items():
            try:
                out[k] = base64.b64decode(v)
            except ValueError:
                pass
    finally:
        os.remove(path)
    return out


def norm_name(name):
    """اسم مبسّط للمطابقة: بدون أرقام الإصدار والرموز."""
    n = re.sub(r"\(.*?\)|\bx64\b|\bx86\b|\b64-bit\b|\b32-bit\b", " ", str(name).lower())
    n = re.sub(r"[\d.]+", " ", n)
    return " ".join(re.sub(r"[^\w ]+", " ", n).split())


# ------------------------------------------------------------------ تشغيل أداة إلغاء التثبيت
class SHELLEXECUTEINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


def split_command(cmd):
    cmd = os.path.expandvars(cmd.strip())
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        return cmd[1:end], cmd[end + 1:].strip()
    m = re.match(r"(.+?\.exe)\b(.*)$", cmd, re.I)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    parts = cmd.split(" ", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def msi_fix(exe, args):
    """MsiExec /I{GUID} بيفتح الإصلاح، فبنحوله لـ /X{GUID} اللي بيحذف."""
    if os.path.basename(exe).lower() in ("msiexec", "msiexec.exe"):
        g = re.search(r"\{[0-9A-F\-]{36}\}", args, re.I)
        if g:
            return exe, "/X" + g.group(0)
    return exe, args


def shell_run(exe, args, wait=True):
    """بيشغل أمر عن طريق ShellExecuteEx عشان ويندوز يطلب صلاحيات المسؤول إذا لزم."""
    info = SHELLEXECUTEINFO()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "open"
    info.lpFile = exe
    info.lpParameters = args or None
    info.nShow = 1
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
        err = ctypes.GetLastError()
        if err == 1223:
            raise PermissionError("تم إلغاء طلب صلاحيات المسؤول")
        raise OSError(f"تعذر تشغيل أداة إلغاء التثبيت (رمز {err})")
    if wait and info.hProcess:
        k32 = ctypes.windll.kernel32
        while k32.WaitForSingleObject(info.hProcess, 500) == 0x102:  # WAIT_TIMEOUT
            pass
        k32.CloseHandle(info.hProcess)


class AppsJob(Job):
    def __init__(self):
        super().__init__()
        self.items = []
        self.icons = {}
        self.task = {"phase": "idle"}  # حالة إلغاء التثبيت الحالي
        self.before_hook = None  # بيستدعيه الخادم قبل إلغاء التثبيت (نقطة استعادة)

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._scan)
        return True

    def _scan(self):
        items = list_win32()
        with self.lock:
            self.items = sorted(items, key=lambda x: x["name"].lower())
        self.set(phase="store")
        try:
            items += list_store()
        except Exception:
            pass
        with self.lock:
            self.items = sorted(items, key=lambda x: x["name"].lower())
        self.set(phase="sizes")
        # برامج ما بتسجل حجمها: بنحسبه من مجلد التثبيت
        for it in items:
            self.check()
            if not it["size"] and it["location"]:
                it["size"] = folder_size(it["location"], 0, 3)[0]
        self.set(phase="done", finished=time.time())
        self._icons(items)

    def _icons(self, items):
        todo = [{"i": it["id"], "p": it["icon_src"]} for it in items if it["icon_src"] and it["id"] not in self.icons]
        self.icons.update(extract_icons(todo))

    def get_items(self):
        with self.lock:
            return [{k: v for k, v in it.items() if k not in ("uninstall", "quiet", "icon_src")} | {"icon": it["id"] in self.icons}
                    for it in self.items]

    def find(self, app_id):
        with self.lock:
            return next((x for x in self.items if x["id"] == app_id), None)

    # ---------------------------------------------------- إلغاء التثبيت
    def uninstall(self, app_id):
        app = self.find(app_id)
        if not app:
            raise ValueError("البرنامج غير موجود في القائمة. أعد تحميل القائمة")
        if self.task.get("phase") == "running":
            raise RuntimeError("توجد عملية إلغاء تثبيت قيد التنفيذ")
        self.task = {"phase": "running", "id": app_id, "name": app["name"], "started": time.time()}
        threading.Thread(target=self._uninstall, args=(app,), daemon=True).start()

    def _uninstall(self, app):
        # مجلدات التثبيت بنحسبها قبل الحذف لأنه بعده بتكون الملفات راحت
        self.task["dirs"], self.task["others"] = self._dirs_for(app)
        try:
            if app["kind"] == "store":
                full = app["id"].split("|", 1)[1]
                if not re.fullmatch(r"[\w.\-~]+", full):
                    raise ValueError("اسم حزمة غير صالح")
                run_ps(f"Remove-AppxPackage -Package '{full}'; @{{ok=$?}} | ConvertTo-Json", timeout=300)
                gone = not run_ps(f"@(Get-AppxPackage | ?{{$_.PackageFullName -eq '{full}'}}).Count | ConvertTo-Json")
            else:
                exe, args = msi_fix(*split_command(app["uninstall"]))
                if self.before_hook:
                    self.task["step"] = "restore"
                    try:
                        self.task["rp"] = self.before_hook(app["name"])
                    except Exception:  # noqa: BLE001  ما بنوقف إلغاء التثبيت إذا فشلت النقطة
                        self.task["rp"] = "failed"
                    self.task["step"] = "uninstall"
                shell_run(exe, args)
                # بعض الأدوات بتنسخ حالها وبتكمل بعملية تانية، فبنستنى المفتاح يختفي
                deadline = time.time() + 180
                while key_exists(app["id"]) and time.time() < deadline:
                    time.sleep(2)
                gone = not key_exists(app["id"])
            if not gone:
                self.task.update(phase="kept", finished=time.time())
                return
            self._after_removed(app)
        except Exception as e:  # noqa: BLE001
            self.task.update(phase="error", error=str(e), finished=time.time())

    def _dirs_for(self, app):
        """مجلدات البرنامج، بدون أي مجلد بيشاركه مع برنامج تاني لسا مثبت."""
        with self.lock:
            rest = [x for x in self.items if x["id"] != app["id"] and x["kind"] == "win32"]
        others = set()
        for x in rest:
            others.update(traces.install_dirs(x))
        mine = []
        for d in traces.install_dirs(app):
            nd = norm(d)
            if any(norm(o) == nd or norm(o).startswith(nd + os.sep) or nd.startswith(norm(o) + os.sep) for o in others):
                continue
            mine.append(d)
        return mine, sorted(others)

    def _after_removed(self, app):
        self.task.update(phase="scanning")
        left = []
        if app["kind"] == "win32":
            try:
                left = traces.scan(app, self.task.get("dirs") or [], self.task.get("others") or [])
            except Exception as e:  # noqa: BLE001
                self.task["scan_error"] = str(e)
        with self.lock:
            self.items = [x for x in self.items if x["id"] != app["id"]]
        self.task.update(phase="removed", leftovers=left, size=app["size"], finished=time.time())

    def remove_traces(self, ids, recycle, log):
        left = self.task.get("leftovers") or []
        chosen = [x for x in left if x["id"] in set(ids)]
        done, failed = [], []
        for x in chosen:
            try:
                action, dest = traces.remove(x, recycle)
                log(x["path"] if x["type"] != "run" else x["label"], x["size"], action, dest)
                done.append(x["id"])
            except Exception as e:  # noqa: BLE001
                failed.append({"id": x["id"], "label": x["label"], "error": str(e)})
        self.task["leftovers"] = [x for x in left if x["id"] not in done]
        return done, failed

    def recheck(self):
        """المستخدم سكّر أداة الحذف بعد ما خلصت مهلتنا: بنفحص من جديد."""
        t = self.task
        if t.get("phase") != "kept":
            return
        app = self.find(t["id"])
        if app and app["kind"] == "win32" and not key_exists(app["id"]):
            self._after_removed(app)
