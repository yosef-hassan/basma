# -*- coding: utf-8 -*-
"""كل اشي إله علاقة بالصور والفيديو والصوت: بصمات بصرية، معلومات، وصور مصغرة."""
import io
import os

# نسكّت رسائل ffmpeg عن الملفات التالفة
os.environ.setdefault("OPENCV_LOG_LEVEL", "OFF")
os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")

try:
    from PIL import Image, ImageOps

    HAS_PIL = True
except Exception:
    HAS_PIL = False

try:
    import cv2

    cv2.setLogLevel(0) if hasattr(cv2, "setLogLevel") else None
    HAS_CV = True
except Exception:
    HAS_CV = False

try:
    import mutagen

    HAS_MUTAGEN = True
except Exception:
    HAS_MUTAGEN = False

VIDEO_SAMPLES = (0.1, 0.3, 0.5, 0.7, 0.9)


def _dhash_gray(img):
    """img: صورة PIL رمادية. بيرجع بصمة 64 بت."""
    img = img.resize((9, 8), Image.BILINEAR)
    px = list(img.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return bits


def image_info(path):
    """يرجع (dhash, width, height)."""
    with Image.open(path) as img:
        w, h = img.size
        try:
            img.draft("L", (64, 64))
        except Exception:
            pass
        img = img.convert("L")
        return _dhash_gray(img), w, h


def _open_video(path):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise OSError("ما قدرت أفتح الفيديو")
    return cap


def video_meta(cap):
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    dur = frames / fps if fps > 0 and frames > 0 else 0
    return dur, w, h


def video_info(path):
    """يرجع (vhash كنص hex لخمس بصمات, duration, width, height)."""
    cap = _open_video(path)
    try:
        dur, w, h = video_meta(cap)
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        hashes = []
        if frames > 0:
            for pos in VIDEO_SAMPLES:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(frames * pos))
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
                bits = 0
                for r in range(8):
                    for c in range(8):
                        bits = (bits << 1) | (1 if small[r, c] > small[r, c + 1] else 0)
                hashes.append(bits)
        vhash = ",".join(f"{x:016x}" for x in hashes) if len(hashes) == len(VIDEO_SAMPLES) else None
        return vhash, dur, w, h
    finally:
        cap.release()


def audio_duration(path):
    if not HAS_MUTAGEN:
        return None
    try:
        f = mutagen.File(path)
        if f is not None and f.info is not None:
            return float(f.info.length)
    except Exception:
        pass
    return None


def video_distance(a, b):
    """متوسط الفرق بين بصمات الإطارات (0 = متطابق)."""
    xa = [int(x, 16) for x in a.split(",")]
    xb = [int(x, 16) for x in b.split(",")]
    return sum((p ^ q).bit_count() for p, q in zip(xa, xb)) / len(xa)


def thumbnail(path, category, size=360):
    """يرجع JPEG bytes أو None."""
    if category == "image" and HAS_PIL:
        with Image.open(path) as img:
            try:
                img.draft("RGB", (size * 2, size * 2))
            except Exception:
                pass
            img = ImageOps.exif_transpose(img)
            img.thumbnail((size, size))
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=82)
            return buf.getvalue()
    if category == "video" and HAS_CV and HAS_PIL:
        cap = _open_video(path)
        try:
            frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            if frames > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(frames * 0.15))
            ok, frame = cap.read()
            if not ok:
                return None
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            img.thumbnail((size, size))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=80)
            return buf.getvalue()
        finally:
            cap.release()
    return None
