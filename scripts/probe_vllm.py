#!/usr/bin/env python3
"""Probe a served vLLM endpoint to isolate why requests return HTTP 4xx.

Sends a graded series of /v1/chat/completions requests that differ in exactly one
dimension at a time (max_tokens, tools, tool_choice, chat_template_kwargs, prompt size,
streaming), plus real benchmark questions, and prints each status with the response body.

Written for the Qwen3.5-9B seal-hard run, where every request failed with 400 and the
reason was never recorded: the opencode server log holding the bodies was pruned, and
vLLM logs only the access line for a 400.

    python3 scripts/probe_vllm.py --endpoint fal037:14783 --model qwen3.5-9b
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

csv.field_size_limit(10 ** 9)
DATASET = Path(__file__).resolve().parents[1] / "external/EvoSkill/.dataset/seal-hard-aligned.csv"

# A trimmed copy of the tool schemas opencode sends (names/shapes preserved).
TOOLS = [
    {"type": "function", "function": {"name": "bash", "description": "Run a shell command.",
     "parameters": {"type": "object", "properties": {"command": {"type": "string"},
                                                     "description": {"type": "string"}},
                    "required": ["command"]}}},
    {"type": "function", "function": {"name": "websearch", "description": "Search the web.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}},
                    "required": ["query"]}}},
    {"type": "function", "function": {"name": "skill",
     "description": "Load a skill by name.\n\n## Available Skills\n- brainstorming: plan first\n- skill-creator: author skills",
     "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "StructuredOutput", "description": "Return the final answer.",
     "parameters": {"type": "object",
                    "properties": {"final_answer": {"type": "string"}, "reasoning": {"type": "string"}},
                    "required": ["final_answer", "reasoning"]}}},
]


def post(url: str, payload: dict, timeout: int = 120) -> tuple[int, str]:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer EMPTY"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")
    except Exception as e:  # noqa: BLE001
        return 0, f"{type(e).__name__}: {e}"


def questions(n: int) -> list[str]:
    if not DATASET.exists():
        return ["What is the capital of France?"][:n]
    rows = [r for r in csv.DictReader(DATASET.open()) if r.get("split") == "val"]
    return [r["question"] for r in rows[:n]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", required=True, help="host:port")
    ap.add_argument("--model", required=True)
    ap.add_argument("--questions", type=int, default=3)
    a = ap.parse_args()
    url = f"http://{a.endpoint}/v1/chat/completions"

    sys_prompt = ("You are an expert research analyst. Answer the fact-seeking question "
                  "accurately, using the tools available to you.")
    q = questions(a.questions)
    base = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": q[0]}]

    probes: list[tuple[str, dict]] = [
        # what opencode actually sends: max_tokens from the model's `output` limit
        ("opencode-style: max_tokens=32000", {"messages": base, "max_tokens": 32000}),
        ("max_tokens=16384", {"messages": base, "max_tokens": 16384}),
        ("max_tokens=8192", {"messages": base, "max_tokens": 8192}),
        ("max_tokens=4096", {"messages": base, "max_tokens": 4096}),
        ("no max_tokens", {"messages": base}),
        ("tools + tool_choice=auto, max_tokens=4096",
         {"messages": base, "max_tokens": 4096, "tools": TOOLS, "tool_choice": "auto"}),
        ("tools + tool_choice=required, max_tokens=4096",
         {"messages": base, "max_tokens": 4096, "tools": TOOLS, "tool_choice": "required"}),
        ("tools + max_tokens=32000 (full opencode shape)",
         {"messages": base, "max_tokens": 32000, "tools": TOOLS, "tool_choice": "auto"}),
        ("chat_template_kwargs enable_thinking=true",
         {"messages": base, "max_tokens": 4096, "chat_template_kwargs": {"enable_thinking": True}}),
        ("streaming, max_tokens=4096", {"messages": base, "max_tokens": 4096, "stream": True}),
        ("large prompt ~20k tokens, max_tokens=4096",
         {"messages": [{"role": "system", "content": sys_prompt},
                       {"role": "user", "content": ("word " * 20000) + "\n" + q[0]}],
          "max_tokens": 4096}),
    ]
    for i, text in enumerate(q[1:], start=2):
        probes.append((f"real seal-hard question #{i}",
                       {"messages": [{"role": "system", "content": sys_prompt},
                                     {"role": "user", "content": text}],
                        "max_tokens": 4096, "tools": TOOLS, "tool_choice": "auto"}))

    print(f"endpoint {url}  model {a.model}\n" + "=" * 100)
    for name, payload in probes:
        payload = {"model": a.model, **payload}
        status, body = post(url, payload)
        mark = "OK " if status == 200 else "ERR"
        detail = ""
        if status == 200 and not payload.get("stream"):
            try:
                d = json.loads(body)
                ch = d["choices"][0]["message"]
                detail = (f"content={str(ch.get('content'))[:90]!r}"
                          f" tool_calls={[c['function']['name'] for c in ch.get('tool_calls') or []]}"
                          f" usage={d.get('usage', {}).get('total_tokens')}tok")
            except Exception:
                detail = body[:150]
        else:
            detail = body[:300].replace("\n", " ")
        print(f"[{mark} {status}] {name}\n        {detail}")


if __name__ == "__main__":
    main()
