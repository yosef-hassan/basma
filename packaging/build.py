# -*- coding: utf-8 -*-
"""بناء بصمة: نسخة exe بـ PyInstaller، وبعدها ملف التثبيت بـ Inno Setup.

الاستخدام:  python packaging/build.py
الناتج:     dist/Basma/Basma.exe  و  dist/Basma-Setup-<الإصدار>.exe  و ملف .sha256 جنبه
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "packaging")
# البناء بمجلد مساره قصير: بعض ملفات المكتبات مساراتها طويلة وبتتعدى حد ويندوز (260 حرف)
BROOT = os.environ.get("BASMA_BUILD") or os.path.join(tempfile.gettempdir(), "basma-build")
DIST = os.path.join(BROOT, "dist")
WORK = os.path.join(BROOT, "work")
OUT = os.path.join(ROOT, "dist")  # ملف التثبيت النهائي
ISCC = os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Inno Setup 6\ISCC.exe")


def version():
    src = open(os.path.join(ROOT, "basma", "server.py"), encoding="utf-8").read()
    return re.search(r'^VERSION = "([\d.]+)"', src, re.M).group(1)


def version_file(ver):
    nums = (ver.split(".") + ["0"] * 4)[:4]
    t = ", ".join(nums)
    path = os.path.join(WORK, "version_info.txt")
    os.makedirs(WORK, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({t}), prodvers=({t}), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040104B0', [
    StringStruct('CompanyName', 'Basma'), StringStruct('FileDescription', 'Basma'),
    StringStruct('FileVersion', '{ver}'), StringStruct('InternalName', 'Basma'),
    StringStruct('OriginalFilename', 'Basma.exe'), StringStruct('ProductName', 'Basma'),
    StringStruct('ProductVersion', '{ver}')])]),
    VarFileInfo([VarStruct('Translation', [0x0401, 1200])])])
""")
    return path


def pyinstaller(ver):
    if not os.path.isfile(os.path.join(ROOT, "basma", "bin", "ffmpeg.exe")):
        sys.exit("basma/bin/ffmpeg.exe غير موجود. ضعه قبل البناء (راجع README)")
    sep = os.pathsep
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
            "--name", "Basma", "--icon", os.path.join(PKG, "art", "basma.ico"),
            "--version-file", version_file(ver),
            "--distpath", DIST, "--workpath", WORK, "--specpath", WORK,
            "--add-data", f"{os.path.join(ROOT, 'basma', 'ui')}{sep}basma/ui",
            "--add-data", f"{os.path.join(ROOT, 'basma', 'bin')}{sep}basma/bin",
            "--collect-submodules", "basma", "--collect-all", "webview", "--collect-submodules", "pystray", "--collect-all", "winrt", "--collect-submodules", "windows_toasts", "--collect-submodules", "cryptography",
            "--exclude-module", "tkinter", "--exclude-module", "matplotlib", "--exclude-module", "IPython",
            "--paths", ROOT, os.path.join(PKG, "basma_entry.py")]
    subprocess.run(args, check=True, cwd=ROOT)


def inno(ver):
    if not os.path.isfile(ISCC):
        sys.exit("لم يُعثر على Inno Setup")
    os.makedirs(OUT, exist_ok=True)
    subprocess.run([ISCC, f"/DAppVersion={ver}", f"/DDistDir={DIST}", f"/O{OUT}", os.path.join(PKG, "basma.iss")], check=True)
    setup = os.path.join(OUT, f"Basma-Setup-{ver}.exe")
    h = hashlib.sha256(open(setup, "rb").read()).hexdigest()
    with open(setup + ".sha256", "w", encoding="ascii") as f:
        f.write(f"{h}  {os.path.basename(setup)}\n")
    return setup, h


if __name__ == "__main__":
    ver = version()
    print("الإصدار:", ver)
    if "--skip-exe" not in sys.argv:
        pyinstaller(ver)
    setup, h = inno(ver)
    print("تم:", setup, os.path.getsize(setup) // 1048576, "MB", h)
