# -*- coding: utf-8 -*-
"""قاعدة بيانات بصمة: ذاكرة البصمات، سجل الحذف، والإعدادات."""
import json
import os
import sqlite3
import threading
import time


def data_dir():
    d = os.environ.get("BASMA_DATA")  # للتجربة: مجلد بيانات منفصل
    if not d:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "Basma")
    os.makedirs(d, exist_ok=True)
    return d


DEFAULT_SETTINGS = {
    "roots": [],
    "types": ["image", "video", "audio", "document"],
    "min_size": 102400,
    "skip_system": True,
    "exclusions": [],
    "theme": "system",  # system | dark | light
    "auto_update": True,  # فحص التحديثات عند التشغيل
    "auto_restore": True,  # نقطة استعادة قبل الإجراءات الكبيرة
    "temp_alert": True,  # تنبيه عند ارتفاع الحرارة
    "run_background": False,  # البقاء بجنب الساعة عند إغلاق النافذة والتشغيل مع ويندوز
    "shell_menu": True,  # قائمة «بصمة» بالزر اليمين
    "weekly_report": True, "report_day": 4, "report_hour": 12,  # الجمعة 12:00 (weekday ببايثون)
    "notify_alerts": True,  # إشعارات فورية للمشكلات المهمة
    "cam_watch": True,  # إشعار عند أول استخدام للكاميرا أو المايك من برنامج جديد
    "usb_guard": True,  # فحص الذواكر الخارجية عند توصيلها
    "net_meter": False,  # قياس التنزيل والرفع لكل برنامج
    "dl_guard": True, "dl_archives": True, "dl_all": False, "dl_folders": [],  # حماية التنزيلات
    "game_apps": None, "game_power": True, "game_dnd": True, "game_defer": True, "game_auto": False, "game_exes": [],
}


class Store:
    def __init__(self, path=None):
        self.path = path or os.path.join(data_dir(), "basma.db")
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS files (
                key TEXT PRIMARY KEY, size INTEGER, mtime REAL,
                partial TEXT, full TEXT, dhash TEXT, vhash TEXT,
                width INTEGER, height INTEGER, duration REAL
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, path TEXT, size INTEGER,
                action TEXT, dest TEXT, restored INTEGER DEFAULT 0, batch TEXT
            );
            CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
            """
        )
        self._pending = []

    # ---------------------------------------------------------------- file cache
    def get_many(self, keys):
        """يرجع {key: row} للملفات الموجودة بالذاكرة."""
        out = {}
        keys = list(keys)
        with self.lock:
            for i in range(0, len(keys), 500):
                chunk = keys[i:i + 500]
                q = "SELECT key,size,mtime,partial,full,dhash,vhash,width,height,duration FROM files WHERE key IN (%s)" % ",".join("?" * len(chunk))
                for r in self.db.execute(q, chunk):
                    out[r[0]] = {"size": r[1], "mtime": r[2], "partial": r[3], "full": r[4], "dhash": r[5],
                                 "vhash": r[6], "width": r[7], "height": r[8], "duration": r[9]}
        return out

    def put(self, key, size, mtime, **fields):
        with self.lock:
            self._pending.append((key, size, mtime, fields))
            if len(self._pending) >= 300:
                self.flush()

    def flush(self):
        with self.lock:
            if not self._pending:
                return
            self.db.execute("BEGIN")
            for key, size, mtime, fields in self._pending:
                row = self.db.execute("SELECT size,mtime FROM files WHERE key=?", (key,)).fetchone()
                if row is None or row[0] != size or abs((row[1] or 0) - mtime) > 0.001:
                    # ملف جديد أو تغيّر: منمسح كل البصمات القديمة
                    self.db.execute(
                        "INSERT OR REPLACE INTO files(key,size,mtime) VALUES(?,?,?)", (key, size, mtime))
                if fields:
                    cols = ",".join(f"{k}=?" for k in fields)
                    self.db.execute(f"UPDATE files SET {cols} WHERE key=?", (*fields.values(), key))
            self.db.execute("COMMIT")
            self._pending = []

    def cache_count(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM files WHERE partial IS NOT NULL OR full IS NOT NULL OR dhash IS NOT NULL").fetchone()[0]

    def forget(self, key):
        with self.lock:
            self.db.execute("DELETE FROM files WHERE key=?", (key,))

    # ---------------------------------------------------------------- history
    def add_history(self, path, size, action, dest=None, batch=None):
        with self.lock:
            cur = self.db.execute(
                "INSERT INTO history(ts,path,size,action,dest,batch) VALUES(?,?,?,?,?,?)",
                (time.time(), path, size, action, dest, batch))
            return cur.lastrowid

    def list_history(self, limit=500):
        with self.lock:
            rows = self.db.execute(
                "SELECT id,ts,path,size,action,dest,restored,batch FROM history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"id": r[0], "ts": r[1], "path": r[2], "size": r[3], "action": r[4], "dest": r[5],
                 "restored": bool(r[6]), "batch": r[7]} for r in rows]

    def get_history(self, hid):
        with self.lock:
            r = self.db.execute("SELECT id,ts,path,size,action,dest,restored FROM history WHERE id=?", (hid,)).fetchone()
        if not r:
            return None
        return {"id": r[0], "ts": r[1], "path": r[2], "size": r[3], "action": r[4], "dest": r[5], "restored": bool(r[6])}

    def mark_restored(self, hid):
        with self.lock:
            self.db.execute("UPDATE history SET restored=1 WHERE id=?", (hid,))

    def stats(self):
        with self.lock:
            saved, n = self.db.execute(
                "SELECT COALESCE(SUM(size),0), COUNT(*) FROM history WHERE restored=0 AND action IN ('recycle','move','clean','compress','organize')").fetchone()
            restored = self.db.execute("SELECT COUNT(*) FROM history WHERE restored=1").fetchone()[0]
            cleaned = self.db.execute("SELECT COALESCE(SUM(size),0) FROM history WHERE action='clean'").fetchone()[0]
        return {"saved": saved, "removed": n, "restored": restored, "cleaned": cleaned,
                "scans": int(self.get("scan_count", 0)), "last_scan": self.get("last_scan")}

    # ---------------------------------------------------------------- key/value
    def get(self, k, default=None):
        with self.lock:
            r = self.db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return json.loads(r[0]) if r else default

    def set(self, k, v):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO kv(k,v) VALUES(?,?)", (k, json.dumps(v, ensure_ascii=False)))

    def settings(self):
        s = dict(DEFAULT_SETTINGS)
        s.update(self.get("settings", {}) or {})
        return s

    def save_settings(self, new):
        s = self.settings()
        for k in DEFAULT_SETTINGS:
            if k in new:
                s[k] = new[k]
        self.set("settings", s)
        return s
