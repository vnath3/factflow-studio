"""Sunflower / Vogel spiral. p: N, angle, R, rot, mode(gold|f34|f55|pine|apple), petals(0-1), squash."""
import math, colorsys
from PIL import Image, ImageDraw, ImageFilter
from ._util import canvas, finish, FW, SS
_PET = None
def _petal():
    global _PET
    if _PET is None:
        s = Image.new('RGBA', (120*SS, 300*SS), (0, 0, 0, 0)); d = ImageDraw.Draw(s)
        for k in range(12):
            w = (60 - 3.5*k)*SS; d.ellipse([60*SS-w, (10+8*k)*SS, 60*SS+w, (300-6*k)*SS], fill=(255, int(150+55*k/12), int(20+40*k/12), 255))
        _PET = s.filter(ImageFilter.GaussianBlur(1.2*SS))
    return _PET
def _col(i, n, mode, t):
    f = (i/max(n, 1))**0.6
    if mode in ('f34', 'f55'):
        F = 34 if mode == 'f34' else 55; r, g, b = colorsys.hsv_to_rgb(((i % F)/F + t*0.03) % 1, 0.65, 1.0); return (int(r*255), int(g*255), int(b*255))
    if mode == 'pine': return (int(110+105*f), int(62+68*f), int(30+30*f))
    if mode == 'apple': return (int(150+90*f), int(120+80*f), int(20+40*f))
    return (int(70+185*f), int(38+140*f), int(18+42*f))
def render(p, t, ctx):
    N = p.get('N', 600); ang = p.get('angle', 137.50776405); R = p.get('R', 400); rot = p.get('rot', 0) + p.get('spin', 0)*t
    mode = p.get('mode', 'gold'); petals = p.get('petals', 0); sq = p.get('squash', 1.0)
    img = canvas(); c0 = FW*SS/2; n = int(N); c = R*SS/math.sqrt(max(N, 1))
    if petals > 0.01:
        sp = _petal()
        for k in range(34):
            a = k*360/34 + rot*0.6; pp = sp.rotate(-a, expand=True, resample=Image.BICUBIC)
            if petals < 1: pp.putalpha(pp.split()[3].point(lambda v: int(v*petals)))
            rr = R*SS*1.02 + 90*SS; x = c0 + rr*math.sin(math.radians(a)); y = c0 - rr*math.cos(math.radians(a))
            img.alpha_composite(pp, (int(x - pp.width/2), int(y - pp.height/2)))
    d = ImageDraw.Draw(img); dot = max(c*0.46, 2.2*SS)
    for i in range(n):
        r = c*math.sqrt(i+0.5); th = math.radians(i*ang + rot); x = c0 + r*math.cos(th); y = c0 + r*math.sin(th)*sq
        s = dot*(0.75 + 0.25*min(1, i/40)); d.ellipse([x-s, y-s, x+s, y+s], fill=_col(i, n, mode, t) + (255,))
    fr = N - n
    if fr > 0.02:
        r = c*math.sqrt(n+0.5); th = math.radians(n*ang + rot); x = c0 + r*math.cos(th); y = c0 + r*math.sin(th)*sq; s = dot*fr*1.3
        d.ellipse([x-s, y-s, x+s, y+s], fill=(255, 240, 200, 255))
    return finish(img)
