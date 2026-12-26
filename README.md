# voice-notify

An [OpenCode](https://opencode.ai) **skill** that gives the agent a voice: on key
milestones, errors, or task completion it speaks a very short status sentence
(max 1 sentence) out loud. Speech is generated **fully locally** with
[Piper TTS](https://github.com/rhasspy/piper) — no cloud services, no audio files
written to disk.

## Usage

Invoke via the skill (see `SKILL.md`), or directly (`<python-path>` is the
interpreter chosen at install time):

```bash
<python-path> speak.py --lang fr --text "Tâche terminée."
<python-path> speak.py --text "Task finished."          # --lang omitted -> config default_lang
```

- `--lang, -l` — language code; optional, falls back to `default_lang` from `config.json` (a `Warning:` line says so).
- `--text, -t` — the short sentence to speak (required). Multi-word text may be left unquoted; the words are joined with spaces.
- On success prints one line to stdout: `Spoke [lang]: <text>`.
- On failure prints one line to stderr: `Error: <cause> Fix: <action>` and exits non-zero.
- Playback **blocks** until the speech has finished (by design — do not background it).

## How it works

```
config.json → resolve voice → ensure model files → Piper TTS → in-memory WAV → play
```

1. `config.json` is loaded and merged over the built-in `DEFAULT_CONFIG` in
   `speak.py` (invalid or missing config falls back silently to defaults).
2. The voice for the requested language is resolved; if its Piper model is not
   cached in `models/`, it is downloaded from the
   [`rhasspy/piper-voices`](https://huggingface.co/rhasspy/piper-voices)
   Hugging Face repo (disable with `"auto_download": false`).
3. Piper synthesizes the text to an in-memory WAV (`speed` maps to Piper's
   `length_scale = 1/speed`).
4. Audio plays via `winsound` on Windows (no temp file), or via
   `paplay` / `aplay` / `ffplay` / `mpv` (first found) on Linux.

## Configuration (`config.json`)

| Key | Default | Meaning |
|---|---|---|
| `default_lang` | `fr` | Language used when `--lang` is omitted or unknown. |
| `models_dir` | `models` | Model cache dir; relative paths resolve against the skill dir. |
| `auto_download` | `true` | Download missing Piper models from Hugging Face. |
| `speed` | `1.0` | Speech rate multiplier (>1 faster, <1 slower). |
| `hf_base_url` | piper-voices on HF | Override the model download base URL. |
| `voices.<lang>.model` | — | Piper model file name, must match `<lang>_<REGION>-<dataset>-<quality>.onnx` (the HF URL builder parses it). |
| `voices.<lang>.speaker` | `0` | Speaker id (only used by multi-speaker models). |

See <https://rhasspy.github.io/piper/speakers/> for available voices.

## Install

1. Pick the Python interpreter the skill will run with, and install the
   dependency **into that interpreter**:

   ```bash
   <python-path> -m pip install -r requirements.txt   # piper-tts
   ```

2. Set `<python-path>` in the SKILL.md command line to the full path of that
   interpreter, e.g. `C:\Users\you\AppData\Local\Programs\Python\Python313\python.exe`
   or `/usr/bin/python3`. On Windows prefer `python` or a full path — `python3`
   may resolve to the Microsoft Store alias and open an install page instead of
   running.

3. First run downloads the Piper voices into `models/` (one-time, unless
   `auto_download` is disabled).

No virtualenv is used in this repo.

## Project layout

| Path | Role |
|---|---|
| `SKILL.md` | Skill definition shown to the agent. |
| `speak.py` | Entire TTS engine (stdlib + piper only). |
| `config.json` | Voice configuration. |
| `requirements.txt` | Python dependencies. |
| `models/` | Cached Piper models (`.onnx` + `.onnx.json`) — gitignored, auto-downloaded if missing. |
| `start_projet_*.bat/.ps1`, `stop-opencode.bat/.ps1` | Personal machine-launch helper scripts (untracked by design: they contain machine-specific settings). Not part of the skill. |
| `AGENTS.md` | Working notes for AI agents editing this repo. |

## Notes

- All messages, comments and docs are in English.
- The `models/` directory and launcher scripts are intentionally untracked.
- Errors go to stderr; the process exits non-zero on failure so the caller can
  detect a failed notification.
