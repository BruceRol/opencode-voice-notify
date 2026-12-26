---
name: voice-notify
description: Sends very short spoken status notifications (max 1 sentence) on key milestones, errors, or task completion. Never read full responses, code, or reasoning aloud.
---

Speak ONE short status sentence out loud when a key milestone is reached, an error occurs, or a task finishes.

## Command — always this single step, nothing else

```bash
"<python-path>" "<path-to-skill>/speak.py" --lang "<fr|en>" --text "<one short sentence>"
```

- `<python-path>`: full path of the Python interpreter that has `piper-tts` installed, set once at install time (see README.md). Never use a bare `python` or `python3`.
- `<path-to-skill>`: replace with this skill's folder (the folder containing this SKILL.md).
- `--text` (required): ONE short sentence, max ~10 words. Example: `Tâche terminée.`
- `--lang` (optional): omit it to use the configured default language.
- Success prints exactly one line: `Spoke [lang]: <text>`.
- Pass the sentence as plain quoted text; never write it to a temp file and never pipe it. Accented text (é, à, ...) is fine — if a shell layer mangles the encoding, the script auto-corrects it and says so in a `Warning:`.

## Hard rules

- One notification per milestone, at most.
- The command **blocks** until the sentence has been spoken. That is normal and intended: run it directly and let it finish. Never background it (`&`, `Start-Process`, jobs), never add timeouts or retries, never use wrapper scripts or temp files.
- If the output starts with `Error:` or `Warning:`, the message already contains a `Fix:` hint. Apply it only when trivial (e.g. wrong `--lang`); otherwise skip the notification and continue your work. Never retry more than once.
- Never speak responses, code, reasoning or file contents — status sentences only.
