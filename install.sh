#!/usr/bin/env bash
# Install push-to-talk dictation (local Whisper) on Ubuntu GNOME / X11.
# Safe to re-run. Keeps existing vocab/replacements and other GNOME shortcuts.
#   Usage: bash install.sh [KEY]      KEY defaults to F9
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
KEY="${1:-F9}"
APP="$HOME/.local/share/voice-dictation-local"   # local half of this folder: code copy, venv, model
OLD_APP="$HOME/.local/share/dictate"                # name used by earlier installs
MODEL="$APP/models/base.en"
G=/usr/bin/gsettings   # NOT conda's gsettings: it writes a file GNOME ignores

# Typing tool: xdotool on X11; ydotool on Wayland (xdotool can't type into Wayland windows).
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then TYPER=ydotool; PKG=ydotool; else TYPER=xdotool; PKG=xdotool; fi
for t in pw-record pw-play "$TYPER" notify-send; do
  command -v "$t" >/dev/null || { echo "Missing $t. Run: sudo apt install pipewire-bin $PKG libnotify-bin"; exit 1; }
done
if [ "$TYPER" = ydotool ]; then
  [ -S /run/ydotoold/socket ] || echo "WARNING: ydotoold not running at /run/ydotoold/socket; see README (Wayland setup)."
fi

# Earlier installs used ~/.local/share/dictate; move it (keeps the model, no re-download).
if [ -d "$OLD_APP" ] && [ ! -e "$APP" ]; then mv "$OLD_APP" "$APP"; echo "== Moved $OLD_APP -> $APP"; fi

echo "== Python env"
mkdir -p "$APP" "$HOME/bin"
# uv if present (can fetch Python 3.12); otherwise the system python3 + venv
# (works on Python 3.14 with python3-venv installed).
if command -v uv >/dev/null; then
  [ -x "$APP/venv/bin/python" ] || uv venv --python 3.12 "$APP/venv" -q
  VIRTUAL_ENV="$APP/venv" uv pip install -q faster-whisper
else
  [ -x "$APP/venv/bin/python" ] || python3 -m venv "$APP/venv" \
    || { echo "Missing venv. Run: sudo apt install python3-venv (or install uv)"; exit 1; }
  "$APP/venv/bin/python" -m pip install -q faster-whisper
fi

echo "== Model (base.en, ~140 MB; curl because the HF Python downloader can stall)"
mkdir -p "$MODEL"
for f in config.json tokenizer.json vocabulary.txt model.bin; do
  [ -s "$MODEL/$f" ] || curl -sSL --fail -o "$MODEL/$f" \
    "https://huggingface.co/Systran/faster-whisper-base.en/resolve/main/$f"
done

echo "== Files"
install -m 755 "$SRC/dictate" "$HOME/bin/dictate"
install -m 644 "$SRC/worker.py" "$APP/worker.py"
# Personal lists live in this (Dropbox) folder, git-ignored, so every machine
# shares them. Seed them from the templates once; the worker reads them here.
for f in vocab.txt replacements.tsv; do
  [ -e "$SRC/$f" ] || cp "$SRC/${f%.*}.example.${f##*.}" "$SRC/$f"
  old="$HOME/.config/dictate/$f"
  if [ -L "$old" ] || { [ -f "$old" ] && cmp -s "$old" "$SRC/$f"; }; then rm "$old"
  elif [ -e "$old" ] && ! cmp -s "$old" "$SRC/$f"; then
    echo "   NOTE: old local list $old is no longer used; merge anything you need into $SRC/$f"
  fi
done
rmdir "$HOME/.config/dictate" 2>/dev/null || true
printf '%s\n' "$SRC" > "$APP/source_dir"
sed -i "s/press F9 to stop/press $KEY to stop/; s/Bound to F9 in GNOME/Bound to $KEY in GNOME/" "$HOME/bin/dictate"

echo "== GNOME shortcut: $KEY"
P=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/dictate/
LIST=$($G get org.gnome.settings-daemon.plugins.media-keys custom-keybindings)
if [[ "$LIST" != *"$P"* ]]; then
  if [[ "$LIST" == "@as []" || "$LIST" == "[]" ]]; then NEW="['$P']"; else NEW="${LIST%]}, '$P']"; fi
  $G set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$NEW"
fi
S=org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$P
$G set $S name 'Dictate (local Whisper)'
$G set $S command "$HOME/bin/dictate"
$G set $S binding "$KEY"
$G list-recursively | grep -q "'$KEY'" && echo "(check nothing else uses $KEY: $G list-recursively | grep \"'$KEY'\")"

echo "Done. Click into a text box, tap $KEY, speak, tap $KEY again."
