# -*- coding: utf-8 -*-
"""تحديثات البرامج عبر winget (مدير الحزم الرسمي من مايكروسوفت).

البرامج بتتنزل من مصادرها الرسمية المسجلة بـ winget، وبصمتها بيتحقق منها winget نفسه.
"""
import re
import shutil
import subprocess
import threading
import time

from .engine import Job
from .system import CREATE_NO_WINDOW

COMMON = ["--accept-source-agreements", "--disable-interactivity"]
ID_RE = re.compile(r"^[\w.+\-]{2,120}$")


def winget():
    return shutil.which("winget")


def _run(args, timeout):
    r = subprocess.run([winget()] + args, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def _clean_lines(txt):
    # winget بيطبع مؤشر تقدم بـ \r قبل الجدول، فبناخد آخر جزء من كل سطر
    return [ln.rstrip("\r").split("\r")[-1].rstrip() for ln in txt.split("\n")]


def parse_table(txt):
    lines = _clean_lines(txt)
    sep = next((i for i, ln in enumerate(lines) if re.fullmatch(r"-{20,}", ln.strip())), None)
    if sep is None or sep == 0:
        return []
    header = lines[sep - 1]
    starts = [m.start() for m in re.finditer(r"\S+", header)]
    if len(starts) < 4:
        return []
    rows = []
    for ln in lines[sep + 1:]:
        if not ln.strip() or re.match(r"^\d+\s", ln.strip()) and "available" in ln.lower():
            break
        if len(ln) < starts[2]:
            break
        cols = [ln[a:b].strip() for a, b in zip(starts, starts[1:] + [None])]
        if len(cols) < 4 or not ID_RE.match(cols[1] or ""):
            continue
        rows.append({"name": cols[0].rstrip("…").strip(), "id": cols[1], "version": cols[2], "available": cols[3],
                     "source": cols[4] if len(cols) > 4 else ""})
    return rows


class SwUpdateJob(Job):
    def __init__(self):
        super().__init__()
        self.items = []
        self.queue = {}  # id -> {state, msg}
        self.worker = None

    def start(self):
        if self.running():
            return False
        self.status = {"phase": "scanning", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._scan)
        return True

    def _scan(self):
        if not winget():
            self.set(phase="error", error="أداة winget غير متوفرة على هذا الجهاز. ثبّت «App Installer» من متجر مايكروسوفت", finished=time.time())
            return
        code, out = _run(["upgrade"] + COMMON, 300)
        items = parse_table(out)
        with self.lock:
            done = {k for k, v in self.queue.items() if v["state"] == "done"}
            self.items = [x for x in items if x["id"] not in done]
        self.set(phase="done", finished=time.time())

    def get_items(self):
        with self.lock:
            return [dict(x, **(self.queue.get(x["id"]) or {"state": ""})) for x in self.items]

    def busy(self):
        return self.worker is not None and self.worker.is_alive()

    def install(self, ids):
        known = {x["id"] for x in self.items}
        ids = [i for i in ids if i in known and ID_RE.match(i)]
        if not ids:
            raise ValueError("لم يتم تحديد برامج صالحة للتحديث")
        with self.lock:
            for i in ids:
                if self.queue.get(i, {}).get("state") not in ("running", "queued"):
                    self.queue[i] = {"state": "queued", "msg": ""}
        if not self.busy():
            self.worker = threading.Thread(target=self._work, daemon=True)
            self.worker.start()
        return ids

    def _work(self):
        while True:
            with self.lock:
                nxt = next((k for k, v in self.queue.items() if v["state"] == "queued"), None)
                if nxt:
                    self.queue[nxt] = {"state": "running", "msg": ""}
            if not nxt:
                return
            try:
                code, out = _run(["upgrade", "--id", nxt, "-e", "--silent", "--accept-package-agreements"] + COMMON, 1800)
                ok = code == 0
                msg = "" if ok else _explain(code, out)
            except subprocess.TimeoutExpired:
                ok, msg = False, "استغرق التحديث وقتاً أطول من المتوقع"
            with self.lock:
                self.queue[nxt] = {"state": "done" if ok else "failed", "msg": msg}


def _explain(code, out):
    low = out.lower()
    if "cancelled" in low or "canceled" in low:
        return "تم إلغاء طلب صلاحيات المسؤول"
    if "in use" in low or "running" in low:
        return "البرنامج قيد التشغيل. أغلقه ثم حاول مجدداً"
    if "hash" in low:
        return "بصمة ملف التثبيت غير مطابقة، فتم إيقاف التحديث للحماية"
    if "no applicable" in low or "no available upgrade" in low:
        return "لا يوجد تحديث مناسب لهذا الإصدار"
    return f"تعذر التحديث (رمز {code & 0xFFFFFFFF:#x})"
