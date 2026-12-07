"""Audio mix, exports, QA, thumbnail, captions. All outputs land in out/<slug>/."""
import os, subprocess, json
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
from . import audio
from .common import font, W, H

def run(cmd): subprocess.run(cmd, check=True)

def sound(out, palette, beat, events, dur, extra=None):
    sf.write(os.path.join(out, 'music.wav'), (audio.music(palette, dur, beat)*0.9).astype(np.float32), audio.SR)
    sf.write(os.path.join(out, 'sfx.wav'), (audio.sfx(events, dur)*0.9).astype(np.float32), audio.SR)

def mix_and_export(out, name, halves):
    j = lambda f: os.path.join(out, f)
    open(j('list.txt'), 'w').write(''.join(f"file '{h}'\n" for h in halves))
    run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', j('list.txt'), '-c', 'copy', j('video.mp4')])
    run(['ffmpeg', '-y', '-loglevel', 'error', '-i', j('vo.wav'), '-i', j('music.wav'), '-i', j('sfx.wav'), '-filter_complex',
         '[0]aresample=48000,highpass=f=70,acompressor=threshold=0.12:ratio=2.5:attack=5:release=90,asplit=2[vo][vok];'
         '[1]volume=0.30,aformat=channel_layouts=stereo,haas=level_in=1:side_gain=1.2[m];[m][vok]sidechaincompress=threshold=0.025:ratio=5:attack=25:release=450[md];'
         '[2]volume=0.48,aformat=channel_layouts=stereo,haas[fx];[vo][md][fx]amix=inputs=3:normalize=0:duration=longest,loudnorm=I=-14:TP=-1.5:LRA=9',
         '-ar', '48000', '-ac', '2', j('mix.wav')])
    base = ['ffmpeg', '-y', '-loglevel', 'error', '-i', j('video.mp4'), '-i', j('mix.wav'), '-map', '0:v', '-map', '1:a']
    run(base + ['-c:v', 'libx264', '-crf', '20', '-preset', 'medium', '-maxrate', '6000k', '-bufsize', '12000k', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', j(f'{name}.mp4')])
    run(base + ['-c:v', 'libx264', '-preset', 'medium', '-b:v', '3500k', '-maxrate', '4500k', '-bufsize', '9000k', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', j(f'{name}_light.mp4')])
    run(['ffmpeg', '-y', '-loglevel', 'error', '-i', j('video.mp4'), '-c:v', 'libx264', '-preset', 'slow', '-b:v', '950k', '-pass', '1', '-passlogfile', j('p2'), '-an', '-f', 'null', '/dev/null'])
    run(base + ['-c:v', 'libx264', '-preset', 'slow', '-b:v', '950k', '-pass', '2', '-passlogfile', j('p2'), '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '96k', '-shortest', '-movflags', '+faststart', j(f'{name}_drive.mp4')])

def srt(tl, path):
    def ts(x): m = int(x//60); s = x % 60; return f"00:{m:02d}:{int(s):02d},{int(round((s-int(s))*1000)):03d}"
    rows = []
    for i, p in enumerate(tl):
        a = 0.0 if i == 0 else p['start'] - 0.08; b = (tl[i+1]['start'] - 0.1) if i+1 < len(tl) else p['end'] + 0.4
        rows.append(f"{i+1}\n{ts(a)} --> {ts(b)}\n{p['text']}\n")
    open(path, 'w').write('\n'.join(rows))

def thumbnail(frame_rgb, l1, l2, ch, br, path):
    im = ImageEnhance.Contrast(Image.fromarray(frame_rgb)).enhance(1.08)
    a = np.asarray(im).astype(np.float32); yy = np.arange(H)[:, None, None]
    im = Image.fromarray(np.clip(a*(1 - np.clip((yy-1050)/500, 0, 1)*0.85), 0, 255).astype(np.uint8))
    def fit(t, sz):
        while font(ch['thumb_font'], sz, 900).getlength(t) > 960: sz -= 4
        return font(ch['thumb_font'], sz, 900)
    L = [(l1, fit(l1, 92), tuple(br['colors']['white']), 1360), (l2, fit(l2, 130), tuple(br['colors']['gold']), 1495)]
    g = Image.new('RGBA', (W, H), (0, 0, 0, 0)); dg = ImageDraw.Draw(g)
    for t, f, c, y in L: dg.text((W/2, y), t, font=f, fill=(0, 0, 0, 255), anchor='mm', stroke_width=10, stroke_fill=(0, 0, 0, 255))
    g = g.filter(ImageFilter.GaussianBlur(14)); im = im.convert('RGBA'); im.alpha_composite(g); im.alpha_composite(g)
    d = ImageDraw.Draw(im)
    for t, f, c, y in L: d.text((W/2, y), t, font=f, fill=c, anchor='mm', stroke_width=4, stroke_fill=(20, 10, 0))
    im.convert('RGB').save(path, quality=93)

def upload_pack(cfg, ch, path):
    """Copy-paste-ready YouTube upload text. Also printed at the end of every build."""
    y = cfg.get('youtube', {}); u = ch.get('upload', {}); tags = ' '.join(y.get('hashtags', []))
    desc = '\n\n'.join(x for x in [y.get('description', ''), u.get('footer', ''), tags] if x)
    L = ['TITLE', y.get('title', ''), '', 'DESCRIPTION', desc, '', 'HASHTAGS', tags, '']
    if y.get('title_hi'): L += ['HINDI TITLE', y['title_hi'], '']
    if y.get('title_mr'): L += ['MARATHI TITLE', y['title_mr'], '']
    if cfg.get('pinned_comment'): L += ['PINNED COMMENT', cfg['pinned_comment'], '']
    L += ['SETTINGS', f"Category: {u.get('category', '')} · Audience: {u.get('audience', '')} · Language: {u.get('language', '')} · Captions: upload captions_en.srt"]
    if cfg.get('sources'): L += ['', 'SOURCES (for you, not for YouTube)'] + [f"- {x}" for x in cfg['sources']]
    open(path, 'w').write('\n'.join(L))
    return '\n'.join(L)
