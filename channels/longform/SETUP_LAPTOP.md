# Long-form pipeline: laptop setup (one time)

Claude Code on the laptop has open internet, so it can call ElevenLabs, Pexels and Pixabay
and assemble the long video with ffmpeg. The cloud chat cannot reach those services.

## What the user does
1. Open the Claude desktop app → Code tab → pick a folder (e.g. Documents/FactFlow).
2. Paste the START PROMPT below.
3. When asked, paste API keys into the .env file Claude Code creates (never into chat).

## START PROMPT
Clone https://github.com/vnath3/factflow-studio into this folder and read AGENT.md and everything in channels/longform/.
Set up the long-form pipeline on this machine:
- install Python 3.11+, ffmpeg and the needed Python packages (requests, pillow, numpy, soundfile, python-dotenv)
- create .env (git-ignored) with ELEVENLABS_API_KEY, PEXELS_API_KEY, PIXABAY_API_KEY and ask me to paste each value in myself; never print or commit the keys
- test each key with one cheap call (ElevenLabs: list voices and confirm voice WX1FfGgFI6zq0VFtqCPu exists; Pexels and Pixabay: one video search)
Then build STEP 3, the pilot minute: the Hook section of channels/longform/scripts/upi-was-never-free.md as a finished 16:9 1080p video,
using the voice in channels/longform/voice.json and the approved style in channels/longform/style/.
Show me the pilot and wait for my approval before building the full video.

## Keys needed
- ElevenLabs: profile → API keys → create (text-to-speech + voices read)
- Pexels: https://www.pexels.com/api/ → sign up → copy key
- Pixabay: https://pixabay.com/api/docs/ → sign up → key shown on that page
