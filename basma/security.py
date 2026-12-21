# -*- coding: utf-8 -*-
"""الأمان: حالة Microsoft Defender والجدار الناري وإعدادات الحماية، والفحص، وسجل التهديدات.

بصمة بيقوّي الحماية بس: ما في ولا خيار بيعطّل اشي من حماية ويندوز.
"""
import os
import subprocess
import threading
import time
from datetime import datetime

from .engine import Job
from .system import CREATE_NO_WINDOW, as_list, is_admin, run_ps

MPCMD = os.path.join(os.environ.get("ProgramFiles") or r"C:\Program Files", r"Windows Defender\MpCmdRun.exe")

SEC_PS = r"""
$o=@{}
try { $s=Get-MpComputerStatus; $o.mp=@{ svc=$s.AMServiceEnabled; av=$s.AntivirusEnabled; rtp=$s.RealTimeProtectionEnabled; bm=$s.BehaviorMonitorEnabled;
  tamper=$s.IsTamperProtected; sigage=$s.AntivirusSignatureAge; sigdate=$s.AntivirusSignatureLastUpdated.ToString('yyyy-MM-dd HH:mm');
  sigver=$s.AntivirusSignatureVersion; qage=$s.QuickScanAge; fage=$s.FullScanAge; qend=$(if($s.QuickScanEndTime){$s.QuickScanEndTime.ToString('yyyy-MM-dd HH:mm')}) } } catch {}
try { $p=Get-MpPreference; $o.pref=@{ pua=[int]$p.PUAProtection; cfa=[int]$p.EnableControlledFolderAccess; net=[int]$p.EnableNetworkProtection } } catch {}
$o.fw=@(Get-NetFirewallProfile | %{ @{ name=[string]$_.Name; on=[bool]($_.Enabled -eq 'True' -or $_.Enabled -eq 1) } })
$o.av=@(Get-CimInstance -Namespace root/SecurityCenter2 AntiVirusProduct | %{ @{ name=$_.displayName; state=$_.productState } })
$k=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'
$o.uac=@{ lua=$k.EnableLUA; prompt=$k.ConsentPromptBehaviorAdmin }
$o.smart=(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer').SmartScreenEnabled
$h=Get-HotFix | ?{ $_.InstalledOn } | Sort-Object InstalledOn -Descending | Select-Object -First 1
if($h){ $o.hotfix=@{ id=$h.HotFixID; date=$h.InstalledOn.ToString('yyyy-MM-dd') } }
$names=@{}; Get-MpThreat | %{ $names[[string]$_.ThreatID]=@{ n=$_.ThreatName; sev=[int]$_.SeverityID } }
$o.threats=@(Get-MpThreatDetection | Sort-Object LastThreatStatusChangeTime -Descending | Select-Object -First 60 | %{
  $t=$names[[string]$_.ThreatID]; $r=[string]@($_.Resources)[0]; $f=$r -replace '^file:_',''
  @{ name=$(if($t){$t.n}else{'غير معروف'}); sev=$(if($t){$t.sev}else{0}); status=[int]$_.ThreatStatusID; ok=[bool]$_.ActionSuccess;
    time=$_.InitialDetectionTime.ToString('yyyy-MM-dd HH:mm'); res=$r;
    exists=$(if($r -like 'file:_*'){ Test-Path -LiteralPath $f }else{ $true }) } })
$o | ConvertTo-Json -Depth 4 -Compress
"""

SEV = {0: "غير معروف", 1: "منخفضة", 2: "متوسطة", 4: "عالية", 5: "حرجة"}
THREAT_STATUS = {1: "تم اكتشافه", 2: "تم تنظيفه", 3: "في العزل", 4: "تمت إزالته", 5: "مسموح به", 6: "محظور",
                 102: "فشل التنظيف", 103: "فشل العزل", 104: "فشلت الإزالة", 105: "فشل السماح", 106: "مهجور", 107: "فشل الحظر"}
OPEN_STATUS = (1, 102, 103, 104, 107)
OPEN = {  # صفحات إعدادات ويندوز الرسمية
    "security": "windowsdefender:", "virus": "windowsdefender://threat", "tamper": "windowsdefender://threatsettings",
    "ransom": "windowsdefender://ransomwareprotection", "firewall": "windowsdefender://network",
    "smartscreen": "windowsdefender://appbrowser", "update": "ms-settings:windowsupdate", "history": "windowsdefender://history",
}


def _days(date_str):
    try:
        return (datetime.now() - datetime.strptime(date_str[:10], "%Y-%m-%d")).days
    except (TypeError, ValueError):
        return None


def build(raw):
    raw = raw or {}
    mp, pref = raw.get("mp") or {}, raw.get("pref") or {}
    checks = []

    def add(key, title, state, detail, fix=None, fix_label=None, admin=False):
        checks.append({"key": key, "title": title, "state": state, "detail": detail, "fix": fix, "fix_label": fix_label, "admin": admin})

    others = [a["name"] for a in as_list(raw.get("av")) if a and a.get("name") and "defender" not in a["name"].lower()]
    if mp:
        if not mp.get("av") or not mp.get("rtp"):
            if others:
                add("rtp", "الحماية في الوقت الحقيقي", "good", f"تتولى الحماية {others[0]}")
            else:
                add("rtp", "الحماية في الوقت الحقيقي", "bad", "متوقفة. الجهاز غير محمي من البرامج الضارة حالياً", "rtp", "تشغيل", True)
        else:
            add("rtp", "الحماية في الوقت الحقيقي", "good", "مفعّلة وتراقب الملفات باستمرار")
        age = mp.get("sigage")
        if age is not None:
            st = "good" if age <= 2 else "warn" if age <= 7 else "bad"
            add("sig", "تعريفات الفيروسات", st, f"آخر تحديث {mp.get('sigdate', '')}" + ("" if st == "good" else f"، قبل {age} يوم"),
                None if st == "good" else "update", "تحديث الآن")
        q = mp.get("qage")
        if q is None or q > 4000:
            add("scan", "آخر فحص", "warn", "لم يُجرَ أي فحص بعد", "quick", "فحص سريع")
        else:
            add("scan", "آخر فحص", "good" if q <= 7 else "warn", f"آخر فحص سريع {mp.get('qend', '')}" + (f"، قبل {q} يوم" if q else ""),
                None if q <= 7 else "quick", "فحص سريع")
        add("tamper", "الحماية من العبث", "good" if mp.get("tamper") else "warn",
            "تمنع البرامج الضارة من تعطيل Defender" if mp.get("tamper") else "متوقفة، فيمكن لبرنامج ضار تعطيل الحماية",
            None if mp.get("tamper") else "open:tamper", "فتح الإعداد")
    elif others:
        add("rtp", "برنامج مكافحة الفيروسات", "good", f"يحمي الجهاز {others[0]}")
    else:
        add("rtp", "برنامج مكافحة الفيروسات", "bad", "لم يُعثر على أي برنامج حماية يعمل", "open:security", "فتح أمان ويندوز")
    if pref:
        pua = pref.get("pua")
        add("pua", "حظر التطبيقات غير المرغوب فيها", "good" if pua == 1 else "warn",
            "مفعّل، ويحظر البرامج المرفقة بالإعلانات وأدوات التعدين" if pua == 1 else
            ("في وضع المراقبة فقط، يسجّل دون أن يحظر" if pua == 2 else "متوقف، فقد تُثبَّت برامج إعلانية مع برامج أخرى"),
            None if pua == 1 else "pua", "تفعيل", True)
        add("cfa", "الحماية من برامج الفدية", "good" if pref.get("cfa") == 1 else "info",
            "مفعّلة وتحمي المستندات والصور من التشفير" if pref.get("cfa") == 1 else
            "متوقفة. عند تفعيلها قد تحتاج إلى السماح لبعض البرامج يدوياً",
            None if pref.get("cfa") == 1 else "open:ransom", "فتح الإعداد")
    fw = as_list(raw.get("fw"))
    off = [f["name"] for f in fw if f and not f.get("on")]
    FWN = {"Domain": "المجال", "Private": "الخاصة", "Public": "العامة"}
    if fw:
        add("fw", "جدار الحماية", "bad" if off else "good",
            "مفعّل لجميع الشبكات" if not off else "متوقف لشبكات: " + "، ".join(FWN.get(x, x) for x in off),
            "fw" if off else None, "تشغيل", True)
    uac = raw.get("uac") or {}
    if uac.get("lua") == 0:
        add("uac", "التحكم بحساب المستخدم", "bad", "متوقف، فتعمل جميع البرامج بصلاحيات كاملة دون سؤالك", "open_uac", "فتح الإعداد")
    elif uac.get("prompt") == 0:
        add("uac", "التحكم بحساب المستخدم", "warn", "مضبوط على عدم الإشعار، فلا يُطلب منك تأكيد التغييرات", "open_uac", "فتح الإعداد")
    else:
        add("uac", "التحكم بحساب المستخدم", "good", "يطلب موافقتك قبل أي تغيير يتطلب صلاحيات المسؤول")
    smart = str(raw.get("smart") or "").lower()
    add("smart", "SmartScreen", "warn" if smart == "off" else "good",
        "متوقف، فلن تُحذَّر من الملفات والتطبيقات غير الموثوقة" if smart == "off" else "يحذّرك من التطبيقات والملفات غير الموثوقة",
        "open:smartscreen" if smart == "off" else None, "فتح الإعداد")
    hf = raw.get("hotfix")
    if hf:
        d = _days(hf["date"])
        add("winupd", "تحديثات ويندوز", "good" if d is not None and d <= 45 else "warn",
            f"آخر تحديث مثبّت {hf['date']} ({hf['id']})" + (f"، قبل {d} يوم" if d and d > 45 else ""),
            None if d is not None and d <= 45 else "open:update", "فتح Windows Update")
    # سجل Defender بيحتفظ بكل محاولة، فبناخد آخر سجل لكل ملف بس (مرتبة من الأحدث)
    threats, seen = [], set()
    for t in as_list(raw.get("threats")):
        if not t:
            continue
        res = str(t.get("res") or "").replace("file:_", "")
        if res in seen:
            continue
        seen.add(res)
        sid = t.get("status")
        gone = t.get("exists") is False
        failed = sid in OPEN_STATUS
        if gone and (failed or sid not in THREAT_STATUS):
            status, is_open, done = "لم يعد الملف موجوداً", False, True
        elif sid in THREAT_STATUS:
            status, is_open, done = THREAT_STATUS[sid], failed, sid in (2, 3, 4, 6)
        else:
            status, is_open, done = ("تمت معالجته" if t.get("ok") else "غير معروف"), not t.get("ok"), bool(t.get("ok"))
        threats.append({"name": t.get("name"), "sev": SEV.get(t.get("sev"), "غير معروف"), "sev_id": t.get("sev") or 0,
                        "status": status, "status_id": sid, "open": is_open, "done": done,
                        "time": t.get("time"), "res": res})
        if len(threats) >= 25:
            break
    # تهديدات لسا ما انحلت: آخر سجل إلها فشل أو لسا مكتشفة والملف موجود
    open_t = [t for t in threats if t["open"]]
    if open_t:
        files = len({t["res"] for t in open_t})
        checks.insert(0, {"key": "threats", "title": "تهديدات تحتاج إلى إجراء", "state": "bad",
                          "detail": f"{files} {'ملف مصاب' if files == 1 or files > 10 else 'ملفات مصابة'} لم تُعالَج بعد، أحدثها {open_t[0]['name']} في {open_t[0]['time']}",
                          "fix": "remove_threats", "fix_label": "عزل التهديدات", "admin": False,
                          "fix2": "open:history", "fix2_label": "مراجعة في أمان ويندوز",
                          "files": sorted({t["res"] for t in open_t if t["res"]})})
    bad = sum(1 for c in checks if c["state"] == "bad")
    warn = sum(1 for c in checks if c["state"] == "warn")
    return {"checks": checks, "threats": threats, "open_threats": len(open_t), "others": others, "bad": bad, "warn": warn,
            "sig": {"version": mp.get("sigver"), "date": mp.get("sigdate")}, "has_defender": bool(mp)}


def _mp(args, timeout):
    r = subprocess.run([MPCMD] + args, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
    return r.returncode, r.stdout.decode("utf-8", "replace") or r.stdout.decode("mbcs", "replace")


class SecurityJob(Job):
    def __init__(self):
        super().__init__()
        self.result = None
        self.task = {"phase": "idle"}  # فحص أو تحديث تعريفات

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._scan)
        return True

    def _scan(self):
        res = build(run_ps(SEC_PS, timeout=120))
        res["admin"] = is_admin()
        with self.lock:
            self.result = res
        self.set(phase="done", finished=time.time())

    def busy(self):
        return self.task.get("phase") == "running"

    def run(self, kind, path=None):
        if self.busy():
            raise RuntimeError("توجد عملية قيد التنفيذ")
        if not os.path.isfile(MPCMD):
            raise RuntimeError("لم يُعثر على Microsoft Defender على هذا الجهاز")
        if kind == "custom" and (not path or not os.path.exists(path)):
            raise ValueError("المسار غير موجود")
        names = {"quick": "الفحص السريع", "full": "الفحص الكامل", "custom": "فحص مجلد", "update": "تحديث التعريفات"}
        if kind not in names:
            raise ValueError("عملية غير معروفة")
        self.task = {"phase": "running", "kind": kind, "name": names[kind], "path": path, "started": time.time()}
        threading.Thread(target=self._run, args=(kind, path), daemon=True).start()

    def _run(self, kind, path):
        try:
            if kind == "update":
                code, out = _mp(["-SignatureUpdate"], 1800)
                ok = code == 0
                msg = "تم تحديث التعريفات" if ok else "تعذر تحديث التعريفات. تحقق من الاتصال بالإنترنت أو شغّل بصمة كمسؤول"
                found = 0
            else:
                args = ["-Scan", "-ScanType", {"quick": "1", "full": "2", "custom": "3"}[kind]]
                if kind == "custom":
                    args += ["-File", path]
                code, out = _mp(args, 6 * 3600)
                found = 1 if code == 2 else 0
                ok = code in (0, 2)
                msg = ("لم يُعثر على أي تهديد" if code == 0 else
                       "عُثر على تهديدات وتعامل معها Defender. راجع سجل التهديدات" if code == 2 else
                       "تعذر إكمال الفحص")
            self.task.update(phase="done", ok=ok, msg=msg, found=found, finished=time.time())
        except subprocess.TimeoutExpired:
            self.task.update(phase="done", ok=False, msg="استغرقت العملية وقتاً أطول من المتوقع", finished=time.time())
        except Exception as e:  # noqa: BLE001
            self.task.update(phase="done", ok=False, msg=str(e), finished=time.time())
        self.start()  # تحديث الحالة بعد الفحص أو التحديث

    def cancel_scan(self):
        if self.busy() and self.task.get("kind") != "update":
            _mp(["-Scan", "-Cancel"], 60)


REMOVE_PS = r"""
# الملفات المصابة الموجودة قبل وبعد (آخر سجل لكل ملف)
function OpenFiles {
  $open = @(1, 102, 103, 104, 107); $seen = @{}; $n = 0
  Get-MpThreatDetection | Sort-Object LastThreatStatusChangeTime -Descending | ForEach-Object {
    $r = [string]@($_.Resources)[0]
    if (-not $seen.ContainsKey($r)) {
      $seen[$r] = 1
      $f = $r -replace '^file:_', ''
      if (($open -contains $_.ThreatStatusID) -and (($r -notlike 'file:_*') -or (Test-Path -LiteralPath $f))) { $n++ }
    }
  }
  $n
}
$before = OpenFiles
Remove-MpThreat
Start-Sleep -Seconds 3
$after = OpenFiles
Done @{ ok = $true; before = $before; after = $after }
"""


def remove_threats():
    """بيطلب من Defender يعالج كل التهديدات النشطة (عزل بالحجر الصحي أو حذف حسب نوعها)."""
    from .elevate import run_admin_ps
    r = run_admin_ps(REMOVE_PS, timeout=600)
    if not r.get("ok"):
        raise RuntimeError(r.get("error") or "تعذرت إزالة التهديدات")
    return {"ok": True, "before": r.get("before") or 0, "after": r.get("after") or 0}


def fix(key):
    """إصلاحات بتقوّي الحماية بس."""
    if key.startswith("open:"):
        os.startfile(OPEN[key.split(":", 1)[1]])
        return "opened"
    if key == "open_uac":
        subprocess.Popen(["UserAccountControlSettings.exe"], creationflags=CREATE_NO_WINDOW)
        return "opened"
    scripts = {
        "rtp": "Set-MpPreference -DisableRealtimeMonitoring $false",
        "pua": "Set-MpPreference -PUAProtection Enabled",
        "fw": "Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled True",
    }
    if key not in scripts:
        raise ValueError("إصلاح غير معروف")
    if not is_admin():
        raise PermissionError("يتطلب هذا الإصلاح صلاحيات المسؤول")
    r = run_ps(scripts[key] + "; @{ok=$?} | ConvertTo-Json", timeout=60)
    if not r or not r.get("ok"):
        raise RuntimeError("تعذر تطبيق الإصلاح")
    return "fixed"
