"""Grid of dots/units filling up. p: total, shown (how many lit), cols, size (0-1 of cell), color (gold|teal|white), highlight (index range 'a-b' in teal)."""
import math
from PIL import ImageDraw
from ._util import canvas, finish, FW, SS
def render(p, t, ctx):
    br = ctx['br']; cols_ = {k: tuple(br['colors'][k]) for k in ('gold', 'teal', 'white')}
    total = int(p.get('total', 100)); shown = p.get('shown', total); cols = int(p.get('cols', round(math.sqrt(total))))
    rows = math.ceil(total/cols); cell = min(900/cols, 900/rows)*SS; ox = (FW*SS - cols*cell)/2; oy = (FW*SS - rows*cell)/2
    img = canvas(); d = ImageDraw.Draw(img); r = cell*p.get('size', 0.36); col = cols_.get(p.get('color', 'gold'))
    hl = p.get('highlight'); a, b = (map(int, hl.split('-')) if hl else (-1, -1))
    for i in range(total):
        x = ox + (i % cols + 0.5)*cell; y = oy + (i//cols + 0.5)*cell
        on = i < shown; c = cols_['teal'] if a <= i <= b else col
        d.ellipse([x-r, y-r, x+r, y+r], fill=(c + (255,)) if on else (255, 255, 255, 28))
    return finish(img, glow=5, strength=1)
