"""Search and cache Iconify icons, with source and license metadata."""
import io, json, re, urllib.parse, urllib.request
from pathlib import Path
from core import HOME, load, save, die

BASE = "https://api.iconify.design"
ID = re.compile(r"^[a-z0-9-]+:[a-z0-9-]+$")

def request(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "ShowtimeShorts/1.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = r.read(2_000_001)
    if len(data) > 2_000_000: raise ValueError("Iconify response too large")
    return data

def search(query):
    return json.loads(request("/search?" + urllib.parse.urlencode({"query": query, "limit": 32})))

def fetch(icon):
    if not ID.fullmatch(icon): raise ValueError("Use an icon ID such as lucide:mic")
    import resvg_py
    prefix, name = icon.split(":")
    folder = HOME / "icon-cache"; folder.mkdir(parents=True, exist_ok=True)
    png = folder / (prefix + "--" + name + ".png")
    meta = png.with_suffix(".json")
    if png.exists() and meta.exists(): return png
    svg = request("/" + prefix + "/" + name + ".svg?color=%23ffffff&width=192&height=192").decode("utf-8")
    png.write_bytes(resvg_py.svg_to_bytes(svg_string=svg))
    # Collection metadata includes the upstream license and author.
    try:
        collection = json.loads(request("/collection?" + urllib.parse.urlencode({"prefix": prefix})))
        info = collection.get("info", {})
    except Exception:
        info = {}
    save(meta, {"icon": icon, "source": BASE + "/" + prefix + "/" + name + ".svg",
                "collection": info, "license_note": "Check the upstream collection license before publishing."})
    return png

KEYWORDS = {
    "microphone": ("mic", "microphone", "voice", "talk"),
    "key": ("key", "keys", "unlock"),
    "zap": ("power", "electric", "breaker", "electricity"),
    "door-open": ("door", "exit", "escape"),
    "eye": ("see", "eyes", "watch"),
    "volume-2": ("sound", "loud", "footsteps"),
    "ghost": ("ghost", "haunted", "scary"),
}

def annotate(plan):
    """Add matching icons to beats. Network failures leave those beats unchanged."""
    count = 0
    for beat in plan["beats"]:
        if beat.get("icon"): continue
        tokens = set(re.findall(r"[a-z]+", beat["say"].lower()))
        match = next((name for name, keys in KEYWORDS.items() if tokens.intersection(keys)), None)
        if match:
            icon = "lucide:" + match
            try:
                fetch(icon); beat["icon"] = icon; count += 1
            except Exception as e: print("Icon unavailable:", icon, e)
    return count

def cached(icon):
    if not ID.fullmatch(icon): return None
    p = HOME / "icon-cache" / (icon.replace(":", "--") + ".png")
    return p if p.exists() else None
