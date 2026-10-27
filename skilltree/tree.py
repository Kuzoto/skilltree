"""Load a skill tree from disk.

Every directory under the tree root is a node:

    <root>/NODE.md                     optional; describes the library as a whole
    <root>/<category>/NODE.md          internal node: frontmatter `name` + `description`
    <root>/<category>/<skill>/SKILL.md leaf: an unmodified skill (plus any files it ships)

The root has depth 0, its children depth 1, and so on. Node names must be unique
across the tree, because the model refers to nodes by name alone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

NODE_FILE = "NODE.md"
SKILL_FILE = "SKILL.md"

_FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n?", re.DOTALL)


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Return (frontmatter dict, body). Missing or malformed frontmatter -> ({}, text)."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    return meta, text[match.end():]


def _clean(description: object) -> str:
    return " ".join(str(description or "").split())


@dataclass(eq=False)
class Node:
    name: str
    description: str
    path: Path
    depth: int
    is_leaf: bool
    parent: Node | None = None
    children: list[Node] = field(default_factory=list)

    @property
    def rel(self) -> str:
        """Slash path from the root ("" for the root itself)."""
        parts: list[str] = []
        node: Node | None = self
        while node is not None and node.parent is not None:
            parts.append(node.name)
            node = node.parent
        return "/".join(reversed(parts))

    def skill_body(self) -> str:
        """SKILL.md content without its frontmatter (leaves only)."""
        _, body = split_frontmatter((self.path / SKILL_FILE).read_text(encoding="utf-8"))
        return body.strip()

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


class SkillTree:
    def __init__(self, root: Node):
        self.root = root
        self.by_name: dict[str, Node] = {}
        for node in root.walk():
            if node is root:
                continue
            other = self.by_name.get(node.name)
            if other is not None:
                raise ValueError(
                    f"duplicate node name {node.name!r}: {other.path} and {node.path}"
                )
            self.by_name[node.name] = node

    @classmethod
    def load(cls, path: str | Path) -> SkillTree:
        path = Path(path).resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"skill tree not found: {path}")
        meta: dict = {}
        if (path / NODE_FILE).is_file():
            meta, _ = split_frontmatter((path / NODE_FILE).read_text(encoding="utf-8"))
        root = Node(
            name=str(meta.get("name") or "root"),
            description=_clean(meta.get("description")),
            path=path,
            depth=0,
            is_leaf=False,
        )
        _load_children(root)
        return cls(root)

    def get(self, ref: str) -> Node | None:
        """Look a node up by name or by slash path from the root."""
        ref = ref.strip().strip("/")
        if ref in self.by_name:
            return self.by_name[ref]
        if "/" in ref:
            node = self.root
            for part in ref.split("/"):
                node = next((c for c in node.children if c.name == part), None)
                if node is None:
                    return None
            return node
        return None

    def nodes(self) -> list[Node]:
        return [n for n in self.root.walk() if n is not self.root]

    def leaves(self) -> list[Node]:
        return [n for n in self.nodes() if n.is_leaf]

    def entry_layer(self, embed_depth: int) -> list[Node]:
        """Nodes the embedding search chooses between: every node at `embed_depth`,
        plus leaves on branches that end above it (otherwise they would be unreachable)."""
        return [
            n for n in self.nodes()
            if n.depth == embed_depth or (n.is_leaf and n.depth < embed_depth)
        ]

    def render(self, *, max_depth: int | None = None, descriptions: bool = False) -> str:
        """Indented name tree, for inspection and the optional name-map ablation."""
        lines: list[str] = []
        for node in self.nodes():
            if max_depth is not None and node.depth > max_depth:
                continue
            line = "  " * (node.depth - 1) + "- " + node.name
            if descriptions:
                line += f": {node.description}"
            lines.append(line)
        return "\n".join(lines)


def _load_children(node: Node) -> None:
    for sub in sorted(p for p in node.path.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if (sub / SKILL_FILE).is_file():
            meta, _ = split_frontmatter((sub / SKILL_FILE).read_text(encoding="utf-8"))
            child = Node(
                name=sub.name,  # opencode names skills by directory, so do we
                description=_clean(meta.get("description")) or "Reusable skill.",
                path=sub,
                depth=node.depth + 1,
                is_leaf=True,
                parent=node,
            )
        elif (sub / NODE_FILE).is_file():
            meta, _ = split_frontmatter((sub / NODE_FILE).read_text(encoding="utf-8"))
            if not _clean(meta.get("description")):
                # The model chooses categories by description alone; an empty one is
                # almost always unquoted YAML (e.g. a ": " inside the text).
                raise ValueError(f"{sub / NODE_FILE}: missing or unparseable description")
            child = Node(
                name=str(meta.get("name") or sub.name),
                description=_clean(meta.get("description")),
                path=sub,
                depth=node.depth + 1,
                is_leaf=False,
                parent=node,
            )
            _load_children(child)
        else:
            continue  # bundled resource dirs inside a skill, stray folders, ...
        node.children.append(child)
