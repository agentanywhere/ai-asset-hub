"""Optional embedding provider for semantic search (C2). Uses OpenAI when OPENAI_API_KEY is set."""
import logging
from typing import List

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)
EMBEDDING_DIM = 1536  # text-embedding-3-small


def get_embedding(text: str) -> List[float] | None:
    """Return embedding vector for text, or None if provider not configured."""
    if not text or not (settings.openai_api_key or "").strip():
        return None
    try:
        with httpx.Client(timeout=30.0) as client:
            r = client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
                json={"model": "text-embedding-3-small", "input": text[:8000]},
            )
            r.raise_for_status()
            data = r.json()
            return data["data"][0]["embedding"]
    except Exception as e:
        log.warning("Embedding failed: %s", e)
        return None


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
