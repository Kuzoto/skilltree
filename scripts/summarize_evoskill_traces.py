#!/usr/bin/env python3
"""Summarize EvoSkill per-question traces — above all, skill-tool usage.

    python scripts/summarize_evoskill_traces.py <trace_dir> [--json] [--per-question]

<trace_dir> is what sbatch_evoskill.sh sets EVOSKILL_TRACE_DIR to, i.e.
results/evoskill/<RUN_NAME>/traces/<mode>-<jobid>/. Pass the parent `traces/`
directory to aggregate every mode/job under it.

Reports the headline SkillFT number — how often the model actually invoked the
`Skill` tool — split by whether it was a real tool call or only mentioned in
text, plus which skills were requested, the overall tool mix, failures and cost.
Writes <trace_dir>/skill_usage_summary.json.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
from pathlib import Path

# Reuse EvoSkill's own analyzers so traces written before a field existed can be
# recomputed from their stored `messages` payload (older runs otherwise report
# 0 skill usage and 0 API errors simply because the keys are absent).
# Loaded by file path rather than `from src.evaluation...` on purpose: importing
# the package pulls in modules that need Python >= 3.10, while this script often
# runs under the system 3.9. The module itself is stdlib-only.
_EVO = Path(os.environ.get("EVOSKILL_DIR", Path(__file__).resolve().parents[1] / "external" / "EvoSkill"))
analyze_tools = detect_api_error = None
try:
    import importlib.util

    _spec = importlib.util.spec_from_file_location(
        "_skillft_trace_export", _EVO / "src" / "evaluation" / "trace_export.py"
    )
    if _spec and _spec.loader:
        _mod = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        analyze_tools, detect_api_error = _mod.analyze_tools, _mod.detect_api_error
except Exception:  # analyzers unavailable — fall back to stored fields only
    analyze_tools = detect_api_error = None


def load_traces(root: Path) -> list[dict]:
    files = sorted(root.rglob("*.json"))
    out = []
    for f in files:
        if f.name.endswith("skill_usage_summary.json"):
            continue
        try:
            d = json.loads(f.read_text())
        except Exception:
            continue
        if isinstance(d, dict) and "question" in d:
            d["_file"] = str(f)
            _backfill(d)
            out.append(d)
    return out


def _backfill(d: dict) -> None:
    """Recompute newer fields for traces written by an older exporter."""
    msgs = d.get("messages")
    if msgs is None or analyze_tools is None:
        return
    su = d.get("skill_usage") or {}
    if "invoked_ok" not in su:
        try:
            d["skill_usage"] = analyze_tools(msgs)
        except Exception:
            pass
    if "api_error" not in d:
        try:
            d["api_error"] = detect_api_error(msgs)
        except Exception:
            d["api_error"] = None
    if "answered" not in d:
        d["answered"] = bool((d.get("final_answer") or "").strip()) and not d.get("api_error")


def summarize(traces: list[dict]) -> dict:
    """Aggregate traces.

    Denominator care: a question whose provider call failed (ARC rate limit,
    HTTP 400) still produces a trace, so counting it as "completed" silently
    deflates the skill-invocation rate. Such questions are reported separately
    and excluded from the rate. Likewise a Skill call for a skill that does not
    exist errors out and is counted as an attempt, not as usage.
    """
    n = len(traces)
    failed = sum(1 for t in traces if t.get("failed"))
    api_err = sum(1 for t in traces if t.get("api_error"))
    parse_errors = sum(1 for t in traces if t.get("parse_error"))
    # answered = produced a real final answer (falls back to the old heuristic
    # for traces written before api_error/answered existed)
    answered = 0
    for t in traces:
        if "answered" in t:
            answered += bool(t["answered"])
        else:
            answered += bool((t.get("final_answer") or "").strip()) and not t.get("failed")

    # Two different units, kept strictly apart because they are easy to confuse:
    #   *_q  — number of QUESTIONS (a question counts once however many calls it made)
    #   *_c  — number of CALLS (one question can invoke several skills)
    # e.g. 27 questions making 28 calls is normal, not an inconsistency.
    attempted = ok = failed_only = via_text = 0
    calls_ok, calls_bad, tools = (collections.Counter() for _ in range(3))
    turns = cost = 0.0

    for t in traces:
        su = t.get("skill_usage") or {}
        if su.get("invoked"):
            attempted += 1
        if su.get("invoked_ok"):
            ok += 1
        if su.get("invoked_failed_only"):
            failed_only += 1
        if su.get("via_text_only"):
            via_text += 1
        # per-CALL tallies straight off skill_calls (skills_succeeded/_failed are
        # per-question sets, which is what made the old per-skill line disagree
        # with the headline count)
        for c in su.get("skill_calls") or []:
            name = c.get("skill") or "(unnamed)"
            (calls_bad if c.get("status") == "error" else calls_ok)[name] += 1
        for name, c in (su.get("tool_counts") or {}).items():
            tools[name] += c
        turns += t.get("num_turns") or 0
        cost += t.get("total_cost_usd") or 0.0

    return {
        "n_questions": n,
        "n_answered": answered,
        "n_api_errors": api_err,
        "n_failed": failed,
        "n_parse_errors": parse_errors,
        # ── by QUESTION (rate is over questions that actually ran) ──
        "skill_used_questions": ok,
        "skill_usage_rate": round(ok / answered, 4) if answered else 0.0,
        "skill_attempted_questions": attempted,
        "skill_failed_calls_only_questions": failed_only,
        "skill_via_text_only_questions": via_text,
        # ── by CALL ──
        "skill_calls_total": sum(calls_ok.values()) + sum(calls_bad.values()),
        "skill_calls_ok": sum(calls_ok.values()),
        "skill_calls_error": sum(calls_bad.values()),
        "calls_per_skill_ok": dict(calls_ok.most_common()),
        "calls_per_skill_error": dict(calls_bad.most_common()),
        "tool_counts": dict(tools.most_common()),
        "avg_turns": round(turns / answered, 2) if answered else 0.0,
        "total_cost_usd": round(cost, 4),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("trace_dir")
    ap.add_argument("--json", action="store_true", help="print JSON only")
    ap.add_argument("--per-question", action="store_true", help="one line per question")
    a = ap.parse_args()

    root = Path(a.trace_dir)
    if not root.is_dir():
        sys.exit(f"not a directory: {root}")
    traces = load_traces(root)
    if not traces:
        print(f"  no trace files under {root}")
        return

    s = summarize(traces)
    try:
        (root / "skill_usage_summary.json").write_text(json.dumps(s, indent=2))
    except Exception:
        pass

    if a.json:
        print(json.dumps(s, indent=2))
        return

    print("=" * 66)
    print(f"  EvoSkill trace summary: {root}")
    print("=" * 66)
    print(f"  questions        {s['n_questions']}   answered {s['n_answered']}   "
          f"api errors {s['n_api_errors']}   no-trace {s['n_failed']}   "
          f"parse errors {s['n_parse_errors']}")
    if s["n_answered"] < s["n_questions"]:
        print(f"  {'':16} (rates below use answered = {s['n_answered']} as the denominator)")

    # Question-level and call-level counts are reported under separate headings:
    # one question may invoke several skills, so "27 questions / 28 calls" is
    # expected and used to look like an inconsistency.
    print()
    print("  BY QUESTION      how many questions used a skill at all")
    print(f"    used           {s['skill_used_questions']}/{s['n_answered']} "
          f"= {s['skill_usage_rate']:.1%}   (a Skill call that returned content)")
    print(f"    attempted      {s['skill_attempted_questions']}"
          f"   failed-only {s['skill_failed_calls_only_questions']}"
          f"   text-only {s['skill_via_text_only_questions']}")

    print()
    print("  BY CALL          how many Skill invocations were made in total")
    print(f"    calls          {s['skill_calls_total']}"
          f"   ok {s['skill_calls_ok']}   error {s['skill_calls_error']}")
    if s["calls_per_skill_ok"]:
        print("    ok per skill   " + ", ".join(f"{k} x{v}" for k, v in s["calls_per_skill_ok"].items()))
    if s["calls_per_skill_error"]:
        print("    FAILED         " + ", ".join(f"{k} x{v}" for k, v in s["calls_per_skill_error"].items())
              + "   <- called but not installed")

    other = {k: v for k, v in s["tool_counts"].items() if k.lower() != "skill"}
    if other:
        print()
        print("  OTHER TOOLS (calls)  "
              + ", ".join(f"{k} x{v}" for k, v in list(other.items())[:8]))
    print(f"  avg turns {s['avg_turns']}    total cost ${s['total_cost_usd']}")

    # Per-batch breakdown: batch-000 is the baseline eval, batch-001.. the loop
    # iterations, so this shows how skill invocation evolves across the run.
    batches = {}
    for t in traces:
        batches.setdefault(t.get("batch") or "(unbatched)", []).append(t)
    if len(batches) > 1:
        print("-" * 66)
        print(f"  {'batch':<18} {'quest':>6} {'answ':>5} {'usedQ':>6} {'rate':>6} {'calls':>6} {'apierr':>7}")
        for name in sorted(batches):
            b = summarize(batches[name])
            print(f"  {name:<18} {b['n_questions']:>6} {b['n_answered']:>5} "
                  f"{b['skill_used_questions']:>6} {b['skill_usage_rate']:>5.0%} "
                  f"{b['skill_calls_total']:>6} {b['n_api_errors']:>7}")

    if a.per_question:
        print("-" * 66)
        for t in sorted(traces, key=lambda x: x.get("index") or 0):
            su = t.get("skill_usage") or {}
            if su.get("invoked_ok"):
                mark = "SKILL"
            elif su.get("invoked_failed_only"):
                mark = "FAIL "
            elif su.get("via_text_only"):
                mark = "text "
            elif t.get("api_error"):
                mark = "APIER"
            else:
                mark = "  -  "
            q = (t.get("question") or "").replace("\n", " ")[:44]
            ans = (t.get("final_answer") or "").replace("\n", " ")[:22]
            print(f"  [{mark}] {q:<44} -> {ans}")
    print(f"  -> {root / 'skill_usage_summary.json'}")


if __name__ == "__main__":
    main()
