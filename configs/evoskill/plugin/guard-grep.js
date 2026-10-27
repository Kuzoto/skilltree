/**
 * Refuse grep calls whose raw ripgrep output would take down the opencode server,
 * and let every other call run through opencode's default grep untouched.
 *
 * opencode 1.3.3's grep (src/tool/grep.ts) reads ripgrep's entire stdout into one
 * string, splits it into lines and stats each match, and only then keeps 100 matches.
 * Cost scales with the number of matching lines: on OfficeQA, the pattern "| 1984 |"
 * (regex alternation with empty branches, so it matches every line) produced 4.7M
 * lines / ~1GB, and one call took the server from 0.5GB to 7.3GB RSS and froze it
 * (reproduced in results/grep_repro/7617225; crashed run 7579104). Output truncation
 * (truncate-tool-output.js) cannot help: it runs after this buffering.
 *
 * Before the real grep runs, this hook runs the same ripgrep command and counts the
 * output as it streams, holding none of it. If it passes the line or byte limit the
 * hook kills ripgrep and throws, which opencode returns to the model as the tool's
 * error, so the model can retry with a narrower search. Under the limits nothing is
 * changed: the default grep runs with the model's arguments.
 *
 * Limits (env, read at startup): EVOSKILL_GREP_MAX_LINES (default 200000; normal OfficeQA
 * greps peak at ~20k matches) and EVOSKILL_GREP_MAX_BYTES (default 512MB).
 * EVOSKILL_GREP_PROBE_TIMEOUT_MS (default 60000): if the count takes longer, the call is
 * allowed through unchanged (fail open).
 */
import path from "path"
import fs from "fs"

const MAX_LINES = Number(process.env.EVOSKILL_GREP_MAX_LINES || 200000)
const MAX_BYTES = Number(process.env.EVOSKILL_GREP_MAX_BYTES || 512 * 1024 * 1024)
const TIMEOUT_MS = Number(process.env.EVOSKILL_GREP_PROBE_TIMEOUT_MS || 60000)

// Same lookup as opencode's Ripgrep.filepath(): rg on PATH, else the copy opencode
// downloads to Global.Path.bin = $XDG_CACHE_HOME/opencode/bin (~/.cache/opencode/bin).
function ripgrep() {
  const system = Bun.which("rg")
  if (system) return system
  const cacheHome = process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache")
  const own = path.join(cacheHome, "opencode", "bin", "rg")
  return fs.existsSync(own) ? own : null
}

function matchesEmpty(pattern) {
  try {
    return new RegExp(pattern).test("")
  } catch {
    return false
  }
}

async function measure(rg, args) {
  const proc = Bun.spawn([rg, ...args], { stdout: "pipe", stderr: "ignore" })
  let lines = 0
  let bytes = 0
  let over = false
  const timer = setTimeout(() => proc.kill(), TIMEOUT_MS)
  try {
    for await (const chunk of proc.stdout) {
      bytes += chunk.length
      for (let i = 0; i < chunk.length; i++) if (chunk[i] === 10) lines++
      if (lines > MAX_LINES || bytes > MAX_BYTES) {
        over = true
        proc.kill()
        break
      }
    }
  } finally {
    clearTimeout(timer)
  }
  await proc.exited
  return { lines, bytes, over }
}

export const GuardGrep = async ({ directory }) => {
  const rg = ripgrep()
  console.error(rg ? `[guard-grep] active: rg=${rg} max_lines=${MAX_LINES} max_bytes=${MAX_BYTES}`
                   : "[guard-grep] DISABLED: ripgrep not found")
  return {
    "tool.execute.before": async (input, output) => {
      if (input?.tool !== "grep" || !rg) return
      const args = output?.args || {}
      if (!args.pattern) return

      // Mirror opencode's grep invocation exactly (tool/grep.ts).
      let searchPath = args.path || directory
      if (!path.isAbsolute(searchPath)) searchPath = path.resolve(directory, searchPath)
      const rgArgs = ["-nH", "--hidden", "--no-messages", "--field-match-separator=|",
                      "--regexp", args.pattern]
      if (args.include) rgArgs.push("--glob", args.include)
      rgArgs.push(searchPath)

      const m = await measure(rg, rgArgs)
      if (!m.over) return

      const size = m.bytes >= 1 << 20 ? `${(m.bytes / (1 << 20)).toFixed(0)}MB` : `${m.bytes} bytes`
      let msg =
        `grep refused: this search matches more than ${m.lines.toLocaleString()} lines ` +
        `(${size}+) and was stopped before running, because a result this large exhausts ` +
        `the tool server's memory. Use a more specific pattern, a narrower path, or an ` +
        `include filter for specific files.`
      if (matchesEmpty(args.pattern)) {
        msg +=
          ` Note: the pattern is a regular expression and matches the empty string, so it ` +
          `matches every line. "|" means OR; to search for a literal "|", escape it as "\\|" ` +
          `(e.g. "\\| 1984 \\|").`
      }
      throw new Error(msg)
    },
  }
}
