# -*- coding: utf-8 -*-
"""بيبني basma/bin/oui.dat (أسماء مصنّعي الأجهزة) من سجل IEEE العام الموجود بحزمة netaddr.

الاستخدام: python packaging/make_oui.py <مسار oui.txt>
"""
import os
import re
import sys
import zlib

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "basma", "bin", "oui.dat")
rows = {}
with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
    for line in f:
        m = re.match(r"^([0-9A-F]{6})\s+\(base 16\)\s+(.+)$", line.strip())
        if m:
            n = re.sub(r"[,.]?\s*\b(co|corp|corporation|inc|ltd|limited|llc|gmbh|company|technologies|technology|international|electronics)\b\.?", "", m[2], flags=re.I)
            rows[m[1]] = " ".join(n.split()).strip(" ,.&")[:28] or m[2][:28]
data = "\n".join(k + v for k, v in sorted(rows.items())).encode("utf-8")
with open(OUT, "wb") as f:
    f.write(zlib.compress(data, 9))
print(len(rows), os.path.getsize(OUT))
