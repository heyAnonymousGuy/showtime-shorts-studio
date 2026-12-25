"""Local editing utilities for Showtime Shorts."""
import copy, json, random, subprocess, math
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from core import *

PRESETS = {
    "tiktok": (1080, 1920, 60, "12M"),
    "shorts": (1080, 1920, 60, "16M"),
    "reels": (1080, 1920, 30, "10M"),
    "draft": (540, 960, 30, "3M"),
}

def highlights(folder, output):
    """Rank visual changes and motion. Semantic labels require human review."""
    folder = Path(folder)
    if not folder.is_dir(): die("Choose an existing clips folder")
    results = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in EXT: continue
        cap = cv2.VideoCapture(str(p)); fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or fps <= 0: cap.release(); continue
        dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
        prev = None; scores = []; step = max(1, round(fps / 4)); i = 0
        while i < dur * fps:
            cap.set(cv2.CAP_PROP_POS_FRAMES, i); ok, im = cap.read()
            if not ok: break
            g = cv2.cvtColor(cv2.resize(im, (160, 90)), cv2.COLOR_BGR2GRAY)
            if prev is not None:
                score = float(np.mean(cv2.absdiff(g, prev)))
                scores.append((score, round(i / fps, 2)))
            prev = g; i += step
        cap.release()
        chosen = []
        for score, t in sorted(scores, reverse=True):
            if all(abs(t - x["peak"]) > 2 for x in chosen):
                chosen.append(dict(clip=str(p.relative_to(folder)).replace("\\", "/"),
                                   **{"in": round(max(0, t-1), 2), "out": round(min(dur, t+1), 2)},
                                   peak=t, score=round(score, 2)))
            if len(chosen) >= 8: break
        results.extend(chosen)
    results.sort(key=lambda x: x["score"], reverse=True)
    save(output, results); print("Highlight candidates:", output, len(results))

def beats(audio, output):
    """Estimate onset times from a user-provided audio file."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-vn", "-ac", "1",
                        "-ar", "22050", "-f", "f32le", "-"], capture_output=True, check=True)
    y = np.frombuffer(r.stdout, np.float32); sr = 22050; hop = 256; size = 1024
    if len(y) < size: die("Audio is too short")
    frames = np.lib.stride_tricks.sliding_window_view(y, size)[::hop]
    spec = np.abs(np.fft.rfft(frames * np.hanning(size), axis=1))
    flux = np.maximum(0, np.diff(spec, axis=0)).sum(axis=1)
    threshold = np.median(flux) + 1.5 * np.median(np.abs(flux - np.median(flux)))
    times = []
    for i in range(1, len(flux)-1):
        t = round((i * hop + size/2) / sr, 3)
        if flux[i] > threshold and flux[i] >= flux[i-1] and flux[i] > flux[i+1] and (not times or t-times[-1] >= .18):
            times.append(t)
    save(output, dict(audio=str(Path(audio).resolve()), onsets=times)); print("Onsets:", len(times), output)

def hooks(plan, output):
    """Produce editable hook and caption alternatives using the existing claims."""
    first = plan["beats"][0]["say"].replace("|", " ").strip().rstrip(".!?")
    variants = [first + ".", "Imagine this. " + first + ".", "Here's the scary part. " + first + ".",
                "What happens when " + first[:1].lower() + first[1:] + "?"]
    save(output, variants); print("Hook suggestions:", output)

def variations(plan, count, folder, hookfile=None):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    opts = load(hookfile, []) if hookfile else []
    for i in range(count):
        p = copy.deepcopy(plan); p["id"] = f"{plan['id']}-v{i+1}"; p["title"] = f"{plan['title']} · Cut {i+1}"[:100]
        if opts: p["beats"][0]["say"] = opts[i % len(opts)]
        else: p["beats"][0]["zoom"] = [1.02, 1.08, 1.13][i % 3]
        if i: p["beats"][0]["move"] = ["push", "whip", "flip"][i % 3]
        save(folder / (p["id"] + ".json"), p)
    print("Variations:", folder)

def quality(video):
    cap = cv2.VideoCapture(str(video)); fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or fps <= 0: die("Unreadable video")
    bad = []; i = 0; step = max(1, round(fps / 4)); prev = None
    while True:
        ok, im = cap.read()
        if not ok: break
        if i % step == 0:
            g = cv2.cvtColor(cv2.resize(im, (160, 284)), cv2.COLOR_BGR2GRAY)
            if g.mean() < 9: bad.append(dict(time=round(i/fps, 2), issue="dark frame"))
            if prev is not None and np.mean(cv2.absdiff(g, prev)) > 55:
                bad.append(dict(time=round(i/fps, 2), issue="abrupt visual change"))
            prev = g
        i += 1
    cap.release(); return dict(duration=round(i/fps, 2), findings=bad,
                               note="Review flagged frames. Cuts and intentional fades can trigger warnings.")

def export(src, dest, preset):
    w,h,fps,rate = PRESETS[preset]; Path(dest).parent.mkdir(parents=True, exist_ok=True)
    if Path(src).resolve() == Path(dest).resolve(): die("Choose a different export path")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps}",
                    "-c:v", "libx264", "-preset", "fast", "-b:v", rate, "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dest)], check=True)
    print("Exported:", dest)

def preview(plan, time=0, size=(360,640)):
    """Approximate a shot locally for quick timeline review without a full render."""
    lib = library(); B = plan["beats"]; durations = [max(.6, len(words(b["say"])) / 3.2) for b in B]
    t = max(0, time); i = 0
    while i < len(B)-1 and t >= durations[i]: t -= durations[i]; i += 1
    b = B[i]; c = lib.get(b["clip"])
    if not c: die("Clip missing from library: " + b["clip"])
    cap = cv2.VideoCapture(c["path"]); cap.set(cv2.CAP_PROP_POS_MSEC, (b["in"] + t) * 1000)
    ok, im = cap.read(); cap.release()
    if not ok: die("Could not read preview frame")
    im = Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)); w,h = im.size
    cw = min(w, int(h*9/16)); ch = min(h, int(w*16/9)); x = max(0, min(w-cw, int(b.get("cx", .5)*w-cw/2)))
    im = im.crop((x,(h-ch)//2,x+cw,(h+ch)//2)).resize(size, Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(im); font = ImageFont.truetype(str(caption_font()), max(12, size[0]//16))
    chunks_ = chunks(b["say"]); chunk = chunks_[min(len(chunks_)-1, int(t / durations[i] * len(chunks_)))]
    style=b.get("caption_style","classic")
    if style=="clean": font=ImageFont.truetype(str(caption_font()), max(12, size[0]//18))
    d.text((size[0]/2,size[1]*plan.get("caption_y",.38)), chunk, font=font, anchor="mm",
           fill="#ffeb50" if style=="neon" else "white", stroke_width=2,
           stroke_fill="#9b23ff" if style=="neon" else "black")
    if b.get("icon"):
        from icons import cached
        p = cached(b["icon"])
        if p:
            icon = Image.open(p).convert("RGBA").resize((size[0]//10,)*2)
            im.paste(icon, (int(size[0]*.79),int(size[1]*.49)), icon)
    return im, i, sum(durations), sum(durations[:i])
