# -*- coding: utf-8 -*-
"""التحديثات التلقائية من قسم Releases بمستودع GitHub العام.

طريقة النشر: بنعمل Release جديد باسم مثل v1.1.0 ونرفع عليه ملف التثبيت
(Basma-Setup-1.1.0.exe). البرنامج بيقارن الرقم مع نسخته وبيعرض التحديث.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

# اسم المستودع بصيغة "الحساب/المستودع". فاضي = التحديثات معطلة.
REPO = "yosef-hassan/basma"

API = "https://api.github.com/repos/{repo}/releases/latest"
ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com")
UA = "Basma-Updater"


def parse_ver(s):
    nums = re.findall(r"\d+", s or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def _safe_url(u):
    p = urlparse(u)
    return p.scheme == "https" and (p.hostname or "") in ALLOWED_HOSTS


def _get(url, timeout=15):
    if not _safe_url(url):
        raise ValueError("عنوان غير موثوق")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


class Updater:
    def __init__(self, version, repo=None):
        self.version = version
        self.repo = repo if repo is not None else REPO
        self.lock = threading.Lock()
        self.st = {"phase": "idle"}  # idle/checking/none/available/downloading/ready/installing/error
        self.info = None
        self.file = None

    def cleanup(self):
        """بيمسح ملفات التثبيت اللي إصدارها مش أحدث من النسخة الشغالة، والتنزيلات الناقصة.
        بيرجع المساحة اللي تحررت."""
        folder = os.path.join(tempfile.gettempdir(), "Basma-update")
        freed = 0
        try:
            names = os.listdir(folder)
        except OSError:
            return 0
        cur = parse_ver(self.version)
        for n in names:
            path = os.path.join(folder, n)
            low = n.lower()
            old = low.endswith(".part") or (low.startswith("basma-setup-") and low.endswith(".exe")
                                            and parse_ver(n) <= cur)
            if not old or path == self.file:
                continue
            try:
                size = os.path.getsize(path)
                os.remove(path)
                freed += size
            except OSError:
                pass  # ممكن يكون ملف التثبيت لسا شغال
        return freed

    def status(self):
        with self.lock:
            d = dict(self.st)
        d["current"] = self.version
        d["enabled"] = bool(self.repo)
        d["repo"] = self.repo
        if self.info:
            d["release"] = {k: self.info[k] for k in ("version", "notes", "size", "name", "date", "page")}
        return d

    def _set(self, **kw):
        with self.lock:
            self.st = kw

    def check(self, wait=False):
        if not self.repo:
            self._set(phase="error", error="لم يتم ربط البرنامج بمستودع التحديثات بعد")
            return
        with self.lock:
            if self.st.get("phase") in ("checking", "downloading", "installing"):
                return
            self.st = {"phase": "checking"}
        t = threading.Thread(target=self._check, daemon=True)
        t.start()
        if wait:
            t.join()

    def _check(self):
        try:
            with _get(API.format(repo=self.repo)) as r:
                rel = json.loads(r.read().decode("utf-8"))
            if rel.get("draft") or rel.get("prerelease"):
                return self._set(phase="none", checked=time.time())
            ver = parse_ver(rel.get("tag_name"))
            assets = rel.get("assets") or []
            exe = next((a for a in assets if a.get("name", "").lower().endswith(".exe")), None)
            sha = next((a for a in assets if a.get("name", "").lower().endswith(".sha256")), None)
            if ver <= parse_ver(self.version) or not exe:
                self.info = None
                return self._set(phase="none", checked=time.time())
            self.info = {
                "version": ".".join(map(str, ver)), "notes": (rel.get("body") or "").strip()[:4000],
                "name": exe["name"], "size": exe.get("size", 0), "url": exe["browser_download_url"],
                "sha_url": sha["browser_download_url"] if sha else None,
                "date": rel.get("published_at", ""), "page": rel.get("html_url", ""),
            }
            self._set(phase="available", checked=time.time())
        except urllib.error.HTTPError as e:
            if e.code == 404:  # المستودع موجود بس ما فيه إصدارات، أو لسا ما انعمل
                self.info = None
                return self._set(phase="none", checked=time.time())
            self._set(phase="error", error="تعذر الاتصال بخادم التحديثات")
        except Exception as e:  # noqa: BLE001
            msg = "تعذر الاتصال بخادم التحديثات" if isinstance(e, OSError) else "تعذر قراءة بيانات الإصدار"
            self._set(phase="error", error=msg)

    def download(self):
        with self.lock:
            if self.st.get("phase") != "available" or not self.info:
                return False
            self.st = {"phase": "downloading", "done": 0, "total": self.info["size"]}
        threading.Thread(target=self._download, daemon=True).start()
        return True

    def _download(self):
        info = self.info
        folder = os.path.join(tempfile.gettempdir(), "Basma-update")
        os.makedirs(folder, exist_ok=True)
        name = re.sub(r"[^\w.\-]", "_", info["name"])
        path = os.path.join(folder, name)
        h = hashlib.sha256()
        try:
            with _get(info["url"], timeout=30) as r, open(path + ".part", "wb") as f:
                if not _safe_url(r.geturl()):
                    raise ValueError("تحويل إلى عنوان غير موثوق")
                done = 0
                while True:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    with self.lock:
                        self.st["done"] = done
            if info["size"] and done != info["size"]:
                raise ValueError("حجم الملف غير مطابق")
            if info["sha_url"]:
                with _get(info["sha_url"]) as r:
                    want = r.read().decode("utf-8", "ignore").split()[0].lower()
                if want != h.hexdigest():
                    raise ValueError("بصمة الملف غير مطابقة")
            os.replace(path + ".part", path)
            self.file = path
            self._set(phase="ready")
        except Exception as e:  # noqa: BLE001
            try:
                os.remove(path + ".part")
            except OSError:
                pass
            msg = str(e) if isinstance(e, ValueError) else "فشل تنزيل التحديث"
            self._set(phase="error", error=msg)

    def install(self, on_exit):
        """بيشغل ملف التثبيت بصلاحيات المسؤول، وبيسكّر البرنامج بس بعد ما يبلش التثبيت فعلاً.
        طلب الصلاحيات بيطلع والبرنامج لسا مفتوح، فإذا انلغى بنرجع خطأ والبرنامج بيضل شغال."""
        if self.st.get("phase") != "ready" or not self.file or not os.path.isfile(self.file):
            return False
        log = os.path.join(os.path.dirname(self.file), "install.log")
        args = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", f'/LOG="{log}"']
        if getattr(sys, "frozen", False):
            args.append("/RELAUNCH=1")
        self._set(phase="installing")
        try:
            _run_elevated(self.file, " ".join(args))
        except Exception:
            self._set(phase="ready")
            raise
        threading.Timer(1.0, on_exit).start()
        return True


def _run_elevated(exe, params):
    """تشغيل ملف بطلب صلاحيات المسؤول (runas) بدون انتظار."""
    import ctypes
    from ctypes import wintypes

    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    info = SEI()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.hwnd = ctypes.windll.user32.GetForegroundWindow()
    info.lpVerb = "runas"
    info.lpFile = exe
    info.lpParameters = params
    info.lpDirectory = os.path.dirname(exe)
    info.nShow = 1
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
        err = ctypes.GetLastError()
        if err == 1223:
            raise PermissionError("تم إلغاء طلب صلاحيات المسؤول، ولم يتم تثبيت التحديث")
        raise OSError(f"تعذر تشغيل ملف التثبيت (رمز {err})")
    if info.hProcess:
        ctypes.windll.kernel32.CloseHandle(info.hProcess)
