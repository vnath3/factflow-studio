"""One command, one video.
  python make_video.py configs/maths/<slug>.json --stills     # voice + contact sheet only (cheap check)
  python make_video.py configs/maths/<slug>.json              # full build: voice, render, sound, mix, exports, QA, thumbnail, SRT, upload pack
Flags: --reuse-voice (keep vo.wav/timeline), --reuse-render (keep A/B halves; redo sound+finish only).
Prints a short summary; everything lands in out/<slug>/."""
import sys, os, json, time
from multiprocessing import Process
from engine.common import load, tts, encode, contact_sheet
from engine import finish

def make_engine(cfg, ch, br, tl, cfg_path):
    if ch['engine'] == 'concept':
        from engine.concept import Concept
        e = Concept(cfg, ch, br, tl); return e.frame, e.events(), e.key_times(), e.end
    from engine import story
    story.setup(cfg, ch, br, tl, os.path.dirname(os.path.abspath(cfg_path)))
    return story.render, story.events(), story.key_times(), story.END

def _half(cfg_path, a, b, path):
    cfg, ch, br, out = load(cfg_path); tl = json.load(open(os.path.join(out, 'timeline.json')))
    fn = make_engine(cfg, ch, br, tl, cfg_path)[0]; encode(fn, a, b, path)

if __name__ == '__main__':
    cfg_path = sys.argv[1]; stills = '--stills' in sys.argv; t0 = time.time()
    cfg, ch, br, out = load(cfg_path)
    if ch['engine'] == 'story':
        d = os.path.dirname(os.path.abspath(cfg_path)); miss = [v for v in cfg.get('images', {}).values() if not os.path.exists(os.path.join(d, v))]
        if miss: sys.exit(f"WAITING FOR IMAGES: {len(miss)} missing ({', '.join(miss)}). Give the user the image prompt and stop.")
    reuse = '--reuse-voice' in sys.argv and os.path.exists(os.path.join(out, 'timeline.json'))
    tl = json.load(open(os.path.join(out, 'timeline.json'))) if reuse else tts(cfg, br, out)
    long_lines = [l['text'] for l in tl if len(l['text'].split()) > 14]
    fn, events, keys, end = make_engine(cfg, ch, br, tl, cfg_path)
    contact_sheet(fn, keys, os.path.join(out, 'sheet.jpg'))
    print(f"voice {tl[-1]['end']:.1f}s · {len(tl)} lines · sheet: out/{cfg['slug']}/sheet.jpg" + (f" · LONG LINES: {len(long_lines)}" if long_lines else ''))
    if stills: sys.exit(0)
    mid = round(end/2*30)/30; halves = [os.path.join(out, 'A.mp4'), os.path.join(out, 'B.mp4')]
    skip = '--reuse-render' in sys.argv and all(os.path.exists(h) for h in halves)
    ps = [] if skip else [Process(target=_half, args=(cfg_path, 0, mid, halves[0])), Process(target=_half, args=(cfg_path, mid, end, halves[1]))]
    [p.start() for p in ps]; [p.join() for p in ps]
    assert all(p.exitcode == 0 for p in ps), 'render failed'
    name = cfg.get('name', cfg['slug'])
    finish.sound(out, ch['music'], ch['beat'], events, end)
    finish.mix_and_export(out, name, halves)
    finish.srt(tl, os.path.join(out, 'captions_en.srt'))
    th = cfg.get('thumbnail', {})
    if th: finish.thumbnail(fn(th.get('at', 0.0)), th['line1'], th['line2'], ch, br, os.path.join(out, 'thumb.jpg'))
    pack = finish.upload_pack(cfg, ch, os.path.join(out, 'upload.md'))
    import subprocess
    r = subprocess.run([sys.executable, 'engine/qa_check.py', os.path.join(out, f'{name}.mp4'), os.path.join(out, 'timeline.json')], capture_output=True, text=True)
    bad = [l for l in r.stdout.splitlines() if '| WARN' in l or '| FAIL' in l]
    size = os.path.getsize(os.path.join(out, f'{name}_drive.mp4'))/1e6
    print(f"done in {time.time()-t0:.0f}s · {name}.mp4 · drive copy {size:.1f} MB · QA: {'PASS' if not bad else str(len(bad)) + ' issue(s)'}")
    for l in bad: print('  ' + l)
    print('\n===== UPLOAD TEXT (paste into YouTube) =====\n' + pack)
