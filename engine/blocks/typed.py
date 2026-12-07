"""Text typed on, centred in the visual area. p: text ('|' = new line), prog (0-1), size, color (gold|white|teal), gold_words (comma list)."""
from PIL import ImageDraw
from ._util import canvas, finish, FW, SS
def render(p, t, ctx):
    br = ctx['br']; img = canvas(); d = ImageDraw.Draw(img)
    text = p.get('text', ''); n = int(len(text)*p.get('prog', 1.0)); shown = text[:n]
    f = ctx['font'](ctx['ch']['big_font'], int(p.get('size', 90)*SS)); lines = shown.split('|'); lh = p.get('size', 90)*1.3*SS
    gw = set(w.strip() for w in p.get('gold_words', '').split(',') if w.strip())
    y = FW*SS/2 - lh*(len(text.split('|'))-1)/2
    for line in lines:
        words = line.split(' '); total = f.getlength(line); x = FW*SS/2 - total/2
        for w in words:
            c = tuple(br['colors']['gold' if w.strip('.,') in gw else p.get('color', 'white')])
            d.text((x, y), w, font=f, fill=c + (255,), anchor='lm'); x += f.getlength(w + ' ')
        y += lh
    return finish(img, glow=4, strength=1)
