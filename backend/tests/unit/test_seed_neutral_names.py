"""The demo seed must not name third-party models, vendors or families."""
import re
from pathlib import Path

SEED = Path(__file__).resolve().parents[2] / "app" / "seed.py"
THIRD_PARTY = re.compile(
    r"llama|gpt|claude|mistral|bert|openai|anthropic|gemini|falcon|whisper|\bada\b",
    re.IGNORECASE,
)


def test_demo_seed_uses_neutral_names():
    text = SEED.read_text(encoding="utf-8")
    assert not THIRD_PARTY.findall(text)
    assert "demo-llm-13b" in text
    assert "demo-embedding-small" in text
