"""Harness-run skill selection by a traverser subagent (SKILLTREE_QUERY=traverse|traverse-flat).

The student's SkillTree call is answered by a separate call chain to the same model
(the job's vLLM, thinking off) that is instructed only to find a skill:

  traverse       1. write a method query from the task + conversation (query_writer, context mode)
                 2. embedding search ranks the entry layer (depth SKILLTREE_EMBED_DEPTH); the top
                    SKILLTREE_TOP_K entries are the starting options (no similarity cutoff;
                    SKILLTREE_TRAVERSE_FLOOR optionally drops entries below a score)
                 3. the traverser picks one option or "none" (structured output, so it can only
                    name an entry it was shown). A category -> its children become the options;
                    a skill -> selected. "none" inside a category rejects that branch and goes
                    back to the level above with the branch removed; "none" at the entry level
                    ends with no skill. At most SKILLTREE_TRAVERSE_STEPS choices (default 6).
  traverse-flat  control: no query, no hierarchy; the traverser picks from every skill in the
                 library at once (one choice). Isolates the hierarchy from the subagent.

The selected skill is returned to the student in full, with a note that it was chosen for
it. Skills already given to a session are left out of later selections in that session.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request

import numpy as np

from .navigator import Navigator, Result
from .query_writer import QueryWriter, usage
from .tree import Node

SYSTEM = (
    "You choose skills for an AI agent working on a task. A skill is a reusable method or "
    "workflow (for example: how to verify that a count is exhaustive, how to check a numeric "
    "claim against primary sources, how to format a final answer). You are shown entries from "
    "a skill library: a category groups related skills, a skill is a single method.\n"
    "Pick the ONE entry most likely to help the agent with its current step: a category if "
    "the skill it needs would be inside it, a skill if that skill itself fits. Answer "
    "\"none\" if no entry would help.\n"
    "Reply with JSON: {\"reason\": \"<one short sentence>\", \"choice\": \"<entry name or none>\"}."
)

MODES = ("traverse", "traverse-flat")


class Traverser:
    def __init__(self, nav: Navigator, mode: str, *, url: str | None = None,
                 model: str | None = None, timeout: float | None = None):
        if mode not in MODES:
            raise ValueError(f"traverser mode must be one of {'|'.join(MODES)}, not {mode!r}")
        self.nav = nav
        self.mode = mode
        self.writer = QueryWriter("context", url=url, model=model, timeout=timeout)
        self.url, self.model, self.timeout = self.writer.url, self.writer.model, self.writer.timeout
        self.top_k = nav.top_k
        self.max_steps = int(os.environ.get("SKILLTREE_TRAVERSE_STEPS", "6"))
        floor = os.environ.get("SKILLTREE_TRAVERSE_FLOOR", "").strip()
        self.floor = float(floor) if floor else None
        self.given: dict[str, set[str]] = {}  # session -> skills already returned

    # ── public ────────────────────────────────────────────────────────────
    def run(self, *, session: str | None, task: str | None, context: str | None,
            agent_query: str | None) -> Result:
        given = self.given.setdefault(session or "", set())
        meta: dict = {"query_mode": self.mode, "agent_query": agent_query, "steps": [],
                      "excluded": sorted(given)}
        if not task:
            meta["traverse_error"] = "no task text available"
        if self.mode == "traverse-flat":
            leaves = [n for n in self.nav.tree.nodes() if n.is_leaf and n.depth >= 1
                      and n.name not in given]
            chosen = self._choose(task, context, leaves, meta) if leaves and task else None
        else:
            chosen = self._descend(task, context, agent_query, given, meta) if task else None
        # the subagent's own cost (query writer + every choice), which opencode does not count
        calls = [meta.get("query_tokens") or {}] + [s.get("tokens") or {} for s in meta["steps"]]
        meta["subagent_tokens"] = {k: sum(c.get(k, 0) for c in calls) for k in ("in", "out")}
        if chosen is None:
            meta.update(action="no_skill", returned=[])
            return Result("The skill library has no skill for this step. Continue the task "
                          "without one.", meta)
        given.add(chosen.name)
        res = self.nav._load(chosen, meta)  # sets action=load, returned=[name]
        meta["via"] = self.mode
        note = (f"Skill selected for this task: {chosen.name}. Follow it where it fits your "
                "current step; ignore it if it does not.\n\n")
        return Result(note + res.output, meta)

    # ── hierarchical ──────────────────────────────────────────────────────
    def _descend(self, task, context, agent_query, given, meta) -> Node | None:
        query, wmeta = self.writer.write(session=None, task=task, context=context,
                                         agent_query=agent_query)
        meta.update(query=query, **{k: v for k, v in wmeta.items() if k not in ("query_mode", "agent_query")})
        query = query or agent_query or task[:500]
        entries = self._entry_options(query, given, meta)
        # stack[i]: the options still open at level i; path[i]: the category opened from it.
        stack: list[list[Node]] = [entries]
        path: list[Node] = []
        while stack and len(meta["steps"]) < self.max_steps:
            pick = self._choose(task, context, stack[-1], meta) if stack[-1] else None
            if pick is None:
                # nothing fits at this level: close it, and drop the category that led here
                stack.pop()
                if path:
                    rejected = path.pop()
                    stack[-1] = [n for n in stack[-1] if n is not rejected]
                continue
            if pick.is_leaf:
                return pick
            path.append(pick)
            stack.append([c for c in pick.children if not self._exhausted(c, given)])
        if stack:
            meta["traverse_stop"] = "step limit"
        return None

    def _entry_options(self, query: str, given: set[str], meta: dict) -> list[Node]:
        nav = self.nav
        q = nav.embedder.encode([query], query=True)[0]
        scores = nav.entry_vecs @ q
        order = [int(i) for i in np.argsort(-scores)]
        meta["matches"] = [{"name": nav.entries[i].name, "score": round(float(scores[i]), 4)}
                           for i in order]
        opts = [nav.entries[i] for i in order
                if (self.floor is None or scores[i] >= self.floor)
                and not self._exhausted(nav.entries[i], given)]
        return opts[: self.top_k]

    @staticmethod
    def _exhausted(node: Node, given: set[str]) -> bool:
        if node.is_leaf:
            return node.name in given
        return all(Traverser._exhausted(c, given) for c in node.children)

    # ── one choice ────────────────────────────────────────────────────────
    def _choose(self, task: str, context: str | None, options: list[Node], meta: dict) -> Node | None:
        names = [n.name for n in options]
        lines = []
        for n in options:
            kind = "skill" if n.is_leaf else f"category, {len(n.children)} entries"
            lines.append(f"- {n.name} ({kind}): {n.description}")
        parts = [f"Task:\n{task.strip()[:4000]}"]
        if context:
            parts.append(f"Work so far (most recent last):\n{context.strip()}")
        parts.append("Entries:\n" + "\n".join(lines))
        parts.append("Which entry should the agent open next?")
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": "\n\n".join(parts)}],
            "temperature": 0.0,
            "max_tokens": 200,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "choice", "schema": {
                "type": "object",
                "properties": {"reason": {"type": "string"},
                               "choice": {"type": "string", "enum": names + ["none"]}},
                "required": ["reason", "choice"]}}},
        }
        step: dict = {"options": names}
        meta["steps"].append(step)
        try:
            req = urllib.request.Request(f"{self.url}/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                resp = json.loads(r.read())
            step["tokens"] = usage(resp)
            text = resp["choices"][0]["message"].get("content") or ""
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
            out = json.loads(text)
            choice, step["reason"] = str(out.get("choice", "")).strip(), out.get("reason")
        except Exception as e:  # noqa: BLE001 - logged; counts as "none"
            step["error"] = f"{type(e).__name__}: {e}"
            choice = "none"
        step["choice"] = choice
        return next((n for n in options if n.name == choice), None)
