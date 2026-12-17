# Voice dictation (local Whisper, push-to-talk)

Talk instead of type, in Claude Code or any window. Tap **F9**, speak, tap **F9** again.
The text is typed where the cursor is, about 2 s later. It never presses Enter.
Audio stays on the machine; nothing is sent to the cloud.

Built because Claude Code's own voice mode needs a claude.ai login.

**Status:** tested and working with **F9** on:
- **ASUS S13** (Ubuntu 24.04, GNOME on X11), 2026-12-17
- **Dell Precision 7820** workstation (Ubuntu 26.04, GNOME on **Wayland**, typing via ydotool), 2026-12-17

## Install on another computer (Ubuntu GNOME, X11)

```bash
sudo apt install pipewire-bin xdotool libnotify-bin   # usually already there
cd ~/"BNL.GOV Dropbox/Esther Tsai/BNL/software/voice-dictation"   # adjust to your Dropbox path
bash install.sh          # or: bash install.sh F8   to use another key
```

It uses `uv` if installed; otherwise `python3 -m venv` (needs `sudo apt install python3-venv`; works on Python 3.14). It is safe to re-run.
macOS would need a different typing tool and shortcut setup; not done yet.

## Wayland (e.g. Ubuntu 26.04, which has no X11 session)

`xdotool` can't type into Wayland windows, so on Wayland the worker types with **ydotool** instead (picked automatically from `XDG_SESSION_TYPE`). One-time setup, before `install.sh`:

```bash
sudo apt install ydotool python3-venv
cd ~/"BNL.GOV Dropbox/Esther Tsai/BNL/software/voice-dictation"
sed "s/@UID@/$(id -u)/g" ydotoold.service | sudo tee /etc/systemd/system/ydotoold.service
sudo systemctl daemon-reload && sudo systemctl enable --now ydotoold
systemctl --user mask ydotool      # the package's own user service; not used
bash install.sh
```

- **Don't** add yourself to the `input` group as the ydotool package suggests: that also lets any program read every keyboard. `ydotoold.service` runs the daemon as a keyboard-only system service whose socket (`/run/ydotoold/socket`, mode 0600) belongs to you alone.
- ydotool types **US-keyboard characters only**. The worker swaps common symbols (± → +/-, Å → A, µ → u, curly quotes → straight) and drops anything else non-ASCII.
- Any program you run can now type into any window. Don't let AI agents run `ydotool`.

## Hardware (no GPU needed)

Runs on the CPU only. A GPU is not used, and the S13's integrated Intel graphics are not used either.

| | Tested machine: ASUS Zenbook S13 (UX5304VA) |
|---|---|
| CPU | Intel Core i7-1355U, a 15 W laptop chip (10 cores / 12 threads, AVX2) |
| RAM | 30 GB total; dictation uses about **370 MB** while running |
| GPU | none (Intel Iris Xe integrated, not used) |
| Disk | about 140 MB for the `base.en` model, plus the Python env |
| Speed | `base.en` about **1.8 s** per clip; `small.en` about 5 s |

Rough guide for other machines:
- Any x86-64 CPU from about 2015 on (with AVX2) should work; 4 GB of free RAM is plenty.
- A desktop or workstation CPU should be as fast or faster than this laptop.
- An older or weaker CPU: stay on `base.en`, or try `tiny.en`.
- A machine with an NVIDIA GPU could run the bigger, more accurate models fast. That isn't set up here; it would need CUDA and `device="cuda"` in `worker.py`.

## Using it

- **Tap** the key; don't hold it. One beep = recording, another beep = stopped, a chime = typed.
- Always read the text before pressing Enter.
- Wrong word every time? Add the term to `vocab.txt`, or a fix (`wrong<TAB>right`)
  to `replacements.tsv`, both in this folder. Takes effect on the next key press.

## Your word lists (shared across your machines)

| File | What | Shared? |
|---|---|---|
| `vocab.example.txt`, `replacements.example.tsv` | starter templates | yes, tracked |
| `vocab.txt`, `replacements.tsv` | **your** lists, used on every machine | no: git-ignored, synced only by Dropbox |

`install.sh` creates your lists from the templates the first time and records this
folder's path in `~/.local/share/voice-dictation-local/source_dir`. The worker reads the lists straight
from here, so every computer uses the same lists and an edit on one shows up on the
others. (Older installs kept lists in `~/.config/dictate/`; the installer removes those
if they're identical, or tells you to merge them if not.)

- **Vocab** = hints Whisper reads *before* transcribing (only the last ~220 tokens count;
  most important terms at the bottom).
- **Replacements** = find-and-replace *after* transcribing (whole words, any case).
  Add one only after seeing the same mistake twice, and never for common words.

## How it works

| Piece | Where |
|---|---|
| Shortcut script (start/stop) | `~/bin/dictate` |
| Worker (loads model while you talk, transcribes, types) | `~/.local/share/voice-dictation-local/worker.py` |
| Python env + model (`faster-whisper`, `base.en`, CPU int8) | `~/.local/share/voice-dictation-local/` |
| Path to this folder (where your word lists are) | `~/.local/share/voice-dictation-local/source_dir` |
| Logs, last text, timings | `/run/user/$UID/dictate/` |
| Wayland only: ydotool daemon | `/etc/systemd/system/ydotoold.service` (from `ydotoold.service` here) |

Speed on the S13 (CPU only): `base.en` about 1.8 s per clip, `small.en` about 5 s.
To change the model, edit the `MODEL` line in `worker.py`.

## Gotchas we hit (S13)

- **Conda shadows system tools.** Miniconda's `gsettings` writes a file GNOME ignores, so use `/usr/bin/gsettings`.
  Its `ffmpeg` is not on GNOME's PATH, so the worker reads the WAV with Python instead.
- **Key auto-repeat:** GNOME runs the shortcut for every repeat while a key is held. The script ignores presses within 0.8 s of each other.
- **Hugging Face's Python downloader stalled.** `curl` on the same URL works, so the installer uses curl.
- **PyAV is incompatible** with this faster-whisper version, so it isn't used for decoding.
- **Stop with `SIGTERM`, not `SIGINT`:** background jobs ignore SIGINT.
- **Ctrl+Space** may clash with IBus input switching; F9 was free.

## Next steps if needed

Faster still: streaming transcription through a cloud speech service, so the text is ready as you stop talking. The audio would then leave the machine.
