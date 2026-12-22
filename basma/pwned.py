# -*- coding: utf-8 -*-
"""كلمات المرور المسرّبة: بنبعت أول 5 خانات من بصمة الكلمة بس، والمطابقة بتصير على الجهاز."""
import hashlib
import http.client
import ssl

HOST = "api.pwnedpasswords.com"


def fetch(prefix):
    c = http.client.HTTPSConnection(HOST, timeout=12, context=ssl.create_default_context())
    try:
        # الحشو بيخلي حجم الرد متشابه، فما حدا بيعرف منه أي جزء انطلب
        c.request("GET", "/range/" + prefix, headers={"User-Agent": "Basma", "Add-Padding": "true"})
        r = c.getresponse()
        body = r.read(4_000_000)
        if r.status != 200:
            raise RuntimeError("تعذّر الوصول إلى خدمة الفحص. أعد المحاولة بعد قليل")
        return body.decode("ascii", "ignore")
    finally:
        c.close()


def check(pw, get=fetch):
    if not isinstance(pw, str) or not pw:
        raise ValueError("أدخل كلمة المرور أولاً")
    if len(pw) > 512:
        raise ValueError("كلمة المرور أطول من المتوقع")
    h = hashlib.sha1(pw.encode("utf-8")).hexdigest().upper()
    try:
        body = get(h[:5])
    except OSError:
        raise RuntimeError("تعذّر الاتصال بخدمة الفحص. تحقق من الإنترنت") from None
    n = 0
    for line in body.splitlines():
        a, _, b = line.partition(":")
        if a.strip().upper() == h[5:]:
            n = int(b.strip() or 0)
            break
    return {"count": n, "length": len(pw)}
