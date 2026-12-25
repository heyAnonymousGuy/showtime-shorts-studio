"""Desktop timeline editor and quick preview for local plans."""
import argparse, copy, json, time, subprocess, sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import ImageTk
from core import *
from tools_extra import preview

class Editor:
    def __init__(self, root, path=None):
        self.root = root; self.path = None; self.plan = None
        self.playing = False; self.drag = None; self.photo = None; self.busy = False
        root.title("Showtime Shorts Studio"); root.geometry("1050x760")
        bar = ttk.Frame(root, padding=8); bar.pack(fill="x")
        for label, fn in [("Open plan", self.open), ("Save", self.save), ("Save as", self.saveas),
                          ("Find highlights", self.find), ("Render", self.render)]:
            ttk.Button(bar, text=label, command=fn).pack(side="left", padx=3)
        main = ttk.Panedwindow(root, orient="horizontal"); main.pack(fill="both", expand=True, padx=8)
        left = ttk.Frame(main, padding=8); right = ttk.Frame(main, padding=8)
        main.add(left, weight=1); main.add(right, weight=2)
        self.pic = ttk.Label(left, text="Open a plan"); self.pic.pack(expand=True)
        self.pos = tk.DoubleVar(); self.slider = ttk.Scale(left, variable=self.pos, from_=0, to=1, command=lambda _: self.show())
        self.slider.pack(fill="x"); ttk.Button(left, text="Play / Pause", command=self.play).pack()
        ttk.Label(right, text="Timeline · drag rows to reorder").pack(anchor="w")
        self.list = tk.Listbox(right, height=13, exportselection=False); self.list.pack(fill="both", expand=True)
        self.list.bind("<<ListboxSelect>>", self.select)
        self.list.bind("<ButtonPress-1>", self.startdrag, add="+"); self.list.bind("<ButtonRelease-1>", self.enddrag)
        form = ttk.Frame(right); form.pack(fill="x", pady=8); self.fields = {}
        for row, (key, label) in enumerate([("say","Caption"),("clip","Clip"),("in","Start seconds"),
                ("out","End seconds"),("move","Transition"),("icon","Icon ID"),("caption_style","Caption style")]):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w")
            v = tk.StringVar(); self.fields[key] = v
            if key in ("move","caption_style"):
                opts = ["push","whip","flip"] if key == "move" else ["classic","clean","neon"]
                w = ttk.Combobox(form, textvariable=v, values=opts)
            else: w = ttk.Entry(form, textvariable=v)
            w.grid(row=row, column=1, sticky="ew", padx=5, pady=2)
        form.columnconfigure(1, weight=1)
        ttk.Button(right, text="Apply shot changes", command=self.apply).pack(anchor="e")
        self.status = ttk.Label(root, text="Preview uses estimated speech timing."); self.status.pack(fill="x", padx=12, pady=5)
        if path: self.load(path)

    def load(self, path):
        p = load(path)
        if not p or not p.get("beats"): raise ValueError("Plan needs a beats list")
        self.path = Path(path); self.plan = p; self.refresh(); self.select_index(0)
    def open(self):
        p = filedialog.askopenfilename(filetypes=[("JSON plans","*.json")])
        if p: self.guard(lambda: self.load(p))
    def guard(self, fn):
        try: fn()
        except (Exception, SystemExit) as e: messagebox.showerror("Showtime Shorts", str(e))
    def refresh(self):
        self.list.delete(0, "end")
        if not self.plan: return
        for i,b in enumerate(self.plan["beats"]):
            self.list.insert("end", f"{i+1:02d}  {b['say']}   ·   {b['clip']}")
        self.slider.configure(to=max(1, sum(max(.6,len(words(b["say"]))/3.2) for b in self.plan["beats"])))
    def select_index(self, i):
        self.list.selection_clear(0,"end"); self.list.selection_set(i); self.select()
    def select(self, *_):
        if not self.plan or not self.list.curselection(): return
        i = self.list.curselection()[0]; b = self.plan["beats"][i]
        for k,v in self.fields.items(): v.set(str(b.get(k, "")))
        self.pos.set(sum(max(.6,len(words(x["say"]))/3.2) for x in self.plan["beats"][:i]) + .01); self.show()
    def show(self):
        if not self.plan: return
        try:
            im,i,total,_ = preview(self.plan, self.pos.get(), (270,480))
            self.photo = ImageTk.PhotoImage(im); self.pic.configure(image=self.photo, text="")
            self.status.configure(text=f"Shot {i+1}   {self.pos.get():.1f} / {total:.1f}s · approximate preview")
        except (Exception, SystemExit) as e: self.status.configure(text=str(e))
    def apply(self):
        if not self.plan or not self.list.curselection(): return
        def work():
            i = self.list.curselection()[0]; b = self.plan["beats"][i]; data = {}
            for k,v in self.fields.items():
                s = v.get().strip()
                if s: data[k] = float(s) if k in ("in","out") else s
            if data.get("in",0) < 0 or ("out" in data and data["out"] <= data.get("in",0)): raise ValueError("Invalid clip range")
            b.update(data); self.refresh(); self.select_index(i)
        self.guard(work)
    def startdrag(self, e): self.drag = self.list.nearest(e.y)
    def enddrag(self, e):
        if self.plan and self.drag is not None:
            i = self.list.nearest(e.y)
            if i != self.drag:
                order = list(range(len(self.plan["beats"])))
                old = order.pop(self.drag); order.insert(i, old)
                if self.drag == len(order)-1 or i == len(order)-1:
                    self.status.configure(text="Keep the game-name card as the last shot.")
                else:
                    self.plan["beats"] = [self.plan["beats"][j] for j in order]
                    mapping = {old: new for new, old in enumerate(order)}
                    for c in self.plan.get("comments", []):
                        for key in ("beat", "to_beat"):
                            if key in c: c[key] = mapping.get(c[key], c[key])
                    self.refresh(); self.select_index(i)
        self.drag = None
    def play(self):
        if not self.plan: return
        self.playing = not self.playing
        if self.playing: self.tick()
    def tick(self):
        if not self.playing: return
        n = self.pos.get() + .15
        if n >= float(self.slider.cget("to")): self.playing = False; n = 0
        self.pos.set(n); self.show()
        if self.playing: self.root.after(150, self.tick)
    def save(self):
        if self.plan and self.path: save(self.path, self.plan); self.status.configure(text=f"Saved {self.path}")
    def saveas(self):
        if not self.plan: return
        p = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON","*.json")])
        if p: self.path = Path(p); self.save()
    def find(self):
        folder = filedialog.askdirectory()
        if folder:
            from tools_extra import highlights
            self.guard(lambda: highlights(folder, HOME / "highlights.json"))
            self.status.configure(text=f"Candidates saved to {HOME / 'highlights.json'}")
    def render(self):
        if not self.path or self.busy: return
        self.save(); self.busy = True
        import threading
        def run():
            r = subprocess.run([sys.executable, str(SKILL/"scripts/shorts.py"), "render", str(self.path)], capture_output=True, text=True, errors="replace")
            def done():
                self.busy = False
                if r.returncode: messagebox.showerror("Render failed", r.stderr[-1500:] or r.stdout[-1500:])
                else: messagebox.showinfo("Render complete", r.stdout[-700:])
            self.root.after(0, done)
        threading.Thread(target=run, daemon=True).start()

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("plan", nargs="?"); a = p.parse_args()
    root = tk.Tk(); app = Editor(root, a.plan); root.mainloop()
