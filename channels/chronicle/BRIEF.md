# FactFlow Chronicle — BRIEF
**Promise:** the story behind every ritual · **Audience:** urban Indian youth 18–35 · **Length:** 45–60 s · **Engine:** story (8 images + hypnotic motion, seamless loop).

## Formula (fixed order, 14–19 lines)
HOOK (ritual/deity + twist, ≤3 s) → SETUP (one hero, ≤2 names) → CONFLICT (one cause→effect) → TWIST (why we still do it) → MEANING (one line for today) → SHARE CTA tied to the ritual.

## Hard rules
- Warm, hushed, a little magical; speak to the viewer; never mock, never preach. "Legend says" or name the text.
- ≤14 words per line. Dignified iconography, no gore. Hindi names: add respellings to `brands/factflow/brand.json` → `pronunciation`.
- Images: 8 per video from `image_prompt.md` (one prompt, all images), saved next to the config as `configs/chronicle/<slug>/<key>.png`.

## Config cheatsheet
`images {key: "<slug>/<key>.png"}` · `lines [{text, caption:[white, gold], speed, volume, gap}]`
`shots [{line, img, from:[cx, cy, zoom], to:[cx, cy, zoom], pin:[x,y]? (portal IN to this shot), pout:[x,y]? (portal OUT of it), impact:1? (boom + flash)}]` — cx/cy are 0–1 image coords, zoom 1 = full frame, smaller = closer.
Use 3–5 portals at story turns, 1 impact at the twist, last shot returns to shot 1's framing (loop). Example: `configs/chronicle/hanuman-sindoor.json`.

Upload text (ALWAYS fill): `youtube {title, description, hashtags, title_hi, title_mr}`, `pinned_comment`, `sources`, `thumbnail {at, line1, line2}`. Footer is added automatically.
