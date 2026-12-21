# -*- coding: utf-8 -*-
"""محلل المساحة: بيحسب حجم كل مجلد بقرص أو مجلد، مع توزيع أنواع الملفات."""
import os
import time

from .engine import ATTR_REPARSE, EXT_TO_CAT, Job, norm

# مجلدات ما بنسمح بحذفها من محلل المساحة لأنها بتخرب النظام أو البرامج
PROTECTED = {"windows", "program files", "program files (x86)", "programdata", "recovery", "system volume information",
             "$recycle.bin", "boot", "efi", "perflogs", "$windows.~bt", "$windows.~ws", "$sysreset"}
PROTECTED_FILES = {"pagefile.sys", "hiberfil.sys", "swapfile.sys", "dumpstack.log.tmp", "bootmgr"}


def is_protected(path):
    parts = [p.lower() for p in norm(path).replace("/", "\\").split("\\") if p]
    if len(parts) <= 1:
        return True  # جذر القرص
    if parts[1] in PROTECTED or (len(parts) == 2 and parts[1] in PROTECTED_FILES):
        return True
    if "appdata" in parts:
        i = parts.index("appdata")
        return len(parts) <= i + 2  # AppData نفسه و Local/Roaming
    return False


class SpaceJob(Job):
    def __init__(self):
        super().__init__()
        self.root = None
        self.nodes = {}   # norm(path) -> [size, files, dirs_list, real_path, denied]
        self.cats = {}

    def start(self, root):
        if self.running():
            return False
        with self.lock:
            self.root = root
            self.nodes = {}
            self.cats = {}
            self.status = {"phase": "scanning", "files_seen": 0, "dirs_seen": 0, "bytes": 0, "current": "",
                           "started": time.time(), "finished": None, "paused_for": 0, "root": root}
        self.launch(self._run, root)
        return True

    def _run(self, root):
        nodes, cats = {}, {}
        files = dirs = total = denied = 0
        last = 0.0
        order = []
        stack = [(root, None)]
        while stack:
            self.check()
            d, parent = stack.pop()
            key = norm(d)
            if key in nodes:
                continue
            node = [0, 0, [], d, False]
            nodes[key] = node
            order.append((key, parent))
            dirs += 1
            try:
                it = os.scandir(d)
            except OSError:
                node[4] = True
                denied += 1
                continue
            with it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if getattr(st, "st_file_attributes", 0) & ATTR_REPARSE or e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        node[2].append(norm(e.path))
                        stack.append((e.path, key))
                    else:
                        size = st.st_size
                        node[0] += size
                        node[1] += 1
                        files += 1
                        total += size
                        cat = EXT_TO_CAT.get(os.path.splitext(e.name)[1].lower(), "other")
                        c = cats.setdefault(cat, [0, 0])
                        c[0] += size
                        c[1] += 1
            now = time.time()
            if now - last > 0.3:
                last = now
                self.set(files_seen=files, dirs_seen=dirs, bytes=total, current=d)
        # نجمع الأحجام من تحت لفوق
        for key, parent in reversed(order):
            if parent is not None and parent in nodes:
                nodes[parent][0] += nodes[key][0]
                nodes[parent][1] += nodes[key][1]
        with self.lock:
            self.nodes = nodes
            self.cats = cats
        self.set(phase="done", finished=time.time(), files_seen=files, dirs_seen=dirs, bytes=total,
                 denied=denied, current="")

    def view(self, path=None):
        """محتوى مجلد: المجلدات من الشجرة، والملفات بقراءة مباشرة."""
        with self.lock:
            if not self.nodes:
                return None
            key = norm(path or self.root)
            node = self.nodes.get(key)
            if node is None:
                return None
            kids = [self.nodes[k] for k in node[2] if k in self.nodes]
            # أكبر المجلدات جوا كل مجلد كبير، عشان الخريطة تعرضها متداخلة
            sub = {}
            for k in sorted(kids, key=lambda n: n[0], reverse=True)[:12]:
                # إذا المجلد كله تقريباً مجلد واحد (متل Users ← yosef) بننزل لجوّا لحد ما تبين التقسيمة
                n, via = k, []
                for _ in range(4):
                    ch = sorted((self.nodes[c] for c in n[2] if c in self.nodes), key=lambda x: x[0], reverse=True)
                    if ch and n[0] and ch[0][0] > 0.85 * n[0] and ch[0][2]:
                        n = ch[0]
                        via.append(os.path.basename(n[3].rstrip("\\/")))
                    else:
                        break
                gk = sorted((self.nodes[c] for c in n[2] if c in self.nodes), key=lambda x: x[0], reverse=True)[:10]
                sub[k[3]] = {"via": via, "deep": n[3], "items": [{"path": g[3], "name": os.path.basename(g[3].rstrip("\\/")), "size": g[0]} for g in gk if g[0] > 0]}
        items = [{"path": k[3], "name": os.path.basename(k[3].rstrip("\\/")), "size": k[0], "files": k[1],
                  "dir": True, "denied": k[4], "protected": is_protected(k[3]), "kids": (sub.get(k[3]) or {}).get("items", []),
                  "via": (sub.get(k[3]) or {}).get("via", []), "deep": (sub.get(k[3]) or {}).get("deep", k[3])} for k in kids]
        try:
            with os.scandir(node[3]) as it:
                for e in it:
                    try:
                        if e.is_file(follow_symlinks=False):
                            st = e.stat(follow_symlinks=False)
                            items.append({"path": e.path, "name": e.name, "size": st.st_size, "mtime": st.st_mtime,
                                          "dir": False, "protected": is_protected(e.path),
                                          "cat": EXT_TO_CAT.get(os.path.splitext(e.name)[1].lower(), "other")})
                    except OSError:
                        continue
        except OSError:
            pass
        items.sort(key=lambda x: x["size"], reverse=True)
        crumbs = []
        p = node[3]
        rootn = norm(self.root)
        while True:
            crumbs.append({"path": p, "name": os.path.basename(p.rstrip("\\/")) or p})
            if norm(p) == rootn:
                break
            np_ = os.path.dirname(p.rstrip("\\/"))
            if not np_ or np_ == p:
                break
            p = np_
        crumbs.reverse()
        return {"path": node[3], "size": node[0], "files": node[1], "items": items[:400], "more": max(0, len(items) - 400),
                "crumbs": crumbs, "cats": {k: {"size": v[0], "count": v[1]} for k, v in self.cats.items()},
                "root": self.root, "denied": node[4]}

    def contains(self, path):
        with self.lock:
            if not self.root:
                return False
            r = norm(self.root).rstrip("\\") + "\\"
            return norm(path).startswith(r) and norm(path) != norm(self.root)

    def forget(self, path):
        """بعد الحذف، بننقص الحجم من كل المجلدات اللي فوقه."""
        with self.lock:
            key = norm(path)
            node = self.nodes.get(key)
            if node:
                size, cnt = node[0], node[1]
            else:
                return
            p = os.path.dirname(key)
            while p in self.nodes:
                self.nodes[p][0] -= size
                self.nodes[p][1] -= cnt
                if key in self.nodes[p][2]:
                    self.nodes[p][2].remove(key)
                key = p
                np_ = os.path.dirname(p)
                if np_ == p:
                    break
                p = np_

    def forget_file(self, path, size):
        with self.lock:
            p = norm(os.path.dirname(path))
            while p in self.nodes:
                self.nodes[p][0] -= size
                self.nodes[p][1] -= 1
                np_ = os.path.dirname(p)
                if np_ == p:
                    break
                p = np_
