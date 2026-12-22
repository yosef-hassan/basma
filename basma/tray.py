# -*- coding: utf-8 -*-
"""أيقونة بصمة جنب الساعة، والإشعارات، والتشغيل مع ويندوز، ومنع تشغيل نسختين."""
import json
import os
import sys
import threading
import time
import urllib.request

from .store import data_dir

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "basma.ico")


# ---------------------------------------------------------------- التشغيل مع ويندوز
def autostart_cmd():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --background'
    return None  # نسخة التطوير ما بتنضاف لبدء التشغيل


def autostart_value():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, "Basma")[0] or "")
    except OSError:
        return ""


def get_autostart():
    return bool(autostart_value())


def autostart_is_me():
    """القيمة الموجودة بتشغّل نفس نسخة بصمة هاي؟"""
    v = autostart_value().lower()
    return bool(getattr(sys, "frozen", False) and v and os.path.normcase(sys.executable).lower() in os.path.normcase(v))


def set_autostart(on):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            cmd = autostart_cmd()
            if not cmd:
                raise RuntimeError("يتوفر هذا الخيار في النسخة المثبتة من بصمة فقط")
            winreg.SetValueEx(k, "Basma", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, "Basma")
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- نسخة وحدة
LOCK = os.path.join(data_dir(), "instance.json")


def other_instance():
    """إذا في نسخة شغالة، بنرجّع منفذها."""
    try:
        with open(LOCK, encoding="utf-8") as f:
            d = json.load(f)
        port = int(d["port"])
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=2) as r:
            info = json.loads(r.read())
        # المنفذ ممكن يكون صار لبرنامج تاني أو لنسخة ببيانات مختلفة، فبنتأكد إنها نفس العملية
        if int(info.get("pid") or 0) == int(d["pid"]):
            return port
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def wait_exit(argv, timeout=30):
    """إعادة التشغيل كمسؤول: بنستنى النسخة القديمة (--takeover <رقمها>) لحد ما تسكّر."""
    import ctypes
    try:
        pid = int(argv[argv.index("--takeover") + 1])
    except (ValueError, IndexError):
        return
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(ctypes.c_void_p(h), int(timeout * 1000))
        k.CloseHandle(ctypes.c_void_p(h))


def show_other(port):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/window/show", data=b"{}", method="POST",
                                 headers={"X-Basma": "1", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=3).read()
        return True
    except OSError:
        return False


def write_lock(port):
    try:
        with open(LOCK, "w", encoding="utf-8") as f:
            json.dump({"port": port, "pid": os.getpid(), "ts": time.time()}, f)
    except OSError:
        pass


# ---------------------------------------------------------------- الأيقونة
class Tray:
    def __init__(self, on_open, on_game, game_active, on_exit):
        self.on_open, self.on_game, self.game_active, self.on_exit = on_open, on_game, game_active, on_exit
        self.icon = None
        self.log = []  # آخر الإشعارات (بتبين جوا البرنامج كمان)

    def start(self):
        try:
            import pystray
            from PIL import Image
        except ImportError:
            return False
        img = Image.open(ICON)
        try:
            img.size = (64, 64)
            img.load()
        except Exception:  # noqa: BLE001
            pass
        M = pystray.MenuItem
        menu = pystray.Menu(
            M("فتح بصمة", lambda i, it: self.on_open(), default=True),
            M("وضع الألعاب", lambda i, it: self.on_game(), checked=lambda it: self.game_active()),
            pystray.Menu.SEPARATOR,
            M("إنهاء بصمة", lambda i, it: self._exit()),
        )
        self.icon = pystray.Icon("Basma", img, "بصمة — درعك الذكي", menu)
        threading.Thread(target=self.icon.run, daemon=True, name="tray").start()
        return True

    def _exit(self):
        self.stop()
        self.on_exit()

    def stop(self):
        if self.icon:
            try:
                self.icon.stop()
            except Exception:  # noqa: BLE001
                pass

    def refresh(self):
        if self.icon:
            try:
                self.icon.update_menu()
            except Exception:  # noqa: BLE001
                pass

    def notify(self, title, msg):
        """بالون أيقونة الساعة (احتياطي إذا الإشعارات الحديثة مش متاحة)."""
        if not self.icon:
            return
        for _ in range(10):  # الأيقونة بتاخد لحظة لتجهز بأول التشغيل
            if getattr(self.icon, "visible", False):
                break
            time.sleep(0.5)
        try:
            self.icon.notify(msg[:250], title[:60])
        except Exception:  # noqa: BLE001
            pass
