import os, sys, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from basma.store import Store
from basma.engine import Scanner, ToolsJob

root = sys.argv[1]
db = os.path.join(tempfile.gettempdir(), "basma-test.db")
if os.path.exists(db):
    os.remove(db)
store = Store(db)
opts = {"roots": [root], "types": ["image", "video", "audio", "document", "other"], "min_size": 1,
        "similar_images": True, "similar_videos": True, "skip_system": True, "exclusions": []}


def run(label):
    s = Scanner(store)
    s.start(opts)
    while s.running():
        time.sleep(0.05)
    st = s.get()
    print(f"== {label}: phase={st['phase']} elapsed={st.get('elapsed')} cached={st.get('cached')} err={st.get('error')}")
    for g in s.results()["groups"]:
        print(f"  [{g['kind']}/{g['category']}] wasted={g['wasted']} keep={g['keep']} ({g['reason']})")
        for f in g["files"]:
            extra = f"{f['width']}x{f['height']}" if f.get("width") else ""
            if f.get("duration"):
                extra += f" {f['duration']:.1f}s"
            print("     ", os.path.relpath(f["path"], root), extra)
    return s


run("first scan")
run("second scan (cache)")

t = ToolsJob()
t.start(opts)
while t.running():
    time.sleep(0.05)
print("== tools:", t.get()["phase"])
print("  large:", [(os.path.relpath(x["path"], root), x["size"]) for x in t.result["large"][:4]])
print("  empty:", [os.path.relpath(d, root) for d in t.result["empty"]])
