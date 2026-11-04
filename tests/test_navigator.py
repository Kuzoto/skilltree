"""Navigator semantics on a small synthetic tree, with a bag-of-words stand-in embedder."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from skilltree.navigator import Navigator, tool_description
from skilltree.organizer.organize import _node_md
from skilltree.tree import SkillTree


class WordEmbedder:
    """Deterministic: one dimension per vocabulary word, L2-normalised counts."""

    model_name = "words"

    def __init__(self):
        self.vocab: dict[str, int] = {}

    def encode(self, texts, *, query=False):
        rows = []
        for t in texts:
            v = np.zeros(512, dtype=np.float32)
            for w in re.findall(r"[a-z]+", t.lower()):
                v[self.vocab.setdefault(w, len(self.vocab) % 512)] += 1
            rows.append(v / (np.linalg.norm(v) or 1))
        return np.stack(rows)


def _category(path: Path, name: str, desc: str) -> Path:
    path.mkdir(parents=True)
    (path / "NODE.md").write_text(_node_md(name, desc))
    return path


def _skill(path: Path, desc: str, body: str = "Do the thing.") -> None:
    path.mkdir(parents=True)
    (path / "SKILL.md").write_text(f"---\nname: {path.name}\ndescription: {desc}\n---\n\n{body}\n")


@pytest.fixture
def tree(tmp_path) -> SkillTree:
    root = tmp_path / "tree"
    research = _category(root / "research", "research", "web search and fact verification for research questions")
    verify = _category(research / "verification", "verification", "verify numbers and claims")
    _skill(verify / "numeric-check", "check numeric claims against sources", "Step 1: find two sources.")
    (verify / "numeric-check" / "scripts").mkdir()
    (verify / "numeric-check" / "scripts" / "check.py").write_text("print(1)\n")
    _skill(verify / "premise-check", "detect false premises")
    _skill(research / "search-tips", "search the web for current facts")
    code = _category(root / "coding", "coding", "programming problems, python code and testing")
    _skill(code / "unit-tests", "write and run tests for python code")
    _skill(root / "json-format", "format the final answer as json")  # shallow leaf
    return SkillTree.load(root)


@pytest.fixture
def nav(tree) -> Navigator:
    return Navigator(tree, WordEmbedder(), embed_depth=1)


def test_load(tree):
    assert len(tree.leaves()) == 5
    assert tree.get("numeric-check").depth == 3
    assert tree.get("research/verification/numeric-check") is tree.get("numeric-check")
    # entry layer for x=1: the depth-1 nodes (two categories and the shallow leaf)
    assert {n.name for n in tree.entry_layer(1)} == {"research", "coding", "json-format"}
    # for x=2: depth-2 nodes plus leaves that end above depth 2
    assert {n.name for n in tree.entry_layer(2)} == {
        "verification", "search-tips", "unit-tests", "json-format"}


def test_duplicate_names_rejected(tmp_path):
    root = tmp_path / "t"
    a = _category(root / "a", "a", "first")
    b = _category(root / "b", "b", "second")
    _skill(a / "same", "x")
    _skill(b / "same", "y")
    with pytest.raises(ValueError, match="duplicate"):
        SkillTree.load(root)


def test_unquoted_yaml_description_rejected(tmp_path):
    root = tmp_path / "t"
    (root / "a").mkdir(parents=True)
    (root / "a" / "NODE.md").write_text("---\nname: a\ndescription: Covers: things\n---\n")
    with pytest.raises(ValueError, match="description"):
        SkillTree.load(root)


def test_query_lists_children_of_best_match(nav):
    res = nav.call(query="python code testing")
    assert res.meta["action"] == "list"
    assert res.meta["matches"][0]["name"] == "coding"
    assert res.output.startswith("Closest match: coding")
    assert "## Available Skills\n- **unit-tests**: write and run tests for python code" in res.output


def test_query_matching_shallow_leaf_lists_it_without_loading(nav):
    res = nav.call(query="format the final answer as json")
    assert res.meta["returned"] == ["json-format"]
    assert "<skill_content" not in res.output


def test_parent_lists_children_and_marks_categories(nav):
    res = nav.call(parent="research")
    assert res.output.splitlines() == [
        "## Available Skills",
        "- **search-tips**: search the web for current facts",
        "- **verification** (category, 2 entries): verify numbers and claims",
    ]


def test_parent_leaf_loads_skill_like_opencode(nav, tree):
    res = nav.call(parent="numeric-check")
    assert res.meta["action"] == "load"
    out = res.output
    assert out.startswith('<skill_content name="numeric-check">\n# Skill: numeric-check\n\nStep 1: find two sources.')
    assert "name: numeric-check" not in out  # frontmatter stripped, as opencode does
    assert f"Base directory for this skill: {tree.get('numeric-check').path.as_uri()}" in out
    assert out.rstrip().endswith("</skill_content>")
    assert "scripts/check.py</file>" in out


def test_child_of_category_returns_only_that_entry(nav):
    res = nav.call(parent="research", child="verification")
    assert res.output.splitlines() == [
        "## Available Skills",
        "- **verification** (category, 2 entries): verify numbers and claims",
    ]


def test_child_leaf_is_loaded(nav):
    res = nav.call(parent="verification", child="premise-check")
    assert res.meta["action"] == "load"
    assert '<skill_content name="premise-check">' in res.output


def test_query_with_child_checks_child_of_match(nav):
    res = nav.call(query="web search fact verification research", child="search-tips")
    assert res.meta["start"] == "research"
    assert res.meta["action"] == "load"


def test_errors(tree):
    nav = Navigator(tree, WordEmbedder(), embed_depth=2)
    assert "provide `query`" in nav.call().output
    assert "must be used together with `parent`" in nav.call(child="numeric-check").output
    # depth-1 category is above the embed depth: must be reached by query
    res = nav.call(parent="research")
    assert res.meta["action"] == "error" and "too broad" in res.output
    # ...but a shallow leaf can still be loaded by name
    assert nav.call(parent="json-format").meta["action"] == "load"
    assert "no skill or category named 'nope'" in nav.call(parent="nope").output
    res = nav.call(parent="verification", child="unit-tests")
    assert "not under 'verification'" in res.output
    assert "numeric-check, premise-check" in res.output


def test_no_embedder_means_no_query(tree):
    nav = Navigator(tree, None, embed_depth=1)
    assert "unavailable" in nav.call(query="anything").output
    assert nav.call(parent="coding").meta["action"] == "list"


def test_top_k_merges_matches(tree):
    nav = Navigator(tree, WordEmbedder(), embed_depth=1, top_k=2)
    res = nav.call(query="python code testing and web search research")
    assert {m["name"] for m in res.meta["matches"]} == {"coding", "research"}
    assert res.output.startswith("Closest matches:")


def test_tool_description_name_modes(tree):
    none = tool_description(tree, names="none")
    assert "unit-tests" not in none and "research" not in none.split("Parameters:")[1]
    assert "Top-level categories: coding, json-format, research" in tool_description(tree, names="top")
    full = tool_description(tree, names="all")
    assert "    - numeric-check" in full


def test_cli_call_without_query_needs_no_model(tree):
    out = subprocess.run(
        [sys.executable, "-m", "skilltree.cli", "call", str(tree.root.path), "--parent", "coding"],
        capture_output=True, text=True, check=True,
    ).stdout
    assert "- **unit-tests**" in out


def test_server_protocol(tree, monkeypatch, tmp_path):
    """Drive skilltree.server over stdin/stdout with the stand-in embedder."""
    script = tmp_path / "run_server.py"
    script.write_text(
        "import sys; sys.path.insert(0, %r)\n"
        "import skilltree.navigator as nav, test_navigator as t\n"
        "orig = nav.from_env\n"
        "nav.from_env = lambda *a, **k: nav.Navigator(nav.SkillTree.load(%r), t.WordEmbedder())\n"
        "import skilltree.server as s; s.from_env = nav.from_env; s.main()\n"
        % (str(Path(__file__).parent), str(tree.root.path))
    )
    log = tmp_path / "calls.jsonl"
    reqs = [{"id": 0, "ping": True}, {"id": 1, "parent": "coding", "session": "s1"},
            {"id": 2, "query": "python code testing", "session": "s1"}]
    proc = subprocess.run(
        [sys.executable, str(script)], input="\n".join(json.dumps(r) for r in reqs) + "\n",
        capture_output=True, text=True, check=True, env={**__import__("os").environ, "SKILLTREE_LOG": str(log)},
    )
    lines = [json.loads(x) for x in proc.stdout.splitlines()]
    assert lines[0]["ready"] is True and lines[0]["nodes"] == 8
    assert [x["id"] for x in lines[1:]] == [0, 1, 2]
    assert "- **unit-tests**" in lines[2]["output"]
    logged = [json.loads(x) for x in log.read_text().splitlines()]
    assert [x["action"] for x in logged] == ["list", "list"]  # the ping is not logged
    assert logged[0]["session"] == "s1"


def test_no_match_below_min_score(tree):
    nav = Navigator(tree, WordEmbedder(), embed_depth=1, min_score=0.99)
    res = nav.call(query="verify numbers")
    assert res.meta["action"] == "no_match" and res.meta["returned"] == []
    assert res.meta["matches"]  # scores are still logged for calibration
    assert "No skill in the library matches" in res.output
    # query + child also stops at the cutoff instead of descending into a weak match
    assert nav.call(query="verify numbers", child="verification").meta["action"] == "no_match"


def test_min_score_zero_keeps_old_behaviour(tree):
    nav = Navigator(tree, WordEmbedder(), embed_depth=1, min_score=0.0)
    assert nav.call(query="verify numbers and claims").meta["action"] == "list"


def test_tool_description_explains_params(tree):
    d = tool_description(tree)
    for p in ("`query`", "`parent`", "`child`"):
        assert p in d
    assert "only to start" in d and "never to continue" in d
