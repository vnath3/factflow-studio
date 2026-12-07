"""FactFlow QA gate — automatic checks + review sheet.
Usage: python qa_check.py video.mp4 [timeline.json]
Writes: qa_report.md and qa_sheet.jpg next to the video. Exit code 1 if any FAIL."""
import sys, json, subprocess, re, os
import numpy as np
from PIL import Image, ImageDraw

V = sys.argv[1]; TL = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
OUT = os.path.splitext(V)[0]
res = []
def add(name, status, detail): res.append((name, status, detail))
def run(cmd): return subprocess.run(cmd, capture_output=True, text=True)

p = json.loads(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size:stream=codec_type,width,height,r_frame_rate,channels', '-of', 'json', V]).stdout)
dur = float(p['format']['duration']); size = int(p['format']['size'])
vs = [s for s in p['streams'] if s['codec_type'] == 'video'][0]; aus = [s for s in p['streams'] if s['codec_type'] == 'audio']
add('Resolution 1080x1920', 'PASS' if (vs['width'], vs['height']) == (1080, 1920) else 'FAIL', f"{vs['width']}x{vs['height']}")
fps = eval(vs['r_frame_rate']); add('Frame rate 30', 'PASS' if abs(fps - 30) < 0.5 else 'WARN', f'{fps:.2f}')
add('Duration 15–58 s', 'PASS' if 15 <= dur <= 58 else ('WARN' if dur <= 60 else 'FAIL'), f'{dur:.1f} s')
add('Has audio', 'PASS' if aus else 'FAIL', f"{aus[0]['channels']} ch" if aus else 'none')
if aus and aus[0]['channels'] == 1: add('Stereo audio', 'WARN', 'mono — music sounds narrower')
add('File size', 'PASS' if size < 120e6 else 'WARN', f'{size/1e6:.1f} MB (Drive upload copy must be ≤ 7.5 MB)')

e = run(['ffmpeg', '-i', V, '-af', 'ebur128=peak=true', '-f', 'null', '-']).stderr
I = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', e)[-1]); P = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', e)[-1])
add('Loudness −14 ±1 LUFS', 'PASS' if abs(I + 14) <= 1 else ('WARN' if abs(I + 14) <= 2 else 'FAIL'), f'{I} LUFS')
add('True peak ≤ −1 dB', 'PASS' if P <= -1.0 else 'FAIL', f'{P} dBFS')
s = run(['ffmpeg', '-i', V, '-af', 'silencedetect=n=-40dB:d=0.8', '-f', 'null', '-']).stderr
sil = re.findall(r'silence_start: ([\d.]+)', s)
add('No dead air > 0.8 s', 'PASS' if not sil else 'WARN', ', '.join(f'{float(x):.1f}s' for x in sil) or 'none')

def fr(t, w=270, h=480):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t}', '-i', V, '-frames:v', '1', '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(h, w, 3).astype(np.float32)
f0 = fr(0.0); f1 = fr(max(dur - 0.12, 0))
diff = np.abs(f0[:300] - f1[:300]).mean()   # ignore caption band
add('Loop: last frame ≈ first frame', 'PASS' if diff < 12 else 'WARN', f'mean diff {diff:.1f} (<12 = seamless)')
add('First frame not dark', 'PASS' if f0.mean() > 25 else 'FAIL', f'brightness {f0.mean():.0f}/255')
# frozen / black stretches
ts = np.arange(0, dur, 0.5); prev = None; still = 0; maxstill = 0; dark = []
for t in ts:
    f = fr(t, 108, 192)
    if f.mean() < 12: dark.append(f'{t:.1f}s')
    if prev is not None and np.abs(f - prev).mean() < 0.6: still += 0.5; maxstill = max(maxstill, still)
    else: still = 0
    prev = f
add('Never static > 2 s', 'PASS' if maxstill <= 2 else 'WARN', f'longest still {maxstill:.1f} s')
add('No black frames', 'PASS' if not dark else 'WARN', ', '.join(dark[:6]) or 'none')
if TL:
    add('Script lines ≤ 14 words', 'PASS' if all(len(x['text'].split()) <= 14 for x in TL) else 'WARN', f"max {max(len(x['text'].split()) for x in TL)} words")

# review sheet: every 2.5 s + key moments, labelled
times = list(np.arange(0, dur, 2.5)) + [dur - 0.12]
cols = 8; rows = (len(times) + cols - 1)//cols
sheet = Image.new('RGB', (cols*180, rows*340), (25, 25, 25)); d = ImageDraw.Draw(sheet)
for i, t in enumerate(times):
    im = Image.fromarray(fr(t, 180, 320).astype(np.uint8)); x, y = (i % cols)*180, (i//cols)*340
    sheet.paste(im, (x, y)); d.text((x+4, y+322), f'{t:.1f}s', fill=(255, 220, 0))
sheet.save(OUT + '_qa_sheet.jpg', quality=88)

fails = [r for r in res if r[1] == 'FAIL']; warns = [r for r in res if r[1] == 'WARN']
md = [f'# QA report — {os.path.basename(V)}', '', f'**Result: {"FAIL" if fails else ("PASS with warnings" if warns else "PASS")}**', '',
      '| Check | Status | Detail |', '|---|---|---|'] + [f'| {a} | {b} | {c} |' for a, b, c in res]
md += ['', 'Manual review (see _qa_sheet.jpg): hook frame has one focal point + big number/face · no text ghosting between numbers · big number matches the spoken line · every reveal has a scale reference · captions fit and never cover the hero · facts table signed off.']
open(OUT + '_qa_report.md', 'w').write('\n'.join(md)); print('\n'.join(md))
sys.exit(1 if fails else 0)
