#!/bin/bash
# Build current checkout, then replace the installed app. Never pull or reset source.
set -euo pipefail
cd "$(dirname "$0")"
[ "$(uname -s)" = Darwin ] || { echo 'macOS only'; exit 1; }
if pgrep -x StudyOS >/dev/null; then echo 'Quit StudyOS completely before updating.'; exit 1; fi
read -r -p 'Close all StudyOS windows (including source runs), create a workspace backup in Settings, then type UPDATE: ' answer
[ "$answer" = UPDATE ] || exit 0
PY="$PWD/.venv/bin/python"
[ -x "$PY" ] || { echo 'Missing .venv; activate or create the project environment first.'; exit 1; }
"$PY" -m pip install -r requirements.txt pyinstaller
"$PY" packaging/build.py
app=/Applications/StudyOS.app
[ ! -L "$app" ] || { echo 'Unexpected symbolic link'; exit 1; }
[ -w /Applications ] || { echo 'Applications is not writable; open the new DMG in dist and replace manually.'; exit 1; }
stage=$(mktemp -d /Applications/.StudyOS-update.XXXXXXXX)
backup="$stage/Previous.app"
cleanup() { if [ ! -e "$app" ] && [ -d "$backup" ]; then mv "$backup" "$app"; fi; }
trap cleanup EXIT
/usr/bin/ditto dist/StudyOS.app "$stage/StudyOS.app"
[ -x "$stage/StudyOS.app/Contents/MacOS/StudyOS" ]
/usr/bin/codesign --verify --deep --strict "$stage/StudyOS.app"
if pgrep -x StudyOS >/dev/null; then echo 'Quit StudyOS and retry.'; exit 1; fi
if [ -e "$app" ]; then mv "$app" "$backup"; fi
mv "$stage/StudyOS.app" "$app"
if [ -d "$backup" ]; then
  mkdir -p "$HOME/StudyOS-app-backups"
  /usr/bin/ditto "$backup" "$HOME/StudyOS-app-backups/StudyOS-$(date +%Y%m%d-%H%M%S).app"
  rm -rf "$backup"
fi
rmdir "$stage"
open "$app"
echo 'Installed. Previous app (if any) is in ~/StudyOS-app-backups. Workspace data was not modified by this script.'
