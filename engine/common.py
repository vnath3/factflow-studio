"""Shared pieces for every engine: config loading, voice, layers, captions, parallel encoding."""
import json, math, os, re, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, FPS = 1080, 1920, 30
FONTS = os.path.join(ROOT, 'assets', 'fonts')
MODELS = os.path.expanduser(os.environ.get('KOKORO_DIR', '~/models'))

def ease(x):
    x = min(max(x, 0.0), 1.0); return x*x*(3-2*x)
def lerp(a, b, u): return a + (b-a)*u

def load(cfg_path):
    cfg = json.load(open(cfg_path))
    ch = json.load(open(os.path.join(ROOT, 'channels', cfg['channel'], 'channel.json')))
    br = json.load(open(os.path.join(ROOT, 'brands', cfg.get('brand', 'factflow'), 'brand.json')))
    out = os.path.join(ROOT, 'out', cfg['slug']); os.makedirs(out, exist_ok=True)
    return cfg, ch, br, out

def font(name, size, weight=None):
    f = ImageFont.truetype(os.path.join(FONTS, name), size)
    if weight:
        try: f.set_variation_by_axes([weight])
        except Exception: pass
    return f

# ---------- voice ----------
def tts(cfg, br, out):
    from kokoro_onnx import Kokoro
    import soundfile as sf
    k = Kokoro(os.path.join(MODELS, 'kokoro-v1.0.onnx'), os.path.join(MODELS, 'voices-v1.0.bin'))
    sr = 24000; parts = [np.zeros(int(sr*0.3), np.float32)]; t = 0.3; tl = []
    for i, ln in enumerate(cfg['lines']):
        vo = ln['text'].replace('"', '').replace('...', ',')
        for a, b in br['pronunciation'].items(): vo = re.sub(a, b, vo)
        a_, sr = k.create(vo, voice=br['voice']['voice'], speed=ln.get('speed', 1.0)*br['voice']['base_speed'], lang='en-us')
        idx = np.where(np.abs(a_) > 0.008)[0]; a_ = a_[max(idx[0]-500, 0):idx[-1]+1500]*ln.get('volume', 1.0)
        tl.append({'i': i, 'text': ln['text'], 'start': round(t, 3), 'end': round(t+len(a_)/sr, 3)})
        parts += [a_.astype(np.float32), np.zeros(int(sr*ln.get('gap', 0.4)), np.float32)]; t += len(a_)/sr + ln.get('gap', 0.4)
    sf.write(os.path.join(out, 'vo.wav'), np.concatenate(parts), sr)
    json.dump(tl, open(os.path.join(out, 'timeline.json'), 'w'))
    return tl

# ---------- layers ----------
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
def background(br):
    top = np.array(br['colors']['bg_top'], np.float32); bot = np.array(br['colors']['bg_bottom'], np.float32)
    g = (yy/H)[..., None]; return top*(1-g) + bot*g
VIG = np.clip(1 - 0.5*np.clip(np.sqrt(((xx-W/2)/(W*0.62))**2 + ((yy-H*0.45)/(H*0.6))**2) - 0.55, 0, 1)**1.4, 0, 1)[..., None]
_rng = np.random.default_rng(4)
GRAIN = [_rng.normal(0, 2.5, (H//2, W//2)).astype(np.float32) for _ in range(6)]
def grain(fr, t): return fr + np.kron(GRAIN[int(t*FPS) % 6], np.ones((2, 2), np.float32))[..., None]

def over(base, rgba, y=0, x=0):
    h, w = rgba.shape[:2]; a = rgba[..., 3:4]
    base[y:y+h, x:x+w] = base[y:y+h, x:x+w]*(1-a) + rgba[..., :3]*255*a

def caption_img(lines, ch, br):
    size = ch['caption_size']
    while max(font(ch['caption_font'], size).getlength(l) for l in lines) > 880 and size > 44: size -= 2
    f = font(ch['caption_font'], size); im = Image.new('RGBA', (W, 400), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0)); ds = ImageDraw.Draw(sh); lh = size*1.3; y0 = 200 - lh*(len(lines)-1)/2
    for i, l in enumerate(lines): ds.text((W/2, y0+i*lh), l, font=f, fill=(0, 0, 0, 235), anchor='mm')
    sh = sh.filter(ImageFilter.GaussianBlur(8)); sh = Image.alpha_composite(sh, sh)
    for i, l in enumerate(lines):
        col = tuple(br['colors']['white']) if i == 0 else tuple(br['colors']['gold'])
        d.text((W/2, y0+i*lh), l, font=f, fill=col + (255,), anchor='mm')
    return np.asarray(Image.alpha_composite(sh, im), np.float32)/255

def watermark(ch):
    im = Image.new('RGBA', (W, 80), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.text((W/2, 40), ch['watermark'], font=font('Cinzel-Variable.ttf', 30, 600), fill=(255, 225, 170, 140), anchor='mm')
    return np.asarray(im, np.float32)/255

def captions_pass(fr, t, tl, caps, end, y=1250):
    """Caption i is visible from its line start until the next line starts; fades never overlap two captions."""
    for i, ph in enumerate(tl):
        a0 = -1 if i == 0 else ph['start'] - 0.08
        a1 = tl[i+1]['start'] - 0.1 if i+1 < len(tl) else end + 1
        if a0 <= t <= a1:
            k = min(1, (a1-t)/0.14) if i == 0 else min(1, (t-a0)/0.16, (a1-t)/0.14)
            c = caps[i].copy(); c[..., 3] *= max(k, 0); over(fr, c, y)

# ---------- encoding ----------
def encode(render_fn, a, b, path):
    f0, f1 = round(a*FPS), round(b*FPS)
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', str(FPS), path + '.tmp.mp4'], stdin=subprocess.PIPE)
    for n in range(f0, f1): p.stdin.write(render_fn(n/FPS).tobytes())
    p.stdin.close(); assert p.wait() == 0; os.replace(path + '.tmp.mp4', path)

def contact_sheet(render_fn, times, path, w=180, h=320, cols=6):
    rows = (len(times)+cols-1)//cols; s = Image.new('RGB', (cols*w, rows*(h+18)), (25, 25, 25)); d = ImageDraw.Draw(s)
    for i, t in enumerate(times):
        im = Image.fromarray(render_fn(t)).resize((w, h)); x, y = (i % cols)*w, (i//cols)*(h+18)
        s.paste(im, (x, y)); d.text((x+4, y+h+2), f'{t:.1f}s', fill=(255, 220, 0))
    s.save(path, quality=85)
