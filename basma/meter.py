# -*- coding: utf-8 -*-
"""عدّاد التنزيل والرفع لكل برنامج.

سجل ويندوز للاستهلاك ما بيحسب التنزيل على بعض الأجهزة، فبنعدّ البايتات لحظياً من مزوّد
Microsoft-Windows-Kernel-Network. ويندوز بيطلب صلاحية المسؤول لهالشي، فبيشتغل بعملية لحالها:
    Basma.exe --meter <المنفذ> <الرمز> <رقم بصمة>
بتبعت العدّ لبصمة كل ثانية، وبتسكّر لحالها لما بصمة يسكّر. ما بتقرأ محتوى الاتصال ولا بتكتب ملفات.
"""
import ctypes as C
import json
import os
import socket
import struct
import sys
import threading
import time
import urllib.request
import uuid

SESSION = "BasmaNetMeter"
PROVIDER = uuid.UUID("7dd42a49-5329-4832-8dfd-43d979153a88").bytes_le
SENT, RECV = {10, 26, 42, 58}, {11, 27, 43, 59}  # TCP وUDP، بالإصدارين 4 و6
V6 = {26, 27, 58, 59}


class Props(C.Structure):
    _fields_ = [("size", C.c_uint32), ("pid", C.c_uint32), ("hist", C.c_uint64), ("ts", C.c_uint64), ("guid", C.c_ubyte * 16),
                ("ctx", C.c_uint32), ("flags", C.c_uint32), ("buf_kb", C.c_uint32), ("min_buf", C.c_uint32), ("max_buf", C.c_uint32),
                ("max_file", C.c_uint32), ("mode", C.c_uint32), ("flush", C.c_uint32), ("enable", C.c_uint32), ("age", C.c_int32),
                ("nbuf", C.c_uint32), ("free", C.c_uint32), ("lost", C.c_uint32), ("written", C.c_uint32), ("log_lost", C.c_uint32),
                ("rt_lost", C.c_uint32), ("thread", C.c_void_p), ("file_off", C.c_uint32), ("name_off", C.c_uint32), ("name", C.c_wchar * 256)]


CALLBACK = C.WINFUNCTYPE(None, C.c_void_p)


class LogFile(C.Structure):
    _fields_ = [("file", C.c_wchar_p), ("name", C.c_wchar_p), ("time", C.c_int64), ("read", C.c_uint32), ("mode", C.c_uint32),
                ("event", C.c_ubyte * 88), ("header", C.c_uint64 * 35), ("buf_cb", C.c_void_p), ("bsize", C.c_uint32), ("filled", C.c_uint32),
                ("lost", C.c_uint32), ("cb", CALLBACK), ("kernel", C.c_uint32), ("ctx", C.c_void_p)]


def exe_of(pid):
    k = C.windll.kernel32
    k.OpenProcess.restype = C.c_void_p
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    buf, n = C.create_unicode_buffer(1024), C.c_uint32(1024)
    ok = k.QueryFullProcessImageNameW(C.c_void_p(h), 0, buf, C.byref(n))
    k.CloseHandle(C.c_void_p(h))
    return buf.value if ok else ""


class Counter:
    """العدّ نفسه، منفصل عن ويندوز عشان ينفحص لحاله."""

    def __init__(self, who=exe_of):
        self.who, self.lock = who, threading.Lock()
        self.rows, self.names, self.far = {}, {}, {}

    def _remote(self, raw):
        r = self.far.get(raw)
        if r is None:
            from .netmon import is_remote
            if len(self.far) > 20000:
                self.far.clear()
            r = self.far[raw] = is_remote(socket.inet_ntop(socket.AF_INET if len(raw) == 4 else socket.AF_INET6, raw))
        return r

    def add(self, eid, data):
        up = eid in SENT
        if not up and eid not in RECV:
            return
        n = 16 if eid in V6 else 4
        if len(data) < 8 + 2 * n:
            return
        pid, size = struct.unpack_from("<II", data)
        # الإنترنت بس: الاتصال جوا الجهاز أو الشبكة المحلية ما بينحسب. IPv6: عنوان الطرف التاني بس
        if not self._remote(data[8:8 + n]) and not (n == 4 and self._remote(data[8 + n:8 + 2 * n])):
            return
        with self.lock:
            p = self.names.get(pid)
            if p is None or time.monotonic() - p[1] > 20:
                p = self.names[pid] = (self.who(pid) or (p[0] if p else ""), time.monotonic())
            r = self.rows.setdefault(p[0], [0, 0])
            r[1 if up else 0] += size

    def take(self):
        with self.lock:
            out, self.rows = self.rows, {}
            if len(self.names) > 4000:
                self.names.clear()
        return [[k, v[0], v[1]] for k, v in out.items()]


class Session:
    def __init__(self, counter):
        self.c, self.a = counter, C.WinDLL("advapi32", use_last_error=True)
        self.h = C.c_uint64()

    def _props(self):
        p = Props()
        p.size, p.flags, p.ctx = C.sizeof(Props), 0x00020000, 1
        p.buf_kb, p.min_buf, p.max_buf, p.flush, p.mode = 128, 16, 128, 1, 0x100  # قراءة لحظية بدون ملف
        p.name_off = Props.name.offset
        return p

    def start(self):
        self.a.ControlTraceW(C.c_uint64(0), SESSION, C.byref(self._props()), 1)  # بقايا تشغيل سابق
        p = self._props()
        e = self.a.StartTraceW(C.byref(self.h), SESSION, C.byref(p))
        if e:
            raise OSError(e, "StartTrace")
        g = (C.c_ubyte * 16).from_buffer_copy(PROVIDER)
        e = self.a.EnableTraceEx2(self.h, C.byref(g), 1, C.c_ubyte(4), C.c_uint64(0x30), C.c_uint64(0), 0, None)
        if e:
            self.stop()
            raise OSError(e, "EnableTrace")
        self.cb = CALLBACK(self._event)
        self.lf = LogFile(name=SESSION, mode=0x10000100, cb=self.cb)
        self.a.OpenTraceW.restype = C.c_uint64
        t = self.a.OpenTraceW(C.byref(self.lf))
        if t == 0xFFFFFFFFFFFFFFFF:
            self.stop()
            raise OSError(C.get_last_error(), "OpenTrace")
        self.t = C.c_uint64(t)
        self.thread = threading.Thread(target=lambda: self.a.ProcessTrace(C.byref(self.t), 1, None, None), daemon=True)
        self.thread.start()

    def _event(self, rec):
        try:
            eid = C.c_uint16.from_address(rec + 40).value
            n = C.c_uint16.from_address(rec + 86).value
            self.c.add(eid, C.string_at(C.c_void_p.from_address(rec + 96).value, min(n, 48)))
        except Exception:  # noqa: BLE001
            pass

    def stop(self):
        if self.h.value:  # برقم الجلسة مش باسمها، عشان ما نوقف جلسة نسخة أحدث
            self.a.ControlTraceW(self.h, None, C.byref(self._props()), 1)
            self.h.value = 0


def post(port, token, body):
    r = urllib.request.Request(f"http://127.0.0.1:{port}/api/conn/meter", json.dumps({"token": token, **body}).encode(),
                               {"X-Basma": "1", "Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=5) as h:
        return json.loads(h.read() or b"{}")


def main(argv):
    """العملية المنفصلة."""
    i = argv.index("--meter")
    port, token, parent = int(argv[i + 1]), argv[i + 2], int(argv[i + 3])
    k = C.windll.kernel32
    k.OpenProcess.restype = C.c_void_p
    ph = k.OpenProcess(0x00100000, False, parent)
    if not ph:
        return
    c = Counter()
    s = Session(c)
    try:
        s.start()
    except OSError as e:
        try:
            post(port, token, {"error": f"{e.strerror} {e.errno}"})
        except (OSError, ValueError):
            pass
        return
    last, miss, rows = time.monotonic(), 0, {}
    try:
        while k.WaitForSingleObject(C.c_void_p(ph), 1000) == 0x102 and s.thread.is_alive():
            for p, d, u in c.take():
                r = rows.setdefault(p, [0, 0])
                r[0] += d
                r[1] += u
            now = time.monotonic()
            try:
                if post(port, token, {"rows": [[p, *v] for p, v in rows.items()], "dt": now - last}).get("stop"):
                    break
                last, miss, rows = now, 0, {}
            except (OSError, ValueError):
                miss += 1  # العدّ بيضل محفوظ للمرة الجاية
                if miss > 10:
                    break
    finally:
        s.stop()


def launch(port, token):
    """بيشغّل العملية. إذا بصمة مش مسؤول، ويندوز بيطلب الموافقة."""
    from .system import is_admin
    frozen = getattr(sys, "frozen", False)
    args = f"{'' if frozen else '-m basma '}--meter {port} {token} {os.getpid()}"
    cwd = os.path.dirname(sys.executable) if frozen else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sh = C.windll.shell32.ShellExecuteW
    sh.restype = C.c_void_p
    r = sh(None, "open" if is_admin() else "runas", sys.executable, args, cwd, 0) or 0
    if r <= 32:
        raise PermissionError("لم تتم الموافقة على صلاحية المسؤول، فلم يبدأ القياس")
