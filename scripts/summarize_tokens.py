#!/usr/bin/env python
"""Per-question token usage and skill use, summed over EVERY model call of a question.

EvoSkill's trace `usage` field holds only the LAST assistant message's tokens
(src/harness/opencode/executor.py), so it undercounts multi-turn questions. The trace
also keeps the raw opencode messages (unless EVOSKILL_TRACE_MESSAGES=0); this script
sums `info.tokens` over all assistant messages instead.

    python scripts/summarize_tokens.py results/evoskill/<run>/traces/<mode>-<job> [more dirs...]
    python scripts/summarize_tokens.py --json out.json DIR...

Per run (trace dir) it reports, over answered questions:
  prompt (= input + cache read/write: everything the model read), uncached input,
  output, reasoning and cache-read tokens per question (mean, median)
  model calls (assistant messages) per question
  skill use: questions that loaded >= 1 skill (Skill tool `skill`, or a skilltree call
  that returned a <skill_content> block), skilltree calls per question, and the share of
  skilltree calls that were `query` vs `parent`, plus no-match results
Accuracy is not recomputed here; take it from the EvoSkill log.
"""

from __future__ import annotations

import argparse
import glob
import json
import statistics as st
from pathlib import Path


def flatten(payloads) -> list[dict]:
    """The trace stores one payload per harness call ({session_id, chat_info, messages:
    [opencode message, ...]}); return the opencode messages, de-duplicated by id."""
    out, seen = [], set()
    for item in payloads:
        inner = item.get("messages") if isinstance(item, dict) else None
        for m in (inner if isinstance(inner, list) else [item]):
            if not isinstance(m, dict):
                continue
            mid = (m.get("info") or {}).get("id")
            if mid is not None:
                if mid in seen:
                    continue
                seen.add(mid)
            out.append(m)
    return out


def tool_parts(messages):
    for m in messages:
        for p in m.get("parts", []) or []:
            if p.get("type") == "tool":
                yield p


def question_stats(rec: dict) -> dict | None:
    msgs = rec.get("messages")
    if rec.get("failed") or not isinstance(msgs, list):
        return None
    msgs = flatten(msgs)
    # opencode reports `input` EXCLUDING the cached prefix; the full prompt the model
    # processed is input + cache.read + cache.write ("prompt" below).
    tok = {"prompt": 0, "input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    calls = 0
    for m in msgs:
        info = m.get("info", {}) or {}
        if info.get("role") != "assistant":
            continue
        calls += 1
        t = info.get("tokens", {}) or {}
        tok["input"] += int(t.get("input", 0) or 0)
        tok["output"] += int(t.get("output", 0) or 0)
        tok["reasoning"] += int(t.get("reasoning", 0) or 0)
        cache = t.get("cache", {}) or {}
        tok["cache_read"] += int(cache.get("read", 0) or 0)
        tok["cache_write"] += int(cache.get("write", 0) or 0)
        tok["prompt"] += (int(t.get("input", 0) or 0) + int(cache.get("read", 0) or 0)
                          + int(cache.get("write", 0) or 0))

    skill_loads = tree_calls = tree_query = tree_parent = tree_nomatch = 0
    for p in tool_parts(msgs):
        name = p.get("tool")
        state = p.get("state", {}) or {}
        out = str(state.get("output", "") or "")
        args = state.get("input", {}) or {}
        if name == "skill" and "<skill_content" in out:
            skill_loads += 1
        elif name == "skilltree":
            tree_calls += 1
            tree_query += bool(args.get("query"))
            tree_parent += bool(args.get("parent"))
            tree_nomatch += out.startswith("No skill in the library matches")
            skill_loads += "<skill_content" in out
    return {"tokens": tok, "model_calls": calls, "skill_loads": skill_loads,
            "tree_calls": tree_calls, "tree_query": tree_query, "tree_parent": tree_parent,
            "tree_nomatch": tree_nomatch}


def summarize(trace_dir: Path) -> dict:
    files = sorted(glob.glob(str(trace_dir / "**" / "*.json"), recursive=True))
    rows, failed = [], 0
    for f in files:
        try:
            rec = json.loads(Path(f).read_text())
        except Exception:
            continue
        q = question_stats(rec)
        if q is None:
            failed += 1
        else:
            rows.append(q)

    def agg(vals):
        return {"mean": st.mean(vals), "median": st.median(vals)} if vals else None

    n = len(rows)
    tree_total = sum(r["tree_calls"] for r in rows)
    return {
        "trace_dir": str(trace_dir), "questions": len(files), "with_messages": n, "failed": failed,
        "tokens_per_question": {k: agg([r["tokens"][k] for r in rows])
                                for k in ("prompt", "input", "output", "reasoning", "cache_read")},
        "model_calls_per_question": agg([r["model_calls"] for r in rows]),
        "skill_use_rate": (sum(r["skill_loads"] > 0 for r in rows) / n) if n else None,
        "skill_loads_per_question": agg([r["skill_loads"] for r in rows]),
        "tree_calls_per_question": agg([r["tree_calls"] for r in rows]),
        "tree_call_kinds": {"query": sum(r["tree_query"] for r in rows),
                            "parent": sum(r["tree_parent"] for r in rows),
                            "no_match": sum(r["tree_nomatch"] for r in rows),
                            "total": tree_total},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("trace_dirs", nargs="+", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    out = [summarize(d) for d in args.trace_dirs]

    def m(x, k="mean"):
        return "-" if not x else f"{x[k]:,.0f}"

    print("| run | answered/total | prompt tok/q (uncached) | output tok/q | reasoning tok/q | calls/q | "
          "skill-use rate | tree calls/q (query/parent/no-match) |")
    print("|---|---|---|---|---|---|---|---|")
    for s in out:
        t = s["tokens_per_question"]
        k = s["tree_call_kinds"]
        rate = "-" if s["skill_use_rate"] is None else f"{s['skill_use_rate']:.2f}"
        tc = s["tree_calls_per_question"]
        tree = "-" if not k["total"] else (f"{tc['mean']:.2f} ({k['query']}/{k['parent']}/{k['no_match']})")
        name = Path(s["trace_dir"]).parent.parent.name + "/" + Path(s["trace_dir"]).name
        print(f"| {name} | {s['with_messages']}/{s['questions']} | {m(t['prompt'])} ({m(t['input'])}) | {m(t['output'])} | "
              f"{m(t['reasoning'])} | {m(s['model_calls_per_question'])} | {rate} | {tree} |")
    if args.json:
        args.json.write_text(json.dumps(out, indent=1) + "\n")
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
