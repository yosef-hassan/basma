# -*- coding: utf-8 -*-
"""منظم الملفات: بيرتّب ملفات مجلد بمجلدات فرعية حسب النوع أو التاريخ، مع إمكانية التراجع."""
import os
import time
import uuid

from . import actions

GROUPS = [
    ("الصور", {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".heif", ".svg", ".ico", ".raw", ".cr2", ".nef", ".arw", ".dng"}),
    ("الفيديو", {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".3gp", ".mpg", ".mpeg"}),
    ("الصوت", {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma", ".opus", ".amr"}),
    ("المستندات", {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md", ".epub"}),
    ("الجداول والعروض", {".xls", ".xlsx", ".csv", ".ods", ".ppt", ".pptx", ".odp"}),
    ("الملفات المضغوطة", {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"}),
    ("البرامج", {".exe", ".msi", ".msix", ".appx", ".bat", ".apk"}),
    ("التصاميم", {".psd", ".ai", ".xd", ".fig", ".sketch", ".indd", ".blend", ".dwg"}),
    ("البرمجة", {".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".java", ".c", ".cpp", ".cs", ".php", ".sql"}),
]
EXT_GROUP = {e: g for g, exts in GROUPS for e in exts}
OTHER = "أخرى"
# ملفات تحت التنزيل أو مؤقتة ما منلمسها
SKIP_EXT = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload", ".!ut", ".lnk", ".url", ".ini"}
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def plan(folder, mode="type", min_age=0):
    """بيرجع قائمة النقلات بدون ما ينفذها. mode: type | date | type_date"""
    moves = []
    now = time.time()
    try:
        entries = list(os.scandir(folder))
    except OSError as e:
        raise OSError("تعذّر فتح المجلد") from e
    for e in entries:
        try:
            if not e.is_file(follow_symlinks=False) or e.name.startswith((".", "~$")):
                continue
            ext = os.path.splitext(e.name)[1].lower()
            if ext in SKIP_EXT:
                continue
            st = e.stat()
            if min_age and now - st.st_mtime < min_age:
                continue
            t = time.localtime(st.st_mtime)
            date_dir = os.path.join(str(t.tm_year), f"{t.tm_mon:02d} - {MONTHS[t.tm_mon - 1]}")
            grp = EXT_GROUP.get(ext, OTHER)
            sub = grp if mode == "type" else date_dir if mode == "date" else os.path.join(grp, str(t.tm_year))
            moves.append({"src": e.path, "name": e.name, "size": st.st_size, "group": grp,
                          "dest_dir": os.path.join(folder, sub), "sub": sub})
        except OSError:
            continue
    moves.sort(key=lambda m: (m["sub"], m["name"].lower()))
    summary = {}
    for m in moves:
        s = summary.setdefault(m["sub"], {"count": 0, "size": 0})
        s["count"] += 1
        s["size"] += m["size"]
    return {"folder": folder, "mode": mode, "moves": moves[:2000], "total": len(moves),
            "summary": [{"sub": k, **v} for k, v in sorted(summary.items(), key=lambda x: -x[1]["count"])]}


def apply(folder, mode, store, min_age=0):
    p = plan(folder, mode, min_age)
    batch = "o" + uuid.uuid4().hex[:9]
    done, failed = 0, []
    for m in p["moves"]:
        try:
            dest = actions.move_to_folder(m["src"], m["dest_dir"])
            store.add_history(m["src"], m["size"], "organize", dest, batch)
            done += 1
        except Exception as e:
            failed.append({"path": m["src"], "error": str(e)})
    return {"done": done, "failed": failed, "batch": batch}


def undo(batch, store):
    ok, failed = 0, []
    dirs = set()
    for h in store.list_history(5000):
        if h["batch"] != batch or h["restored"] or h["action"] != "organize":
            continue
        try:
            actions.move_back(h["dest"], h["path"])
            store.mark_restored(h["id"])
            dirs.add(os.path.dirname(h["dest"]))
            ok += 1
        except Exception as e:
            failed.append({"path": h["path"], "error": str(e)})
    # نشيل المجلدات اللي عملناها إذا ضلت فاضية
    for d in sorted(dirs, key=len, reverse=True):
        for x in (d, os.path.dirname(d)):
            try:
                os.rmdir(x)
            except OSError:
                pass
    return {"restored": ok, "failed": failed}
