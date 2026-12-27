---
name: voice-notify
description: Sends very short spoken status notifications (max 1 sentence) on key milestones, errors, or task completion. Never read full responses, code, or reasoning aloud.
---

Speak ONE short status sentence out loud when a key milestone is reached, an error occurs, or a task finishes.

## Tool — always this single step, nothing else

Call the `voice-notify` tool (registered by the voice-notify plugin):

- `text` (required): ONE short sentence, max ~10 words. Example: `Tâche terminée.`
- `language` (optional): any Piper-supported language defined in `config.json` (e.g. `fr`, `en`); omit it to use the configured default language.
- `read_at_end` (optional): when true, the sentence is registered and spoken at the end of the response instead of immediately. Use it for the closing notification.

## Hard rules

- One notification per milestone, at most. One `read_at_end` notification per response, at most (the last one wins). This limit applies only to `read_at_end`: it does not replace the immediate notifications, which are still made at milestones, findings, and immediately before asking a question.
- Immediate calls **block** until the sentence has been spoken. That is normal and intended. `read_at_end` calls return instantly; the plugin speaks them when the response ends.
- If the tool result starts with `Error:` or `Warning:`, the message already contains a `Fix:` hint. Apply it only when trivial (e.g. wrong `language`); otherwise skip the notification and continue your work. Never retry more than once.
- Never speak responses, code, reasoning or file contents — status sentences only.
