# -*- coding: utf-8 -*-
"""الأجهزة على الشبكة: بنسأل كل عنوان بالشبكة المحلية (ARP)، وبنتذكر الأجهزة اللي شفناها."""
import concurrent.futures as cf
import ctypes
import ipaddress
import os
import socket
import threading
import time
import zlib

EVERY = 600  # الفحص بالخلفية كل 10 دقايق
KINDS = (("phone", ("apple", "samsung", "xiaomi", "huawei", "honor", "oppo", "vivo", "oneplus", "realme", "motorola", "nokia", "tecno", "infinix")),
         ("tv", ("roku", "lg ", "tcl", "hisense", "vizio", "sony", "skyworth")),
         ("printer", ("canon", "epson", "brother", "kyocera", "lexmark", "xerox", "ricoh")),
         ("pc", ("intel", "dell", "lenovo", "asustek", "micro-star", "gigabyte", "hewlett", "hp ", "acer", "realtek", "killer", "rivet")))
NAMES = (("tv", ("chromecast", "bravia", "smart-tv", "smarttv", "appletv", "apple-tv", "roku", "firetv")), ("phone", ("iphone", "ipad", "android", "galaxy", "redmi")),
         ("printer", ("printer",)), ("pc", ("desktop-", "laptop", "macbook")))
_OUI = {}


def vendor(mac):
    if not _OUI:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", "oui.dat"), "rb") as f:
                for line in zlib.decompress(f.read()).decode("utf-8").split("\n"):
                    _OUI[line[:6]] = line[6:]
        except (OSError, zlib.error):
            _OUI["-"] = ""
    return _OUI.get(mac.replace(":", "").upper()[:6], "")


def is_random(mac):
    """عنوان مؤقت بيولّده الهاتف لحاله، فما بيدل على الشركة."""
    return bool(int(mac[:2], 16) & 2)


def arp(ip):
    try:
        dst = int.from_bytes(socket.inet_aton(ip), "little")
        buf, n = (ctypes.c_ubyte * 8)(), ctypes.c_ulong(8)
        if ctypes.windll.iphlpapi.SendARP(dst, 0, ctypes.byref(buf), ctypes.byref(n)) or n.value != 6:
            return None
        mac = ":".join(f"{b:02X}" for b in buf[:6])
        return None if mac in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF") else mac
    except OSError:
        return None


def local_net():
    """عنوان الجهاز وشبكته والراوتر. بدون راوتر ما في إشي نفحصه."""
    import psutil
    from .nettest import adapter
    gw = adapter().get("gw")
    if not gw or gw == "0.0.0.0":
        return None
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((gw, 9))
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    for name, addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family == socket.AF_INET and a.address == ip:
                net = ipaddress.ip_network(f"{ip}/{a.netmask or '255.255.255.0'}", strict=False)
                if not net.is_private:
                    return None
                if net.prefixlen < 24:  # شبكة كبيرة: بنكتفي بالجزء اللي فيه الجهاز
                    net = ipaddress.ip_network(f"{ip}/24", strict=False)
                own = next((x.address.replace("-", ":").upper() for x in addrs if x.family == psutil.AF_LINK), "")
                return {"gw": gw, "ip": ip, "mac": own, "hosts": [str(h) for h in net.hosts()]}
    return None


def host_name(ip):
    try:
        n = socket.gethostbyaddr(ip)[0]
    except OSError:
        return ""
    n = n.split(".")[0]
    return "" if n.replace("-", "").isdigit() or n == ip.split(".")[0] else n


def sweep(net, probe=arp, namer=host_name):
    """{mac: {ip, name}}"""
    found = {}
    with cf.ThreadPoolExecutor(254) as ex:
        for ip, mac in zip(net["hosts"], ex.map(lambda h: probe(h) if h != net["ip"] else None, net["hosts"])):
            if mac:
                found.setdefault(mac, {"ip": ip, "name": ""})
    pool = cf.ThreadPoolExecutor(24)
    jobs = {pool.submit(namer, d["ip"]): m for m, d in found.items()}
    done, _ = cf.wait(jobs, timeout=8)
    for j in done:
        if not j.exception():
            found[jobs[j]]["name"] = j.result()
    pool.shutdown(wait=False, cancel_futures=True)
    return found


class Lan:
    def __init__(self, store, notify=None, net=local_net, scan=sweep):
        self.store, self.notify, self.net, self.scan = store, notify or (lambda *a, **k: None), net, scan
        self.lock = threading.Lock()
        self.busy, self.err, self.cur = False, None, None
        self.thread, self.wake = None, threading.Event()

    def _db(self):
        return self.store.get("lan_nets") or {}

    def ensure(self):
        """المراقبة بالخلفية بس للشبكات اللي المستخدم فعّلها عليها."""
        if any(n.get("watch") for n in self._db().values()) and not (self.thread and self.thread.is_alive()):
            self.thread = threading.Thread(target=self._loop, daemon=True, name="lan-watch")
            self.thread.start()

    def _loop(self):
        while any(n.get("watch") for n in self._db().values()):
            try:
                self.run(auto=True)
            except Exception:  # noqa: BLE001
                pass
            self.wake.wait(EVERY)
            self.wake.clear()

    def start(self):
        with self.lock:
            if self.busy:
                return
            self.busy = True
        threading.Thread(target=self._start, daemon=True).start()

    def _start(self):
        try:
            self.err = None
            self.run(owned=True)
        except Exception:  # noqa: BLE001
            self.err = "تعذّر فحص الشبكة. أعد المحاولة"
        finally:
            self.busy = False

    def run(self, auto=False, owned=False):
        if auto and not owned and self.busy:
            return
        net = self.net()
        if not net:
            self.err, self.cur = "الجهاز غير متصل بشبكة محلية", None
            return
        gm = arp(net["gw"]) if self.net is local_net else net.get("gw_mac")
        if not gm:
            self.err = "لم يرد الراوتر على الفحص. أعد المحاولة"
            return
        if auto and not (self._db().get(gm) or {}).get("watch"):
            return  # شبكة تانية (مقهى أو عمل): ما منفحصها لحالنا
        found = self.scan(net)
        found.setdefault(gm, {"ip": net["gw"], "name": ""})
        now, fresh = time.time(), []
        with self.lock:
            db = self._db()
            n = db.setdefault(gm, {"watch": False, "first": now, "dev": {}})
            first = not n["dev"]
            for mac, d in found.items():
                e = n["dev"].get(mac)
                if not e:
                    e = n["dev"][mac] = {"first": now, "known": first or mac == gm, "label": ""}
                    if not first:
                        fresh.append((mac, d))
                e.update(ip=d["ip"], last=now, name=d["name"] or e.get("name", ""))
            n["scan"], n["gw"] = now, net["gw"]
            # الأجهزة القديمة المؤقتة ما إلها لزوم
            n["dev"] = {m: e for m, e in n["dev"].items() if e.get("label") or now - e["last"] < 60 * 86400}
            self.store.set("lan_nets", db)
        self.cur = {"gm": gm, "ip": net["ip"], "mac": net["mac"]}
        if auto and fresh:
            nm = "، ".join((d["name"] or vendor(m) or d["ip"]) for m, d in fresh[:3])
            self.notify("انضم جهاز جديد إلى شبكتك" if len(fresh) == 1 else f"انضمت أجهزة جديدة إلى شبكتك ({len(fresh)})",
                        f"{nm}\nإذا لم تكن تعرفه، فافتح بصمة لمراجعته.")

    def state(self):
        out = {"busy": self.busy, "error": self.err, "devices": [], "watch": False, "scan": None}
        n = self._db().get((self.cur or {}).get("gm") or "")
        if not n:
            return out
        for mac, e in n["dev"].items():
            v = "" if is_random(mac) else vendor(mac)
            low = v.lower() + " "
            nm = e.get("name", "").lower()
            kind = "router" if mac == self.cur["gm"] else next((k for k, w in NAMES if any(x in nm for x in w)), None) or next((k for k, w in KINDS if any(x in low for x in w)), "phone" if is_random(mac) else "other")
            out["devices"].append({"mac": mac, "ip": e["ip"], "label": e.get("label", ""), "name": e.get("name", ""), "vendor": v, "random": is_random(mac),
                                   "kind": kind, "known": e["known"], "first": e["first"], "last": e["last"], "here": e["last"] >= n["scan"]})
        out["devices"].sort(key=lambda d: (d["known"], not d["here"], d["kind"] != "router", [int(x) for x in d["ip"].split(".")]))
        return {**out, "watch": bool(n.get("watch")), "scan": n["scan"], "me": {"ip": self.cur["ip"], "mac": self.cur["mac"]}, "gw": n["gw"]}

    def _edit(self, fn):
        with self.lock:
            db = self._db()
            n = db.get((self.cur or {}).get("gm") or "")
            if not n:
                raise ValueError("افحص الشبكة أولاً")
            fn(n)
            self.store.set("lan_nets", db)

    def label(self, mac, name=None, known=None, forget=False):
        def fn(n):
            if mac not in n["dev"]:
                raise ValueError("الجهاز غير موجود في القائمة")
            if forget:
                n["dev"].pop(mac)
                return
            if name is not None:
                n["dev"][mac]["label"] = str(name).strip()[:40]
                n["dev"][mac]["known"] = True
            if known is not None:
                n["dev"][mac]["known"] = bool(known)
        self._edit(fn)

    def watch(self, on):
        self._edit(lambda n: n.update(watch=bool(on)))
        self.ensure()
