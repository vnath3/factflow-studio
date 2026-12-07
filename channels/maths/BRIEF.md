# FactFlow Maths — BRIEF
**Promise:** the maths hiding in everyday life · **Audience:** Indian students (class 8–12) + young adults who "hated maths" · **Length:** 35–55 s · **Engine:** concept (no images).

## Formula (fixed order, 10–14 lines)
HOOK (everyday thing + "is secretly maths", or "why is X…?") → QUESTION → WRONG TRY (visual fail) → RIGHT ANSWER (morph, number locks) → WHY (one sentence) → BONUS → REAL LIFE → SHARE CTA ("Send this to…").

## Hard rules
- ≤14 words per line. Numbers on screen when spoken. Every claim checkable; cite the source in `sources`.
- Text never cross-dissolves (engine enforces). Hook frame = one big number/object over the hero visual.
- Scale reveals need a reference object. Graphs fill the width. Shapes must read at 180 px wide.

## Config cheatsheet
Line: `{"text", "caption":[white, gold], "speed":0.9–1.0, "gap":0.3–0.5, "scene":{…}}` — a line without `scene` continues the previous scene.
Scene: `{"block", "from":{params}, "to":{params}, "dur":0–1 (fraction of scene used for the move), "ease":"out"?, "continue":true (no visual crossfade), "big":"text {param:.0f}", "big_color":"gold", "label", "fx":[{"type":pop|tick|chime|riser|whoosh|boom|bell, "at":s, "n", "span"}]}`
Numeric params interpolate from→to; text params switch halfway.

| Block | Params |
|---|---|
| `phyllotaxis` | N, angle, R(≤400), rot, spin, mode gold/f34/f55/pine/apple, petals 0–1, squash |
| `slices` | n, m 0 circle→1 rectangle, R(≤270 if rectangle), rot, radius 0–1, squares 0–1, labels 0–1 |
| `curve` | fn exp2/linear/quad/sqrt, prog 0–1, xmax, ymax, label_x, label_y, color |
| `grid` | total, shown, cols, size, color, highlight "a-b" |
| `scale` | folds (h = unit·2^folds) or sheets (additive), unit mm (0.1), view_min mm (1.2), refs notebook,person,burj,everest,space,moon, readout 0/1 — auto-zooms |
| `typed` | text ('\|' newline), prog 0–1, size, color, gold_words "34,55" |
| `tiling` | shape circle/triangle/square/hexagon, shape2 + morph 0–1 (cells glide shape→shape2; keep cols/rows equal), cols, rows, size (px, equal area, auto-fits), gaps 0–1 (red pulse in gaps), readout 0–1 ("wall per area" 3.54/4.56/4.00/3.72, follows morph), fill 0–1, color gold/teal/white, wall_w, ghost 0–1 (teal equal-area circles), reveal 0–1 |

Upload text (ALWAYS fill): `youtube {title (≤70 chars, hook number + #shorts), description (2–4 lines: hook, payoff, formula/fact, real-life link), hashtags (5–7), title_hi, title_mr}`, `pinned_comment` (a question that invites replies), `sources`. Subscribe + collab footer is added automatically. Also: `thumbnail {at, line1, line2}`.
