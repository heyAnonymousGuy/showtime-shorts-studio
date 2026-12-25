"""Shared bits: folders, settings, the list of clips, the list of finished videos."""
import json, os, re, subprocess, sys
from datetime import datetime, timedelta
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("SHORTS_HOME") or Path.home() / "ShowtimeShorts")   # his settings, plans and videos live here, never in the skill
W, H, FPS = 1080, 1920, 60
EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def die(msg):
    sys.exit("STOP: " + msg)


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def save(p, data):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(p.suffix + ".tmp"); t.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"); t.replace(p)


def merge(a, b):
    out = dict(a)
    for k, v in b.items():
        out[k] = merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return out


def config():
    return merge(load(SKILL / "config.default.json"), load(HOME / "config.json", {}))


def set_config(path, value):
    c = load(HOME / "config.json", {}); d = c; keys = path.split(".")
    ref = load(SKILL / "config.default.json")
    for k in keys:
        if not isinstance(ref, dict) or k not in ref: die(f"no setting called {path}")
        ref = ref[k]
    for k in keys[:-1]: d = d.setdefault(k, {})
    d[keys[-1]] = value; save(HOME / "config.json", c)


def asset(rel):
    """his own file if he put one in the home folder, else the one that ships with the skill"""
    p = Path(rel)
    if p.is_absolute(): return p
    return HOME / p if (HOME / p).exists() else SKILL / p


def library(): return load(HOME / "library.json", {})
def ledger(): return load(HOME / "ledger.json", {"videos": []})


def video(led, vid):
    v = next((v for v in led["videos"] if v["id"] == vid), None)
    return v or die(f"no finished video called {vid}")


def plan_path(p):
    p = Path(p)
    for q in (p, HOME / "plans" / p, HOME / "plans" / f"{p}.json"):
        if q.is_file(): return q
    die(f"no plan called {p}")


def words(say): return [w for w in say.replace("|", " ").split() if w]
def script(plan): return " ".join(" ".join(words(b["say"])) for b in plan["beats"])


def chunks(say):
    """caption pieces: 1 to 3 words. A | in the line forces a break."""
    if "|" in say: return [" ".join(p.split()) for p in say.split("|") if p.strip()]
    out, cur = [], []
    for w in say.split():
        if cur and (len(cur) == 3 or len(" ".join(cur + [w])) > 17): out.append(" ".join(cur)); cur = []
        cur.append(w)
        if re.search(r"[.,!?]$", w): out.append(" ".join(cur)); cur = []
    if cur: out.append(" ".join(cur))
    return out


def ffprobe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,avg_frame_rate:format=duration", "-of", "json", str(p)], capture_output=True, text=True)
    if r.returncode: return None
    j = json.loads(r.stdout)
    if not j.get("streams"): return None
    s = j["streams"][0]; n, d = (s.get("avg_frame_rate") or "0/1").split("/")
    return dict(w=s["width"], h=s["height"], fps=round(float(n) / max(float(d), 1), 2), dur=float(j["format"].get("duration", 0)))


def next_slot(led, cfg, platform):
    """the next free posting time today or later; TikTok needs at least 15 minutes' notice, so leave 25"""
    taken = {p[platform]["slot"] for v in led["videos"] if platform in (p := v.get("posts", {}))}
    now = datetime.now()
    for day in range(0, 30):
        for t in sorted(cfg["post_times"]):
            h, m = map(int, t.split(":")); s = (now + timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            k = s.strftime("%Y-%m-%d %H:%M")
            if s > now + timedelta(minutes=25) and k not in taken: return k
    die("no free posting time in the next 30 days")


def caption_font():
    """Use a local override or the bundled, unmodified Ninja Naruto font."""
    return Path(os.environ.get("SHOWTIME_CAPTION_FONT") or SKILL / "assets/fonts/njnaruto.ttf")
