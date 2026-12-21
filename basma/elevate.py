"""تشغيل سكربت PowerShell بصلاحيات المسؤول وقراءة نتيجته.

إذا البرنامج مش مسؤول، ويندوز بيطلب الموافقة (UAC). المعاملات بتنبعت بملف JSON
والنتيجة بترجع بملف JSON، عشان ما نتعامل مع علامات التنصيص بسطر الأوامر.
"""
import ctypes
import json
import os
import tempfile
import time
import uuid
from ctypes import wintypes


class _SEI(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


HEAD = r"""
$ErrorActionPreference = 'Stop'
$P = Get-Content -LiteralPath $args[0] -Raw -Encoding UTF8 | ConvertFrom-Json
$OUT = $args[1]
function Done($o) { $o | ConvertTo-Json -Depth 5 -Compress | Set-Content -LiteralPath $OUT -Encoding UTF8; exit 0 }
try {
"""
TAIL = r"""
} catch { Done @{ ok = $false; error = $_.Exception.Message } }
"""


def run_admin_ps(body, params=None, timeout=900):
    """body: كود PowerShell بيقرأ المعاملات من $P وبيرجع النتيجة بـ Done @{...}."""
    tag = uuid.uuid4().hex[:10]
    folder = tempfile.gettempdir()
    script = os.path.join(folder, f"basma-admin-{tag}.ps1")
    pfile = os.path.join(folder, f"basma-admin-{tag}.json")
    out = os.path.join(folder, f"basma-admin-{tag}.out.json")
    # BOM عشان PowerShell 5 يقرا النصوص العربية صح
    with open(script, "w", encoding="utf-8-sig") as f:
        f.write(HEAD + body + TAIL)
    with open(pfile, "w", encoding="utf-8") as f:
        json.dump(params or {}, f, ensure_ascii=False)
    try:
        info = _SEI()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
        info.hwnd = ctypes.windll.user32.GetForegroundWindow()
        info.lpVerb = "runas"
        info.lpFile = "powershell.exe"
        info.lpParameters = f'-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{script}" "{pfile}" "{out}"'
        info.nShow = 0
        if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
            err = ctypes.GetLastError()
            if err == 1223:
                raise PermissionError("تم إلغاء طلب صلاحيات المسؤول")
            raise OSError(f"تعذر التشغيل بصلاحيات المسؤول (رمز {err})")
        k32 = ctypes.windll.kernel32
        end = time.time() + timeout
        try:
            while k32.WaitForSingleObject(info.hProcess, 500) == 0x102:  # WAIT_TIMEOUT
                if time.time() > end:
                    raise TimeoutError("استغرقت العملية وقتاً أطول من المتوقع")
        finally:
            k32.CloseHandle(info.hProcess)
        try:
            with open(out, encoding="utf-8-sig") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"ok": False, "error": "لم تُرجِع العملية أي نتيجة"}
    finally:
        for p in (script, pfile, out):
            try:
                os.remove(p)
            except OSError:
                pass
