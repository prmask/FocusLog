import json
from pathlib import Path

_ROOT = Path(__file__).parent.parent


def load() -> dict:
    with open(_ROOT / "config.json") as f:
        return json.load(f)
