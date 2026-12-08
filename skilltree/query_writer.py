"""Harness-written SkillTree queries (SKILLTREE_QUERY=task|context).

Models tend to put the question's facts into `query` ("ICPC World Finals recent winner
2026"), which matches no skill. In these modes an LLM writes the query instead, as a
description of the kind of method that would help:

  task     from the task (the session's first user message) alone, like SkillFlow
           (arXiv:2504.06188), which generates retrieval queries from the task before
           the agent runs. Written once per session and reused.
  context  from the task plus the conversation so far and the agent's own query, so
           the query fits the agent's current step.

The writer calls an OpenAI-compatible server (the job's vLLM) with thinking off.
Env: SKILLTREE_QUERY_URL (default $VLLM_BASE_URL), SKILLTREE_QUERY_MODEL (served model
name), SKILLTREE_QUERY_TIMEOUT (seconds, default 60).
"""

from __future__ import annotations

import json
import os
import re
import urllib.request

MODES = ("model", "task", "context", "traverse", "traverse-flat")  # traverse*: skilltree/traverser.py

SYSTEM = (
    "You write search queries for a library of skills. A skill is a reusable method or "
    "workflow for a kind of task (for example: how to verify that a count is exhaustive, "
    "how to check a numeric claim against primary sources, how to format a final answer), "
    "not facts about the world.\n"
    "Write ONE query of 5 to 15 words describing the kind of method that would help. "
    "Do not include names, titles, places, dates, numbers or other facts from the task. "
    "Output only the query, with no quotes or explanation."
)


def usage(resp: dict) -> dict:
    """Token counts of one chat completion, for the SkillTree log (harness calls never
    reach opencode's own token accounting)."""
    u = resp.get("usage") or {}
    return {"in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0)}


def no_think(model: str | None, max_tokens: int) -> dict:
    """Request fields for a short answer with no visible reasoning. Qwen honours
    enable_thinking=False. gpt-oss always reasons first and ignores it, so a small cap was
    spent on reasoning and the content came back empty (job 7810: 0/49 SkillTree loads);
    give it low effort and room to reason before the answer."""
    if "gpt-oss" in (model or "").lower():
        return {"max_tokens": max_tokens + 2048, "reasoning_effort": "low"}
    return {"max_tokens": max_tokens, "chat_template_kwargs": {"enable_thinking": False}}


def mode_from_env() -> str:
    mode = os.environ.get("SKILLTREE_QUERY", "model").strip().lower() or "model"
    if mode not in MODES:
        raise ValueError(f"SKILLTREE_QUERY must be one of {'|'.join(MODES)}, not {mode!r}")
    return mode


class QueryWriter:
    def __init__(self, mode: str, *, url: str | None = None, model: str | None = None,
                 timeout: float | None = None):
        self.mode = mode
        url = url or os.environ.get("SKILLTREE_QUERY_URL") or os.environ.get("VLLM_BASE_URL") or ""
        self.url = url.rstrip("/")
        if self.url and not self.url.endswith("/v1"):
            self.url += "/v1"
        self.model = model or os.environ.get("SKILLTREE_QUERY_MODEL") or ""
        self.timeout = timeout or float(os.environ.get("SKILLTREE_QUERY_TIMEOUT", "60"))
        self._task_cache: dict[str, str] = {}

    def prompt(self, task: str, context: str | None, agent_query: str | None) -> str:
        parts = [f"Task:\n{task.strip()[:4000]}"]
        if self.mode == "context":
            if context:
                parts.append(f"Work so far (most recent last):\n{context.strip()}")
            if agent_query:
                parts.append(f"The agent asked the skill library for: {agent_query.strip()}")
            parts.append("Describe the method the agent needs for its current step.")
        else:
            parts.append("Describe the method that would help solve this task.")
        return "\n\n".join(parts)

    def write(self, *, session: str | None, task: str | None, context: str | None,
              agent_query: str | None) -> tuple[str | None, dict]:
        """Return (query or None on failure, meta for the log)."""
        meta: dict = {"query_mode": self.mode, "agent_query": agent_query}
        if not task:
            meta["query_error"] = "no task text available"
            return None, meta
        if self.mode == "task" and session and session in self._task_cache:
            meta["query_cached"] = True
            return self._task_cache[session], meta
        if not (self.url and self.model):
            meta["query_error"] = "no query-writer endpoint (SKILLTREE_QUERY_URL/VLLM_BASE_URL, SKILLTREE_QUERY_MODEL)"
            return None, meta
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": self.prompt(task, context, agent_query)}],
            "temperature": 0.0,
            **no_think(self.model, 64),
        }
        req = urllib.request.Request(f"{self.url}/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                out = json.loads(r.read())
            meta["query_tokens"] = usage(out)
            text = (out["choices"][0]["message"].get("content") or "").strip()
        except Exception as e:  # noqa: BLE001 - logged; caller falls back to the agent's query
            meta["query_error"] = f"{type(e).__name__}: {e}"
            return None, meta
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        text = text.splitlines()[0].strip().strip('"').strip("'").strip() if text else ""
        if not text:
            meta["query_error"] = "empty query from writer"
            return None, meta
        if self.mode == "task" and session:
            self._task_cache[session] = text
        return text, meta
