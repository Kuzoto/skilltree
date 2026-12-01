"""The SkillTree tool's behaviour, independent of how it is exposed to the model.

One call: SkillTree(query?, parent?, child?)

  1. Resolve the starting node.
       query given                      -> embed it, pick the closest entry-layer node(s);
                                           none scoring >= min_score -> "no match" result
       parent given, depth >= x         -> that node
       no query, parent missing/shallow -> error asking for a query
     The top x layers are only reachable by embedding search: the model describes
     the skill it wants, it does not page through broad categories.
  2. Answer from the starting node.
       child given    -> that child alone (a leaf child is loaded in full)
       node is a leaf -> load it in full
       otherwise      -> list the node's children

Listings use opencode's own Skill-tool format ("## Available Skills" /
"- **name**: description"); loaded skills use its <skill_content> block.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .tree import SKILL_FILE, Node, SkillTree

MAX_LISTED_FILES = 10  # opencode samples at most 10 bundled files per skill
# Cosine similarity (bge-base-en-v1.5, query instruction on) an entry-layer node must
# reach for a query to count as a match. Calibrated with scripts/eval_routing.py on
# trees/test-v1 (68 hand-written queries, 2026-11-04): at x=1, 0.45 keeps 37/38 in-scope
# queries and rejects 19/20 fact/web-search-style queries and 7/10 out-of-domain ones
# (x=2: 0.95 / 1.00 / 0.70). Re-calibrate for a different tree or embedding model.
DEFAULT_MIN_SCORE = 0.45
# How listings are shown: plain (names + descriptions, the default) or ranked (sorted by
# similarity to the query, the names inside each category shown inline, and, when skills
# are listed, the call that loads the best one). SKILLTREE_LISTING.
LISTING_STYLES = ("plain", "ranked")


@dataclass
class Result:
    output: str
    meta: dict = field(default_factory=dict)


class ToolError(Exception):
    pass


class Navigator:
    def __init__(self, tree: SkillTree, embedder=None, *, embed_depth: int = 1, top_k: int = 1,
                 min_score: float = DEFAULT_MIN_SCORE, listing: str = "plain"):
        if embed_depth < 1:
            raise ValueError("embed_depth must be >= 1 (depth 0 is the root)")
        if listing not in LISTING_STYLES:
            raise ValueError(f"listing must be one of {'|'.join(LISTING_STYLES)}, not {listing!r}")
        self.tree = tree
        self.embedder = embedder
        self.embed_depth = embed_depth
        self.top_k = max(1, top_k)
        self.min_score = min_score
        self.listing = listing
        self.entries = tree.entry_layer(embed_depth)
        self.entry_vecs: np.ndarray | None = None
        if embedder is not None and self.entries:
            self.entry_vecs = embedder.encode([n.description or n.name for n in self.entries])
        # ranked listings score every shown node against the query
        self.node_vec: dict[int, np.ndarray] = {}
        if listing == "ranked" and embedder is not None:
            nodes = [n for n in tree.nodes() if n.depth >= 1]
            for n, v in zip(nodes, embedder.encode([n.description or n.name for n in nodes])):
                self.node_vec[id(n)] = v
        self._qvec: np.ndarray | None = None  # query vector of the current call (ranked only)
        self._pick_vec: dict[int, np.ndarray] = {}  # description vectors for pick(), filled lazily

    # ── public ────────────────────────────────────────────────────────────
    def call(self, query: str | None = None, parent: str | None = None,
             child: str | None = None, rank_query: str | None = None) -> Result:
        """rank_query: for a `parent` call with a ranked listing, the query the entries are
        scored against (the session's last search; the server remembers it)."""
        query = (query or "").strip() or None
        parent = (parent or "").strip() or None
        child = (child or "").strip() or None
        self._qvec = None
        if self.listing == "ranked" and self.embedder is not None and not query and rank_query:
            self._qvec = self.embedder.encode([rank_query], query=True)[0]
        try:
            return self._call(query, parent, child)
        except ToolError as e:
            return Result(f"Error: {e}", {"action": "error", "error": str(e),
                                          "query": query, "parent": parent, "child": child})

    def pick(self, query: str, names: list[str]) -> tuple[str | None, list[dict]]:
        """Score `query` against the entries of an earlier listing (by name) and return the
        closest one with all scores. Used by the server's SKILLTREE_PICK_AFTER_LIST: a
        search that follows a listing is read as a choice among the listed entries."""
        nodes = [n for n in (self.tree.get(x) for x in names) if n is not None]
        if not nodes or self.embedder is None:
            return None, []
        missing = [n for n in nodes if id(n) not in self._pick_vec]
        if missing:
            for n, v in zip(missing, self.embedder.encode([n.description or n.name for n in missing])):
                self._pick_vec[id(n)] = v
        q = self.embedder.encode([query], query=True)[0]
        scored = sorted(((n, float(self._pick_vec[id(n)] @ q)) for n in nodes), key=lambda t: -t[1])
        return scored[0][0].name, [{"name": n.name, "score": round(s, 4)} for n, s in scored]

    # ── internals ─────────────────────────────────────────────────────────
    def _call(self, query, parent, child) -> Result:
        meta: dict = {"query": query, "parent": parent, "child": child}

        if query is not None:
            ranked = self._search(query)
            meta["matches"] = [{"name": n.name, "depth": n.depth, "score": round(s, 4)}
                               for n, s in ranked]
            matches = [(n, s) for n, s in ranked if s >= self.min_score]
            if not matches:
                return self._no_match(ranked, meta)
            if child is not None:
                # "check this child of whatever matched": only meaningful for one match
                start = matches[0][0]
                meta["start"] = start.name
                return self._child(start, child, meta)
            return self._listing_for_matches(matches, meta)

        if parent is None and child is not None:
            raise ToolError(
                "`child` must be used together with `parent`, the category it was listed "
                f"under. To load the skill {child!r} directly, pass it as `parent`."
            )
        if parent is None:
            raise ToolError(
                "provide `query`: a short description of the skill you need "
                "(e.g. \"verify numeric claims against primary sources\"). "
                "`parent` only accepts names from an earlier SkillTree result."
            )
        node = self.tree.get(parent)
        if node is None:
            raise ToolError(
                f"no skill or category named {parent!r}. Use a name exactly as an earlier "
                "SkillTree result printed it, or search again with `query`."
            )
        if node.depth < self.embed_depth and not node.is_leaf:
            raise ToolError(
                f"{node.name!r} is too broad to list directly. Call SkillTree with `query` "
                "describing the skill you need instead."
            )
        meta["start"] = node.name
        if child is not None:
            return self._child(node, child, meta)
        if node.is_leaf:
            return self._load(node, meta)
        return self._listing(node.children, meta, header=None)

    def _search(self, query: str) -> list[tuple[Node, float]]:
        if self.embedder is None or self.entry_vecs is None:
            raise ToolError("embedding search is unavailable; call with `parent` instead")
        q = self.embedder.encode([query], query=True)[0]
        self._qvec = q
        scores = self.entry_vecs @ q
        order = np.argsort(-scores)[: self.top_k]
        return [(self.entries[i], float(scores[i])) for i in order]

    def _no_match(self, ranked: list[tuple[Node, float]], meta: dict) -> Result:
        best = ranked[0][1] if ranked else float("nan")
        meta.update(action="no_match", returned=[], min_score=self.min_score)
        return Result(
            "No skill in the library matches this query closely enough "
            f"(best similarity {best:.2f}, threshold {self.min_score:.2f}).\n"
            "The query should describe the kind of method you need (e.g. \"verify a "
            "numeric claim against primary sources\"), not the facts of the question. "
            "Rephrase it once in those terms, or continue the task without a skill.",
            meta,
        )

    def _child(self, node: Node, child: str, meta: dict) -> Result:
        target = next((c for c in node.children if c.name == child), None)
        if target is None:
            names = ", ".join(c.name for c in node.children) or "(none)"
            raise ToolError(f"{child!r} is not under {node.name!r}. Entries under it: {names}")
        if target.is_leaf:
            return self._load(target, meta)
        return self._listing([target], meta, header=None)

    def _listing_for_matches(self, matches: list[tuple[Node, float]], meta: dict) -> Result:
        # A matched category is shown by its contents; a matched leaf is shown as itself
        # (it is loaded only when the model names it).
        shown: list[Node] = []
        for node, _ in matches:
            for n in ([node] if node.is_leaf else node.children):
                if n not in shown:
                    shown.append(n)
        cats = [(n.name, sc) for n, sc in matches if not n.is_leaf]
        if self.listing == "ranked":
            names = [f"{c} [{sc:.2f}]" for c, sc in cats]
        else:
            names = [c for c, _ in cats]
        header = f"Closest match{'es' if len(cats) > 1 else ''}: {', '.join(names)}" if cats else None
        return self._listing(shown, meta, header=header)

    def _score(self, node: Node) -> float | None:
        v = self.node_vec.get(id(node))
        return None if v is None or self._qvec is None else float(v @ self._qvec)

    def _listing(self, nodes: list[Node], meta: dict, header: str | None) -> Result:
        if self.listing == "ranked" and self._qvec is not None:
            return self._ranked_listing(nodes, meta, header)
        return self._plain_listing(nodes, meta, header)

    def _ranked_listing(self, nodes: list[Node], meta: dict, header: str | None) -> Result:
        """Entries sorted by similarity to the query. Under each category, the names of
        what it contains (skills and subcategories, no descriptions). When the listing
        itself contains skills, it ends with the exact call that loads the best one."""
        by_score = lambda n: -(self._score(n) or 0.0)  # noqa: E731

        def tag(n: Node) -> str:
            sc = self._score(n)
            return f" [{sc:.2f}]" if sc is not None else ""

        lines = ["## Available Skills (most relevant first; [similarity to your query])"]
        if header:
            lines.insert(0, header + "\n")
        ordered = sorted(nodes, key=by_score)
        for n in ordered:
            if n.is_leaf:
                lines.append(f"- **{n.name}**{tag(n)}: {n.description}")
                continue
            k = len(n.children)
            lines.append(f"- **{n.name}** (category, {k} entr{'y' if k == 1 else 'ies'}){tag(n)}: {n.description}")
            inside = [c.name + ("" if c.is_leaf else " (category)") for c in sorted(n.children, key=by_score)]
            lines.append(f"    contains: {', '.join(inside)}")
        skills = [n for n in ordered if n.is_leaf]
        best = skills[0] if skills else None
        if best is not None:
            lines += ["", f"Best match: {best.name}{tag(best)}. Load it with "
                          f'skilltree({{"parent": "{best.name}"}}), or load another skill above '
                          "the same way. A listing does not contain a skill's instructions."]
        meta.update(action="list", returned=[n.name for n in ordered], listing="ranked",
                    best=({"name": best.name, "score": round(self._score(best) or 0.0, 4)} if best else None))
        return Result("\n".join(lines), meta)

    def _plain_listing(self, nodes: list[Node], meta: dict, header: str | None) -> Result:
        lines = ["## Available Skills"]
        if header:
            lines.insert(0, header + "\n")
        for n in nodes:
            if n.is_leaf:
                lines.append(f"- **{n.name}**: {n.description}")
            else:
                k = len(n.children)
                lines.append(f"- **{n.name}** (category, {k} entr{'y' if k == 1 else 'ies'}): "
                             f"{n.description}")
        meta.update(action="list", returned=[n.name for n in nodes])
        return Result("\n".join(lines), meta)

    def _load(self, node: Node, meta: dict) -> Result:
        files = []
        for p in sorted(node.path.rglob("*")):
            if p.is_file() and p.name != SKILL_FILE and not any(
                part.startswith(".") for part in p.relative_to(node.path).parts
            ):
                files.append(f"<file>{p}</file>")
            if len(files) >= MAX_LISTED_FILES:
                break
        out = "\n".join([
            f'<skill_content name="{node.name}">',
            f"# Skill: {node.name}",
            "",
            node.skill_body(),
            "",
            f"Base directory for this skill: {Path(node.path).as_uri()}",
            "Relative paths in this skill (e.g., scripts/, reference/) are relative to this base directory.",
            "Note: file list is sampled.",
            "",
            "<skill_files>",
            "\n".join(files),
            "</skill_files>",
            "</skill_content>",
        ])
        meta.update(action="load", returned=[node.name])
        return Result(out, meta)


# A worked example of the search -> load sequence (SKILLTREE_EXAMPLES=1). Models often
# stop after the first listing and never load a skill; this shows the follow-up call.
# The names are made up so the example does not point at any real skill in the tree.
FEW_SHOT = """\
Example (the names here are illustrative; use the names your own results print):
1. skilltree({"query": "check that a list or count answer is complete"})
   -> Closest match: research-methods
      ## Available Skills
      - **exhaustive-enumeration**: build the full candidate list from several sources before counting
      - **source-checking** (category, 3 entries): methods for checking claims against sources
2. A listing only names skills; it does not contain their instructions. A listed skill
   fits the task, so load it in the next call:
   skilltree({"parent": "exhaustive-enumeration"})
   -> <skill_content name="exhaustive-enumeration"> ...the skill's full instructions... </skill_content>
3. Follow the loaded instructions while you work on the task.
To look inside a category instead, call skilltree({"parent": "source-checking"}) to list its
entries, then load one the same way.
Rule: whenever a result lists a skill that fits your task, load it with `parent` in your
next call before doing anything else."""


def tool_description(tree: SkillTree, *, names: str = "none", embed_depth: int = 1,
                     examples: bool = False) -> str:
    """Description shown to the model in the tool schema.

    names: "none" (default), "top" (names of the entry layer), or "all" (the full name
    tree: the ablation where the model can jump straight to a leaf by name).
    examples: append FEW_SHOT, a worked search -> load example.
    """
    text = [
        "Find and load skills from a hierarchical skill library. A skill is a set of "
        "instructions for a kind of task (a method or workflow, not facts). Use this tool "
        "at the start of a task, and again when a new part of the task needs a different "
        "method. If nothing relevant is found, continue without a skill.",
        "",
        "Parameters:",
        "- `query`: START a new search. Describe the kind of skill or method you need, "
        "e.g. \"verify that a count or superlative answer is exhaustive\". Do not put the "
        "question's facts or a web-search query here: this searches skills, not the web. "
        "Returns the closest category and the entries under it. Use `query` only to start "
        "a traversal, never to continue one.",
        "- `parent`: CONTINUE from an earlier result. Give a name exactly as a result "
        "printed it. A category name lists the entries under it; a skill name loads that "
        "skill's full instructions.",
        "- `child`: optional, only together with `parent`: return just this one entry "
        "under `parent` (a skill is loaded in full).",
        "",
        "Typical use: (1) `query` -> a list of entries; (2) `parent` = a category from that "
        "list to go deeper, or `parent` = a skill name to load it; (3) follow the loaded "
        "skill's instructions.",
        "Results list entries as `- **name**: description`; entries marked (category) "
        "contain more entries.",
    ]
    if names == "top":
        top = tree.entry_layer(embed_depth)
        text += ["", "Top-level categories: " + ", ".join(n.name for n in top)]
    elif names == "all":
        text += ["", "Library layout (names only):", tree.render()]
    elif names != "none":
        raise ValueError(f"names must be none|top|all, not {names!r}")
    if examples:
        text += ["", FEW_SHOT]
    return "\n".join(text)


def from_env(tree_path: str | Path | None = None, *, with_embedder: bool = True) -> Navigator:
    """Build a Navigator from SKILLTREE_* environment variables."""
    tree = SkillTree.load(tree_path or os.environ.get("SKILLTREE_PATH") or ".skilltree")
    embedder = None
    if with_embedder:
        from .embed import Embedder
        embedder = Embedder()
    return Navigator(
        tree,
        embedder,
        embed_depth=int(os.environ.get("SKILLTREE_EMBED_DEPTH", "1")),
        top_k=int(os.environ.get("SKILLTREE_TOP_K", "1")),
        min_score=float(os.environ.get("SKILLTREE_MIN_SCORE", DEFAULT_MIN_SCORE)),
        listing=os.environ.get("SKILLTREE_LISTING", "plain").strip().lower() or "plain",
    )
