# Long-form pipeline (16:9, 10–20 min explainers)

Separate from the Shorts engine (`engine/`, `make_video.py`, `AGENT.md`). Shares only `assets/fonts`.
One video = one script + one config. No code changes per video.

```
longform/
  README.md          this file: the workflow, step by step
  SETUP_LAPTOP.md    Step 0 details (one time per machine)
  LESSONS.md         one line per problem found; read before Step 2
  build.py           the whole pipeline (voice, stock footage, graphics, assembly)
  requirements.txt
  voice.json         narrator voices (ElevenLabs): default + roster; a config picks one with "voice"
  soundkit.py        builds the shared sound kit in assets/sound/ (kit.json manifest)
  style/             approved look: style.json + 3 reference frames
  scripts/<slug>.md  the written script (from the cloud chat)
  configs/<slug>.json  narration (spoken form) + shot list, per section
  out/<slug>/        build output, git-ignored (voice files, clips, final MP4)
```

## Where things run
| Who | Does |
|---|---|
| Cloud chat (Claude.ai) | Research, script, packaging → commits `scripts/<slug>.md` |
| Laptop (Claude Code) | Steps 0–7 below: voice, footage, graphics, video |

## The steps

Each step says what it costs. **ElevenLabs credits** ≈ 1 per spoken character (model `eleven_multilingual_v2`).
Pexels is free. Everything else runs locally for free.

### Step 0 · Setup (once per laptop) — free
See `SETUP_LAPTOP.md`. Ends with:
`python longform/build.py --check-keys`

### Step 1 · Script — free (cloud chat)
`scripts/<slug>.md` with sections (`## Hook`, `## Chapter 1 …`) and visual cues in brackets:
`[CHART …]` `[CARD …]` `[B-ROLL …]` `[TEXT …]` `[TIMELINE …]`, each chart/card with its source.

### Step 2 · Config — free
Copy `configs/upi-was-never-free.json` to `configs/<slug>.json` and change only content:
- `sections`: one per script section (`hook`, `ch1` … `ch5`), each with
  - `narration`: the spoken text. Numbers as words, `U-P-I` style for initialisms, respellings
    from the script's pronunciation line (`krore`, `Phone-pay`), `...` before a reveal.
  - `shots`: each starts `at` a phrase of the narration (exact text, first time it appears after the previous shot).
    In-shot animations use `mark` phrases the same way.
  - `lead_in` (silence before the voice, 1.4 for chapters so the chapter card can be read), `tail` (10 on the last section for the end screen).
- Shot types (see each class in `build.py` for its fields):
  - charts: `bars`, `line`, `donut`, `share_cols`, `meter`, `counter`, `stats`, `table`
  - diagrams: `flow`, `loop`, `funnel`, `tree`, `timeline`, `network`
  - cards: `fact_card` (`quote: true` only for the source's exact words), `text`, `chapter`,
    `questions`, `deadline`, `scenarios`, `calc`, `big_number`, `end`
  - footage: `broll` (with optional `overlay` caption), `montage` (several clips)
- Style rules (`style/style.json`): headline states the finding; saffron = main data, navy = comparison,
  red only for problems; every chart and card has a source line.

- `music` (per section): a bed from `assets/sound/kit.json` (`curious`, `tension`, `uplift`, `outro` = that bed's default, or a specific track like `BED_tension_2`); `music_cues`: `[{"at": phrase, "mood": ...}]` to switch mood mid-section.
  Top-level `music_mix`: `level_db` (music below the voice, default −15), `duck_db` (extra dip while speaking, −8), `xfade` (s).

### Step 3 · Dry preview — free, no API calls
`python longform/build.py longform/configs/<slug>.json --dry`
Fake timings; checks every phrase is found and renders one frame per graphic into
`out/<slug>/sheet_dry.jpg`. Fix layout here, before spending credits.

### Step 4 · Pilot (the Hook) — about 1,500 credits — **approval gate**
`python longform/build.py longform/configs/<slug>.json --only hook --stills`  → voice + footage, `out/<slug>/sheet.jpg`
`python longform/build.py longform/configs/<slug>.json --only hook --reuse-voice`  → `out/<slug>/<slug>.mp4` (the Hook only)
Show it. **Wait for approval** before Step 5.

### Step 5 · Voice the rest + check footage — rest of the credits (~10,000 for 12 min)
Check the balance first: total narration characters minus the Hook.
`python longform/build.py longform/configs/<slug>.json --stills --reuse-voice`
Voices each section once (cached in `out/<slug>/NN_<section>/voice.mp3`), downloads stock clips,
writes `sheet.jpg`. Replace bad clips by changing that shot's `queries`; re-run with `--reuse-voice` (free).

### Step 6 · Full build — free (local), 15–30 min
`python longform/build.py longform/configs/<slug>.json --reuse-voice --reuse-render`
Renders every shot (keeps valid clips from earlier runs), joins them, sets loudness to −14 LUFS.
Check the log: video and audio durations must match (they are printed at the end).

### Step 7 · Deliver
Send `out/<slug>/<slug>.mp4`; list the figures that need checking before publishing.
Commit `configs/<slug>.json` and any `LESSONS.md` line. Never commit `.env` or `out/`.

## Flags
| Flag | Effect |
|---|---|
| `--dry` | fake timings, no API calls, graphics sheet only |
| `--stills` | real voice + footage, contact sheet, no video |
| `--only hook ch1` | build only these sections |
| `--reuse-voice` | never re-call ElevenLabs if the section's voice exists |
| `--reuse-render` | keep shot clips that exist and have the right frame count |
| `--check-keys` | test the API keys |

## Changing an approved video
- Wording change in one section → delete that section's `voice.mp3` + `alignment.json`, rebuild with `--reuse-voice --reuse-render` (only that section is re-voiced; it costs that section's characters).
- Visual change only → edit the shot, rebuild with `--reuse-voice` (free). Delete the shot's clip in `out/<slug>/NN_<section>/shots/` or drop `--reuse-render`.

## Brand (channel look, CTAs)
A config sets `"brand": "knowyourdesh"` → `brands/knowyourdesh/brand.json` (colours, fonts, voice rules, CTA text, upload footer)
plus artwork cut from the official kit (`brands/knowyourdesh/kit/`: brand sheet, banner, profile picture).
With a brand set, the build adds:
- **Intro sting** (`{"name": "intro", "type": "brand_intro"}` as a section, after the hook): logo pop, wordmark, tagline, "pata hai?", fade to navy; sting sound.
  Section folders are numbered without the intro, so adding one never re-voices anything.
- **Corner watermark** (bottom-right, 55%), hidden on chapter cards, intro and end card.
- **Subscribe pop**: lower-third over the first footage shot after a third of the video (override: `"subscribe_pop": {"time": 245}`, or `false`).
- **Comment card**: `"badge": "comment"` on a `text` shot puts the logo above a viewer question.
- **End card** (`type: end`): brand-sheet sign-off, Subscribe pill, empty right half for YouTube end-screen elements (add them in YouTube Studio).
- **Chapter sting** on every chapter card (`"auto_sfx": false` on a section turns it off); any section can add `"sfx": [{"at": phrase, "sound": "SFX_whoosh_v1", "db": -6}]`.
The overlay pass re-encodes the joined video once (~10 min for 12 min of video).
Fonts: Baloo 2 (titles), Inter (small print), Kalam (handwritten notes); colours in `style/style.json` follow the brand sheet.
Text on Marigold is always navy; Marigold text on Chai Paper is switched to Masala automatically (readability).

## Voices
`voice.json` lists the narrators; a config picks one with `"voice": "<key>"` (default: `gaurav`).
| Key | Voice | Use |
|---|---|---|
| `gaurav` | Gaurav (Voice Library) | default narrator, calm professional Indian English |
| `rudra` | Rudra (Voice Library) | storytelling, suspense, whispers (audio tags like `[whispers]` need `tts_model: eleven_v3`) |
| `tutor_in` | Tutor IN (Voice Design) | used for UPI Was Never Free |
Changing a video's voice re-voices it on the next build (costs its characters); `--reuse-voice` only reuses audio made with the same voice.

## Sound kit (made once, reused by every video)
`assets/sound/kit.json` lists every sound with file, source URL, licence, duration, BPM (rough estimate) and, for beds, `content_id`
(true = YouTube may auto-claim the video; the Pixabay licence still allows use). `default_beds` picks the track a mood name uses.
- `sfx/`: 8 sounds × 2 versions (STING_chapter, SFX_whoosh/pop/tick/boom/ding/paper/type), ElevenLabs Sound Effects, peak −1 dBFS.
  Re-make: `python longform/soundkit.py sfx SFX_pop` (delete its raw file in `out/cache/sound_raw` first; costs credits).
- `beds/`: 3 Pixabay Music candidates per bed (`BED_curious_1..3`, …), −18 LUFS, trimmed, crossfaded to loop, mp3 192k.
  Add one: download it, then `python longform/soundkit.py add BED_tension_4 <file> --source <page URL> --licence "Pixabay Content License"`.
- `ambience/`: AMB_market from Freesound, CC0 only: `python longform/soundkit.py ambience` (needs `FREESOUND_API_KEY` in `.env`).
- `python longform/soundkit.py list` shows everything and the total size.
The build loops each bed, crossfades between moods and lowers the music whenever the narrator speaks.
Changing music on a finished video: edit `music`/`music_cues`, then `--reuse-voice --reuse-render` (a few minutes, no credits).
