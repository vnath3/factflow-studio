# Long-form: laptop setup (one time per machine) = Step 0 of longform/README.md

Claude Code on the laptop has open internet, so it can call ElevenLabs and Pexels and assemble
the video with ffmpeg. The cloud chat cannot reach those services.

## What the user does
1. Claude desktop app → Code tab → pick a folder (e.g. Documents/FactFlow).
2. Paste the START PROMPT below.
3. When asked, paste API keys into the .env file Claude Code creates (never into chat).

## START PROMPT
Clone https://github.com/vnath3/factflow-studio into this folder (on Windows: `git clone -c core.longpaths=true ...`)
and read longform/README.md. Do Step 0 (setup and key check), then continue from the step I name.

## What Step 0 installs / checks
- Python 3.11+, ffmpeg, and `pip install -r longform/requirements.txt`
- `.env` at the repo root (git-ignored): ELEVENLABS_API_KEY, PEXELS_API_KEY, PIXABAY_API_KEY (optional)
- `python longform/build.py --check-keys` → ElevenLabs voice works, Pexels search works

## Keys
- ElevenLabs: profile → API keys → create, with **Text to speech** access. Optional extra permissions
  `voices_read` and `user_read` let Claude confirm the voice and read your remaining credits.
- Pexels: https://www.pexels.com/api/ → sign up → copy key
- Pixabay (optional fallback): https://pixabay.com/api/docs/
