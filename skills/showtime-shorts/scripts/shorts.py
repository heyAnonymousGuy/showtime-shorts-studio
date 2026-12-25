"""Showtime Shorts. One command for everything:

  doctor                               check that this PC has what it needs
  folder "C:/path/to/clips"            choose the gameplay folder
  set KEY VALUE                        change a setting, e.g.  set delivery chat
  scan                                 find new clips and make picture sheets of them
  look CLIP FROM TO                    close-up sheet of part of a clip
  label CLIP IN OUT TAG "NOTE" [--cx .5] [--hit T]     say what happens where
  draft [N]                            write N plans (default: what is missing for today)
  check PLAN                           find mistakes before spending voice credits
  text PLAN                            print the words the voice must say
  voice PLAN [--audio F --words F]     make or load the voice, work out the timing
  render PLAN                          make the video
  queue                                what is waiting to be posted or sent, with captions and times
  posted ID PLATFORM [URL]             mark as posted
  sent ID                              mark as sent in chat
  card PICTURE "GAME" "CREATOR"        make the end card for another game
"""
import argparse, random, re, shutil, sys
from datetime import date
from core import *

TAGS = ["scare", "chase", "weave", "bodyguard", "fight", "weapon", "boom", "throw", "door", "hide", "run", "emote", "place"]


def cmd_doctor(a, cfg):
    bad = [f"{x} is not installed" for x in ("ffmpeg", "ffprobe") if not shutil.which(x)]
    for m, pip in (("cv2", "opencv-python"), ("numpy", "numpy"), ("PIL", "pillow")):
        try: __import__(m)
        except ImportError: bad.append(f"Python package missing: pip install {pip}")
    c = cfg["clips_folder"]
    if not c or not Path(c).is_dir(): bad.append("no clips folder chosen")
    print("\n".join("MISSING " + b for b in bad) or "all good"); print("home folder:", HOME)


def cmd_folder(a, cfg):
    p = Path(a.path).expanduser().resolve()
    if not p.is_dir(): die(f"not a folder: {p}")
    set_config("clips_folder", str(p)); print("clips folder:", p)


def cmd_set(a, cfg):
    try: v = json.loads(a.value)
    except ValueError: v = a.value
    if a.key == "delivery" and v not in ("chrome", "chat"): die("delivery is chrome or chat")
    set_config(a.key, v); print(a.key, "=", v)


def cmd_scan(a, cfg):
    import scan; scan.scan(cfg)


def cmd_look(a, cfg):
    import scan; scan.look(a.clip, a.start, a.end)


def cmd_label(a, cfg):
    lib = library(); c = lib.get(a.clip) or die(f"no clip called {a.clip}")
    if a.tag not in TAGS: die("tag must be one of: " + " ".join(TAGS))
    if not 0 <= a.start < a.end <= c["dur"] + .05: die(f"times must be inside the clip (0 to {c['dur']:.2f})")
    m = {"in": a.start, "out": a.end, "tag": a.tag, "note": a.note, "cx": a.cx}
    if a.hit is not None: m["hit"] = a.hit
    c["moments"] = [x for x in c["moments"] if (x["in"], x["tag"]) != (a.start, a.tag)] + [m]; save(HOME / "library.json", lib); print("saved", a.clip, m)


def real_comments():
    """HOME/comments.txt, one per line:  name | what they wrote"""
    p = HOME / "comments.txt"
    if not p.exists(): return []
    rows = [l.split("|", 1) for l in p.read_text(encoding="utf-8").splitlines() if "|" in l and not l.startswith("#")]
    return [(n.strip().lstrip("@"), t.strip()) for n, t in rows if n.strip() and t.strip()]


def cmd_draft(a, cfg):
    led, lib = ledger(), library(); (HOME / "plans").mkdir(parents=True, exist_ok=True); plans = [load(p) for p in (HOME / "plans").glob("*.json")]; day = date.today().isoformat()
    n = a.n if a.n is not None else max(0, cfg["videos_per_day"] - len([p for p in plans if p["id"].startswith(day)]))
    if not n: print("today's plans are already written"); return
    pool, used = {}, {}
    for name, c in lib.items():
        for m in c["moments"]: pool.setdefault(m["tag"], []).append((name, m))
    if not pool: die("no labelled moments yet: scan, look at the sheets, then label")
    for p in plans:
        for b in p["beats"]: used[(b["clip"], b["in"])] = used.get((b["clip"], b["in"]), 0) + 1
    bank = load(SKILL / "assets/scripts.json") + load(HOME / "scripts.json", []); done = {p.get("script") for p in plans}; C = load(SKILL / "assets/comments.json"); T = C["after" if cfg["released"] else "before"]
    seen = {c["text"] for p in plans[-6:] for c in p.get("comments", []) + p.get("pile", [])}; av = sorted((HOME / "avatars").glob("*.png")) or sorted((SKILL / "assets/avatars").glob("*.png")); made, missing = 0, set()
    for s in bank:
        if made == n: break
        if s["id"] in done: continue
        k = 1
        while (HOME / "plans" / f"{day}-{k}.json").exists(): k += 1
        rnd = random.Random(f"{day}-{k}"); here, beats, ok = set(), [], True

        def pick(tags):
            for t in tags:
                free = [(used.get((c, m["in"]), 0), rnd.random(), c, m) for c, m in pool.get(t, []) if (c, m["in"]) not in here]
                if free: _, _, c, m = min(free, key=lambda x: x[:2]); here.add((c, m["in"])); return c, m
        for l in s["lines"] + [dict(say="The name?", tag=["place", "run", "scare"]), dict(say=cfg["game"] + ".", tag=["place", "run", "scare", "chase"], card=True)]:
            got = pick(l["tag"]) or (pick(["run", "chase", "scare", "weave", "place"]) if l.get("card") or l["say"] == "The name?" else None)
            if not got and l.get("card"): got = (beats[-1]["clip"], dict(beats[-1], tag=beats[-1]["tag"]))
            if not got: missing.add("/".join(l["tag"])); ok = False; break
            c, m = got; b = dict(say=l["say"], clip=c, tag=m["tag"], cx=m.get("cx", .5)); b["in"] = m["in"]
            if not l.get("card"): b["out"] = m.get("out")
            if m.get("hit") is not None: b["hit"] = m["hit"]
            for x in ("burst", "move", "card"):
                if l.get(x): b[x] = l[x]
            beats.append(b)
        if not ok: continue
        # comment boxes: over the hook, on two action shots, on the glowing shot, and "what's it called" before the name
        L = len(beats); spots = [0, 2, 4] + [i for i, b in enumerate(beats) if b.get("burst") and i > 4] + [L - 2]; spots = sorted({i for i in spots if i < L - 1 and beats[i]["tag"] != "boom"}); names = rnd.sample(C["names"], len(C["names"])); pics = [str(p) for p in rnd.sample(av, len(av))]; real = real_comments(); rnd.shuffle(real)

        def say(kind):
            o = [t for t in T.get(kind) or T["any"] if t not in seen] or T.get(kind) or T["any"]; t = rnd.choice(o); seen.add(t); return t
        com = []
        for j, i in enumerate(spots):
            c = dict(beat=i, text=say("name" if i == L - 2 else "any" if i == 0 else beats[i]["tag"]), name=names[j], ago=C["ago"][min(j, 4)], avatar=pics[j % len(pics)])
            if i < L - 3 and not beats[i].get("burst"): c["to_beat"] = i + 1       # stays on across the cut, like the ad
            com.append(c)
        pile = [dict(text=say("pile"), name=names[(len(com) + j) % len(names)], ago=x, avatar=pics[(len(com) + j) % len(pics)]) for j, x in enumerate(C["pile_ago"])]
        for c, (nm, tx) in zip([com[0]] + pile, real): c.update(name=nm, text=tx)       # his real comments go first
        plan = dict(id=f"{day}-{k}", script=s["id"], title=s["title"], caption=s["caption"].replace("{soon}", f"Play {cfg['game']} on Roblox." if cfg["released"] else "Coming soon."), beats=beats, comments=com, pile=pile)
        for b in beats: used[(b["clip"], b["in"])] = used.get((b["clip"], b["in"]), 0) + 1
        save(HOME / "plans" / f"{plan['id']}.json", plan); done.add(s["id"]); made += 1; print("plan", plan["id"], "-", s["title"])
    if made < n: print(f"only {made} of {n} written." + (f" Clips missing for: {', '.join(sorted(missing))}." if missing else " Every script in the bank is used.") + f" Write new scripts into {HOME / 'scripts.json'} (same shape as assets/scripts.json).")


def problems(plan, cfg):
    from PIL import ImageFont
    lib, led = library(), ledger(); err, note = [], []; F = ImageFont.truetype(str(caption_font()), 66); none = bytes(F.getmask("\uFFFE")); B = plan["beats"]; n = len(words(script(plan)))
    if len(B) < 3 or not B[-1].get("card"): err.append("the last line must be the game name with \"card\": true")
    if not 18 <= n <= 46: note.append(f"{n} words; the ad has 33 (about 12 s)")
    for i, b in enumerate(B):
        c = lib.get(b["clip"])
        if not c: err.append(f"line {i}: clip not in the library: {b['clip']}"); continue
        if not 0 <= b["in"] < c["dur"]: err.append(f"line {i}: starts outside {b['clip']}")
        for x in chunks(b["say"]):
            if len(x.split()) > 3: note.append(f"line {i}: caption \"{x}\" has more than 3 words")
        miss = {ch for ch in b["say"].replace("\u2019", "'").replace("|", "") if ch != " " and bytes(F.getmask(ch)) == none}
        if miss: err.append(f"line {i}: the caption font has no {' '.join(miss)}")
    for v in led["videos"]:
        if v["id"] == plan["id"]: continue
        if v["text"] == script(plan): err.append(f"same words as {v['id']}")
        if v["title"] == plan["title"]: err.append(f"same title as {v['id']}")
    if len(plan["title"]) > 100: err.append("title is over 100 characters")
    if cfg["released"]:
        for c in plan.get("comments", []) + plan.get("pile", []):
            if re.search(r"release|when is it out|come out|coming soon", c["text"], re.I): err.append(f"the game is out, so this comment is wrong: {c['text']}")
    if not cfg["released"] and re.search(r"play it now|play now|out now", plan["caption"], re.I): err.append("the caption says it is out, but released is false")
    return err, note


def cmd_check(a, cfg):
    err, note = problems(load(plan_path(a.plan)), cfg)
    print("\n".join(["FIX  " + e for e in err] + ["note " + x for x in note]) or "plan is fine")
    if err: sys.exit(1)


def cmd_text(a, cfg): print(script(load(plan_path(a.plan))))


def cmd_voice(a, cfg):
    import voice; plan = load(plan_path(a.plan)); err, _ = problems(plan, cfg)
    if err: die("fix the plan first: " + "; ".join(err))
    voice.make(cfg, plan, HOME / "work" / plan["id"], a.audio, a.words)


def cmd_render(a, cfg):
    import render; plan = load(plan_path(a.plan)); err, _ = problems(plan, cfg)
    if err: die("fix the plan first: " + "; ".join(err))
    out, post = HOME / "videos" / f"{plan['id']}.mp4", HOME / "videos" / "upload" / f"{plan['id']}.mp4"
    S = render.render(cfg, plan, HOME / "work" / plan["id"], out, post); led = ledger(); old = next((v for v in led["videos"] if v["id"] == plan["id"]), {})
    if any(p["status"] == "posted" for p in old.get("posts", {}).values()): print("note: this one was already posted; the queue is left as it was"); return
    led["videos"] = [v for v in led["videos"] if v["id"] != plan["id"]]
    v = dict(id=plan["id"], title=plan["title"], caption=plan["caption"], text=script(plan), file=str(out), upload=str(post), clips=[[s["clip"], s["in"]] for s in S], sent=False, posts={}); led["videos"].append(v)
    for p in cfg["platforms"]: v["posts"][p] = old.get("posts", {}).get(p) or dict(slot=next_slot(led, cfg, p), status="waiting", url="")
    save(HOME / "ledger.json", led)


def cmd_queue(a, cfg):
    led = ledger(); chat = cfg["delivery"] == "chat"; wait = [v for v in led["videos"] if (not v["sent"] if chat else any(p["status"] == "waiting" for p in v["posts"].values()))]
    print(f"delivery: {'send the videos in chat, post nothing' if chat else 'upload with the Chrome extension'}")
    if not chat and not cfg["auto_post"]: print("NOT ALLOWED TO POST YET: ask him which account and get his yes first (references/posting-chrome.md), then set auto_post true")
    if not wait: print("nothing waiting")
    for v in wait:
        print(f"\n== {v['id']}  {v['title']}"); print("file:", v["file"] if chat else v["upload"])
        for p, x in v["posts"].items():
            if chat or x["status"] == "waiting":
                if not chat and not cfg["accounts"][p]: print(f"[{p}] no account name saved: ask him"); continue
                if not chat and datetime.strptime(x["slot"], "%Y-%m-%d %H:%M") < datetime.now() + timedelta(minutes=25): x["slot"] = next_slot(led, cfg, p)       # missed slots move on, never pile up
                print(f"[{p}]" + ("" if chat else f" account {cfg['accounts'][p]}  schedule {x['slot']}")); print((f"title: {v['title']}\ntext: " if p == "youtube" else "text: ") + f"{v['caption']} {cfg['hashtags'][p]}")
    save(HOME / "ledger.json", led)


def cmd_posted(a, cfg):
    led = ledger(); v = video(led, a.id)
    if a.platform not in v["posts"]: die(f"{a.id} was not meant for {a.platform}")
    v["posts"][a.platform].update(status="posted", url=a.url or ""); save(HOME / "ledger.json", led); print("marked", a.id, a.platform)


def cmd_sent(a, cfg):
    led = ledger(); video(led, a.id)["sent"] = True; save(HOME / "ledger.json", led); print("marked", a.id, "sent")


def cmd_card(a, cfg):
    from graphics import make_card
    (HOME / "assets").mkdir(parents=True, exist_ok=True); out = HOME / "assets/card.png"; make_card(a.picture, a.title, a.by, out); set_config("card", str(out)); set_config("game", a.title); print("card:", out)


def cmd_icons(a, cfg):
    import icons
    if a.action == "search": print(json.dumps(icons.search(a.value), indent=2, ensure_ascii=False))
    elif a.action == "fetch": print("Cached:", icons.fetch(a.value))
    else:
        p = plan_path(a.value); plan = load(p)
        print("Icons added:", icons.annotate(plan)); save(p, plan)


def cmd_reference(a, cfg):
    import reference
    if a.action == "analyze": reference.analyze(a.value, a.output)
    else:
        if not a.output: die("reference apply PROFILE --output PLAN")
        p = plan_path(a.output); plan = load(p)
        reference.apply(a.value, plan); save(p, plan); print("Updated:", p)


def main():
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")
    P = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); S = P.add_subparsers(dest="cmd", required=True); add = lambda n: S.add_parser(n)
    add("doctor"); add("scan"); add("queue"); add("folder").add_argument("path"); p = add("set"); p.add_argument("key"); p.add_argument("value")
    p = add("look"); p.add_argument("clip"); p.add_argument("start", type=float); p.add_argument("end", type=float)
    p = add("label"); p.add_argument("clip"); p.add_argument("start", type=float); p.add_argument("end", type=float); p.add_argument("tag"); p.add_argument("note"); p.add_argument("--cx", type=float, default=.5); p.add_argument("--hit", type=float)
    add("draft").add_argument("n", type=int, nargs="?")
    for n in ("check", "text", "render"): add(n).add_argument("plan")
    p = add("voice"); p.add_argument("plan"); p.add_argument("--audio"); p.add_argument("--words")
    p = add("posted"); p.add_argument("id"); p.add_argument("platform", choices=["tiktok", "youtube"]); p.add_argument("url", nargs="?")
    add("sent").add_argument("id"); p = add("card"); p.add_argument("picture"); p.add_argument("title"); p.add_argument("by")
    p = add("icons"); p.add_argument("action", choices=["search", "fetch", "auto"]); p.add_argument("value")
    p = add("reference"); p.add_argument("action", choices=["analyze", "apply"]); p.add_argument("value"); p.add_argument("--output")
    a = P.parse_args(); globals()["cmd_" + a.cmd](a, config())


if __name__ == "__main__": main()
