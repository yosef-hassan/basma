"""صيانة النظام: نقاط الاستعادة، وإصلاح ملفات ويندوز (DISM و SFC).

كل الأوامر هون بدها صلاحيات المسؤول، فبتشتغل عن طريق elevate.run_admin_ps
(طلب موافقة واحد لكل عملية).
"""
import json
import os
import re
import subprocess
import tempfile
import threading
import time

from .elevate import run_admin_ps
from .engine import Job

# دوال PowerShell مشتركة: إنشاء نقطة استعادة وقراءة النقاط ومساحة التخزين
RP_FUNCS = r"""
function New-BasmaRP($d) {
  $k = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore'
  $old = (Get-ItemProperty $k -Name SystemRestorePointCreationFrequency -ErrorAction SilentlyContinue).SystemRestorePointCreationFrequency
  # ويندوز بيسمح بنقطة وحدة كل 24 ساعة، فبنلغي الحد مؤقتاً وبنرجعه
  Set-ItemProperty $k -Name SystemRestorePointCreationFrequency -Value 0 -Type DWord
  try { Checkpoint-Computer -Description $d -RestorePointType MODIFY_SETTINGS -ErrorAction Stop; $r = 'ok' }
  catch { $r = $_.Exception.Message }
  finally {
    if ($null -eq $old) { Remove-ItemProperty $k -Name SystemRestorePointCreationFrequency -ErrorAction SilentlyContinue }
    else { Set-ItemProperty $k -Name SystemRestorePointCreationFrequency -Value $old -Type DWord }
  }
  $r
}
function Get-BasmaRPInfo {
  $pts = @(Get-ComputerRestorePoint -ErrorAction SilentlyContinue | Sort-Object SequenceNumber -Descending | ForEach-Object {
    @{ seq = [int]$_.SequenceNumber; desc = [string]$_.Description; type = [int]$_.RestorePointType;
       time = ([Management.ManagementDateTimeConverter]::ToDateTime($_.CreationTime)).ToString('yyyy-MM-dd HH:mm') } })
  $vol = (Get-CimInstance Win32_Volume -Filter "DriveLetter='C:'").DeviceID
  $st = Get-CimInstance Win32_ShadowStorage | Where-Object { $_.Volume.DeviceID -eq $vol } | Select-Object -First 1
  $en = $false
  try { $en = [bool](Get-CimInstance -Namespace root/default -ClassName SystemRestoreConfig -ErrorAction Stop | Where-Object { $_ }) } catch {}
  $cfg = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SPP\Clients' -ErrorAction SilentlyContinue
  $prot = $false
  if ($cfg) { $v = $cfg.'{09F7EDC5-294E-4180-AF6A-FB0E6A0E9513}'; if ($v -and (($v -join ' ') -match [regex]::Escape(($vol -replace '\\$','')))) { $prot = $true } }
  @{ points = $pts; enabled = $prot; used = $(if ($st) { [int64]$st.UsedSpace } else { 0 }); max = $(if ($st) { [int64]$st.MaxSpace } else { 0 }) }
}
"""

INFO_PS = RP_FUNCS + r"""
$i = Get-BasmaRPInfo
Done @{ ok = $true; info = $i }
"""

CREATE_PS = RP_FUNCS + r"""
if ($P.enable) { Enable-ComputerRestore -Drive "$env:SystemDrive\" }
$r = New-BasmaRP $P.desc
$i = Get-BasmaRPInfo
Done @{ ok = ($r -eq 'ok'); error = $(if ($r -ne 'ok') { $r } else { $null }); info = $i }
"""


class Restore:
    """حالة نقاط الاستعادة. القراءة بدها مسؤول، فبنحتفظ بآخر نتيجة لحد ما تتحدث."""

    def __init__(self, store):
        self.store = store
        self.info = None
        self.busy = None  # "load" | "create"
        self.lock = threading.Lock()

    def state(self):
        last = self.store.get("rp_last") or {}
        return {"info": self.info, "busy": self.busy, "last": last,
                "auto": self.store.settings().get("auto_restore", True)}

    def _run(self, kind, body, params=None):
        with self.lock:
            if self.busy:
                raise RuntimeError("توجد عملية قيد التنفيذ على نقاط الاستعادة")
            self.busy = kind
        try:
            r = run_admin_ps(body, params, timeout=600)
        finally:
            self.busy = None
        if r.get("info"):
            self.info = _clean_info(r["info"])
        return r

    def load(self):
        r = self._run("load", INFO_PS)
        if not r.get("ok"):
            raise RuntimeError(r.get("error") or "تعذرت قراءة نقاط الاستعادة")
        return self.info

    def create(self, desc, enable=False):
        r = self._run("create", CREATE_PS, {"desc": desc[:200], "enable": bool(enable)})
        if not r.get("ok"):
            raise RuntimeError(_rp_error(r.get("error")))
        self.store.set("rp_last", {"time": time.time(), "desc": desc})
        return self.info

    def auto_desc(self, what):
        """بيرجع وصف النقطة إذا لازم تنعمل نقطة تلقائية قبل الإجراء، وإلا None.
        ما بنعمل أكتر من نقطة وحدة كل ساعة عشان ما نعبي مساحة الحماية."""
        if not self.store.settings().get("auto_restore", True):
            return None
        last = self.store.get("rp_last") or {}
        if time.time() - (last.get("time") or 0) < 3600:
            return None
        return f"بصمة: قبل {what}"

    def mark_auto(self, desc, result):
        if result == "ok":
            self.store.set("rp_last", {"time": time.time(), "desc": desc})
            self.info = None  # القائمة تغيرت

    @staticmethod
    def open_wizard():
        subprocess.Popen(["rstrui.exe"], creationflags=0x08000000)


def _rp_error(msg):
    m = str(msg or "")
    if "disabled" in m.lower() or "0x81000106" in m.lower() or "service cannot be started" in m.lower():
        return "حماية النظام متوقفة على القرص C:. فعّلها ثم أعد المحاولة"
    return "تعذر إنشاء نقطة الاستعادة" + (f": {m}" if m else "")


def _clean_info(i):
    pts = i.get("points") or []
    if isinstance(pts, dict):
        pts = [pts]
    return {"points": pts, "enabled": bool(i.get("enabled")) or bool(pts), "used": i.get("used") or 0, "max": i.get("max") or 0}


# جزء بينحط بأول سكربتات المسؤول التانية لما بدنا نقطة تلقائية قبلها
RP_PREFIX = RP_FUNCS + r"""
$RP = $null
if ($P.rp) { $RP = New-BasmaRP $P.rp }
"""


# ==================================================================== إصلاح النظام
REPAIR_PS = RP_PREFIX + r"""
function St($o) { $o | ConvertTo-Json -Compress | Set-Content -LiteralPath $P.prog -Encoding UTF8 }
$res = @{ rp = $RP }
# 1) فحص سلامة مخزن المكونات
St @{ step = 1 }
cmd /c "dism.exe /Online /Cleanup-Image /CheckHealth /English > `"$($P.out1)`" 2>&1"
$t1 = Get-Content -LiteralPath $P.out1 -Raw
$res.dism = if ($t1 -match 'No component store corruption') { 'ok' } elseif ($t1 -match 'not repairable') { 'bad' } elseif ($t1 -match 'repairable') { 'repairable' } else { 'unknown' }
# 2) فحص ملفات النظام
St @{ step = 2 }
$cbs = Join-Path $env:WINDIR 'Logs\CBS\CBS.log'
$pos = 0; if (Test-Path $cbs) { $pos = (Get-Item $cbs).Length }
cmd /c "sfc.exe /scannow > `"$($P.out2)`" 2>&1"
$tail = ''
try {
  $fs = [IO.File]::Open($cbs, 'Open', 'Read', 'ReadWrite')
  if ($fs.Length -ge $pos) { [void]$fs.Seek($pos, 'Begin') }
  $tail = (New-Object IO.StreamReader($fs)).ReadToEnd(); $fs.Close()
} catch {}
$res.sfc_repaired = ([regex]::Matches($tail, '\[SR\] Repairing corrupted file')).Count
$res.sfc_cant = ([regex]::Matches($tail, '\[SR\] Cannot repair member file')).Count
$res.sfc_ran = ($tail -match '\[SR\]')
# 3) إصلاح صورة النظام عند الحاجة، وبعدها إعادة فحص الملفات
$res.restore = 'skipped'
if ($res.dism -eq 'repairable' -or $res.sfc_cant -gt 0) {
  St @{ step = 3 }
  cmd /c "dism.exe /Online /Cleanup-Image /RestoreHealth /English > `"$($P.out3)`" 2>&1"
  $t3 = Get-Content -LiteralPath $P.out3 -Raw
  $res.restore = if ($t3 -match 'restore operation completed successfully|operation completed successfully') { 'ok' } else { 'failed' }
  if ($res.restore -eq 'ok' -and $res.sfc_cant -gt 0) {
    St @{ step = 4 }
    $pos = (Get-Item $cbs).Length
    cmd /c "sfc.exe /scannow > `"$($P.out2)`" 2>&1"
    try { $fs = [IO.File]::Open($cbs, 'Open', 'Read', 'ReadWrite'); [void]$fs.Seek($pos, 'Begin'); $tail = (New-Object IO.StreamReader($fs)).ReadToEnd(); $fs.Close() } catch {}
    $res.sfc_repaired += ([regex]::Matches($tail, '\[SR\] Repairing corrupted file')).Count
    $res.sfc_cant = ([regex]::Matches($tail, '\[SR\] Cannot repair member file')).Count
  }
}
$res.ok = $true
Done $res
"""


def _pct(path, utf16=False):
    """آخر نسبة مئوية مكتوبة بملف المخرجات (DISM بيكتب ASCII و SFC بيكتب UTF-16)."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    txt = raw.decode("utf-16-le", "ignore") if utf16 or raw[:2] == b"\xff\xfe" or b"\x00" in raw[:200] else raw.decode("latin-1")
    m = re.findall(r"(\d{1,3}(?:\.\d)?)\s*%", txt)
    return min(100.0, float(m[-1])) if m else None


class RepairJob(Job):
    def __init__(self, store, restore):
        super().__init__()
        self.store = store
        self.restore = restore

    def state(self):
        st = self.get()
        st["last"] = self.store.get("repair_last")
        return st

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "running", "step": 0, "pct": None, "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._run)
        return True

    def _run(self):
        tag = str(int(time.time()))
        d = tempfile.gettempdir()
        files = {k: os.path.join(d, f"basma-repair-{tag}-{k}.txt") for k in ("prog", "out1", "out2", "out3")}
        rp = self.restore.auto_desc("إصلاح ملفات النظام")
        result = {}
        done = threading.Event()

        def work():
            try:
                result.update(run_admin_ps(REPAIR_PS, dict(files, rp=rp), timeout=4 * 3600))
            except Exception as e:  # noqa: BLE001
                result.update(ok=False, error=str(e), cancelled=isinstance(e, PermissionError))
            done.set()

        threading.Thread(target=work, daemon=True).start()
        while not done.wait(1.0):
            try:
                with open(files["prog"], encoding="utf-8-sig") as f:
                    step = int(json.load(f).get("step", 0))
            except (OSError, ValueError):
                step = self.status.get("step", 0)
            src = {1: ("out1", False), 2: ("out2", True), 3: ("out3", False), 4: ("out2", True)}.get(step)
            self.set(step=step, pct=_pct(files[src[0]], src[1]) if src else None)
        for p in files.values():
            try:
                os.remove(p)
            except OSError:
                pass
        if not result.get("ok"):
            msg = result.get("error") or "تعذر إكمال الإصلاح"
            self.set(phase="error" if not result.get("cancelled") else "idle", error=msg, finished=time.time())
            return
        if rp:
            self.restore.mark_auto(rp, result.get("rp"))
        summary = _summary(result)
        self.store.set("repair_last", summary)
        self.set(phase="done", result=summary, finished=time.time())


def _summary(r):
    rep, cant = int(r.get("sfc_repaired") or 0), int(r.get("sfc_cant") or 0)
    dism, restore = r.get("dism"), r.get("restore")
    if cant:
        state, msg = "bad", f"تعذّر إصلاح {cant} من ملفات النظام. قد يلزم إعادة تعيين ويندوز أو إصلاحه بالترقية الموضعية"
    elif rep or restore == "ok":
        state, msg = "fixed", (f"تم إصلاح {rep} من ملفات النظام التالفة" if rep else "تم إصلاح صورة النظام") + ". يُنصح بإعادة تشغيل الجهاز"
    elif dism == "bad":
        state, msg = "bad", "مخزن مكونات ويندوز تالف ولا يمكن إصلاحه تلقائياً"
    else:
        state, msg = "ok", "لم يُعثر على أي ملفات تالفة، وملفات النظام سليمة"
    return {"time": time.strftime("%Y-%m-%d %H:%M"), "state": state, "msg": msg, "dism": dism, "restore": restore,
            "repaired": rep, "cant": cant, "rp": r.get("rp")}
