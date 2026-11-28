#!/bin/bash
# Installs Kokoro (local, open-source text-to-speech) into tts/.venv. Run by ../setup.sh.
#   tts/setup.sh                 Spanish and other espeak-based languages
#   tts/setup.sh --chinese       also installs Mandarin support (misaki[zh]), for forks
# Needs: Homebrew (for espeak-ng) and Python 3.10–3.12 (uv is used if present; it fetches 3.12 itself).
# Downloads: about 1 GB of Python packages (PyTorch) plus a ~330 MB model, cached in ~/.cache/huggingface.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

command -v brew >/dev/null || { echo "Homebrew is needed for espeak-ng: https://brew.sh"; exit 1; }
command -v espeak-ng >/dev/null || brew install espeak-ng

if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null; then
    uv venv --python 3.12 .venv
  else
    PY="$(command -v python3.12 || command -v python3.11 || command -v python3.10 || true)"
    [ -n "$PY" ] || { echo "Kokoro needs Python 3.10–3.12 (or install uv: https://docs.astral.sh/uv/)"; exit 1; }
    "$PY" -m venv .venv
  fi
fi

PKGS=("kokoro>=0.9.4" soundfile)
[ "${1:-}" = "--chinese" ] && PKGS+=("misaki[zh]")
if command -v uv >/dev/null; then uv pip install --python .venv/bin/python -q "${PKGS[@]}"
else .venv/bin/pip install -q "${PKGS[@]}"; fi
echo "Kokoro installed in $DIR/.venv"
