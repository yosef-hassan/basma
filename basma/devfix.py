"""إصلاح الأجهزة اللي فيها مشكلة.

لكل جهاز بنحاول نلاقي بمخزن التعريفات (C:\\Windows\\INF\\oem*.inf) نسخة تانية من نفس
التعريف بتطابق إصدار تعريف الجهاز الأب. هاد بيحل حالات متل Intel Smart Sound لما
Windows Update بيحدّث جزء من التعريفات وبيترك الباقي. إذا ما في، بنعرض إعادة تشغيل الجهاز.
"""
import glob
import os
import re

from .elevate import run_admin_ps
from .maint import RP_PREFIX
from .system import as_list, run_ps

WINDIR = os.environ.get("WINDIR", r"C:\Windows")
INF_DIR = os.path.join(WINDIR, "INF")

PROPS_PS = r"""
$ids = @(%s)
@($ids | ForEach-Object {
  $id = $_
  $k = @('DEVPKEY_Device_DriverInfPath','DEVPKEY_Device_DriverVersion','DEVPKEY_Device_Parent','DEVPKEY_Device_HardwareIds','DEVPKEY_Device_CompatibleIds')
  $p = @{}; Get-PnpDeviceProperty -InstanceId $id -KeyName $k | ForEach-Object { $p[$_.KeyName] = $_.Data }
  $pv = $null
  if ($p['DEVPKEY_Device_Parent']) { $pv = (Get-PnpDeviceProperty -InstanceId $p['DEVPKEY_Device_Parent'] -KeyName DEVPKEY_Device_DriverVersion).Data }
  [pscustomobject]@{ id=$id; inf=$p['DEVPKEY_Device_DriverInfPath']; ver=$p['DEVPKEY_Device_DriverVersion']; parent_ver=$pv; hw=@($p['DEVPKEY_Device_HardwareIds']) + @($p['DEVPKEY_Device_CompatibleIds']) }
}) | ConvertTo-Json -Depth 4 -Compress
"""


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def _read_inf(path):
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return ""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "ignore")
    return raw.decode("utf-8-sig", "ignore") if raw[:3] == b"\xef\xbb\xbf" else raw.decode("latin-1")


def _inf_head(text):
    """بيرجع (class, catalog, version) من قسم [Version]."""
    def val(key):
        m = re.search(r"^\s*" + key + r"\s*=\s*([^;\r\n]+)", text, re.I | re.M)
        return m.group(1).strip().strip('"').lower() if m else ""
    ver = ""
    m = re.search(r"^\s*DriverVer\s*=\s*[^,\r\n]*,\s*([\d.]+)", text, re.I | re.M)
    if m:
        ver = m.group(1)
    cat = val(r"CatalogFile(?:\.NTamd64)?") or val("CatalogFile")
    return val("Class"), cat, ver


def _v(s):
    """"10.29.00.5152" و "10.29.0.5152" نفس الإصدار."""
    try:
        return tuple(int(x) for x in str(s or "").split(".") if x != "")
    except ValueError:
        return ()


def analyze(problems):
    """بيضيف لكل مشكلة حقل fix: {"kind": "driver"|"restart", ...}."""
    ids = [p["id"] for p in problems if p.get("id")]
    if not ids:
        return
    raw = as_list(run_ps(PROPS_PS % ",".join(_ps_quote(i) for i in ids), timeout=60))
    props = {r.get("id"): r for r in raw if isinstance(r, dict)}
    store = None
    for p in problems:
        info = props.get(p.get("id")) or {}
        p["fix"] = {"kind": "restart"}
        if p.get("missing") or not info.get("inf") or not info.get("parent_ver"):
            continue
        if store is None:
            store = {}
            for f in glob.glob(os.path.join(INF_DIR, "oem*.inf")):
                t = _read_inf(f)
                store[os.path.basename(f).lower()] = (t.lower(), _inf_head(t))
        cur = store.get(str(info["inf"]).lower())
        if not cur:
            continue
        _, (cls, cat, _) = cur
        hw = [h.lower() for h in as_list(info.get("hw")) if h]
        if not cat or not hw:
            continue
        for name, (text, (c2, cat2, ver2)) in store.items():
            if name == str(info["inf"]).lower() or c2 != cls or cat2 != cat:
                continue
            if not _v(ver2) or _v(ver2) != _v(info.get("parent_ver")) or _v(ver2) == _v(info.get("ver")):
                continue
            match = next((h for h in hw if h in text), None)
            if not match:
                continue
            ids_all = [h for h in as_list(info.get("hw")) if h]
            first = next(h for h in ids_all if h.lower() == match)
            p["fix"] = {"kind": "driver", "inf": name, "ver": ".".join(map(str, _v(ver2))), "cur": info.get("ver"),
                        "hw": [first] + [h for h in ids_all if h != first]}
            break


DRIVER_PS = RP_PREFIX + r"""
$sig = '[DllImport("newdev.dll", SetLastError=true, CharSet=CharSet.Unicode)] public static extern bool UpdateDriverForPlugAndPlayDevices(IntPtr hwnd, string hwid, string inf, uint flags, out bool reboot);'
$t = Add-Type -MemberDefinition $sig -Name ND -Namespace BasmaFix -PassThru
$inf = Join-Path $env:WINDIR ('INF\' + $P.inf)
$ok = $false; $reboot = $false; $err = 0
foreach ($h in $P.hw) {
  $ok = $t::UpdateDriverForPlugAndPlayDevices([IntPtr]::Zero, $h, $inf, 1, [ref]$reboot)
  $err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
  if ($ok) { break }
}
Start-Sleep -Seconds 2
$st = (Get-PnpDevice -InstanceId $P.id).Status
Done @{ ok = $ok; reboot = $reboot; err = $err; status = [string]$st; rp = $RP }
"""

RESTART_PS = RP_PREFIX + r"""
Disable-PnpDevice -InstanceId $P.id -Confirm:$false
Start-Sleep -Seconds 2
Enable-PnpDevice -InstanceId $P.id -Confirm:$false
Start-Sleep -Seconds 2
$st = (Get-PnpDevice -InstanceId $P.id).Status
Done @{ ok = $true; status = [string]$st; rp = $RP }
"""


def apply_fix(dev, rp=None):
    """dev: عنصر من problems فيه id و fix. بيرجع {ok, status, reboot, msg}."""
    fx = dev.get("fix") or {}
    if fx.get("kind") == "driver":
        r = run_admin_ps(DRIVER_PS, {"id": dev["id"], "inf": fx["inf"], "hw": fx["hw"], "rp": rp})
        if not r.get("ok"):
            raise RuntimeError(r.get("error") or f"تعذر تثبيت برنامج التشغيل (رمز {r.get('err')})")
    else:
        r = run_admin_ps(RESTART_PS, {"id": dev["id"], "rp": rp})
        if not r.get("ok"):
            raise RuntimeError(r.get("error") or "تعذرت إعادة تشغيل الجهاز")
    working = str(r.get("status", "")).upper() == "OK"
    if r.get("reboot"):
        msg = "تم تثبيت برنامج التشغيل. يلزم إعادة تشغيل الجهاز لإكمال الإصلاح"
    elif working:
        msg = "تم إصلاح الجهاز ويعمل الآن بشكل صحيح"
    else:
        msg = "تم تنفيذ الإجراء، لكن الجهاز ما زال لا يعمل. قد يلزم إعادة تشغيل الكمبيوتر أو تثبيت برنامج التشغيل من موقع الشركة المصنعة"
    return {"ok": True, "working": working, "reboot": bool(r.get("reboot")), "msg": msg, "rp": r.get("rp")}
