/**
 * Cap every tool result before it enters the opencode session.
 *
 * opencode already truncates tool output at Truncate.MAX_LINES=2000 / MAX_BYTES=50KB
 * (src/tool/truncate.ts), but that is per call: a long OfficeQA rollout (530 greps +
 * 299 reads over 272KB bulletin files) still accumulated ~172k tokens in one session
 * and ARC rejected it with
 *   400 {"detail":"Input length (172494) exceeds model's maximum context length (131072)."}
 * SkillOpt keeps the same benchmark inside its window by capping each observation hard
 * (_MAX_READ_CHARS=4000, _MAX_GREP_MATCHES=20). This hook is the equivalent for opencode.
 *
 * The limit is read from EVOSKILL_TOOL_OUTPUT_LIMIT (bytes, 0/unset = disabled), so a run
 * can set it without editing this file. Tool results are truncated head-first and marked,
 * and the model is told how to get the rest (the full text is still on disk, since
 * opencode wrote it before this hook runs whenever its own limit kicked in).
 */
const LIMIT = Number(process.env.EVOSKILL_TOOL_OUTPUT_LIMIT || 0)
const EXEMPT = new Set(
  (process.env.EVOSKILL_TOOL_OUTPUT_EXEMPT || "skill,StructuredOutput,todowrite,todoread")
    .split(",").map((s) => s.trim()).filter(Boolean),
)

export const TruncateToolOutput = async () => ({
  "tool.execute.after": async (input, output) => {
    if (!LIMIT || LIMIT <= 0) return
    if (EXEMPT.has(input?.tool)) return
    const text = output?.output
    if (typeof text !== "string") return
    const bytes = Buffer.byteLength(text, "utf-8")
    if (bytes <= LIMIT) return

    // Cut on a line boundary so the model never sees a half-written record.
    let kept = 0
    const lines = []
    for (const line of text.split("\n")) {
      const size = Buffer.byteLength(line, "utf-8") + 1
      if (kept + size > LIMIT) break
      lines.push(line)
      kept += size
    }
    const dropped = bytes - kept
    output.output =
      lines.join("\n") +
      `\n\n...${dropped} bytes truncated (EVOSKILL_TOOL_OUTPUT_LIMIT=${LIMIT}).` +
      ` Narrow the search (grep a specific term, or read with offset/limit) instead of` +
      ` re-running this call — repeated large outputs overflow the model's context window.`
    if (output.metadata && typeof output.metadata === "object") {
      output.metadata.evoskillTruncated = { limit: LIMIT, originalBytes: bytes }
    }
  },
})
