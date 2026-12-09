import hashlib
import math
import re
from typing import List
import numpy as np

from app.config import settings

# Semantic synonym/concept clusters so the lightweight self-contained embedder
# captures real semantic relatedness out-of-the-box without requiring large GPU weights.
CONCEPT_CLUSTERS = {
    "search": ["query", "index", "retrieval", "ranking", "bm25", "relevance", "find", "lookup"],
    "semantic": ["meaning", "vector", "embedding", "similarity", "cosine", "nlp", "context", "intent"],
    "crawler": ["spider", "scrape", "fetch", "url", "html", "sitemap", "robots", "webpage", "parse"],
    "database": ["postgres", "postgresql", "sql", "storage", "schema", "acid", "persistence", "record"],
    "distributed": ["kubernetes", "docker", "cluster", "scale", "cloud", "gcp", "node", "replica", "ha"],
    "security": ["crypto", "sha256", "auth", "tls", "encryption", "audit", "zero-trust", "policy"],
    "performance": ["cpp", "simd", "avx2", "latency", "throughput", "memory", "fast", "benchmark"],
}

TOKEN_TO_CONCEPTS: dict[str, list[str]] = {}
for concept, terms in CONCEPT_CLUSTERS.items():
    TOKEN_TO_CONCEPTS.setdefault(concept, []).append(concept)
    for term in terms:
        TOKEN_TO_CONCEPTS.setdefault(term, []).append(concept)


class SemanticEmbedder:
    def __init__(self, dim: int = settings.embedding_dim):
        self.dim = dim
        self.model_id = f"hybrid-concept-hash-v1:{dim}"

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r"[a-z0-9]{2,}", text.lower())

    def _hash_feature(self, feature: str, weight: float, out: np.ndarray) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=16).digest()
        bucket = int.from_bytes(digest[:4], "little") % self.dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        out[bucket] += sign * weight

    def encode(self, text: str) -> List[float]:
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = self._tokenize(text)
        if not tokens:
            return vec.tolist()

        for i, tok in enumerate(tokens):
            self._hash_feature(f"tok:{tok}", 1.0, vec)
            # Subword character trigrams for morphological tolerance
            if len(tok) >= 4:
                for j in range(len(tok) - 2):
                    self._hash_feature(f"tri:{tok[j:j+3]}", 0.35, vec)
            # Concept expansion for semantic intent matching
            for concept in TOKEN_TO_CONCEPTS.get(tok, []):
                self._hash_feature(f"concept:{concept}", 1.4, vec)
            # Bigram phrase context
            if i + 1 < len(tokens):
                self._hash_feature(f"bi:{tok}_{tokens[i+1]}", 0.65, vec)

        norm = float(np.linalg.norm(vec))
        if norm > 1e-12 and not math.isnan(norm):
            vec = vec / norm
        return vec.tolist()
