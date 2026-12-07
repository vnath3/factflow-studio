"""Circle cut into n wedges that rearrange into a near-rectangle (area of a circle).
p: n, m (0 circle -> 1 rectangle), R, rot, radius (0-1 shows r), squares (0-1 shows 4 r-by-r squares), labels (0-1 shows r and pi*r)."""
import math
from PIL import ImageDraw
from ._util import canvas, finish, FW, SS
def _wedge(n, R, steps=10):
    a0 = math.pi/n; pts = [(0.0, 0.0)]
    for j in range(steps+1):
        a = -a0 + 2*a0*j/steps; pts.append((R*math.cos(a), R*math.sin(a)))
    return pts
def _place(pts, ang, cx, cy):
    ca, sa = math.cos(ang), math.sin(ang); return [(cx + x*ca - y*sa, cy + x*sa + y*ca) for x, y in pts]
def render(p, t, ctx):
    br = ctx['br']; gold = tuple(br['colors']['gold']); teal = tuple(br['colors']['teal']); white = tuple(br['colors']['white'])
    n = max(2, int(round(p.get('n', 8)))); m = p.get('m', 0.0); R = p.get('R', 300)*SS; rot = math.radians(p.get('rot', 0))
    img = canvas(); d = ImageDraw.Draw(img); c = FW*SS/2
    half = math.pi*R/n; xs = c - (n-1)*half/2; base = _wedge(n, R)
    for k in range(n):
        u = min(max(m*1.6 - 0.6*k/max(n-1, 1), 0), 1); u = u*u*(3-2*u)
        a_c = k*2*math.pi/n + rot
        up = (k % 2 == 0); a_r = math.pi/2 if up else -math.pi/2
        while a_r - a_c > math.pi: a_r -= 2*math.pi
        while a_r - a_c < -math.pi: a_r += 2*math.pi
        ax = c + (xs + k*half - c)*u; ay = c + ((c - R/2 if up else c + R/2) - c)*u
        poly = _place(base, a_c + (a_r - a_c)*u, ax, ay)
        d.polygon(poly, fill=(gold if k % 2 == 0 else teal) + (255,), outline=(20, 20, 40, 255))
    lf = ctx['font'](ctx['ch']['label_font'], 54*SS)
    if p.get('radius', 0) > 0.01:
        a = int(255*p['radius']); d.line([(c, c), (c + R, c)], fill=white + (a,), width=6*SS); d.ellipse([c-9*SS, c-9*SS, c+9*SS, c+9*SS], fill=white + (a,))
        d.text((c + R/2, c - 40*SS), 'r', font=lf, fill=white + (a,), anchor='mm')
    if p.get('squares', 0) > 0.01:
        a = int(255*p['squares']); lay = canvas(); dl = ImageDraw.Draw(lay)   # separate layer: PIL draw replaces pixels, it doesn't blend
        for sx, sy in ((0, -1), (-1, -1), (-1, 0), (0, 0)):
            x0, y0 = c + sx*R, c + sy*R; dl.rectangle([x0, y0, x0+R, y0+R], fill=(255, 255, 255, int(a*0.10)), outline=white + (a,), width=4*SS)
            dl.text((x0 + R/2 + (R*0.32 if sx == 0 else -R*0.32), y0 + R/2 + (R*0.32 if sy == 0 else -R*0.32)), 'r²', font=lf, fill=white + (a,), anchor='mm')
        img.alpha_composite(lay)
    if p.get('labels', 0) > 0.01:
        a = int(255*p['labels']); xl = xs - half; xr = xs + (n-1)*half + half; yt = c - R/2; yb = c + R/2
        d.line([(xl - 40*SS, yt), (xl - 40*SS, yb)], fill=white + (a,), width=5*SS); d.text((xl - 85*SS, c), 'r', font=lf, fill=white + (a,), anchor='mm')
        d.line([(xl, yt - 50*SS), (xr, yt - 50*SS)], fill=gold + (a,), width=5*SS); d.text((c, yt - 100*SS), 'πr', font=lf, fill=gold + (a,), anchor='mm')
    return finish(img, glow=6, strength=1)
