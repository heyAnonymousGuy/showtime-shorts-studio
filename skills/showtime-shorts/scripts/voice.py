"""ElevenLabs voice: make it (or take a finished file), speed it up, and work out when every word is said."""
import base64, difflib, json, os, re, shutil, subprocess, urllib.error, urllib.request
from core import *

norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())


def from_api(cfg, text, out):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key: die("no voice yet. Either make it with the ElevenLabs connector and pass --audio and --words, or set ELEVENLABS_API_KEY on this PC yourself")
    v = cfg["voice"]
    req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{v['voice_id']}/with-timestamps?output_format=mp3_44100_128", method="POST",
                                 data=json.dumps({"text": text, "model_id": v["model"]}).encode(), headers={"xi-api-key": key, "Content-Type": "application/json"})
    try: r = json.loads(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e: die(f"ElevenLabs said no ({e.code}): {e.read()[:300].decode('utf-8', 'replace')}")
    out.write_bytes(base64.b64decode(r["audio_base64"])); a = r["alignment"]; ws, cur = [], None
    for ch, s, e in zip(a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"]):
        if ch.isspace(): cur = None
        elif cur is None: cur = dict(text=ch, start=s, end=e); ws.append(cur)
        else: cur["text"] += ch; cur["end"] = e
    return ws


def read_words(p):
    j = json.loads(Path(p).read_text(encoding="utf-8")); j = j.get("words", j) if isinstance(j, dict) else j
    return [dict(text=w.get("text", w.get("word", "")), start=float(w["start"]), end=float(w["end"])) for w in j if w.get("type", "word") == "word" and norm(w.get("text", w.get("word", "")))]


def align(want, got):
    """give every word of the script a time, even if the transcript spelled some differently"""
    a, b = [norm(w) for w in want], [norm(w["text"]) for w in got]; t = [None] * len(a)
    if len(a) == len(b): return [(w["start"], w["end"]) for w in got]
    for i, j, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(n): t[i + k] = (got[j + k]["start"], got[j + k]["end"])
    if sum(x is not None for x in t) < len(t) * .6: die("the voice does not match the script; check that the right audio was used")
    i = 0
    while i < len(t):
        if t[i] is None:
            j = i
            while j < len(t) and t[j] is None: j += 1
            lo = t[i-1][1] if i else 0.; hi = t[j][0] if j < len(t) else got[-1]["end"]; s = max(hi - lo, .05) / (j - i)
            for k in range(i, j): t[k] = (lo + s * (k - i), lo + s * (k - i + 1))
            i = j
        i += 1
    return t


def make(cfg, plan, work, audio=None, wfile=None):
    work.mkdir(parents=True, exist_ok=True); raw = work / "voice_raw.mp3"; text = script(plan)
    if audio:
        if not wfile: die("--audio also needs --words (word times in seconds)")
        shutil.copyfile(audio, raw); got = read_words(wfile)
    elif raw.exists() and load(work / "words_raw.json", {}).get("text") == text: got = load(work / "words_raw.json")["words"]   # already paid for: reuse it
    else: got = from_api(cfg, text, raw)
    if not got: die("no word times found")
    save(work / "words_raw.json", dict(text=text, words=got))
    sp = cfg["voice"]["speed"]; t = align(words(text), got); cut = max(0, t[0][0] - .03)
    rb = "rubberband" in subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    af = f"atrim=start={cut},asetpts=PTS-STARTPTS," + (f"rubberband=tempo={sp}" if rb else f"atempo={sp}") + ",loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", af, "-ac", "1", str(work / "voice.wav")], capture_output=True, text=True)
    if r.returncode: die("could not process the voice: " + r.stderr[-300:])
    t = [((a - cut) / sp, (b - cut) / sp) for a, b in t]
    # when each shot and each caption starts
    beats, caps, i = [], [], 0
    for b in plan["beats"]:
        n = len(words(b["say"])); beats.append(dict(at=0. if not beats else round(t[i][0], 3))); k = i
        for c in chunks(b["say"]):
            caps.append(dict(text=c, start=0. if not caps else round(t[k][0], 3), style=b.get("caption_style", "classic"), y=plan.get("caption_y", .38)))
            k += len(c.split())
        i += n
    card, said = beats[-1]["at"], t[-1][1]; pile = max(card + 1.46, said + .35); end = round(pile + 2.14, 3)   # the ad's ending: comments pile up, fade, name alone on black
    for x, y in zip(beats, beats[1:] + [dict(at=pile + 1.59)]): x["to"] = round(y["at"], 3)
    for x, y in zip(caps, caps[1:] + [dict(start=end)]): x["end"] = round(y["start"], 3)
    save(work / "timing.json", dict(text=text, beats=beats, caps=caps, card=card, pile=round(pile, 3), fade=round(pile + 1.31, 3), end=end, said=round(said, 3)))
    print(f"voice ready: {said:.1f}s spoken, video will be {end:.1f}s")
    for b, x in zip(plan["beats"], beats):
        if x["to"] - x["at"] < .35: print(f"  note: \"{b['say']}\" is only {x['to'] - x['at']:.2f}s on screen; join it to the next line")
