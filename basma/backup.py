# -*- coding: utf-8 -*-
"""النسخ الاحتياطي: نسخة عادية (بتنفتح بدون بصمة) من مجلداتك على قرص تاني، مع النسخ السابقة لكل ملف.

شكل المجلد على القرص:
  نسخة بصمة - <الجهاز>\\basma-backup.json    تعريف النسخة
                       \\الحالي\\<المجلد>\\…    آخر نسخة
                       \\السابق\\<وقت>\\<المجلد>\\…   ملفات تعدّلت أو انحذفت، قبل التغيير
ما في ملف بينمحى أو بينكتب فوقه مباشرة: القديم بينتقل لـ«السابق» وبعدها الجديد بياخد مكانه.
"""
import json
import os
import re
import shutil
import threading
import time
import uuid

from .usbguard import volume

MARK, CUR, OLD = "basma-backup.json", "الحالي", "السابق"
STAMP = "%Y-%m-%d_%H-%M-%S"
STAMP_RE = re.compile(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d(_\d+)?$")
PART = ".basma-part"
CHUNK = 4 * 1024 * 1024
CLOUD = 0x1000 | 0x40000 | 0x400000  # ملف بالسحابة بس، قراءته بتنزّله
SKIP_NAMES = {"thumbs.db", "desktop.ini", "$recycle.bin", "system volume information"}
SPARE = 200 * 1024 * 1024  # مساحة منتركها فاضية على القرص
KEEP_CHOICES, EVERY_CHOICES = (7, 30, 90, 365), (1, 6, 24)


class BackupError(Exception):
    pass


class Stopped(Exception):
    pass


def lp(p):
    p = os.path.abspath(p)
    return p if p.startswith("\\\\") else "\\\\?\\" + p


def inside(p, d):
    a, b = os.path.normcase(os.path.abspath(p)).rstrip("\\"), os.path.normcase(os.path.abspath(d)).rstrip("\\")
    return a == b or a.startswith(b + "\\")


def why(e):
    n = getattr(e, "winerror", None)
    return {5: "الوصول مرفوض", 32: "مفتوح في برنامج آخر", 33: "مفتوح في برنامج آخر", 112: "لا توجد مساحة كافية", 39: "لا توجد مساحة كافية",
            21: "القرص غير جاهز", 3: "المسار غير موجود", 2: "حُذف أثناء النسخ", 1117: "خطأ في قراءة القرص", 23: "خطأ في قراءة القرص"}.get(n, "تعذّر النسخ")


def walk(root, stop=lambda: False):
    """{مسار نسبي: (حجم، وقت)}، المجلدات اللي ما انقرت، عدد ملفات السحابة."""
    files, blind, cloud, stack = {}, [], 0, [""]
    base = lp(root)
    while stack:
        rel = stack.pop()
        if stop():
            raise Stopped
        try:
            with os.scandir(os.path.join(base, rel) if rel else base) as it:
                for e in it:
                    if e.name.lower() in SKIP_NAMES or e.name.endswith(PART):
                        continue
                    r = os.path.join(rel, e.name) if rel else e.name
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        blind.append(r)
                        continue
                    a = st.st_file_attributes
                    if e.is_dir(follow_symlinks=False):
                        if a & 0x400 and not a & CLOUD and getattr(st, "st_reparse_tag", 0) in (0xA000000C, 0xA0000003):
                            continue  # رابط لمكان تاني
                        stack.append(r)
                    elif a & CLOUD:
                        cloud += 1
                        blind.append(r)  # موجود بس مش على الجهاز: ما بنعتبره محذوف
                    elif not (a & 0x400 and getattr(st, "st_reparse_tag", 0) == 0xA000000C):
                        files[r] = (st.st_size, st.st_mtime)
        except OSError:
            blind.append(rel)
    return files, blind, cloud


def same(a, b):
    return a[0] == b[0] and abs(a[1] - b[1]) <= 2.1  # FAT وexFAT بيقرّبوا الوقت لثانيتين


class Backup:
    def __init__(self, store, notify=None, vol=volume):
        self.store, self.notify, self.vol = store, notify or (lambda *a, **k: None), vol
        self.lock = threading.Lock()
        self.job, self.halt, self.thread = None, threading.Event(), None
        self.was = False
        self.tried = 0

    # ------------------------------------------------------------ الإعداد
    def cfg(self):
        return {"folders": [], "dest": None, "auto": True, "every": 24, "keep": 30, "last": None, **(self.store.get("backup") or {})}

    def _save(self, **kw):
        with self.lock:
            c = {**self.cfg(), **kw}
            self.store.set("backup", c)
        return c

    def root(self, c=None):
        """مجلد النسخة على القرص إذا موصول. حرف القرص ممكن يتغيّر، فبنتعرف عليه برقمه."""
        d = (c or self.cfg())["dest"]
        if not d:
            return None
        letters = [d["path"][:2]] + [chr(65 + i) + ":" for i in range(26)]
        for x in dict.fromkeys(letters):
            p = x + d["path"][2:]
            if not os.path.isdir(x + "\\"):
                continue
            v = self.vol(x)
            if v and v["serial"] == d["serial"] and (self._mark(p) or {}).get("id") == d["id"]:
                return p
        return None

    @staticmethod
    def _mark(p):
        try:
            with open(os.path.join(p, MARK), encoding="utf-8") as f:
                m = json.load(f)
            return m if isinstance(m, dict) and m.get("id") else None
        except (OSError, ValueError):
            return None

    def set_dest(self, folder):
        self._idle()
        folder = os.path.abspath(str(folder or ""))
        if not re.match(r"^[A-Za-z]:\\", folder) or not os.path.isdir(folder):
            raise BackupError("اختر مجلداً على قرص موصول بالجهاز")
        v = self.vol(folder[:2])
        if not v:
            raise BackupError("تعذّر قراءة القرص المحدد")
        m = self._mark(folder)
        if m:
            p = folder  # نسخة موجودة من قبل
        else:
            name = re.sub(r'[<>:"/\\|?*]', "-", os.environ.get("COMPUTERNAME") or "الجهاز")
            p = os.path.join(folder, f"نسخة بصمة - {name}")
            m = self._mark(p)
        for f in self.cfg()["folders"]:
            if inside(p, f["path"]) or inside(f["path"], p):
                raise BackupError("لا يمكن حفظ النسخة داخل مجلد يُنسخ")
        if not m:
            if os.path.isdir(p) and os.listdir(p):
                p += " " + time.strftime("%Y-%m-%d")
            try:
                os.makedirs(p, exist_ok=True)
                m = {"id": uuid.uuid4().hex, "app": "بصمة", "created": time.time(), "folders": {}}
                self._write_mark(p, m)
            except OSError as e:
                raise BackupError("تعذّر إنشاء مجلد النسخة: " + why(e)) from None
        dest = {"path": p, "serial": v["serial"], "id": m["id"], "label": v["name"]}
        self._save(dest=dest, last=None if (self.cfg()["dest"] or {}).get("id") != m["id"] else self.cfg()["last"])
        self.was = True  # ما بنبدأ لحالنا، المستخدم بيكبس
        return p

    @staticmethod
    def _write_mark(p, m):
        f = os.path.join(p, MARK)
        with open(f + ".tmp", "w", encoding="utf-8") as h:
            json.dump(m, h, ensure_ascii=False, indent=1)
        os.replace(f + ".tmp", f)

    def add_folder(self, path):
        self._idle()
        path = os.path.abspath(str(path or ""))
        if not re.match(r"^[A-Za-z]:\\.", path) or not os.path.isdir(path):
            raise BackupError("اختر مجلداً موجوداً، وليس قرصاً كاملاً")
        sysd = os.environ.get("SystemRoot") or r"C:\Windows"
        if inside(path, sysd) or inside(sysd, path):
            raise BackupError("لا يمكن نسخ مجلدات ويندوز")
        c = self.cfg()
        if c["dest"] and (inside(c["dest"]["path"], path) or inside(path, c["dest"]["path"])):
            raise BackupError("هذا المجلد يحتوي على النسخة الاحتياطية نفسها")
        for f in c["folders"]:
            if inside(path, f["path"]):
                raise BackupError("المجلد مضاف من قبل")
            if inside(f["path"], path):
                raise BackupError(f"أزل «{f['name']}» أولاً لأنه داخل هذا المجلد")
        base = os.path.basename(path)
        used, n, i = {f["name"].lower() for f in c["folders"]}, base, 2
        while n.lower() in used:
            n, i = f"{base} ({i})", i + 1
        self._save(folders=c["folders"] + [{"path": path, "name": n}])

    def remove_folder(self, path):
        """بيوقف نسخه بس. اللي انسخ بيضل على القرص."""
        self._idle()
        self._save(folders=[f for f in self.cfg()["folders"] if f["path"] != path])

    def opts(self, b):
        ch = {}
        if "auto" in b:
            ch["auto"] = bool(b["auto"])
        if b.get("every") in EVERY_CHOICES:
            ch["every"] = b["every"]
        if b.get("keep") in KEEP_CHOICES:
            ch["keep"] = b["keep"]
        self._save(**ch)

    def forget(self):
        self._idle()
        self._save(dest=None, last=None)

    # ------------------------------------------------------------ التشغيل
    def _idle(self):
        if self.job and self.job["phase"] == "run":
            raise BackupError("يوجد نسخ قيد التنفيذ. انتظر حتى ينتهي أو أوقفه")

    def _start(self, kind, fn, wait=False):
        with self.lock:
            self._idle()
            self.halt.clear()
            self.job = {"phase": "run", "kind": kind, "step": "scan", "done": 0, "count": 0, "bytes": 0, "size": 0, "cur": "", "started": time.time()}
        t = threading.Thread(target=self._run, args=(fn,), daemon=True, name="backup")
        t.start()
        if wait:
            t.join()
        return self.job

    def _run(self, fn):
        j = self.job
        try:
            fn(j)
            j["phase"] = "done"
        except Stopped:
            j.update(phase="done", stopped=True)
        except BackupError as e:
            j.update(phase="done", error=str(e))
        except OSError as e:
            j.update(phase="done", error="توقف النسخ: " + why(e))
        except Exception:  # noqa: BLE001
            j.update(phase="done", error="حدث خطأ غير متوقع أثناء النسخ")
        j["ended"] = time.time()

    def cancel(self):
        self.halt.set()

    def _copy(self, src, dst, j, mt=None):
        """نسخ لملف مؤقت وبعدها تبديل، فالانقطاع ما بيترك ملف ناقص باسم حقيقي."""
        tmp = dst + PART
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            n = 0
            with open(src, "rb") as a, open(tmp, "wb") as b:
                before = os.fstat(a.fileno())
                while True:
                    if self.halt.is_set():
                        raise Stopped
                    x = a.read(CHUNK)
                    if not x:
                        break
                    b.write(x)
                    n += len(x)
                    j["bytes"] += len(x)
                b.flush()
                os.fsync(b.fileno())
                after = os.stat(src)
            if n != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
                raise BackupError("تغيّر أثناء النسخ")
            os.utime(tmp, ns=(after.st_atime_ns, after.st_mtime_ns))
            if os.path.getsize(tmp) != n:
                raise BackupError("النسخة ناقصة")
            return tmp
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def run(self, auto=False, wait=False):
        c = self.cfg()
        if not c["folders"]:
            raise BackupError("أضف مجلداً واحداً على الأقل")
        root = self.root(c)
        if not root:
            raise BackupError("قرص النسخ الاحتياطي غير موصول")
        return self._start("backup", lambda j: self._backup(j, c, root, auto), wait)

    def _backup(self, j, c, root, auto):
        fails, skipped, cloud, warn = [], [], 0, []
        plan, need = [], 0
        cur = os.path.join(root, CUR)
        for f in c["folders"]:
            if not os.path.isdir(f["path"]):
                skipped.append(f["name"])  # مش موجود هلأ: ما بنعتبر ملفاته محذوفة
                continue
            src, blind, cl = walk(f["path"], self.halt.is_set)
            cloud += cl
            have, dblind, _ = walk(os.path.join(cur, f["name"]), self.halt.is_set) if os.path.isdir(os.path.join(cur, f["name"])) else ({}, [], 0)
            low = {k.lower(): k for k in have}
            keys = {k.lower() for k in src}
            new = [(r, s) for r, s in src.items() if r.lower() not in low or not same(s, have[low[r.lower()]])]
            bl = [b.lower() for b in blind]
            gone = [r for k, r in low.items() if k not in keys and not any(k == b or b == "" or k.startswith(b + "\\") for b in bl)]
            changed = sum(1 for r, _ in new if r.lower() in low)
            # حماية: إذا أغلب الملفات اختفت أو تغيّرت فجأة (فيروس فدية أو قرص خربان)، بنوقف ونسأل
            if len(have) >= 20 and (len(gone) + changed) > len(have) * 0.5 and (c.get("ok_big") or {}).get(f["path"], 0) < time.time():
                warn.append({"path": f["path"], "name": f["name"], "gone": len(gone), "changed": changed, "total": len(have)})
                continue
            plan.append((f, new, gone, low))
            need += sum(s[0] for _, s in new)
            j["count"] += len(new)
            fails += [{"name": os.path.join(f["name"], b) if b else f["name"], "why": "تعذّرت قراءته"} for b in blind if b not in src and not cl][:20]
        free = shutil.disk_usage(root).free
        if need + SPARE > free:
            self._prune(root, c["keep"])
            free = shutil.disk_usage(root).free
        if need + SPARE > free:
            raise BackupError(f"لا توجد مساحة كافية على قرص النسخ. المطلوب {need / 1073741824:.1f} ج.ب والمتاح {free / 1073741824:.1f} ج.ب")
        j.update(step="copy", size=need)
        stamp, i = time.strftime(STAMP), 2
        old = os.path.join(root, OLD, stamp)
        while os.path.exists(old):
            old, i = os.path.join(root, OLD, f"{stamp}_{i}"), i + 1
        ok = moved = 0
        for f, new, gone, low in plan:
            base = lp(os.path.join(cur, f["name"]))
            os.makedirs(base, exist_ok=True)
            for rel, s in new:
                if self.halt.is_set():
                    raise Stopped
                j["cur"] = rel
                src, dst = os.path.join(lp(f["path"]), rel), os.path.join(base, rel)
                b0 = j["bytes"]
                try:
                    tmp = self._copy(src, dst, j)
                    was = low.get(rel.lower())
                    if was:
                        q = os.path.join(lp(old), f["name"], was)
                        os.makedirs(os.path.dirname(q), exist_ok=True)
                        os.rename(os.path.join(base, was), q)
                        moved += 1
                    try:
                        os.rename(tmp, dst)
                    except OSError:
                        if was:
                            os.rename(q, os.path.join(base, was))  # بنرجّع القديم مكانه
                        os.remove(tmp)
                        raise
                    ok += 1
                except (OSError, BackupError) as e:
                    if getattr(e, "winerror", None) in (112, 39, 21, 1167, 433) or not os.path.isdir(root):
                        raise
                    j["bytes"] = b0 + s[0]
                    fails.append({"name": os.path.join(f["name"], rel), "why": str(e) if isinstance(e, BackupError) else why(e)})
                j["done"] += 1
            for rel in gone:
                if self.halt.is_set():
                    raise Stopped
                q = os.path.join(lp(old), f["name"], rel)
                try:
                    os.makedirs(os.path.dirname(q), exist_ok=True)
                    os.rename(os.path.join(base, rel), q)
                    moved += 1
                    self._trim(os.path.dirname(os.path.join(base, rel)), base)
                except OSError as e:
                    fails.append({"name": os.path.join(f["name"], rel), "why": why(e)})
        self._prune(root, c["keep"])
        try:
            m = self._mark(root) or {"id": c["dest"]["id"]}
            m.update(last=time.time(), folders={f["name"]: f["path"] for f in c["folders"]})
            self._write_mark(root, m)
        except OSError:
            pass
        res = {"ts": time.time(), "copied": ok, "moved": moved, "failed_n": len(fails), "failed": fails[:30], "skipped": skipped, "cloud": cloud, "warn": warn, "size": j["bytes"]}
        j.update(res=res)
        if not warn or plan:
            self._save(last={k: res[k] for k in ("ts", "copied", "failed_n")} | {"warn": bool(warn)}, ok_big={})
        if auto:
            if warn:
                self.notify("النسخ الاحتياطي يحتاج مراجعتك", f"تغيّر عدد كبير من الملفات في «{warn[0]['name']}». افتح بصمة للتأكد قبل نسخها.", kind="warn")
            elif ok or moved:
                self.notify("اكتمل النسخ الاحتياطي", f"نُسخ {ok} ملفاً. يمكنك فصل القرص الآن." + (f" تعذّر نسخ {len(fails)}." if fails else ""))

    @staticmethod
    def _trim(d, base):
        """بيشيل المجلدات اللي فضيت بعد نقل ملفاتها."""
        while os.path.normcase(d) != os.path.normcase(base) and len(d) > len(base):
            try:
                os.rmdir(d)
            except OSError:
                return
            d = os.path.dirname(d)

    def _prune(self, root, days):
        """النسخ السابقة الأقدم من المدة المختارة. بس مجلدات إحنا سمّيناها."""
        d = os.path.join(root, OLD)
        try:
            names = os.listdir(d)
        except OSError:
            return
        for n in names:
            if not STAMP_RE.fullmatch(n):
                continue
            try:
                if time.time() - time.mktime(time.strptime(n[:19], STAMP)) > days * 86400:
                    shutil.rmtree(lp(os.path.join(d, n)), ignore_errors=True)
            except (ValueError, OverflowError):
                continue

    def approve(self, path):
        """المستخدم راجع التغيير الكبير ووافق: بينسخ مرة وحدة. القديم بينتقل لـ«السابق»."""
        c = self.cfg()
        self._save(ok_big={**(c.get("ok_big") or {}), path: time.time() + 3600})
        return self.run()

    # ------------------------------------------------------------ الاستعادة
    def _need(self):
        r = self.root()
        if not r:
            raise BackupError("صِل قرص النسخ الاحتياطي أولاً")
        return r

    def stamps(self, root):
        try:
            return sorted((n for n in os.listdir(os.path.join(root, OLD)) if STAMP_RE.fullmatch(n)), reverse=True)
        except OSError:
            return []

    def search(self, q, limit=60):
        """ملفات بالاسم من النسخة الحالية والنسخ السابقة، مجمّعة حسب المسار."""
        q = str(q or "").strip().lower()
        if len(q) < 2:
            raise BackupError("اكتب حرفين على الأقل من اسم الملف")
        root, out, end = self._need(), {}, time.monotonic() + 20
        cut = False
        for where in [CUR] + [os.path.join(OLD, s) for s in self.stamps(root)]:
            base = lp(os.path.join(root, where))
            for d, _ds, fs in os.walk(base):
                if time.monotonic() > end:
                    cut = True
                    break
                for f in fs:
                    if q in f.lower() and not f.endswith(PART):
                        p = os.path.join(d, f)
                        rel = os.path.relpath(p, base)
                        if rel.lower() not in out and len(out) >= limit:
                            cut = True
                            continue
                        try:
                            st = os.stat(p)
                        except OSError:
                            continue
                        out.setdefault(rel.lower(), {"rel": rel, "vers": []})["vers"].append(
                            {"at": where, "size": st.st_size, "mt": st.st_mtime, "cur": where == CUR})
        return {"items": sorted(out.values(), key=lambda x: x["rel"].lower()), "cut": cut}

    def _src(self, root, at, rel):
        ok = at == CUR or (at.startswith(OLD + "\\") and STAMP_RE.fullmatch(at[len(OLD) + 1:]))
        p = os.path.abspath(os.path.join(root, at, rel))
        if not ok or not rel or not inside(p, os.path.join(root, at)) or inside(os.path.join(root, at), p) or not os.path.exists(lp(p)):
            raise BackupError("لم يُعثر على الملف في النسخة الاحتياطية")
        return p

    def restore(self, at, rel, folder, wait=False):
        """ملف أو مجلد كامل، لمجلد بيختاره المستخدم. ما بينكتب فوق أي ملف موجود."""
        root = self._need()
        src = self._src(root, str(at), str(rel))
        folder = os.path.abspath(str(folder or ""))
        if not os.path.isdir(folder):
            raise BackupError("اختر مجلداً موجوداً للاستعادة")
        if inside(folder, root):
            raise BackupError("اختر مجلداً خارج النسخة الاحتياطية")
        return self._start("restore", lambda j: self._restore(j, src, folder), wait)

    @staticmethod
    def _free(p):
        b, e = os.path.splitext(p) if not os.path.isdir(p) else (p, "")
        q, i = p, 1
        while os.path.exists(q):
            q, i = f"{b} (مستعادة{'' if i == 1 else ' ' + str(i)}){e}", i + 1
        return q

    def _restore(self, j, src, folder):
        top = self._free(lp(os.path.join(folder, os.path.basename(src))))
        if os.path.isdir(lp(src)):
            files, _b, _c = walk(src, self.halt.is_set)
            todo = [(os.path.join(lp(src), r), os.path.join(top, r), s[0]) for r, s in files.items()]
            os.makedirs(top, exist_ok=True)
        else:
            todo = [(lp(src), top, os.path.getsize(lp(src)))]
        size = sum(x[2] for x in todo)
        if size + SPARE > shutil.disk_usage(folder).free:
            raise BackupError("لا توجد مساحة كافية في المجلد المحدد")
        j.update(step="copy", count=len(todo), size=size)
        ok, fails = 0, []
        for a, b, s in todo:
            j["cur"] = os.path.basename(a)
            try:
                os.rename(self._copy(a, b, j), b)
                ok += 1
            except (OSError, BackupError) as e:
                fails.append({"name": os.path.basename(a), "why": why(e) if isinstance(e, OSError) else str(e)})
            j["done"] += 1
        j["res"] = {"ts": time.time(), "copied": ok, "failed_n": len(fails), "failed": fails[:30], "path": top.replace("\\\\?\\", "")}

    # ------------------------------------------------------------ بالخلفية
    def due(self, here, now=None):
        c = self.cfg()
        if not (c["auto"] and here and c["folders"]):
            return False
        now = now or time.time()
        age = now - ((c["last"] or {}).get("ts") or 0)
        if not self.was:
            return age > 600  # انوصل هلأ
        return age > c["every"] * 3600 and now - self.tried > 1800

    def ensure(self):
        if self.thread and self.thread.is_alive():
            return

        def loop():
            time.sleep(30)
            while True:
                try:
                    here = bool(self.root())
                    if self.due(here) and not (self.job and self.job["phase"] == "run"):
                        self.tried = time.time()
                        self.run(auto=True)
                    self.was = here
                except BackupError:
                    self.was = True
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(10)
        self.thread = threading.Thread(target=loop, daemon=True, name="backup-watch")
        self.thread.start()

    def state(self):
        c = self.cfg()
        root = self.root(c)
        out = {"folders": [{**f, "missing": not os.path.isdir(f["path"])} for f in c["folders"]], "auto": c["auto"], "every": c["every"], "keep": c["keep"],
               "last": c["last"], "dest": None, "job": self.job, "bg": bool(self.store.settings().get("run_background"))}
        if c["dest"]:
            d = {"path": root or c["dest"]["path"], "label": c["dest"]["label"], "here": bool(root), "same": []}
            if root:
                u = shutil.disk_usage(root)
                d.update(free=u.free, total=u.total, versions=len(self.stamps(root)))
            d["same"] = [f["name"] for f in c["folders"] if f["path"][:2].upper() == d["path"][:2].upper()]
            out["dest"] = d
        return out
