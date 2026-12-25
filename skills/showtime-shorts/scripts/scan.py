"""Look through the clips folder: size, length, busy moments, and a picture sheet of each clip so the AI can see it."""
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from core import *

CELL = 240


def frames(path, rate, start=0, dur=None):
    cmd = ["ffmpeg", "-v", "error"] + (["-ss", str(start)] if start else []) + (["-t", str(dur)] if dur else []) + ["-i", str(path), "-an", "-vf",
           f"fps={rate},scale={CELL}:{CELL}:force_original_aspect_ratio=decrease,pad={CELL}:{CELL}:(ow-iw)/2:(oh-ih)/2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE); n = CELL * CELL * 3; i = 0
    while len(b := p.stdout.read(n)) == n:
        yield start + i / rate, np.frombuffer(b, np.uint8).reshape(CELL, CELL, 3); i += 1
    p.wait()


def sheet(cells, out, cols=10):
    f = ImageFont.truetype(str(SKILL / "assets/fonts/Roboto-Bold.ttf"), 22); rows = max(1, -(-len(cells) // cols))
    s = Image.new("RGB", (cols * CELL, rows * CELL)); d = ImageDraw.Draw(s)
    for i, (t, a) in enumerate(cells):
        x, y = i % cols * CELL, i // cols * CELL; s.paste(Image.fromarray(a), (x, y)); d.text((x + 6, y + 4), f"{t:.2f}", font=f, fill="yellow", stroke_width=3, stroke_fill="black")
    out.parent.mkdir(parents=True, exist_ok=True); s.save(out, quality=88); return out


def scan(cfg):
    folder = Path(cfg["clips_folder"] or die("no clips folder yet: shorts.py folder \"C:/path/to/clips\""))
    if not folder.is_dir(): die(f"clips folder not found: {folder}")
    lib = library(); seen = set(); new = []
    for p in sorted(folder.rglob("*")):
        if p.suffix.lower() not in EXT or not p.is_file(): continue
        name = p.relative_to(folder).as_posix(); st = p.stat(); key = f"{st.st_size}-{int(st.st_mtime)}"; seen.add(name)
        if lib.get(name, {}).get("key") == key: continue
        info = ffprobe(p)
        if not info or info["dur"] < .6: print(f"skipped {name}: not a readable video"); continue
        step = max(1, round(max(.5, info["dur"] / 100) * 4)); cells, prev, mv, light = [], None, [], []   # look at 4 frames a second, show at most ~100
        for i, (t, a) in enumerate(frames(p, 4)):
            g = a[::4, ::4].mean(2); light.append(g.mean())
            if prev is not None: mv.append((float(np.abs(g - prev).mean()), t))
            prev = g
            if i % step == 0: cells.append((t, a.copy()))
        peaks = []
        for v, t in sorted(mv, reverse=True):
            if all(abs(t - q) > 1.5 for q in peaks): peaks.append(round(t, 2))
            if len(peaks) == 8: break
        out = sheet(cells, HOME / "sheets" / (name.replace("/", "__") + ".jpg"))
        lib[name] = dict(info, key=key, path=str(p), busy=sorted(peaks), light=round(float(np.mean(light or [0])), 1), sheet=str(out), moments=[])
        new.append(name); print(f"new  {name}  {info['dur']:.1f}s {info['w']}x{info['h']}  busy at {sorted(peaks)}\n     look at: {out}")
    for n in [n for n in lib if n not in seen]: lib.pop(n)
    save(HOME / "library.json", lib)
    todo = [n for n, c in lib.items() if not c["moments"]]
    print(f"{len(lib)} clips, {len(new)} new, {len(todo)} still need labels" + (": " + ", ".join(todo[:12]) if todo else ""))


def look(clip, a, b):
    """a close-up sheet, 8 frames a second, to find the exact moment something happens"""
    c = library().get(clip) or die(f"no clip called {clip}")
    b = min(b, a + 12, c["dur"]); out = sheet(list(frames(c["path"], 8, a, b - a)), HOME / "sheets" / f"{Path(clip).stem}_{a:g}-{b:g}.jpg", 8); print("look at:", out)
