# voice-notify

An [OpenCode](https://opencode.ai) **skill** that gives the agent a voice: on key
milestones, findings, errors, or task completion it speaks a very short status
sentence (max 1 sentence) out loud. Speech is generated **fully locally** with
[Piper TTS](https://github.com/rhasspy/piper) — no cloud services, no audio files
written to disk.

The agent never calls the engine directly: it calls the `voice-notify` tool,
which is registered by the plugin (the orchestrator). The plugin runs the Python
engine (`speak.py`) and can defer one sentence to the end of the response —
something the agent itself cannot do, because tool calls always happen before
the final text.

## Usage

The agent calls the `voice-notify` tool (see `SKILL.md`):

- `text` (required) — one short sentence, max ~10 words.
- `language` (optional) — any language Piper supports, as long as a voice for it is
  defined in `config.json` (`fr`, `en`, …); falls back to `default_lang` when
  omitted or unknown.
- `read_at_end` (optional) — registers the sentence and speaks it when the
  execution ends (succeeded, failed or interrupted) instead of immediately.

Immediate calls block until the sentence has been spoken. The tool returns one
line: `Spoke [lang]: <text>`, or `Error: <cause> Fix: <action>`.

For manual testing, the engine can still be run directly:

```bash
<python_path> speak.py --lang fr --text "Tâche terminée."
```

## How it works

The plugin registers the `voice-notify` tool. On an immediate call it runs
`speak.py`, which reads `config.json`, picks the voice for the requested
language, downloads the Piper model from
[`rhasspy/piper-voices`](https://huggingface.co/rhasspy/piper-voices) if it is
not already cached in `models/`, synthesizes the sentence to an in-memory WAV
and plays it — `winsound` on Windows, or the first available player (`paplay`,
`aplay`, `ffplay`, `mpv`) on Linux. On a `read_at_end` call the tool returns
instantly and stores the sentence in memory; the plugin speaks it when the
session execution ends, whatever the reason.

## Configuration (`config.json`)

| Key | Default | Meaning |
|---|---|---|
| `python_path` | — | Full path of the Python interpreter that runs `speak.py` (must have `piper-tts` installed). |
| `default_lang` | `fr` | Language used when `language` is omitted or unknown. |
| `models_dir` | `models` | Model cache dir; relative paths resolve against the skill dir. |
| `auto_download` | `true` | Download missing Piper models from Hugging Face. |
| `speed` | `1.0` | Speech rate multiplier (>1 faster, <1 slower). |
| `hf_base_url` | piper-voices on HF | Override the model download base URL. |
| `voices.<lang>.model` | — | Piper model file name, must match `<lang>_<REGION>-<dataset>-<quality>.onnx` (the HF URL builder parses it). |
| `voices.<lang>.speaker` | `0` | Speaker id (only used by multi-speaker models). |

See <https://rhasspy.github.io/piper/speakers/> for available voices.

## Install

1. Clone the skill into the OpenCode skills folder:

   ```bash
   git clone https://github.com/BruceRol/opencode-voice-notify ~/.config/opencode/skills/voice-notify
   cd ~/.config/opencode/skills/voice-notify
   ```

2. Install `piper-tts` into the interpreter you chose, and set its full path as
   `python_path` in `config.json`. On Windows prefer `python` or a full path —
   `python3` may resolve to the Microsoft Store alias.

3. Install the plugin by copying the plugin file into the OpenCode plugins
   folder (project `.opencode/plugins/voice-notify/`, or the global equivalent):

   Linux / macOS:

   ```bash
   mkdir -p .opencode/plugins/voice-notify
   cp plugin/index.ts .opencode/plugins/voice-notify/
   ```

   Windows (PowerShell):

   ```powershell
   mkdir .opencode\plugins\voice-notify
   copy plugin\index.ts .opencode\plugins\voice-notify\
   ```

   Do **not** copy `config.json` there: its single source of truth is the
   skill folder (`~/.config/opencode/skills/voice-notify/config.json`), which
   is also what `speak.py` reads. A stray copy in the plugin folder is ignored.
   The plugin has no npm dependencies (Node builtins only). `config.json` is
   read once when the plugin loads — changes require an OpenCode restart.

## Making OpenCode use the skill

Add this rule to `AGENTS.md` (global `~/.config/opencode/AGENTS.md` or project
`AGENTS.md`):

> Use the voice-notify tool for short status sentences whenever the user's
> attention may be needed (they may be looking away or OpenCode may be running
> in the background). Call it immediately at significant milestones and
> findings, and immediately before asking a question. End every response with
> one `read_at_end` closing sentence; that closing sentence does not replace
> the others.

Or ask OpenCode to add it for you:

> Add a rule to AGENTS.md: use the voice-notify tool for short status
> sentences whenever the user's attention may be needed (they may be looking
> away or OpenCode may be in the background), calling it immediately at
> significant milestones and findings and immediately before asking a question,
> and ending every response with one `read_at_end` closing sentence that does
> not replace the others.
