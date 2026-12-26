# voice-notify

OpenCode **skill** (not an app): this directory lives under `~/.config/opencode/skills/` and is loaded by every OpenCode session on this machine. Edits here affect all sessions globally — treat changes as shared config.

## Structure (short)

- `speak.py` — the whole engine: config → Piper TTS synthesis → in-memory WAV playback. Stdlib-only except piper.
- `config.json` — active voice config (default lang `fr`). `speak.py` deep-merges it over `DEFAULT_CONFIG` in code; if the file is invalid it silently falls back to defaults.
- `models/` — cached Piper voices (`.onnx` + `.onnx.json`). Auto-downloaded from `rhasspy/piper-voices` if missing; currently pre-downloaded, so no network at runtime.
- `start_projet_*.{bat,ps1}` / `stop-opencode.*` — personal machine-launch scripts, unrelated to the TTS feature. Each variant selects a machine-specific OpenCode config variant (in `~/.config/opencode/`) and external service endpoints; the scripts themselves are the place where such settings live.

## Dependencies & testing

- Requires `piper-tts` (imports `piper_tts`, falls back to legacy `piper.voice`),
  installed in the interpreter referenced by `<python-path>` in SKILL.md (see
  README Install). **Not installed globally** — install with
  `<python-path> -m pip install -r requirements.txt` before testing. No venv is
  used in this repo.
- Manual test: `<python-path> speak.py --lang fr --text "test"` (playback
  **blocks** until speech finishes; Windows uses `winsound`, no temp files).
- No tests, no lint/build config, no CI.

## Gotchas

- `.gitignore` intentionally keeps models (`*.onnx`, `*.onnx.json`) and launcher scripts (`*.bat`, `*.ps1`) out of git — they are machine-specific or large binaries, not bugs.
- Git state is partial: only `SKILL.md` + `.gitignore` were committed initially; `speak.py`, `config.json`, `models/` are untracked. Don't assume tracked = complete.
- Everything (docs, comments, console messages) is in **English** — keep it that way.
- Launchers create `tmp/` and `tools/` in this directory on startup and launch the OpenCode **desktop** exe with this folder as working directory. A `.venv/` must **not** be created here — if one appears, it is stale and can be deleted.
- **Convention: never document local-environment specifics** (machine names, LAN IPs, provider/endpoint URLs, personal config-file names, share paths) in `AGENTS.md`, code, or comments. Such settings belong only inside the launcher scripts themselves, never referenced or explained elsewhere.
- Piper model names must match `lang_REGION-dataset-quality.onnx` or the HF URL builder (`piper_voice_urls`) fails to parse them.
