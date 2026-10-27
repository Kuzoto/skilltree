---
name: pre-commitment-verification
description: 'Pre-commitment guardrail that runs ONE plausibility check on the key claim before the agent emits its final JSON answer. Use whenever about to emit a final answer for a factual question — especially when the answer rests on prior knowledge/assumption WITHOUT a supporting web search for THIS specific question (INCLUDING silently narrowing a broad/ambiguous question noun such as agency, organization, body, office, company, institution, group, or team to a single subtype), OR when any supporting data point is surprising, record-breaking, top-3 all-time in its category, or dated after the agent knowledge cutoff. Performs at most ONE verification web search; never multi-source chains or category enumeration.'
---

# Pre-Commitment Verification

Before emitting the final JSON answer, run ONE plausibility check on the KEY CLAIM the answer rests on. This is a content-verification guardrail. It does NOT change output formatting — precision, structured-JSON termination, and turn budgets remain governed by `final-answer-discipline`.

## The Single Rule

Identify the KEY CLAIM the answer rests on. If either condition holds, do ONE web search to verify before committing:

- **(a) Unverified prior knowledge:** the answer rests on prior knowledge or assumption WITHOUT a supporting web search performed for THIS specific question. This INCLUDES silently narrowing a BROAD/AMBIGUOUS question noun (e.g., agency, organization, body, office, company, institution, group, team) to a single subtype (e.g., agency -> news agency; office -> news office; organization -> news organization) and then only investigating that subtype. A search performed only within the narrowed subtype does NOT count as a search for the question as asked. Watch for scope-narrowing qualifiers the agent silently added (e.g., homegrown, news, government, commercial) that exclude the true answer.
- **(b) Extraordinary data point:** any supporting data point is top-3 all-time in its category, record-breaking, otherwise extraordinary, or dated after the agent's knowledge cutoff.

If neither condition holds, skip verification and emit the answer.

## If Verification Runs

Cap at ONE search. No multi-source chains. Re-confirming the SAME publisher (e.g., StatMuse -> StatMuse) is circular and does NOT count as corroboration.

- **Verified by an independent non-aggregator source:** keep the data point; emit the answer.
- **Verification fails, returns empty/no results, or only aggregator/uncorroborated sources:** EXCLUDE the suspect data point from the answer and recompute the answer accordingly. Note the exclusion in the answer's reasoning.

"Independent non-aggregator" = a primary publisher (news outlet, official league/stat body, peer-reviewed source, government record) that is not merely re-publishing another source.

## Before -> After

**Failure 1 (prior-knowledge assumption):**
- Before: Question "India's most widely used ride-hailing app" -> answer `Ola Cabs`, rested on prior knowledge with no web search; agent silently added "homegrown" to narrow scope and exclude Uber.
- After: Key claim rests on prior knowledge without a web search for this question -> condition (a) holds -> ONE search "most used ride-hailing app India market share" -> sources show Uber leads India market -> answer `Uber`.

**Failure 2 (extraordinary post-cutoff data):**
- Before: Answer "12 players" included Bam Adebayo's 83-point game (Mar 2026). 83 points would be 2nd-highest in NBA history; post-cutoff; agent's own notes flagged it "extraordinary" but it was included anyway.
- After: 83 points is top-3 all-time and post-cutoff -> condition (b) holds -> ONE verification search -> no independent non-aggregator corroboration -> EXCLUDE Bam Adebayo as likely simulated -> answer `11`.

**Failure 3 (silently narrowing a broad question noun):**
- Before: Question "Which non-American agency has the most followers on X?" -> agent assumes "agency most naturally refers to news agencies," only checks Reuters/AP/Bloomberg/Xinhua/AFP -> answers `Reuters` (26.1M), missing the ground truth (Office of the Prime Minister of India, ~50M+).
- After: Agent recognizes it silently narrowed "agency" to "news agency" without verifying -> condition (a) holds -> ONE search "most followed non-American agency on X Twitter followers" -> surfaces government offices (e.g., Office of the Prime Minister of India, ~50M+ followers) far exceeding Reuters -> answer `Office of the Prime Minister of India`.

## Boundaries (What This Skill Does NOT Do)

- Does NOT impose or edit turn budgets (governed by `final-answer-discipline`).
- Does NOT require multi-source verification chains (ONE search, max).
- Does NOT enumerate alternative categories or scopes.
- Does NOT change output format or precision rules.
- Does NOT trigger for purely computational, definitional, or directly-supplied-in-inputs answers.

## Quick checklist before emitting

1. What is the KEY CLAIM the answer rests on?
2. Does condition (a) or (b) hold for it? If no -> emit the answer.
2b. Did I silently narrow a broad question noun (agency, organization, body, office, company, institution, group, team) to a single subtype and only investigate that subtype? If yes -> condition (a) holds -> run ONE verification search on the broader interpretation (e.g., search the question's exact noun without my added qualifier) before committing.
3. If yes -> run ONE verification search (independent non-aggregator source).
4. Verified -> keep the data point; emit.
5. Not verified -> exclude the data point, recompute, emit the adjusted answer.
