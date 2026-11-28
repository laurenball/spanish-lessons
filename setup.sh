#!/bin/bash
# One-time setup: checks what's needed, installs the voice if config says "kokoro", starts the background jobs.
# Safe to run again (e.g. after moving the folder or changing the voice).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
setting() { (cd app && python3 -c "import core; print(core.config()['$1'])"); }

[ "$(uname)" = Darwin ] || { echo "macOS only: it uses launchd, macOS dialogs and the Mac's voices."; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Python 3.10 or newer is needed."; exit 1; }

CLAUDE="$(setting claude_path)"
if ! [ -x "$CLAUDE" ] && ! command -v "$CLAUDE" >/dev/null; then
  echo "Claude Code wasn't found. Install it (https://docs.claude.com/en/docs/claude-code), run 'claude' once"
  echo "to log in, or set \"claude_path\" in config.json."
  exit 1
fi
echo "Claude Code: $CLAUDE (lessons use whatever it's logged in with; see the README on subscription vs API key)"

if [ "$(setting voice)" = kokoro ]; then
  ./tts/setup.sh
  PHONEMIZER_ESPEAK_LIBRARY=/opt/homebrew/lib/libespeak-ng.dylib ./tts/.venv/bin/python ./tts/speak.py --warm e ef_dora
else
  echo "Voice: $(setting voice) (no Kokoro install needed)"
fi

./install.sh
