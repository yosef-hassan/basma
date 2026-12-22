# -*- coding: utf-8 -*-
"""درع الفدية: واجهة سهلة لحماية المجلدات الموجودة بـ Microsoft Defender."""
import os
import sys
import threading
import time

from .camwatch import exe_name
from .elevate import run_admin_ps
from .netmon import _devices, dos_path
from .system import run_ps

READ_PS = r"""
$o = @{ ok = $false }
try { $m = Get-MpPreference -ErrorAction Stop; $s = Get-MpComputerStatus -ErrorAction Stop
  $o = @{ ok = $true; mode = [int]$m.EnableControlledFolderAccess; running = [string]$s.AMRunningMode; rt = [bool]$s.RealTimeProtectionEnabled } } catch {}
$o.ev = @(Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Defender/Operational';Id=1123,1127;StartTime=(Get-Date).AddDays(-30)} -MaxEvents 400 -ErrorAction SilentlyContinue | ForEach-Object {
  $x = ([xml]$_.ToXml()).Event.EventData.Data; $h = @{}; foreach ($d in $x) { $h[$d.Name] = $d.'#text' }
  @{ t = [int64]([DateTimeOffset]$_.TimeCreated).ToUnixTimeSeconds(); p = $h['Process Name']; f = $h['Path']; id = $_.Id } })
$o | ConvertTo-Json -Depth 4 -Compress
"""
DO_PS = r"""
switch ($P.act) {
  'on' { Set-MpPreference -EnableControlledFolderAccess Enabled }
  'off' { Set-MpPreference -EnableControlledFolderAccess Disabled }
  'allow' { Add-MpPreference -ControlledFolderAccessAllowedApplications $P.path }
  'unallow' { Remove-MpPreference -ControlledFolderAccessAllowedApplications $P.path }
  'protect' { Add-MpPreference -ControlledFolderAccessProtectedFolders $P.path }
  'unprotect' { Remove-MpPreference -ControlledFolderAccessProtectedFolders $P.path }
}
$m = Get-MpPreference
Done @{ ok = $true; mode = [int]$m.EnableControlledFolderAccess; apps = @($m.ControlledFolderAccessAllowedApplications); folders = @($m.ControlledFolderAccessProtectedFolders); def = @($m.ControlledFolderAccessDefaultProtectedFolders) }
"""
# السماح لهدول بيعني السماح لأي سكربت، فبنحذّر
HOSTS = {"powershell.exe", "pwsh.exe", "cmd.exe", "wscript.exe", "cscript.exe", "mshta.exe", "python.exe", "pythonw.exe", "node.exe", "java.exe", "javaw.exe",
         "rundll32.exe", "bash.exe", "sh.exe", "explorer.exe", "svchost.exe", "dllhost.exe", "msiexec.exe"}
ACTS = {"view", "on", "off", "allow", "unallow", "protect", "unprotect"}


def _arr(v):
    return [str(x) for x in (v if isinstance(v, list) else [v] if v else []) if x and not str(x).startswith("N/A")]


def group(rows, dev):
    """المحاولات الممنوعة مجمّعة حسب البرنامج."""
    out = {}
    for r in rows:
        p = dos_path(r.get("p") or "", dev)
        if not p:
            continue
        k = os.path.normcase(p)
        f = os.path.expandvars((r.get("f") or "").replace("%userprofile%", os.path.expanduser("~")))
        e = out.setdefault(k, {"path": p, "n": 0, "last": 0, "folders": []})
        e["n"] += 1
        e["last"] = max(e["last"], r.get("t") or 0)
        d = dos_path(f, dev).rstrip("\\")
        if d and d not in e["folders"] and len(e["folders"]) < 5:
            e["folders"].append(d)
    for e in out.values():
        e.update(name=exe_name(e["path"]) if os.path.isfile(e["path"]) else os.path.basename(e["path"]), missing=not os.path.isfile(e["path"]),
                 host=os.path.basename(e["path"]).lower() in HOSTS)
    return sorted(out.values(), key=lambda e: -e["last"])


class Ransom:
    def __init__(self, store, reader=None, admin=run_admin_ps):
        self.store, self.admin = store, admin
        self.reader = reader or (lambda: run_ps(READ_PS, 60))
        self.data, self.ts, self.job = None, 0, None

    def refresh(self, force=False):
        if self.job and self.job.is_alive() or (not force and self.data and time.time() - self.ts < 30):
            return
        self.job = threading.Thread(target=self._read, daemon=True)
        self.job.start()

    def _read(self):
        r = self.reader() or {}
        ev = r.get("ev") or []
        self.data = {"ok": bool(r.get("ok")), "mode": r.get("mode"), "active": r.get("running") == "Normal" and bool(r.get("rt")),
                     "events": group(ev if isinstance(ev, list) else [ev], _devices())}
        self.ts = time.time()

    def lists(self):
        return self.store.get("cfa_lists")

    def state(self):
        self.refresh()
        L = self.lists() or {}
        apps = {os.path.normcase(a) for a in L.get("apps", [])}
        me = sys.executable if getattr(sys, "frozen", False) else None
        d = self.data
        ev = [{**e, "allowed": os.path.normcase(e["path"]) in apps, "me": bool(me) and os.path.normcase(e["path"]) == os.path.normcase(me)} for e in (d or {}).get("events", [])]
        return {"ready": d is not None, **({k: d[k] for k in ("ok", "mode", "active")} if d else {}), "events": ev[:60], "lists": self.lists(), "busy": bool(self.job and self.job.is_alive())}

    def do(self, act, path=None):
        if act not in ACTS:
            raise ValueError("إجراء غير معروف")
        if act in ("allow", "unallow", "protect", "unprotect"):
            path = os.path.abspath(str(path or "").strip().strip('"')) if path else ""
            if act == "allow" and not (os.path.isfile(path) and path.lower().endswith((".exe", ".com"))):
                raise ValueError("اختر ملف برنامج موجوداً بامتداد exe")
            if act == "protect" and (not os.path.isdir(path) or len(path) <= 3):
                raise ValueError("اختر مجلداً موجوداً، وليس قرصاً كاملاً")
        r = self.admin(DO_PS, {"act": act, "path": path}, timeout=120) or {}
        if not r.get("ok"):
            raise RuntimeError("تعذّر تغيير الحماية: " + (r.get("error") or ""))
        L = {"apps": _arr(r.get("apps")), "folders": _arr(r.get("folders")), "def": _arr(r.get("def")), "ts": time.time()}
        self.store.set("cfa_lists", L)
        if self.data:
            self.data["mode"] = r.get("mode")
        have = {"allow": ("apps", True), "unallow": ("apps", False), "protect": ("folders", True), "unprotect": ("folders", False)}.get(act)
        good = {"on": r.get("mode") == 1, "off": r.get("mode") == 0}.get(act, True)
        if have:
            good = (os.path.normcase(path) in {os.path.normcase(x) for x in L[have[0]]}) == have[1]
        if not good:
            raise RuntimeError("لم يطبّق ويندوز التغيير. قد تكون الحماية مُدارة من جهة أخرى")
