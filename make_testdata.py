import os, random, shutil, sys
from PIL import Image, ImageDraw

root = sys.argv[1]
shutil.rmtree(root, ignore_errors=True)
for d in ["photos", "backup/photos", "whatsapp", "docs", "music", "docs/old"]:
    os.makedirs(os.path.join(root, d), exist_ok=True)

random.seed(1)

def make_img(path, seed, size=(1200, 900)):
    r = random.Random(seed)
    img = Image.new("RGB", size, (r.randint(0, 255), r.randint(0, 255), r.randint(0, 255)))
    d = ImageDraw.Draw(img)
    for _ in range(40):
        x, y = r.randint(0, size[0]), r.randint(0, size[1])
        d.ellipse([x, y, x + r.randint(50, 300), y + r.randint(50, 300)],
                  fill=(r.randint(0, 255), r.randint(0, 255), r.randint(0, 255)))
    img.save(path, quality=92)
    return img

img = make_img(os.path.join(root, "photos", "beach.jpg"), 1)
shutil.copy(os.path.join(root, "photos", "beach.jpg"), os.path.join(root, "backup/photos", "beach (1).jpg"))
# نسخة مصغرة ومضغوطة (متشابهة مش متطابقة)
img.resize((600, 450)).save(os.path.join(root, "whatsapp", "IMG-2024-WA0001.jpg"), quality=60)
make_img(os.path.join(root, "photos", "mountain.jpg"), 2)
make_img(os.path.join(root, "photos", "city.jpg"), 3)

# فيديو وهمي كبير مكرر 3 مرات
big = os.urandom(3 * 1024 * 1024)
for p in ["photos/trip.mp4", "backup/photos/trip.mp4", "whatsapp/VID-0001.mp4"]:
    with open(os.path.join(root, p), "wb") as f:
        f.write(big)

# ملفين نفس البداية والنهاية بس الوسط مختلف (لازم ما ينعتبروا مكررات)
head, tail = os.urandom(64 * 1024), os.urandom(64 * 1024)
for i, p in enumerate(["music/song_a.mp3", "music/song_b.mp3"]):
    with open(os.path.join(root, p), "wb") as f:
        f.write(head + bytes([i]) * 200_000 + tail)

# مستند مكرر
pdf = os.urandom(150_000)
for p in ["docs/report.pdf", "docs/old/report - Copy.pdf"]:
    with open(os.path.join(root, p), "wb") as f:
        f.write(pdf)
# فيديو حقيقي بنسختين: دقة عالية ومنخفضة (متشابهين مش متطابقين) + فيديو مختلف
import cv2
import numpy as np

def make_video(path, size, seed, frames=90):
    r = np.random.default_rng(seed)
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 30, size)
    base = r.integers(0, 255, (9, 16, 3), dtype=np.uint8)
    for i in range(frames):
        img = cv2.resize(np.roll(base, i // 10, axis=1), size, interpolation=cv2.INTER_NEAREST)
        cv2.circle(img, (int(size[0] * (i / frames)), size[1] // 2), size[1] // 6, (255, 255, 255), -1)
        vw.write(img)
    vw.release()

os.makedirs(os.path.join(root, "videos"), exist_ok=True)
make_video(os.path.join(root, "videos", "concert-HD.mp4"), (1280, 720), 7)
make_video(os.path.join(root, "whatsapp", "VID-concert.mp4"), (640, 360), 7)
make_video(os.path.join(root, "videos", "other.mp4"), (1280, 720), 99)

# مجلدات فاضية، ومجلد ما فيه غير node_modules (لازم ما ينعتبر فاضي)
os.makedirs(os.path.join(root, "empty1", "inner", "deeper"), exist_ok=True)
os.makedirs(os.path.join(root, "empty2"), exist_ok=True)
os.makedirs(os.path.join(root, "project", "node_modules", "pkg"), exist_ok=True)
with open(os.path.join(root, "project", "node_modules", "pkg", "index.js"), "w") as f:
    f.write("x")
print("ok")
