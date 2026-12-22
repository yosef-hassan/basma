# -*- coding: utf-8 -*-
"""مراقب الاتصالات: مين متصل بالإنترنت هلأ، قديش استهلك، ومنعه بجدار حماية ويندوز."""
import asyncio
import ctypes
import datetime
import hashlib
import ipaddress
import json
import os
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


_MTA = []


def _keep_com():
    """بدون هالسطر ويندوز بيفكّ مكتبات WinRT من الذاكرة لما خيط تاني يخلّص شغله مع COM، وبينهار البرنامج كله."""
    if not _MTA:
        c = ctypes.c_void_p()
        ctypes.OleDLL("ole32").CoIncrementMTAUsage(ctypes.byref(c))
        _MTA.append(c)


async def _usage(hours):
    from winrt.windows.networking.connectivity import NetworkInformation as N, NetworkUsageStates, TriStates
    st = NetworkUsageStates(TriStates.DO_NOT_CARE, TriStates.DO_NOT_CARE)
    now = datetime.datetime.now(datetime.timezone.utc)
    out = {}

    async def one(p):
        return list(await p.get_attributed_network_usage_async(now - datetime.timedelta(hours=hours), now, st))
    for rows in await asyncio.gather(*(one(p) for p in N.get_connection_profiles()), return_exceptions=True):
        for x in rows if isinstance(rows, list) else ():
            # المجموع بس: ويندوز بيرجّع التنزيل والرفع مقلوبين أحياناً
            out[x.attribution_id] = out.get(x.attribution_id, 0) + x.bytes_received + x.bytes_sent
    return out


def usage(hours=24):
    _keep_com()
    dev, out = _devices(), {}
    for k, v in asyncio.run(_usage(hours)).items():
        if not k:
            kk = "system"
        elif "\\" in k:
            kk = key_of(dos_path(k, dev))
        else:
            kk = k.lower()
        out[kk] = out.get(kk, 0) + v
    return out


class NetMon:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.last = None
        self.use, self.use_ts, self.use_err = {}, 0, False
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

    def _bg(self, exes):
        """الأيقونات والتواقيع والاستهلاك: بالخلفية لأنها أبطأ."""
        if time.time() - self.use_ts > 120:
            try:
                self.use, self.use_err = usage(24), False
            except Exception:  # noqa: BLE001
                self.use_err = True
            self.use_ts = time.time()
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
        exes = [e["path"] for e in live.values() if e["path"]] + list(block.values())
        with self.lock:
            if not (self.job and self.job.is_alive()) and (time.time() - self.use_ts > 120 or any(p not in self.tried for p in exes)):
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
                         "conns": e.get("n", 0), "hosts": len(e.get("hosts", ())), "usage": self.use.get(k), "icon": "net|" + k in self.icons,
                         "unsigned": sig is not None and sig != "Valid", "win": not path or os.path.normcase(path).startswith(WIN + "\\"),
                         "can": self.can_block(path), "blocked": isb, "missing": bool(path) and isb and not os.path.isfile(path)})
        rows.sort(key=lambda r: (not r["blocked"], not (r["unsigned"] and r["conns"]), -(r["usage"] or 0), -r["conns"], r["name"]))
        seen = {r["id"] for r in rows}
        top = sorted(((k, v) for k, v in self.use.items() if k not in seen and v > 1048576), key=lambda x: -x[1])[:12]
        idle = []
        for k, v in top:
            isexe = "\\" in k
            if k == "system":
                nm = "خدمات ويندوز"
            else:
                nm = exe_name(k) if isexe and os.path.isfile(k) else os.path.splitext(os.path.basename(k))[0] if isexe else pkg_name(k)
            idle.append({"id": k, "name": nm, "usage": v})
        return {"rate": rate, "apps": rows, "idle": idle, "fw": firewall_on(), "usage_ts": self.use_ts, "usage_err": self.use_err,
                "total": sum(self.use.values()) if self.use else None, "busy": self.job.is_alive() if self.job else False}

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
