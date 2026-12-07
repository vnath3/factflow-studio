"""Birthday paradox / pair-counting visuals. p: view (calendar|pairs|curve) + per-view params.
calendar: n (students placed, 0-23+), hit (0-1 gold highlight on the shared day), seed.
  12 month rows x up to 31 days; students land on fixed pseudo-random days; with seed 0 student #23 repeats a day.
pairs: n (nodes on a ring), prog (0-1 share of all n(n-1)/2 chords drawn), you (1 = only chords from node 0, the 'wrong try').
curve: upto (people, chord of P(shared birthday) drawn up to here), xmax, mark50 (0-1 dashed 50% line), dot (0-1 marker + % label).
Generic enough for any 'pairs grow like n²' story (handshakes, hash collisions)."""
import math, random
from PIL import ImageDraw
from ._util import canvas, finish, FW, SS

MONTHS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

def p_shared(n):
    q = 1.0
    for k in range(int(n)): q *= (365 - k) / 365
    # fractional n: interpolate for smooth drawing
    f = n - int(n)
    if f and n < 365: q2 = q * (365 - int(n)) / 365; q = q + (q2 - q) * f
    return 1 - q

def _days(seed, count=80):
    r = random.Random(1000 + int(seed)); days = []
    while len(days) < 22:
        d = r.randrange(365)
        if all(abs(d - e) > 2 for e in days): days.append(d)
    mid = [d for d in days if 8 <= _cell(d)[1] <= 22]
    days.append(mid[len(mid) // 2] if mid else days[8])  # student 23 shares a mid-month birthday
    while len(days) < count: days.append(r.randrange(365))
    return days

def _cell(day):
    m = 0
    while day >= MONTHS[m]: day -= MONTHS[m]; m += 1
    return m, day

def render(p, t, ctx):
    br = ctx['br']; C = {k: tuple(br['colors'][k]) for k in ('gold', 'teal', 'white')}
    img = canvas(); d = ImageDraw.Draw(img); view = p.get('view', 'calendar')
    lf = ctx['font'](ctx['ch']['label_font'], 34 * SS)
    if view == 'calendar': _calendar(d, p, t, C, lf)
    elif view == 'pairs': _pairs(d, p, t, C)
    else: _curve(d, p, t, C, ctx)
    return finish(img, glow=6)

def _calendar(d, p, t, C, lf):
    cw, rh = 30 * SS, 54 * SS; x0 = (FW * SS - 31 * cw) // 2 + 20 * SS; y0 = FW * SS // 2 - 6 * rh
    n = float(p.get('n', 0)); hit = float(p.get('hit', 0)); days = _days(p.get('seed', 0))
    placed = {}
    for i in range(int(n + 0.999)):
        placed.setdefault(days[i], []).append(i)
    for m, ln in enumerate(MONTHS):
        y = y0 + m * rh
        d.text((x0 - 30 * SS, y + rh // 2), 'JFMAMJJASOND'[m], font=lf, fill=C['white'] + (150,), anchor='mm')
        for k in range(ln):
            cx, cy = x0 + k * cw + cw // 2, y + rh // 2; r0 = 6 * SS
            d.ellipse([cx - r0, cy - r0, cx + r0, cy + r0], fill=C['white'] + (45,))
    for day, who in placed.items():
        m, k = _cell(day); cx, cy = x0 + k * cw + cw // 2, y0 + m * rh + rh // 2
        last = who[-1]; grow = min(1.0, max(0.0, n - last)) if last == int(n) else 1.0
        clash = len(who) > 1
        col = C['gold'] if clash and hit > 0 else C['teal']
        r = (14 * SS) * (0.4 + 0.6 * grow) * (1 + (0.35 * hit * (0.5 + 0.5 * math.sin(t * 7)) if clash else 0))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (255,))
        if clash and hit > 0:
            R = r + 14 * SS * hit
            d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=C['gold'] + (int(220 * hit),), width=4 * SS)

def _pairs(d, p, t, C):
    n = max(2, int(round(p.get('n', 23)))); prog = float(p.get('prog', 1)); you = float(p.get('you', 0)) > 0.5
    c = FW * SS // 2; R = 360 * SS
    pts = [(c + R * math.sin(2 * math.pi * i / n), c - R * math.cos(2 * math.pi * i / n)) for i in range(n)]
    pairs = [(0, j) for j in range(1, n)] if you else [(i, j) for g in range(1, n // 2 + 1) for i in range(n) for j in [(i + g) % n] if g < n / 2 or i < n // 2]
    show = prog * len(pairs); w = (3 if you else 2) * SS
    for k, (i, j) in enumerate(pairs):
        if k >= show: break
        a = int((150 if you else 90) * min(1.0, show - k))
        d.line([pts[i], pts[j]], fill=(C['gold'] if you else C['teal']) + (a,), width=w)
    for i, (x, y) in enumerate(pts):
        r = (20 if (you and i == 0) else 14) * SS
        d.ellipse([x - r, y - r, x + r, y + r], fill=(C['gold'] if (you and i == 0) else C['white']) + (255,))

def _curve(d, p, t, C, ctx):
    xmax = float(p.get('xmax', 80)); upto = float(p.get('upto', 0)); m50 = float(p.get('mark50', 0)); dot = float(p.get('dot', 0))
    L, Rr, T, B = 90 * SS, (FW - 50) * SS, 160 * SS, 860 * SS
    X = lambda n: L + (Rr - L) * n / xmax; Y = lambda q: B - (B - T) * q
    af = ctx['font'](ctx['ch']['label_font'], 32 * SS)
    d.line([L, B, Rr, B], fill=C['white'] + (170,), width=3 * SS); d.line([L, B, L, T - 20 * SS], fill=C['white'] + (170,), width=3 * SS)
    for v in range(0, int(xmax) + 1, 10 if xmax <= 100 else 50):
        d.text((X(v), B + 34 * SS), str(v), font=af, fill=C['white'] + (170,), anchor='mm')
    d.text((Rr, B + 78 * SS), 'people in the room', font=af, fill=C['white'] + (200,), anchor='rm')
    for q, s in ((0.5, '50%'), (1.0, '100%')): d.text((L - 14 * SS, Y(q)), s, font=af, fill=C['white'] + (170,), anchor='rm')
    if m50 > 0:
        x = L
        while x < L + (Rr - L) * m50:
            d.line([x, Y(0.5), min(x + 18 * SS, Rr), Y(0.5)], fill=C['gold'] + (170,), width=3 * SS); x += 32 * SS
    steps = max(2, int(upto * 4)); pts = [(X(upto * k / steps), Y(p_shared(upto * k / steps))) for k in range(steps + 1)]
    if upto > 0.05: d.line(pts, fill=C['teal'] + (255,), width=8 * SS, joint='curve')
    if dot > 0 and upto > 0.05:
        x, y = pts[-1]; r = 16 * SS * dot
        d.ellipse([x - r, y - r, x + r, y + r], fill=C['gold'] + (255,))
        d.line([x, y, x, B], fill=C['gold'] + (int(150 * dot),), width=3 * SS)
