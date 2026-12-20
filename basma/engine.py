# -*- coding: utf-8 -*-
"""محرك بصمة: الفحص، كشف التكرار، والأدوات."""
import hashlib
import heapq
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import media

CATEGORIES = {
    "image": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".heif",
              ".raw", ".cr2", ".nef", ".arw", ".dng", ".svg", ".ico"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".3gp", ".mpg",
              ".mpeg", ".ts", ".m2ts", ".vob"},
    "audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma", ".opus", ".amr", ".aiff", ".mid", ".midi"},
    "document": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf", ".odt", ".ods",
                 ".odp", ".csv", ".epub", ".zip", ".rar", ".7z"},
}
EXT_TO_CAT = {e: c for c, exts in CATEGORIES.items() for e in exts}
ALL_CATS = ["image", "video", "audio", "document", "other"]

SKIP_ANYWHERE = {"$recycle.bin", "system volume information", "appdata", "node_modules", ".git",
                 "__pycache__", ".venv", "venv", "$windows.~bt", "$windows.~ws"}
SKIP_AT_ROOT = {"windows", "program files", "program files (x86)", "programdata", "recovery",
                "msocache", "$sysreset", "perflogs", "intel", "amd", "nvidia"}
ATTR_HIDDEN, ATTR_SYSTEM, ATTR_REPARSE = 0x2, 0x4, 0x400

PARTIAL = 64 * 1024
CHUNK = 1024 * 1024


def norm(p):
    return os.path.normcase(os.path.abspath(p))


def partial_hash(path, size):
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        if size <= PARTIAL * 2:
            h.update(f.read())
        else:
            h.update(f.read(PARTIAL))
            f.seek(-PARTIAL, os.SEEK_END)
            h.update(f.read(PARTIAL))
    return h.hexdigest()


class Cancelled(Exception):
    pass


class Job:
    """أساس لأي مهمة بالخلفية: حالة، إيقاف، وإيقاف مؤقت."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cancel_ev = threading.Event()
        self.run_ev = threading.Event()
        self.run_ev.set()
        self.thread = None
        self.status = {"phase": "idle"}

    def set(self, **kw):
        with self.lock:
            self.status.update(kw)

    def get(self):
        with self.lock:
            st = dict(self.status)
        if st.get("started"):
            end = st.get("finished") or time.time()
            st["elapsed"] = round(end - st["started"] - st.get("paused_for", 0), 1)
        st["paused"] = not self.run_ev.is_set()
        return st

    def check(self):
        if not self.run_ev.is_set():
            t0 = time.time()
            self.run_ev.wait()
            with self.lock:
                self.status["paused_for"] = self.status.get("paused_for", 0) + time.time() - t0
        if self.cancel_ev.is_set():
            raise Cancelled

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def pause(self):
        self.run_ev.clear()

    def resume(self):
        self.run_ev.set()

    def cancel(self):
        self.cancel_ev.set()
        self.run_ev.set()

    def launch(self, target, *args):
        self.cancel_ev.clear()
        self.run_ev.set()
        self.thread = threading.Thread(target=self._wrap, args=(target,) + args, daemon=True)
        self.thread.start()

    def _wrap(self, target, *args):
        try:
            target(*args)
        except Cancelled:
            self.set(phase="cancelled", finished=time.time())
        except Exception as e:  # pragma: no cover
            import traceback
            traceback.print_exc()
            self.set(phase="error", error=str(e), finished=time.time())


def walk(job, roots, skip_system, exclusions, on_file, on_dir=None):
    """مشي على المجلدات. on_file(entry, stat) ، on_dir(path, parent)."""
    excl = {norm(e).rstrip("\\/") for e in exclusions if e}
    seen = set()
    files = dirs = 0
    last = 0.0
    for root in roots:
        stack = [(root, None)]
        while stack:
            job.check()
            d, parent = stack.pop()
            nd = norm(d).rstrip("\\/")
            if nd in seen or nd in excl:
                continue
            seen.add(nd)
            dirs += 1
            if on_dir:
                on_dir(d, parent)
            at_root = len(nd) <= 2 or os.path.dirname(nd) == nd
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    attrs = getattr(st, "st_file_attributes", 0)
                    if attrs & ATTR_REPARSE or e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        nl = e.name.lower()
                        if skip_system and (nl in SKIP_ANYWHERE or (at_root and nl in SKIP_AT_ROOT)
                                            or (attrs & ATTR_SYSTEM and attrs & ATTR_HIDDEN)):
                            continue
                        stack.append((e.path, d))
                    elif e.is_file(follow_symlinks=False):
                        files += 1
                        if skip_system and attrs & ATTR_SYSTEM:
                            continue
                        on_file(e, st, d)
            now = time.time()
            if now - last > 0.25:
                last = now
                job.set(files_seen=files, dirs_seen=dirs, current=d)
    job.set(files_seen=files, dirs_seen=dirs, current="")


# ------------------------------------------------------------------ smart keep
BAD_HINTS = [
    (re.compile(r"[\\/](downloads|تنزيلات)[\\/]", re.I), "في مجلد التنزيلات"),
    (re.compile(r"whatsapp|telegram", re.I), "من واتساب أو تيليجرام"),
    (re.compile(r"[\\/](temp|tmp|cache)[\\/]", re.I), "في مجلد مؤقت"),
    (re.compile(r"backup|نسخ احتياطي", re.I), "في مجلد نسخ احتياطي"),
    (re.compile(r"\(\d+\)(\.[^.\\/]+)?$|[ _-]copy|نسخة|- Copy", re.I), "اسمها يدل على أنها نسخة"),
]


def path_penalty(p):
    reasons = [txt for rx, txt in BAD_HINTS if rx.search(p)]
    return len(reasons), reasons


def suggest_keep(group):
    files = group["files"]
    best = min(range(len(files)), key=lambda i: (path_penalty(files[i]["path"])[0], files[i]["mtime"], len(files[i]["path"])))
    others_bad = [path_penalty(files[i]["path"])[1] for i in range(len(files)) if i != best]
    flat = [r for rs in others_bad for r in rs]
    if flat:
        reason = f"النسخ الأخرى {flat[0]}، وهذه الأقدم وفي موقع منظم"
    else:
        reason = "الأقدم، ومن المرجح أنها الأصلية"
    return best, reason


# ------------------------------------------------------------------ scanner
class Scanner(Job):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.groups = []
        self.allowed = set()

    def start(self, opts):
        if self.running():
            return False
        with self.lock:
            self.groups = []
            self.status = {"phase": "scanning", "files_seen": 0, "dirs_seen": 0, "current": "",
                           "done": 0, "total": 0, "found_files": 0, "found_wasted": 0, "found_groups": 0,
                           "cached": 0, "speed": 0, "eta": None, "started": time.time(), "finished": None,
                           "paused_for": 0, "steps": self._steps(opts)}
        self.launch(self._scan, opts)
        return True

    @staticmethod
    def _steps(opts):
        return ["scanning", "quick", "full", "meta"]

    # ---- cache helpers
    def _cached(self, recs, field):
        rows = self.store.get_many(norm(r["path"]) for r in recs)
        out = {}
        for r in recs:
            row = rows.get(norm(r["path"]))
            if row and row["size"] == r["size"] and abs((row["mtime"] or 0) - r["mtime"]) < 0.001:
                out[r["path"]] = row
        return out

    def _scan(self, opts):
        types = set(opts["types"])
        min_size = max(1, int(opts.get("min_size", 1)))
        by_size = {}

        def on_file(e, st, d):
            size = st.st_size
            if size < min_size:
                return
            cat = EXT_TO_CAT.get(os.path.splitext(e.name)[1].lower(), "other")
            if cat not in types:
                return
            by_size.setdefault(size, []).append({"path": e.path, "size": size, "mtime": st.st_mtime, "cat": cat})

        walk(self, opts["roots"], opts.get("skip_system", True), opts.get("exclusions", []), on_file)

        # ---- 1) فحص سريع: أول وآخر 64KB
        cands = [r for recs in by_size.values() if len(recs) > 1 for r in recs]
        self.set(phase="quick", done=0, total=len(cands), current="")
        cache = self._cached(cands, "partial")
        cached_n = 0
        todo = []
        for r in cands:
            row = cache.get(r["path"])
            if row and row["partial"]:
                r["partial"] = row["partial"]
                r["full"] = row["full"]
                cached_n += 1
            else:
                todo.append(r)
        self.set(cached=cached_n, done=cached_n)

        def do_partial(r):
            self.check()
            try:
                r["partial"] = partial_hash(r["path"], r["size"])
                self.store.put(norm(r["path"]), r["size"], r["mtime"], partial=r["partial"])
            except OSError:
                r["partial"] = None
            return r

        done = cached_n
        with ThreadPoolExecutor(max_workers=6) as ex:
            for fut in as_completed([ex.submit(do_partial, r) for r in todo]):
                fut.result()
                done += 1
                if done % 40 == 0:
                    self.set(done=done)
        self.set(done=done)

        # ---- 2) تطابق كامل
        by_partial = {}
        for r in cands:
            if r.get("partial"):
                by_partial.setdefault((r["size"], r["partial"]), []).append(r)
        exact, need = [], []
        for (size, _), recs in by_partial.items():
            if len(recs) < 2:
                continue
            (exact if size <= PARTIAL * 2 else need).append(recs)
        for recs in exact:
            for r in recs:
                r["full"] = r["partial"]
        total_bytes = sum(r["size"] for recs in need for r in recs if not r.get("full"))
        prog = {"b": 0, "t": time.time(), "b0": 0, "t0": time.time()}
        plock = threading.Lock()
        self.set(phase="full", done=0, total=total_bytes)
        found = {"files": 0, "wasted": 0, "groups": 0}

        def count_group(g):
            found["files"] += len(g) - 1
            found["wasted"] += g[0]["size"] * (len(g) - 1)
            found["groups"] += 1

        for g in exact:
            count_group(g)
        self.set(found_files=found["files"], found_wasted=found["wasted"], found_groups=found["groups"])

        def hash_file(r):
            if r.get("full"):
                return
            h = hashlib.blake2b(digest_size=32)
            with open(r["path"], "rb") as f:
                while True:
                    self.check()
                    chunk = f.read(CHUNK)
                    if not chunk:
                        break
                    h.update(chunk)
                    with plock:
                        prog["b"] += len(chunk)
                        now = time.time()
                        if now - prog["t"] > 0.3:
                            rate = (prog["b"] - prog["b0"]) / max(0.001, now - prog["t0"])
                            if now - prog["t0"] > 3:
                                prog["b0"], prog["t0"] = prog["b"], now
                            prog["t"] = now
                            eta = (total_bytes - prog["b"]) / rate if rate > 0 else None
                            self.set(done=prog["b"], speed=rate, eta=eta, current=r["path"])
            r["full"] = h.hexdigest()
            self.store.put(norm(r["path"]), r["size"], r["mtime"], partial=r["partial"], full=r["full"])

        def do_group(recs):
            for r in recs:
                try:
                    hash_file(r)
                except OSError:
                    r["full"] = None
            by_full = {}
            for r in recs:
                if r.get("full"):
                    by_full.setdefault(r["full"], []).append(r)
            return [g for g in by_full.values() if len(g) > 1]

        with ThreadPoolExecutor(max_workers=4) as ex:
            for fut in as_completed([ex.submit(do_group, recs) for recs in need]):
                for g in fut.result():
                    exact.append(g)
                    count_group(g)
                self.set(found_files=found["files"], found_wasted=found["wasted"], found_groups=found["groups"])
        self.set(done=total_bytes, eta=0)
        self.store.flush()

        groups = [{"kind": "exact", "category": g[0]["cat"], "recs": g} for g in exact]

        # ---- 3) معلومات إضافية (دقة، مدة) للملفات بالنتائج
        self._fill_meta(groups)
        self.store.flush()

        out = []
        for g in groups:
            files = [{"path": r["path"], "size": r["size"], "mtime": r["mtime"],
                      "width": r.get("width"), "height": r.get("height"), "duration": r.get("duration")}
                     for r in g["recs"]]
            grp = {"kind": "exact", "category": g["category"], "files": files,
                   "wasted": files[0]["size"] * (len(files) - 1)}
            grp["keep"], grp["reason"] = suggest_keep(grp)
            out.append(grp)
        out.sort(key=lambda g: g["wasted"], reverse=True)
        allowed = set()
        for i, g in enumerate(out):
            g["id"] = i
            for f in g["files"]:
                allowed.add(norm(f["path"]))
        with self.lock:
            self.groups = out
            self.allowed = allowed
        self.store.set("scan_count", int(self.store.get("scan_count", 0)) + 1)
        self.store.set("last_scan", time.time())
        self.store.set("last_wasted", sum(g["wasted"] for g in out))
        self.set(phase="done", finished=time.time(), current="")

    # ---- metadata
    def _fill_meta(self, groups):
        recs = [r for g in groups for r in g["recs"] if g["category"] in ("image", "video", "audio")]
        need = [r for r in recs if not r.get("width") and not r.get("duration")]
        self.set(phase="meta", done=0, total=len(need), current="")
        cache = self._cached(need, "meta")
        todo = []
        for r in need:
            row = cache.get(r["path"])
            if row and (row["width"] or row["duration"]):
                r["width"], r["height"], r["duration"] = row["width"], row["height"], row["duration"]
            else:
                todo.append(r)
        done = len(need) - len(todo)

        def work(r):
            self.check()
            cat = EXT_TO_CAT.get(os.path.splitext(r["path"])[1].lower())
            try:
                if cat == "image" and media.HAS_PIL:
                    h, w, ht = media.image_info(r["path"])
                    r["width"], r["height"] = w, ht
                    self.store.put(norm(r["path"]), r["size"], r["mtime"], dhash=f"{h:016x}", width=w, height=ht)
                elif cat == "video" and media.HAS_CV:
                    cap = media._open_video(r["path"])
                    try:
                        dur, w, h = media.video_meta(cap)
                    finally:
                        cap.release()
                    r["duration"], r["width"], r["height"] = dur, w, h
                    self.store.put(norm(r["path"]), r["size"], r["mtime"], duration=dur, width=w, height=h)
                elif cat == "audio":
                    d = media.audio_duration(r["path"])
                    if d:
                        r["duration"] = d
                        self.store.put(norm(r["path"]), r["size"], r["mtime"], duration=d)
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=4) as ex:
            for fut in as_completed([ex.submit(work, r) for r in todo]):
                fut.result()
                done += 1
                if done % 10 == 0:
                    self.set(done=done)
        self.set(done=len(need))

    # ---- results
    def results(self):
        with self.lock:
            groups = [g for g in self.groups if len(g["files"]) > 1]
        return {"groups": groups, "summary": {
            "groups": len(groups),
            "files": sum(len(g["files"]) - 1 for g in groups),
            "wasted": sum(g["wasted"] for g in groups),
            "elapsed": self.get().get("elapsed"),
        }}

    def is_allowed(self, path):
        with self.lock:
            return norm(path) in self.allowed

    def guard(self, paths):
        """يتأكد إنه ما في مجموعة رح تنحذف كل نسخها."""
        wanted = {norm(p) for p in paths}
        with self.lock:
            for g in self.groups:
                if g["files"] and all(norm(f["path"]) in wanted for f in g["files"]):
                    return False
        return True

    def remove_paths(self, paths):
        gone = {norm(p) for p in paths}
        with self.lock:
            for g in self.groups:
                if not any(norm(f["path"]) in gone for f in g["files"]):
                    continue
                g["files"] = [f for f in g["files"] if norm(f["path"]) not in gone]
                if not g["files"]:
                    continue
                g["wasted"] = g["files"][0]["size"] * (len(g["files"]) - 1)
                g["keep"], g["reason"] = suggest_keep(g)
            self.allowed -= gone


# ------------------------------------------------------------------ tools
class ToolsJob(Job):
    """أكبر الملفات والمجلدات الفاضية."""

    def __init__(self):
        super().__init__()
        self.result = None
        self.allowed = set()

    def start(self, opts):
        if self.running():
            return False
        with self.lock:
            self.result = None
            self.status = {"phase": "scanning", "files_seen": 0, "dirs_seen": 0, "current": "",
                           "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._run, opts)
        return True

    def _run(self, opts):
        heap, old_heap = [], []
        top_n = int(opts.get("top", 200))
        old_cut = time.time() - int(opts.get("old_days", 365)) * 86400
        old_min = int(opts.get("old_min", 10 * 1024 * 1024))
        children, has_file, order = {}, set(), []
        roots_n = {norm(r).rstrip("\\/") for r in opts["roots"]}

        def on_dir(d, parent):
            order.append(d)
            if parent is not None:
                children.setdefault(parent, []).append(d)

        def on_file(e, st, d):
            has_file.add(d)
            item = (st.st_size, e.path, st.st_mtime)
            if len(heap) < top_n:
                heapq.heappush(heap, item)
            elif st.st_size > heap[0][0]:
                heapq.heapreplace(heap, item)
            # ملف قديم: ما انفتح ولا تعدّل من زمان، وحجمه محرز
            if st.st_size >= old_min and max(st.st_mtime, getattr(st, "st_atime", 0) if opts.get("use_atime") else 0) < old_cut:
                if len(old_heap) < 300:
                    heapq.heappush(old_heap, item)
                elif st.st_size > old_heap[0][0]:
                    heapq.heapreplace(old_heap, item)

        walk(self, opts["roots"], opts.get("skip_system", True), opts.get("exclusions", []), on_file, on_dir)

        # مجلد فاضي = ما فيه ملفات، وكل اللي جواته فاضي كمان
        empty = set()
        for d in reversed(order):
            if d in has_file:
                continue
            try:
                # فاضي فعلاً = كل اللي جواته مجلدات فاضية، بدون أي ملف
                # (حتى الملفات أو المجلدات اللي تجاهلناها بالفحص)
                with os.scandir(d) as it:
                    ok = all(e.is_dir(follow_symlinks=False) and e.path in empty for e in it)
            except OSError:
                ok = False
            if ok:
                empty.add(d)
        # بنعرض أعلى مجلد فاضي بس، مش كل اللي جواته
        top_empty = [d for d in empty if norm(d).rstrip("\\/") not in roots_n
                     and os.path.dirname(d) not in empty]
        large = sorted(heap, reverse=True)
        res = {
            "large": [{"path": p, "size": s, "mtime": m,
                       "category": EXT_TO_CAT.get(os.path.splitext(p)[1].lower(), "other")} for s, p, m in large],
            "empty": sorted(top_empty, key=str.lower),
            "old": [{"path": p, "size": s, "mtime": m,
                     "category": EXT_TO_CAT.get(os.path.splitext(p)[1].lower(), "other")} for s, p, m in sorted(old_heap, reverse=True)],
            "old_days": int(opts.get("old_days", 365)),
        }
        with self.lock:
            self.result = res
            self.allowed = {norm(x["path"]) for x in res["large"] + res["old"]} | {norm(d) for d in res["empty"]}
        self.set(phase="done", finished=time.time())

    def is_allowed(self, path):
        with self.lock:
            return norm(path) in self.allowed

    def remove_paths(self, paths):
        gone = {norm(p) for p in paths}
        with self.lock:
            if self.result:
                self.result["large"] = [x for x in self.result["large"] if norm(x["path"]) not in gone]
                self.result["empty"] = [d for d in self.result["empty"] if norm(d) not in gone]
                self.result["old"] = [x for x in self.result.get("old", []) if norm(x["path"]) not in gone]
            self.allowed -= gone
