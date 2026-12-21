# -*- coding: utf-8 -*-
"""برامج بدء التشغيل: نفس المصادر والطريقة اللي بيستخدمها مدير المهام بويندوز.

التعطيل ما بيحذف اشي: بنكتب بمفتاح StartupApproved متل مدير المهام بالضبط،
فبيقدر المستخدم يرجعه من بصمة أو من مدير المهام.
"""
import json
import os
import re
import struct
import tempfile
import time

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

from .engine import Job
from .system import as_list, is_admin, run_ps
from .apps import split_command

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
USER_STARTUP = os.path.join(os.environ.get("APPDATA") or "", r"Microsoft\Windows\Start Menu\Programs\Startup")
COMMON_STARTUP = os.path.join(os.environ.get("PROGRAMDATA") or "", r"Microsoft\Windows\Start Menu\Programs\StartUp")


def _sources():
    if winreg is None:
        return []
    HKCU, HKLM = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
    # (معرف، نوع، الخلية، المسار أو المجلد، view، مفتاح الموافقة، يحتاج مسؤول)
    return [
        ("hkcu", "reg", HKCU, RUN, 0, (HKCU, APPROVED + r"\Run"), False),
        ("hklm", "reg", HKLM, RUN, winreg.KEY_WOW64_64KEY, (HKLM, APPROVED + r"\Run"), True),
        ("hklm32", "reg", HKLM, RUN, winreg.KEY_WOW64_32KEY, (HKLM, APPROVED + r"\Run32"), True),
        ("ufold", "folder", None, USER_STARTUP, 0, (HKCU, APPROVED + r"\StartupFolder"), False),
        ("cfold", "folder", None, COMMON_STARTUP, 0, (HKLM, APPROVED + r"\StartupFolder"), True),
    ]


SRC_LABEL = {"hkcu": "السجل (المستخدم الحالي)", "hklm": "السجل (جميع المستخدمين)", "hklm32": "السجل (جميع المستخدمين، 32 بت)",
             "ufold": "مجلد بدء التشغيل", "cfold": "مجلد بدء التشغيل (جميع المستخدمين)"}


def _approved(hive, path, name):
    """True = مفعّل. البايت الأول زوجي (02/06) يعني مفعّل، وفردي (03/07) يعني معطّل."""
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            data = winreg.QueryValueEx(k, name)[0]
        return not (isinstance(data, bytes) and data and data[0] & 1)
    except OSError:
        return True


def list_entries():
    out = []
    for sid, kind, hive, where, view, (ah, apath), admin in _sources():
        if kind == "reg":
            try:
                k = winreg.OpenKey(hive, where, 0, winreg.KEY_READ | view)
            except OSError:
                continue
            with k:
                i = 0
                while True:
                    try:
                        name, cmd, typ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    if not isinstance(cmd, str) or not cmd.strip():
                        continue
                    exe = split_command(cmd)[0]
                    out.append({"id": f"{sid}|{name}", "src": sid, "name": name, "cmd": cmd, "target": exe,
                                "enabled": _approved(ah, apath, name), "admin": admin})
        else:
            if not os.path.isdir(where):
                continue
            for f in sorted(os.listdir(where)):
                if f.lower() == "desktop.ini":
                    continue
                p = os.path.join(where, f)
                if os.path.isfile(p):
                    out.append({"id": f"{sid}|{f}", "src": sid, "name": os.path.splitext(f)[0], "cmd": p, "target": p,
                                "enabled": _approved(ah, apath, f), "admin": admin})
    for e in out:
        e["where"] = SRC_LABEL[e["src"]]
    return out


INFO_PS = r"""
$list = Get-Content -Raw -Encoding UTF8 '%s' | ConvertFrom-Json
$sh = New-Object -ComObject WScript.Shell
$res=@{}
foreach($it in $list){ try {
  $p=$it.p; if($p -like '*.lnk'){ $p=$sh.CreateShortcut($p).TargetPath }
  $p=[Environment]::ExpandEnvironmentVariables($p)
  if(Test-Path -LiteralPath $p -PathType Leaf){ $v=(Get-Item -LiteralPath $p).VersionInfo
    $res[$it.i]=@{ path=$p; company=$v.CompanyName; desc=$v.FileDescription; exists=$true; size=(Get-Item -LiteralPath $p).Length } }
  else { $res[$it.i]=@{ path=$p; exists=$false } } } catch {} }
$res | ConvertTo-Json -Compress
"""


class StartupJob(Job):
    def __init__(self):
        super().__init__()
        self.items = []
        self.icons = {}

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._scan)
        return True

    def _scan(self):
        items = list_entries()
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump([{"i": e["id"], "p": e["target"]} for e in items], f, ensure_ascii=False)
        try:
            info = run_ps(INFO_PS % path.replace("'", "''"), timeout=60) or {}
        finally:
            os.remove(path)
        for e in items:
            d = info.get(e["id"]) or {}
            e["path"] = d.get("path") or e["target"]
            e["company"] = (d.get("company") or "").strip()
            e["desc"] = (d.get("desc") or "").strip()
            e["missing"] = d.get("exists") is False
        items.sort(key=lambda x: (not x["enabled"], x["name"].lower()))
        with self.lock:
            self.items = items
        # أيقونة كل برنامج من ملفه نفسه
        from .apps import extract_icons
        todo = [{"i": e["id"], "p": e["path"]} for e in items
                if not e["missing"] and e["id"] not in self.icons and os.path.isfile(e["path"] or "")]
        try:
            self.icons.update(extract_icons(todo))
        except Exception:
            pass
        self.set(phase="done", finished=time.time())

    def get_items(self):
        with self.lock:
            return [dict(x, icon=x["id"] in self.icons) for x in self.items]

    def toggle(self, eid, enable):
        with self.lock:
            e = next((x for x in self.items if x["id"] == eid), None)
        if not e:
            raise ValueError("العنصر غير موجود. أعد تحميل القائمة")
        if e["admin"] and not is_admin():
            raise PermissionError("يتطلب تغيير هذا العنصر صلاحيات المسؤول")
        src = next(s for s in _sources() if s[0] == e["src"])
        ah, apath = src[5]
        value = e["id"].split("|", 1)[1]
        if enable:
            data = b"\x02" + b"\x00" * 11
        else:  # 03 + وقت التعطيل (FILETIME) متل مدير المهام
            ft = int((time.time() + 11644473600) * 10_000_000)
            data = b"\x03\x00\x00\x00" + struct.pack("<Q", ft)
        with winreg.CreateKeyEx(ah, apath, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
            winreg.SetValueEx(k, value, 0, winreg.REG_BINARY, data)
        with self.lock:
            e["enabled"] = bool(enable)
        return e
