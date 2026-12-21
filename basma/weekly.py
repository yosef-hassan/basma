# -*- coding: utf-8 -*-
"""التقرير الأسبوعي والإشعارات الفورية للمشكلات المهمة."""
import datetime as dt
import threading
import time

DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]  # حسب weekday() ببايثون
WEEK = 7 * 86400


def fmt_size(b):
    u = ["بايت", "ك.ب", "م.ب", "ج.ب", "ت.ب"]
    b = float(b or 0)
    i = 0
    while b >= 1024 and i < 4:
        b /= 1024
        i += 1
    return (f"{b:.0f}" if b >= 100 or i == 0 else f"{b:.1f}") + " " + u[i]


def last_due(day, hour, now=None):
    """آخر موعد للتقرير مضى (اليوم والساعة)."""
    now = now or dt.datetime.now()
    d = now.replace(hour=hour, minute=0, second=0, microsecond=0) - dt.timedelta(days=(now.weekday() - day) % 7)
    if d > now:
        d -= dt.timedelta(days=7)
    return d


class Weekly:
    def __init__(self, store, notify, collect):
        """collect(): بيرجّع حالة الجهاز الحالية {score, threats, updates, disks_bad, problems}."""
        self.store = store
        self.notify = notify
        self.collect = collect
        self.thread = None

    def cfg(self):
        s = self.store.settings()
        day = s.get("report_day", 4)
        hour = s.get("report_hour", 12)
        return {"on": bool(s.get("weekly_report", True)), "day": day if isinstance(day, int) and 0 <= day <= 6 else 4,
                "hour": hour if isinstance(hour, int) and 0 <= hour <= 23 else 12, "alerts": bool(s.get("notify_alerts", True))}

    def freed_since(self, ts):
        with self.store.lock:
            r = self.store.db.execute(
                "SELECT COALESCE(SUM(size),0) FROM history WHERE ts>=? AND restored=0 AND action IN ('recycle','move','clean','compress','organize')",
                (ts,)).fetchone()[0]
        sched = sum(x.get("freed", 0) for x in (self.store.get("schedule_runs") or []) if x.get("ts", 0) >= ts)
        return int(r or 0) + int(sched or 0)

    def summary(self):
        """ملخص الأسبوع الحالي (آخر 7 أيام) لبطاقة «هذا الأسبوع»."""
        now = time.time()
        cur = self.collect() or {}
        prev = self.store.get("weekly_last") or {}
        dl = [x for x in (self.store.get("dl_log") or []) if x.get("ts", 0) >= now - WEEK]
        return {"freed": self.freed_since(now - WEEK), "threats": cur.get("threats") or 0,
                "blocked": sum(1 for x in dl if x.get("state") == "threat"), "scanned": len(dl),
                "updates": cur.get("updates"), "score": cur.get("score"),
                "delta": (cur["score"] - prev["score"]) if cur.get("score") is not None and prev.get("score") is not None else None,
                "last": prev or None}

    # ------------------------------------------------------------ الحلقة
    def ensure(self):
        if not (self.thread and self.thread.is_alive()):
            self.thread = threading.Thread(target=self._loop, daemon=True, name="weekly")
            self.thread.start()

    def _loop(self):
        time.sleep(90)  # بنستنى الفحوصات الأولى تخلص
        while True:
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(300)

    def tick(self):
        c = self.cfg()
        if c["alerts"]:
            self.check_alerts()
        if c["on"]:
            due = last_due(c["day"], c["hour"]).timestamp()
            last = (self.store.get("weekly_last") or {}).get("ts", 0)
            if not last:
                self.make_report(show=False)  # أول مرة: بس نقطة بداية للمقارنة
            elif last < due:
                self.make_report()

    def make_report(self, show=True):
        s = self.summary()
        if s.get("score") is None:
            return None
        rep = {"ts": time.time(), "score": s["score"], "freed": s["freed"], "threats": s["threats"],
               "updates": s["updates"], "blocked": s["blocked"]}
        lines = []
        lines.append(f"✓ تم تحرير {fmt_size(s['freed'])}" if s["freed"] else "لم تُحرَّر مساحة هذا الأسبوع")
        lines.append("✓ لا توجد تهديدات جديدة" if not s["threats"] else f"! {s['threats']} تهديد يحتاج إلى إجراء")
        if s.get("updates"):
            lines.append(f"! يتوفر {s['updates']} تحديث لبرامجك")
        state = "ممتازة" if s["score"] >= 90 else "جيدة" if s["score"] >= 75 else "تحتاج إلى صيانة"
        self.store.set("weekly_last", rep)
        if show:
            d = s.get("delta")
            status = "" if d is None else f"+{d} نقاط عن الأسبوع الماضي" if d > 0 else f"{d} نقاط عن الأسبوع الماضي" if d < 0 else "بدون تغيير عن الأسبوع الماضي"
            self.notify("التقرير الأسبوعي", f"جهازك بحالة {state} هذا الأسبوع\n" + " · ".join(lines), kind="report",
                        progress={"title": "حالة الجهاز", "value": s["score"] / 100, "label": f"{s['score']} من 100", "status": status})
        return rep

    def check_alerts(self):
        """إشعار مرة وحدة لكل مشكلة مهمة جديدة."""
        cur = self.collect() or {}
        sent = self.store.get("alerts_sent") or {}
        new = {}
        msgs = []
        t = cur.get("threats") or 0
        new["threats"] = t
        if t > sent.get("threats", 0):
            msgs.append(("تهديد أمني جديد", f"اكتشف Microsoft Defender {t} تهديد لم يُعالَج. افتح بصمة ← الأمان."))
        bad = sorted(cur.get("disks_bad") or [])
        new["disks"] = bad
        for d in bad:
            if d not in (sent.get("disks") or []):
                msgs.append(("قرص قد يتعطل قريباً", f"أبلغ القرص {d} عن مشكلات في حالته. انسخ ملفاتك المهمة احتياطياً."))
        p = cur.get("problems") or 0
        new["problems"] = p
        if p > sent.get("problems", 0):
            msgs.append(("جهاز توقف عن العمل", f"يوجد {p} جهاز لا يعمل بشكل صحيح. افتح بصمة ← صحة الجهاز لإصلاحه."))
        self.store.set("alerts_sent", new)
        for title, m in msgs:
            self.notify(title, m, kind="threat" if "تهديد" in title else "info")
        return msgs
