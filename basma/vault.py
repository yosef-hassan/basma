# -*- coding: utf-8 -*-
"""خزنة الملفات: مجلد عادي على القرص، وكل ملف جواته مشفّر لحاله بـ AES-256-GCM.

شكل المجلد:
  vault.json       ترويسة: إعدادات الاشتقاق، والمفتاح الرئيسي مغلّف بكلمة المرور ومفتاح الاسترداد (و Hello)
  index.bvi        فهرس مشفّر: الأسماء والأحجام والتواريخ
  <عشوائي>.bvault  محتوى ملف واحد

قواعد ما بنكسرها:
  - ما بنمحي أصل ملف إلا بعد ما نفك النسخة المشفّرة ونقارنها، والفهرس ينحفظ على القرص.
  - ما بنمحي نسخة مفتوحة إلا إذا ما تغيّرت، أو تغييراتها انحفظت بالخزنة.
"""
import base64
import ctypes
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import stat
import string
import struct
import threading
import time
import unicodedata
import uuid
from ctypes import wintypes

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from . import shred
from .guard import EXEC
from .store import data_dir

MAGIC = b"BVLT1\x00"
CHUNK = 1024 * 1024
FOLDER = "خزنة بصمة"
BACKUP = "نسخة خزنة بصمة"
KDF = {"n": 2 ** 17, "r": 8, "p": 1}
MIN_PW = 10
IDLE_CHOICES = (1, 5, 15, 30)
BLOB_RE = re.compile(r"^[0-9a-f]{32}$")
JUNK = re.compile(r"^(~\$|~|\.~lock)|\.(tmp|temp|bak~|swp)$", re.I)  # ملفات مؤقتة بتعملها برامج التحرير


class VaultError(Exception):
    pass


class Stopped(Exception):
    pass


# ------------------------------------------------------------------ التشفير
def _hkdf(key, info, salt=None):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=info).derive(bytes(key))


def _scrypt(pw, salt, p):
    n, r, k = int(p["n"]), int(p["r"]), int(p["p"])
    # الترويسة مش مشفّرة، فما منقبل قيم بتعلّق الجهاز أو بتضعف الاشتقاق
    if not (2 ** 15 <= n <= 2 ** 20 and n & (n - 1) == 0 and r == 8 and 1 <= k <= 4):
        raise VaultError("إعدادات الخزنة تالفة")
    return Scrypt(salt=salt, length=32, n=n, r=r, p=k).derive(unicodedata.normalize("NFC", pw).encode("utf-8"))


def _b(x):
    return base64.b64encode(x).decode()


def _u(x):
    return base64.b64decode(x)


def _wrap(kek, master, aad):
    n = os.urandom(12)
    return _b(n + AESGCM(kek).encrypt(n, bytes(master), aad))


def _unwrap(kek, blob, aad):
    raw = _u(blob)
    return bytearray(AESGCM(kek).decrypt(raw[:12], raw[12:], aad))


def new_recovery():
    t = base64.b32encode(secrets.token_bytes(20)).decode()  # 160 بت
    return "-".join(t[i:i + 4] for i in range(0, 32, 4))


def _norm_recovery(s):
    s = re.sub(r"[^A-Z2-7]", "", str(s).upper().replace("0", "O").replace("1", "I").replace("8", "B"))
    if len(s) != 32:
        raise VaultError("مفتاح الاسترداد غير مكتمل")
    return s.encode()


def _nonce(i, last):
    return struct.pack(">11sB", i.to_bytes(11, "big"), last)


def file_base(master, bid):
    return _hkdf(master, b"basma-file" + bid.encode())


def file_key(master, bid, salt):
    return _hkdf(file_base(master, bid), b"basma-data", salt)


def encrypt_stream(src, dst, key, bid, salt, tick=None):
    """بنشفّر كتلة كتلة. آخر كتلة إلها علامة، فأي قص أو ترتيب مختلف بينكشف عند الفك."""
    g = AESGCM(key)
    h = hashlib.sha256()
    dst.write(MAGIC + salt)
    aad = bid.encode()
    size = i = 0
    cur = src.read(CHUNK)
    while True:
        nxt = src.read(CHUNK) if len(cur) == CHUNK else b""
        last = not nxt
        dst.write(g.encrypt(_nonce(i, last), cur, aad))
        h.update(cur)
        size += len(cur)
        if tick:
            tick(len(cur))
        if last:
            return size, h.digest()
        cur, i = nxt, i + 1


def decrypt_stream(src, bid, get_key, dst=None, tick=None):
    head = src.read(len(MAGIC) + 16)
    if head[:len(MAGIC)] != MAGIC or len(head) != len(MAGIC) + 16:
        raise InvalidTag
    g = AESGCM(get_key(head[len(MAGIC):]))
    h = hashlib.sha256()
    aad = bid.encode()
    size = i = 0
    cur = src.read(CHUNK + 16)
    while True:
        if len(cur) < 16:
            raise InvalidTag
        nxt = src.read(CHUNK + 16) if len(cur) == CHUNK + 16 else b""
        last = not nxt
        pt = g.decrypt(_nonce(i, last), cur, aad)
        h.update(pt)
        size += len(pt)
        if dst:
            dst.write(pt)
        if tick:
            tick(len(pt))
        if last:
            return size, h.digest()
        cur, i = nxt, i + 1


def _write(path, data):
    """كتابة كاملة أو ولا إشي: ملف جنبه وبعدين تبديل."""
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ------------------------------------------------------------------ ويندوز
class _LII(ctypes.Structure):
    _fields_ = [("cb", wintypes.UINT), ("t", wintypes.DWORD)]


def input_idle():
    """من كم ثانية ما حدا لمس الماوس أو الكيبورد."""
    i = _LII(ctypes.sizeof(_LII), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(i)):
        return 0
    return ((ctypes.windll.kernel32.GetTickCount() - i.t) & 0xFFFFFFFF) / 1000


def session_locked():
    wts = ctypes.windll.wtsapi32
    p, n = ctypes.c_void_p(), wintypes.DWORD()
    if not wts.WTSQuerySessionInformationW(None, wintypes.DWORD(0xFFFFFFFF), 25, ctypes.byref(p), ctypes.byref(n)):
        return False
    try:
        return n.value >= 20 and struct.unpack_from("<i", ctypes.string_at(p, 20), 16)[0] == 0
    finally:
        wts.WTSFreeMemory(p)


_POWER_CB = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p)


class _POWER(ctypes.Structure):
    _fields_ = [("cb", _POWER_CB), ("ctx", ctypes.c_void_p)]


def on_suspend(fn):
    """بينادي fn قبل ما ينام الجهاز. لازم نحتفظ بالقيمة الراجعة."""
    def cb(_c, kind, _s):
        if kind == 4:  # PBT_APMSUSPEND
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
        return 0
    p = _POWER(_POWER_CB(cb), None)
    h = ctypes.c_void_p()
    ctypes.windll.powrprof.PowerRegisterSuspendResumeNotification(2, ctypes.byref(p), ctypes.byref(h))
    return p, h


def shield(on, title="بصمة"):
    """بيمنع لقطات الشاشة ومشاركتها من إظهار نافذة بصمة."""
    u = ctypes.windll.user32
    pid = os.getpid()
    done = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _l):
        w = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(w))
        if w.value == pid:
            b = ctypes.create_unicode_buffer(64)
            u.GetWindowTextW(h, b, 64)
            if b.value == title and u.SetWindowDisplayAffinity(h, 0x11 if on else 0):
                done.append(h)
        return True
    u.EnumWindows(each, 0)
    return bool(done)


# ------------------------------------------------------------------ Windows Hello
def _hello_run(coro):
    import asyncio
    out = {}

    def run():  # بخيط لحاله، لأنه خيوط الواجهة إلها إعداد COM مختلف
        try:
            out["v"] = asyncio.run(coro)
        except Exception as e:  # noqa: BLE001
            out["e"] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(120)
    if "e" in out:
        raise VaultError("تعذّر استخدام Windows Hello") from out["e"]
    if "v" not in out:
        raise VaultError("انتهت مهلة Windows Hello")
    return out["v"]


_HELLO = {"ok": None}


def hello_supported():
    if _HELLO["ok"] is None:
        async def q():
            from winrt.windows.security.credentials import KeyCredentialManager as K
            return bool(await K.is_supported_async())
        try:
            _HELLO["ok"] = _hello_run(q())
        except (VaultError, ImportError):
            _HELLO["ok"] = False
    return _HELLO["ok"]


def hello_sign(name, challenge, create=False):
    """توقيع التحدي بمفتاح محفوظ بشريحة الجهاز. ما بيطلع إلا بعد البصمة أو الوجه أو رمز PIN."""
    async def q():
        from winrt.windows.security.credentials import (KeyCredentialCreationOption as O, KeyCredentialManager as K,
                                                        KeyCredentialStatus as S)
        from winrt.windows.security.cryptography import CryptographicBuffer as B
        r = await (K.request_create_async(name, O.REPLACE_EXISTING) if create else K.open_async(name))
        if r.status != S.SUCCESS:
            return None, None
        s = await r.credential.request_sign_async(B.create_from_byte_array(challenge))
        if s.status != S.SUCCESS:
            return None, None
        pub = r.credential.retrieve_public_key_with_default_blob_type()
        return bytes(s.result), bytes(pub)
    sig, pub = _hello_run(q())
    if not sig:
        raise VaultError("لم يكتمل التحقق عبر Windows Hello")
    if create:
        # التوقيع لازم يكون نفسه كل مرة لنفس التحدي، وهاد مضمون بس بنوع PKCS#1 v1.5
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.hazmat.primitives.serialization import load_der_public_key
        try:
            load_der_public_key(pub).verify(sig, challenge, padding.PKCS1v15(), hashes.SHA256())
        except Exception as e:  # noqa: BLE001
            raise VaultError("نوع Windows Hello على هذا الجهاز غير مدعوم") from e
    return sig


def hello_delete(name):
    async def q():
        from winrt.windows.security.credentials import KeyCredentialManager as K
        await K.delete_async(name)
    try:
        _hello_run(q())
    except (VaultError, ImportError):
        pass


# ------------------------------------------------------------------ أدوات ملفات
def _sig(p):
    st = os.stat(p)
    return [st.st_size, st.st_mtime_ns]


def _busy(p):
    try:
        shred._open_exclusive(shred._lp(p)).close()
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def _clean(name):
    """اسم صالح لويندوز. الأسماء جاي من فهرس موثّق، بس ما بنعتمد على هالشي عند الكتابة."""
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).rstrip(". ") or "ملف"
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", n):
        n = "_" + n
    return n[:200]


def _uniq(taken, name):
    if name.lower() not in taken:
        return name
    root, ext = os.path.splitext(name)
    i = 2
    while f"{root} ({i}){ext}".lower() in taken:
        i += 1
    return f"{root} ({i}){ext}"


def _inside(p, d):
    p, d = (os.path.normcase(os.path.realpath(x)).rstrip("\\") for x in (p, d))
    return p == d or p.startswith(d + "\\")


def key_files():
    """أماكن البحث عن ملف المفتاح: جذر كل قرص قابل للإزالة أو خارجي."""
    for L in string.ascii_uppercase:
        if shred.k32.GetDriveTypeW(L + ":\\") in (2, 3):
            yield L + ":\\"


# ------------------------------------------------------------------ الخزنة
class Vault:
    def __init__(self, store, notify=None):
        self.store = store
        self.notify = notify or (lambda *a, **k: None)
        self.lock = threading.RLock()
        self.gate = threading.Lock()   # محاولة فتح وحدة بنفس الوقت
        self.closing = threading.Lock()
        self.master = None
        self.token = None
        self.head = None
        self.index = None
        self.isig = None
        self.opened = {}    # eid -> نسخة مفتوحة
        self.linger = []    # نسخ ضلت مفتوحة ببرنامج تاني بعد القفل
        self.job = None
        self.jobt = None
        self.stop = False
        self.used = 0
        self.warn = None
        self.dirty = False
        self.why_locked = None
        self.watch = None
        self._pw = None
        self.on_change = lambda is_open: None
        self.tmp = os.path.join(data_dir(), "vault-open")

    # ------------------------------------------------ الإعدادات
    def cfg(self):
        c = self.store.get("vault") or {}
        return {"dir": c.get("dir"), "idle": c.get("idle", 5), "backup": c.get("backup"), "backup_ts": c.get("backup_ts"),
                "backup_err": c.get("backup_err"), "shield": c.get("shield", True), "keypath": c.get("keypath"),
                "seq": c.get("seq") or {}, "backup_seq": c.get("backup_seq")}

    def _save(self, **kw):
        self.store.set("vault", {**self.cfg(), **kw})

    @property
    def dir(self):
        return self.cfg()["dir"]

    def _p(self, name):
        return os.path.join(self.dir, name)

    def start(self):
        """بيتنادى مرة عند تشغيل بصمة."""
        self._sweep()
        shred.GUARDED["vault"] = self.dir
        self._ensure_watch()
        try:
            self._pw = on_suspend(lambda: self.lock_now("suspend", 1.5))
        except (OSError, AttributeError):
            pass

    # ------------------------------------------------ الترويسة
    def _load_head(self):
        if not self.dir:
            raise VaultError("لم تُنشأ خزنة بعد")
        err = None
        for n in ("vault.json", "vault.bak"):
            try:
                with open(self._p(n), encoding="utf-8") as f:
                    h = json.load(f)
                if h.get("v") != 1 or not re.fullmatch(r"[0-9a-f]{32}", str(h.get("id"))) or "pw" not in h["wrap"]:
                    raise ValueError
                return h
            except (OSError, ValueError, KeyError, TypeError) as e:
                err = e
        if not os.path.isdir(self.dir):
            raise VaultError("مجلد الخزنة غير موجود. صِل القرص الذي يحتوي عليه، أو حدد موقعه الجديد")
        raise VaultError("ملفات الخزنة الأساسية مفقودة أو تالفة. استخدم نسختك الاحتياطية") from err

    def _save_head(self, h):
        raw = json.dumps(h, indent=1).encode()
        _write(self._p("vault.json"), raw)
        _write(self._p("vault.bak"), raw)
        self.head = h

    @staticmethod
    def _aad(h, kind):
        return f"basma-vault|{h['id']}|{kind}".encode()

    def _kek_pw(self, h, pw, kf):
        k = _scrypt(pw, _u(h["salt"]), h["kdf"])
        return _hkdf(k, b"basma-pw", hashlib.sha256(kf).digest() if kf else None)

    @staticmethod
    def _kek_rec(h, rec):
        return _hkdf(_norm_recovery(rec), b"basma-recovery" + h["id"].encode())

    @staticmethod
    def _kek_hello(h, sig, kf):
        return _hkdf(sig, b"basma-hello" + h["id"].encode(), hashlib.sha256(kf).digest() if kf else None)

    # ------------------------------------------------ ملف المفتاح
    def _read_keyfile(self, h):
        """بنلاقيه لحالنا على الفلاشة، بأي حرف قرص كانت."""
        kid = h.get("keyfile")
        if not kid:
            return None
        name = f"basma-{kid[:8]}.bkey"
        kp = self.cfg()["keypath"]
        for d in ([kp] if kp else []) + list(key_files()):
            try:
                with open(os.path.join(d, name), encoding="ascii") as f:
                    j = json.load(f)
                raw = _u(j["key"])
                if j.get("id") == kid and len(raw) == 64:
                    return raw
            except (OSError, ValueError, KeyError, TypeError):
                continue
        raise VaultError("لم يُعثر على ملف المفتاح. صِل الذاكرة الخارجية التي تحتوي عليه")

    # ------------------------------------------------ إنشاء وفتح
    @staticmethod
    def check_pw(pw):
        pw = str(pw or "")
        if len(pw) < MIN_PW:
            raise VaultError(f"يجب ألا تقل كلمة المرور عن {MIN_PW} أحرف")
        if len(set(pw)) < 5 or re.fullmatch(r"(?i)(.{1,4})\1+|\d{1,11}|(password|qwerty|basma).{0,4}", pw):
            raise VaultError("كلمة المرور سهلة التخمين. استخدم ثلاث كلمات أو أكثر غير مترابطة")
        return pw

    def default_parent(self):
        return os.path.expanduser("~")

    def create(self, pw, parent=None):
        self.check_pw(pw)
        parent = parent or self.default_parent()
        if not os.path.isabs(parent) or not os.path.isdir(parent):
            raise VaultError("المجلد المحدد غير موجود")
        if _inside(parent, data_dir()):
            raise VaultError("اختر مجلداً خارج بيانات بصمة")
        with self.gate:
            if self.master:
                raise VaultError("اقفل الخزنة الحالية أولاً")
            d = os.path.join(parent, FOLDER)
            i = 2
            while os.path.exists(d) and (not os.path.isdir(d) or os.listdir(d)):
                d = os.path.join(parent, f"{FOLDER} {i}")
                i += 1
            os.makedirs(d, exist_ok=True)
            master = bytearray(os.urandom(32))
            rec = new_recovery()
            h = {"v": 1, "id": uuid.uuid4().hex, "kdf": dict(KDF), "salt": _b(os.urandom(16)), "wrap": {}}
            h["wrap"]["pw"] = _wrap(self._kek_pw(h, pw, None), master, self._aad(h, "pw"))
            h["wrap"]["rec"] = _wrap(self._kek_rec(h, rec), master, self._aad(h, "rec"))
            self._save(dir=d, backup=None, backup_ts=None, backup_err=None, keypath=None)
            shred.GUARDED["vault"] = d
            self.master = master
            try:
                self._save_head(h)
                self.index = {"seq": 0, "files": []}
                self.isig = None
                self._save_index()
            except BaseException:
                self.master = self.head = self.index = None
                self._save(dir=None)
                raise
            return {**self._open_session(), "recovery": rec}

    def attach(self, folder):
        """استخدام خزنة موجودة: من قرص تاني أو من نسخة احتياطية."""
        if self.master:
            raise VaultError("اقفل الخزنة الحالية أولاً")
        for d in (folder, os.path.join(folder, FOLDER), os.path.join(folder, BACKUP)):
            if os.path.isfile(os.path.join(d, "vault.json")) or os.path.isfile(os.path.join(d, "vault.bak")):
                self._save(dir=os.path.abspath(d), backup=None, backup_ts=None, backup_err=None, keypath=None)
                shred.GUARDED["vault"] = os.path.abspath(d)
                return
        raise VaultError("لا توجد خزنة في هذا المجلد")

    def forget(self):
        """بيشيل الخزنة من بصمة بس. الملفات المشفّرة بتضل مكانها."""
        if self.master:
            raise VaultError("اقفل الخزنة أولاً")
        self._save(dir=None, backup=None, backup_ts=None, backup_err=None, keypath=None)
        shred.GUARDED["vault"] = None

    def _tries(self):
        return self.store.get("vault_tries") or {"n": 0, "until": 0}

    def wait_left(self):
        return max(0, int(self._tries()["until"] - time.time() + 0.99))

    def _fail(self):
        t = self._tries()
        n = t["n"] + 1
        d = 0 if n < 3 else min(900, 5 * 3 ** (n - 3))
        self.store.set("vault_tries", {"n": n, "until": time.time() + d})

    def unlock(self, how, secret=None):
        """how: pw | rec | hello"""
        with self.gate:
            if self.master:
                raise VaultError("الخزنة مفتوحة من نافذة أخرى. اقفلها أولاً")
            w = self.wait_left()
            if w:
                raise VaultError(f"محاولات كثيرة غير صحيحة. حاول مجدداً بعد {w} ثانية")
            h = self._load_head()
            if how not in h["wrap"]:
                raise VaultError("طريقة الفتح هذه غير مفعّلة")
            try:
                if how == "pw":
                    kek = self._kek_pw(h, str(secret or ""), self._read_keyfile(h))
                elif how == "rec":
                    kek = self._kek_rec(h, secret)
                else:
                    kf = self._read_keyfile(h)
                    kek = self._kek_hello(h, hello_sign("Basma.Vault." + h["id"], _u(h["hello"])), kf)
                m = _unwrap(kek, h["wrap"][how], self._aad(h, how))
            except InvalidTag:
                self._fail()
                raise VaultError({"pw": "كلمة المرور غير صحيحة", "rec": "مفتاح الاسترداد غير صحيح"}.get(
                    how, "تغيّر إعداد Windows Hello. افتح الخزنة بكلمة المرور ثم فعّله من جديد")) from None
            self.master = m
            self.head = h
            try:
                self._load_index()
            except VaultError:
                self.master = self.head = None
                raise
            self.store.set("vault_tries", {"n": 0, "until": 0})
            return self._open_session()

    def _open_session(self):
        self.token = secrets.token_urlsafe(24)
        self.stop = False
        self.used = time.monotonic()
        self.why_locked = None
        with self.lock:
            self._merge()
            self._recover()
            self.dirty = bool(self.cfg()["backup"]) and self.cfg()["backup_seq"] != self.index["seq"]
        self._ensure_watch()
        self.on_change(True)
        return {"ok": True, "t": self.token}

    def auth(self, t, touch=True):
        if not self.master or not self.token or not hmac.compare_digest(str(t or ""), self.token):
            raise PermissionError("الخزنة مقفلة")
        if touch:
            self.used = time.monotonic()

    # ------------------------------------------------ الفهرس
    def _load_index(self):
        key = _hkdf(self.master, b"basma-index")
        self.warn = None
        for i, n in enumerate(("index.bvi", "index.bak")):
            try:
                with open(self._p(n), "rb") as f:
                    raw = f.read()
                self.index = json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], self.head["id"].encode()))
                if i:
                    self.warn = "تعذّرت قراءة فهرس الخزنة، واستُخدمت النسخة السابقة منه. تأكد من وجود آخر الملفات التي أضفتها"
                break
            except (OSError, ValueError, InvalidTag):
                continue
        else:
            raise VaultError("فهرس الخزنة تالف أو عُدّل من خارج بصمة. استخدم نسختك الاحتياطية")
        self.isig = _sig(self._p("index.bvi")) if os.path.exists(self._p("index.bvi")) else None
        if not self.warn and self.index["seq"] < self.cfg()["seq"].get(self.head["id"], 0):
            self.warn = "الخزنة أقدم من آخر نسخة عرفها بصمة. ربما استُبدلت ملفاتها بنسخة سابقة"
        miss = [f for f in self.index["files"] if self._blob_size(f["b"]) != f["es"]]
        if miss and not self.warn:
            self.warn = f"{len(miss)} من ملفات الخزنة مفقود أو تغيّر حجمه من خارج بصمة. شغّل «فحص السلامة» لمعرفة التفاصيل"

    def _blob_size(self, b):
        try:
            return os.path.getsize(self._p(b + ".bvault"))
        except OSError:
            return -1

    def _save_index(self):
        p = self._p("index.bvi")
        if self.isig and os.path.exists(p) and _sig(p) != self.isig:
            raise VaultError("تغيّرت الخزنة من خارج هذه النافذة. اقفلها ثم افتحها من جديد")
        self.index["seq"] += 1
        n = os.urandom(12)
        raw = n + AESGCM(_hkdf(self.master, b"basma-index")).encrypt(n, json.dumps(self.index, ensure_ascii=False).encode(), self.head["id"].encode())
        if os.path.exists(p):
            shutil.copyfile(p, self._p("index.bak"))
        _write(p, raw)
        self.isig = _sig(p)
        self._save(seq={**self.cfg()["seq"], self.head["id"]: self.index["seq"]})
        self.dirty = True

    def _entry(self, eid):
        return next((f for f in self.index["files"] if f["id"] == eid), None)

    # ------------------------------------------------ تخزين ملف
    def _put(self, src, tick=None, key=None):
        """بيشفّر src لملف جديد، وبيفكه وبيقارنه قبل ما يعتمده. بيرجّع بيانات الملف."""
        bid = key[0] if key else uuid.uuid4().hex
        salt = os.urandom(16)  # جديد بكل كتابة، فما بيتكرر مفتاح مع محتويين
        fk = _hkdf(key[1], b"basma-data", salt) if key else file_key(self.master, bid, salt)
        dst = self._p(bid + ".bvault")
        part = dst + ".part"
        try:
            with open(shred._lp(src), "rb") as f:
                before = _sig(shred._lp(src))
                with open(part, "wb") as o:
                    size, digest = encrypt_stream(f, o, fk, bid, salt, tick)
                    o.flush()
                    os.fsync(o.fileno())
            if _sig(shred._lp(src)) != before or size != before[0]:
                raise VaultError("تغيّر الملف أثناء إضافته")
            with open(part, "rb") as f:
                if decrypt_stream(f, bid, lambda s: fk, None, tick) != (size, digest):
                    raise VaultError("لم تطابق النسخة المشفّرة الملف الأصلي")
            os.replace(part, dst)
        except InvalidTag:
            self._rm(part)
            raise VaultError("تعذّر التحقق من النسخة المشفّرة") from None
        except BaseException:
            self._rm(part)
            raise
        return {"b": bid, "size": size, "es": os.path.getsize(dst), "mt": before[1] / 1e9}, before

    @staticmethod
    def _rm(p):
        try:
            os.remove(p)
        except OSError:
            pass

    def _get(self, e, dst, tick=None):
        """بيفك ملف لمسار جديد. ما بيظهر بالاسم النهائي إلا إذا طلع سليم بالكامل."""
        part = dst + ".part"
        try:
            with open(self._p(e["b"] + ".bvault"), "rb") as f, open(shred._lp(part), "xb") as o:
                size, _h = decrypt_stream(f, e["b"], lambda s: file_key(self.master, e["b"], s), o, tick)
                o.flush()
                os.fsync(o.fileno())
            if size != e["size"]:
                raise InvalidTag
            os.utime(shred._lp(part), (e["mt"], e["mt"]))
            os.rename(shred._lp(part), shred._lp(dst))
        except (InvalidTag, FileNotFoundError) as x:
            self._rm(shred._lp(part))
            raise VaultError("الملف مفقود من الخزنة" if isinstance(x, FileNotFoundError) else "الملف تالف أو عُدّل من خارج بصمة") from None
        except BaseException:
            self._rm(shred._lp(part))
            raise

    def _replace(self, e, meta):
        old = e["b"]
        e.update(meta)
        e.pop("next", None)
        self._save_index()
        if old != e["b"]:
            self._rm(self._p(old + ".bvault"))

    # ------------------------------------------------ المهام الطويلة
    def _start(self, kind, fn):
        with self.lock:
            if self.job and self.job["phase"] == "run":
                raise VaultError("يوجد إجراء قيد التنفيذ. انتظر حتى ينتهي")
            self.stop = False
            job = self.job = {"kind": kind, "phase": "run", "done": 0, "count": 0, "bytes": 0, "size": 0, "failed": [], "ok": 0, "note": ""}

        def tick(n):
            job["bytes"] += n
            self.used = time.monotonic()
            if self.stop or not self.master:
                raise Stopped

        def run():
            try:
                fn(job, tick)
            except Stopped:
                job["stopped"] = True
            except Exception as e:  # noqa: BLE001
                job["error"] = str(e) if isinstance(e, VaultError) else shred._err(e) if isinstance(e, OSError) else "حدث خطأ غير متوقع"
            finally:
                job["phase"] = "done"
        self.jobt = threading.Thread(target=run, daemon=True, name="vault-job")
        self.jobt.start()

    def cancel(self):
        self.stop = True

    @staticmethod
    def _walk(p):
        """(ملفات، مجلدات، عدد اللي ما انقرا). الروابط ما بنتبعها."""
        st = os.lstat(shred._lp(p))
        if shred._tag(st) in shred.TAG_LINKS:
            raise VaultError("الروابط غير مدعومة. أضف الملف الأصلي")
        if not stat.S_ISDIR(st.st_mode):
            return [(p, "", st.st_size)], [], 0
        files, dirs, bad, todo = [], [], 0, [(p, "")]
        while todo:
            d, rel = todo.pop()
            dirs.append(d)
            try:
                with os.scandir(shred._lp(d)) as sc:
                    ents = list(sc)
            except OSError:
                bad += 1
                continue
            for x in ents:
                try:
                    s = x.stat(follow_symlinks=False)
                except OSError:
                    bad += 1
                    continue
                c, r = os.path.join(d, x.name), rel + "/" + x.name
                if shred._tag(s) in shred.TAG_LINKS:
                    bad += 1
                elif stat.S_ISDIR(s.st_mode):
                    todo.append((c, r))
                else:
                    files.append((c, r, s.st_size))
        return files, dirs, bad

    def add(self, paths, at="", erase=True):
        at = at.strip("/")

        def fn(job, tick):
            plan = []
            for raw in paths:
                name = os.path.basename(str(raw).rstrip("\\")) or str(raw)
                try:
                    p = shred.canon(raw)
                    if _inside(self.dir, p) or _inside(p, self.dir) or _inside(p, data_dir()):
                        raise VaultError("لا يمكن إضافة مجلد الخزنة أو مجلد يحتوي عليه")
                    if p.startswith("\\\\") or len(p) <= 3:
                        raise VaultError("لا يمكن إضافة قرص كامل أو موقع شبكي")
                    files, dirs, bad = self._walk(p)
                    plan.append((p, name, files, dirs, bad))
                    job["count"] += len(files)
                    job["size"] += sum(f[2] for f in files)
                except (OSError, ValueError, VaultError) as e:
                    job["failed"].append({"name": name, "why": shred._err(e) if isinstance(e, OSError) else str(e)})
            need, free = job["size"] * 1.01 + 50_000_000, shutil.disk_usage(self.dir).free
            job["size"] *= 2  # تشفير وبعده تحقق
            if need > free:
                raise VaultError("لا توجد مساحة كافية على قرص الخزنة")
            pre = at + "/" if at else ""
            taken = {f["n"][len(pre):].split("/")[0].lower() for f in self.index["files"] if f["n"].startswith(pre)}
            weak = 0
            for p, name, files, dirs, bad in plan:
                top = _uniq(taken, name)
                taken.add(top.lower())
                kept = bad
                blocked = shred.why_blocked(p) if erase else None
                batch = []

                def commit():
                    # الفهرس أول إشي، وبعده بس بنمحي الأصول
                    nonlocal kept, weak
                    if not batch:
                        return
                    with self.lock:
                        if not self.master:
                            for b in batch:  # انقفلت الخزنة قبل اعتمادهم، والأصول مكانها
                                self._rm(self._p(b[0]["b"] + ".bvault"))
                            batch.clear()
                            raise Stopped
                        self.index["files"] += [b[0] for b in batch]
                        try:
                            self._save_index()
                        except BaseException:
                            for b in batch:
                                self.index["files"].remove(b[0])
                                self._rm(self._p(b[0]["b"] + ".bvault"))
                            batch.clear()
                            raise
                    job["ok"] += len(batch)
                    for _e, src, sg in batch:
                        if not erase or blocked:
                            kept += 1
                            continue
                        try:
                            if _sig(shred._lp(src)) != sg:
                                raise VaultError("تغيّر الملف بعد إضافته، فبقي الأصل في مكانه")
                            if shred.shred_file(src) == "weak":
                                weak += 1
                        except (OSError, VaultError) as x:
                            kept += 1
                            job["failed"].append({"name": os.path.basename(src), "why": "أُضيف إلى الخزنة، لكن الأصل باقٍ: " + (shred._err(x) if isinstance(x, OSError) else str(x))})
                    batch.clear()
                try:
                    for src, rel, _s in files:
                        try:
                            meta, sg = self._put(src, tick)
                            batch.append(({"id": uuid.uuid4().hex, "n": pre + top + rel, "at": time.time(), **meta}, src, sg))
                        except (OSError, VaultError) as x:
                            kept += 1
                            job["failed"].append({"name": os.path.basename(src), "why": shred._err(x) if isinstance(x, OSError) else str(x)})
                        job["done"] += 1
                        if len(batch) >= 50:
                            commit()
                finally:
                    commit()
                if blocked:
                    job["note"] = f"بقيت الملفات الأصلية في مكانها: {blocked}"
                elif erase and not kept:
                    for d in sorted(dirs, key=lambda x: -x.count("\\")):
                        try:
                            os.rmdir(shred._lp(d))
                        except OSError:
                            pass
                elif bad:
                    job["failed"].append({"name": name, "why": f"{bad} من عناصره رابط أو تعذّرت قراءته، وبقي في مكانه"})
            if weak:
                job["note"] = f"{weak} من الملفات الأصلية حُذف دون ضمان محو محتواه، لأنه مضغوط أو سحابي أو مرتبط بنسخة أخرى"
        self._start("add", fn)

    def _pick(self, ids, dirs):
        dirs = [d.strip("/") + "/" for d in dirs if d.strip("/")]
        ids = set(ids)
        return [f for f in self.index["files"] if f["id"] in ids or any(f["n"].startswith(d) for d in dirs)]

    def extract(self, ids, dirs, folder, at="", remove=False):
        if not os.path.isdir(folder) or _inside(folder, self.dir):
            raise VaultError("اختر مجلداً موجوداً خارج الخزنة")
        pre = at.strip("/") + "/" if at.strip("/") else ""
        items = self._pick(ids, dirs)
        if not items:
            raise VaultError("لم تُحدد أي ملفات")
        if remove and any(f["id"] in self.opened for f in items):
            raise VaultError("أغلق الملفات المفتوحة من الخزنة أولاً")

        def fn(job, tick):
            job["count"], job["size"] = len(items), sum(f["size"] for f in items)
            if job["size"] * 1.01 + 20_000_000 > shutil.disk_usage(folder).free:
                raise VaultError("لا توجد مساحة كافية في المجلد المحدد")
            taken = {x.lower() for x in os.listdir(folder)}
            tops = {}
            good = []
            try:
                for e in items:
                    rel = e["n"][len(pre):] if e["n"].startswith(pre) else e["n"]
                    parts = [_clean(x) for x in rel.split("/")]
                    if parts[0] not in tops:
                        tops[parts[0]] = _uniq(taken, parts[0])
                        taken.add(tops[parts[0]].lower())
                    dst = os.path.join(folder, tops[parts[0]], *parts[1:])
                    try:
                        os.makedirs(shred._lp(os.path.dirname(dst)), exist_ok=True)
                        self._get(e, dst, tick)
                        good.append(e)
                        job["ok"] += 1
                    except (OSError, VaultError) as x:
                        job["failed"].append({"name": parts[-1], "why": shred._err(x) if isinstance(x, OSError) else str(x)})
                    job["done"] += 1
            finally:
                if remove and good and self.master:
                    self._drop(good)
        self._start("extract", fn)

    def _drop(self, items):
        with self.lock:
            ids = {e["id"] for e in items}
            old = self.index["files"]
            self.index["files"] = [f for f in old if f["id"] not in ids]
            try:
                self._save_index()
            except BaseException:
                self.index["files"] = old
                raise
            for e in items:
                self._rm(self._p(e["b"] + ".bvault"))

    def delete(self, ids, dirs):
        items = self._pick(ids, dirs)
        if any(f["id"] in self.opened for f in items):
            raise VaultError("أغلق الملفات المفتوحة من الخزنة أولاً")
        if self.job and self.job["phase"] == "run":
            raise VaultError("يوجد إجراء قيد التنفيذ. انتظر حتى ينتهي")
        self._drop(items)
        return len(items)

    def rename(self, eid, path, name):
        name = str(name or "").strip()
        if not name or _clean(name) != name:
            raise VaultError("الاسم غير صالح. لا تستخدم الرموز ‎\\ / : * ? \" < > |")
        with self.lock:
            if self.job and self.job["phase"] == "run":
                raise VaultError("يوجد إجراء قيد التنفيذ. انتظر حتى ينتهي")
            old = self._entry(eid)["n"] if eid else path.strip("/")
            pre = old.rsplit("/", 1)[0] + "/" if "/" in old else ""
            new = pre + name
            if any(f["n"].lower() == new.lower() or f["n"].lower().startswith(new.lower() + "/") for f in self.index["files"]
                   if new.lower() != old.lower()):
                raise VaultError("يوجد عنصر بهذا الاسم")
            for f in self.index["files"]:
                if eid and f["id"] == eid:
                    f["n"] = new
                elif not eid and f["n"].startswith(old + "/"):
                    f["n"] = new + f["n"][len(old):]
            self._save_index()

    def verify(self):
        def fn(job, tick):
            items = list(self.index["files"])
            job["count"], job["size"] = len(items), sum(f["size"] for f in items)
            for e in items:
                try:
                    with open(self._p(e["b"] + ".bvault"), "rb") as f:
                        n, _h = decrypt_stream(f, e["b"], lambda s, e=e: file_key(self.master, e["b"], s), None, tick)
                    if n != e["size"]:
                        raise InvalidTag
                    job["ok"] += 1
                except InvalidTag:
                    job["failed"].append({"name": e["n"], "why": "المحتوى تالف أو عُدّل من خارج بصمة"})
                except FileNotFoundError:
                    job["failed"].append({"name": e["n"], "why": "الملف مفقود من مجلد الخزنة"})
                except OSError as x:
                    job["failed"].append({"name": e["n"], "why": shred._err(x)})
                job["done"] += 1
            if not job["failed"]:
                self.warn = None
        self._start("verify", fn)

    # ------------------------------------------------ فتح ملف
    def open_file(self, eid, launch=os.startfile):
        with self.lock:
            e = self._entry(eid)
            if not e:
                raise VaultError("الملف لم يعد موجوداً في الخزنة")
            name = _clean(e["n"].split("/")[-1])
            if os.path.splitext(name)[1].lower() in EXEC:
                raise VaultError("لا يمكن تشغيل البرامج من داخل الخزنة. أخرج الملف أولاً")
            o = self.opened.get(eid)
            if o and os.path.exists(o["path"]):
                launch(o["path"])
                return
            d = os.path.join(self.tmp, uuid.uuid4().hex)
            os.makedirs(d)
            path = os.path.join(d, name)
            rec = {"dir": d, "path": path, "eid": eid, "vid": self.head["id"], "sig": None}
            self.opened[eid] = rec
            self._manifest()  # قبل ما نكتب المحتوى، لحتى ما يضيع إذا انقطع البرنامج
            try:
                self._get(e, path)
            except BaseException:
                self.opened.pop(eid, None)
                shutil.rmtree(d, ignore_errors=True)
                self._manifest()
                raise
            rec["sig"] = _sig(path)
            self._manifest()
        launch(path)

    def _manifest(self):
        rows = [{k: r[k] for k in ("dir", "path", "eid", "vid", "sig")} for r in list(self.opened.values()) + self.linger]
        p = os.path.join(self.tmp, "session.json")
        if not rows:
            self._rm(p)
            return
        os.makedirs(self.tmp, exist_ok=True)
        _write(p, json.dumps(rows, ensure_ascii=False).encode())

    def _extras(self, r):
        """ملفات حفظها المستخدم جنب النسخة المفتوحة (متل «حفظ باسم»)."""
        out = []
        for root, _d, fs in os.walk(r["dir"]):
            out += [os.path.join(root, f) for f in fs
                    if os.path.join(root, f) != r["path"] and not JUNK.search(f) and not f.endswith(".part")]
        return out

    def _wipe(self, r):
        """محو النسخة المفتوحة ومجلدها. بيرجّع False إذا لسا في ملف محجوز."""
        for root, _d, fs in os.walk(r["dir"], topdown=False):
            for f in fs:
                p = os.path.join(root, f)
                try:
                    if p == r["path"]:
                        if r["sig"] and _sig(p) != r["sig"]:
                            return False  # انحفظ تعديل جديد بهاللحظة
                    elif not JUNK.search(f) and not f.endswith(".part"):
                        return False  # ملف للمستخدم ما انحفظ بالخزنة بعد
                    shred.shred_file(p)
                except OSError:
                    return False
            try:
                os.rmdir(root)
            except OSError:
                return False
        return True

    def _sync(self, r):
        """حفظ أي تعديل على النسخة المفتوحة جوا الخزنة."""
        e = self._entry(r["eid"])
        if os.path.exists(r["path"]) and _sig(r["path"]) != r["sig"]:
            meta, sg = self._put(r["path"])
            if e:
                self._replace(e, meta)
            else:
                e = {"id": r["eid"], "n": self._free_name(os.path.basename(r["path"])), "at": time.time(), **meta}
                self.index["files"].append(e)
                self._save_index()
            r["sig"] = sg
            self._manifest()
        return e

    def _free_name(self, name, pre=""):
        return pre + _uniq({f["n"][len(pre):].lower() for f in self.index["files"] if f["n"].startswith(pre)}, name)

    def _take_extras(self, r):
        e = self._entry(r["eid"])
        pre = e["n"].rsplit("/", 1)[0] + "/" if e and "/" in e["n"] else ""
        for x in self._extras(r):
            meta, _s = self._put(x)
            self.index["files"].append({"id": uuid.uuid4().hex, "n": self._free_name(os.path.basename(x), pre), "at": time.time(), **meta})
            self._save_index()
            shred.shred_file(x)

    def _settle(self, r):
        """إغلاق نسخة والخزنة مفتوحة: حفظ وبعدين محو."""
        self._sync(r)
        self._take_extras(r)
        return self._wipe(r)

    def close_file(self, eid):
        with self.lock:
            r = self.opened.get(eid)
            if not r:
                return
            if _busy(r["path"]):
                raise VaultError("الملف مفتوح في برنامج آخر. أغلقه هناك أولاً")
            if self._settle(r):
                self.opened.pop(eid, None)
                self._manifest()

    # ------------------------------------------------ بقايا جلسة انقطعت
    def _read_manifest(self):
        try:
            with open(os.path.join(self.tmp, "session.json"), encoding="utf-8") as f:
                rows = json.load(f)
            return [r for r in rows if _inside(r["dir"], self.tmp) and _inside(r["path"], r["dir"])
                    and os.path.normcase(r["dir"]) != os.path.normcase(self.tmp)]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def leftovers(self):
        mine = {r["dir"] for r in list(self.opened.values()) + self.linger}
        return [r for r in self._read_manifest() if r["dir"] not in mine and os.path.isdir(r["dir"])]

    def _sweep(self):
        """عند التشغيل: النسخ اللي ما تغيّرت بنمحيها فوراً، والباقي بيستنى فتح الخزنة."""
        rows = self._read_manifest()
        keep = []
        for r in rows:
            if not os.path.isdir(r["dir"]):
                continue
            try:
                same = r["sig"] is None or not os.path.exists(r["path"]) or _sig(r["path"]) == r["sig"]
                if same and not self._extras(r) and self._wipe(r):
                    continue
            except OSError:
                pass
            keep.append(r)
        if rows:
            if keep:
                _write(os.path.join(self.tmp, "session.json"), json.dumps(keep, ensure_ascii=False).encode())
            else:
                self._rm(os.path.join(self.tmp, "session.json"))

    def _recover(self):
        """بعد الفتح: نسخ من جلسة سابقة أو ضلت مفتوحة، بترجع تنربط بالخزنة."""
        rows, self.linger = self.linger + [r for r in self.leftovers() if r["vid"] == self.head["id"]], []
        for r in rows:
            if os.path.isdir(r["dir"]):
                e = self._entry(r["eid"])
                if e:
                    e.pop("next", None)
                r.pop("key", None)
                self.opened[r["eid"]] = r
        if rows:
            self._manifest()

    def _merge(self):
        """تعديلات انحفظت بعد القفل بمفتاح لمرة وحدة: بنعتمدها هلأ."""
        ch = False
        for e in self.index["files"]:
            nx = e.pop("next", None)
            if not nx:
                continue
            ch = True
            p = self._p(nx["b"] + ".bvault")
            if any(r.get("key") and r["key"][0] == nx["b"] for r in self.linger) or not os.path.exists(p):
                continue
            try:
                with open(p, "rb") as f:
                    size, _h = decrypt_stream(f, nx["b"], lambda s, nx=nx: file_key(self.master, nx["b"], s))
            except (OSError, InvalidTag):
                continue
            old = e["b"]
            e.update({"b": nx["b"], "size": size, "es": os.path.getsize(p), "mt": os.path.getmtime(p)})
            self._save_index()
            self._rm(self._p(old + ".bvault"))
            ch = False
        if ch:
            self._save_index()

    # ------------------------------------------------ القفل
    def lock_now(self, why="user", wait=20):
        with self.closing:
            if not self.master:
                return {"ok": True, "busy": 0}
            self.stop = True
            t = self.jobt
            if t and t.is_alive() and t is not threading.current_thread():
                t.join(wait)
            with self.lock:
                self.token = None
                ch = False
                for eid, r in list(self.opened.items()):
                    try:
                        if not os.path.isdir(r["dir"]):
                            continue
                        if not _busy(r["path"]) and self._settle(r):
                            continue
                    except (OSError, VaultError):
                        pass  # ما انحفظ التعديل، فما بنمحي النسخة
                    # برنامج تاني لسا فاتح الملف: بنجهز مفتاح لهالملف لحاله، لنحفظ آخر تعديل بعد القفل
                    e = self._entry(eid)
                    if e:
                        bid = uuid.uuid4().hex
                        r["key"] = (bid, file_base(self.master, bid))
                        e["next"] = {"b": bid}
                        ch = True
                    self.linger.append(r)
                self.opened = {}
                if ch:
                    try:
                        self._save_index()
                    except (OSError, VaultError):
                        for r in self.linger:
                            r.pop("key", None)
                self._manifest()
                m, self.master = self.master, None  # أول إشي بنفصله، لحتى ما حدا يشتق مفتاح من الأصفار
                self.index = self.head = None
                for i in range(len(m)):
                    m[i] = 0
                self.why_locked = why
                n = len(self.linger)
            self.on_change(False)
            return {"ok": True, "busy": n}

    def _linger_tick(self):
        with self.lock:
            if self.master:
                return
            for r in list(self.linger):
                try:
                    if os.path.exists(r["path"]) and _busy(r["path"]):
                        continue
                    changed = os.path.exists(r["path"]) and _sig(r["path"]) != r["sig"]
                    if changed:
                        if not r.get("key"):
                            continue  # بيستنى فتح الخزنة
                        _m, r["sig"] = self._put(r["path"], None, r["key"])
                    r.pop("key", None)
                    if self._extras(r):
                        continue
                    if self._wipe(r):
                        self.linger.remove(r)
                        self._manifest()
                except (OSError, VaultError):
                    continue

    # ------------------------------------------------ المراقبة
    def _ensure_watch(self):
        if not (self.watch and self.watch.is_alive()):
            self.watch = threading.Thread(target=self._loop, daemon=True, name="vault-watch")
            self.watch.start()

    def _loop(self):
        last = time.monotonic()
        since = 0
        while True:
            time.sleep(1.5)
            now = time.monotonic()
            gap, last = now - last, now
            try:
                if self.linger:
                    self._linger_tick()
                if not self.master:
                    continue
                if gap > 60:  # الجهاز كان نايم وما وصلنا التنبيه
                    self.lock_now("suspend")
                    continue
                if session_locked():
                    self.lock_now("windows")
                    continue
                self.watch_opened()
                if self.idle_for() > self.cfg()["idle"] * 60:
                    self.lock_now("idle")
                    continue
                if self.dirty:
                    since = since or now
                    if now - since > 20 and not (self.job and self.job["phase"] == "run"):
                        if self.cfg()["backup"] and os.path.isdir(self.cfg()["backup"]):
                            since = 0
                            self.dirty = False
                            self.backup()
            except Exception:  # noqa: BLE001
                pass

    def idle_for(self):
        if self.job and self.job["phase"] == "run":
            return 0
        v = time.monotonic() - self.used
        # إذا في ملف مفتوح ببرنامج، المستخدم ممكن يكون عم يشتغل عليه برا بصمة
        return min(v, input_idle()) if self.opened else v

    def watch_opened(self):
        if self.job and self.job["phase"] == "run":
            return
        for eid, r in list(self.opened.items()):
            with self.lock:
                if not self.master or eid not in self.opened:
                    return
                if not os.path.isdir(r["dir"]):
                    self.opened.pop(eid)
                    self._manifest()
                    continue
                try:
                    if not os.path.exists(r["path"]):
                        continue
                    s = _sig(r["path"])
                    if s != r["sig"] and s == r.get("seen"):
                        self._sync(r)  # ثابت من آخر دورة، يعني الحفظ خلص
                    r["seen"] = s
                except (OSError, VaultError):
                    continue

    # ------------------------------------------------ النسخة الاحتياطية
    def set_backup(self, folder):
        if not folder:
            self._save(backup=None, backup_ts=None, backup_err=None)
            return
        if not os.path.isdir(folder):
            raise VaultError("المجلد المحدد غير موجود")
        if os.path.basename(folder.rstrip("\\")) == BACKUP:
            folder = os.path.dirname(folder.rstrip("\\"))
        d = os.path.join(folder, BACKUP)
        if _inside(d, self.dir) or _inside(self.dir, d):
            raise VaultError("اختر مجلداً خارج الخزنة")
        try:
            with open(os.path.join(d, "vault.json"), encoding="utf-8") as f:
                if json.load(f).get("id") != self.head["id"]:
                    raise VaultError("يحتوي هذا المجلد على نسخة لخزنة أخرى. اختر مجلداً غيره")
        except (OSError, ValueError):
            pass
        self._save(backup=folder, backup_ts=None, backup_err=None)
        self.backup()

    def backup(self):
        """نسخ المشفّر كما هو. كل ملف بينفحص قبل النسخ، لحتى ما نستبدل نسخة سليمة بتالفة."""
        root = self.cfg()["backup"]
        if not root or not os.path.isdir(root):
            raise VaultError("قرص النسخة الاحتياطية غير متصل")

        def fn(job, tick):
            try:
                d = os.path.join(root, BACKUP)
                os.makedirs(d, exist_ok=True)
                with self.lock:
                    items = [dict(f) for f in self.index["files"]]
                    raw, seq = {}, self.index["seq"]
                    for n in ("vault.json", "index.bvi"):
                        with open(self._p(n), "rb") as f:
                            raw[n] = f.read()
                bad = [f for f in items if self._blob_size(f["b"]) != f["es"]]
                if bad:
                    raise VaultError("توقف النسخ لأن بعض ملفات الخزنة مفقود أو تالف. شغّل «فحص السلامة»")
                todo = []
                for f in items:
                    try:
                        if os.path.getsize(os.path.join(d, f["b"] + ".bvault")) == f["es"]:
                            continue
                    except OSError:
                        pass
                    todo.append(f)
                job["count"], job["size"] = len(todo), sum(f["size"] for f in todo) * 2
                if job["size"] / 2 * 1.01 + 20_000_000 > shutil.disk_usage(root).free:
                    raise VaultError("لا توجد مساحة كافية للنسخة الاحتياطية")
                for f in todo:
                    dst = os.path.join(d, f["b"] + ".bvault")
                    try:
                        with open(self._p(f["b"] + ".bvault"), "rb") as s, open(dst + ".part", "wb") as o:
                            while b := s.read(CHUNK):
                                o.write(b)
                                tick(len(b))
                            o.flush()
                            os.fsync(o.fileno())
                        with open(dst + ".part", "rb") as s:
                            decrypt_stream(s, f["b"], lambda x, f=f: file_key(self.master, f["b"], x), None, tick)
                        os.replace(dst + ".part", dst)
                    except InvalidTag:
                        raise VaultError(f"توقف النسخ لأن «{f['n'].split('/')[-1]}» تالف. شغّل «فحص السلامة»") from None
                    finally:
                        self._rm(dst + ".part")
                    job["done"] += 1
                    job["ok"] += 1
                _write(os.path.join(d, "vault.json"), raw["vault.json"])
                _write(os.path.join(d, "vault.bak"), raw["vault.json"])
                _write(os.path.join(d, "index.bvi"), raw["index.bvi"])
                live = {f["b"] for f in items}
                for x in os.listdir(d):  # بس ملفات الخزنة اللي ما عاد إلها لزوم
                    b, ext = os.path.splitext(x)
                    if ext == ".bvault" and BLOB_RE.match(b) and b not in live:
                        self._rm(os.path.join(d, x))
                self._save(backup_ts=time.time(), backup_err=None, backup_seq=seq)
            except Stopped:
                raise
            except (OSError, VaultError) as e:
                self._save(backup_err=str(e) if isinstance(e, VaultError) else "تعذّرت الكتابة على قرص النسخة الاحتياطية")
                raise
        self._start("backup", fn)

    # ------------------------------------------------ مفاتيح الفتح
    def _confirm(self, pw):
        """إعدادات المفاتيح بدها كلمة المرور حتى والخزنة مفتوحة."""
        w = self.wait_left()
        if w:
            raise VaultError(f"محاولات كثيرة غير صحيحة. حاول مجدداً بعد {w} ثانية")
        kf = self._read_keyfile(self.head)
        try:
            _unwrap(self._kek_pw(self.head, str(pw or ""), kf), self.head["wrap"]["pw"], self._aad(self.head, "pw"))
        except InvalidTag:
            self._fail()
            raise VaultError("كلمة المرور غير صحيحة") from None
        self.store.set("vault_tries", {"n": 0, "until": 0})
        return kf

    def _rekey(self, **ch):
        h = json.loads(json.dumps(self.head))
        ch.get("fn")(h)
        self._save_head(h)
        self._save_index()  # رقم جديد، لحتى النسخة الاحتياطية تتحدث كمان

    def change_pw(self, old, new, recovery=None):
        """recovery: إذا نسي كلمة المرور وفتح بمفتاح الاسترداد."""
        self.check_pw(new)
        with self.lock:
            if recovery:
                try:
                    _unwrap(self._kek_rec(self.head, recovery), self.head["wrap"]["rec"], self._aad(self.head, "rec"))
                except InvalidTag:
                    self._fail()
                    raise VaultError("مفتاح الاسترداد غير صحيح") from None
                kf = None
            else:
                kf = self._confirm(old)

            def fn(h):
                h["salt"], h["kdf"] = _b(os.urandom(16)), dict(KDF)
                if recovery and h.pop("keyfile", None):
                    self._no_hello(h)  # كان مربوط بملف المفتاح الضايع
                h["wrap"]["pw"] = _wrap(self._kek_pw(h, new, kf), self.master, self._aad(h, "pw"))
            self._rekey(fn=fn)

    def new_rec(self, pw):
        with self.lock:
            self._confirm(pw)
            rec = new_recovery()
            self._rekey(fn=lambda h: h["wrap"].update(rec=_wrap(self._kek_rec(h, rec), self.master, self._aad(h, "rec"))))
            return rec

    @staticmethod
    def _no_hello(h):
        h["wrap"].pop("hello", None)
        h.pop("hello", None)

    def set_hello(self, on, pw):
        with self.lock:
            kf = self._confirm(pw)
            name = "Basma.Vault." + self.head["id"]
            if not on:
                self._rekey(fn=self._no_hello)
        if not on:
            hello_delete(name)
            return
        if not hello_supported():
            raise VaultError("Windows Hello غير مُعدّ على هذا الجهاز. فعّله من إعدادات ويندوز أولاً")
        ch = os.urandom(32)
        sig = hello_sign(name, ch, create=True)
        with self.lock:
            if not self.master:
                raise VaultError("أُقفلت الخزنة قبل إكمال الإعداد")

            def fn(h):
                h["hello"] = _b(ch)
                h["wrap"]["hello"] = _wrap(self._kek_hello(h, sig, kf), self.master, self._aad(h, "hello"))
            self._rekey(fn=fn)

    def set_keyfile(self, folder, pw):
        """folder: مكان حفظ ملف المفتاح، أو فاضي لإلغائه."""
        with self.lock:
            self._confirm(pw)
            if not folder:
                def off(h):
                    h.pop("keyfile", None)
                    self._no_hello(h)
                    h["wrap"]["pw"] = _wrap(self._kek_pw(h, pw, None), self.master, self._aad(h, "pw"))
                self._rekey(fn=off)
                self._save(keypath=None)
                return
            if not os.path.isdir(folder) or _inside(folder, self.dir):
                raise VaultError("اختر مجلداً على ذاكرة خارجية")
            if os.path.splitdrive(os.path.abspath(folder))[0].lower() == os.path.splitdrive(self.dir)[0].lower():
                raise VaultError("اختر قرصاً غير قرص الخزنة. وجودهما معاً يلغي فائدة ملف المفتاح")
            if self.head.get("keyfile"):
                raise VaultError("ملف المفتاح مفعّل. ألغِه أولاً لإنشاء ملف جديد")
            kid, raw = uuid.uuid4().hex, os.urandom(64)
            p = os.path.join(folder, f"basma-{kid[:8]}.bkey")
            _write(p, json.dumps({"id": kid, "key": _b(raw)}).encode())
            with open(p, encoding="ascii") as f:
                if _u(json.load(f)["key"]) != raw:
                    raise VaultError("تعذّر حفظ ملف المفتاح")
            root = os.path.splitdrive(os.path.abspath(folder))[0] + "\\"
            self._save(keypath=None if os.path.normcase(folder) == os.path.normcase(root) else folder)

            def on(h):
                h["keyfile"] = kid
                self._no_hello(h)
                h["wrap"]["pw"] = _wrap(self._kek_pw(h, pw, raw), self.master, self._aad(h, "pw"))
            self._rekey(fn=on)

    # ------------------------------------------------ للواجهة
    def set_opts(self, b):
        ch = {}
        if b.get("idle") in IDLE_CHOICES:
            ch["idle"] = b["idle"]
        if "shield" in b:
            ch["shield"] = bool(b["shield"])
        self._save(**ch)

    def state(self):
        """بدون رمز الجلسة: ما في ولا اسم ملف هون."""
        c = self.cfg()
        h, err = None, None
        if c["dir"]:
            try:
                h = self.head or self._load_head()
            except VaultError as e:
                err = str(e)
        return {"exists": bool(c["dir"]), "dir": c["dir"], "error": err, "locked": self.master is None, "wait": self.wait_left(),
                "hello": bool(h and "hello" in h["wrap"]), "keyfile": bool(h and h.get("keyfile")), "why": self.why_locked,
                "linger": len(self.linger), "left": len(self.leftovers()) if not self.master else 0,
                "parent": self.default_parent()}

    def view(self, at="", q=""):
        with self.lock:
            pre = at.strip("/") + "/" if at.strip("/") else ""
            dirs, files = {}, []
            q = q.strip().lower()
            for f in self.index["files"]:
                if not f["n"].startswith(pre):
                    continue
                rel = f["n"][len(pre):]
                if q:
                    if q in rel.lower():
                        files.append(f)
                elif "/" in rel:
                    d = dirs.setdefault(rel.split("/")[0], {"n": 0, "size": 0})
                    d["n"] += 1
                    d["size"] += f["size"]
                else:
                    files.append(f)
            files.sort(key=lambda f: f["n"].lower())
            c = self.cfg()
            job = dict(self.job) if self.job else None
            if job:
                job["failed_n"], job["failed"] = len(job["failed"]), job["failed"][:20]
            return {"dirs": [{"name": k, **v} for k, v in sorted(dirs.items(), key=lambda x: x[0].lower())],
                    "files": [{"id": f["id"], "name": f["n"][len(pre):], "size": f["size"], "mt": f["mt"], "open": f["id"] in self.opened}
                              for f in files[:500]], "more": max(0, len(files) - 500),
                    "count": len(self.index["files"]), "size": sum(f["size"] for f in self.index["files"]),
                    "job": job, "warn": self.warn, "opened": len(self.opened),
                    "cfg": {k: c[k] for k in ("idle", "backup", "backup_ts", "backup_err", "shield", "dir")},
                    "backup_here": bool(c["backup"] and os.path.isdir(c["backup"])),
                    "same_drive": bool(c["backup"] and c["dir"] and c["backup"][:2].lower() == c["dir"][:2].lower()),
                    "hello": "hello" in self.head["wrap"], "hello_can": hello_supported(), "keyfile": bool(self.head.get("keyfile"))}
