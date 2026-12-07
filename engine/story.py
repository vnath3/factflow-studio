"""Story engine: images + shot list (from config) -> hypnotic frames with portals, yantra, dust, rays and a seamless loop."""
import json, math, random, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
from .common import W, H, FPS, over, caption_img, watermark, captions_pass

XF = 0.32; PT = 0.42; CAP_Y = 1180
TL = SH = IMG = CAPS = WM = None; END = 0; BEAT = 1.25; PORTALS = []; IMPACT = None

def setup(cfg, ch, br, tl, cfg_dir):
    global TL, SH, IMG, CAPS, WM, END, BEAT, PORTALS, IMPACT
    TL = tl; END = tl[-1]['end'] + 0.55; BEAT = ch['beat']
    IMG = {k: Image.open(os.path.join(cfg_dir, v)).convert('RGB') for k, v in cfg['images'].items()}
    ls = lambda i: 0.0 if i == 0 else tl[i]['start'] - 0.12
    shots = cfg['shots']; SH = []
    for n, s in enumerate(shots):
        o = {k: s[k] for k in ('pin', 'pout', 'impact') if k in s}
        SH.append([ls(s['line']), ls(shots[n+1]['line']) if n+1 < len(shots) else END, s['img'], tuple(s['from']), tuple(s['to']), o])
    PORTALS = [SH[n][0] for n in range(1, len(SH)) if 'pin' in SH[n][5]]
    imp = [s[0] for s in SH if s[5].get('impact')]; IMPACT = imp[0] if imp else None
    CAPS = [caption_img(l['caption'], ch, br) for l in cfg['lines']]; WM = watermark(ch)

def events():
    ev = [('bell', 0.05, 0)] + [('whoosh', T, 0) for T in PORTALS]
    if IMPACT is not None: ev.append(('boom', IMPACT, 0))
    return ev

def key_times():
    ts = [0.0] + [s[0] + 0.5*(s[1]-s[0]) for s in SH] + PORTALS + [END - 0.1]
    return sorted(set(round(x, 2) for x in ts))

def ease(x):
    x = min(max(x, 0), 1); return x*x*(3-2*x)

def rect(shot, t):
    s0, s1, key, a, b, o = shot
    u = ease((t - s0)/max(s1 - s0, 0.01))
    im = IMG[key]; iw, ih = im.size
    cx = (a[0] + (b[0]-a[0])*u)*iw; cy = (a[1] + (b[1]-a[1])*u)*ih
    w = (a[2] + (b[2]-a[2])*u)*iw
    return im, cx, cy, w

def crop(im, cx, cy, w):
    iw, ih = im.size; h = w*16/9
    if h > ih: h = ih; w = h*9/16
    x0 = min(max(cx - w/2, 0), iw - w); y0 = min(max(cy - h/2, 0), ih - h)
    return im.transform((W, H), Image.EXTENT, (x0, y0, x0+w, y0+h), Image.BICUBIC)

def shot_frame(idx, t, z=1.0, pt=None, blur=0):
    im, cx, cy, w = rect(SH[idx], t)
    if pt is not None and z != 1.0:
        px, py = pt[0]*im.size[0], pt[1]*im.size[1]
    else:
        px, py = cx, cy
    def at(zz):
        return np.asarray(crop(im, px + (cx-px)/zz, py + (cy-py)/zz, w/zz), np.float32)
    if blur <= 0.02:
        return at(z)
    acc = np.zeros((H, W, 3), np.float32); n = 4
    for j in range(n):
        acc += at(z*(1 + blur*0.09*j))
    return acc/n

def base_frame(t):
    idx = max(i for i, s in enumerate(SH) if s[0] <= t + 1e-6)
    s = SH[idx]
    # portal transitions
    if 'pin' in s[5] and t - s[0] < PT:                     # arriving through a portal
        p = (t - s[0])/PT; z = 1 + 1.8*(1-ease(p))**2
        return shot_frame(idx, t, z, s[5]['pin'], blur=(1-p)), (1-p)
    if idx+1 < len(SH) and 'pin' in SH[idx+1][5] and SH[idx+1][0] - t < PT:   # leaving into a portal
        p = 1 - (SH[idx+1][0] - t)/PT; z = 1 + 1.8*ease(p)**2
        return shot_frame(idx, t, z, s[5].get('pout'), blur=p), p
    fr = shot_frame(idx, t)
    if idx > 0 and t - s[0] < XF and 'pin' not in s[5]:
        k = ease((t - s[0])/XF)
        fr = fr*k + shot_frame(idx-1, t)*(1-k)
    return fr, 0.0

# ---------- layers ----------
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
r = np.sqrt(((xx-W/2)/(W*0.62))**2 + ((yy-H*0.45)/(H*0.6))**2)
VIG = np.clip(1 - 0.5*np.clip(r-0.55, 0, 1)**1.4, 0, 1)[..., None]
band = np.clip((yy - 1100)/500, 0, 1)
BAND = (1 - 0.5*np.sin(band*math.pi/2)**1.5)[..., None]
rng = np.random.default_rng(3)
GRAIN = [rng.normal(0, 3.0, (H//2, W//2)).astype(np.float32) for _ in range(6)]

# god rays (half res), rotated per frame
RW, RH = W//2, H//2
ray = Image.new('L', (1400, 1400), 0); dr = ImageDraw.Draw(ray)
for k in range(24):
    a0 = k*2*math.pi/24; a1 = a0 + 0.075
    dr.polygon([(700, 700), (700+900*math.cos(a0), 700+900*math.sin(a0)), (700+900*math.cos(a1), 700+900*math.sin(a1))], fill=255)
ray = ray.filter(ImageFilter.GaussianBlur(18))
rr = np.sqrt((np.mgrid[0:1400, 0:1400][0]-700.0)**2 + (np.mgrid[0:1400, 0:1400][1]-700.0)**2)
ray = Image.fromarray((np.asarray(ray, np.float32)*np.clip(1 - rr/700, 0, 1)**1.2).astype(np.uint8))
def rays(t):
    im = ray.rotate(t*5.0, resample=Image.BILINEAR)
    c = im.crop((700-RW//2, 700-int(RH*0.42), 700+RW//2, 700+int(RH*0.58))).resize((W, H), Image.BILINEAR)
    return (np.asarray(c, np.float32)/255)[..., None]

# yantra
def make_yantra(S=1200):
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = S/2
    gold = (255, 200, 110, 255)
    for rad, wd in [(560, 6), (540, 3), (470, 4), (400, 3)]:
        d.ellipse([c-rad, c-rad, c+rad, c+rad], outline=gold, width=wd)
    for n, rad, ln in [(16, 470, 70), (8, 400, 80)]:
        for k in range(n):
            a = k*2*math.pi/n; a1 = a - math.pi/n*0.8; a2 = a + math.pi/n*0.8
            p0 = (c+rad*math.cos(a1)*0.97, c+rad*math.sin(a1)*0.97); p2 = (c+rad*math.cos(a2)*0.97, c+rad*math.sin(a2)*0.97)
            tip = (c+(rad+ln)*math.cos(a), c+(rad+ln)*math.sin(a))
            d.line([p0, tip, p2], fill=gold, width=4)
    for k, (sc, up) in enumerate([(330, 1), (300, -1), (250, 1), (210, -1), (170, 1), (140, -1), (105, 1), (80, -1), (55, 1)]):
        off = -up*sc*0.12
        pts = [(c + sc*math.cos(math.radians(a + (0 if up > 0 else 180))), c + off + sc*math.sin(math.radians(a + (0 if up > 0 else 180)))) for a in (-90, 30, 150)]
        d.polygon(pts, outline=gold, width=4)
    d.ellipse([c-10, c-10, c+10, c+10], fill=(255, 240, 200, 255))
    glow = im.filter(ImageFilter.GaussianBlur(10))
    out = Image.alpha_composite(glow, glow); out = Image.alpha_composite(out, im)
    return out
YAN = make_yantra()
def yantra_layer(t, amt, scale):
    if amt <= 0.01: return None
    s = int(1000*scale)
    y = YAN.rotate(t*40, resample=Image.BILINEAR).resize((s, s), Image.BILINEAR)
    lay = Image.new('RGBA', (W, H), (0, 0, 0, 0)); lay.paste(y, (W//2 - s//2, int(H*0.42) - s//2), y)
    a = np.asarray(lay, np.float32)/255
    return a[..., :3]*a[..., 3:4]*amt

# sindoor dust vortex
random.seed(9)
DUST = [dict(r0=random.uniform(60, 700), a0=random.uniform(0, 6.28), w=random.uniform(0.08, 0.22)*random.choice([1, 1, 1, -1]),
             s=random.uniform(1.4, 3.8), ph=random.uniform(0, 6.28), red=random.random() < 0.55) for _ in range(110)]
def dust(t):
    lay = Image.new('RGB', (W, H), (0, 0, 0)); d = ImageDraw.Draw(lay)
    cx, cy = W/2, H*0.42
    for p in DUST:
        rr = (p['r0'] + 22*t) % 760 + 40
        a = p['a0'] + p['w']*t + 0.0009*rr*t*0.2
        x = cx + rr*math.cos(a); y = cy + rr*math.sin(a)*1.35
        k = 0.55 + 0.45*math.sin(t*2.2 + p['ph'])
        col = (int(255*k), int(70*k), int(30*k)) if p['red'] else (int(255*k), int(190*k), int(90*k))
        d.ellipse([x-p['s'], y-p['s'], x+p['s'], y+p['s']], fill=col)
    g = lay.filter(ImageFilter.GaussianBlur(3))
    return (np.asarray(lay, np.float32)*0.6 + np.asarray(g, np.float32)*1.4)


def render(t):
    fr, portal = base_frame(t)
    # breathing pulse synced to tanpura
    br = 1 + 0.045*math.sin(2*math.pi*t/BEAT - math.pi/2) + 0.35*portal**2
    fr = fr*br
    # impact flash
    if IMPACT is not None and 0 <= t - IMPACT < 0.5:
        k = (1 - (t-IMPACT)/0.5)**2
        fr = fr + (255 - fr)*0.55*k*np.array([1, 0.85, 0.6], np.float32)
    fr = np.clip((fr - 128)*1.05 + 128 + np.array([5, 1, -4], np.float32), 0, 255)
    fr = fr + rays(t)*np.array([255, 190, 110], np.float32)*0.10
    fr = fr + dust(t)*0.55
    # yantra at portals
    amt = 0.0; sc = 1.0
    for T in PORTALS:
        dt = t - T
        if abs(dt) < 0.75:
            amt = max(amt, math.exp(-(dt/0.32)**2)); sc = 0.6 + 1.1*(dt+0.75)/1.5
    y = yantra_layer(t, amt*0.9, sc)
    if y is not None: fr = fr + y*255
    fr = fr*VIG*BAND
    g = GRAIN[int(t*FPS) % 6]
    fr = np.clip(fr + np.kron(g, np.ones((2, 2), np.float32))[..., None], 0, 255)
    captions_pass(fr, t, TL, CAPS, END, y=CAP_Y - 10)
    over(fr, WM, 96)
    return fr.astype(np.uint8)

