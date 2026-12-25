"""Turn a plan + its voice timing into the finished video."""
import math, random, re, subprocess, wave
import cv2, numpy as np
from core import *
from graphics import Box, Burst, Cap, clamp, comment, outx, over, plane, premul, vignette
from PIL import Image

MOVES = ["push", "whip", "push", "flip", "push", "push", "push", "whip", "push"]     # the ad's order of cuts
SPOT = [(505, 1330, .8), (520, 1470, -.6), (500, 1480, .9), (505, 1545, -.8), (520, 1330, .7)]
PILE = [(520, 1500, 1., -4), (455, 1130, 1., 5), (610, 1330, 1.02, -7), (430, 1680, 1., 6), (600, 950, 1., -5), (520, 1230, 1.1, 3), (640, 1590, 1.05, -9), (500, 1420, 1.22, 2)]
PILE_T = [0, .18, .32, .44, .55, .65, .74, .84]
POWER = {"boom": 26, "bodyguard": 20, "door": 20, "throw": 18, "fight": 13, "weapon": 12, "weave": 11}


class Clip:
    """one shot: cropped to 9:16, sped, 60 fps. The clip's own sound is never read."""
    def __init__(s, sh, look):
        s.sh = sh; vf = f"setpts=(PTS-STARTPTS)/{sh['speed']},fps={FPS},crop='min(iw,ih*9/16)':'min(ih,iw*16/9)':'min(max({sh['cx']}*iw-ow/2,0),iw-ow)':'(ih-oh)/2',scale={W}:{H}:flags=lanczos,setsar=1,unsharp=5:5:0.55,eq={look}"
        s.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(sh["in"]), "-t", str((sh["to"] - sh["at"]) * sh["speed"] + .4), "-i", sh["path"], "-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3)
        s.n = -1; s.f = None

    def at(s, k):
        while s.n < k:
            b = s.p.stdout.read(W * H * 3); s.n += 1
            if len(b) == W * H * 3:
                s.f = np.frombuffer(b, np.uint8).reshape(H, W, 3)
                if s.sh.get("heal_center"):      # paints out a mouse pointer stuck in the middle of a recording
                    q = s.f[930:1030, 510:610].copy(); m = np.zeros((100, 100), np.uint8); m[22:78, 20:66] = 255; s.f = s.f.copy(); s.f[930:1030, 510:610] = cv2.inpaint(q, m, 5, cv2.INPAINT_TELEA)
            elif s.f is None: die(f"no picture from {s.sh['path']} at {s.sh['in']}s")
        return s.f


def shots(plan, tm):
    lib, out = library(), []
    for i, (b, t) in enumerate(zip(plan["beats"], tm["beats"])):
        c = lib.get(b["clip"]) or die(f"clip not in the library: {b['clip']} (run scan)"); d = t["to"] - t["at"]; card = i == len(plan["beats"]) - 1
        sp = b.get("speed") or (.5 if card else clamp((b["out"] - b["in"]) / d, .85, 1.7) if b.get("out") else 1.)
        if b["in"] + d * sp > c["dur"] - .05: b = dict(b, **{"in": max(0, c["dur"] - .1 - d * sp)})
        s = dict(b, i=i, at=t["at"], to=t["to"], path=c["path"], speed=sp, cx=b.get("cx", .5) if b.get("cx") is not None else .5, move="dim" if card else b.get("move") or MOVES[i % len(MOVES)], card=card)
        h = b.get("hit"); s["hit_at"] = s["at"] + (h - b["in"]) / sp if h is not None and b["in"] <= h < b["in"] + d * sp else None
        out.append(s)
    return out


def boxes(plan, tm):
    B, res = tm["beats"], []
    for n, c in enumerate(plan.get("comments", [])):
        i = c["beat"]; last = i == len(B) - 2; a = B[i]["at"] + c.get("delay", .12 if i == 0 else 0 if last else .3); j = c.get("to_beat", i)
        res.append([c, a, min(max(B[j]["to"] - .1, a + 1.25), tm["card"]), n])
    for x, y in zip(res, res[1:]): x[2] = min(x[2], y[1] - .03)
    img = lambda c: comment(c["name"], c["ago"], c["text"], c["avatar"]); out = []
    for c, a, b, n in res:
        if b - a < .55: print(f"  note: no room for the comment \"{c['text']}\", left out"); continue
        x, y, r = SPOT[n % 5]; out.append(Box(img(c), a, b, x, y, 1., r, n + 1))
    pile = [Box(img(c), tm["pile"] + PILE_T[k], 999, *PILE[k][:3], PILE[k][3], k, True) for k, c in enumerate(plan.get("pile", [])[:8])]
    return out, pile


def sound(cfg, S, tm, bx, pile, work):
    """Adam on top; soft pops for the boxes, whooshes on the big cuts, low thumps on hits. All made here."""
    SR = 48000; N = int(tm["end"] * SR); rng = np.random.default_rng(3); fx = np.zeros(N, np.float32); x = np.zeros(N, np.float32); db = lambda d: 10 ** (d / 20)
    w = wave.open(str(work / "voice.wav")); v = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768; w.close(); x[:min(len(v), N)] = v[:N]

    def put(s, t, g):
        i = max(0, int(t * SR)); s = s[:max(0, N - i)]; fx[i:i + len(s)] += (s * g).astype(np.float32)

    def pop(k):
        t = np.arange(int(.09 * SR)) / SR; return np.sin(2 * np.pi * np.cumsum((430 + 520 * np.exp(-t * 60)) * k) / SR) * np.exp(-t * 48) * np.minimum(t / .002, 1)

    def whoosh(d=.34):
        n = int(d * SR); r = rng.standard_normal(n); t = np.linspace(0, 1, n); y = np.zeros(n); a = b = 0.; fc = 500 + 3800 * np.sin(np.pi * t ** .8)
        for i in range(n): k = 1 - np.exp(-2 * np.pi * fc[i] / SR); a += k * (r[i] - a); b += k * .35 * (a - b); y[i] = a - b
        return y / np.abs(y).max() * np.sin(np.pi * t ** .75) ** 2

    def thump(): t = np.arange(int(.38 * SR)) / SR; return np.sin(2 * np.pi * np.cumsum(48 + 75 * np.exp(-t * 26)) / SR) * np.exp(-t * 10) * np.minimum(t / .003, 1)
    if cfg["sounds"]:
        for i, b in enumerate(bx): put(pop(1 + .05 * i), b.a + .02, db(-19))
        for i, b in enumerate(pile): put(pop(.9 + .09 * i), b.a + .02, db(-19))
        for s in S:
            if s["move"] in ("whip", "flip") or s["card"]: put(whoosh(), s["at"] - .12, db(-23))
            if s["hit_at"] and POWER.get(s.get("tag"), 12) >= 18: put(thump(), s["hit_at"], db(-12 if s.get("tag") == "boom" else -14))
        put(thump(), tm["card"] + .04, db(-17))
    m = np.tanh((x + fx) * 1.02) * .97; p = work / "mix_raw.wav"; w = wave.open(str(p), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(m, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(p), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1]); out = work / "mix.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-af", f"volume={clamp(-14 - I, -12, 12)}dB,alimiter=limit=0.89:level=false", str(out)], check=True); return out


def render(cfg, plan, work, out, post):
    tm = load(work / "timing.json") or die("make the voice first: shorts.py voice PLAN")
    if tm["text"] != script(plan): die("the lines changed after the voice was made; run voice again")
    if plan.get("look"): cfg = dict(cfg, look=plan["look"])
    S = shots(plan, tm); bx, pile = boxes(plan, tm); caps = [Cap(c) for c in tm["caps"]]; Tc, Tp, Tf, END = tm["card"], tm["pile"], tm["fade"], tm["end"]
    # Reference cuts are normalized to the spoken portion. Limit nudges so
    # captions and gameplay remain close to their spoken lines.
    if plan.get("reference_cuts"):
        targets = [float(t) * Tc for t in plan["reference_cuts"] if 0 < float(t) < 1]
        for i in range(1, len(S)-1):
            t = S[i]["at"]; near = min(targets, key=lambda x: abs(x-t), default=t)
            if abs(near-t) <= .18 and S[i-1]["at"]+.25 < near < S[i]["to"]-.25:
                S[i-1]["to"] = near; S[i]["at"] = near
    # Optional timing nudges to nearby onsets from user-provided audio.
    if plan.get("beat_sync"):
        onset = load(plan["beat_sync"], {}).get("onsets", [])
        for i in range(1, len(S)-1):
            t = S[i]["at"]
            near = min(onset, key=lambda x: abs(x-t), default=t)
            if abs(near-t) <= .10 and S[i-1]["at"]+.25 < near < S[i]["to"]-.25:
                S[i-1]["to"] = near; S[i]["at"] = near
    bu = [Burst(s["at"], s["to"], hash_seed(plan["id"])) for s in S if s.get("burst")]; card = premul(Image.open(asset(cfg["card"]))); VG = vignette(); clips = {}
    if card.shape[:2] != (H, W): die("the card picture must be 1080x1920 and see-through; make one with shorts.py card")
    hits = [(s["hit_at"], s.get("power") or POWER.get(s.get("tag"), 12)) for s in S if s["hit_at"]] + [(Tc + .04, 10)] + [(b.a, 7) for b in pile]; flash = [s["hit_at"] for s in S if s["hit_at"] and s.get("tag") == "boom"]

    def shake(t):
        x = y = z = 0.
        for a, p in hits:
            if 0 <= (u := t - a) < .34: e = p * math.exp(-u * 11); x += e * math.sin(u * 95 + a); y += e * math.cos(u * 81 + a * 2); z += e * .0022
        return x, y, z
    tmp = work / "picture.mp4"; enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
    from icons import cached
    icon_images = {}
    for shot in S:
        if shot.get("icon"):
            path = cached(shot["icon"])
            if not path: die("Icon not cached: run shorts.py icons fetch " + shot["icon"])
            icon_images[shot["i"]] = premul(Image.open(path).convert("RGBA"))
    total = round(END * FPS); p = 0
    for n in range(total):
        t = n / FPS; f = np.zeros((H, W, 3), np.float32); s = next((s for s in S if s["at"] <= t < s["to"]), None); sx, sy, sz = shake(t)
        if s:
            for i in [i for i in clips if i < s["i"]]: clips.pop(i).p.kill()
            c = clips.get(s["i"]) or clips.setdefault(s["i"], Clip(s, cfg["look"])); u = t - s["at"]; img = c.at(round(u * FPS)); p = u / (s["to"] - s["at"])
            z = s.get("zoom", 1.) * (1.015 + .055 * p); rot = .5 * math.sin(t * 1.3); dx, dy = s.get("dx", 0) * W, s.get("dy", 0) * H; yaw = 0; bd = cv2.BORDER_REPLICATE
            if s["move"] == "whip":        # slams in from a big zoom with a twist
                e = outx(u / .24); z *= 1 + .85 * (1 - e); rot += -9 * (1 - e)
                if u < .15: k = int(70 * (1 - e)) | 1; img = cv2.blur(img, (k, k))
            elif s["move"] == "flip":      # one black frame, then the shot swings open like a door
                if u < 1/30: img = None
                else: e = outx((u - 1/30) / .36); yaw = 76 * (1 - e); dx += 330 * (1 - e); z *= 1 + .12 * (1 - e) * e * 4; bd = cv2.BORDER_CONSTANT
            if s.get("tag") == "weave" and s["hit_at"] and 0 <= (q := t - s["hit_at"] + .1) < .22: rot += 5 * math.sin(q / .22 * math.pi)      # leans with the dodge
            if img is not None: f = plane(img, z + sz, rot + sx * .06, dx + sx, dy + sy, yaw, 0, bd).astype(np.float32)
            if s["card"]: f *= .34 - .16 * clamp((t - Tp) / .6)
        f *= VG
        if s and s["i"] in icon_images:
            u = t - s["at"]; alpha = clamp(u / .12) * clamp((s["to"] - t) / .12)
            z = int(100 + 10 * math.sin(u * 9))
            icon = cv2.resize(icon_images[s["i"]], (z, z), interpolation=cv2.INTER_AREA)
            over(f, icon, 850, 950, alpha)
        for b in bu: f = b.add(f, t)
        if Tc <= t < Tp + 1.59:
            u = t - Tc; e = outx(u / .34); g = plane(card, (1 + .03 * p) * (1 + sz), -1.0 * math.sin(u * 1.9) * e, -260 * (1 - e) + sx, 5 * math.sin(u * 1.4) + sy, -72 * (1 - e) + 3.5 * math.sin(u * 2.2) * e, 0, cv2.BORDER_CONSTANT); over(f, g, 0, 0, clamp(u / .05 + .3))
        for b in bx + pile: b.draw(f, t)
        if any(0 <= t - h < .08 for h in flash): f = f * .72 + 255 * .28
        if t >= Tf: f *= clamp(1 - (t - Tf) / .27)
        for c in caps: c.draw(f, t)
        enc.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
        if n % 120 == 0: print(f"  {n * 100 // total}%", flush=True)
    enc.stdin.close(); enc.wait(); [c.p.kill() for c in clips.values()]
    if enc.returncode: die("the video encoder failed")
    mix = sound(cfg, S, tm, bx, pile, work)
    if plan.get("music"):
        mixed = work / "music_mix.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mix), "-i", plan["music"],
                        "-filter_complex", f"[1:a]volume={float(plan.get('music_db', -24))}dB,apad[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=false[a]",
                        "-map", "[a]", "-ar", "48000", str(mixed)], check=True)
        mix = mixed
    tail = ["-pix_fmt", "yuv420p", "-tag:v", "avc1", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", "-t", str(END)]
    out.parent.mkdir(parents=True, exist_ok=True); post.parent.mkdir(parents=True, exist_ok=True); src = ["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-i", str(mix), "-map", "0:v", "-map", "1:a"]
    subprocess.run(src + ["-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "19"] + tail + [str(out)], check=True)
    # upload copy: the Chrome extension takes at most 10 MB per upload, so aim at 9.2 MB
    rate = str(int(min(9.2e6 * 8 / END - 200e3, 14e6))); log = ["-passlogfile", str(work / "pass")]; v2 = ["-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-b:v", rate]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-an"] + v2 + ["-pass", "1"] + log + ["-t", str(END), "-f", "null", "-"], check=True)
    subprocess.run(src + v2 + ["-pass", "2"] + log + tail + [str(post)], check=True)
    sh = out.with_name(out.stem + "_sheet.jpg"); subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-vf", f"fps=4,scale=200:-2,tile=12x{-(-int(END * 4 + 1) // 12)}", "-frames:v", "1", str(sh)], check=True)
    tmp.unlink(missing_ok=True); print(f"done: {out} ({out.stat().st_size / 1e6:.1f} MB)\nupload copy: {post} ({post.stat().st_size / 1e6:.1f} MB)\nlook at: {sh}")
    return S


def hash_seed(s): return sum(ord(c) * (i + 1) for i, c in enumerate(s))
