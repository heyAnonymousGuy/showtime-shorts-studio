"""The ad's look, piece by piece: fanned captions, comment boxes, 3D cards, neon burst. Sizes and timings were measured off his reference video."""
import math, random, textwrap
from pathlib import Path
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from core import SKILL, HOME, W, H, FPS, caption_font

clamp = lambda v, a=0., b=1.: max(a, min(b, v))
out3 = lambda p: 1 - (1 - clamp(p)) ** 3
outx = lambda p: 1 - math.exp(-5.2 * clamp(p)) * (1 - clamp(p))
FONT = caption_font()          # the caption font; it is the only one used for captions
CAP_Y = 737                                         # caption height: 38 % down the screen


def premul(im):
    i = np.array(im.convert("RGBA")).astype(np.float32)[..., [2, 1, 0, 3]]; i[..., :3] *= i[..., 3:4] / 255; return i


def plane(img, zoom=1., rot=0., dx=0., dy=0., yaw=0., pitch=0., border=cv2.BORDER_REPLICATE, size=(W, H)):
    """picture as a card in 3D: zoom, roll, shift, yaw (door swing), pitch"""
    h, w = img.shape[:2]; f = 1500.; ry, rx, rz = map(math.radians, (yaw, pitch, rot))
    Ry = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
    Rz = np.array([[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]])
    P = (np.array([[-w/2, -h/2, 0], [w/2, -h/2, 0], [w/2, h/2, 0], [-w/2, h/2, 0]]) * zoom) @ (Ry @ Rx @ Rz).T
    q = np.float32([[p[0] * f / (f + p[2]) + size[0]/2 + dx, p[1] * f / (f + p[2]) + size[1]/2 + dy] for p in P])
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), q), size, flags=cv2.INTER_LINEAR, borderMode=border)


def over(dst, rgba, x, y, a=1.):
    h, w = rgba.shape[:2]; x, y = int(round(x)), int(round(y)); x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0: return
    s = rgba[y0-y:y1-y, x0-x:x1-x]; d = dst[y0:y1, x0:x1]; d *= 1 - s[..., 3:4] * (a / 255.); d += s[..., :3] * a


class Cap:
    """caption: the letters start pinched together like a fan, then spread in about an eighth of a second"""
    def __init__(s, o):
        s.a, s.b, t = o["start"], o["end"], o["text"].replace("\u2019", "'"); size = 66
        style = o.get("style", "classic")
        s.y = int(H * o.get("y", .38))
        fill = (255, 235, 80, 255) if style == "neon" else (255, 255, 255, 255)
        outline = (155, 35, 255, 255) if style == "neon" else (0, 0, 0, 255)
        if style == "clean": size = 60
        while ImageFont.truetype(str(FONT), size).getlength(t) > 940: size -= 2
        F = ImageFont.truetype(str(FONT), size); s.L = []; w = F.getlength(t); x = -w / 2
        for i, ch in enumerate(t):
            cw = F.getlength(t[:i+1]) - F.getlength(t[:i])
            if ch != " ":
                lay = []
                for k in ("shadow", "outline", "fill"):
                    im = Image.new("RGBA", (160, 200), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
                    if k == "shadow": d.text((80, 104), ch, font=F, anchor="mm", fill=(0, 0, 0, 170), stroke_width=5, stroke_fill=(0, 0, 0, 170)); im = im.filter(ImageFilter.GaussianBlur(5))
                    elif k == "outline": d.text((80, 100), ch, font=F, anchor="mm", fill=outline, stroke_width=2 if style == "clean" else 4, stroke_fill=outline)
                    else: d.text((80, 100), ch, font=F, anchor="mm", fill=fill)
                    lay.append(premul(im))
                s.L.append((x + cw / 2, lay))
            x += cw
        s.w = w; im = Image.new("RGBA", (W, 240), (0, 0, 0, 0)); sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((542, 121), t, font=F, anchor="mm", fill=(0, 0, 0, 170), stroke_width=5, stroke_fill=(0, 0, 0, 170)); im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
        ImageDraw.Draw(im).text((540, 117), t, font=F, anchor="mm", fill=fill, stroke_width=2 if style == "clean" else 4, stroke_fill=outline); s.full = premul(im)

    def draw(s, f, t):
        if not s.a <= t < s.b: return
        u = (t - s.a) / .125
        if u >= 1: over(f, s.full, 0, s.y - 117); return
        e = out3(u); half = max(s.w / 2, 1)
        for k in range(3):
            for x, lay in s.L:
                g = cv2.warpAffine(lay[k], cv2.getRotationMatrix2D((80, 100), -(x / half) * 34 * (1 - e), 1), (160, 200), flags=cv2.INTER_LINEAR)
                over(f, g, 540 + x * (.16 + .84 * e) - 80, s.y - 100 + 26 * (1 - e) * (1 - abs(x / half)), .45 + .55 * e)


def comment(name, ago, text, avatar):
    """one YouTube-style comment box: dark rounded box, round picture, @name + age, text, thumbs, heart, Reply. No like numbers."""
    Q, Z = 2, 1.2; q = lambda v: round(v * Q * Z); win = Path("C:/Windows/Fonts")
    font = lambda n, s: ImageFont.truetype(str(SKILL / f"assets/fonts/Roboto-{n}.ttf"), q(s))
    emo = ImageFont.truetype(str(win / "seguiemj.ttf"), q(28)) if (win / "seguiemj.ttf").exists() else None
    ico = next((ImageFont.truetype(str(win / n), q(36)) for n in ("SegoeIcons.ttf", "segmdl2.ttf") if (win / n).exists()), None)
    fb, fr, f = font("Bold", 27), font("Regular", 27), font("Regular", 31); isemo = lambda c: ord(c) > 0x2fff and emo
    if not emo: text = "".join(c for c in text if ord(c) <= 0x2fff)
    L = [l for p in text.split("|") for l in textwrap.wrap(p.strip(), 34)][:3]; at = "@" + name.lstrip("@")
    lw = lambda l: sum((emo if isemo(c) else f).getlength(c) for c in l)
    w = round(max([lw(l) for l in L] + [fb.getlength(at) + q(12) + fr.getlength(ago), q(387)]) + q(173)); h = q(184) + q(38) * (len(L) - 1); P = q(46)
    im = Image.new("RGBA", (w + 2*P, h + 2*P), (0, 0, 0, 0)); m = Image.new("L", im.size, 0); ImageDraw.Draw(m).rounded_rectangle((P, P, P + w, P + h), q(50), fill=255)
    im.putalpha(m.filter(ImageFilter.GaussianBlur(q(15))).point(lambda v: int(v * .72))); im.paste((31, 31, 31, 255), (0, 0), m); d = ImageDraw.Draw(im); s = q(58)
    a = Image.open(avatar).convert("RGB"); k = min(a.size); a = a.crop(((a.width - k)//2, (a.height - k)//2, (a.width + k)//2, (a.height + k)//2)).resize((s, s), Image.LANCZOS)
    am = Image.new("L", (s*4, s*4), 0); ImageDraw.Draw(am).ellipse((0, 0, s*4 - 1, s*4 - 1), fill=255); im.paste(a, (P + q(30), P + q(16)), am.resize((s, s), Image.LANCZOS)); x = P + q(113)
    d.text((x, P + q(38)), at, font=fb, fill=(241, 241, 241), anchor="ls"); d.text((x + fb.getlength(at) + q(12), P + q(38)), ago, font=fr, fill=(150, 150, 150), anchor="ls")
    for i, l in enumerate(L):
        cx, y = x, P + q(94) + q(38) * i
        for c in l:
            if isemo(c): d.text((cx, y + q(3)), c, font=emo, anchor="ls", embedded_color=True); cx += emo.getlength(c)
            else: d.text((cx, y), c, font=f, fill=(241, 241, 241), anchor="ls"); cx += f.getlength(c)
    y = P + q(155) + q(38) * (len(L) - 1)
    if ico:
        for ix, g in ((0, "\uE8E1"), (74, "\uE8E0"), (146, "\uEB51")): d.text((x + q(ix) + q(18), y), g, font=ico, fill=(241, 241, 241), anchor="mm")
    d.text((x + q(252 if ico else 0), y + q(9)), "Reply", font=font("Bold", 26), fill=(241, 241, 241), anchor="ls")
    return premul(im.resize((im.width // Q, im.height // Q), Image.LANCZOS))


class Box:
    """a comment box on screen: slides up from below with a blur, sways, drops out the same way"""
    def __init__(s, img, a, b, x, y, sc=1., rot=.8, seed=0, pop=False):
        s.i, s.a, s.b, s.x, s.y, s.sc, s.rot, s.ph, s.pop = img, a, b, x, y, sc, rot, seed * 1.7, pop

    def pos(s, t): return 235 * (1 - outx((t - s.a) / (.2 if s.pop else .235))) + 215 * clamp((t - (s.b - .2)) / .2) ** 2.6

    def draw(s, f, t):
        if not s.a <= t < s.b: return
        dy = s.pos(t); vel = abs(dy - s.pos(max(t - 1/FPS, s.a - .001))) if t - s.a > 1/FPS else 60.
        al = clamp((t - s.a) / .05 + .35) * clamp((s.b - t) / .04 + .25); q = t * 2.1 + s.ph
        z = s.sc * (1 + .018 * math.sin(q * .5) + (.10 * (1 - outx((t - s.a) / .25)) if s.pop else 0)); k = int(vel * 1.5) | 1; im = cv2.blur(s.i, (1, k)) if k > 4 else s.i
        sz = (int(im.shape[1] * z) + 60, int(im.shape[0] * z) + 90); g = plane(im, z, s.rot + 1.1 * math.sin(q), 0, 0, 7 * math.sin(q * .8 + 1), 4 * math.sin(q * .6), cv2.BORDER_CONSTANT, sz)
        over(f, g, s.x - sz[0]/2 + 5 * math.sin(q * .9), s.y - sz[1]/2 + dy + 6 * math.cos(q * .7), al)


class Burst:
    """neon pixel rings and stars around the character"""
    COL = [(255, 40, 255), (255, 235, 60), (255, 40, 255), (110, 60, 255), (255, 60, 170), (255, 235, 60), (90, 255, 120)]; PX = 7

    def __init__(s, a, b, seed):
        r = random.Random(seed); s.a, s.b = a, b; d = b - a
        s.ring = [dict(t=a + .02 + i * .105, x=r.choice([r.uniform(40, 330), r.uniform(760, 1040)]), y=r.uniform(260, 1500), r=r.uniform(120, 290), c=s.COL[i % 7], w=r.uniform(.12, .42)) for i in range(max(3, int(d / .105)))]
        s.star = [dict(t=a + r.uniform(0, d * .84), x=r.choice([r.uniform(20, 380), r.uniform(700, 1060)]), y=r.uniform(180, 1640), r=r.uniform(18, 78), c=r.choice(s.COL), v=r.uniform(-90, -20)) for _ in range(max(8, int(d * 33)))]
        y, x = np.mgrid[0:H, 0:W].astype(np.float32); s.body = np.clip(((x - 545)/235) ** 2 + ((y - 1130)/500) ** 2, .12, 1)[..., None] ** 1.5      # keeps the character readable
        s.yy, s.xx = np.mgrid[0:H // s.PX, 0:W // s.PX].astype(np.float32)

    def add(s, f, t):
        if not s.a <= t < s.b: return f
        P = s.PX; g = np.zeros((H // P, W // P, 3), np.float32)
        for r in s.ring:
            u = (t - r["t"]) / .55
            if 0 <= u < 1:
                R = r["r"] * (.25 + .75 * out3(u)) / P; g = np.maximum(g, (np.abs(np.hypot(s.xx - r["x"]/P, s.yy - r["y"]/P) - R) < max(R * r["w"] * (1 - .75 * u), .7))[..., None] * np.float32(r["c"]) * (1 - u ** 2))
        for r in s.star:
            u = (t - r["t"]) / .5
            if 0 <= u < 1:
                R = r["r"] * math.sin(math.pi * u ** .6) / P; dx, dy = np.abs(s.xx - round(r["x"]/P)), np.abs(s.yy - round((r["y"] + r["v"] * u)/P)); g = np.maximum(g, ((dx ** .66 + dy ** .66) ** (1/.66) <= R)[..., None] * np.float32(r["c"]))
        big = cv2.resize(g, (W, H), interpolation=cv2.INTER_NEAREST); glow = cv2.resize(cv2.GaussianBlur(cv2.resize(g, (270, 480)), (0, 0), 9), (W, H)); core = cv2.resize(cv2.erode(g, np.ones((2, 2))), (W, H), interpolation=cv2.INTER_NEAREST)
        return f + (big * .85 + glow * 2.1 + core * .35) * s.body * clamp((s.b - t) / .15)


def vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32); return (1 - .20 * np.clip(((x - W/2)/(W*.75)) ** 2 + ((y - H/2)/(H*.62)) ** 2, 0, 1))[..., None]


def make_card(picture, title, by, out):
    """a game-page card for the ending: thumbnail, title, creator, Play button"""
    w, p = 940, 24; iw = w - 2*p; th = Image.open(picture).convert("RGB"); r = 766 / 430; tw = min(th.width, round(th.height * r)); hh = round(tw / r)
    th = th.crop(((th.width - tw)//2, (th.height - hh)//2, (th.width + tw)//2, (th.height + hh)//2)).resize((iw, round(iw / r)), Image.LANCZOS); font = lambda n, s: ImageFont.truetype(str(SKILL / f"assets/fonts/Roboto-{n}.ttf"), s)
    size = 92
    while font("Bold", size).getlength(title) > iw - 10: size -= 2
    h = p + th.height + 250 + p; c = Image.new("RGB", (w, h), (39, 41, 48)); c.paste(th, (p, p)); d = ImageDraw.Draw(c); y = p + th.height
    d.text((p + 4, y + 66), title, font=font("Bold", size), fill="white", anchor="lm"); d.text((p + 6, y + 132), f"By {by}", font=font("Regular", 34), fill=(205, 207, 212), anchor="lm")
    d.rounded_rectangle((p, y + 166, w - p, y + 250), 16, fill=(51, 95, 255)); d.text((w//2 - 24, y + 208), "Play", font=font("Bold", 38), fill="white", anchor="mm"); d.polygon([(w//2 + 34, y + 190), (w//2 + 34, y + 226), (w//2 + 64, y + 208)], fill="white")
    m = Image.new("L", (w*2, h*2), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w*2 - 1, h*2 - 1), 56, fill=255); im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); x0, y0 = (W - w)//2, 835
    sh = Image.new("L", im.size, 0); ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + 14, x0 + w, y0 + h + 14), 30, fill=190); im.putalpha(sh.filter(ImageFilter.GaussianBlur(22))); im.paste(c, (x0, y0), m.resize((w, h), Image.LANCZOS)); im.save(out)
