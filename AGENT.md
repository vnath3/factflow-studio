# AGENT.md — read this first, then nothing else unless told

> **Long-form (16:9) videos are a separate pipeline: read `longform/README.md` instead of this file.** Everything below is for Shorts.

One chat = one video. Target cost: under 1M tokens. Do not re-read engine code; it works. Do not rewrite blocks; write a config.

## Chronicle = images needed (2 stages, same chat)
If `channel: chronicle` and `configs/chronicle/<slug>/` has no images: write the config + ONE image prompt for all 8 images (from `channels/chronicle/image_prompt.md`, portrait 9:16, same style, numbered 1–8 with the image key for each), paste the prompt in chat, and **STOP**. Do not try to generate, download or fake images. When the user attaches the 8 images, save them in order as `configs/chronicle/<slug>/<key>.png`, then continue from step 3.

## The 5 steps
1. **Read** `channels/<channel>/BRIEF.md` (and `channels/<channel>/backlog.md` only if no topic was given).
2. **Write** `configs/<channel>/<slug>.json` — script + scenes (maths) or script + shots (chronicle). Copy the nearest example config; change only content.
3. **Stills:** `python make_video.py configs/<channel>/<slug>.json --stills` → open `out/<slug>/sheet.jpg` ONCE. Fix the config, re-run with `--reuse-voice` if the text didn't change. Max 2 sheet reviews.
4. **Build:** `python make_video.py configs/<channel>/<slug>.json --reuse-voice` → prints duration, file size, QA verdict. Sound/finish-only fixes: add `--reuse-render`.
5. **Deliver:** send `out/<slug>/<name>.mp4`, `thumb.jpg`, `captions_en.srt`. **Paste the full UPLOAD TEXT block (printed at the end of the build) into chat** — title, description, hashtags, Hindi/Marathi titles, pinned comment, settings — so the user can copy it straight into YouTube. Commit the config. Add any new rule to `LESSONS.md`.

## Rules that save tokens
- Never print or cat engine files. `python -c` + `grep` only when debugging one function.
- Never read full-size frames; the contact sheet is enough. One extra crop only to debug.
- New visual needed? Add ONE block in `engine/blocks/` (API in its docstring; register in `__init__.py`). Blocks are reusable forever.
- Setup once per machine: `bash setup.sh`; set `KOKORO_DIR` if models live elsewhere.

## Map
| Path | What |
|---|---|
| `brands/<brand>/brand.json` | colours, voice, pronunciation, loudness — swap for a new brand |
| `channels/<ch>/channel.json` | engine, fonts, music palette, watermark, beat |
| `channels/<ch>/BRIEF.md` | format, formula, tone, config cheatsheet |
| `configs/<ch>/*.json` | one file per video (examples: sunflower-golden-angle, circle-area, hanuman-sindoor) |
| `engine/` | common, concept, story, audio, finish, qa_check, blocks/ |
| `out/<slug>/` | build output (git-ignored) |
