# gpt-oss-20b skill library: sources

One library per model; `skilltree organize --skills-dir libraries/gpt-oss-20b` turns it into
`trees/gpt-oss-20b_combined-tool_v1`. Seed skills (brainstorming, skill-creator) are not included.

## Evolved by EvoSkill loops (gpt-oss-20b, tool mode, Great Lakes A40)

| Skill | Run | Program | How it was made |
|---|---|---|---|
| wiki-table-extractor | gpt-oss-20b_seal-hard-aligned_loop-tool_v1 | iter-skill-1 (38.5% vs base 20.7%, 30 q) | new skill, copied unchanged |

OfficeQA (gpt-oss-20b_officeqa-skillopt_loop-tool_v1): best program is `base`, so no skill is used.
The run predates the EvoSkill data-directory permission fix (2026-12-02): reads through the
`data_directories` symlink waited on permission prompts, so the loop could not improve on base.
Ran ~8 h (one job) before the loops were stopped on 2026-12-02.

The SealQA loop ran ~9 h (8 h job + a resume stopped early on 2026-12-02 to meet the deadline).
No LiveCodeBench or LiveMathematicianBench loops were run for gpt-oss-20b (no GPU time).

## Public top-up

The same 11 public skills as `libraries/qwen3.5-9b`, copied unchanged from there (originally
github.com/anthropics/skills at commit e4bb5d960d87126ff3b3a8af1a104b7db67560ba, 2026-11-16;
see qwen3.5-9b.sources.md for licenses and why each was chosen), so both models share the
public part of their libraries:

pdf, xlsx, docx, webapp-testing, mcp-builder, frontend-design, doc-coauthoring,
internal-comms, brand-guidelines, web-artifacts-builder, theme-factory.

Library: 12 skills (1 evolved + 11 public).
Tree: trees/gpt-oss-20b_combined-tool_v1, organized by gpt-oss-20b.
