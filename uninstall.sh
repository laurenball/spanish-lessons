#!/bin/bash
for j in server check; do
  launchctl bootout "gui/$(id -u)/com.espanol.$j" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/com.espanol.$j.plist"
done
echo "Background jobs removed (your lessons and words in data/ are kept)."
