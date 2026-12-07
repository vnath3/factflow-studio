"""Growing stack on an auto-zooming scale with reference icons (paper folding, doubling, heights).
p: folds (float; height = unit * 2**folds) OR sheets (additive: height = unit * sheets), unit (mm, default 0.1),
   view_min (mm, default 1.2 — smallest view height, so early doublings visibly grow), fill (0-1 of view the bar fills, 0.78),
   refs (comma list from notebook,person,burj,everest,space,moon — default all), readout (0/1 height text at bar top).
The camera zooms out once the bar outgrows view_min; references fade in from the top and shrink away below ~2 % of the view.
Heights print in Indian units (lakh km above 1,00,000 km)."""
import math
from PIL import Image, ImageDraw
from ._util import canvas, finish, FW, SS

REFS = {  # name: (height in mm, label)
    'notebook': (13.0, 'notebook · 1.3 cm'), 'person': (1700.0, 'you · 1.7 m'),
    'burj': (828e3, 'Burj Khalifa · 828 m'), 'everest': (8849e3, 'Everest · 8.8 km'),
    'space': (100e6, 'space begins · 100 km'), 'moon': (384400e6, 'Moon · 3.84 lakh km')}
G, TOP = 960, 170          # ground and top of drawing area (1080 coords)
BX0, BX1, IX = 640, 760, 330  # bar x-range, icon centre x

def fmt_h(mm):
    if mm < 10: return f'{mm:.1f} mm'
    if mm < 1000: return f'{mm/10:.1f} cm' if mm < 100 else f'{mm/10:.0f} cm'
    m = mm/1000
    if m < 1000: return f'{m:.1f} m' if m < 10 else f'{m:.0f} m'
    km = m/1000
    if km < 100: return f'{km:.1f} km'
    if km < 1e5:
        s = f'{km:,.0f}'.replace(',', '')
        head, tail = s[:-3], s[-3:]  # Indian grouping
        grp = []
        while len(head) > 2: grp.insert(0, head[-2:]); head = head[:-2]
        return ','.join(([head] if head else []) + grp + [tail]) + ' km'
    return f'{km/1e5:.1f} lakh km'

def _a(frac):
    """Visibility of a reference that is `frac` of the view height."""
    if frac > 1.05 or frac < 0.012: return 0.0
    if frac > 0.95: return (1.05 - frac)/0.10
    if frac < 0.03: return (frac - 0.012)/0.018
    return 1.0

def render(p, t, ctx):
    br, ch, font = ctx['br'], ctx['ch'], ctx['font']
    C = {k: tuple(br['colors'][k]) for k in ('gold', 'teal', 'white')}
    unit = p.get('unit', 0.1)
    h = unit * p['sheets'] if 'sheets' in p else unit * 2 ** p.get('folds', 0)
    layers = int(p['sheets']) if 'sheets' in p else 2 ** int(math.floor(p.get('folds', 0) + 1e-6))
    V = max(h / p.get('fill', 0.78), p.get('view_min', 1.2))
    Hp = G - TOP
    y = lambda mm: (G - mm / V * Hp) * SS
    img = canvas(); d = ImageDraw.Draw(img)
    lf = font(ch['label_font'], 36*SS); rf = font(ch['big_font'], 46*SS)
    want = [r.strip() for r in str(p.get('refs', ','.join(REFS))).split(',') if r.strip()]

    # Earth / ground
    er = 6371e6 / V * Hp
    if er < 400:
        r = max(er, 26) * SS; cx = (BX0 + BX1) / 2 * SS
        d.ellipse([cx - r, G*SS - r*0.2, cx + r, G*SS + r*1.8], fill=(40, 110, 200, 235))
        d.text((cx + r + 14*SS, G*SS), 'Earth', font=lf, fill=C['white'] + (200,), anchor='lm')
    else:
        d.line([(60*SS, G*SS), (1020*SS, G*SS)], fill=C['white'] + (110,), width=3*SS)

    # references
    moon_a = 0
    for name in want:
        if name not in REFS: continue
        rh, lab = REFS[name]; frac = rh / V; a = _a(frac)
        if a <= 0: continue
        A = int(255 * a); ph = frac * Hp * SS; top = y(rh); g = G*SS; x = IX*SS
        tc = C['teal'] + (A,)
        if name == 'notebook':
            w = min(0.55*ph, 230*SS); d.rectangle([x - w/2, top, x + w/2, g], outline=tc, width=4*SS, fill=C['teal'] + (int(A*0.18),))
            for k in range(1, 8): yy = top + ph*k/8; d.line([(x - w/2 + 10*SS, yy), (x + w/2 - 10*SS, yy)], fill=tc, width=2*SS)
        elif name == 'person':
            hr = ph*0.09; d.ellipse([x - hr, top, x + hr, top + 2*hr], outline=tc, width=4*SS)
            nk, hip = top + 2*hr, top + ph*0.55; arm = top + ph*0.3; s = ph*0.17
            for seg in [((x, nk), (x, hip)), ((x - s, arm + s*0.6), (x, arm)), ((x + s, arm + s*0.6), (x, arm)),
                        ((x, hip), (x - s*0.8, g)), ((x, hip), (x + s*0.8, g))]: d.line(seg, fill=tc, width=5*SS)
        elif name == 'burj':
            w = max(0.16*ph, 6*SS)
            d.polygon([(x - w/2, g), (x - w*0.3, top + ph*0.5), (x - w*0.12, top + ph*0.2), (x, top),
                       (x + w*0.12, top + ph*0.2), (x + w*0.3, top + ph*0.5), (x + w/2, g)], fill=C['teal'] + (int(A*0.35),), outline=tc)
        elif name == 'everest':
            w = min(1.5*ph, 560*SS); x = (IX - 30)*SS
            d.polygon([(x - w/2, g), (x, top), (x + w/2, g)], fill=(120, 130, 160, int(A*0.55)), outline=tc)
            d.polygon([(x - w*0.11, top + ph*0.22), (x, top), (x + w*0.11, top + ph*0.22), (x, top + ph*0.16)], fill=C['white'] + (A,))
        elif name == 'space':
            for xx in range(60*SS, 1020*SS, 34*SS): d.line([(xx, top), (xx + 18*SS, top)], fill=tc, width=3*SS)
            d.text((80*SS, top - 12*SS), lab, font=lf, fill=C['white'] + (A,), anchor='lb'); continue
        elif name == 'moon':
            moon_a = a; moon_top = top; continue
        if frac > 0.045:
            d.text((60*SS, top - 12*SS), lab, font=lf, fill=C['white'] + (A,), anchor='lb')

    # the stack
    top = max(y(h), TOP*SS - 40*SS); b0, b1 = BX0*SS, BX1*SS
    if G*SS - top < 2*SS: top = G*SS - 2*SS
    d.rectangle([b0, top, b1, G*SS], fill=C['gold'] + (240,))
    ph = G*SS - top
    if layers > 1 and ph / layers >= 6*SS:
        for k in range(1, layers): yy = G*SS - ph*k/layers; d.line([(b0, yy), (b1, yy)], fill=(120, 80, 20, 255), width=2*SS)
    if moon_a > 0:
        A = MA = int(255*moon_a); top = moon_top; tc = C['teal'] + (A,); lab = REFS['moon'][1]
        r = 72*SS; cx = (BX0 + BX1)/2*SS
        d.ellipse([cx - r, top - r, cx + r, top + r], fill=(205, 205, 215, A))
        for ox, oy, cr in [(-25, -18, 16), (22, 10, 12), (-6, 30, 9)]:
            d.ellipse([cx + ox*SS - cr*SS, top + oy*SS - cr*SS, cx + ox*SS + cr*SS, top + oy*SS + cr*SS], fill=(170, 170, 185, A))
        d.line([(cx - r - 20*SS, top), (60*SS, top)], fill=tc, width=3*SS)
        d.text((60*SS, top - 14*SS), lab, font=lf, fill=C['white'] + (MA,), anchor='lb')
    if p.get('readout', 1) >= 0.5:
        btop = max(G*SS - ph, (TOP + 20)*SS); d.text((b1 + 18*SS, btop), fmt_h(h), font=rf, fill=C['gold'] + (255,), anchor='lm')
    return finish(img, glow=6, strength=1)
