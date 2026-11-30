#!/bin/bash
# One-time setup. Run it from this folder:   ./setup.sh   (or: bash setup.sh)
# It checks everything the app needs, offers to install what's missing (it asks first), starts the
# background jobs and opens the lesson page. Safe to run again at any time.
set -euo pipefail

APP_NAME="Español del día"
KOKORO_LANG=e              # Kokoro language code (e = Spanish, z = Mandarin)
TTS_SETUP_FLAGS=()  # extra flags for tts/setup.sh, e.g. (--chinese)

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
answer() {  # answer "question" "[Y/n]": prints the reply; "n" when there's no keyboard (e.g. run by a script)
  local a=n
  if ( : </dev/tty ) 2>/dev/null; then read -r -p "$1 $2 " a </dev/tty || a=n; fi
  printf '%s' "$a"
}
ask() { local a; a="$(answer "$1" "[Y/n]")"; [[ -z "$a" || "$a" =~ ^[Yy] ]]; }   # default yes
ask_no() { [[ "$(answer "$1" "[y/N]")" =~ ^[Yy] ]]; }                          # default no
py_ok() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }
set_config() {  # set_config key json-value: writes config.json, keeping anything already in it
  "$PY" - "$1" "$2" <<'EOF'
import json, sys
from pathlib import Path
p = Path("config.json")
cfg = json.loads(p.read_text()) if p.exists() else {}
cfg[sys.argv[1]] = json.loads(sys.argv[2])
p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
EOF
}

[ "$(uname)" = Darwin ] || { echo "Sorry, this app is for Macs only (it uses macOS reminders and background jobs)."; exit 1; }
echo "Setting up $APP_NAME. This takes a few minutes the first time."

# ------------------------------------------------------------ Claude Code, logged in (step 2 of the README)
CLAUDE=""
for c in "$(command -v claude || true)" "$HOME/.local/bin/claude" /opt/homebrew/bin/claude /usr/local/bin/claude; do
  [ -n "$c" ] && [ -x "$c" ] && { CLAUDE="$c"; break; }
done
claude_steps() {  # claude_steps [install]: what to do, numbered from 1
  local n=1
  if [ "${1:-}" = install ]; then
    echo "  $n. Paste this and press Return to install Claude Code:"
    echo "       curl -fsSL https://claude.ai/install.sh | bash"
    n=$((n + 1))
  fi
  echo "  $n. Paste this and press Return to start Claude Code:"
  echo "       ~/.local/bin/claude"
  echo "     Follow the steps to log in with your Claude account (Pro or Max)."
  echo "  $((n + 1)). When you reach the chat prompt, type /exit and press Return."
  echo "Then run the install line again."
}
if [ -z "$CLAUDE" ]; then
  bold "First, install Claude Code and log in"
  echo "The lessons are written by Claude, through Claude Code, using your Claude subscription."
  claude_steps install
  exit 1
fi
STATUS="$("$CLAUDE" auth status </dev/null 2>/dev/null || true)"
if ! grep -q '"loggedIn": *true' <<<"$STATUS"; then
  bold "First, log in to Claude Code"
  echo "Claude Code is installed but not logged in."
  claude_steps
  exit 1
fi
if ! grep -q '"authMethod": *"claude.ai"' <<<"$STATUS"; then
  echo "⚠️  Claude Code is logged in with an API account, which is billed per use. To use your Claude"
  echo "   subscription instead (no extra cost), start Claude Code, type /login and choose your Claude account."
fi
echo "✓ Claude Code: logged in"

# ------------------------------------------------------------ Homebrew (installs Python and the voice)
for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)" && break; done
if ! command -v brew >/dev/null; then
  bold "Homebrew"
  echo "Homebrew is the standard tool for installing software like this on a Mac (https://brew.sh)."
  echo "It's needed for a recent Python and for the natural-sounding voices. It will ask for your Mac password."
  if ask "Install Homebrew now?"; then
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)" && break; done
  fi
fi

# ------------------------------------------------------------ Python 3.10+
PY=""
for p in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$(command -v python3 || true)"; do
  [ -n "$p" ] && [ -x "$p" ] && py_ok "$p" && { PY="$p"; break; }
done
if [ -z "$PY" ]; then
  if command -v brew >/dev/null; then
    bold "Python"; echo "Installing a recent Python with Homebrew…"
    brew install python
    PY="$(brew --prefix)/bin/python3"
  else
    echo "Python 3.10 or newer is needed. Install Homebrew (https://brew.sh) and run ./setup.sh again,"
    echo "or install Python from https://www.python.org/downloads/macos/."
    exit 1
  fi
fi
export PY
echo "✓ Python: $("$PY" --version)"

setting() { (cd app && "$PY" -c "import core; print(core.config()['$1'])"); }

# ------------------------------------------------------------ Voice
TTS_DIR="$(cd app && "$PY" -c "import core; print(core.TTS)")"
VOICE="$(setting voice)"
warm_voices() {  # download every voice the characters use (lessons run Kokoro offline)
  local voices
  read -r -a voices <<<"$(cd app && "$PY" -c "import core; c = core.config()
print(' '.join(sorted({v[0] for v in c['kokoro_voices'].values()} | {c['kokoro_default'][0]})))")"
  PHONEMIZER_ESPEAK_LIBRARY="$(brew --prefix)/lib/libespeak-ng.dylib" \
    "$TTS_DIR/.venv/bin/python" "$TTS_DIR/speak.py" --warm "$KOKORO_LANG" "${voices[@]}" >/dev/null
}
install_kokoro() {
  command -v uv >/dev/null || brew install uv
  ./tts/setup.sh ${TTS_SETUP_FLAGS[@]+"${TTS_SETUP_FLAGS[@]}"}
  TTS_DIR="$DIR/tts"
  warm_voices
  set_config voice '"kokoro"'
  echo "✓ Voices: Kokoro"
}
if [ -x "$TTS_DIR/.venv/bin/python" ]; then
  if [ "$VOICE" = kokoro ]; then
    if command -v brew >/dev/null; then warm_voices || true; fi
    echo "✓ Voices: Kokoro (already installed)"
  else
    echo "✓ Voices: $VOICE"
  fi
elif [ "$VOICE" = none ]; then
  echo "✓ Voices: off"
elif ! command -v brew >/dev/null; then
  set_config voice '"mac"'
  echo "✓ Voices: your Mac's built-in voices (install Homebrew and run ./setup.sh again to add Kokoro)"
else
  bold "Voices"
  echo "Kokoro is a free, open-source voice model that runs on your Mac. It sounds more natural than the Mac's"
  echo "built-in voices (though it isn't perfect), and gives each character their own voice. It's a 1.5 GB download."
  if { [ "$VOICE" = kokoro ] && ask "Install Kokoro? (recommended)"; } || { [ "$VOICE" = mac ] && ask_no "Switch to Kokoro?"; }; then
    install_kokoro
  else
    set_config voice '"mac"'
    echo "✓ Voices: your Mac's built-in voices (run ./setup.sh again any time to add Kokoro)"
  fi
fi

# ------------------------------------------------------------ Start it
./install.sh
PORT="$(setting port)"
bold "¡Listo! All set."
echo "Your lesson page: http://localhost:$PORT  (bookmark it)"
echo "If today's lesson isn't ready yet, it's being written now and appears in a minute or two."
echo "From 7:00 each morning a reminder will offer the day's lesson."
open "http://localhost:$PORT"
