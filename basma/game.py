# -*- coding: utf-8 -*-
"""وضع الألعاب: بيفرّغ موارد الجهاز للعبة، وبيرجّع كل شي متل ما كان لما يوقف."""
import ctypes
import os
import subprocess
import threading
import time
import uuid

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

# البرامج اللي بتنسكّر افتراضياً (إذا كانت شغالة)
DEFAULT_APPS = ["OneDrive.exe", "ms-teams.exe", "Teams.exe", "Creative Cloud.exe", "Adobe Desktop Service.exe",
                "CCXProcess.exe", "Dropbox.exe", "GoogleDriveFS.exe", "Skype.exe", "PhoneExperienceHost.exe"]
NAMES = {"onedrive.exe": "OneDrive", "ms-teams.exe": "Microsoft Teams", "teams.exe": "Microsoft Teams (الكلاسيكي)",
         "creative cloud.exe": "Adobe Creative Cloud", "adobe desktop service.exe": "خدمة Adobe Desktop",
         "ccxprocess.exe": "Adobe CCX", "dropbox.exe": "Dropbox", "googledrivefs.exe": "Google Drive",
         "skype.exe": "Skype", "phoneexperiencehost.exe": "ربط الهاتف"}
# مجلدات الألعاب المعروفة لتفعيل الوضع تلقائياً
GAME_DIRS = ("\\steamapps\\common\\", "\\epic games\\", "\\xboxgames\\", "\\riot games\\", "\\ubisoft game launcher\\games\\",
             "\\ea games\\", "\\gog galaxy\\games\\", "\\battle.net\\")
GAME_SKIP = {"steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "unrealcefsubprocess.exe", "riotclientservices.exe",
             "riotclientux.exe", "battle.net.exe", "agent.exe", "crashreportclient.exe", "easyanticheat.exe",
             "easyanticheat_eos.exe", "upc.exe", "uplaywebcore.exe", "galaxyclient.exe", "eadesktop.exe"}

# أوضاع الطاقة بويندوز 10/11 (شريط «وضع الطاقة» بالإعدادات)
OV_BEST_PERF = "ded574b5-45a0-4f42-8737-46345c09c238"


class GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]


def _guid(s):
    g = GUID()
    ctypes.memmove(g.b, uuid.UUID(s).bytes_le, 16)
    return g


def _pw(fn, *a):
    f = getattr(ctypes.WinDLL("powrprof"), fn)
    return f(*a)


def get_overlay():
    """وضع الطاقة الحالي كما بشريط الإعدادات: (للشاحن، للبطارية)."""
    out = []
    for fn in ("PowerGetUserConfiguredACPowerMode", "PowerGetUserConfiguredDCPowerMode"):
        try:
            g = GUID()
            if _pw(fn, ctypes.byref(g)) != 0:
                return None
            out.append(str(uuid.UUID(bytes_le=bytes(g.b))))
        except (OSError, AttributeError):
            # ويندوز أقدم: الواجهة القديمة
            try:
                g = GUID()
                if _pw("PowerGetEffectiveOverlayScheme", ctypes.byref(g)) == 0:
                    v = str(uuid.UUID(bytes_le=bytes(g.b)))
                    return [v, v]
            except (OSError, AttributeError):
                pass
            return None
    return out


def set_overlay(modes):
    """modes: [للشاحن، للبطارية] أو نص واحد للاتنين."""
    if isinstance(modes, str):
        modes = [modes, modes]
    try:
        ok = True
        for fn, m in zip(("PowerSetUserConfiguredACPowerMode", "PowerSetUserConfiguredDCPowerMode"), modes):
            ok = _pw(fn, ctypes.byref(_guid(m))) == 0 and ok
        return ok
    except (OSError, AttributeError):
        try:
            f = ctypes.WinDLL("powrprof").PowerSetActiveOverlayScheme
            f.argtypes = [GUID]
            return f(_guid(modes[0])) == 0
        except (OSError, AttributeError):
            return False


PUSH = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"


def get_toasts():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PUSH) as k:
            return int(winreg.QueryValueEx(k, "ToastEnabled")[0])
    except OSError:
        return 1


def set_toasts(v):
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, PUSH) as k:
            winreg.SetValueEx(k, "ToastEnabled", 0, winreg.REG_DWORD, int(v))
        return True
    except OSError:
        return False


class GameMode:
    def __init__(self, store, notify=None):
        self.store = store
        self.notify = notify or (lambda *a, **k: None)
        self.lock = threading.Lock()
        self.watch = None
        self.stop_ev = threading.Event()
        # إذا البرنامج انسكّر فجأة والوضع مفعّل، بنرجّع الإعدادات عند التشغيل التالي
        st = self.store.get("game_state") or {}
        if st.get("active"):
            self._restore(st)
            self.store.set("game_state", {"active": False})

    def cfg(self):
        s = self.store.settings()
        apps = s.get("game_apps")
        return {"apps": apps if isinstance(apps, list) else list(DEFAULT_APPS), "power": bool(s.get("game_power", True)),
                "dnd": bool(s.get("game_dnd", True)), "defer": bool(s.get("game_defer", True)),
                "auto": bool(s.get("game_auto", False)), "exes": [x for x in (s.get("game_exes") or []) if isinstance(x, str)]}

    def st(self):
        return self.store.get("game_state") or {"active": False}

    def active(self):
        return bool(self.st().get("active"))

    def running_apps(self, names):
        """البرامج المختارة الشغالة هلأ مع الذاكرة اللي بتاخدها."""
        out = {}
        if not psutil:
            return out
        want = {n.lower() for n in names}
        for p in psutil.process_iter(["name", "exe", "cmdline", "memory_info", "ppid"]):
            n = (p.info.get("name") or "").lower()
            if n not in want:
                continue
            e = out.setdefault(n, {"name": n, "label": NAMES.get(n, p.info["name"]), "mem": 0, "pids": [], "cmd": None})
            e["mem"] += getattr(p.info.get("memory_info"), "rss", 0) or 0
            e["pids"].append(p.pid)
            # الأمر الأساسي: من العملية اللي أبوها مش نفس البرنامج
            try:
                if not e["cmd"] and p.info.get("cmdline") and psutil.Process(p.info["ppid"]).name().lower() != n:
                    e["cmd"] = p.info["cmdline"]
            except (psutil.Error, OSError):
                if not e["cmd"] and p.info.get("cmdline"):
                    e["cmd"] = p.info["cmdline"]
        return out

    def state(self):
        c = self.cfg()
        st = self.st()
        run = self.running_apps(set(c["apps"]) | set(DEFAULT_APPS))
        apps = []
        for n in dict.fromkeys([a for a in c["apps"]] + DEFAULT_APPS):
            r = run.get(n.lower())
            apps.append({"name": n, "label": NAMES.get(n.lower(), n), "on": n in c["apps"], "running": bool(r),
                         "mem": r["mem"] if r else 0})
        return {"cfg": c, "state": st, "apps": apps, "overlay": get_overlay(), "game": self.detect() if c["auto"] else None}

    # ------------------------------------------------------------ تفعيل وإيقاف
    def start(self, auto=False, game=None):
        with self.lock:
            if self.active():
                return self.st()
            c = self.cfg()
            st = {"active": True, "started": time.time(), "auto": auto, "game": game, "closed": [], "freed": 0}
            vm0 = psutil.virtual_memory().available if psutil else 0
            # 1) إغلاق البرامج بالخلفية
            run = self.running_apps(c["apps"])
            for n, r in run.items():
                procs = []
                for pid in r["pids"]:
                    try:
                        pr = psutil.Process(pid)
                        pr.terminate()
                        procs.append(pr)
                    except psutil.Error:
                        pass
                _, alive = psutil.wait_procs(procs, timeout=4)
                for pr in alive:
                    try:
                        pr.kill()
                    except psutil.Error:
                        pass
                st["closed"].append({"name": r["label"], "exe": n, "cmd": r["cmd"], "mem": r["mem"]})
            # 2) وضع الطاقة «أفضل أداء»
            if c["power"]:
                prev = get_overlay()
                if prev and prev != [OV_BEST_PERF, OV_BEST_PERF] and set_overlay(OV_BEST_PERF):
                    st["prev_overlay"] = prev
            # 3) إيقاف الإشعارات مؤقتاً
            if c["dnd"]:
                st["prev_toasts"] = get_toasts()
                if st["prev_toasts"]:
                    set_toasts(0)
            st["defer"] = c["defer"]
            self.store.set("game_state", st)
        # الذاكرة المحررة بتبين بعد ثواني
        def measure():
            time.sleep(3)
            if psutil:
                s = self.st()
                if s.get("active") and s.get("started") == st["started"]:
                    s["freed"] = max(0, psutil.virtual_memory().available - vm0, sum(x["mem"] for x in s["closed"]))
                    self.store.set("game_state", s)
        threading.Thread(target=measure, daemon=True).start()
        return st

    def stop(self):
        with self.lock:
            st = self.st()
            if not st.get("active"):
                return st
            self._restore(st)
            done = {"active": False, "last": {"started": st.get("started"), "ended": time.time(), "freed": st.get("freed", 0),
                                              "closed": len(st.get("closed") or [])}}
            self.store.set("game_state", done)
            return done

    def _restore(self, st):
        if st.get("prev_overlay"):
            set_overlay(st["prev_overlay"])
        if st.get("prev_toasts"):
            set_toasts(st["prev_toasts"])
        # إرجاع البرامج اللي سكّرناها
        for a in st.get("closed") or []:
            cmd = a.get("cmd")
            if not cmd or not os.path.isfile(cmd[0]):
                continue
            if a.get("exe") == "onedrive.exe":
                cmd = [cmd[0], "/background"]
            try:
                subprocess.Popen(cmd, close_fds=True, creationflags=0x00000008 | 0x00000200)  # DETACHED | NEW_GROUP
            except OSError:
                pass

    def toggle(self):
        return self.stop() if self.active() else self.start()

    # ------------------------------------------------------------ التفعيل التلقائي
    def detect(self):
        """لعبة شغالة هلأ (من مجلدات الألعاب المعروفة أو من البرامج اللي حددها المستخدم)."""
        if not psutil:
            return None
        extra = {x.lower() for x in self.cfg()["exes"]}
        for p in psutil.process_iter(["name", "exe"]):
            n = (p.info.get("name") or "").lower()
            ex = (p.info.get("exe") or "").lower()
            if n in extra or (ex and n not in GAME_SKIP and any(d in ex for d in GAME_DIRS)):
                return p.info.get("name")
        return None

    def ensure_watch(self):
        if self.cfg()["auto"] and not (self.watch and self.watch.is_alive()):
            self.stop_ev.clear()
            self.watch = threading.Thread(target=self._watch, daemon=True, name="game-watch")
            self.watch.start()

    def _watch(self):
        while not self.stop_ev.wait(6):
            if not self.cfg()["auto"]:
                return
            try:
                g = self.detect()
                st = self.st()
                if g and not st.get("active"):
                    self.start(auto=True, game=g)
                    self.notify("تم تفعيل وضع الألعاب", f"اكتُشف تشغيل {g}. سيعود كل شيء كما كان عند إغلاقها.", kind="game")
                elif not g and st.get("active") and st.get("auto"):
                    self.stop()
            except Exception:  # noqa: BLE001
                pass
