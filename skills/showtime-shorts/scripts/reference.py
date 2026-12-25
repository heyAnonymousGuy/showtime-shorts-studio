"""Analyze a user-provided reference video for cuts and camera movement."""
import cv2, numpy as np
from pathlib import Path
from core import save, load, HOME, die

def analyze(path, output=None):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or fps <= 0: die("Cannot read reference video")
    prev = None; cuts = [0.0]; motion = []; frame = 0
    colors = []; zooms = []; text_rows = []
    while True:
        ok, im = cap.read()
        if not ok: break
        g = cv2.cvtColor(cv2.resize(im, (160, 284)), cv2.COLOR_BGR2GRAY).astype(np.float32)
        if frame % max(1, round(fps / 4)) == 0:
            hsv = cv2.cvtColor(cv2.resize(im, (160, 284)), cv2.COLOR_BGR2HSV)
            colors.append((frame/fps, float(hsv[:,:,1].mean()), float(hsv[:,:,2].mean())))
            # Bright horizontal text-like clusters give a rough caption position.
            white = (hsv[:,:,1] < 60) & (hsv[:,:,2] > 225)
            rows = white[:,32:128].mean(axis=1)
            row = int(np.argmax(rows[55:220])) + 55
            if rows[row] > .18: text_rows.append(row / 284)
        if prev is not None:
            diff = float(np.mean(np.abs(g - prev)))
            t = frame / fps
            if frame % max(1, round(fps / 4)) == 0 and diff < 35:
                a = prev.astype(np.uint8); b = g.astype(np.uint8)
                pts = cv2.goodFeaturesToTrack(a, 50, .03, 6)
                if pts is not None and len(pts) >= 6:
                    nxt, status, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None)
                    if nxt is not None:
                        mask = status.ravel() == 1
                        if mask.sum() >= 6:
                            M, _ = cv2.estimateAffinePartial2D(pts[mask], nxt[mask])
                            if M is not None: zooms.append(float(np.hypot(M[0,0], M[0,1])))
            if diff > 36 and t - cuts[-1] >= .25:
                cuts.append(round(t, 3)); motion.append("whip" if diff > 65 else "push")
        prev = g; frame += 1
    cap.release()
    if not frame: die("Reference contains no readable frames")
    result = {"source": str(Path(path).resolve()), "fps": fps, "duration": round(frame / fps, 3),
              "cuts": cuts, "moves": ["push"] + motion,
              "saturation": round(float(np.mean([v[1] for v in colors])), 2) if colors else 100,
              "brightness": round(float(np.mean([v[2] for v in colors])), 2) if colors else 128,
              "caption_y": round(float(np.median(text_rows)), 3) if text_rows else .38,
              "zoom": round(float(np.clip(np.median(zooms), .98, 1.04)), 3) if zooms else 1.,
              "note": "Cut detection is approximate. Review cuts and moves before use."}
    dest = Path(output) if output else HOME / "references" / (Path(path).stem + ".json")
    save(dest, result); print("Reference profile:", dest, "cuts:", len(cuts)); return dest

def apply(profile, plan):
    """Transfer transition choices by relative shot position; speech still controls timing."""
    r = load(profile)
    if not r or not r.get("moves"): die("Invalid reference profile")
    moves = r["moves"]; beats = plan["beats"]
    for i, b in enumerate(beats[:-1]):
        index = min(len(moves)-1, round(i * (len(moves)-1) / max(1, len(beats)-2)))
        b["move"] = moves[index]
        b["zoom"] = max(1., min(1.15, r.get("zoom", 1.) ** 2))
    sat = max(.75, min(1.35, r.get("saturation", 100) / 100))
    gamma = max(.85, min(1.2, 1 + (128-r.get("brightness", 128)) / 600))
    plan["look"] = f"gamma={gamma:.3f}:contrast=1.04:saturation={sat:.3f}"
    plan["caption_y"] = max(.2, min(.75, r.get("caption_y", .38)))
    duration = r.get("duration", 0)
    if duration > 0:
        plan["reference_cuts"] = [t / duration for t in r["cuts"][1:]]
    plan["reference_profile"] = str(Path(profile).resolve())
