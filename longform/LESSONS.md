# Long-form lessons (newest on top, one line each)
- 2026-12-08 Pixabay Music: many tracks are "Content ID Registered" (YouTube may auto-claim). Check the track page and record `content_id` in kit.json. ElevenLabs Sound Effects needs duration_seconds >= 0.5.
- 2026-12-08 Music ducking: never `np.convolve` a long window over a full-length track (34M samples × 17k window ran for minutes); use the cumulative-sum `moving_avg`.
- 2026-12-08 ElevenLabs free tier = 10,000 credits/month; a 12-min video needs ~12,000. Check before Step 5; the build stops cleanly on `quota_exceeded` and `--reuse-voice` keeps what was already voiced.
- 2026-12-08 `--reuse-render` once reused a half-written clip from a crashed run (video 19 s short of the audio). Reuse now checks frame counts; still compare video vs audio duration after every full build.
- 2026-12-08 ffmpeg 9.1 (Windows): AAC encoding hangs on `loudnorm` output. build.py measures loudness, then applies volume + `alimiter`; keep it that way.
- 2026-12-08 PIL `rectangle` crashes on zero-height boxes (first frame of a growing column); guard `h >= 1`.
- 2026-12-08 Pexels queries: generic words return Western scenes (US gas station, an Office logo for "sign up screen"). Put "india" or the object in the query and check `sheet.jpg`.
- 2026-12-08 Windows clone needs `git clone -c core.longpaths=true` (path too long in the scratch folder).
- 2026-12-08 ElevenLabs key without `voices_read`/`user_read`: `--check-keys` falls back to a 3-character TTS test; balance must be checked on the website.
