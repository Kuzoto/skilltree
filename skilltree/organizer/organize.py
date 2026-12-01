"""Organize the skills of finished EvoSkill runs into a skill tree.

    skilltree organize --run RUN_DIR [--run RUN_DIR ...] [--skills-dir DIR ...] --out TREE_DIR

Pipeline (top-down, one split per internal node):
  1. Collect skills: for each --run, the best frontier program's .claude/skills (read
     from git, so the run's checkout is untouched); each --skills-dir is taken as is.
  2. Embed every skill description (the same encoder the tool searches with).
  3. Split: if a group has more than --max-children skills, cluster it into
     ceil(n / max_children) groups (agglomerative, ward). Singleton clusters stay
     as leaves of the current node instead of becoming one-skill categories.
  4. Name: an LLM names and describes each new category from its member skills, then
     may move clear misfits between sibling categories (one call per split).
  5. Recurse into each category, then write the tree: NODE.md per category, each
     skill copied unchanged. organizer.json records sources, parameters and moves.

LLM endpoint (any OpenAI-compatible server). Defaults to a local vLLM server, never to
a paid API. The first match wins:
  1. --base-url                      (explicit endpoint)
  2. ORGANIZER_BASE_URL              (a different organizer on purpose; a paid API
                                      needs ORGANIZER_API_KEY / --api-key as well)
  3. --served NAME                   (a server started by `scripts/submit.sh vllm`,
                                      found through runs/vllm/NAME.node)
  4. VLLM_BASE_URL                   (the server the EvoSkill job used; sbatch_evoskill.sh
                                      sets it, and passes the run's served model)
Model: --model, ORGANIZER_MODEL, the --served name, VLLM_SERVED, else the first model the
server lists at /v1/models. API key: --api-key, ORGANIZER_API_KEY, else "EMPTY" (vLLM
does not check it). With no endpoint at all the organizer stops with an error instead
of guessing. --no-llm names categories mechanically (for tests).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from ..tree import NODE_FILE, SKILL_FILE, split_frontmatter

DEFAULT_EXCLUDE = ("skill-creator",)


@dataclass
class Skill:
    name: str
    description: str
    src: Path        # directory holding SKILL.md (+ bundled files)
    origin: str      # run/program or skills dir it came from
    vec: np.ndarray | None = None


@dataclass
class Group:
    name: str
    description: str
    skills: list[Skill] = field(default_factory=list)
    children: list[Group] = field(default_factory=list)


# ── collection ────────────────────────────────────────────────────────────────

def _git(run: Path, *args: str, binary: bool = False):
    out = subprocess.run(["git", "-C", str(run), *args], capture_output=True, check=True)
    return out.stdout if binary else out.stdout.decode()


def best_program(run: Path) -> str:
    """Highest-scoring frontier program, as EvoSkill's ProgramManager defines it."""
    best, best_score = None, float("-inf")
    for tag in _git(run, "tag", "-l", "frontier/*").split():
        name = tag[len("frontier/"):]
        try:
            cfg = yaml.safe_load(_git(run, "show", f"program/{name}:.claude/program.yaml")) or {}
        except subprocess.CalledProcessError:
            continue
        score = (cfg.get("metadata") or {}).get("score")
        if score is not None and float(score) > best_score:
            best, best_score = name, float(score)
    if best is None:
        raise ValueError(f"{run}: no scored frontier program (has the run finished?)")
    return best


def extract_run_skills(run: Path, program: str, dest: Path) -> Path:
    """Write program/<program>:.claude/skills into dest; return the skills dir."""
    data = _git(run, "archive", "--format=tar", f"program/{program}", ".claude/skills", binary=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter="data")
    return dest / ".claude" / "skills"


def read_skills(skills_dir: Path, origin: str, exclude: set[str]) -> list[Skill]:
    out = []
    for d in sorted(skills_dir.iterdir()):
        md = d / SKILL_FILE
        if d.name in exclude or not md.is_file():
            continue
        meta, _ = split_frontmatter(md.read_text(encoding="utf-8"))
        desc = " ".join(str(meta.get("description") or "").split()) or d.name
        out.append(Skill(d.name, desc, d, origin))
    return out


def _digest(skill_dir: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(skill_dir.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(skill_dir)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def dedupe(skills: list[Skill]) -> list[Skill]:
    """Identical copies collapse to one; different skills sharing a name get the origin
    appended, since tree node names must be unique."""
    by_name: dict[str, list[Skill]] = {}
    for s in skills:
        by_name.setdefault(s.name, []).append(s)
    out = []
    for name, group in by_name.items():
        seen: dict[str, Skill] = {}
        for s in group:
            seen.setdefault(_digest(s.src), s)
        variants = list(seen.values())
        if len(variants) > 1:
            for s in variants:
                s.name = f"{name}--{re.sub(r'[^A-Za-z0-9._-]+', '-', s.origin.split('@')[0])}"
        out.extend(variants)
    return out


# ── clustering ────────────────────────────────────────────────────────────────

def cluster(skills: list[Skill], k: int) -> list[list[Skill]]:
    from sklearn.cluster import AgglomerativeClustering

    # Ward on L2-normalised vectors (Euclidean ~ cosine). Average linkage was tried
    # first: on 13 real skills it split off singletons and left one cluster of 10,
    # so the tree degenerated into a chain.
    X = np.stack([s.vec for s in skills])
    labels = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(X)
    groups: dict[int, list[Skill]] = {}
    for s, label in zip(skills, labels):
        groups.setdefault(int(label), []).append(s)
    return [groups[i] for i in sorted(groups)]


# ── naming ────────────────────────────────────────────────────────────────────

class Namer:
    def __init__(self, model: str, base_url: str, api_key: str):
        from openai import OpenAI

        self.client = OpenAI(base_url=base_url, api_key=api_key)
        self.model = model

    def _json(self, prompt: str) -> dict:
        # Thinking models (Qwen3.5 on vLLM) can spend the whole completion on reasoning
        # and return empty content for the naming prompt, so thinking is off unless
        # ORGANIZER_THINKING=1. Servers whose chat template has no enable_thinking ignore it.
        thinking = os.environ.get("ORGANIZER_THINKING", "0") == "1"
        resp = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
            extra_body={"chat_template_kwargs": {"enable_thinking": thinking}},
        )
        choice = resp.choices[0]
        text = choice.message.content or ""
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ValueError(f"no JSON object in LLM reply (finish_reason={choice.finish_reason}): {text[:300]!r}")
        return json.loads(match.group(0))

    def name_split(self, parent: str, clusters: list[list[Skill]]) -> tuple[list[dict], dict[str, int]]:
        """Name each cluster; return ([{name, description}], {skill: new cluster index})."""
        blocks = []
        for i, members in enumerate(clusters):
            lines = "\n".join(f"  - {s.name}: {s.description[:400]}" for s in members)
            blocks.append(f"Group {i}:\n{lines}")
        prompt = (
            "You are organizing a library of agent skills into a navigable tree. An agent will "
            "pick a category by reading only its name and description, so each description must "
            "say what tasks the category's skills help with, concretely enough to tell sibling "
            "categories apart.\n\n"
            f"These skill groups are being created under the category \"{parent}\".\n\n"
            + "\n\n".join(blocks)
            + "\n\nThe name and description of a group must cover every skill in it, not just "
            "the first. Write descriptions like this example: \"Writing and testing code for "
            "competitive-programming problems: stdin/stdout templates, running sample cases, "
            "and checking edge cases before submitting.\"\n\n"
            "Return one JSON object and nothing else:\n"
            '{"categories": [{"name": "<kebab-case, 2-4 words>", "description": "<1-2 sentences>"}, '
            '... one per group, in group order],\n'
            ' "moves": {"<skill-name>": <group index>, ...}}\n'
            "Only list a skill in \"moves\" if it clearly belongs in a different group; usually "
            "\"moves\" is empty."
        )
        # Small models sometimes return a category per skill instead of per group; ask
        # again with the count spelled out before giving up.
        for attempt in range(3):
            data = self._json(prompt)
            cats = data.get("categories") or []
            if len(cats) == len(clusters):
                break
            if attempt == 0:
                prompt += (f"\n\nThere are exactly {len(clusters)} groups (Group 0 to Group "
                           f"{len(clusters) - 1}). Return exactly {len(clusters)} categories, one per "
                           "group, not one per skill.")
        else:
            # Still miscounted: name each group on its own (siblings listed so the
            # descriptions stay distinguishable) and skip moves for this split.
            print(f"  namer: {len(cats)} categories for {len(clusters)} groups under {parent!r}; "
                  "naming groups one at a time", flush=True)
            return [self._name_one(parent, blocks, i) for i in range(len(clusters))], {}
        moves = {str(k): int(v) for k, v in (data.get("moves") or {}).items()
                 if isinstance(v, int) and 0 <= v < len(clusters)}
        return cats, moves

    def _name_one(self, parent: str, blocks: list[str], i: int) -> dict:
        others = "\n\n".join(b for j, b in enumerate(blocks) if j != i)
        prompt = (
            "You are organizing a library of agent skills into a navigable tree. An agent will "
            "pick a category by reading only its name and description.\n\n"
            f"Name ONE new category under \"{parent}\" for this group of skills:\n\n{blocks[i]}\n\n"
            f"Its sibling categories will hold these other groups:\n\n{others}\n\n"
            "The name and description must cover every skill in the group and tell it apart "
            "from the siblings. Return one JSON object and nothing else:\n"
            '{"name": "<kebab-case, 2-4 words>", "description": "<1-2 sentences>"}'
        )
        data = self._json(prompt)
        if not data.get("name"):
            raise ValueError(f"no category name for group {i} under {parent!r}: {data}")
        return {"name": data["name"], "description": data.get("description", "")}


def _repo_root() -> Path:
    return Path(os.environ.get("SKILLTREE_DIR") or Path(__file__).resolve().parents[2])


def _served_url(served: str) -> str:
    node = _repo_root() / "runs" / "vllm" / f"{served}.node"
    if not node.is_file():
        raise ValueError(f"--served {served}: {node} not found (is the vLLM server job running?)")
    return f"http://{node.read_text().strip()}/v1"


def _listed_model(base_url: str, api_key: str) -> str:
    from openai import OpenAI

    try:
        models = [m.id for m in OpenAI(base_url=base_url, api_key=api_key).models.list()]
    except Exception as e:  # noqa: BLE001 - surface any connection problem as a usage error
        raise ValueError(f"cannot list models at {base_url}: {e}") from e
    if not models:
        raise ValueError(f"{base_url} serves no models")
    return models[0]


def resolve_endpoint(args) -> dict:
    """Pick the namer endpoint: explicit choice first, then the local vLLM server.
    Never falls back to a paid API."""
    env = os.environ
    if args.base_url:
        base_url, source = args.base_url, "--base-url"
    elif env.get("ORGANIZER_BASE_URL"):
        base_url, source = env["ORGANIZER_BASE_URL"], "ORGANIZER_BASE_URL"
    elif args.served:
        base_url, source = _served_url(args.served), f"--served {args.served}"
    elif env.get("VLLM_BASE_URL"):
        base_url, source = env["VLLM_BASE_URL"], "VLLM_BASE_URL"
    else:
        raise ValueError(
            "no LLM endpoint for naming categories. Use the vLLM server EvoSkill ran on "
            "(--served NAME or VLLM_BASE_URL), pick another with --base-url / "
            "ORGANIZER_BASE_URL, or pass --no-llm.")
    api_key = args.api_key or env.get("ORGANIZER_API_KEY") or "EMPTY"
    model = (args.model or env.get("ORGANIZER_MODEL") or args.served or env.get("VLLM_SERVED")
             or _listed_model(base_url, api_key))
    return {"base_url": base_url, "model": model, "api_key": api_key, "source": source}


def _mechanical_names(clusters: list[list[Skill]]) -> list[dict]:
    return [{"name": f"group-{i}-{c[0].name}",
             "description": "Skills for: " + "; ".join(s.description[:80] for s in c[:3])}
            for i, c in enumerate(clusters)]


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "category"


# ── build ─────────────────────────────────────────────────────────────────────

def build(group: Group, *, max_children: int, namer: Namer | None, used: set[str],
          log: list[dict], depth: int = 0) -> None:
    skills = group.skills
    if len(skills) <= max_children:
        return
    k = min(max_children, max(2, math.ceil(len(skills) / max_children)))
    clusters = cluster(skills, k)

    moves: dict[str, int] = {}
    if namer is not None:
        cats, moves = namer.name_split(group.name, clusters)
    else:
        cats = _mechanical_names(clusters)
    for name, target in moves.items():
        src = next((i for i, c in enumerate(clusters) for s in c if s.name == name), None)
        if src is None or src == target:
            continue
        skill = next(s for s in clusters[src] if s.name == name)
        clusters[src].remove(skill)
        clusters[target].append(skill)
        log.append({"move": name, "from": cats[src]["name"], "to": cats[target]["name"]})

    group.skills = []
    for cat, members in zip(cats, clusters):
        if not members:
            continue
        if len(members) == 1:          # no one-skill categories
            group.skills.append(members[0])
            continue
        name = _slug(str(cat.get("name", "")))
        while name in used:
            name += "-2"
        used.add(name)
        child = Group(name, " ".join(str(cat.get("description", "")).split()), members)
        group.children.append(child)
        log.append({"category": name, "parent": group.name, "depth": depth + 1,
                    "skills": [s.name for s in members]})
        build(child, max_children=max_children, namer=namer, used=used, log=log, depth=depth + 1)


def _node_md(name: str, description: str) -> str:
    meta = yaml.safe_dump({"name": name, "description": description}, sort_keys=False).strip()
    return f"---\n{meta}\n---\n"


def write(group: Group, path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / NODE_FILE).write_text(_node_md(group.name, group.description))
    for s in group.skills:
        shutil.copytree(s.src, path / s.name)
    for child in group.children:
        write(child, path / child.name)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="skilltree organize", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="append", default=[], type=Path,
                    help="EvoSkill run project dir (repeatable); RUN or RUN@PROGRAM")
    ap.add_argument("--skills-dir", action="append", default=[], type=Path,
                    help="plain directory of skill folders (repeatable)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--max-children", type=int, default=6)
    ap.add_argument("--exclude", default=",".join(DEFAULT_EXCLUDE),
                    help="comma list of skill names to leave out")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--base-url", help="OpenAI-compatible endpoint (default: see LLM endpoint above)")
    ap.add_argument("--served", help="served name of a `scripts/submit.sh vllm` server "
                    "(endpoint read from runs/vllm/<NAME>.node)")
    ap.add_argument("--model", help="model name on the endpoint")
    ap.add_argument("--api-key", help="API key (default ORGANIZER_API_KEY, else EMPTY)")
    ap.add_argument("--force", action="store_true", help="replace --out if it exists")
    args = ap.parse_args(argv)

    if not args.run and not args.skills_dir:
        ap.error("give at least one --run or --skills-dir")
    endpoint = None
    if not args.no_llm:
        try:
            endpoint = resolve_endpoint(args)
        except ValueError as e:
            ap.error(str(e))
        print(f"namer: {endpoint['model']} @ {endpoint['base_url']} ({endpoint['source']})")
    if args.out.exists():
        if not args.force:
            ap.error(f"{args.out} exists (use --force to replace it)")
        shutil.rmtree(args.out)
    exclude = {x.strip() for x in args.exclude.split(",") if x.strip()}

    with tempfile.TemporaryDirectory() as tmp:
        skills: list[Skill] = []
        sources = []
        for i, spec in enumerate(args.run):
            run_str, _, program = str(spec).partition("@")
            run = Path(run_str).resolve()
            program = program or best_program(run)
            sdir = extract_run_skills(run, program, Path(tmp) / f"run{i}")
            found = read_skills(sdir, f"{run.name}@{program}", exclude)
            skills += found
            sources.append({"run": str(run), "program": program, "skills": [s.name for s in found]})
        for sdir in args.skills_dir:
            found = read_skills(sdir.resolve(), str(sdir), exclude)
            skills += found
            sources.append({"skills_dir": str(sdir.resolve()), "skills": [s.name for s in found]})
        skills = dedupe(skills)
        if not skills:
            raise SystemExit("no skills found")
        print(f"collected {len(skills)} skills from {len(sources)} source(s)")

        from ..embed import Embedder
        embedder = Embedder()
        vecs = embedder.encode([s.description for s in skills])
        for s, v in zip(skills, vecs):
            s.vec = v

        namer = None if endpoint is None else Namer(endpoint["model"], endpoint["base_url"],
                                                     endpoint["api_key"])
        root = Group("root", "Skill library organized from: "
                     + ", ".join(Path(s.get("run") or s.get("skills_dir")).name for s in sources), skills)
        log: list[dict] = []
        build(root, max_children=args.max_children, namer=namer,
              used={s.name for s in skills}, log=log)
        write(root, args.out)

    (args.out / "organizer.json").write_text(json.dumps({
        "sources": sources,
        "max_children": args.max_children,
        "embed_model": embedder.model_name,
        "namer": None if endpoint is None else
                 {k: endpoint[k] for k in ("model", "base_url", "source")},
        "log": log,
    }, indent=2) + "\n")
    print(f"wrote {args.out}")
