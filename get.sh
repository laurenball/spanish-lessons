#!/bin/bash
# Downloads the app (or updates it, keeping your words and progress) and runs its installer:
#   curl -fsSL https://raw.githubusercontent.com/laurenball/spanish-lessons/main/get.sh | bash
# Set LESSONS_DIR to install somewhere other than the default folder.
set -euo pipefail

APP_NAME="Español del día"
REPO="laurenball/spanish-lessons"

main() {
  local dir="${LESSONS_DIR:-$HOME/${REPO#*/}}"
  local url="${LESSONS_TARBALL:-https://github.com/$REPO/archive/refs/heads/main.tar.gz}"
  [ "$(uname)" = Darwin ] || { echo "Sorry, $APP_NAME is for Macs only."; exit 1; }

  if [ -d "$dir/.git" ]; then
    echo "Updating $APP_NAME in ${dir}…"
    git -C "$dir" pull --ff-only
  else
    if [ -e "$dir/setup.sh" ]; then echo "Updating $APP_NAME in ${dir}…"; else echo "Downloading $APP_NAME into ${dir}…"; fi
    mkdir -p "$dir"
    # The download holds only the app; your data/ folder and config.json are never touched.
    curl -fsSL "$url" | tar -xz --strip-components=1 -C "$dir"
  fi

  # Run the installer with the keyboard attached (this script itself arrives through a pipe). Use the terminal's
  # real device name: Claude Code can't read input opened as /dev/tty on macOS (kqueue EINVAL).
  local tty_dev
  tty_dev="$(tty <&2 2>/dev/null || true)"
  case "$tty_dev" in /dev/tty?*) ;; *) tty_dev=/dev/null ;; esac
  exec bash "$dir/setup.sh" <"$tty_dev"
}

main "$@"  # everything is inside main, so nothing runs unless the whole script downloaded
