#!/bin/bash
# One-time setup. Run it from this folder:   ./setup.sh   (or: bash setup.sh)
# It checks everything the app needs, offers to install what's missing (it asks first), starts the
# background jobs and opens the lesson page. Safe to run again at any time.
set -euo pipefail

APP_NAME="Español del día"
KOKORO_LANG=e              # Kokoro language code (e = Spanish, z = Mandarin)
KOKORO_WARM_VOICE=ef_dora  # one voice to download up front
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

# ------------------------------------------------------------ Claude Code, logged in with a Claude subscription
setting() { (cd app && "$PY" -c "import core; print(core.config()['$1'])"); }
CLAUDE="$(setting claude_path)"
if ! [ -x "$CLAUDE" ] && ! command -v "$CLAUDE" >/dev/null; then
  bold "Claude Code"
  echo "The lessons are written by Claude, through Claude Code, using your Claude subscription (Pro or Max)."
  if ask "Install Claude Code now?"; then
    curl -fsSL https://claude.ai/install.sh | bash
    CLAUDE="$HOME/.local/bin/claude"
  fi
  [ -x "$CLAUDE" ] || command -v "$CLAUDE" >/dev/null || {
    echo "Claude Code is needed: https://claude.com/claude-code — then run ./setup.sh again."; exit 1; }
fi
auth() { "$CLAUDE" auth status </dev/null 2>/dev/null | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(d.get('$1', ''))" 2>/dev/null || true; }
if [ "$(auth loggedIn)" != True ]; then
  bold "Log in to Claude"
  echo "A browser window will open. Log in with the Claude account that has your subscription."
  "$CLAUDE" auth login --claudeai || true
fi
if [ "$(auth loggedIn)" != True ]; then
  echo
  echo "The login didn't finish. You can log in another way:"
  echo "  1. Paste this and press Return:  $CLAUDE"
  echo "  2. Follow the steps to log in with your Claude account."
  echo "  3. When it's done, type /exit and press Return."
  echo "Then run the install line again; it continues from here."
  exit 1
fi
if [ "$(auth authMethod)" != claude.ai ]; then
  echo "⚠️  Claude Code is logged in with an API account, which is billed per use."
  echo "   To use your Claude subscription instead (no extra cost), run:  $CLAUDE auth login --claudeai"
fi
echo "✓ Claude Code: logged in ($(auth subscriptionType) plan)"

# ------------------------------------------------------------ Voice
TTS_DIR="$(cd app && "$PY" -c "import core; print(core.TTS)")"
VOICE="$(setting voice)"
install_kokoro() {
  command -v uv >/dev/null || brew install uv
  ./tts/setup.sh ${TTS_SETUP_FLAGS[@]+"${TTS_SETUP_FLAGS[@]}"}
  PHONEMIZER_ESPEAK_LIBRARY="$(brew --prefix)/lib/libespeak-ng.dylib" \
    ./tts/.venv/bin/python ./tts/speak.py --warm "$KOKORO_LANG" "$KOKORO_WARM_VOICE"
  set_config voice '"kokoro"'
  echo "✓ Voices: Kokoro"
}
if [ -x "$TTS_DIR/.venv/bin/python" ]; then
  if [ "$VOICE" = kokoro ]; then echo "✓ Voices: Kokoro (already installed)"; else echo "✓ Voices: $VOICE"; fi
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
