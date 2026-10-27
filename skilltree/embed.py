"""Dense embeddings for node descriptions and model-written queries.

Follows SkillFlow (arXiv:2504.06188): a bge-base bi-encoder, skills represented by
their description alone (their ablation: description-only beats full SKILL.md text),
cosine similarity over L2-normalised vectors. Runs on CPU: ~50ms per query with
4 threads (measured on an ARC login node).
"""

from __future__ import annotations

import os

import numpy as np

DEFAULT_MODEL = "BAAI/bge-base-en-v1.5"

# bge v1.5 retrieval instruction, prepended to queries only (not to the passages).
_QUERY_INSTRUCTIONS = {
    "BAAI/bge-base-en-v1.5": "Represent this sentence for searching relevant passages: ",
    "BAAI/bge-small-en-v1.5": "Represent this sentence for searching relevant passages: ",
    "BAAI/bge-large-en-v1.5": "Represent this sentence for searching relevant passages: ",
}


class Embedder:
    def __init__(self, model_name: str | None = None, device: str | None = None):
        import torch
        from sentence_transformers import SentenceTransformer

        # Uncapped, torch starts one thread per core; on a busy 128-core node one query
        # took ~21s instead of ~50ms with 4 threads. Jobs get 8 CPUs, shared with opencode.
        torch.set_num_threads(int(os.environ.get("SKILLTREE_EMBED_THREADS", "4")))
        self.model_name = model_name or os.environ.get("SKILLTREE_EMBED_MODEL", DEFAULT_MODEL)
        self.device = device or os.environ.get("SKILLTREE_EMBED_DEVICE", "cpu")
        self.model = SentenceTransformer(self.model_name, device=self.device)
        self.query_instruction = _QUERY_INSTRUCTIONS.get(self.model_name, "")

    def encode(self, texts: list[str], *, query: bool = False) -> np.ndarray:
        if query and self.query_instruction:
            texts = [self.query_instruction + t for t in texts]
        vecs = self.model.encode(
            texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
        )
        return np.asarray(vecs, dtype=np.float32)
