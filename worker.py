"""Dictation worker: loads Whisper while you talk, then transcribes and types.

Started by ~/bin/dictate when recording begins. Waits for the recorder
process to exit (second key press), transcribes the WAV locally, and types
the text into the focused window with xdotool. Never presses Enter.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

STATE = Path(sys.argv[1])
WAV = STATE / "rec.wav"
REC_PID = STATE / "rec.pid"
# Word lists live in the voice-dictation folder (in Dropbox), so every machine
# shares them. install.sh records that folder's path next to this file.
_src = Path(__file__).parent / "source_dir"
CONF = Path(_src.read_text().strip()) if _src.exists() else Path.home() / ".config" / "dictate"
# Local model copy (downloaded with curl; the HF Python downloader stalls here).
MODEL = os.environ.get("DICTATE_MODEL",
                       str(Path(__file__).parent / "models" / "base.en"))  # small.en: ~5s, base.en: ~1.8s
MAX_SECONDS = 300  # safety stop if the second key press never comes


def notify(msg, urgency="low"):
    subprocess.run(
        ["notify-send", "-a", "Dictate", "-u", urgency, "-t", "2500",
         "-h", "string:x-canonical-private-synchronous:dictate", "Dictate", msg],
        check=False,
    )


def sound(name):
    subprocess.Popen(["pw-play", f"/usr/share/sounds/freedesktop/stereo/{name}.oga"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def rec_alive():
    try:
        pid = int(REC_PID.read_text())
        os.kill(pid, 0)
        return pid
    except (FileNotFoundError, ValueError, ProcessLookupError):
        return None


def load_vocab():
    f = CONF / "vocab.txt"
    if not f.exists():
        return None
    # Drop comments line by line BEFORE splitting on commas; otherwise pieces
    # of comment lines that contain commas leak into the prompt.
    lines = [ln.split("#", 1)[0] for ln in f.read_text().splitlines()]
    terms = [t.strip() for t in re.split(r"[,\n]", "\n".join(lines)) if t.strip()]
    return ("Glossary: " + ", ".join(terms) + ".") if terms else None


def load_audio(path):
    # Read the 16 kHz mono s16 WAV directly. No ffmpeg (only in conda, not on
    # GNOME's PATH) and no PyAV (incompatible with this faster-whisper).
    import wave
    import numpy as np
    with wave.open(str(path)) as w:
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def apply_replacements(text):
    f = CONF / "replacements.tsv"
    if not f.exists():
        return text
    for line in f.read_text().splitlines():
        if not line.strip() or line.startswith("#") or "\t" not in line:
            continue
        wrong, right = line.split("\t", 1)
        text = re.sub(rf"\b{re.escape(wrong.strip())}\b", right.strip(), text,
                      flags=re.IGNORECASE)
    return text


# ydotool types US-keyboard characters only; swap common symbols for ASCII.
ASCII_SWAPS = {"±": "+/-", "µ": "u", "μ": "u", "Å": "A", "°": " deg", "×": "x",
               "–": "-", "—": " - ", "‘": "'", "’": "'", "“": '"', "”": '"', "…": "..."}


def to_ascii(text):
    import unicodedata
    for k, v in ASCII_SWAPS.items():
        text = text.replace(k, v)
    # é -> e etc.; anything still non-ASCII is dropped rather than garbled.
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def type_text(text):
    """Type into the focused window. X11: xdotool. Wayland: ydotool.

    xdotool can't type into native Wayland windows, so Wayland uses ydotool,
    which types through a virtual keyboard (US layout only). Text goes in via
    stdin so ydotool doesn't interpret backslash escapes.
    """
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        env = dict(os.environ)
        env.setdefault("YDOTOOL_SOCKET", "/run/ydotoold/socket")
        r = subprocess.run(["ydotool", "type", "--key-delay", "1", "--key-hold", "1", "--file", "-"],
                           input=to_ascii(text), text=True, env=env, check=False,
                           capture_output=True)
        if r.returncode != 0:
            notify(f"ydotool failed: {(r.stderr or r.stdout).strip()[:120]}", urgency="critical")
    else:
        subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "1", "--", text],  # 1 ms: tested intact in Claude Code
                       check=False)


def main():
    # Load the model while the user is still talking, to hide the load time.
    from faster_whisper import WhisperModel
    model = WhisperModel(MODEL, device="cpu", compute_type="int8",
                         cpu_threads=min(8, os.cpu_count() or 4))

    start = time.time()
    while (pid := rec_alive()):
        if time.time() - start > MAX_SECONDS:
            os.kill(pid, 15)
            notify("Stopped after 5 minutes")
        time.sleep(0.05)
    time.sleep(0.15)  # let the recorder finish writing the file

    if not WAV.exists() or WAV.stat().st_size < 8000:
        notify("Nothing recorded")
        return

    t0 = time.time()
    segments, _ = model.transcribe(
        load_audio(WAV), language="en", beam_size=1, vad_filter=True,
        initial_prompt=load_vocab(),
    )
    text = " ".join(s.text.strip() for s in segments)
    text = re.sub(r"\s+", " ", text).strip()  # no newlines: never submit
    text = apply_replacements(text)
    dt = time.time() - t0

    if not text:
        notify("Didn't catch anything")
        return

    type_text(text)
    sound("message")
    (STATE / "last.txt").write_text(text + "\n")
    with open(STATE / "timing.log", "a") as log:
        log.write(f"{time.strftime('%F %T')} transcribe={dt:.2f}s chars={len(text)}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # surface failures instead of failing silently
        notify(f"Error: {e}", urgency="critical")
        raise
    finally:
        (STATE / "worker.pid").unlink(missing_ok=True)
