# Lessons (living list — add one line per review, newest on top)
- 2026-12-07 Kharmas: story.events() bell lacked its 3rd field, so every chronicle build crashed in finish.sound; fixed. QA warns >58 s: aim voice <=57.5 s. No image access from the build box: draft with placeholders, then drop real PNGs into configs/chronicle/<slug>/ and rebuild.
- 2026-12-07 Strategy: the ledger has no avg % viewed for any video, so the weekly review can't judge anything. Log 48h + 7d numbers (views, avg %, like %) for every upload.
- 2026-12-07 Festival pegs: publish 1–2 days before the day. Check the India date (Drik/New Delhi); US-located pages show the day before.
- 2026-12-07 Paper-fold: log-scale growth needs an auto-zoom (`scale` block) — refs fade in from the top; draw the destination (Moon) AFTER the bar or it hides. Counters spoken at line start: `dur` 0.2–0.3 + ease out. First draft ran 62 s — cut words, speed 1.0, gap 0.3.
- 2026-12-07 PIL `ImageDraw` replaces pixels on RGBA; draw translucent overlays on a separate layer and `alpha_composite`.
- 2026-12-07 Rectangle from slices is πR wide — keep R ≤ 270.
- Rice video review: hook needs one focal number; no text cross-dissolve; numbers sync ±0.3 s to speech; add a scale reference; graphs full width.
- Sunflower: labels at y 235/335, visual radius ≤ 410 or it clips; first frame must not flash.
- Hanuman: respell Hindi names; mono audio is a bug — stereo is enforced in finish.
