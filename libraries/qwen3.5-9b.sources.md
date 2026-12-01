# Qwen3.5-9B skill library: sources

One library per model; `skilltree organize --skills-dir libraries/qwen3.5-9b` turns it into
`trees/qwen3.5-9b_combined-tool_v1`. Seed skills (brainstorming, skill-creator) are not included.

## Evolved by EvoSkill loops (Qwen3.5-9B, tool mode)

| Skill | Run | Program | How it was made |
|---|---|---|---|
| factual-precision-patterns | qwen3.5-9b_seal-hard-aligned_loop-tool_v1 | iter-skill-14 (38.8% vs base 32.0%, 30 q) | new skill, copied unchanged |
| answer-format-discipline | qwen3.5-9b_seal-hard-aligned_loop-tool_v1 | iter-skill-14 | new skill, copied unchanged |
| exact-entity-criteria-check | qwen3.5-9b_seal-hard-aligned_loop-tool_v1 | iter-skill-14 | the loop's additions to the `brainstorming` seed (iter-skill-4), lifted verbatim into their own skill; name, description and intro line written by hand |
| output-compliance-and-budget | qwen3.5-9b_officeqa_loop-tool_v1 | iter-skill-11 (11.1% vs base 0%, 9 q; tied with iter-skill-29) | the loop's additions to the `brainstorming` seed, lifted verbatim; name, description and intro line written by hand. The loop added no new skill. Selection score is 1/9, so this is not evidence of an improvement; the text refers to a JSON schema and "Program.yaml output_format" that do not exist in the task. |
| code-answer-format-check | qwen3.5-9b_livecodebench_loop-tool_v1 | iter-skill-13 (30%, 10 q; tied with iter-skill-11), taken 2026-12-01 while the loop was still running (~iteration 9 of 20) to meet the deadline | the loop's additions to the `brainstorming` seed, lifted verbatim (added lines of `git diff -U0 program/base program/iter-skill-13`; one unbalanced trailing code fence dropped, two blank lines restored at hunk joins); name, description and intro written by hand. The loop added no new skill. The text assumes a `{reasoning, final_answer}` JSON wrapper. |

LiveMathematicianBench (qwen3.5-9b_livemathematicianbench_loop-tool_v1): base tied the evolved
programs (27.3%, 11 q); by decision (2026-12-01) none of its skills are used and the benchmark is optional.

## Public top-up

From github.com/anthropics/skills at commit e4bb5d960d87126ff3b3a8af1a104b7db67560ba
(2026-11-16), Apache 2.0 per each skill's LICENSE.txt (doc-coauthoring has none; repo README),
copied unchanged with their supporting files:

pdf, xlsx, docx (documents and tables), webapp-testing, mcp-builder, frontend-design (code),
doc-coauthoring (structured writing workflow); then, to make the library larger at almost no
inject-mode cost (2026-12-01), the four smallest remaining skills: internal-comms, brand-guidelines,
web-artifacts-builder, theme-factory (~3k tokens together).

Library: 16 skills (5 evolved + 11 public), ~27k tokens of SKILL.md text in inject mode.
Tree: trees/qwen3.5-9b_combined-tool_v1, organized 2026-12-01 by Qwen3.5-9B (thinking off).

The first seven were chosen for plausible use on SealQA / OfficeQA / LiveCodeBench, the last four
for size only. Left out: claude-api (26k tokens, too large for inject mode), pptx (7k), skill-creator
(seed), algorithmic-art, canvas-design, slack-gif-creator, academy-guide, discernment-nudge.
