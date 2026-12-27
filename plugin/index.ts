// voice-notify plugin — orchestrator between the agent and speak.py.
//
// Registers the `voice-notify` tool. Immediate calls spawn the engine
// (speak.py) and block until the sentence has been spoken. Calls with
// read_at_end register the sentence in memory and speak it when the
// execution ends (succeeded, failed or interrupted), so the closing
// notification happens after the final message, not before it.
//
// Zero npm dependencies: node builtins only. Install by copying this file
// and config.json to .opencode/plugins/voice-notify/ (see README.md).

import { Plugin } from "@opencode/plugin"
import { spawn } from "node:child_process"
import { existsSync, readFileSync } from "node:fs"
import { homedir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const DEFAULT_SKILL_DIR = join(homedir(), ".config", "opencode", "skills", "voice-notify")

interface Config {
  pythonPath: string
  defaultLang: string
  skillDir: string
}

// config.json is read from the plugin folder first, then from the standard
// skill location. speak.py is resolved in the folder where config.json was
// found, falling back to the standard skill location.
function loadConfig(): Config {
  const here = dirname(fileURLToPath(import.meta.url))
  for (const dir of [here, DEFAULT_SKILL_DIR]) {
    const configPath = join(dir, "config.json")
    if (!existsSync(configPath)) continue
    try {
      const raw = JSON.parse(readFileSync(configPath, "utf-8"))
      return {
        pythonPath: typeof raw.python_path === "string" ? raw.python_path : "",
        defaultLang: typeof raw.default_lang === "string" ? raw.default_lang : "en",
        skillDir: existsSync(join(dir, "speak.py")) ? dir : DEFAULT_SKILL_DIR,
      }
    } catch {
      // invalid config in this location, try the next one
    }
  }
  return { pythonPath: "", defaultLang: "en", skillDir: DEFAULT_SKILL_DIR }
}

export default Plugin.define({
  id: "voice-notify",
  async setup(ctx) {
    const config = loadConfig()
    const pending = new Map<string, { lang: string; text: string }>()

    async function speak(lang: string, text: string): Promise<string> {
      if (!config.pythonPath) {
        return "Error: python_path is not set in config.json. Fix: add the full path of a Python interpreter with piper-tts installed."
      }
      const script = join(config.skillDir, "speak.py")
      if (!existsSync(script)) {
        return `Error: speak.py not found in ${config.skillDir}. Fix: reinstall the skill (see README.md).`
      }
      return new Promise((resolve) => {
        const child = spawn(config.pythonPath, [script, "--lang", lang, "--text", text])
        let out = ""
        let err = ""
        child.stdout.on("data", (d) => (out += d))
        child.stderr.on("data", (d) => (err += d))
        child.on("error", (e) =>
          resolve(`Error: failed to run speak.py (${e.message}). Fix: check python_path in config.json.`),
        )
        child.on("close", (code) => resolve((out || err || `Error: speak.py exited with code ${code}.`).trim()))
      })
    }

    // Deferred notifications: spoken when the execution ends, whatever the reason.
    void (async () => {
      const controller = new AbortController()
      for await (const event of ctx.event.subscribe({
        types: ["session.execution.succeeded", "session.execution.failed", "session.execution.interrupted"],
        signal: controller.signal,
      })) {
        const entry = pending.get(event.data.sessionID)
        if (!entry) continue
        pending.delete(event.sessionID)
        await speak(entry.lang, entry.text)
      }
    })()

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "voice-notify",
        description:
          "Speak one short status sentence out loud. Use at milestones, findings, or errors; set read_at_end for the closing sentence of the response.",
        input: {
          type: "object",
          properties: {
            language: { type: "string", description: "Language code (fr, en). Optional, defaults to config default_lang." },
            text: { type: "string", description: "One short sentence, max ~10 words." },
            read_at_end: { type: "boolean", description: "Register the sentence to be spoken at the end of the response instead of immediately." },
          },
          required: ["text"],
          additionalProperties: false,
        },
        execute: async (input, context) => {
          const text = String(input.text ?? "").trim()
          if (!text) return { content: "Skipped: text was empty, nothing spoken." }
          const lang = (input.language ? String(input.language) : config.defaultLang).toLowerCase()
          if (input.read_at_end) {
            pending.set(context.sessionID, { lang, text }) // last-wins, one per response
            return { content: `Registered for end of response [${lang}]: ${text}` }
          }
          return { content: await speak(lang, text) }
        },
      })
    })
  },
})
