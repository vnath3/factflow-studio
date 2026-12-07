from PIL import Image, ImageFilter
FW, SS = 1080, 2
def canvas(): return Image.new('RGBA', (FW*SS, FW*SS), (0, 0, 0, 0))
def finish(img, glow=9, strength=2):
    out = img.resize((FW, FW), Image.LANCZOS)
    if glow <= 0: return out
    g = out.filter(ImageFilter.GaussianBlur(glow)); base = Image.new('RGBA', (FW, FW), (0, 0, 0, 0))
    for _ in range(strength): base.alpha_composite(g)
    base.alpha_composite(out); return base
