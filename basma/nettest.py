# -*- coding: utf-8 -*-
"""فحص الإنترنت: بنمشي على الطريق خطوة خطوة (الجهاز، الراوتر، مزود الخدمة، الإنترنت) وبنحدد وين المشكلة.

ما بيشتغل إلا بطلب المستخدم، لأنه قياس السرعة بيستهلك من الباقة وبيتصل بخوادم Cloudflare.
"""
import ctypes
import http.client
import ipaddress
import os
import re
import socket
import ssl
import struct
import threading
import time
from ctypes import wintypes

from .elevate import run_admin_ps
from .system import run_cmd, run_ps

SPEED_HOST = "speed.cloudflare.com"
TARGETS = ("1.1.1.1", "8.8.8.8")
DOWN_CAP, UP_CAP = 150_000_000, 50_000_000   # سقف استهلاك الباقة بالفحص الواحد
DOWN_SEC, UP_SEC = 8.0, 6.0

ip32 = ctypes.WinDLL("iphlpapi")
ip32.IcmpCreateFile.restype = wintypes.HANDLE
ip32.IcmpCloseHandle.argtypes = [wintypes.HANDLE]


class _OPT(ctypes.Structure):
    _fields_ = [("ttl", ctypes.c_ubyte), ("tos", ctypes.c_ubyte), ("flags", ctypes.c_ubyte),
                ("size", ctypes.c_ubyte), ("data", ctypes.c_void_p)]


class _REPLY(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint32), ("status", ctypes.c_uint32), ("rtt", ctypes.c_uint32),
                ("dsize", ctypes.c_ushort), ("res", ctypes.c_ushort), ("data", ctypes.c_void_p), ("opt", _OPT)]


ip32.IcmpSendEcho.argtypes = [wintypes.HANDLE, ctypes.c_uint32, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p,
                              ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD]
ip32.IcmpSendEcho.restype = wintypes.DWORD


def ping(ip, ttl=64, timeout=1000):
    """(وصل؟، العنوان اللي رد، الزمن بالميلي ثانية). ما بدها صلاحيات."""
    h = ip32.IcmpCreateFile()
    if not h or h == ctypes.c_void_p(-1).value:
        return False, None, None
    try:
        data = b"basma-net-check!"
        opt = _OPT(ttl, 0, 0, 0, None)
        buf = ctypes.create_string_buffer(ctypes.sizeof(_REPLY) + len(data) + 64)
        t = time.perf_counter()
        n = ip32.IcmpSendEcho(h, struct.unpack("<I", socket.inet_aton(ip))[0], data, len(data),
                              ctypes.byref(opt), buf, len(buf), timeout)
        ms = (time.perf_counter() - t) * 1000
        if not n:
            return False, None, None
        r = _REPLY.from_buffer_copy(buf)
        return r.status == 0, socket.inet_ntoa(struct.pack("<I", r.addr)), max(ms, 0.1)
    finally:
        ip32.IcmpCloseHandle(h)


def series(ip, n, gap=0.1, stop=None):
    """سلسلة قياسات: الزمن الوسيط، التذبذب، ونسبة الفقدان."""
    times = []
    sent = 0
    for _ in range(n):
        if stop and stop():
            break
        ok, _a, ms = ping(ip)
        sent += 1
        if ok:
            times.append(ms)
        time.sleep(gap)
    if not sent:
        return None
    s = sorted(times)
    return {"ms": round(s[len(s) // 2], 1) if s else None,
            "jitter": round(sum(abs(a - b) for a, b in zip(times, times[1:])) / (len(times) - 1), 1) if len(times) > 1 else 0.0,
            "loss": round((sent - len(times)) / sent * 100, 1), "sent": sent}


def adapter():
    r = run_ps("$r = Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1;"
               "$o = if ($r) { $a = Get-NetAdapter -InterfaceIndex $r.InterfaceIndex;"
               "@{ gw=$r.NextHop; name=$a.Name; desc=$a.InterfaceDescription; medium=[string]$a.PhysicalMediaType; link=[string]$a.LinkSpeed;"
               " dns=@((Get-DnsClientServerAddress -InterfaceIndex $r.InterfaceIndex -AddressFamily IPv4).ServerAddresses) } } else {"
               "@{ up=@(Get-NetAdapter -Physical | Where-Object Status -eq 'Up').Count } }; $o | ConvertTo-Json -Compress", 40) or {}
    return r


def wifi_signal():
    """نسبة إشارة الواي فاي. ممكن ويندوز يمنعها إذا إذن الموقع مطفي، فبنرجّع None."""
    try:
        _rc, txt = run_cmd(["netsh", "wlan", "show", "interfaces"], 15)
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r":\s*(\d{1,3})%", txt)
    return min(100, int(m.group(1))) if m else None


def is_public(ip):
    a = ipaddress.ip_address(ip)
    return a.is_global or a in ipaddress.ip_network("100.64.0.0/10")  # عناوين مشتركة عند مزودي الخدمة


def isp_hop(gw, stop=None):
    for ttl in range(2, 9):
        if stop and stop():
            return None
        _ok, addr, ms = ping(TARGETS[0], ttl=ttl, timeout=900)
        if addr and addr != gw and addr not in TARGETS and is_public(addr):
            return {"ms": round(ms, 1)}
    return None


def dns_check():
    """كم بياخد تحويل اسم الموقع لعنوان، وهل بيشتغل أصلاً."""
    best = None
    ok = 0
    names = ("www.microsoft.com", "www.wikipedia.org", "www.cloudflare.com")
    for n in names:
        out = []
        t = time.perf_counter()
        th = threading.Thread(target=lambda n=n, out=out: out.append(_resolve(n)), daemon=True)
        th.start()
        th.join(4)
        if out and out[0]:
            ok += 1
            ms = (time.perf_counter() - t) * 1000
            best = max(best or 0, ms)
    return {"ok": ok > 0, "ms": round(best, 0) if best is not None else None, "failed": len(names) - ok}


def _resolve(name):
    try:
        return bool(socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM))
    except OSError:
        return False


def captive():
    """صفحة تسجيل دخول (متل شبكات الفنادق) بتعترض الطلب: True. وصول طبيعي: False. ما في وصول: None."""
    try:
        c = http.client.HTTPConnection("www.msftconnecttest.com", timeout=6)
        c.request("GET", "/connecttest.txt", headers={"User-Agent": "Basma"})
        r = c.getresponse()
        body = r.read(200)
        c.close()
        return not (r.status == 200 and body.startswith(b"Microsoft Connect Test"))
    except (OSError, http.client.HTTPException):
        return None


class _Speed:
    """نقل متوازي لمدة محددة، وبنحسب السرعة بعد أول ثانية ونص (لحتى تستقر)."""

    def __init__(self, up, stop, tick):
        self.up, self.stop, self.tick = up, stop, tick
        self.total = 0
        self.lock = threading.Lock()
        self.end = 0
        self.cap = UP_CAP if up else DOWN_CAP
        self.err = None

    def _add(self, n):
        with self.lock:
            self.total += n
            return self.total < self.cap and time.monotonic() < self.end and not self.stop()

    def _worker(self):
        ctx = ssl.create_default_context()
        block = os.urandom(65536)
        try:
            while time.monotonic() < self.end and self.total < self.cap and not self.stop():
                c = http.client.HTTPSConnection(SPEED_HOST, timeout=8, context=ctx)
                try:
                    if self.up:
                        size = 10_000_000
                        c.putrequest("POST", "/__up")
                        c.putheader("Content-Length", str(size))
                        c.putheader("User-Agent", "Basma")
                        c.endheaders()
                        sent = 0
                        while sent < size:
                            c.send(block)
                            sent += len(block)
                            if not self._add(len(block)):
                                return
                        c.getresponse().read()
                    else:
                        c.request("GET", "/__down?bytes=25000000", headers={"User-Agent": "Basma"})
                        r = c.getresponse()
                        if r.status != 200:
                            self.err = r.status
                            return
                        while True:
                            b = r.read(65536)
                            if not b:
                                break
                            if not self._add(len(b)):
                                return
                finally:
                    c.close()
        except (OSError, http.client.HTTPException) as e:
            self.err = self.err or type(e).__name__

    def run(self):
        dur = UP_SEC if self.up else DOWN_SEC
        start = time.monotonic()
        self.end = start + dur
        ths = [threading.Thread(target=self._worker, daemon=True) for _ in range(4)]
        for t in ths:
            t.start()
        marks = [(start, 0)]
        while any(t.is_alive() for t in ths) and time.monotonic() < self.end + 0.5 and not self.stop():
            time.sleep(0.2)
            now = time.monotonic()
            marks.append((now, self.total))
            a = next((m for m in marks if m[0] >= now - 1.5), marks[0])
            if now > a[0]:
                self.tick(min(1.0, (now - start) / dur), (self.total - a[1]) * 8 / (now - a[0]) / 1e6)
        last = marks[-1]
        base = next((m for m in marks if m[0] >= start + 1.5), marks[0])
        if last[0] - base[0] < 1.0:
            base = marks[0]
        if last[0] <= base[0] or last[1] < 50_000:
            return None
        return round((last[1] - base[1]) * 8 / (last[0] - base[0]) / 1e6, 1)


def diagnose(d):
    """من القياسات لنتيجة وحدة واضحة. مكان المشكلة: pc | router | isp | net | dns | None."""
    st = {"pc": "good", "router": "good", "isp": "good", "net": "good"}

    def out(where, title, tips, sev="bad"):
        if where in st:
            st[where] = sev
            order = ["pc", "router", "isp", "net"]
            if sev == "bad":
                for k in order[order.index(where) + 1:]:
                    st[k] = "off"
        return {"where": where, "sev": sev, "title": title, "tips": tips, "nodes": st}

    a, gw, net = d.get("adapter") or {}, d.get("gw"), d.get("net")
    online = bool(net and net["ms"] is not None) or d.get("captive") is False
    if not a.get("gw") and not online:
        return out("pc", "جهازك غير متصل بأي شبكة", ["صِل جهازك بشبكة Wi-Fi أو بكبل الشبكة.", "تأكد من إيقاف وضع الطيران."])
    if d.get("captive") is True:
        return out("net", "تتطلب الشبكة تسجيل الدخول", ["افتح المتصفح وأكمل صفحة تسجيل الدخول الخاصة بالشبكة، ثم أعد الفحص."])
    gw_seen = bool(gw and gw["ms"] is not None)
    if not online:
        if d.get("dns", {}).get("ok"):
            return out("net", "تعذّر الوصول إلى الإنترنت", ["قد يمنع جدار حماية أو شبكة VPN الاتصال. أوقفها مؤقتاً ثم أعد الفحص."])
        if not gw_seen:
            return out("router", "لا يستجيب الراوتر", ["أعد تشغيل الراوتر وانتظر دقيقتين.", "اقترب من الراوتر أو استخدم كبل الشبكة."])
        return out("isp", "الراوتر يعمل، لكن الإنترنت لا يصل إليه",
                   ["أعد تشغيل الراوتر وانتظر دقيقتين.", "إذا استمرت المشكلة، فتواصل مع مزود الخدمة."])
    if d.get("dns") and not d["dns"]["ok"]:
        return out("dns", "الإنترنت يعمل، لكن خادم DNS لا يستجيب",
                   ["امسح ذاكرة DNS من الإصلاحات السريعة.", "أعد تشغيل الراوتر، أو غيّر خادم DNS إلى 1.1.1.1 من إعدادات الشبكة."])
    sig = d.get("signal")
    if gw_seen and (gw["loss"] >= 5 or gw["ms"] > 40):
        wifi = d.get("wifi")
        return out("router", "الاتصال ضعيف بين جهازك والراوتر",
                   (["اقترب من الراوتر أو استخدم كبل الشبكة.", "إذا كان الراوتر يدعم شبكة 5GHz، فاتصل بها."] if wifi
                    else ["افصل كبل الشبكة ثم أعد توصيله، أو جرّب كبلاً آخر.", "أعد تشغيل الراوتر."]), "warn")
    if sig is not None and sig < 40:
        return out("router", "إشارة Wi-Fi ضعيفة", ["اقترب من الراوتر أو أبعد الحواجز بينه وبين جهازك.", "استخدم كبل الشبكة للأعمال المهمة."], "warn")
    if net and net["ms"] is not None and (net["loss"] >= 3 or net["ms"] > 150):
        return out("isp", "الاتصال بالإنترنت غير مستقر خارج منزلك",
                   ["أعد الفحص في وقت آخر للتأكد من تكرار المشكلة.", "إذا تكررت، فأرسل هذه النتائج إلى مزود الخدمة."], "warn")
    if d.get("dns", {}).get("ms") and d["dns"]["ms"] > 400:
        return out("dns", "فتح المواقع بطيء بسبب خادم DNS",
                   ["امسح ذاكرة DNS من الإصلاحات السريعة.", "جرّب خادم DNS أسرع مثل 1.1.1.1 من إعدادات الشبكة."], "warn")
    if d.get("load_ms") and net and net["ms"] is not None and d["load_ms"] - net["ms"] > 150:
        return out("router", "تتأخر الاستجابة عند تحميل الملفات",
                   ["أوقف التنزيلات أثناء الألعاب والمكالمات.", "إذا كان الراوتر يدعم QoS، ففعّله من إعداداته."], "warn")
    return out(None, "اتصالك يعمل جيداً", [], "good")


class NetTest:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.phase = "idle"  # idle | running | done
        self.step = ""
        self.pct = 0
        self.live = None
        self.cur = {}
        self.cancel_flag = False
        self.fixing = None

    def state(self):
        log = self.store.get("net_log") or []
        return {"phase": self.phase, "step": self.step, "pct": round(self.pct), "live": self.live, "cur": self.cur,
                "result": log[-1] if log else None, "log": list(reversed(log))[1:8], "fixing": self.fixing}

    def start(self, speed=True):
        with self.lock:
            if self.phase == "running":
                raise RuntimeError("يوجد فحص قيد التنفيذ")
            self.phase, self.pct, self.live, self.cur, self.cancel_flag = "running", 0, None, {}, False
        threading.Thread(target=self._run, args=(speed,), daemon=True).start()

    def cancel(self):
        self.cancel_flag = True

    def _set(self, step, pct):
        self.step, self.pct = step, pct

    def _run(self, speed):
        stop = lambda: self.cancel_flag  # noqa: E731
        d = {"ts": time.time(), "speed": speed}
        try:
            self._set("adapter", 3)
            a = d["adapter"] = adapter()
            d["wifi"] = "802.11" in (a.get("medium") or "")
            d["signal"] = wifi_signal() if d["wifi"] else None
            self._set("router", 15)
            gw = a.get("gw")
            d["gw"] = series(gw, 12, 0.08, stop) if gw and gw != "0.0.0.0" else None
            self._set("isp", 25)
            d["isp"] = isp_hop(gw, stop) if gw else None
            self._set("net", 33)
            d["net"] = series(TARGETS[0], 20, 0.08, stop)
            if d["net"] and d["net"]["ms"] is None:
                d["net"] = series(TARGETS[1], 8, 0.08, stop)
            d["dns"] = dns_check()
            d["captive"] = captive()
            self.cur = {"ms": (d["net"] or {}).get("ms"), "loss": (d["net"] or {}).get("loss")}
            if speed and not stop() and d["dns"]["ok"] and d["captive"] is not True:
                self._set("down", 45)
                loads = []
                done = threading.Event()

                def under_load():
                    done.wait(1.5)
                    while not done.is_set():
                        ok, _x, ms = ping(TARGETS[0])
                        if ok:
                            loads.append(ms)
                        done.wait(0.2)
                th = threading.Thread(target=under_load, daemon=True)
                th.start()
                s = _Speed(False, stop, lambda f, v: (setattr(self, "pct", 45 + f * 28), setattr(self, "live", round(v, 1))))
                d["down"] = s.run()
                done.set()
                th.join(2)
                d["load_ms"] = round(sorted(loads)[len(loads) // 2], 1) if loads else None
                self.cur = {**self.cur, "down": d["down"]}
                used = s.total
                if not stop():
                    self._set("up", 74)
                    self.live = None
                    s = _Speed(True, stop, lambda f, v: (setattr(self, "pct", 74 + f * 24), setattr(self, "live", round(v, 1))))
                    d["up"] = s.run()
                    used += s.total
                d["used"] = used
                d["speed_failed"] = d.get("down") is None
            if stop():
                self.phase = "done" if self.store.get("net_log") else "idle"
                return
            d["diag"] = diagnose(d)
            # ما بنحتفظ بعناوين الشبكة بالسجل
            d["adapter"] = {k: a.get(k) for k in ("name", "desc", "link", "gw")} if a else {}
            d["has_gw"] = bool(d["adapter"].pop("gw", None))
            self.store.set("net_log", ((self.store.get("net_log") or []) + [d])[-20:])
            self.phase = "done"
        except Exception as e:  # noqa: BLE001
            self.step = f"error:{e}"
            self.phase = "done" if self.store.get("net_log") else "idle"
        finally:
            self.live = None

    # ------------------------------------------------ إصلاحات سريعة
    def fix(self, kind):
        if self.fixing:
            raise RuntimeError("يوجد إصلاح قيد التنفيذ")
        self.fixing = kind
        try:
            if kind == "dns":
                rc, _t = run_cmd(["ipconfig", "/flushdns"], 30)
                if rc:
                    raise RuntimeError("تعذّر مسح ذاكرة DNS")
            elif kind == "adapter":
                name = adapter().get("name")
                if not name:
                    raise RuntimeError("لم يُعثر على محوّل شبكة متصل")
                r = run_admin_ps("Restart-NetAdapter -Name $P.n -Confirm:$false -ErrorAction Stop\nDone @{ ok = $true }", {"n": name}, timeout=90)
                if not (r or {}).get("ok"):
                    raise RuntimeError("تعذّرت إعادة تشغيل محوّل الشبكة")
            elif kind == "settings":
                os.startfile("ms-settings:network-status")
            else:
                raise ValueError("إجراء غير معروف")
        finally:
            self.fixing = None
        return {"ok": True}
