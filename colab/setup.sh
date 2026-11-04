#!/bin/bash
# One-time setup of a SkillTree checkout on Google Colab (or any machine without Slurm).
#
#   bash colab/setup.sh
#
# Installs uv and the opencode CLI, checks out the EvoSkill submodule, builds both
# Python environments, and links the benchmark data into external/EvoSkill. Safe to
# re-run; a fresh Colab VM needs it again after every restart (only /content and Drive
# persist, and installs under /root do not).
#
# Env:
#   DATA_DIR          folder holding the EvoSkill data (default /content/drive/MyDrive/skilltree-data):
#                       $DATA_DIR/.dataset/          benchmark CSVs (seal-0.csv, seal-hard-aligned.csv, ...)
#                       $DATA_DIR/data_directories/  OfficeQA corpus (only for officeqa benches)
#   OPENCODE_VERSION  opencode CLI version (default 1.19.5, the version on Frances; 1.3.3 also works)

set -euo pipefail
SKILLTREE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EVOSKILL_DIR="$SKILLTREE_DIR/external/EvoSkill"
DATA_DIR="${DATA_DIR:-/content/drive/MyDrive/skilltree-data}"
OPENCODE_VERSION="${OPENCODE_VERSION:-1.19.5}"
export PATH="$HOME/.local/bin:$HOME/.opencode/bin:$PATH"

step() { echo; echo "== $*"; }

step "EvoSkill submodule"
git -C "$SKILLTREE_DIR" submodule update --init --recursive
git -C "$EVOSKILL_DIR" log --oneline -1

step "uv"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
uv --version

step "opencode $OPENCODE_VERSION"
if ! opencode --version 2>/dev/null | grep -qx "$OPENCODE_VERSION"; then
    if command -v npm >/dev/null; then
        npm install -g "opencode-ai@$OPENCODE_VERSION"
    else
        curl -fsSL https://opencode.ai/install | bash -s -- --version "$OPENCODE_VERSION"
    fi
fi
opencode --version

step "Python environments"
(cd "$SKILLTREE_DIR" && uv sync)
(cd "$EVOSKILL_DIR" && uv sync)

step "Benchmark data from $DATA_DIR"
for d in .dataset data_directories; do
    if [ -e "$EVOSKILL_DIR/$d" ] && [ ! -L "$EVOSKILL_DIR/$d" ]; then
        echo "  $d exists as a real directory, leaving it"
    elif [ -d "$DATA_DIR/$d" ]; then
        ln -sfn "$DATA_DIR/$d" "$EVOSKILL_DIR/$d"
        echo "  linked $d -> $DATA_DIR/$d"
    else
        echo "  WARNING: $DATA_DIR/$d not found (needed for: $([ "$d" = .dataset ] && echo every bench || echo officeqa only))"
    fi
done
ls "$EVOSKILL_DIR/.dataset/" 2>/dev/null | sed 's/^/    /' || true

step "API keys"
if [ -f "$SKILLTREE_DIR/.env" ]; then
    # report which keys are set without printing any value
    grep -oE '^[A-Z_][A-Z0-9_]*=' "$SKILLTREE_DIR/.env" | tr -d '=' | sed 's/^/  set: /'
else
    echo "  no $SKILLTREE_DIR/.env yet. Create it with the keys you will use, e.g.:"
    echo "    OPENROUTER_API_KEY=...    # optional, paid: models via openrouter/<model>"
    echo "    TOGETHER_AI_API_KEY=...   # models via togetherai/<model>"
    echo "    SERPER_API_KEY=...        # web search for SEARCH=serper (else DuckDuckGo)"
fi

step "SkillTree self-test"
(cd "$SKILLTREE_DIR" && .venv/bin/python -m pytest -q tests)

echo
echo "Setup done. Next: colab/serve_vllm.sh (local model) and/or colab/run_eval.sh (see colab/README.md)."
