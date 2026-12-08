"""Reusable sound kit in assets/sound/ (manifest: assets/sound/kit.json).

  python longform/soundkit.py sfx [NAME ...]        generate SFX/stings with ElevenLabs Sound Effects (2 variants each)
  python longform/soundkit.py ambience              AMB_market from Freesound (CC0 only; needs FREESOUND_API_KEY)
  python longform/soundkit.py add NAME FILE --source URL --licence TEXT [--kind bed|amb|sfx]
                                                     add a downloaded file (e.g. an approved Pixabay Music bed)
  python longform/soundkit.py list

Every file is trimmed of leading/trailing silence and normalised:
  sfx/sting -> peak -1 dBFS; bed/amb -> -18 LUFS, and beds/ambience are made to loop cleanly.
Raw downloads/generations go to longform/out/cache/sound_raw (git-ignored).
"""
import argparse, json, os, subprocess, sys
from pathlib import Path

import numpy as np
import requests
import soundfile as sf
from dotenv import load_dotenv

LF = Path(__file__).resolve().parent
ROOT = LF.parent
KIT = ROOT / "assets" / "sound"
MANIFEST = KIT / "kit.json"
RAW = LF / "out" / "cache" / "sound_raw"
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(LF))
from build import FFMPEG, FFPROBE, run  # noqa: E402

SR = 48000

SFX = {
    "STING_chapter": ("Short cinematic orchestral sting for a documentary chapter title: low string swell rising into a soft timpani hit, dramatic but clean", 3.0),
    "SFX_whoosh": ("Fast clean whoosh for a graphic transition in a documentary, airy swish, no music", 0.8),
    "SFX_pop": ("Soft subtle user-interface pop for a number appearing on screen, short and clean", 0.5),
    "SFX_tick": ("Single crisp clock tick, clean and dry, for a timeline marker", 0.5),
    "SFX_boom": ("Deep cinematic boom impact with sub bass and a short tail, for a dramatic reveal", 2.0),
    "SFX_ding": ("Generic bright two-note success chime for a digital payment confirmation, pleasant and short, generic sound", 1.2),
    "SFX_paper": ("Sheet of paper sliding across a desk with a light rustle, document reveal", 1.2),
    "SFX_type": ("Short burst of typing on a laptop keyboard, about eight key presses, clean", 1.6),
}


def load_manifest():
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {"version": 1, "sample_rate": SR, "items": []}


def save_manifest(m):
    m["items"].sort(key=lambda x: x["name"])
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def upsert(m, item):
    m["items"] = [x for x in m["items"] if x["name"] != item["name"]] + [item]


def to_wav(src, dst, channels=2):
    run([FFMPEG, "-nostdin", "-y", "-i", str(src), "-ac", str(channels), "-ar", str(SR), str(dst)])


def trim_silence(a, thr_db=-50, pad=0.01):
    mono = np.abs(a).max(axis=1) if a.ndim > 1 else np.abs(a)
    thr = 10 ** (thr_db / 20)
    idx = np.where(mono > thr)[0]
    if not len(idx):
        return a
    s = max(0, idx[0] - int(pad * SR)); e = min(len(a), idx[-1] + int(pad * SR))
    out = a[s:e].copy()
    f = min(int(0.005 * SR), len(out) // 4)
    if f:
        ramp = np.linspace(0, 1, f)
        if out.ndim > 1:
            ramp = ramp[:, None]
        out[:f] *= ramp; out[-f:] *= ramp[::-1]
    return out


def peak_norm(a, db=-1.0):
    p = np.abs(a).max()
    return a if p == 0 else a / p * 10 ** (db / 20)


def lufs(path):
    r = subprocess.run([FFMPEG, "-nostdin", "-hide_banner", "-i", str(path), "-af", "loudnorm=print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(json.loads(r[r.rindex("{"):r.rindex("}") + 1])["input_i"])


def loud_norm(a, path_for_measure, target=-18.0):
    gain = 10 ** ((target - lufs(path_for_measure)) / 20)
    a = a * gain
    p = np.abs(a).max()
    if p > 0.89:   # keep true peak near -1 dBFS
        a = np.tanh(a / 0.89) * 0.89
    return a


def make_loop(a, xfade=2.0):
    """Crossfade the tail into the head so the file loops without a seam."""
    x = int(xfade * SR)
    if len(a) < 3 * x:
        return a
    f = np.linspace(0, 1, x)
    if a.ndim > 1:
        f = f[:, None]
    head = a[:x] * f + a[-x:] * (1 - f)
    return np.concatenate([head, a[x:-x]])


def bpm_estimate(a):
    mono = a.mean(axis=1) if a.ndim > 1 else a
    hop = 512
    n = len(mono) // hop
    env = np.sqrt((mono[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    on = np.maximum(np.diff(env), 0)
    on -= on.mean()
    ac = np.correlate(on, on, mode="full")[len(on) - 1:]
    fps = SR / hop
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 60)
    if hi >= len(ac):
        return None
    lag = lo + int(np.argmax(ac[lo:hi]))
    return round(60 * fps / lag)


def finish_file(raw, name, kind):
    """raw file -> assets/sound/<kind dir>/<name>.wav, processed. Returns (path, duration, bpm)."""
    sub = {"sfx": "sfx", "sting": "sfx", "bed": "beds", "amb": "ambience"}[kind]
    out = KIT / sub / f"{name}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = RAW / f"{name}_tmp.wav"
    to_wav(raw, tmp)
    a, _ = sf.read(tmp)
    a = trim_silence(a, -50 if kind in ("sfx", "sting") else -45)
    if kind in ("sfx", "sting"):
        a = peak_norm(a, -1.0)
        bpm = None
    else:
        sf.write(tmp, a, SR)
        a = loud_norm(a, tmp, -18.0)
        a = make_loop(a, 2.0 if kind == "bed" else 1.5)
        bpm = bpm_estimate(a) if kind == "bed" else None
    if kind in ("sfx", "sting"):
        sf.write(out, a, SR, subtype="PCM_16")
    else:   # long files: high-quality mp3 keeps the kit small enough to commit
        sf.write(tmp, a, SR, subtype="PCM_16")
        out = out.with_suffix(".mp3")
        run([FFMPEG, "-nostdin", "-y", "-i", str(tmp), "-c:a", "libmp3lame", "-b:a", "192k", str(out)])
    tmp.unlink(missing_ok=True)
    return out, round(len(a) / SR, 2), bpm


def cmd_sfx(names):
    key = os.environ.get("ELEVENLABS_API_KEY") or sys.exit("ELEVENLABS_API_KEY missing in .env")
    RAW.mkdir(parents=True, exist_ok=True)
    m = load_manifest()
    for name in names or SFX:
        desc, dur = SFX[name]
        for v in (1, 2):
            vname = f"{name}_v{v}"
            raw = RAW / f"{vname}.mp3"
            if not raw.exists():
                dur = max(0.5, dur)
                r = requests.post("https://api.elevenlabs.io/v1/sound-generation", headers={"xi-api-key": key},
                                  params={"output_format": "mp3_44100_128"},
                                  json={"text": desc, "duration_seconds": dur, "prompt_influence": 0.45}, timeout=180)
                if not r.ok:
                    sys.exit(f"{vname}: HTTP {r.status_code} {r.text[:300]}")
                raw.write_bytes(r.content)
            kind = "sting" if name.startswith("STING") else "sfx"
            out, d, bpm = finish_file(raw, vname, kind)
            upsert(m, {"name": vname, "group": name, "kind": kind, "file": out.relative_to(KIT).as_posix(),
                       "source": "ElevenLabs Sound Effects (generated)", "source_url": "https://elevenlabs.io/sound-effects",
                       "prompt": desc, "licence": "ElevenLabs Terms of Service: commercial use requires a paid plan at generation time",
                       "duration": d, "bpm": bpm})
            print(f"{vname:<20} {d:5.2f}s")
    save_manifest(m)


def cmd_ambience():
    key = os.environ.get("FREESOUND_API_KEY") or sys.exit("FREESOUND_API_KEY missing in .env (freesound.org/apiv2/apply)")
    RAW.mkdir(parents=True, exist_ok=True)
    q = {"query": "indian market street ambience", "filter": 'license:"Creative Commons 0" duration:[30 TO 600]',
         "fields": "id,name,url,license,duration,previews,username", "sort": "rating_desc", "page_size": 15, "token": key}
    r = requests.get("https://freesound.org/apiv2/search/text/", params=q, timeout=60)
    if not r.ok:
        sys.exit(f"Freesound: HTTP {r.status_code}")
    hits = [h for h in r.json().get("results", []) if "creativecommons.org/publicdomain/zero" in h["license"]]
    if not hits:
        sys.exit("Freesound: no CC0 results")
    for i, h in enumerate(hits[:5]):
        print(f"{i}: {h['name']} · {h['duration']:.0f}s · {h['url']}")
    h = hits[0]
    raw = RAW / f"freesound_{h['id']}.mp3"
    if not raw.exists():
        raw.write_bytes(requests.get(h["previews"]["preview-hq-mp3"], timeout=120).content)
    # take a 30 s stretch from the middle, then loop it
    a_tmp = RAW / "amb_cut.wav"
    start = max(0.0, h["duration"] / 2 - 16)
    run([FFMPEG, "-nostdin", "-y", "-ss", f"{start:.2f}", "-t", "32", "-i", str(raw), str(a_tmp)])
    out, d, _ = finish_file(a_tmp, "AMB_market", "amb")
    m = load_manifest()
    upsert(m, {"name": "AMB_market", "group": "AMB_market", "kind": "amb", "file": out.relative_to(KIT).as_posix(),
               "source": f"Freesound: {h['name']} by {h['username']}", "source_url": h["url"],
               "licence": "CC0 1.0", "duration": d, "bpm": None})
    save_manifest(m)
    print(f"AMB_market <- {h['url']} ({d}s)")


def cmd_add(name, file, source, licence, kind):
    out, d, bpm = finish_file(Path(file), name, kind)
    m = load_manifest()
    upsert(m, {"name": name, "group": name.rsplit("_", 1)[0] if name[-1].isdigit() else name, "kind": kind,
               "file": out.relative_to(KIT).as_posix(), "source": source.split("/")[2] if "//" in source else source,
               "source_url": source, "licence": licence, "duration": d, "bpm": bpm})
    save_manifest(m)
    print(f"{name}: {d}s, bpm {bpm}")


def cmd_list():
    m = load_manifest()
    tot = 0
    for x in m["items"]:
        p = KIT / x["file"]; sz = p.stat().st_size if p.exists() else 0; tot += sz
        print(f"{x['name']:<22} {x['kind']:<6} {x['duration']:>7}s  bpm {x['bpm'] or '-':<4} {sz / 1e6:6.2f} MB  {x['licence'][:30]}")
    print(f"total audio {tot / 1e6:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("sfx"); s.add_argument("names", nargs="*")
    sp.add_parser("ambience")
    s = sp.add_parser("add"); s.add_argument("name"); s.add_argument("file"); s.add_argument("--source", required=True)
    s.add_argument("--licence", required=True); s.add_argument("--kind", default="bed", choices=["bed", "amb", "sfx", "sting"])
    sp.add_parser("list")
    a = ap.parse_args()
    {"sfx": lambda: cmd_sfx(a.names), "ambience": cmd_ambience, "list": cmd_list,
     "add": lambda: cmd_add(a.name, a.file, a.source, a.licence, a.kind)}[a.cmd]()
