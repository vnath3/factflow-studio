"""Full-width graph drawn progressively. p: fn (exp2|linear|quad|sqrt), prog (0-1), xmax, ymax, label_x, label_y, overshoot (lets the curve leave the top)."""
import math
from PIL import ImageDraw
from ._util import canvas, finish, FW, SS
FN = {'exp2': lambda x: 2**x, 'linear': lambda x: x, 'quad': lambda x: x*x, 'sqrt': lambda x: math.sqrt(max(x, 0))}
def render(p, t, ctx):
    br = ctx['br']; gold = tuple(br['colors']['gold']); white = tuple(br['colors']['white']); teal = tuple(br['colors']['teal'])
    img = canvas(); d = ImageDraw.Draw(img); f = FN[p.get('fn', 'exp2')]; xmax = p.get('xmax', 10); ymax = p.get('ymax', f(xmax))
    x0, y0, x1, y1 = 40*SS, (FW-80)*SS, (FW-40)*SS, 60*SS
    d.line([(x0, y0), (x1, y0)], fill=white + (180,), width=3*SS); d.line([(x0, y0), (x0, y1)], fill=white + (180,), width=3*SS)
    pts = []; steps = 200; prog = p.get('prog', 1.0)
    for i in range(int(steps*prog) + 1):
        x = xmax*i/steps; y = f(x); px = x0 + (x1-x0)*x/xmax; py = y0 - (y0-y1)*y/ymax
        if py < -200*SS: break
        pts.append((px, py))
    if len(pts) > 1: d.line(pts, fill=(teal if p.get('color') == 'teal' else gold) + (255,), width=10*SS, joint='curve')
    lf = ctx['font'](ctx['ch']['label_font'], 40*SS)
    if p.get('label_x'): d.text(((x0+x1)/2, y0 + 45*SS), p['label_x'], font=lf, fill=white + (220,), anchor='mm')
    if p.get('label_y'): d.text((x0 + 20*SS, y1 + 10*SS), p['label_y'], font=lf, fill=white + (220,), anchor='lm')
    return finish(img)
