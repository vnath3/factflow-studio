"""Tiling of equal-area cells (honeycomb comparisons). Every cell has area size² (px), so walls compare fairly.
p: shape circle|triangle|square|hexagon, shape2 (morph target, default = shape), morph 0–1 (shape → shape2, cells glide),
   cols, rows, size (px side of the equal-area square, auto-shrinks to fit 860×740), gaps 0–1 (red pulse in the uncovered gaps),
   readout 0–1 (opacity of "wall per area  x.xx" at the top; value = perimeter/√area, interpolated by morph:
   circle 3.54, triangle 4.56, square 4.00, hexagon 3.72), fill 0–1 (honey fill), color gold|teal|white (walls),
   wall_w (px, default 6), ghost 0–1 (teal equal-area circle in each cell), reveal 0–1 (fraction of cells shown, pops in order).
Layout sits at block y 210–960 so it clears big/label (screen 235/335) and captions (screen 1250)."""
import math
import numpy as np
from PIL import Image, ImageDraw
from ._util import canvas, finish, FW, SS

WALL = {'circle': 2*math.sqrt(math.pi), 'triangle': 6/math.sqrt(math.sqrt(3)), 'square': 4.0, 'hexagon': math.sqrt(8*math.sqrt(3))}
K = 96; ANG = np.linspace(0, 2*math.pi, K, endpoint=False)
BOX_W, BOX_H, BOX_CY = 860, 740, 585


def _cells(shape, cols, rows, a):
    """Return list of vertex arrays (None for circle) and centres, row-major, for unit-area-a² cells."""
    out = []
    if shape == 'circle':
        r = a/math.sqrt(math.pi); d = 2*r
        for i in range(rows*cols):
            out.append(((i % cols)*d, (i//cols)*d, None, r))
    elif shape == 'square':
        for i in range(rows*cols):
            x, y = (i % cols)*a, (i//cols)*a; h = a/2
            out.append((x, y, np.array([[x-h, y-h], [x+h, y-h], [x+h, y+h], [x-h, y+h]]), 0))
    elif shape == 'hexagon':
        s = math.sqrt(2*a*a/(3*math.sqrt(3))); w = math.sqrt(3)*s
        for i in range(rows*cols):
            c, r = i % cols, i//cols; x = c*w + (w/2 if r % 2 else 0); y = r*1.5*s
            v = np.array([[x + s*math.cos(math.radians(60*k - 90)), y + s*math.sin(math.radians(60*k - 90))] for k in range(6)])
            out.append((x, y, v, 0))
    else:  # triangle, alternating up/down
        s = math.sqrt(4*a*a/math.sqrt(3)); h = s*math.sqrt(3)/2
        for i in range(rows*cols):
            c, r = i % cols, i//cols; x = c*s/2; y0 = r*h
            v = np.array([[x-s/2, y0+h], [x+s/2, y0+h], [x, y0]]) if (c + r) % 2 == 0 else np.array([[x-s/2, y0], [x+s/2, y0], [x, y0+h]])
            cx, cy = v.mean(0); out.append((cx, cy, v, 0))
    return out


def _radial(v, cx, cy, r):
    """Distance from centre to outline along each of K rays (convex polygon or circle)."""
    if v is None: return np.full(K, r)
    dx, dy = np.cos(ANG), np.sin(ANG); best = np.full(K, np.inf)
    for i in range(len(v)):
        (x1, y1), (x2, y2) = v[i] - (cx, cy), v[(i+1) % len(v)] - (cx, cy)
        ex, ey = x2-x1, y2-y1; den = dx*ey - dy*ex
        with np.errstate(divide='ignore', invalid='ignore'):
            tt = (x1*ey - y1*ex)/den; u = (x1*dy - y1*dx)/den
        ok = (np.abs(den) > 1e-9) & (tt > 0) & (u >= -1e-6) & (u <= 1+1e-6)
        best = np.where(ok & (tt < best), tt, best)
    return best


def _layout(shape, cols, rows, a):
    cs = _cells(shape, cols, rows, a)
    xs = np.array([c[0] for c in cs]); ys = np.array([c[1] for c in cs])
    rad = np.array([_radial(c[2], c[0], c[1], c[3]) for c in cs])
    ext_x = (xs[:, None] + rad*np.cos(ANG)); ext_y = (ys[:, None] + rad*np.sin(ANG))
    return xs, ys, rad, (ext_x.min(), ext_x.max(), ext_y.min(), ext_y.max())


def render(p, t, ctx):
    br, ch, font = ctx['br'], ctx['ch'], ctx['font']
    C = {k: tuple(br['colors'][k]) for k in ('gold', 'teal', 'white')}
    s1 = p.get('shape', 'hexagon'); s2 = p.get('shape2', s1); m = max(0.0, min(1.0, p.get('morph', 0)))
    cols, rows = int(round(p.get('cols', 6))), int(round(p.get('rows', 5))); a = p.get('size', 130)
    L1, L2 = _layout(s1, cols, rows, a), _layout(s2, cols, rows, a)
    # one uniform scale so both layouts fit the box (keeps equal areas between shapes)
    sc = min(1.0, *[min(BOX_W/(b[1]-b[0]), BOX_H/(b[3]-b[2])) for b in (L1[3], L2[3])])
    def placed(L):
        xs, ys, rad, (x0, x1, y0, y1) = L; ox, oy = FW/2 - (x0+x1)/2*sc, BOX_CY - (y0+y1)/2*sc
        return ox + xs*sc, oy + ys*sc, rad*sc
    X1, Y1, R1 = placed(L1); X2, Y2, R2 = placed(L2)
    e = m*m*(3 - 2*m); X, Y, R = X1 + (X2-X1)*e, Y1 + (Y2-Y1)*e, R1 + (R2-R1)*e
    n = len(X); shown = n*max(0.0, min(1.0, p.get('reveal', 1)))
    wcol = C.get(p.get('color', 'gold'), C['gold']); ww = p.get('wall_w', 6)*SS
    fill = p.get('fill', 0.45); ghost = p.get('ghost', 0); gaps = p.get('gaps', 0)
    img = canvas(); polys = []
    for i in range(n):
        k = max(0.0, min(1.0, shown - i))
        if k <= 0: continue
        k = 1 - (1-k)**3; rr = R[i]*k
        pts = [((X[i] + rr[j]*math.cos(ANG[j]))*SS, (Y[i] + rr[j]*math.sin(ANG[j]))*SS) for j in range(K)]
        polys.append((pts, k, i))
    if gaps > 0 and polys:
        mask = Image.new('L', img.size, 0); md = ImageDraw.Draw(mask)
        for pts, _, _ in polys: md.polygon(pts, fill=255)
        pulse = 0.6 + 0.4*math.sin(2*math.pi*2.2*t)
        red = Image.new('RGBA', img.size, (0, 0, 0, 0)); rd = ImageDraw.Draw(red)
        rd.rectangle([X.min()*SS, Y.min()*SS, X.max()*SS, Y.max()*SS], fill=(235, 60, 60, int(220*gaps*pulse)))
        red.putalpha(Image.fromarray(np.minimum(np.array(red.getchannel('A')), 255 - np.array(mask))))
        img.alpha_composite(red)
    lay = Image.new('RGBA', img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for pts, k, i in polys:
        if fill > 0: d.polygon(pts, fill=C['gold'] + (int(110*fill*k),))
        d.line(pts + [pts[0]], fill=wcol + (int(255*k),), width=int(ww), joint='curve')
        if ghost > 0:
            gr = a*sc/math.sqrt(math.pi)*SS
            d.ellipse([X[i]*SS - gr, Y[i]*SS - gr, X[i]*SS + gr, Y[i]*SS + gr], outline=C['teal'] + (int(255*ghost*k),), width=int(5*SS))
    img.alpha_composite(lay)
    ro = p.get('readout', 0)
    if ro > 0:
        v = WALL.get(s1, 4) + (WALL.get(s2, 4) - WALL.get(s1, 4))*e
        d = ImageDraw.Draw(img); lf = font(ch['label_font'], 34*SS); vf = font(ch['big_font'], 58*SS)
        d.text((FW/2*SS - 10*SS, 165*SS), 'wall per area', font=lf, fill=C['white'] + (int(200*ro),), anchor='rm')
        d.text((FW/2*SS + 10*SS, 165*SS), f'{v:.2f}', font=vf, fill=C['gold'] + (int(255*ro),), anchor='lm')
    return finish(img, glow=6, strength=1)
