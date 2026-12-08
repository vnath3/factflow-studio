"""Long-form builder (16:9, 1080p30).

Workflow: longform/README.md (steps 0-7).

  python longform/build.py --check-keys
  python longform/build.py longform/configs/<slug>.json --dry
  python longform/build.py longform/configs/<slug>.json --only hook --stills
  python longform/build.py longform/configs/<slug>.json --stills --reuse-voice
  python longform/build.py longform/configs/<slug>.json --reuse-voice --reuse-render

Voice: ElevenLabs with timestamps (voice.json). B-roll: Pexels, then Pixabay.
Graphics: PIL frames in the approved style (style/style.json). Output: longform/out/<slug>/<slug>.mp4
Keys come only from .env (never printed).
"""
import argparse, base64, json, math, os, random, shutil, subprocess, sys
from pathlib import Path

import numpy as np
import requests
import soundfile as sf
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

LF = Path(__file__).resolve().parent          # longform/
ROOT = LF.parent                               # repo root: .env and assets/fonts
OUT = LF / "out"                               # git-ignored
STYLE = json.loads((LF / "style" / "style.json").read_text(encoding="utf-8"))
VOICES = json.loads((LF / "voice.json").read_text(encoding="utf-8"))   # roster: default + voices
VOICE = VOICES["voices"][VOICES["default"]]


def use_voice(key=None):
    """Select the narrator for this build: a key from voice.json (config "voice"), else the default."""
    global VOICE
    key = key or VOICES["default"]
    if key not in VOICES["voices"]:
        sys.exit(f"voice {key!r} not in longform/voice.json ({', '.join(VOICES['voices'])})")
    VOICE = VOICES["voices"][key]
    print(f"voice: {key} ({VOICE['name']}, {VOICE['voice_id']})")
load_dotenv(ROOT / ".env")

W, H = STYLE["frame"]
FPS = 30
C = {k: tuple(v) for k, v in STYLE["colors"].items()}
C["white"] = (255, 255, 255)
C["navy_dot"] = (27, 42, 64)
C["navy_dim"] = (52, 70, 98)
C["navy_text"] = (160, 172, 190)


def tool(name):
    p = shutil.which(name)
    if p:
        return p
    alt = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / f"{name}.exe"
    if alt.exists():
        return str(alt)
    sys.exit(f"{name} not found; install ffmpeg")


FFMPEG, FFPROBE = tool("ffmpeg"), tool("ffprobe")
ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
       "-r", str(FPS), "-video_track_timescale", "15360"]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + r.stderr[-2000:])
    return r


# ---------------------------------------------------------------- keys
def safe_get(url, **kw):
    try:
        return requests.get(url, timeout=30, **kw)
    except requests.RequestException as e:  # do not echo URLs (Pixabay key is in the query)
        raise SystemExit(f"network error: {type(e).__name__}")


def check_keys():
    ok = True
    k = os.getenv("ELEVENLABS_API_KEY", "")
    if not k:
        print("ElevenLabs: key missing in .env"); ok = False
    else:
        r = safe_get(f"https://api.elevenlabs.io/v1/voices/{VOICE['voice_id']}", headers={"xi-api-key": k})
        if r.ok:
            print(f"ElevenLabs: OK, voice found: {r.json().get('name')}")
        elif "voices_read" in r.text:
            t = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE['voice_id']}", headers={"xi-api-key": k},
                              json={"text": "Hi.", "model_id": "eleven_multilingual_v2"}, timeout=60)
            print("ElevenLabs: OK, voice works for text-to-speech (key lacks voices_read; fine)" if t.ok
                  else f"ElevenLabs: TTS HTTP {t.status_code} {t.text[:200]}")
            ok &= t.ok
        else:
            print(f"ElevenLabs: HTTP {r.status_code} {r.text[:200]}"); ok = False
    k = os.getenv("PEXELS_API_KEY", "")
    if not k:
        print("Pexels: key missing in .env"); ok = False
    else:
        r = safe_get("https://api.pexels.com/videos/search", headers={"Authorization": k},
                     params={"query": "qr code payment", "per_page": 1})
        print(f"Pexels: OK, {r.json().get('total_results')} results" if r.ok else f"Pexels: HTTP {r.status_code}")
        ok &= r.ok
    k = os.getenv("PIXABAY_API_KEY", "")
    if not k:
        print("Pixabay: no key, skipped (optional fallback)")
    else:
        r = safe_get("https://pixabay.com/api/videos/", params={"key": k, "q": "payment", "per_page": 3})
        print(f"Pixabay: OK, {r.json().get('totalHits')} results" if r.ok else f"Pixabay: HTTP {r.status_code}")
        ok &= r.ok
    return ok


# ---------------------------------------------------------------- voice
def make_voice(cfg, out, reuse):
    mp3, align_p, vid_p = out / "voice.mp3", out / "alignment.json", out / "voice_id.txt"
    same_voice = not vid_p.exists() or vid_p.read_text().strip() == VOICE["voice_id"]
    if reuse and not same_voice:
        print(f"  voice changed -> re-voicing {out.name}")
    if not (reuse and same_voice and mp3.exists() and align_p.exists()):
        s = VOICE["settings_start"]
        r = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE['voice_id']}/with-timestamps",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
            json={"text": cfg["narration"], "model_id": cfg.get("tts_model", "eleven_multilingual_v2"),
                  "voice_settings": {"stability": s["stability"], "similarity_boost": s["similarity_boost"],
                                     "style": s["style"], "speed": s["speed"], "use_speaker_boost": True}},
            timeout=300)
        if not r.ok:
            sys.exit(f"ElevenLabs TTS failed: HTTP {r.status_code} {r.text[:300]}")
        j = r.json()
        mp3.write_bytes(base64.b64decode(j["audio_base64"]))
        align_p.write_text(json.dumps(j["alignment"]), encoding="utf-8")
        vid_p.write_text(VOICE["voice_id"])
        print(f"voice: {len(cfg['narration'])} chars synthesised")
    wav = out / "voice.wav"
    run([FFMPEG, "-nostdin", "-y", "-i", str(mp3), "-ac", "1", "-ar", "48000", str(wav)])
    return json.loads(align_p.read_text(encoding="utf-8")), wav


class Clock:
    """Maps spoken phrases to times on the video timeline."""

    def __init__(self, text, align, lead):
        self.text = "".join(align["characters"])
        assert self.text == text, "alignment text differs from narration"
        self.st = align["character_start_times_seconds"]
        self.en = align["character_end_times_seconds"]
        self.lead = lead

    def find(self, phrase, after=0):
        i = self.text.find(phrase, after)
        if i < 0:
            sys.exit(f"phrase not in narration: {phrase!r}")
        return i

    def t(self, phrase, after=0):
        return self.st[self.find(phrase, after)] + self.lead

    def end(self):
        return self.en[-1] + self.lead


# ---------------------------------------------------------------- b-roll
class Stock:
    def __init__(self, cache):
        self.cache = cache; cache.mkdir(parents=True, exist_ok=True)
        self.used = set()

    def pexels(self, q, need):
        r = safe_get("https://api.pexels.com/videos/search", headers={"Authorization": os.environ["PEXELS_API_KEY"]},
                     params={"query": q, "orientation": "landscape", "size": "large", "per_page": 15})
        if not r.ok:
            return None
        for v in r.json().get("videos", []):
            vid = f"pexels-{v['id']}"
            if vid in self.used or v.get("duration", 0) < need + 0.5:
                continue
            files = [f for f in v["video_files"] if (f.get("width") or 0) >= 1920 and (f.get("height") or 0) >= 1080
                     and f.get("file_type") == "video/mp4"]
            if not files:
                continue
            f = min(files, key=lambda f: f["width"])
            return vid, f["link"], v.get("url", "")
        return None

    def pixabay(self, q, need):
        if not os.getenv("PIXABAY_API_KEY"):
            return None
        r = safe_get("https://pixabay.com/api/videos/", params={"key": os.environ["PIXABAY_API_KEY"], "q": q, "per_page": 15})
        if not r.ok:
            return None
        for v in r.json().get("hits", []):
            vid = f"pixabay-{v['id']}"
            big = v["videos"].get("large", {})
            if vid in self.used or v.get("duration", 0) < need + 0.5 or big.get("width", 0) < 1920 or not big.get("url"):
                continue
            return vid, big["url"], v.get("pageURL", "")
        return None

    def get(self, queries, need):
        for q in queries:
            for src in (self.pexels, self.pixabay):
                hit = src(q, need)
                if hit:
                    vid, link, page = hit
                    self.used.add(vid)
                    p = self.cache / f"{vid}.mp4"
                    if not p.exists():
                        with requests.get(link, stream=True, timeout=120) as r:
                            r.raise_for_status()
                            with open(p, "wb") as f:
                                for chunk in r.iter_content(1 << 20):
                                    f.write(chunk)
                    return p, {"id": vid, "query": q, "page": page}
        sys.exit(f"no stock footage for {queries}")


def clip_ok(p, nframes):
    """True if p exists and holds exactly nframes video frames (guards against half-written clips)."""
    if not p.exists():
        return False
    r = subprocess.run([FFPROBE, "-v", "error", "-count_packets", "-select_streams", "v", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    try:
        return abs(int(r.stdout.strip()) - nframes) <= 1
    except ValueError:
        return False


def probe_dur(p):
    r = run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)])
    return float(r.stdout.strip())


def overlay_png(text, path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    f = F("headline", 50)
    w = f.getlength(text)
    d.rounded_rectangle([110, 885, 110 + w + 84, 980], radius=16, fill=C["navy"] + (235,))
    d.rectangle([110, 901, 120, 964], fill=C["saffron"] + (255,))
    d.text((150, 948), text, font=f, fill=(255, 255, 255, 255), anchor="ls")
    img.save(path)


def render_broll(src, dur, dst, seed, overlay=None):
    sd = probe_dur(src)
    off = min(1.0, max(0.0, sd - dur - 0.2))
    rnd = random.Random(seed)
    direction = rnd.choice([1, -1])
    pan = f"(iw-{W})*({'t' if direction > 0 else f'({dur:.3f}-t)'})/{dur:.3f}"
    vf = (f"scale={int(W*1.08)}:{int(H*1.08)}:force_original_aspect_ratio=increase,"
          f"crop={int(W*1.08)}:{int(H*1.08)},crop={W}:{H}:x='{pan}':y='(ih-{H})/2',"
          f"eq=saturation=0.9:contrast=1.03,fps={FPS}")
    nfr = str(round(dur * FPS))
    if overlay:
        png = dst.with_suffix(".png"); overlay_png(overlay, png)
        run([FFMPEG, "-nostdin", "-y", "-ss", f"{off:.3f}", "-i", str(src), "-loop", "1", "-framerate", str(FPS),
             "-t", f"{dur:.3f}", "-i", str(png), "-filter_complex",
             f"[0:v]{vf}[b];[1:v]format=rgba,fade=in:st=0.4:d=0.4:alpha=1[o];[b][o]overlay=0:0[v]",
             "-map", "[v]", "-an", *ENC, "-frames:v", nfr, str(dst)])
    else:
        run([FFMPEG, "-nostdin", "-y", "-ss", f"{off:.3f}", "-i", str(src), "-t", f"{dur:.3f}", "-vf", vf, "-an", *ENC,
             "-frames:v", nfr, str(dst)])


# ---------------------------------------------------------------- drawing helpers
FONT_DIR = ROOT / "assets" / "fonts"
FONT_FILES = {k: v for k, v in STYLE["fonts"].items() if k != "quote_mark"}   # "file.ttf:Variation" for variable fonts
_fonts = {}


def F(kind, size):
    key = (kind, size)
    if key not in _fonts:
        fn, _, var = FONT_FILES[kind].partition(":")
        f = ImageFont.truetype(str(FONT_DIR / fn), size)
        if var:
            f.set_variation_by_name(var)
        _fonts[key] = f
    return _fonts[key]


def clamp(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ramp(t, t0, d=0.45):
    return ease((t - t0) / d)


def mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def fade_text(d, xy, s, font, color, bg, a, rise=18, anchor="ls"):
    if color == C["saffron"] and sum(bg) > 600:   # marigold is unreadable as text on Chai Paper
        color = C["saffron_ink"]
    if a <= 0:
        return
    x, y = xy
    d.text((x, y + (1 - a) * rise), s, font=font, fill=mix(bg, color, a), anchor=anchor)


def highlight(d, x, y_base, s, font, prog, color=C["highlight"]):
    """Marker sweep behind the lower half of text whose baseline is y_base."""
    if prog <= 0:
        return
    w = font.getlength(s)
    asc = font.getbbox("Hg", anchor="ls")
    top = y_base + asc[1] * 0.42
    bot = y_base + asc[3] * 0.9 + 6
    d.rectangle([x - 6, top, x - 6 + (w + 12) * prog, bot], fill=color)


def header(d, sh, t):
    a = ramp(t, 0.05, 0.4)
    hs = 70
    while hs > 46 and F("headline", hs).getlength(sh["headline"]) > 1600:
        hs -= 2
    fade_text(d, (160, 150), sh["headline"], F("headline", hs), C["ink"], C["paper"], a)
    fade_text(d, (160, 205), sh["subtitle"], F("subhead", 34), C["grey"], C["paper"], ramp(t, 0.2, 0.4))
    if sh.get("source"):
        d.text((160, 1035), sh["source"], font=F("subhead", 26), fill=mix(C["paper"], C["grey"], ramp(t, 0.3)), anchor="ls")


def qr_texture(img, seed=7):
    d = ImageDraw.Draw(img)
    rnd = random.Random(seed)
    for gy in range(120, 960, 30):
        for gx in range(1180, 1840, 30):
            if rnd.random() < 0.38:
                d.rectangle([gx, gy, gx + 20, gy + 20], fill=C["navy_dot"])
    return img


def rounded_bar(d, x0, y0, x1, y1, color, r=8):
    if y1 - y0 < 1:
        return
    r = min(r, (y1 - y0) / 2)
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=color)
    d.rectangle([x0, y0 + r, x1, y1], fill=color)  # square bottom


# ---------------------------------------------------------------- graphic shots
class G:
    """Graphic shot: frame(t) -> PIL image. `m` maps mark names to shot-relative times."""

    def __init__(self, sh, m, dur):
        self.sh, self.m, self.dur = sh, m, dur


class BigNumber(G):
    def frame(self, t):
        sh, m = self.sh, self.m
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        a = ramp(t, 0.0, 0.35)
        f = F("headline", 300)
        d.text((W / 2, 470 + (1 - a) * 30), sh["number"], font=f, fill=mix(C["paper"], C["saffron_ink"], a), anchor="ms")
        fade_text(d, (W / 2, 570), sh["label"], F("subhead", 64), C["ink"], C["paper"], ramp(t, 0.15), anchor="ms")
        fl = F("subhead", 56)
        parts = [p[1] for p in sh["lines"]]
        gap = 70
        widths = [fl.getlength(p) for p in parts]
        x = W / 2 - (sum(widths) + gap * (len(parts) - 1)) / 2
        for i, p in enumerate(parts):
            ti = m[f"line{i}"]
            last = i == len(parts) - 1
            if last:
                highlight(d, x, 780, p, fl, ramp(t, ti + 0.15, 0.6))
            fade_text(d, (x, 780), p, fl, C["ink"] if last else C["grey"], C["paper"], ramp(t, ti - 0.05, 0.3), anchor="ls")
            x += widths[i] + gap
        d.text((160, 1035), sh["source"], font=F("subhead", 26), fill=mix(C["paper"], C["grey"], a), anchor="ls")
        return img


class Counter(G):
    def frame(self, t):
        sh, m = self.sh, self.m
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        k = ease((t - 0.25) / 1.6)
        fbig = F("headline", 230)
        s = f"{sh['value'] * k:.2f}"
        a = ramp(t, 0.2, 0.3)
        d.text((160, 640), s, font=fbig, fill=mix(C["paper"], C["saffron_ink"], a), anchor="ls")
        xw = 160 + fbig.getlength(f"{sh['value']:.2f}") + 24
        fade_text(d, (xw, 640), sh["unit"], F("headline", 90), C["ink"], C["paper"], a, anchor="ls")
        fade_text(d, (164, 710), "UPI payments in one month", F("label", 36), C["grey"], C["paper"], a, anchor="ls")
        d.line([1230, 330, 1230, 900], fill=mix(C["paper"], C["line"], ramp(t, 0.4)), width=3)
        for i, (_, big, lab) in enumerate(sh["stats"]):
            ti = m[f"stat{i}"]
            y = 470 + i * 300
            aa = ramp(t, ti - 0.1, 0.4)
            fade_text(d, (1290, y), big, F("headline", 96), C["navy"], C["paper"], aa)
            fade_text(d, (1294, y + 56), lab, F("label", 34), C["grey"], C["paper"], aa)
        return img


class Bars(G):
    def times(self):
        out, prev = [], 0.3
        for i, b in enumerate(self.sh["bars"]):
            if f"bar{i}" in self.m:
                tt = self.m[f"bar{i}"]
            elif b.get("mark"):
                tt = self.T(b["mark"]) + b.get("offset", 0)
            else:
                tt = prev + b.get("after", 0.5)
            out.append(tt); prev = tt
        return out

    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        bars = sh["bars"]; n = len(bars)
        base, maxh = 900, 520
        if n == 2:
            xs, bw, ax = [640, 1100], 300, (520, 1560)
        else:
            slot = 1300 / n; bw = min(260, slot * 0.62)
            xs = [310 + i * slot + (slot - bw) / 2 for i in range(n)]; ax = (260, 1660)
        d.line([ax[0], base, ax[1], base], fill=mix(C["paper"], (190, 186, 178), ramp(t, 0.1)), width=3)
        vmax = sh.get("vmax") or max(b["value"] for b in bars)
        times = self.times()
        fv = F("headline", 72 if n <= 3 else 50)
        fl, fs = (F("label", 34), F("subhead", 28)) if n <= 3 else (F("label", 30), F("subhead", 25))
        tops = []
        for i, b in enumerate(bars):
            x0, ti = xs[i], times[i]
            k = ease((t - ti) / 0.9)
            h = maxh * b["value"] / vmax * k
            rounded_bar(d, x0, base - h, x0 + bw, base - 1, C[b.get("color", "saffron")])
            tops.append(base - maxh * b["value"] / vmax)
            if k > 0:
                if b.get("count", n == 2 and b["text"].startswith("₹")):
                    txt = f"₹{b['value'] * k:,.0f}" if k < 1 else b["text"]
                else:
                    txt = b["text"]
                d.text((x0 + bw / 2, base - h - 26), txt, font=fv, fill=mix(C["paper"], C["ink"], ramp(t, ti, 0.3)), anchor="ms")
            la = ramp(t, 0.3)
            d.text((x0 + bw / 2, 955), b["label"], font=fl, fill=mix(C["paper"], C["ink"], la), anchor="ms")
            if b.get("sub"):
                d.text((x0 + bw / 2, 995), b["sub"], font=fs, fill=mix(C["paper"], C["grey"], la), anchor="ms")
        if sh.get("gap") and n == 2:
            tg = self.m.get("gap", times[-1] + 1.6)
            g = ramp(t, tg, 0.6)
            if g > 0:
                red = mix(C["paper"], C["red"], g)
                y_small = tops[0]
                d.line([xs[0] + bw, y_small, xs[0] + bw + (xs[1] - xs[0] - bw) * g, y_small], fill=red, width=4)
                yt = tops[1]; yb = yt + (y_small - yt) * g
                bx = xs[1] + bw + 40
                d.line([bx, yt, bx + 30, yt], fill=red, width=4)
                d.line([bx + 30, yt, bx + 30, yb], fill=red, width=4)
                if g > 0.95:
                    d.line([bx, y_small, bx + 30, y_small], fill=red, width=4)
                fade_text(d, (bx + 60, 632), sh["gap"]["text"], F("headline", 64), C["red"], C["paper"], ramp(t, tg + 0.3))
                fade_text(d, (bx + 60, 680), sh["gap"]["sub"], F("label", 36), C["red"], C["paper"], ramp(t, tg + 0.45))
        return img


class Deadline(G):
    def __init__(self, *a):
        super().__init__(*a)
        self.bg = qr_texture(Image.new("RGB", (W, H), C["navy"]), 11)

    def frame(self, t):
        sh, m = self.sh, self.m
        img = self.bg.copy(); d = ImageDraw.Draw(img)
        nv = C["navy"]
        fade_text(d, (160, 380), sh["kicker"], F("label", 42), C["saffron"], nv, ramp(t, 0.0, 0.35))
        fb = F("headline", 150)
        fade_text(d, (150, 545), sh["big"], fb, C["white"], nv, ramp(t, 0.1, 0.45), rise=30)
        ul = ramp(t, 0.5, 0.8)
        d.rectangle([160, 585, 160 + fb.getlength(sh["big"]) * ul, 593], fill=C["saffron"])
        tr = m["rule"]
        fr = F("subhead", 46)
        words, lines, cur = sh["rule"].split(), [], ""
        for w_ in words:
            nxt = (cur + " " + w_).strip()
            if fr.getlength(nxt) > 1250 and cur:
                lines.append(cur); cur = w_
            else:
                cur = nxt
        lines.append(cur)
        for i, ln in enumerate(lines):
            fade_text(d, (160, 690 + i * 64), ln, fr, C["navy_text"], nv, ramp(t, tr + i * 0.15, 0.4))
        d.text((160, 1035), sh["source"], font=F("subhead", 26), fill=mix(nv, (110, 125, 148), ramp(t, 0.3)), anchor="ls")
        return img


class Donut(G):
    S = 2  # supersample

    def frame(self, t):
        sh, m = self.sh, self.m
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        cx, cy, R, r = 600, 620, 290, 185
        S = self.S
        box = 760
        lay = Image.new("RGB", (box * S, box * S), C["paper"]); ld = ImageDraw.Draw(lay)
        c = box * S / 2

        def ring(rad):
            return [c - rad * S, c - rad * S, c + rad * S, c + rad * S]

        ld.ellipse(ring(R), fill=mix(C["paper"], C["line"], ramp(t, 0.1)))
        ts = m["share"]
        k = ease((t - ts) / 1.1)
        if k > 0:
            ld.pieslice(ring(R), -90, -90 + 360 * sh["share"] / 100 * k, fill=C["saffron"])
        kr = ease((t - ts - 1.1) / 0.6)
        if kr > 0:
            s0 = -90 + 360 * sh["share"] / 100
            ld.pieslice(ring(R), s0, s0 + (360 - 360 * sh["share"] / 100) * kr, fill=C["navy"])
        ld.ellipse(ring(r), fill=C["paper"])
        # dashed cap ring
        kc = ramp(t, 0.5, 0.9)
        if kc > 0:
            span = 360 * sh["cap"] / 100 * kc
            a0 = -90
            while a0 < -90 + span:
                ld.arc(ring(R + 34), a0, min(a0 + 5, -90 + span), fill=C["red"], width=10 * S)
                a0 += 9
        lay = lay.resize((box, box), Image.LANCZOS)
        img.paste(lay, (int(cx - box / 2), int(cy - box / 2)))
        d = ImageDraw.Draw(img)
        if k > 0:
            d.text((cx, cy + 30), f"{sh['share'] * k:.0f}%", font=F("headline", 120), fill=C["ink"], anchor="ms")
            d.text((cx, cy + 80), sh["share_label"], font=F("label", 24), fill=mix(C["paper"], C["grey"], k), anchor="ms")
        if kc > 0.6:
            fade_text(d, (cx + 70, cy - R - 62), f"{sh['cap']}% cap per app", F("label", 32), C["red"], C["paper"], ramp(t, 1.0), anchor="ls")
        # legend
        lx = 1160
        rows = [(C["saffron"], sh["share_label"], f"{sh['share']}%", ts),
                (C["navy"], sh["rest_label"], f"{100 - sh['share']}%", ts + 1.1)]
        for i, (col, lab, val, ti) in enumerate(rows):
            a = ramp(t, ti, 0.4)
            y = 420 + i * 90
            if a > 0:
                d.rectangle([lx, y - 30, lx + 30, y], fill=mix(C["paper"], col, a))
            fade_text(d, (lx + 52, y), lab, F("label", 38), C["ink"], C["paper"], a, rise=0)
            fade_text(d, (lx + 640, y), val, F("headline", 44), C["ink"], C["paper"], a, rise=0, anchor="rs")
        tn = m["note"]
        fade_text(d, (lx, 740), sh["note"][0], F("subhead", 40), C["grey"], C["paper"], ramp(t, tn))
        fn = F("headline", 62)
        highlight(d, lx, 825, sh["note"][1], fn, ramp(t, tn + 0.35, 0.6))
        fade_text(d, (lx, 825), sh["note"][1], fn, C["ink"], C["paper"], ramp(t, tn + 0.15))
        return img


class FactCard(G):
    """Card on paper. quote=true draws quote marks: use ONLY for the source's own words."""

    def frame(self, t):
        sh = self.sh
        th = self.m.get("highlight", self.T(sh.get("highlight_mark"), 0.8))
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        a = ramp(t, 0.0, 0.4)
        fade_text(d, (200, 160), sh["context"], F("subhead", 38), C["grey"], C["paper"], a)
        y_off = (1 - a) * 24
        d.rounded_rectangle([200, 205 + y_off, 1720, 805 + y_off], radius=24, fill=mix(C["paper"], C["white"], a),
                            outline=mix(C["paper"], C["line"], a), width=3)
        d.rectangle([200, 205 + y_off, 215, 805 + y_off], fill=mix(C["paper"], C["saffron"], a))
        quote = sh.get("quote", False)
        f = F("headline", sh.get("size", 76 if quote else 66))
        y0 = 500 if quote else 440
        if quote:
            d.text((296, 400 + y_off), "“", font=QF(230), fill=mix(C["white"], C["saffron"], ramp(t, 0.1)), anchor="ls")
        lh = f.size * 1.4
        for i, ln in enumerate(sh["lines"]):
            y = y0 + i * lh + y_off
            hl = sh.get("highlight") or ""
            j = ln.find(hl) if hl else -1
            if j >= 0:
                highlight(d, 300 + f.getlength(ln[:j]), y, hl, f, ramp(t, th, 0.6))
            d.text((300, y), ln, font=f, fill=mix(C["white"], C["ink"], ramp(t, 0.15 + i * 0.12)), anchor="ls")
        d.text((300, 690 + y_off), sh["attrib"], font=F("label", 38), fill=mix(C["white"], C["ink"], ramp(t, 0.35)), anchor="ls")
        if sh.get("reported"):
            d.text((300, 740 + y_off), sh["reported"], font=F("subhead", 30), fill=mix(C["white"], C["grey"], ramp(t, 0.4)), anchor="ls")
        if sh.get("stat"):
            ts = self.m.get("stat", self.T(sh.get("stat_mark"), 1.0))
            fs = F("headline", 54)
            fade_text(d, (200, 930), sh["stat"], fs, C[sh.get("stat_color", "red")], C["paper"], ramp(t, ts, 0.4))
            if sh.get("stat_source"):
                fade_text(d, (200 + fs.getlength(sh["stat"]) + 30, 930), sh["stat_source"], F("subhead", 30), C["grey"],
                          C["paper"], ramp(t, ts + 0.2, 0.4))
        return img


class Questions(G):
    def __init__(self, *a):
        super().__init__(*a)
        self.bg = qr_texture(Image.new("RGB", (W, H), C["navy"]), 3)

    def frame(self, t):
        sh, m = self.sh, self.m
        img = self.bg.copy(); d = ImageDraw.Draw(img)
        nv = C["navy"]
        fade_text(d, (160, 250), sh["kicker"], F("label", 42), C["saffron"], nv, ramp(t, 0.0, 0.35))
        tg = m["go"]
        g = ramp(t, tg, 0.5)
        fq = F("headline", 64)
        for i, (_, txt) in enumerate(sh["items"]):
            a = ramp(t, m[f"q{i}"] - 0.1, 0.4)
            col = C["white"] if i == 0 else mix(C["white"], C["navy_dim"], g * 0.75)
            num = C["saffron"] if i == 0 else mix(C["saffron"], C["navy_dim"], g * 0.75)
            y = 390 + i * 125
            fade_text(d, (160, y), str(i + 1), fq, num, nv, a)
            fade_text(d, (240, y), txt, fq, col, nv, a)
        n = len(sh["progress"])
        x0, x1, gap = 160, 1760, 16
        sw = (x1 - x0 - gap * (n - 1)) / n
        pa = ramp(t, 0.2, 0.5)
        for i, lab in enumerate(sh["progress"]):
            sx = x0 + i * (sw + gap)
            d.rounded_rectangle([sx, 930, sx + sw, 938], radius=4, fill=mix(nv, C["navy_dim"], pa))
            if i == 0 and g > 0:
                d.rounded_rectangle([sx, 930, sx + max(8, sw * ease((t - tg) / 0.9)), 938], radius=4, fill=C["saffron"])
            lc = mix(C["navy_text"], C["white"], g) if i == 0 else C["navy_text"]
            d.text((sx, 983), f"{i + 1}  {lab}", font=F("label", 30), fill=mix(nv, lc, pa), anchor="ls")
        return img


def QF(size):
    key = ("quote", size)
    if key not in _fonts:
        p = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "georgiab.ttf"
        _fonts[key] = ImageFont.truetype(str(p), size) if p.exists() else F("headline", size)
    return _fonts[key]


def _T(self, phrase, default=0.0):
    """Shot-relative time of a phrase spoken in this shot's stretch of narration."""
    if not phrase:
        return default
    return self._rel(phrase)


G.T = _T
G._rel = lambda self, p: 1.0


def wrap(text, font, width):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        nxt = (cur + " " + w_).strip()
        if font.getlength(nxt) > width and cur:
            lines.append(cur); cur = w_
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


def arrow(d, x0, y0, x1, y1, color, width=5, head=18):
    d.line([x0, y0, x1, y1], fill=color, width=width)
    ang = math.atan2(y1 - y0, x1 - x0)
    pts = [(x1, y1),
           (x1 - head * math.cos(ang - 0.45), y1 - head * math.sin(ang - 0.45)),
           (x1 - head * math.cos(ang + 0.45), y1 - head * math.sin(ang + 0.45))]
    d.polygon(pts, fill=color)


def progress_bar(d, labels, current, t, t_fill, bg):
    n = len(labels)
    x0, x1, gap = 160, 1760, 16
    sw = (x1 - x0 - gap * (n - 1)) / n
    pa = ramp(t, 0.1, 0.5)
    for i, lab in enumerate(labels):
        sx = x0 + i * (sw + gap)
        d.rounded_rectangle([sx, 930, sx + sw, 938], radius=4, fill=mix(bg, C["navy_dim"], pa))
        if i < current:
            d.rounded_rectangle([sx, 930, sx + sw, 938], radius=4, fill=mix(bg, (150, 95, 45), pa))
        if i == current:
            d.rounded_rectangle([sx, 930, sx + max(8, sw * ease((t - t_fill) / 0.9)), 938], radius=4, fill=C["saffron"])
        lc = C["white"] if i == current else C["navy_text"]
        d.text((sx, 983), f"{i + 1}  {lab}", font=F("label", 30), fill=mix(bg, lc, pa), anchor="ls")


class Chapter(G):
    """Style 3: navy, QR dots, chapter n of the progress bar."""

    def __init__(self, *a):
        super().__init__(*a)
        self.bg = qr_texture(Image.new("RGB", (W, H), C["navy"]), 20 + self.sh["n"])

    def frame(self, t):
        sh = self.sh; nv = C["navy"]
        img = self.bg.copy(); d = ImageDraw.Draw(img)
        fade_text(d, (160, 375), f"CHAPTER {sh['n']}", F("label", 46), C["saffron"], nv, ramp(t, 0.0, 0.4))
        size = 170 if F("headline", 170).getlength(sh["title"]) < 1500 else 120
        fade_text(d, (150, 555), sh["title"], F("headline", size), C["white"], nv, ramp(t, 0.15, 0.5), rise=34)
        fade_text(d, (160, 650), sh["subtitle"], F("subhead", 46), C["navy_text"], nv, ramp(t, 0.35, 0.5))
        progress_bar(d, sh["progress"], sh["n"] - 1, t, 0.5, nv)
        return img


SIZES = {"xl": 170, "l": 110, "m": 64, "s": 42}


class Text(G):
    """Big words. lines: [{t, size xl/l/m/s, color, mark, hl, font}] centred; bg paper or navy."""

    def __init__(self, *a):
        super().__init__(*a)
        navy = self.sh.get("bg") == "navy"
        self.bgc = C["navy"] if navy else C["paper"]
        self.bg = qr_texture(Image.new("RGB", (W, H), C["navy"]), 5) if navy else Image.new("RGB", (W, H), C["paper"])

    def frame(self, t):
        sh = self.sh; bg = self.bgc; navy = sh.get("bg") == "navy"
        img = self.bg.copy(); d = ImageDraw.Draw(img)
        lines = sh["lines"]
        hs = [SIZES[l.get("size", "l")] for l in lines]
        total = sum(hs) * 1.0 + sum(hs[:-1]) * 0.32
        y = (H - total) / 2 + hs[0] * 0.8
        prev = 0.0
        for li, (l, h) in enumerate(zip(lines, hs)):
            ti = self.T(l.get("mark"), prev + (0.25 if prev else 0.05))
            prev = ti
            f = F(l.get("font", "headline" if h >= 100 else "subhead"), h)
            col = C[l.get("color", "white" if navy else "ink")]
            a = ramp(t, ti, 0.4)
            w = f.getlength(l["t"])
            x = (W - w) / 2 if sh.get("align", "center") == "center" else 160
            if l.get("hl") and not navy:
                highlight(d, x, y, l["t"], f, ramp(t, ti + 0.25, 0.6))
            fade_text(d, (x, y), l["t"], f, col, bg, a)
            if li + 1 < len(hs):
                y += h * 0.32 + hs[li + 1] * 1.0
        if sh.get("source"):
            d.text((160, 1035), sh["source"], font=F("subhead", 26), fill=mix(bg, (110, 125, 148) if navy else C["grey"], ramp(t, 0.3)), anchor="ls")
        if sh.get("badge") and BRAND:   # channel speech bubble above a viewer question (comment prompt)
            paste(img, bimg("logo_bubble", h=120), W / 2, 150, scale=pop(t, 0.05, 0.5), anchor="mm")
        return img


class Line(G):
    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        pts = sh["points"]; n = len(pts)
        X0, X1, Y0, Y1 = 300, 1640, 330, 860
        ymax = sh["ymax"]
        ga = ramp(t, 0.2)
        for v in sh["ticks"]:
            y = Y1 - (Y1 - Y0) * v / ymax
            d.line([X0, y, X1, y], fill=mix(C["paper"], C["line"], ga), width=2)
            d.text((X0 - 24, y + 10), f"{v:g}", font=F("subhead", 28), fill=mix(C["paper"], C["grey"], ga), anchor="rs")
        xy = [(X0 + (X1 - X0) * i / (n - 1), Y1 - (Y1 - Y0) * p[1] / ymax) for i, p in enumerate(pts)]
        for (x, _), p in zip(xy, pts):
            d.text((x, Y1 + 50), p[0], font=F("label", 30), fill=mix(C["paper"], C["ink"], ga), anchor="ms")
        for an in sh.get("annotations", []):
            ta = self.T(an.get("mark"), 0.5)
            a = ramp(t, ta, 0.4)
            if a > 0:
                x = xy[an["index"]][0]
                for yy in range(Y0, Y1, 22):
                    d.line([x, yy, x, yy + 11], fill=mix(C["paper"], C["navy"], a), width=3)
                fade_text(d, (x + 16, Y0 + 30), an["text"], F("label", 34), C["navy"], C["paper"], a)
        td = self.T(sh.get("draw_mark"), 0.6)
        k = ease((t - td) / sh.get("draw_secs", 3.0))
        if k > 0:
            span = k * (n - 1)
            seg = xy[: int(span) + 1]
            i = int(span)
            if i < n - 1:
                fr = span - i
                seg = seg + [(xy[i][0] + (xy[i + 1][0] - xy[i][0]) * fr, xy[i][1] + (xy[i + 1][1] - xy[i][1]) * fr)]
            if len(seg) > 1:
                d.line(seg, fill=C["saffron"], width=7, joint="curve")
            for j in range(min(n, i + 1)):
                x, y = xy[j]
                d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=C["saffron"])
            if k >= 1:
                x, y = xy[-1]
                fade_text(d, (x - 10, y - 30), sh["last_label"], F("headline", 48), C["ink"], C["paper"], ramp(t, td + sh.get("draw_secs", 3.0)), anchor="rs")
        return img


class Flow(G):
    """Boxes in a row, lit in turn. steps: [{t, mark}]"""

    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        steps = sh["steps"]; n = len(steps)
        gap = 56; bw = (1600 - gap * (n - 1)) / n; bh = 190; y0 = 470
        times, prev = [], 0.3
        for s in steps:
            prev = self.T(s.get("mark"), prev + 0.6); times.append(prev)
        lit_n = sum(1 for tt in times if t >= tt)
        fl = F("label", 32)
        for i, s in enumerate(steps):
            x0 = 160 + i * (bw + gap)
            a = ramp(t, 0.15 + i * 0.06, 0.4)
            k = ramp(t, times[i], 0.35)
            cur = i == lit_n - 1
            fill = mix(C["white"], C["saffron"] if cur else C["navy"], k)
            d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=20, fill=mix(C["paper"], fill, a),
                                outline=mix(C["paper"], C["line"], a), width=3)
            tc = mix(C["ink"], C["navy"] if cur else C["white"], k)
            lines = wrap(s["t"], fl, bw - 30)
            yy = y0 + bh / 2 - (len(lines) - 1) * 21 + 11
            for ln in lines:
                d.text((x0 + bw / 2, yy), ln, font=fl, fill=mix(C["paper"], tc, a), anchor="ms"); yy += 42
            if i < n - 1:
                ka = ramp(t, times[i + 1] - 0.2, 0.3)
                col = mix(C["line"], C["navy"], ka)
                arrow(d, x0 + bw + 8, y0 + bh / 2, x0 + bw + gap - 8, y0 + bh / 2, mix(C["paper"], col, a), 5, 16)
        if sh.get("note"):
            tn = self.T(sh.get("note_mark"), 2.0)
            fade_text(d, (160, 800), sh["note"], F("subhead", 44), C["ink"], C["paper"], ramp(t, tn))
        return img


class Loop(G):
    """Nodes on an ellipse joined by arrows; the closing arrow turns red."""

    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        nodes = sh["nodes"]; n = len(nodes)
        cx, cy, rx, ry = 960, 610, 560, 250
        pos = [(cx + rx * math.cos(-math.pi / 2 + 2 * math.pi * i / n), cy + ry * math.sin(-math.pi / 2 + 2 * math.pi * i / n)) for i in range(n)]
        times, prev = [], 0.3
        for s in nodes:
            prev = self.T(s.get("mark"), prev + 0.8); times.append(prev)
        fl = F("label", 30); bw, bh = 400, 104
        for i in range(n):
            j = (i + 1) % n
            ka = ramp(t, times[j] - 0.25 if j else times[-1] + 1.0, 0.4)
            if ka > 0:
                (x0, y0), (x1, y1) = pos[i], pos[j]
                dx, dy = x1 - x0, y1 - y0; L = math.hypot(dx, dy)
                sx, sy = x0 + dx / L * 150, y0 + dy / L * 70
                ex, ey = x1 - dx / L * 150, y1 - dy / L * 70
                col = C["red"] if j == 0 else C["navy"]
                arrow(d, sx, sy, sx + (ex - sx) * ka, sy + (ey - sy) * ka, mix(C["paper"], col, ka), 5, 18)
        for i, s in enumerate(nodes):
            x, y = pos[i]
            k = ramp(t, times[i], 0.4)
            if k <= 0:
                continue
            fill = C["saffron"] if s.get("key") else C["white"]
            d.rounded_rectangle([x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2], radius=18, fill=mix(C["paper"], fill, k),
                                outline=mix(C["paper"], C["navy"], k), width=3)
            lines = wrap(s["t"], fl, bw - 30)
            yy = y - (len(lines) - 1) * 19 + 10
            for ln in lines:
                d.text((x, yy), ln, font=fl, fill=mix(C["paper"], C["ink"], k), anchor="ms"); yy += 38
        return img


class Funnel(G):
    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        st = sh["stages"]; n = len(st)
        top, hh, gap = 300, 112, 14
        w0, w1 = 1500, 560
        prev = 0.3
        for i, s in enumerate(st):
            ti = self.T(s.get("mark"), prev + 0.6); prev = ti
            k = ramp(t, ti, 0.45)
            if k <= 0:
                continue
            wa = w0 - (w0 - w1) * i / n; wb = w0 - (w0 - w1) * (i + 1) / n
            y = top + i * (hh + gap) + (1 - k) * 20
            col = C["saffron"] if i == 0 else C["navy"]
            d.polygon([(960 - wa / 2, y), (960 + wa / 2, y), (960 + wb / 2, y + hh), (960 - wb / 2, y + hh)], fill=mix(C["paper"], col, k))
            d.text((960, y + hh / 2 + 14), s["t"], font=F("label", 40 if i else 36), fill=mix(C["paper"], C["navy"] if i == 0 else C["white"], k), anchor="ms")
        return img


class Tree(G):
    """Decision rows: question -> result."""

    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        prev = 0.3
        for i, r in enumerate(sh["rows"]):
            ti = self.T(r.get("mark"), prev + 0.6); prev = ti
            k = ramp(t, ti, 0.4)
            if k <= 0:
                continue
            y = 300 + i * 150
            hot = r.get("hot", False)
            d.rounded_rectangle([160, y, 1040, y + 112], radius=18, fill=mix(C["paper"], C["white"], k), outline=mix(C["paper"], C["line"], k), width=3)
            d.text((200, y + 72), r["q"], font=F("label", 42), fill=mix(C["paper"], C["ink"], k), anchor="ls")
            arrow(d, 1060, y + 56, 1060 + 120 * k, y + 56, mix(C["paper"], C["navy"], k), 5, 18)
            k2 = ramp(t, ti + 0.25, 0.4)
            if k2 > 0:
                fill = C["saffron"] if hot else C["teal"]
                d.rounded_rectangle([1210, y, 1760, y + 112], radius=18, fill=mix(C["paper"], fill, k2))
                d.text((1240, y + 74), r["a"], font=F("headline", 48), fill=mix(C["paper"], C["navy"] if hot else C["white"], k2), anchor="ls")
        return img


class Timeline(G):
    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        items = sh["items"]; n = len(items)
        X0, X1, Y = 220, 1700, 560
        d.line([X0 - 40, Y, X1 + 40, Y], fill=mix(C["paper"], C["navy"], ramp(t, 0.1)), width=5)
        sp = (X1 - X0) / max(1, n - 1)
        fy, fl = F("headline", 50 if n <= 5 else 40), F("label", 28)
        prev = 0.2
        ts_strike = self.T(sh.get("strike_mark"), 9999) if sh.get("strike") else 9999
        for i, it in enumerate(items):
            ti = self.T(it.get("mark"), prev + 0.55); prev = ti
            k = ramp(t, ti, 0.4)
            if k <= 0:
                continue
            x = X0 + i * sp
            pulse = it.get("pulse") and t > ti + 0.5
            r = 14 + (5 * (0.5 + 0.5 * math.sin((t - ti) * 5)) if pulse else 0)
            col = C["saffron"] if it.get("pulse") or it.get("key") else C["navy"]
            if pulse:
                d.ellipse([x - r - 12, Y - r - 12, x + r + 12, Y + r + 12], outline=C["saffron"], width=3)
            d.ellipse([x - r, Y - r, x + r, Y + r], fill=mix(C["paper"], col, k))
            d.text((x, Y - 50), it["y"], font=fy, fill=mix(C["paper"], C["ink"], k), anchor="ms")
            yy = Y + 70
            for ln in wrap(it.get("t", ""), fl, sp - 24 if n > 1 else 600):
                d.text((x, yy), ln, font=fl, fill=mix(C["paper"], C["grey"], k), anchor="ms"); yy += 36
            if i in sh.get("strike", []):
                s = ramp(t, ts_strike + 0.25 * sh["strike"].index(i), 0.3)
                if s > 0:
                    w = fy.getlength(it["y"]) / 2 + 10
                    d.line([x - w, Y - 66, x - w + 2 * w * s, Y - 66], fill=C["red"], width=6)
        return img


class ShareCols(G):
    """Stacked % columns with a dashed cap line."""

    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        cols = sh["cols"]; n = len(cols)
        base, top = 880, 330
        hp = (base - top) / 100
        slot = 1000 / n; cw = min(260, slot * 0.6)
        x_start = 260
        d.line([x_start - 40, base, x_start + 1000 + 20, base], fill=mix(C["paper"], (190, 186, 178), ramp(t, 0.1)), width=3)
        prev = 0.3
        for i, c in enumerate(cols):
            ti = self.T(c.get("mark"), prev + 0.9); prev = ti
            k = ease((t - ti) / 0.9)
            x0 = x_start + i * slot + (slot - cw) / 2
            yb = base
            tot = 0
            for v, col, lab in c["segs"]:
                h = v * hp * k
                if h >= 1:
                    d.rectangle([x0, yb - h, x0 + cw, yb - 1], fill=C[col])
                if k > 0.9 and lab:
                    d.text((x0 + cw / 2, yb - h / 2 + 12), lab, font=F("label", 30), fill=mix(C[col], C["navy"] if col == "saffron" else C["white"], ramp(t, ti + 0.8)), anchor="ms")
                yb -= h; tot += v
                if col != "saffron":
                    pass
            if k > 0:
                big = c.get("top", f"{c['segs'][0][0]:g}%")
                d.text((x0 + cw / 2, base - c["segs"][0][0] * hp * k - 22) if len(c["segs"]) == 1 else (x0 + cw / 2, yb - 22),
                       big, font=F("headline", 60), fill=mix(C["paper"], C["ink"], ramp(t, ti, 0.4)), anchor="ms")
            d.text((x0 + cw / 2, 935), c["label"], font=F("label", 34), fill=mix(C["paper"], C["ink"], ramp(t, 0.3)), anchor="ms")
        cap = sh.get("cap")
        if cap:
            kc = ramp(t, self.T(sh.get("cap_mark"), 0.6), 0.6)
            y = base - cap * hp
            x = x_start - 40
            while x < x_start - 40 + (1060) * kc:
                d.line([x, y, x + 18, y], fill=C["red"], width=4); x += 30
            fade_text(d, (x_start + 1040, y + 12), f"{cap}% cap per app", F("label", 32), C["red"], C["paper"], kc)
        lx = 1360
        for i, (col, lab) in enumerate(sh.get("legend", [])):
            y = 420 + i * 60; a = ramp(t, 0.4)
            d.rectangle([lx, y - 28, lx + 28, y], fill=mix(C["paper"], C[col], a))
            d.text((lx + 44, y), lab, font=F("label", 32), fill=mix(C["paper"], C["ink"], a), anchor="ls")
        return img


class Meter(G):
    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        X0, X1, Y, Hh = 260, 1660, 560, 80
        a = ramp(t, 0.1)
        d.rounded_rectangle([X0, Y, X1, Y + Hh], radius=40, fill=mix(C["paper"], C["line"], a))
        tv = self.T(sh.get("value_mark"), 0.5)
        k = ease((t - tv) / 1.2)
        if k > 0:
            xe = X0 + (X1 - X0) * sh["value"] / 100 * k
            d.rounded_rectangle([X0, Y, max(X0 + 80, xe), Y + Hh], radius=40, fill=C["saffron"])
            d.text((xe, Y - 40), f"~{sh['value'] * k:.0f}%", font=F("headline", 90), fill=C["ink"], anchor="ms")
            d.text((xe, Y + Hh + 60), sh["value_label"], font=F("label", 32), fill=mix(C["paper"], C["grey"], k), anchor="ms")
        for v in (0, 25, 50, 75, 100):
            x = X0 + (X1 - X0) * v / 100
            d.text((x, Y + Hh + 130), f"{v}%", font=F("subhead", 28), fill=mix(C["paper"], C["grey"], a), anchor="ms")
        tc = self.T(sh.get("cap_mark"), 1.5)
        kc = ramp(t, tc, 0.4)
        if kc > 0:
            x = X0 + (X1 - X0) * sh["cap"] / 100
            d.line([x, Y - 60, x, Y + Hh + 20], fill=mix(C["paper"], C["red"], kc), width=6)
            fade_text(d, (x - 14, Y - 76), f"{sh['cap']}% cap", F("headline", 48), C["red"], C["paper"], kc, anchor="rs")
        return img


class Stats(G):
    """Big numbers side by side. items: [{v, label, sub, color, mark}]; optional footnote."""

    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        items = sh["items"]; n = len(items)
        slot = 1600 / n
        prev = 0.3
        fv = F("headline", 150 if n == 1 else 120)
        for i, it in enumerate(items):
            ti = self.T(it.get("mark"), prev + 0.6); prev = ti
            a = ramp(t, ti, 0.45)
            x = 160 + i * slot + (slot / 2 if n == 1 else 0)
            anc = "ms" if n == 1 else "ls"
            fade_text(d, (x, 600), it["v"], fv, C[it.get("color", "saffron")], C["paper"], a, rise=30, anchor=anc)
            fade_text(d, (x, 670), it["label"], F("label", 38), C["ink"], C["paper"], a, anchor=anc)
            if it.get("sub"):
                fade_text(d, (x, 725), it["sub"], F("subhead", 36), C[it.get("sub_color", "grey")], C["paper"], ramp(t, ti + 0.2), anchor=anc)
        if sh.get("footnote"):
            tf = self.T(sh.get("footnote_mark"), prev + 1.0)
            for i, ln in enumerate(wrap(sh["footnote"], F("subhead", 40), 1600)):
                fade_text(d, (160, 860 + i * 52), ln, F("subhead", 40), C["grey"], C["paper"], ramp(t, tf))
        return img


class Table(G):
    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        cx = [880, 1420]
        a = ramp(t, 0.2)
        for x, h in zip(cx, sh["cols"]):
            d.text((x, 340), h, font=F("headline", 56), fill=mix(C["paper"], C["ink"], a), anchor="ms")
        d.line([160, 375, 1760, 375], fill=mix(C["paper"], C["ink"], a), width=3)
        prev = 0.4
        for i, row in enumerate(sh["rows"]):
            ti = self.T(row.get("mark"), prev + 0.7); prev = ti
            k = ramp(t, ti, 0.4)
            y = 500 + i * 160
            fade_text(d, (160, y), row["label"], F("label", 38), C["grey"], C["paper"], k)
            for j, (x, cell) in enumerate(zip(cx, row["cells"])):
                txt, col = (cell, "ink") if isinstance(cell, str) else cell
                fade_text(d, (x, y), txt, F("headline", 60), C[col], C["paper"], ramp(t, ti + 0.15 * j, 0.4), anchor="ms")
            d.line([160, y + 50, 1760, y + 50], fill=mix(C["paper"], C["line"], k), width=2)
        return img


class Network(G):
    """Dots join over time and pull toward two hubs."""

    def __init__(self, *a):
        super().__init__(*a)
        rnd = random.Random(42)
        self.dots = []
        for i in range(150):
            x, y = rnd.uniform(240, 1680), rnd.uniform(320, 960)
            self.dots.append((x, y, rnd.random()))
        self.hubs = [(760, 640), (1160, 640)]

    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        span = max(1.0, self.dur * 0.75)
        cnt = [0, 0]
        for (x, y, r) in self.dots:
            ti = 0.4 + r * span
            k = ramp(t, ti, 0.5)
            if k <= 0:
                continue
            h = 0 if x < 960 else 1
            hx, hy = self.hubs[h]
            pull = 0.35 * ease((t - ti) / 4)
            px, py = x + (hx - x) * pull, y + (hy - y) * pull
            d.line([px, py, hx, hy], fill=mix(C["paper"], C["line"], k), width=2)
            cnt[h] += 1
        for (x, y, r) in self.dots:
            ti = 0.4 + r * span
            k = ramp(t, ti, 0.5)
            if k <= 0:
                continue
            h = 0 if x < 960 else 1
            hx, hy = self.hubs[h]
            pull = 0.35 * ease((t - ti) / 4)
            px, py = x + (hx - x) * pull, y + (hy - y) * pull
            d.ellipse([px - 7, py - 7, px + 7, py + 7], fill=mix(C["paper"], C["grey"], k))
        for i, (hx, hy) in enumerate(self.hubs):
            r = 40 + cnt[i] * 0.7
            d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=C["saffron"] if i == 0 else C["navy"])
            if sh.get("hubs"):
                d.text((hx, hy + r + 46), sh["hubs"][i], font=F("headline", 40), fill=C["ink"], anchor="ms")
        return img


class Scenarios(G):
    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        cards = sh["cards"]; n = len(cards)
        gap = 50; cw = (1600 - gap * (n - 1)) / n
        prev = 0.3
        times = []
        for c in cards:
            prev = self.T(c.get("mark"), prev + 1.0); times.append(prev)
        cur = sum(1 for tt in times if t >= tt) - 1
        for i, c in enumerate(cards):
            k = ramp(t, times[i], 0.45)
            if k <= 0:
                continue
            x0 = 160 + i * (cw + gap); y0 = 290 + (1 - k) * 30
            on = i == cur
            d.rounded_rectangle([x0, y0, x0 + cw, y0 + 640], radius=24, fill=mix(C["paper"], C["white"], k),
                                outline=mix(C["paper"], C["saffron"] if on else C["line"], k), width=5 if on else 3)
            d.text((x0 + 44, y0 + 150), c["letter"], font=F("headline", 130), fill=mix(C["white"], C["saffron_ink"] if on else C["grey"], k), anchor="ls")
            yy = y0 + 240
            for ln in wrap(c["title"], F("headline", 46), cw - 88):
                d.text((x0 + 44, yy), ln, font=F("headline", 46), fill=mix(C["white"], C["ink"], k), anchor="ls"); yy += 56
            yy += 20
            for ln in wrap(c["body"], F("subhead", 32), cw - 88):
                d.text((x0 + 44, yy), ln, font=F("subhead", 32), fill=mix(C["white"], C["grey"], k), anchor="ls"); yy += 42
            if c.get("tag"):
                tf = F("label", 28); tw = tf.getlength(c["tag"])
                d.rounded_rectangle([x0 + 44, y0 + 566, x0 + 44 + tw + 40, y0 + 616], radius=25, fill=mix(C["white"], C["navy"], k))
                d.text((x0 + 64, y0 + 601), c["tag"], font=tf, fill=mix(C["white"], C["white"], k), anchor="ls")
        return img


class Calc(G):
    def frame(self, t):
        sh = self.sh
        img = Image.new("RGB", (W, H), C["paper"]); d = ImageDraw.Draw(img)
        header(d, sh, t)
        prev = 0.3
        for i, ln in enumerate(sh["lines"]):
            ti = self.T(ln.get("mark"), prev + 0.8); prev = ti
            y = 470 + i * 170
            f = F("headline", 84)
            a = ramp(t, ti, 0.4)
            fade_text(d, (160, y), ln["calc"], f, C["ink"], C["paper"], a)
            x = 160 + f.getlength(ln["calc"]) + 30
            ta = ti + ln.get("delay", 0.6)
            if ln.get("result"):
                highlight(d, x, y, ln["result"], f, ramp(t, ta + 0.2, 0.5))
                fade_text(d, (x, y), ln["result"], f, C["saffron"] if not ln.get("strike") else C["grey"], C["paper"], ramp(t, ta))
                if ln.get("strike"):
                    s = ramp(t, ta + 0.6, 0.3)
                    if s > 0:
                        w = f.getlength(ln["result"])
                        d.line([x, y - 28, x + w * s, y - 28], fill=C["red"], width=7)
                    x2 = x + f.getlength(ln["result"]) + 40
                    fade_text(d, (x2, y), ln["strike"], f, C["saffron"], C["paper"], ramp(t, ta + 0.9))
        return img


class EndScreen(G):
    def __init__(self, *a):
        super().__init__(*a)
        self.bg = qr_texture(Image.new("RGB", (W, H), C["navy"]), 9)

    def frame(self, t):
        sh = self.sh; nv = C["navy"]
        img = self.bg.copy(); d = ImageDraw.Draw(img)
        a = ramp(t, 0.1, 0.5)
        fade_text(d, (160, 300), sh.get("title", "Thanks for watching"), F("headline", 80), C["white"], nv, a)
        fade_text(d, (160, 360), sh.get("note", "This video is not investment advice."), F("subhead", 36), C["navy_text"], nv, a)
        k = ramp(t, self.T(sh.get("subscribe_mark"), 0.8), 0.4)
        if k > 0:
            d.rounded_rectangle([160, 470, 700, 590], radius=60, fill=mix(nv, C["red"], k))
            d.text((430, 548), "SUBSCRIBE", font=F("headline", 56), fill=mix(nv, C["white"], k), anchor="ms")
        x0, y0, w = 960, 330, 800
        d.rounded_rectangle([x0, y0, x0 + w, y0 + w * 9 / 16], radius=20, outline=mix(nv, C["navy_dim"], a), width=4)
        d.text((x0 + w / 2, y0 + w * 9 / 32 + 14), "Next video", font=F("label", 40), fill=mix(nv, C["navy_text"], a), anchor="ms")
        return img


# ---------------------------------------------------------------- brand (brands/<key>/brand.json, config "brand")
BRAND, BRAND_DIR, _BIMG = None, None, {}


def use_brand(key):
    global BRAND, BRAND_DIR
    if not key:
        return
    BRAND_DIR = ROOT / "brands" / key
    BRAND = json.loads((BRAND_DIR / "brand.json").read_text(encoding="utf-8"))
    print(f"brand: {BRAND['name']}")


def bimg(name, h=None, w=None):
    """Brand artwork (RGBA), scaled to height h or width w; cached."""
    k = (name, h, w)
    if k not in _BIMG:
        im = Image.open(BRAND_DIR / BRAND["assets"][name]).convert("RGBA")
        if h or w:
            s = h / im.height if h else w / im.width
            im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
        _BIMG[k] = im
    return _BIMG[k]


def paste(img, art, x, y, alpha=1.0, scale=1.0, anchor="lt"):
    """Paste RGBA art with opacity and scale; anchor 'lt' (left-top) or 'mm' (centre)."""
    if alpha <= 0 or scale <= 0.01:
        return
    if scale != 1.0:
        art = art.resize((max(1, round(art.width * scale)), max(1, round(art.height * scale))), Image.LANCZOS)
    if alpha < 1.0:
        art = art.copy(); art.putalpha(art.getchannel("A").point(lambda v: int(v * alpha)))
    if anchor == "mm":
        x, y = x - art.width / 2, y - art.height / 2
    img.paste(art, (round(x), round(y)), art)


def pop(t, t0, d=0.5):
    """0 -> 1 with a small overshoot (back-out easing)."""
    x = clamp((t - t0) / d)
    s = 1.70158
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2 if x > 0 else 0.0


class BrandIntro(G):
    """3-4 s channel sting on brand yellow: bubble pops, wordmark slides, tagline, 'pata hai?', fade to navy."""

    def frame(self, t):
        Y, N = tuple(BRAND["colors"]["yellow"]), tuple(BRAND["colors"]["navy"])
        img = Image.new("RGB", (W, H), Y)
        bub, wm, tag, so = bimg("logo_bubble", h=300), bimg("wordmark", w=900), bimg("tagline", w=880), bimg("signoff", h=78)
        x0 = (W - (bub.width + 60 + wm.width)) / 2
        paste(img, bub, x0 + bub.width / 2, 520, scale=pop(t, 0.05, 0.55), anchor="mm")
        k = ease(clamp((t - 0.35) / 0.5))
        paste(img, wm, x0 + bub.width + 60 + (1 - k) * 120, 395, alpha=k)
        paste(img, tag, x0 + bub.width + 64, 520, alpha=ramp(t, 0.9, 0.4))
        paste(img, so, x0 + bub.width + 64, 600, alpha=ramp(t, 1.45, 0.3), scale=0.9 + 0.1 * pop(t, 1.45, 0.4))
        f = ramp(t, self.dur - 0.45, 0.45)
        return Image.blend(img, Image.new("RGB", (W, H), C["navy"]), f) if f > 0 else img


class BrandEnd(G):
    """End card from the brand sheet: Chai Paper, logo, 'Now you know your desh.', 'follow for the next one ->' (Masala),
    navy Subscribe pill. Right side: faint slots where YouTube's end-screen elements (subscribe + video) are placed."""

    def frame(self, t):
        sh, b = self.sh, BRAND["longform"]["end_screen"]
        Y, N, CR = (tuple(BRAND["colors"][k]) for k in ("yellow", "navy", "cream"))
        img = Image.new("RGB", (W, H), CR); d = ImageDraw.Draw(img)
        a = ramp(t, 0.1, 0.5)
        paste(img, bimg("logo_bubble", h=170), 140, 120, scale=pop(t, 0.05, 0.5))
        paste(img, bimg("endcard_title", w=640), 140, 340, alpha=ramp(t, 0.25, 0.45))
        paste(img, bimg("follow_next", w=520), 144, 545, alpha=ramp(t, 0.6, 0.4))
        if sh.get("note"):
            fade_text(d, (140, 1010), sh["note"], F("subhead", 28), C["grey"], CR, ramp(t, 0.4, 0.5))
        k = ramp(t, self.T(sh.get("subscribe_mark"), 0.8), 0.4)
        if k > 0:
            d.rounded_rectangle([140, 660, 640, 760], radius=50, fill=mix(CR, N, k))
            d.text((390, 727), "SUBSCRIBE", font=F("headline", 46), fill=mix(CR, Y, k), anchor="ms")
            d.text((140, 820), b["cta"], font=F("subhead", 32), fill=mix(CR, N, k))
            d.text((140, 865), BRAND["handle"], font=F("label", 32), fill=mix(CR, N, k))
        ga = a * 0.25   # placeholders for YouTube's end-screen elements (added in YouTube Studio)
        cx, cy, r = 1190, 330, 150
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=mix(CR, N, ga), width=5)
        x0, y0, w = 1000, 560, 760
        d.rounded_rectangle([x0, y0, x0 + w, y0 + w * 9 / 16], radius=18, outline=mix(CR, N, ga), width=5)
        return img


def sub_pop_frames(dur, fps=FPS):
    """RGBA lower-third: navy pill with the logo, 'Subscribe' + handle; slides up, holds, slides down."""
    b = BRAND["longform"]["subscribe_pop"]
    Y, N, CR = tuple(BRAND["colors"]["yellow"]), tuple(BRAND["colors"]["navy"]), tuple(BRAND["colors"]["cream"])
    pw, ph = 600, 132
    logo = bimg("logo_bubble_inverse", h=88)
    frames = []
    for i in range(round(dur * fps)):
        t = i / fps
        im = Image.new("RGBA", (pw + 40, ph + 40), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        k_in, k_out = pop(t, 0.0, 0.45), ease(clamp((t - (dur - 0.4)) / 0.4))
        dy = (1 - k_in) * 140 + k_out * 140
        al = clamp(k_in * 1.2) * (1 - k_out)
        if al > 0:
            layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
            ld.rounded_rectangle([20, 20 + dy, 20 + pw, 20 + ph + dy], radius=ph // 2, fill=N + (255,))
            layer.paste(logo, (44, round(38 + dy)), logo)
            ld.text((44 + logo.width + 24, 20 + ph / 2 + dy - 6), b["text"], font=F("headline", 50), fill=Y + (255,), anchor="ls")
            ld.text((44 + logo.width + 26, 20 + ph / 2 + dy + 40), b["sub"], font=F("label", 30), fill=CR + (255,), anchor="ls")
            layer.putalpha(layer.getchannel("A").point(lambda v: int(v * al)))
            im = Image.alpha_composite(im, layer)
        frames.append(im)
    return frames


GRAPHICS = {"big_number": BigNumber, "counter": Counter, "bars": Bars, "deadline": Deadline,
            "donut": Donut, "fact_card": FactCard, "questions": Questions, "chapter": Chapter, "text": Text,
            "line": Line, "flow": Flow, "loop": Loop, "funnel": Funnel, "tree": Tree, "timeline": Timeline,
            "share_cols": ShareCols, "meter": Meter, "stats": Stats, "table": Table, "network": Network,
            "scenarios": Scenarios, "calc": Calc, "end": EndScreen, "brand_intro": BrandIntro}


def shot_marks(sh, clock, idx, t0):
    """Pilot shot types keep explicit marks; newer types resolve phrases via g.T()."""
    rel = lambda p: clock.t(p, idx) - t0
    ty = sh["type"]
    m = {}
    if ty == "big_number":
        for i, (p, _) in enumerate(sh["lines"]):
            m[f"line{i}"] = rel(p)
    elif ty == "counter":
        for i, s in enumerate(sh["stats"]):
            m[f"stat{i}"] = rel(s[0])
    elif ty == "bars" and "gap" in sh and all(b.get("mark") for b in sh["bars"]):
        for i, b in enumerate(sh["bars"]):
            m[f"bar{i}"] = rel(b["mark"]) + b.get("offset", 0)
        m["gap"] = m[f"bar{len(sh['bars']) - 1}"] + 1.6
    elif ty == "deadline":
        m["rule"] = rel(sh["rule_mark"])
    elif ty == "donut":
        m["share"] = rel(sh["share_mark"]) - 0.2
        m["note"] = rel(sh["note_mark"])
    elif ty == "questions":
        for i, (p, _) in enumerate(sh["items"]):
            m[f"q{i}"] = rel(p)
        m["go"] = rel(sh["go_mark"])
    return m


def render_graphic(g, nframes, dst):
    p = subprocess.Popen([FFMPEG, "-nostdin", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", *ENC, str(dst)], stdin=subprocess.PIPE)
    for i in range(nframes):
        p.stdin.write(g.frame(i / FPS).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed on graphic shot")


# ---------------------------------------------------------------- audio
def chime(sr=48000):
    out = np.zeros(int(sr * 0.9))
    for f0, start in ((1318.5, 0.0), (1975.5, 0.12)):
        n = np.arange(int(sr * 0.75)) / sr
        tone = (np.sin(2 * np.pi * f0 * n) + 0.25 * np.sin(2 * np.pi * 2 * f0 * n)) * np.exp(-n * 6.5)
        tone *= np.minimum(1, n / 0.004)
        i = int(start * sr)
        out[i:i + len(tone)] += tone[: len(out) - i]
    return out / np.abs(out).max() * 0.18


# ---------------------------------------------------------------- music
KIT = ROOT / "assets" / "sound"   # shared sound kit: kit.json + sfx/ beds/ ambience/ (see longform/soundkit.py)


def kit_item(key):
    """'curious' -> that bed's default (kit.json default_beds); 'BED_curious_2' or 'SFX_ding_v1' -> that item."""
    kit = json.loads((KIT / "kit.json").read_text(encoding="utf-8"))
    name = kit.get("default_beds", {}).get(key, key)
    for x in kit["items"]:
        if x["name"] == name:
            return KIT / x["file"]
    sys.exit(f"sound {key!r} not in assets/sound/kit.json (beds: {', '.join(kit.get('default_beds', {}))})")


def load_track(key, sr=48000):
    src = kit_item(key)
    if not src.exists():
        sys.exit(f"sound file missing: {src}")
    wav = OUT / "cache" / "music" / f"{src.stem}.wav"
    if not wav.exists() or wav.stat().st_mtime < src.stat().st_mtime:
        wav.parent.mkdir(parents=True, exist_ok=True)
        run([FFMPEG, "-nostdin", "-y", "-i", str(src), "-ac", "1", "-ar", str(sr), str(wav)])
    a, _ = sf.read(wav)
    return a


def loop_to(tr, n, sr=48000):
    """Repeat a track to n samples with a 1 s crossfade at each seam."""
    if len(tr) >= n:
        return tr[:n].copy()
    xf = int(1.0 * sr); out = tr.copy()
    while len(out) < n:
        f = np.linspace(0, 1, xf)
        out[-xf:] = out[-xf:] * (1 - f) + tr[:xf] * f
        out = np.concatenate([out, tr[xf:]])
    return out[:n]


def music_bed(cues, total, sr=48000, xfade=2.5):
    """cues: [(sample, mood or None)] sorted. Each mood plays until the next cue; moods crossfade."""
    bed = np.zeros(total)
    xf = int(xfade * sr)
    rms_target = 0.1
    for i, (start, key) in enumerate(cues):
        end = cues[i + 1][0] if i + 1 < len(cues) else total
        if not key or end <= start:
            continue
        a = max(0, start - xf // 2)
        b = min(total, end + xf // 2)
        tr = load_track(key, sr)
        tr = tr / (np.sqrt(np.mean(tr ** 2)) + 1e-9) * rms_target
        seg = loop_to(tr, b - a, sr)
        env = np.ones(len(seg))
        k = min(xf, len(seg) // 2)
        if a > 0:
            env[:k] = np.linspace(0, 1, k)
        if b < total:
            env[-k:] = np.linspace(1, 0, k)
        bed[a:b] += seg * env
    return bed


def moving_avg(x, n):
    """Centred moving average via cumulative sum (O(N); np.convolve is O(N*n) and far too slow here)."""
    n = max(1, int(n))
    c = np.cumsum(np.pad(x, (n // 2 + 1, n - n // 2), mode="edge"))
    return (c[n:] - c[:-n])[: len(x)] / n


def duck_mix(voice, bed, sr=48000, level_db=-15.0, duck_db=-8.0):
    """Music sits level_db below the voice's speaking level, and a further duck_db while the voice speaks."""
    if not bed.any():
        return voice
    win = int(0.05 * sr)
    env = np.sqrt(np.maximum(moving_avg(voice ** 2, win), 0))
    speaking = env > 0.02
    v_rms = np.sqrt(np.mean(voice[speaking] ** 2)) if speaking.any() else 0.1
    target = np.where(speaking, 10 ** (duck_db / 20), 1.0)
    sm = int(0.35 * sr)
    gain = moving_avg(target, sm)
    base = v_rms * 10 ** (level_db / 20) / 0.1   # bed RMS is 0.1
    return voice + bed * base * gain


def section_audio(sec, voice_wav, nframes, sr=48000):
    v, vsr = sf.read(voice_wav)
    assert vsr == sr
    n = round(nframes / FPS * sr)
    a = np.zeros(n + sr)
    i = int(sec["lead_in"] * sr)
    a[i:i + len(v)] += v
    if "chime_at" in sec:
        ch = chime(sr); j = int(sec["chime_at"] * sr)
        a[j:j + len(ch)] += ch
    return a[:n]


# ---------------------------------------------------------------- build
class FakeClockAlign(dict):
    pass


def fake_alignment(text, cps=15.0):
    return {"characters": list(text), "character_start_times_seconds": [i / cps for i in range(len(text))],
            "character_end_times_seconds": [(i + 1) / cps for i in range(len(text))]}


def build_section(sec, out, stock, mode, reuse_voice, prefix, reuse_render=False):
    """mode: 'build' | 'stills' | 'dry' (dry = fake timings, no API calls)."""
    out.mkdir(parents=True, exist_ok=True); (out / "shots").mkdir(exist_ok=True)
    if mode == "dry":
        align, voice_wav = fake_alignment(sec["narration"]), None
    else:
        align, voice_wav = make_voice(sec, out, reuse_voice)
    clock = Clock(sec["narration"], align, sec["lead_in"])
    total = clock.end() + sec["tail"]
    shots = sec["shots"]
    idxs = [clock.find(s["at"]) for s in shots]
    starts = [0.0] + [clock.t(s["at"]) - 0.12 for s in shots[1:]]
    ends = starts[1:] + [total]
    frames = [round(e * FPS) - round(s * FPS) for s, e in zip(starts, ends)]
    credits, clips, thumbs = [], [], []
    for k, sh in enumerate(shots):
        dur = frames[k] / FPS
        dst = out / "shots" / f"{k:02d}_{sh['type']}.mp4"
        print(f"{prefix} shot {k:02d} {sh['type']:<10} {starts[k]:7.2f}s {dur:6.2f}s", flush=True)
        if dur < 1.0:
            print(f"   WARNING: shot shorter than 1s")
        if sh["type"] in ("broll", "montage"):
            groups = [sh["queries"]] if sh["type"] == "broll" else sh["queries"]
            n = len(groups)
            sub = [round(frames[k] * (i + 1) / n) - round(frames[k] * i / n) for i in range(n)]
            for i, qs in enumerate(groups):
                if mode == "dry":
                    thumbs.append((f"{prefix}{k:02d} broll: {qs[0]}", Image.new("RGB", (W, H), (90, 90, 90)))); continue
                src, meta = stock.get(qs, sub[i] / FPS)
                credits.append(meta)
                pdst = dst.with_name(f"{dst.stem}_{i}.mp4")
                if mode == "build" and reuse_render and clip_ok(pdst, sub[i]):
                    clips.append(pdst)
                elif mode == "build":
                    render_broll(src, sub[i] / FPS, pdst, seed=hash(prefix) % 97 + k * 10 + i, overlay=sh.get("overlay"))
                    clips.append(pdst)
                else:
                    tp = out / "shots" / f"{k:02d}_{i}.jpg"
                    run([FFMPEG, "-nostdin", "-y", "-ss", "1.5", "-i", str(src), "-frames:v", "1", "-vf",
                         f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", str(tp)])
                    thumbs.append((f"{prefix}{k:02d} {sh['type']} {i}: {meta['query']}", Image.open(tp).convert("RGB")))
        else:
            cls = BrandEnd if (sh["type"] == "end" and BRAND) else GRAPHICS[sh["type"]]
            g = cls(sh, shot_marks(sh, clock, idxs[k], starts[k]), dur)
            g._rel = (lambda idx, t0: (lambda self_p: clock.t(self_p, idx) - t0))(idxs[k], starts[k])
            g._rel = g._rel  # instance attribute: called as g._rel(phrase)
            if mode == "build" and reuse_render and clip_ok(dst, frames[k]):
                clips.append(dst)
            elif mode == "build":
                render_graphic(g, frames[k], dst)
                clips.append(dst)
            else:
                thumbs.append((f"{prefix}{k:02d} {sh['type']}", g.frame(dur - 0.1)))
    audio = None if mode != "build" else section_audio(sec, voice_wav, sum(frames))
    sr = 48000
    cues = [(0, sec.get("music"))] + [(int(clock.t(c["at"]) * sr), c["mood"]) for c in sec.get("music_cues", [])]
    spans = [(round(s_ * FPS), round(s_ * FPS) + f_, sh["type"]) for s_, f_, sh in zip(starts, frames, shots)]
    sfx = [(int((clock.t(x["at"]) + x.get("offset", 0)) * sr), x["sound"], x.get("db", -6.0)) for x in sec.get("sfx", [])]
    if sec.get("auto_sfx", True) and BRAND:
        for (s0, _, ty) in spans:
            if ty == "chapter":
                sfx.append((int(s0 / FPS * sr), "STING_chapter_v1", -9.0))
    return clips, audio, thumbs, credits, sum(frames), cues, spans, sfx


def build_intro(sec, out, mode, reuse_render):
    """Brand intro section: no narration; sting sound; music silent underneath."""
    out.mkdir(parents=True, exist_ok=True)
    dur = sec.get("duration", BRAND["longform"]["intro"]["duration"])
    nf = round(dur * FPS)
    g = BrandIntro({"type": "brand_intro"}, {}, nf / FPS)
    dst = out / "brand_intro.mp4"
    clips, thumbs = [], []
    if mode == "build":
        if not (reuse_render and clip_ok(dst, nf)):
            render_graphic(g, nf, dst)
        clips.append(dst)
    else:
        thumbs.append(("intro", g.frame(1.9)))
    sr = 48000
    snd = sec.get("sound", BRAND["longform"]["intro"]["sound"])
    return (clips, np.zeros(round(nf / FPS * sr)) if mode == "build" else None, thumbs, [], nf,
            [(0, None)], [(0, nf, "brand_intro")], [(int(0.05 * sr), snd, -4.0)])


def contact_sheet(thumbs, path):
    cols, tw, th = 5, 384, 216
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * tw, rows * (th + 26)), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for i, (lab, im) in enumerate(thumbs):
        x, y = (i % cols) * tw, (i // cols) * (th + 26)
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + 5, y + th + 4), lab[:52], font=F("label", 15), fill=(230, 230, 230))
    sheet.save(path, quality=85)
    print(f"sheet: {path}")


def subscribe_pop_time(spans, total_frames):
    """First footage shot (>= 6 s) starting after a third of the video: the pop sits over b-roll, not over a chart."""
    for a, b, ty in spans:
        if ty in ("broll", "montage") and a >= total_frames / 3 and (b - a) >= 6 * FPS:
            return round(a / FPS + 0.8, 2)
    return None


def mix_sfx(mixd, events, sr=48000):
    """events: [(sample, kit sound name, gain dB)]; SFX are added after ducking so they are never ducked."""
    for j, snd, db in events:
        x = load_track(snd, sr) * 10 ** (db / 20)
        if j < len(mixd):
            n = min(len(x), len(mixd) - j)
            mixd[j:j + n] += x[:n]
    if events:
        print(f"sfx: {len(events)} placed")
    return mixd


def brand_overlay(out, video, spans, pop_t):
    """Corner watermark (hidden on chapter cards, intro and end screen) + subscribe lower-third. Re-encodes once."""
    wc = BRAND["longform"]["watermark"]
    wm = bimg("logo_bubble", h=wc["height"]).copy()
    wm.putalpha(wm.getchannel("A").point(lambda v: int(v * wc["opacity"])))
    wm_p = out / "brand_wm.png"; wm.save(wm_p)
    hide = [(a / FPS, b / FPS) for a, b, ty in spans if ty in wc["hide_on"]]
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in hide) or "0"
    inputs = [FFMPEG, "-nostdin", "-y", "-loglevel", "error", "-i", str(video), "-loop", "1", "-i", str(wm_p)]
    fc = f"[1:v]format=rgba[wm];[0:v][wm]overlay=W-w-44:H-h-36:shortest=1:enable='not({expr})'[v1]"
    last = "[v1]"
    if pop_t is not None:
        frames = sub_pop_frames(BRAND["longform"]["subscribe_pop"]["duration"])
        pop_p = out / "brand_subpop.mov"
        p = subprocess.Popen([FFMPEG, "-nostdin", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                              "-s", f"{frames[0].width}x{frames[0].height}", "-r", str(FPS), "-i", "-",
                              "-c:v", "qtrle", str(pop_p)], stdin=subprocess.PIPE)
        for fr in frames:
            p.stdin.write(fr.tobytes())
        p.stdin.close(); p.wait()
        inputs += ["-itsoffset", f"{pop_t:.3f}", "-i", str(pop_p)]
        fc += ";[2:v]format=rgba[p];[v1][p]overlay=60:H-h-60:eof_action=pass[v2]"
        last = "[v2]"
    dst = out / "video_branded.mp4"
    print(f"brand overlay: watermark hidden on {len(hide)} shots, subscribe pop at {pop_t}s; re-encoding ...", flush=True)
    run(inputs + ["-filter_complex", fc, "-map", last, *ENC, "-an", str(dst)])
    return dst


def finish(out, slug, clips, audio, spans=None, pop_t=None, sr=48000):
    lst = out / "concat.txt"
    lst.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips), encoding="utf-8")
    video = out / "video_only.mp4"
    run([FFMPEG, "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(video)])
    if BRAND and spans:
        video = brand_overlay(out, video, spans, pop_t)
    wav = out / "mix.wav"
    fade = int(0.6 * sr); audio[-fade:] *= np.linspace(1, 0, fade)
    sf.write(wav, audio, sr)
    # loudnorm output hangs ffmpeg 9.1's AAC encoder here: measure, then gain + limiter
    meas = subprocess.run([FFMPEG, "-nostdin", "-hide_banner", "-i", str(wav), "-af", "loudnorm=print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True).stderr
    li = float(json.loads(meas[meas.rindex("{"):meas.rindex("}") + 1])["input_i"])
    m4a = out / "audio.m4a"
    run([FFMPEG, "-nostdin", "-y", "-i", str(wav), "-af", f"volume={-14 - li:.2f}dB,alimiter=limit=0.84:level=false",
         "-c:a", "aac", "-b:a", "192k", str(m4a)])
    final = out / f"{slug}.mp4"
    run([FFMPEG, "-nostdin", "-y", "-i", str(video), "-i", str(m4a), "-map", "0:v", "-map", "1:a", "-c", "copy",
         "-movflags", "+faststart", str(final)])
    print(f"done: {final}  {probe_dur(final):.1f}s  {final.stat().st_size / 1e6:.1f} MB")
    return final


def build(cfg_path, mode, reuse_voice, only=None, reuse_render=False):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    use_voice(cfg.get("voice"))
    use_brand(cfg.get("brand"))
    sections = cfg.get("sections") or [cfg]
    out = OUT / cfg["slug"]; out.mkdir(parents=True, exist_ok=True)
    stock = Stock(OUT / "cache" / "broll")
    clips, audio, thumbs, credits, music_cues = [], [], [], [], []
    spans_all, sfx_all = [], []
    t_acc = 0
    narrated = [x for x in sections if x.get("type") != "brand_intro"]   # folder numbers ignore the intro,
    for si, sec in enumerate(sections):                                   # so adding one never re-voices
        name = sec.get("name", f"s{si}")
        if sec.get("type") != "brand_intro":
            si = narrated.index(sec)
        if only and name not in only:
            continue
        if sec.get("type") == "brand_intro":
            if not BRAND:
                continue
            c, a, th, cr, nf, cues, spans, sfx = build_intro(sec, out / f"brand_{name}", mode, reuse_render)
        else:
            c, a, th, cr, nf, cues, spans, sfx = build_section(sec, out / f"{si:02d}_{name}", stock, mode, reuse_voice,
                                                                f"[{name}]", reuse_render)
        spans_all += [(t_acc + x, t_acc + y, ty) for x, y, ty in spans]
        sfx_all += [(round(t_acc / FPS * 48000) + j, snd, db) for j, snd, db in sfx]
        print(f"[{name}] {nf / FPS:.1f}s, starts at {int(t_acc / FPS // 60)}:{t_acc / FPS % 60:04.1f}")
        t_acc += nf
        clips += c; thumbs += th; credits += cr
        if a is not None:
            off = sum(len(x) for x in audio)
            music_cues += [(off + s_, k_) for s_, k_ in cues]
            audio.append(a)
    (out / "credits.json").write_text(json.dumps(credits, indent=1), encoding="utf-8")
    print(f"total {int(t_acc / FPS // 60)}:{t_acc / FPS % 60:04.1f}")
    if mode != "build":
        contact_sheet(thumbs, out / ("sheet_dry.jpg" if mode == "dry" else "sheet.jpg"))
        return
    voice = np.concatenate(audio)
    mcfg = cfg.get("music_mix", {})
    if any(k for _, k in music_cues) and not mcfg.get("off"):
        bed = music_bed(music_cues, len(voice), xfade=mcfg.get("xfade", 2.5))
        voice = duck_mix(voice, bed, level_db=mcfg.get("level_db", -15.0), duck_db=mcfg.get("duck_db", -8.0))
        print("music: " + ", ".join(f"{int(s_ / 48000 // 60)}:{s_ / 48000 % 60:04.1f} {k_}" for s_, k_ in music_cues if k_))
    pop_t = None
    if BRAND and cfg.get("subscribe_pop", {}) is not False:
        pop_t = cfg.get("subscribe_pop", {}).get("time") or subscribe_pop_time(spans_all, t_acc)
        if pop_t is not None:
            sfx_all.append((int((pop_t + 0.05) * 48000), BRAND["longform"]["subscribe_pop"]["sound"], -8.0))
    voice = mix_sfx(voice, sfx_all)
    finish(out, cfg["slug"], clips, voice, spans_all, pop_t)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?")
    ap.add_argument("--check-keys", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--dry", action="store_true", help="fake timings, no API calls, graphics sheet only")
    ap.add_argument("--reuse-voice", action="store_true")
    ap.add_argument("--only", nargs="*", help="section names")
    ap.add_argument("--reuse-render", action="store_true", help="keep shot clips that already exist")
    a = ap.parse_args()
    if a.check_keys:
        sys.exit(0 if check_keys() else 1)
    build(a.config, "dry" if a.dry else "stills" if a.stills else "build", a.reuse_voice, a.only, a.reuse_render)
