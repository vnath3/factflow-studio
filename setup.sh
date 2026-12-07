#!/usr/bin/env bash
# One-time setup: Python deps + Kokoro TTS models (~340 MB) into ${KOKORO_DIR:-~/models}
set -e
pip install --break-system-packages -q kokoro-onnx soundfile numpy pillow 2>/dev/null || pip install -q kokoro-onnx soundfile numpy pillow
D="${KOKORO_DIR:-$HOME/models}"; mkdir -p "$D"; cd "$D"
B=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
[ -f kokoro-v1.0.onnx ] || curl -sSLO $B/kokoro-v1.0.onnx
[ -f voices-v1.0.bin ] || curl -sSLO $B/voices-v1.0.bin
command -v ffmpeg >/dev/null || echo "Install ffmpeg (apt install ffmpeg / brew install ffmpeg)"
echo "ready: models in $D"
