"""Unit tests for app.core.embeddings (cosine_similarity; get_embedding is mocked)."""
import pytest
from app.core.embeddings import cosine_similarity, get_embedding


def test_cosine_similarity_identical():
    v = [1.0, 0.0, 0.0]
    assert cosine_similarity(v, v) == pytest.approx(1.0)


def test_cosine_similarity_orthogonal():
    a = [1.0, 0.0, 0.0]
    b = [0.0, 1.0, 0.0]
    assert cosine_similarity(a, b) == pytest.approx(0.0)


def test_cosine_similarity_opposite():
    a = [1.0, 0.0, 0.0]
    b = [-1.0, 0.0, 0.0]
    assert cosine_similarity(a, b) == pytest.approx(-1.0)


def test_cosine_similarity_different_length():
    assert cosine_similarity([1, 2], [1, 2, 3]) == 0.0


def test_cosine_similarity_zero_vectors():
    assert cosine_similarity([0, 0], [0, 0]) == 0.0


def test_get_embedding_no_key_returns_none(monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "openai_api_key", None)
    # Re-fetch settings might be cached; patch the module used by embeddings
    import app.core.embeddings as emb
    monkeypatch.setattr(emb, "settings", config.settings)
    assert get_embedding("hello") is None


def test_get_embedding_empty_key_returns_none(monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "openai_api_key", "   ")
    import app.core.embeddings as emb
    monkeypatch.setattr(emb, "settings", config.settings)
    assert get_embedding("hello") is None
