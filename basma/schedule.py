# -*- coding: utf-8 -*-
"""التنظيف المجدول: مهمة بجدولة المهام بويندوز بتشغّل بصمة بالخلفية (--clean) حسب الموعد.

المهمة على مستوى المستخدم الحالي، فما بتحتاج صلاحيات المسؤول، وبتشتغل بس وهو مسجّل دخول.
"""
import os
import sys
import time

from .system import TEMP_CATS, TempJob, run_ps

TASK = "Basma Scheduled Clean"
DEFAULT = {"enabled": False, "freq": "weekly", "day": 5, "time": "12:00",  # الجمعة 12 الظهر
           "temp": ["user_temp", "browser", "thumbs", "crash"], "privacy": ["recent", "mru", "dns"], "min_mb": 0}
DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
ALLOWED_TEMP = {k for k, *_ , need_admin in TEMP_CATS if not need_admin and k != "recycle"}  # إفراغ السلة نهائي، فما بيصير تلقائي
ALLOWED_PRIV = {"recent", "mru", "dns", "clipboard"}


def command():
    """الأمر اللي بتشغله المهمة: exe بالنسخة المبنية، أو pythonw -m basma من الكود."""
    if getattr(sys, "frozen", False):
        return sys.executable, "--clean", os.path.dirname(sys.executable)
    exe = sys.executable
    w = exe.replace("python.exe", "pythonw.exe")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return (w if os.path.exists(w) else exe), "-m basma --clean", root


def _q(s):
    return "'" + str(s).replace("'", "''") + "'"


def apply(cfg):
    """بينشئ المهمة أو بيحدّثها أو بيحذفها حسب الإعدادات."""
    if not cfg.get("enabled"):
        run_ps(f"Unregister-ScheduledTask -TaskName {_q(TASK)} -Confirm:$false; @{{ok=$true}} | ConvertTo-Json", timeout=30)
        return
    hh, mm = (cfg.get("time") or "12:00").split(":")
    at = f"{int(hh):02d}:{int(mm):02d}"
    freq = cfg.get("freq")
    if freq == "daily":
        trig = f"New-ScheduledTaskTrigger -Daily -At {_q(at)}"
    elif freq == "monthly":  # كل 4 أسابيع بنفس اليوم
        trig = f"New-ScheduledTaskTrigger -Weekly -WeeksInterval 4 -DaysOfWeek {DAYS[int(cfg.get('day', 5)) % 7]} -At {_q(at)}"
    else:
        trig = f"New-ScheduledTaskTrigger -Weekly -DaysOfWeek {DAYS[int(cfg.get('day', 5)) % 7]} -At {_q(at)}"
    exe, args, wd = command()
    env = ""
    if os.environ.get("BASMA_DATA"):  # نسخة التجارب بتستخدم مجلد بيانات منفصل
        exe_args = f"-Command \"$env:BASMA_DATA='{os.environ['BASMA_DATA']}'; & '{exe}' {args}\""
        env = f"New-ScheduledTaskAction -Execute 'powershell.exe' -Argument {_q('-NoProfile -WindowStyle Hidden ' + exe_args)} -WorkingDirectory {_q(wd)}"
    action = env or f"New-ScheduledTaskAction -Execute {_q(exe)} -Argument {_q(args)} -WorkingDirectory {_q(wd)}"
    script = (f"$a={action}; $t={trig};"
              "$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1);"
              f"Register-ScheduledTask -TaskName {_q(TASK)} -Action $a -Trigger $t -Settings $s "
              "-Description 'التنظيف المجدول من بصمة' -Force | Out-Null; @{ok=$?} | ConvertTo-Json")
    r = run_ps(script, timeout=60)
    if not r or not r.get("ok"):
        raise RuntimeError("تعذر إنشاء المهمة المجدولة")


def task_info():
    r = run_ps(f"$t=Get-ScheduledTask -TaskName {_q(TASK)}; if($t){{ $i=$t | Get-ScheduledTaskInfo;"
               "@{ exists=$true; state=[string]$t.State; next=$(if($i.NextRunTime){$i.NextRunTime.ToString('yyyy-MM-dd HH:mm')});"
               "last=$(if($i.LastRunTime -and $i.LastRunTime.Year -gt 2000){$i.LastRunTime.ToString('yyyy-MM-dd HH:mm')}) } | ConvertTo-Json }"
               " else { @{exists=$false} | ConvertTo-Json }", timeout=30)
    r = r or {"exists": False}
    for k in ("next", "last", "state"):  # PowerShell بيرجع {} بدل القيمة الفاضية
        if not isinstance(r.get(k), str):
            r[k] = None
    return r


def run_clean(store, source="schedule"):
    """التنظيف نفسه. بيشتغل من المهمة المجدولة أو من زر «تشغيل الآن»."""
    from . import privacy
    cfg = {**DEFAULT, **(store.get("schedule") or {})}
    t0 = time.time()
    gs = store.get("game_state") or {}
    if source == "schedule" and gs.get("active") and gs.get("defer"):
        # وضع الألعاب شغال: بنأجل التنظيف للموعد الجاي
        run = {"ts": t0, "freed": 0, "secs": 0, "source": source, "temp": [], "privacy": [], "skipped": "game"}
        store.set("schedule_runs", (store.get("schedule_runs") or [])[-19:] + [run])
        store.flush()
        return run
    temp_keys = [k for k in cfg["temp"] if k in ALLOWED_TEMP]
    freed = 0
    if temp_keys:
        job = TempJob()
        res = job.clean(set(temp_keys), store)
        freed += int(res.get("freed", 0) if isinstance(res, dict) else 0)
    priv = [k for k in cfg["privacy"] if k in ALLOWED_PRIV]
    pfreed = 0
    if priv:
        rep = privacy.clean_traces(priv)
        pfreed = sum(x["freed"] for x in rep)
    run = {"ts": time.time(), "freed": freed + pfreed, "secs": round(time.time() - t0, 1), "source": source,
           "temp": temp_keys, "privacy": priv}
    runs = (store.get("schedule_runs") or [])[-19:] + [run]
    store.set("schedule_runs", runs)
    store.flush()
    return run
