/**
 * SkillTree tool for opencode: hierarchical skill retrieval.
 *
 * Installed into an EvoSkill run as .opencode/tool/skilltree.ts (scripts/evoskill_new_run.sh,
 * SKILL_MODE=tree); opencode names the tool after the file. All tree logic lives in the
 * Python package (skilltree/navigator.py). This file only keeps one `skilltree.server`
 * process alive per opencode server and forwards calls to it over JSON lines, so the
 * embedding model loads once instead of on every call.
 *
 * Env (read when opencode loads the tool):
 *   SKILLTREE_PYTHON            interpreter with the skilltree package (default $SKILLTREE_DIR/.venv/bin/python)
 *   SKILLTREE_PATH              tree directory (default <cwd>/.skilltree)
 *   SKILLTREE_DESCRIPTION_FILE  tool description (default <cwd>/.opencode/skilltree-description.txt)
 *   SKILLTREE_EMBED_DEPTH / SKILLTREE_TOP_K / SKILLTREE_EMBED_MODEL / SKILLTREE_LOG  passed through
 */
import { tool } from "@opencode-ai/plugin"
import { spawn, type ChildProcessWithoutNullStreams } from "child_process"
import fs from "fs"
import path from "path"
import readline from "readline"

const CWD = process.cwd()
const TREE = process.env.SKILLTREE_PATH || path.join(CWD, ".skilltree")
const PYTHON =
  process.env.SKILLTREE_PYTHON ||
  path.join(process.env.SKILLTREE_DIR || path.join(process.env.HOME || "", "research", "SkillTree"), ".venv", "bin", "python")
const CALL_TIMEOUT_MS = Number(process.env.SKILLTREE_CALL_TIMEOUT_MS || 120000)

function readDescription(): string {
  const file = process.env.SKILLTREE_DESCRIPTION_FILE || path.join(CWD, ".opencode", "skilltree-description.txt")
  try {
    return fs.readFileSync(file, "utf8").trim()
  } catch {
    return "Find and load skills from a hierarchical skill library. Start with `query` describing the kind of method you need; then continue with `parent` (and optionally `child`) using names from the result to go deeper or load a skill. Use `query` only to start a search, never to continue one."
  }
}

type Pending = { resolve: (v: any) => void; reject: (e: Error) => void; timer: ReturnType<typeof setTimeout> }

class Bridge {
  private proc: ChildProcessWithoutNullStreams | null = null
  private ready: Promise<void> | null = null
  private pending = new Map<number, Pending>()
  private nextId = 1

  private start(): Promise<void> {
    const proc = spawn(PYTHON, ["-m", "skilltree.server"], {
      env: { ...process.env, SKILLTREE_PATH: TREE },
      stdio: ["pipe", "pipe", "pipe"],
    })
    this.proc = proc
    let stderr = ""
    proc.stderr.on("data", (d) => {
      stderr = (stderr + d.toString()).slice(-4000)
    })
    const ready = new Promise<void>((resolve, reject) => {
      const lines = readline.createInterface({ input: proc.stdout })
      lines.on("line", (line) => {
        let msg: any
        try {
          msg = JSON.parse(line)
        } catch {
          return
        }
        if ("ready" in msg) {
          msg.ready ? resolve() : reject(new Error(msg.error || "skilltree server failed to start"))
          return
        }
        const p = this.pending.get(msg.id)
        if (!p) return
        clearTimeout(p.timer)
        this.pending.delete(msg.id)
        p.resolve(msg)
      })
      proc.on("exit", (code) => {
        const err = new Error(`skilltree server exited (code ${code}): ${stderr.trim().split("\n").slice(-5).join(" | ")}`)
        reject(err)
        for (const p of this.pending.values()) {
          clearTimeout(p.timer)
          p.reject(err)
        }
        this.pending.clear()
        this.proc = null
        this.ready = null // next call respawns
      })
      proc.on("error", reject)
    })
    return ready
  }

  async call(req: Record<string, unknown>): Promise<any> {
    if (!this.ready) this.ready = this.start()
    await this.ready
    const id = this.nextId++
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id)
        reject(new Error(`skilltree call timed out after ${CALL_TIMEOUT_MS}ms`))
      }, CALL_TIMEOUT_MS)
      this.pending.set(id, { resolve, reject, timer })
      this.proc!.stdin.write(JSON.stringify({ id, ...req }) + "\n")
    })
  }
}

const bridge = new Bridge()
// Warm up at load so the first model call does not pay for the embedder (~seconds).
bridge.call({ ping: true }).catch(() => {})

export default tool({
  description: readDescription(),
  args: {
    query: tool.schema
      .string()
      .optional()
      .describe("Starts a new search: describe the kind of skill/method you need (not the question's facts, not a web search). Use only to begin a traversal."),
    parent: tool.schema
      .string()
      .optional()
      .describe("Continues a traversal: a name exactly as an earlier result printed it. A category lists its entries; a skill is loaded in full."),
    child: tool.schema
      .string()
      .optional()
      .describe("Optional, only with `parent`: return just this one entry under `parent` (a skill is loaded in full)."),
  },
  async execute(args, ctx) {
    const res = await bridge.call({
      query: args.query ?? null,
      parent: args.parent ?? null,
      child: args.child ?? null,
      session: ctx.sessionID,
    })
    ctx.metadata({ title: `SkillTree ${res.meta?.action ?? ""}`.trim(), metadata: res.meta ?? {} })
    return res.output
  },
})
