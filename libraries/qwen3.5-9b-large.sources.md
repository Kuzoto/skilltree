# Qwen3.5-9B skill library, large (library-size experiment)

The 16 skills of `libraries/qwen3.5-9b` (see `qwen3.5-9b.sources.md`) plus 24 skills unrelated to
SealQA, all copied unchanged with their supporting files. 40 skills, 94.5k tokens of SKILL.md text
(Qwen tokenizer): too large for inject mode (first call ~105k of the 131k limit); kept on purpose
(decision 2026-12-01). The useful skills are the same as in small/medium, so changes reflect size.

| Source | Commit | License | Skills |
|---|---|---|---|
| github.com/anthropics/skills | e4bb5d960d87126ff3b3a8af1a104b7db67560ba | Apache 2.0 per skill LICENSE.txt | academy-guide, algorithmic-art, canvas-design, discernment-nudge, pptx, slack-gif-creator (the rest of the repo except claude-api, 19k tokens, and the seed skill-creator) |
| github.com/obra/superpowers | 22f0b46 (2026-11-03) | MIT | dispatching-parallel-agents, executing-plans, finishing-a-development-branch, receiving-code-review, requesting-code-review, subagent-driven-development, systematic-debugging, test-driven-development, using-git-worktrees, verification-before-completion, writing-plans, writing-skills (all except the seed brainstorming and the two about superpowers itself: using-superpowers, diagnosing-superpowers) |
| github.com/K-Dense-AI/claude-scientific-skills | 4c84072 (2026-11-30) | MIT (repo); skill frontmatter names the wrapped tool's license | bids, neuropixels-analysis, pymoo, rdkit, tiledbvcf, vaex: random.Random(0).sample of 6 from the 133 skills left after dropping names matching search/lookup/research/literature/review/paper/citation/writing/critical/brainstorm/statistic/data-analysis/database/web and similar (anything a SealQA question could use) |

Tree: trees/qwen3.5-9b-large_combined-tool_v1 (organized 2026-12-01 by Qwen3.5-9B, thinking off, default
max-children; 6 top-level categories, up to 4 levels; two category names were de-duplicated by the
organizer as software-development-workflows-2 and -2-2).
