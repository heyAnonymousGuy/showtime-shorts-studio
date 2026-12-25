"""Additional commands for Showtime Shorts Studio."""
import argparse, subprocess, sys
from pathlib import Path
from core import *
import tools_extra as x

def main():
    p = argparse.ArgumentParser(description=__doc__); s = p.add_subparsers(dest="cmd", required=True)
    q=s.add_parser("highlights"); q.add_argument("folder"); q.add_argument("--output", default=str(HOME/"highlights.json"))
    q=s.add_parser("beats"); q.add_argument("audio"); q.add_argument("--output", default=str(HOME/"beats.json"))
    q=s.add_parser("sync"); q.add_argument("plan"); q.add_argument("audio"); q.add_argument("profile"); q.add_argument("--music-db", type=float, default=-24)
    q=s.add_parser("hooks"); q.add_argument("plan"); q.add_argument("--output", default=str(HOME/"hooks.json"))
    q=s.add_parser("variations"); q.add_argument("plan"); q.add_argument("--count", type=int, default=3); q.add_argument("--folder", required=True); q.add_argument("--hooks")
    q=s.add_parser("quality"); q.add_argument("video"); q.add_argument("--plan"); q.add_argument("--output", default=str(HOME/"quality.json"))
    q=s.add_parser("export"); q.add_argument("video"); q.add_argument("output"); q.add_argument("--preset", choices=x.PRESETS, default="tiktok")
    q=s.add_parser("batch"); q.add_argument("plans", nargs="+")
    q=s.add_parser("preview"); q.add_argument("plan"); q.add_argument("--time", type=float, default=0); q.add_argument("--output", default=str(HOME/"preview.png"))
    a=p.parse_args()
    if a.cmd=="highlights": x.highlights(a.folder,a.output)
    elif a.cmd=="beats": x.beats(a.audio,a.output)
    elif a.cmd=="sync":
        plan=plan_path(a.plan); data=load(plan); profile=load(a.profile)
        if not profile or "onsets" not in profile: die("Invalid beat profile")
        if Path(profile["audio"]).resolve()!=Path(a.audio).resolve(): die("Beat profile belongs to a different audio file")
        data.update(music=str(Path(a.audio).resolve()), beat_sync=str(Path(a.profile).resolve()), music_db=a.music_db)
        save(plan,data); print("Updated",plan)
    elif a.cmd=="hooks": x.hooks(load(plan_path(a.plan)),a.output)
    elif a.cmd=="variations":
        if not 1 <= a.count <= 20: die("Count must be 1–20")
        x.variations(load(plan_path(a.plan)),a.count,a.folder,a.hooks)
    elif a.cmd=="quality":
        report=x.quality(a.video)
        if a.plan:
            from PIL import ImageFont
            plan=load(plan_path(a.plan)); font=ImageFont.truetype(str(caption_font()),66)
            report["caption_findings"]=[]
            for i,b in enumerate(plan["beats"]):
                for c in chunks(b["say"]):
                    if font.getlength(c)>940 or len(c.split())>3:
                        report["caption_findings"].append(dict(shot=i+1,text=c,issue="long caption"))
            timing=load(HOME/"work"/plan["id"]/"timing.json",{})
            for i,b in enumerate(timing.get("beats",[])):
                if b["to"]-b["at"]<.35:
                    report["caption_findings"].append(dict(shot=i+1,issue="short shot"))
        save(a.output,report); print("Quality report:",a.output)
    elif a.cmd=="export": x.export(a.video,a.output,a.preset)
    elif a.cmd=="preview":
        im,_,_,_=x.preview(load(plan_path(a.plan)),a.time)
        Path(a.output).parent.mkdir(parents=True,exist_ok=True); im.save(a.output); print(a.output)
    elif a.cmd=="batch":
        failures=[]
        for name in a.plans:
            path=plan_path(name)
            r=subprocess.run([sys.executable,str(SKILL/"scripts/shorts.py"),"render",str(path)])
            if r.returncode: failures.append(name)
        if failures: die("Failed renders: " + ", ".join(failures))

if __name__ == "__main__": main()
