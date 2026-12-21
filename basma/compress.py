# -*- coding: utf-8 -*-
"""ضاغط الصور والفيديو. الأصل بينتقل لسلة المحذوفات، والنسخة المضغوطة بتاخد مكانه."""
import os
import re
import shutil
import subprocess
import time

from . import actions
from .engine import Job, norm

CREATE_NO_WINDOW = 0x08000000
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
VID_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".wmv", ".m4v", ".3gp", ".webm", ".mpg", ".mpeg", ".flv"}
# الجودة: (جودة JPEG، قيمة CRF للفيديو)
LEVELS = {"high": (88, 23), "medium": (80, 27), "small": (70, 31)}
# تقدير نسبة الحجم بعد الضغط، للعرض قبل التنفيذ
EST = {"image": {"high": .7, "medium": .5, "small": .35}, "video": {"high": .6, "medium": .4, "small": .25}}
MIN_GAIN = 0.07  # إذا التوفير أقل من 7% منخلي الأصل


def ffmpeg_path():
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, "bin", "ffmpeg.exe"), os.path.join(os.path.dirname(here), "ffmpeg.exe")):
        if os.path.isfile(p):
            return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    return shutil.which("ffmpeg")


def kind_of(path):
    e = os.path.splitext(path)[1].lower()
    return "image" if e in IMG_EXTS else "video" if e in VID_EXTS else None


def _tmp_name(path, ext=None):
    d, n = os.path.split(path)
    base, e = os.path.splitext(n)
    return os.path.join(d, f".{base}.basma-tmp{ext or e}")


def compress_image(src, level, max_dim):
    from PIL import Image, ImageOps
    q = LEVELS[level][0]
    ext = os.path.splitext(src)[1].lower()
    dst = _tmp_name(src)
    with Image.open(src) as im:
        exif = im.info.get("exif")
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)
        if max_dim and max(im.size) > max_dim:
            im.thumbnail((max_dim, max_dim), Image.LANCZOS)
        kw = {}
        if icc:
            kw["icc_profile"] = icc
        if ext in (".jpg", ".jpeg"):
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            if exif:
                try:
                    ex = Image.Exif()
                    ex.load(exif)
                    ex[0x0112] = 1  # الاتجاه صار مصحّح
                    kw["exif"] = ex.tobytes()
                except Exception:
                    pass
            im.save(dst, "JPEG", quality=q, optimize=True, progressive=True, subsampling="4:2:0" if q < 90 else 0, **kw)
        elif ext == ".png":
            if level == "small" and im.mode in ("RGB", "RGBA"):
                im = im.quantize(colors=256, method=Image.FASTOCTREE if im.mode == "RGBA" else Image.MEDIANCUT)
            im.save(dst, "PNG", optimize=True, **kw)
        elif ext == ".webp":
            im.save(dst, "WEBP", quality=q, method=6, **kw)
        else:  # bmp / tiff → بنحفظها بنفس الصيغة مع ضغط بدون فقدان
            if ext in (".tif", ".tiff"):
                im.save(dst, "TIFF", compression="tiff_lzw", **kw)
            else:
                dst = _tmp_name(src, ".png")
                im.save(dst, "PNG", optimize=True, **kw)
    return dst


def video_duration(ff, src):
    r = subprocess.run([ff, "-hide_banner", "-i", src], capture_output=True, creationflags=CREATE_NO_WINDOW)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr.decode("utf-8", "replace"))
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0


def compress_video(ff, src, level, max_h, on_progress, job):
    crf = LEVELS[level][1]
    dst = _tmp_name(src, ".mp4")
    dur = video_duration(ff, src) or 1
    vf = []
    if max_h:
        vf = ["-vf", f"scale=-2:'min({max_h},ih)'"]
    cmd = [ff, "-hide_banner", "-y", "-i", src, *vf, "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-map_metadata", "0", dst]
    p = subprocess.Popen(cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         creationflags=CREATE_NO_WINDOW)
    buf = b""
    try:
        while True:
            ch = p.stderr.read(256)
            if not ch:
                break
            buf = (buf + ch)[-2000:]
            m = re.findall(rb"time=(\d+):(\d+):([\d.]+)", buf)
            if m:
                h, mi, s = m[-1]
                on_progress(min(1.0, (int(h) * 3600 + int(mi) * 60 + float(s)) / dur))
            if job.cancel_ev.is_set():
                p.kill()
                break
    finally:
        p.wait()
    if p.returncode != 0 or not os.path.exists(dst):
        if os.path.exists(dst):
            os.remove(dst)
        raise OSError("تعذّر ضغط الفيديو")
    return dst


class CompressJob(Job):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.found = None
        self.allowed = set()
        self.results = []

    # ---- البحث عن ملفات بتستاهل الضغط
    def find(self, opts):
        if self.running():
            return False
        with self.lock:
            self.found = None
            self.status = {"phase": "finding", "files_seen": 0, "current": "", "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._find, opts)
        return True

    def _find(self, opts):
        kinds = set(opts.get("kinds", ["image", "video"]))
        min_img = int(opts.get("min_image", 1024 * 1024))
        min_vid = int(opts.get("min_video", 50 * 1024 * 1024))
        out = []
        seen = 0
        for f in opts.get("files") or []:  # ملفات محددة من الزر اليمين، بدون حد أدنى للحجم
            k = kind_of(f)
            if k and os.path.isfile(f):
                st = os.stat(f)
                out.append({"path": f, "size": st.st_size, "mtime": st.st_mtime, "kind": k})
        stack = list(opts["folders"])
        while stack:
            self.check()
            d = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            if not e.name.startswith((".", "$")) and e.name.lower() not in ("appdata", "node_modules"):
                                stack.append(e.path)
                            continue
                        k = kind_of(e.name)
                        if not k or k not in kinds or ".basma-tmp" in e.name:
                            continue
                        seen += 1
                        st = e.stat()
                        if st.st_size < (min_img if k == "image" else min_vid):
                            continue
                        out.append({"path": e.path, "size": st.st_size, "mtime": st.st_mtime, "kind": k})
                    except OSError:
                        continue
            self.set(files_seen=seen, current=d)
        out.sort(key=lambda x: x["size"], reverse=True)
        out = out[:1000]
        with self.lock:
            self.found = out
            self.allowed = {norm(x["path"]) for x in out}
        self.set(phase="found", finished=time.time(), current="")

    # ---- التنفيذ
    def run(self, paths, level, max_dim, max_h):
        if self.running():
            return False
        paths = [p for p in paths if norm(p) in self.allowed]
        with self.lock:
            self.results = []
            self.status = {"phase": "compressing", "done": 0, "total": len(paths), "current": "", "frac": 0,
                           "saved": 0, "started": time.time(), "finished": None, "paused_for": 0}
        self.launch(self._run, paths, level, max_dim, max_h)
        return True

    def _run(self, paths, level, max_dim, max_h):
        ff = ffmpeg_path()
        saved = 0
        batch = "c" + str(int(time.time()))
        for i, src in enumerate(paths):
            self.check()
            self.set(current=src, done=i, frac=0)
            k = kind_of(src)
            res = {"path": src, "before": 0, "after": 0, "status": ""}
            try:
                st = os.stat(src)
                res["before"] = st.st_size
                if k == "image":
                    tmp = compress_image(src, level, max_dim)
                elif ff:
                    tmp = compress_video(ff, src, level, max_h, lambda f: self.set(frac=f), self)
                    self.check()
                else:
                    raise OSError("ضغط الفيديو يتطلب أداة ffmpeg")
                new = os.path.getsize(tmp)
                if new > st.st_size * (1 - MIN_GAIN):
                    os.remove(tmp)
                    res.update(after=st.st_size, status="skip")
                else:
                    new_ext = os.path.splitext(tmp)[1]
                    final = src if new_ext.lower() == os.path.splitext(src)[1].lower() else os.path.splitext(src)[0] + new_ext
                    actions.send_to_recycle_bin(src)
                    if os.path.exists(final):
                        final = actions.unique_dest(os.path.dirname(final), os.path.basename(final))
                    os.replace(tmp, final)
                    os.utime(final, (st.st_atime, st.st_mtime))
                    self.store.add_history(src, st.st_size - new, "compress", final, batch)
                    saved += st.st_size - new
                    res.update(after=new, status="ok", final=final)
            except Exception as e:
                if e.__class__.__name__ == "Cancelled":
                    raise
                res.update(status="error", error=str(e))
                for t in (_tmp_name(src), _tmp_name(src, ".mp4"), _tmp_name(src, ".png")):
                    if os.path.exists(t):
                        try:
                            os.remove(t)
                        except OSError:
                            pass
            with self.lock:
                self.results.append(res)
            self.set(saved=saved)
        with self.lock:
            done = {norm(r["path"]) for r in self.results if r["status"] == "ok"}
            if self.found:
                self.found = [x for x in self.found if norm(x["path"]) not in done]
        self.set(phase="done", done=len(paths), finished=time.time(), current="", frac=1)
