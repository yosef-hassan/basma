# -*- coding: utf-8 -*-
"""مراقب الاتصالات: مين متصل بالإنترنت هلأ، قديش استهلك، ومنعه بجدار حماية ويندوز."""
import ctypes
import hashlib
import ipaddress
import json
import os
import secrets
import sys
import threading
import time
import winreg

from .camwatch import exe_name, pkg_name, solid, store_logo, _roots
from .elevate import run_admin_ps
from .system import run_ps

FW = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
WIN = os.path.normcase(os.environ.get("SystemRoot") or r"C:\Windows")
TAG = "Basma-"
SIG_PS = ("$o=@{}; foreach($p in ($env:BASMA_F | ConvertFrom-Json)){ try { $o[$p]=[string](Get-AuthenticodeSignature -LiteralPath $p).Status } catch {} };"
          " $o | ConvertTo-Json -Compress")
BLOCK_PS = r"""
foreach ($d in 'Outbound','Inbound') { $n = $P.name + '-' + $d
  Remove-NetFirewallRule -Name $n -ErrorAction SilentlyContinue
  New-NetFirewallRule -Name $n -DisplayName $P.title -Group 'Basma' -Direction $d -Program $P.path -Action Block -Profile Any | Out-Null }
Done @{ ok = $true }
"""
UNBLOCK_PS = r"""
Get-NetFirewallRule -Group 'Basma' -ErrorAction SilentlyContinue | Where-Object { $_.Name -like ($P.name + '-*') } | Remove-NetFirewallRule
Done @{ ok = $true }
"""


def _devices():
    """\\device\\harddiskvolume3 -> C:"""
    out = {}
    buf = ctypes.create_unicode_buffer(1024)
    for i in range(26):
        d = chr(65 + i) + ":"
        if ctypes.windll.kernel32.QueryDosDeviceW(d, buf, 1024):
            out[buf.value.lower()] = d
    return out


def dos_path(p, dev=None):
    low = (p or "").lower()
    for k, d in (dev or _devices()).items():
        if low.startswith(k + "\\"):
            return d + p[len(k):]
    return p


def family(path):
    """عائلة تطبيق المتجر من مسار ملفه، أو None."""
    parts = path.split("\\")
    for i, x in enumerate(parts[:-1]):
        if x.lower() == "windowsapps" and "_" in parts[i + 1]:
            q = parts[i + 1].split("_")
            return f"{q[0]}_{q[-1]}"
    return None


def key_of(path):
    return family(path).lower() if family(path) else os.path.normcase(path)


def is_remote(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a
    return not (a.is_loopback or a.is_unspecified or a.is_private or a.is_link_local or a.is_multicast)


def rule_name(path):
    return TAG + hashlib.sha1(os.path.normcase(path).encode("utf-8")).hexdigest()[:16]


def blocked(root=winreg.HKEY_LOCAL_MACHINE, base=FW):
    """البرامج اللي منعها بصمة، من قواعد ويندوز نفسها (مش من ذاكرتنا)."""
    out = {}
    try:
        with winreg.OpenKey(root, base + r"\FirewallRules") as k:
            i = 0
            while True:
                try:
                    n, v, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                i += 1
                if not n.startswith(TAG) or not isinstance(v, str):
                    continue
                f = dict(x.split("=", 1) for x in v.split("|") if "=" in x)
                if f.get("Action") == "Block" and f.get("Active") == "TRUE" and f.get("App") and f.get("Dir") == "Out":
                    out[os.path.normcase(os.path.expandvars(f["App"]))] = os.path.expandvars(f["App"])
    except OSError:
        pass
    return out


def firewall_on(root=winreg.HKEY_LOCAL_MACHINE, base=FW):
    """بترجع False إذا جدار الحماية مطفي على أي نوع شبكة."""
    for p in ("StandardProfile", "PublicProfile"):
        try:
            with winreg.OpenKey(root, base + "\\" + p) as k:
                if not winreg.QueryValueEx(k, "EnableFirewall")[0]:
                    return False
        except OSError:
            continue
    return True


class NetMon:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.last = None
        self.port, self.token, self.seen, self.asked, self.err = 0, None, 0, 0, None
        self.live_rate, self.buckets, self.saved = {}, None, 0
        self.icons, self.tried, self.sig = {}, set(), {}
        self.job = None

    def _rate(self):
        import psutil
        c, now = psutil.net_io_counters(), time.monotonic()
        old, self.last = self.last, (now, c.bytes_recv, c.bytes_sent)
        if not old or now - old[0] < 0.2 or now - old[0] > 30:
            return None
        dt = now - old[0]
        return {"down": max(0, c.bytes_recv - old[1]) / dt, "up": max(0, c.bytes_sent - old[2]) / dt}

    # ------------------------------------------------------------ عدّاد التنزيل والرفع
    def measuring(self):
        return bool(self.token) and time.monotonic() - self.seen < 6

    def meter(self, on):
        from . import meter
        if not on:
            self.token = None  # العملية بتاخد «stop» بأول إرسال وبتسكّر
            self.live_rate = {}
            self.store.save_settings({"net_meter": False})
            self._save(True)
            return
        if self.measuring():
            return
        self.err, self.token, self.seen = None, secrets.token_hex(24), 0
        try:
            meter.launch(self.port, self.token)
        except OSError:
            self.token = None
            raise
        self.asked = time.monotonic()
        self.store.save_settings({"net_meter": True})

    def autostart(self):
        """بدون سؤال: بس إذا المستخدم مفعّل القياس وبصمة شغال كمسؤول."""
        from .system import is_admin
        if self.store.settings().get("net_meter") and is_admin():
            try:
                self.meter(True)
            except OSError:
                pass

    def _load(self):
        if self.buckets is None:
            b = self.store.get("net_use")
            self.buckets = b if isinstance(b, dict) else {}
        old = time.time() - 24 * 3600
        for h in [h for h in self.buckets if float(h) + 3600 < old]:
            del self.buckets[h]
        return self.buckets

    def _save(self, now=False):
        with self.lock:
            if self.buckets is not None and (now or time.monotonic() - self.saved > 30):
                self.saved = time.monotonic()
                self.store.set("net_use", self.buckets)

    def feed(self, b):
        """اللي بتبعته عملية العدّ كل ثانية."""
        if not self.token or not secrets.compare_digest(str(b.get("token")), self.token):
            return {"stop": True}
        if b.get("error"):
            self.err, self.token = "تعذّر بدء القياس من ويندوز. أعد تشغيل الجهاز ثم أعد المحاولة", None
            return {"stop": True}
        dt, rate = max(0.2, min(float(b.get("dt") or 1), 60)), {}
        with self.lock:
            h = self._load().setdefault(str(int(time.time() // 3600 * 3600)), {"s": 0, "a": {}})
            h["s"] += dt
            for path, d, u in b.get("rows") or []:
                d, u, k = max(0, int(d)), max(0, int(u)), key_of(path) if path else "system"
                e = h["a"].setdefault(k, [0, 0, path])
                e[0], e[1] = e[0] + d, e[1] + u
                q = rate.setdefault(k, [0, 0])
                q[0], q[1] = q[0] + d / dt, q[1] + u / dt
        self.live_rate, self.seen = rate, time.monotonic()
        self._save()
        return {}

    def usage(self):
        """{المفتاح: [تنزيل، رفع، المسار]} لآخر 24 ساعة، ومدة القياس بالثواني."""
        out, secs = {}, 0
        with self.lock:
            for h in self._load().values():
                secs += h["s"]
                for k, (d, u, p) in h["a"].items():
                    e = out.setdefault(k, [0, 0, p])
                    e[0], e[1], e[2] = e[0] + d, e[1] + u, p or e[2]
        return out, secs

    def _bg(self, exes):
        """الأيقونات والتواقيع: بالخلفية لأنها أبطأ."""
        todo = [p for p in exes if p not in self.tried]
        self.tried.update(todo)
        files, roots = [], _roots() if any(family(p) for p in todo) else {}
        for p in todo:
            fam = family(p)
            logo = store_logo(roots[fam.lower()]) if fam and fam.lower() in roots else None
            if logo:
                self.icons["net|" + key_of(p)] = solid(logo)
            elif os.path.isfile(p):
                files.append({"i": "net|" + key_of(p), "p": p})
        if files:
            from .apps import extract_icons
            try:
                self.icons.update(extract_icons(files))
            except Exception:  # noqa: BLE001
                pass
        ask = [p for p in todo if not family(p) and not os.path.normcase(p).startswith(WIN + "\\") and os.path.isfile(p)]
        if ask:
            r = run_ps(SIG_PS, 60, {"BASMA_F": json.dumps(ask, ensure_ascii=False)}) or {}
            for p in ask:
                if r.get(p):
                    self.sig[os.path.normcase(p)] = r[p]

    def live(self):
        import psutil
        out = {}
        for c in psutil.net_connections("inet"):
            if not c.raddr or not is_remote(c.raddr.ip) or c.status not in ("ESTABLISHED", "SYN_SENT"):
                continue
            path = None
            if c.pid and c.pid > 4:
                try:
                    path = psutil.Process(c.pid).exe()
                except (psutil.Error, OSError):
                    path = None
            k = key_of(path) if path else "system"
            e = out.setdefault(k, {"path": path, "n": 0, "hosts": set()})
            e["n"] += 1
            e["hosts"].add(c.raddr.ip)
        return out

    @staticmethod
    def can_block(path):
        """برامج ويندوز وبصمة ما بتنمنع: منعها بيقطع الإنترنت أو التحديثات."""
        if not path or not os.path.isabs(path):
            return False
        n = os.path.normcase(os.path.abspath(path))
        own = os.path.normcase(sys.executable)
        return not (n.startswith(WIN + "\\") or n == own or "\\windows defender\\" in n)

    def state(self):
        live, block, rate = self.live(), blocked(), self._rate()
        use, secs = self.usage()
        on = self.measuring()
        now = self.live_rate if on else {}
        exes = [e["path"] for e in live.values() if e["path"]] + list(block.values())
        exes += [v[2] for k, v in sorted(use.items(), key=lambda x: -x[1][0] - x[1][1])[:40] if v[2] and v[2] not in exes]
        with self.lock:
            if not (self.job and self.job.is_alive()) and any(p not in self.tried for p in exes):
                self.job = threading.Thread(target=self._bg, args=(exes,), daemon=True, name="net-info")
                self.job.start()
        rows = []
        for k in set(live) | {key_of(p) for p in block.values()}:
            e = live.get(k) or {}
            path = e.get("path") or next((p for p in block.values() if key_of(p) == k), None)
            fam = family(path) if path else None
            isb = bool(path) and os.path.normcase(path) in block
            sig = self.sig.get(os.path.normcase(path)) if path else None
            rows.append({"id": k, "path": path, "name": "خدمات ويندوز" if k == "system" else pkg_name(fam) if fam else exe_name(path),
                         "conns": e.get("n", 0), "hosts": len(e.get("hosts", ())), "down": use.get(k, (0, 0))[0], "up": use.get(k, (0, 0))[1], "rate": now.get(k), "icon": "net|" + k in self.icons,
                         "unsigned": sig is not None and sig != "Valid", "win": not path or os.path.normcase(path).startswith(WIN + "\\"),
                         "can": self.can_block(path), "blocked": isb, "missing": bool(path) and isb and not os.path.isfile(path)})
        rows.sort(key=lambda r: (not r["blocked"], not (r["unsigned"] and r["conns"]), -r["down"] - r["up"], -r["conns"], r["name"]))
        seen = {r["id"] for r in rows}
        idle = []
        for k, (d, u, p) in sorted(((k, v) for k, v in use.items() if k not in seen and v[0] + v[1] > 102400), key=lambda x: -x[1][0] - x[1][1])[:12]:
            fam = family(p) if p else None
            nm = "خدمات ويندوز" if k == "system" else pkg_name(fam) if fam else exe_name(p) if os.path.isfile(p) else os.path.splitext(os.path.basename(p))[0]
            idle.append({"id": k, "name": nm, "path": p, "down": d, "up": u, "rate": now.get(k), "icon": "net|" + k in self.icons})
        return {"rate": rate, "apps": rows, "idle": idle, "fw": firewall_on(), "busy": self.job.is_alive() if self.job else False,
                "meter": {"on": on, "starting": bool(self.token) and not on and time.monotonic() - self.asked < 20, "error": self.err, "secs": secs,
                          "down": sum(v[0] for v in use.values()), "up": sum(v[1] for v in use.values())}}

    def block(self, path, on):
        path = os.path.abspath(str(path))
        if on:
            if not self.can_block(path):
                raise ValueError("لا يمكن منع هذا البرنامج لأن ويندوز أو بصمة يعتمد عليه")
            if not os.path.isfile(path):
                raise ValueError("لم يُعثر على ملف البرنامج")
        elif os.path.normcase(path) not in blocked():
            return
        r = run_admin_ps(BLOCK_PS if on else UNBLOCK_PS, {"name": rule_name(path), "path": path, "title": "بصمة: منع " + exe_name(path)}, timeout=90) or {}
        if not r.get("ok"):
            raise RuntimeError("تعذّر تغيير جدار الحماية: " + (r.get("error") or ""))
        if (os.path.normcase(path) in blocked()) != on:
            raise RuntimeError("لم يطبّق ويندوز التغيير. قد يكون جدار الحماية مُداراً من جهة أخرى")
