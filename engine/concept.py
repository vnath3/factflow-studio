"""Concept engine: config scenes -> frames. One scene per script line (lines without 'scene' extend the previous one)."""
import math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from .common import W, H, ease, lerp, font, background, VIG, grain, over, caption_img, watermark, captions_pass
from .blocks import REGISTRY

CX, CY, FW = 540, 780, 1080
XF = 0.4; TXT = 0.15

class Concept:
    def __init__(self, cfg, ch, br, tl):
        self.cfg, self.ch, self.br, self.tl = cfg, ch, br, tl
        self.end = tl[-1]['end'] + 0.5
        self.ctx = {'ch': ch, 'br': br, 'font': font}
        self.scenes = []
        for i, ln in enumerate(cfg['lines']):
            if 'scene' in ln:
                s0 = 0.0 if not self.scenes else tl[i]['start'] - 0.1
                if self.scenes: self.scenes[-1]['t1'] = s0
                self.scenes.append(dict(ln['scene'], t0=s0, line=i))
        self.scenes[-1]['t1'] = self.end
        self.bg = background(br); self.caps = [caption_img(l['caption'], ch, br) for l in cfg['lines']]; self.wm = watermark(ch)
        rr = np.sqrt((np.mgrid[0:H, 0:W][1]-CX)**2 + (np.mgrid[0:H, 0:W][0]-CY)**2)
        self.halo = np.exp(-(rr/620)**2)[..., None]
        random.seed(2); self.pol = [dict(x=random.uniform(0, W), y=random.uniform(0, H), v=random.uniform(10, 35), r=random.uniform(1.2, 3), ph=random.uniform(0, 6.3)) for _ in range(60)]
        self.bigf = font(ch['big_font'], 150); self.labf = font(ch['label_font'], 46)

    def params(self, s, t):
        u = (t - s['t0'])/max((s['t1'] - s['t0'])*s.get('dur', 0.9), 0.01)
        u = 1 - (1 - min(max(u, 0), 1))**3 if s.get('ease') == 'out' else ease(u)
        a, b = s.get('from', {}), s.get('to', s.get('from', {})); p = {}
        for k in set(a) | set(b):
            va, vb = a.get(k, b.get(k)), b.get(k, a.get(k))
            p[k] = lerp(va, vb, u) if isinstance(va, (int, float)) and isinstance(vb, (int, float)) else (vb if u > 0.5 else va)
        return p

    def scene_at(self, t): return max(i for i, s in enumerate(self.scenes) if s['t0'] <= t + 1e-6)

    def texts(self, s, p, alpha):
        items = []
        def fmt(x):
            try: return x.format(**p)
            except Exception: return x
        col = tuple(self.br['colors']['gold' if s.get('big_color', 'white') == 'gold' else 'white'])
        if s.get('big'): items.append((fmt(s['big']), self.bigf, col, alpha, (W/2, 235)))
        if s.get('label'): items.append((fmt(s['label']), self.labf, (200, 205, 230), alpha, (W/2, 335)))
        return items

    def frame(self, t):
        i = self.scene_at(t); s = self.scenes[i]; p = self.params(s, t)
        vis = REGISTRY[s['block']](p, t, self.ctx)
        dt = t - s['t0']; items = self.texts(s, p, 1.0)
        if i > 0 and dt < 2*TXT:                             # text: old fades out, THEN new fades in (never cross-dissolve)
            ps = self.scenes[i-1]
            if (ps.get('big'), ps.get('label')) != (s.get('big'), s.get('label')):
                items = self.texts(ps, self.params(ps, s['t0'] - 0.001), 1 - dt/TXT) if dt < TXT else self.texts(s, p, (dt - TXT)/TXT)
        if i > 0 and dt < XF and not s.get('continue'):     # visuals crossfade
            ps = self.scenes[i-1]; prev = REGISTRY[ps['block']](self.params(ps, s['t0'] - 0.001), t, self.ctx)
            vis = Image.blend(prev, vis, ease(dt/XF))
        fr = self.bg.copy(); fr += self.halo*np.array([70, 45, 20], np.float32)*(1 + 0.06*math.sin(2*math.pi*t/self.ch['beat']))
        v = np.asarray(vis, np.float32)/255; y0, x0 = CY - FW//2, CX - FW//2
        fr[y0:y0+FW, x0:x0+FW] = fr[y0:y0+FW, x0:x0+FW]*(1 - v[..., 3:4]) + v[..., :3]*255*v[..., 3:4]
        if items:
            lay = Image.new('RGBA', (W, 460), (0, 0, 0, 0)); sh = lay.copy(); d, ds = ImageDraw.Draw(lay), ImageDraw.Draw(sh)
            for txt, f, col, a, xy in items:
                if a > 0.01: ds.text(xy, txt, font=f, fill=(0, 0, 0, int(220*a)), anchor='mm'); d.text(xy, txt, font=f, fill=col + (int(255*a),), anchor='mm')
            sh = sh.filter(ImageFilter.GaussianBlur(10)); sh.alpha_composite(lay); over(fr, np.asarray(sh, np.float32)/255)
        lay = Image.new('L', (W, H), 0); d = ImageDraw.Draw(lay)
        for q in self.pol:
            yy = (q['y'] - q['v']*t) % H; xx = q['x'] + 14*math.sin(t*0.7 + q['ph']); a = 0.5 + 0.5*math.sin(t*1.9 + q['ph'])
            d.ellipse([xx-q['r'], yy-q['r'], xx+q['r'], yy+q['r']], fill=int(200*a))
        fr += (np.asarray(lay.filter(ImageFilter.GaussianBlur(2)), np.float32)/255*1.6)[..., None]*np.array([255, 205, 120], np.float32)*0.3
        fr = np.clip(grain(fr*VIG, t), 0, 255)
        captions_pass(fr, t, self.tl, self.caps, self.end); over(fr, self.wm, 96)
        return fr.astype(np.uint8)

    def events(self):
        """Sound events from scene fx: [{'type','at','n','span'}] relative to scene start."""
        ev = [('bell', 0.05, 0)]
        for s in self.scenes:
            for fx in s.get('fx', []):
                n = fx.get('n', 1); span = fx.get('span', 0); at = s['t0'] + fx.get('at', 0)
                for k in range(n): ev.append((fx['type'], at + (span*k/max(n-1, 1) if n > 1 else 0), fx.get('len', s['t1'] - s['t0'])))
        ev.append(('bell', self.scenes[-1]['t0'], 0))
        return ev

    def key_times(self):
        ts = [0.0] + [s['t0'] + 0.5*(s['t1'] - s['t0']) for s in self.scenes] + [self.end - 0.1]
        return sorted(set(round(x, 2) for x in ts))
