# -*- coding: utf-8 -*-
"""الربط مع الجوال: استقبال نسخ الصور والملفات وحالة الجوال على الشبكة المحلية.

خادم منفصل عن خادم الواجهة، بيشتغل بس إذا المستخدم فعّله. الاتصال TLS بشهادة ذاتية،
وبصمتها جوّا رمز QR فالجوال بيرفض أي خادم تاني. الربط برمز لمرة وحدة، وبعده سر خاص بكل جوال.
"""
import base64
import datetime
import hashlib
import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote

PORTS = range(8830, 8840)
PAIR_S = 300
TMP = ".basma-tmp"
MAX_JSON = 32 * 1024 * 1024
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_VIRTUAL = re.compile(r"vethernet|virtualbox|vmware|hyper-v|wsl|docker|loopback|tap|tun|vpn|zerotier|tailscale", re.I)


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def safe_part(s):
    """اسم واحد صالح لويندوز، بدون أي طريقة للخروج من المجلد."""
    s = _BAD.sub("_", str(s)).strip().rstrip(". ")[:120].rstrip(". ")
    if not s or s in (".", ".."):
        return "_"
    return "_" + s if s.split(".")[0].strip().lower() in _RESERVED else s


def safe_rel(path):
    parts = [p for p in re.split(r"[\\/]+", str(path)) if p.strip()]
    if not parts:
        raise ValueError("مسار فارغ")
    name = parts[-1]
    stem, ext = os.path.splitext(name)
    # الامتداد بيضل حتى لو الاسم طويل
    parts[-1] = stem[:110 - len(ext[:12])] + ext[:12]
    return os.path.join(*[safe_part(p) for p in parts[-6:]])


def addresses():
    """عناوين الجهاز على الشبكة المحلية، والأرجح أولاً."""
    out = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # ما بيبعت إشي، بس بيحدد كرت الشبكة المستعمل
            out.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        import psutil
        up = psutil.net_if_stats()
        for name, addrs in psutil.net_if_addrs().items():
            if _VIRTUAL.search(name) or not (up.get(name) and up[name].isup):
                continue
            out += [a.address for a in addrs if a.family == socket.AF_INET]
    except Exception:
        pass
    ok = []
    for a in out:
        ip = ipaddress.ip_address(a)
        if ip.is_private and not ip.is_loopback and not ip.is_link_local and a not in ok:
            ok.append(a)
    return ok[:4]


class PhoneLink:
    def __init__(self, base, default_folder, host=None):
        self.dir = os.path.join(base, "phone")
        self.default_folder = default_folder
        self.host = host or os.environ.get("BASMA_PHONE_HOST") or "0.0.0.0"
        self.lock = threading.RLock()
        self.server = None
        self.error = None
        self.pair = None  # {"token","until"}
        self.active = {}  # حالة النسخ الجارية لكل جوال، بالذاكرة بس
        self._path = os.path.join(self.dir, "state.json")
        self.st = {"on": False, "devices": {}}
        try:
            with open(self._path, encoding="utf-8") as f:
                self.st.update(json.load(f))
        except (OSError, ValueError):
            pass

    # ------------------------------------------------------------ تخزين
    def _save(self):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self._path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.st, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self._path)

    def _seen_path(self, did):
        return os.path.join(self.dir, f"seen-{did}.txt")

    def _seen(self, did):
        d = self.active.setdefault(did, {})
        if "seen" not in d:
            try:
                with open(self._seen_path(did), encoding="utf-8") as f:
                    d["seen"] = set(f.read().split())
            except OSError:
                d["seen"] = set()
        return d["seen"]

    # ------------------------------------------------------------ شهادة
    def _cert(self):
        cp, kp = os.path.join(self.dir, "cert.pem"), os.path.join(self.dir, "key.pem")
        if not (os.path.exists(cp) and os.path.exists(kp)):
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.x509.oid import NameOID
            os.makedirs(self.dir, exist_ok=True)
            key = ec.generate_private_key(ec.SECP256R1())
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Basma")])
            now = datetime.datetime.now(datetime.timezone.utc)
            cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                    .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=2))
                    .not_valid_after(now + datetime.timedelta(days=3650)).sign(key, hashes.SHA256()))
            with open(kp, "wb") as f:
                f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            with open(cp, "wb") as f:
                f.write(cert.public_bytes(serialization.Encoding.PEM))
        with open(cp, encoding="ascii") as f:
            fp = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).digest()
        return cp, kp, fp

    # ------------------------------------------------------------ تشغيل
    def ensure(self):
        """عند إقلاع بصمة: يرجع يشتغل إذا كان مفعّل."""
        if self.st["on"]:
            try:
                self.start()
            except Exception as e:
                self.error = str(e)

    def start(self):
        with self.lock:
            if self.server:
                return
            cp, kp, self.fp = self._cert()
            self._sweep()
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(cp, kp)
            link = self

            class S(ThreadingHTTPServer):
                allow_reuse_address = False
                daemon_threads = True

                def finish_request(self, sock, addr):
                    # المصافحة بخيط الاتصال نفسه، فاتصال معلّق ما بيوقف غيره
                    ip = ipaddress.ip_address(addr[0])
                    if not (ip.is_private or ip.is_loopback):
                        return
                    sock.settimeout(30)
                    try:
                        with ctx.wrap_socket(sock, server_side=True) as t:
                            _Handler(t, addr, self, link)
                    except (OSError, ssl.SSLError):
                        pass

                def handle_error(self, *a):
                    pass

            for port in PORTS:
                try:
                    self.server = S((self.host, port), _Handler)
                    break
                except OSError:
                    continue
            if not self.server:
                raise RuntimeError("تعذّر تشغيل الاستقبال: المنافذ مشغولة")
            self.port = self.server.server_address[1]
            self.error = None
            threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _sweep(self):
        """بقايا ملفات ناقصة من مرة انطفى فيها بصمة بنص النسخ."""
        for d in self.st["devices"].values():
            t = os.path.join(d["folder"], TMP)
            try:
                for f in os.listdir(t):
                    if re.fullmatch(r"[0-9a-f]{16}\.part", f):
                        os.remove(os.path.join(t, f))
                os.rmdir(t)
            except OSError:
                pass

    def stop(self):
        with self.lock:
            s, self.server, self.pair = self.server, None, None
        if s:
            s.shutdown()
            s.server_close()

    def set_on(self, on):
        if on:
            self.start()
        else:
            self.stop()
        with self.lock:
            self.st["on"] = bool(on)
            self._save()

    # ------------------------------------------------------------ ربط
    def begin_pair(self):
        if not self.server:
            self.set_on(True)
        ips = addresses() or (["127.0.0.1"] if self.host == "127.0.0.1" else [])
        if not ips:
            raise RuntimeError("الكمبيوتر غير متصل بشبكة محلية")
        with self.lock:
            self.pair = {"token": secrets.token_bytes(16), "until": time.time() + PAIR_S, "ips": ips}

    def cancel_pair(self):
        with self.lock:
            self.pair = None

    def _pair_view(self):
        p = self.pair
        if not p or p["until"] < time.time():
            self.pair = None
            return None
        if "svg" not in p:
            import segno
            p["uri"] = (f"basma://pair?h={','.join(p['ips'])}&p={self.port}&f={b64(self.fp)}&t={b64(p['token'])}"
                        f"&n={quote(socket.gethostname()[:40])}")
            buf = io.BytesIO()
            segno.make(p["uri"], error="m", micro=False).save(buf, kind="svg", omitsize=True, border=4, dark="#0a0c1f", light="#ffffff", xmldecl=False)
            p["svg"] = buf.getvalue().decode("utf-8")
        return {"svg": p["svg"], "uri": p["uri"], "left": int(p["until"] - time.time())}

    def do_pair(self, token, name):
        with self.lock:
            p = self.pair
            if not p or p["until"] < time.time() or not hmac.compare_digest(p["token"], token):
                return None
            self.pair = None
            did, secret = secrets.token_hex(8), secrets.token_bytes(32)
            name = safe_part(name)[:40]
            used = {d["name"] for d in self.st["devices"].values()}
            base, i = name, 2
            while name in used:
                name, i = f"{base} {i}", i + 1
            self.st["devices"][did] = {"name": name, "hash": hashlib.sha256(secret).hexdigest(), "paired": time.time(),
                                       "folder": os.path.join(self.default_folder, name), "files": 0, "bytes": 0}
            self._save()
            return {"id": did, "secret": b64(secret)}

    def auth(self, did, secret):
        d = self.st["devices"].get(did)
        try:
            raw = base64.urlsafe_b64decode(secret + "=" * (-len(secret) % 4))
        except Exception:
            return None
        return d if d and hmac.compare_digest(d["hash"], hashlib.sha256(raw).hexdigest()) else None

    def forget(self, did):
        with self.lock:
            if self.st["devices"].pop(did, None):
                self._save()
            self.active.pop(did, None)
            try:
                os.remove(self._seen_path(did))
            except OSError:
                pass

    def set_folder(self, did, folder):
        if not os.path.isdir(folder):
            raise ValueError("المجلد غير موجود")
        with self.lock:
            d = self.st["devices"].get(did)
            if not d:
                raise ValueError("الجوال غير مربوط")
            d["folder"] = os.path.join(folder, d["name"])
            # مكان جديد: لازم كل الملفات تنتسخ له من الأول
            self.active.pop(did, None)
            try:
                os.remove(self._seen_path(did))
            except OSError:
                pass
            self._save()

    # ------------------------------------------------------------ نسخ
    @staticmethod
    def key(path, size, mtime):
        return hashlib.sha256(f"{path}\n{int(size)}\n{int(mtime)}".encode("utf-8")).hexdigest()[:32]

    def missing(self, did, files):
        with self.lock:
            seen = set(self._seen(did))
        need = [i for i, f in enumerate(files) if self.key(f[0], f[1], f[2]) not in seen]
        a = self.active.setdefault(did, {})
        a.update(total=len(need), done=0, last=time.time())
        return need

    def free(self, did):
        p = os.path.abspath(self.st["devices"][did]["folder"])
        while not os.path.isdir(p) and os.path.dirname(p) != p:
            p = os.path.dirname(p)
        return max(0, shutil.disk_usage(p).free - 500 * 1024 * 1024)

    def receive(self, did, path, size, mtime, stream):
        d = self.st["devices"][did]
        root = os.path.abspath(d["folder"])
        dest = os.path.abspath(os.path.join(root, safe_rel(path)))
        if os.path.commonpath([root, dest]) != root:
            raise ValueError("مسار غير صالح")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if shutil.disk_usage(root).free < size + 500 * 1024 * 1024:
            raise OSError(28, "المساحة على الكمبيوتر لا تكفي")
        os.makedirs(os.path.join(root, TMP), exist_ok=True)
        tmp = os.path.join(root, TMP, secrets.token_hex(8) + ".part")
        left = size
        try:
            with open(tmp, "xb") as f:
                while left:
                    b = stream.read(min(left, 1 << 20))
                    if not b:
                        raise ConnectionError("انقطع الاتصال")
                    f.write(b)
                    left -= len(b)
                    self.active.setdefault(did, {})["last"] = time.time()
                f.flush()
                os.fsync(f.fileno())
            if mtime > 0:
                os.utime(tmp, (mtime, mtime))
            stem, ext = os.path.splitext(dest)
            with self.lock:
                n = 2
                # ما بنكتب فوق ملف موجود أبداً
                while os.path.exists(dest):
                    dest, n = f"{stem} ({n}){ext}", n + 1
                os.rename(tmp, dest)
                k = self.key(path, size, mtime)
                self._seen(did).add(k)
                with open(self._seen_path(did), "a", encoding="utf-8") as f:
                    f.write(k + "\n")
                d["files"] += 1
                d["bytes"] += size
                a = self.active[did]
                a["done"] = a.get("done", 0) + 1
                a["last"] = time.time()
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def finish(self, did, ok):
        with self.lock:
            d = self.st["devices"][did]
            if ok:
                d["synced"] = time.time()
            self.active.setdefault(did, {}).update(total=0, done=0)
            self._save()
            try:
                os.rmdir(os.path.join(d["folder"], TMP))
            except OSError:
                pass

    def set_status(self, did, s):
        keep = {}
        for k in ("battery", "charging", "temp", "free", "total", "score", "patch", "model"):
            v = s.get(k)
            if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) < 60):
                keep[k] = v
        with self.lock:
            self.st["devices"][did]["status"] = {**keep, "ts": time.time()}
            self._save()

    # ------------------------------------------------------------ للواجهة
    def state(self):
        with self.lock:
            devs = []
            for did, d in self.st["devices"].items():
                a = self.active.get(did) or {}
                live = a.get("total") and time.time() - a.get("last", 0) < 60
                devs.append({"id": did, **{k: d.get(k) for k in ("name", "folder", "files", "bytes", "synced", "paired", "status")},
                             "total": a["total"] if live else 0, "done": a.get("done", 0) if live else 0})
            return {"on": bool(self.server), "error": self.error, "devices": devs, "pair": self._pair_view(), "ips": addresses() if self.server else []}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Basma", ""

    def __init__(self, sock, addr, server, link):
        self.link = link
        self.left, self.trusted = 0, False
        super().__init__(sock, addr, server)

    def read(self, n):
        """قراءة من جسم الطلب مع عدّ الباقي منه."""
        b = self.rfile.read(min(n, self.left))
        self.left -= len(b)
        return b

    def _drain(self):
        """بيقرأ باقي الجسم (بحدّ) قبل التسكير، وإلا بينقطع الاتصال قبل ما يوصل الرد للجوال."""
        left = 64 * 1024 * 1024 if self.trusted else 64 * 1024
        while self.left > 0 and left > 0:
            b = self.read(min(1 << 16, left))
            if not b:
                break
            left -= len(b)

    def log_message(self, *a):
        pass

    def _out(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        if self.left:
            try:
                self._drain()
            except OSError:
                pass
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        if code != 200:
            # جسم الطلب ممكن يكون ما انقرأ كله، فما بنكمّل على نفس الاتصال
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(b)

    def _len(self):
        n = self.headers.get("Content-Length") or ""
        return int(n) if n.isdigit() else -1

    def _json(self):
        n = self._len()
        if not 0 <= n <= MAX_JSON:
            raise ValueError("size")
        return json.loads(self.read(n).decode("utf-8"))

    def do_POST(self):
        L = self.link
        self.left, self.trusted = max(0, self._len()), False
        try:
            if self.path == "/pair":
                if self._len() > 4096:
                    return self._out({"error": "bad"}, 400)
                b = self._json()
                t = str(b.get("token", ""))
                time.sleep(.3)
                r = L.do_pair(base64.urlsafe_b64decode(t + "=" * (-len(t) % 4)), str(b.get("name") or "جوال"))
                return self._out(r) if r else self._out({"error": "pair"}, 403)
            did = self.headers.get("X-Basma-Device") or ""
            if not L.auth(did, self.headers.get("X-Basma-Secret") or ""):
                return self._out({"error": "auth"}, 401)
            self.trusted = True
            if self.path == "/status":
                L.set_status(did, self._json())
                return self._out({"ok": True})
            if self.path == "/have":
                files = [(str(f[0]), int(f[1]), int(f[2])) for f in self._json()["files"]]
                return self._out({"need": L.missing(did, files), "free": L.free(did)})
            if self.path == "/file":
                n = self._len()
                if n < 0:
                    return self._out({"error": "length"}, 411)
                L.receive(did, unquote(self.headers.get("X-Path") or ""), n, int(self.headers.get("X-Time") or 0), self)
                return self._out({"ok": True})
            if self.path == "/finish":
                L.finish(did, bool(self._json().get("ok")))
                return self._out({"ok": True})
            return self._out({"error": "not found"}, 404)
        except (ValueError, KeyError, TypeError, IndexError):
            self._out({"error": "bad"}, 400)
        except ConnectionError:
            self.close_connection = True
        except OSError as e:
            self._out({"error": "space" if e.errno == 28 else "write"}, 507)
