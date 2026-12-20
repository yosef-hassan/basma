# -*- coding: utf-8 -*-
"""عمليات الملفات: سلة المحذوفات، الاسترجاع منها، والنقل لمجلد."""
import ctypes
import os
import shutil
import subprocess

IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000


def send_to_recycle_bin(path):
    if not IS_WINDOWS:
        raise OSError("سلة المحذوفات مدعومة على ويندوز فقط")
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI, FOF_WANTNUKEWARNING = 3, 0x4, 0x10, 0x40, 0x400, 0x4000
    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = os.path.abspath(path) + "\0"
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING
    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if res != 0:
        raise OSError(f"تعذّر النقل إلى سلة المحذوفات (الرمز {res})")
    if op.fAnyOperationsAborted:
        raise OSError("تم إلغاء العملية")
    if os.path.exists(path):
        raise OSError("الملف لا يزال موجوداً")


_RESTORE_PS = r"""
$ErrorActionPreference = 'Stop'
$target = $env:BASMA_TARGET
$dir = Split-Path $target -Parent
$name = Split-Path $target -Leaf
$shell = New-Object -ComObject Shell.Application
$bin = $shell.Namespace(10)
$best = $null; $bestDate = $null
foreach ($item in $bin.Items()) {
  $from = $item.ExtendedProperty('System.Recycle.DeletedFrom')
  # ويندوز ممكن يخفي الامتداد بالاسم، فبنقارن بالحالتين
  $ext = [IO.Path]::GetExtension($item.Path)
  $n1 = $item.Name
  $n2 = $item.Name + $ext
  if ($from -and ($from.TrimEnd('\') -ieq $dir.TrimEnd('\')) -and ($n1 -ieq $name -or $n2 -ieq $name)) {
    $d = $item.ExtendedProperty('System.Recycle.DateDeleted')
    if ($best -eq $null -or $d -gt $bestDate) { $best = $item; $bestDate = $d }
  }
}
if ($best -eq $null) { Write-Output 'NOTFOUND'; exit 0 }
if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
$shell.Namespace($dir).MoveHere($best, 0x14)
Start-Sleep -Milliseconds 400
if (Test-Path -LiteralPath $target) { Write-Output 'OK' } else { Write-Output 'FAILED' }
"""


def restore_from_recycle_bin(path):
    if not IS_WINDOWS:
        raise OSError("مدعوم على ويندوز فقط")
    if os.path.exists(path):
        raise OSError("يوجد ملف بالاسم نفسه في الموقع الأصلي")
    env = dict(os.environ, BASMA_TARGET=os.path.abspath(path))
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _RESTORE_PS],
        capture_output=True, text=True, env=env, timeout=120, creationflags=CREATE_NO_WINDOW)
    out = (r.stdout or "").strip().splitlines()
    status = out[-1] if out else ""
    if status == "NOTFOUND":
        raise OSError("لم يُعثر على الملف في سلة المحذوفات (ربما تم إفراغها)")
    if status != "OK":
        raise OSError("تعذّرت الاستعادة")


def unique_dest(folder, name):
    base, ext = os.path.splitext(name)
    dest = os.path.join(folder, name)
    i = 1
    while os.path.exists(dest):
        dest = os.path.join(folder, f"{base} ({i}){ext}")
        i += 1
    return dest


def move_to_folder(path, folder):
    os.makedirs(folder, exist_ok=True)
    dest = unique_dest(folder, os.path.basename(path))
    shutil.move(path, dest)
    return dest


def move_back(dest, original):
    if os.path.exists(original):
        raise OSError("يوجد ملف بالاسم نفسه في الموقع الأصلي")
    if not os.path.exists(dest):
        raise OSError("الملف غير موجود في المجلد الذي نُقل إليه")
    os.makedirs(os.path.dirname(original), exist_ok=True)
    shutil.move(dest, original)


def open_file(path):
    os.startfile(path)  # noqa


def reveal(path):
    subprocess.Popen(f'explorer /select,"{os.path.abspath(path)}"')
