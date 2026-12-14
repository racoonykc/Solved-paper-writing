"""Loads structured Markdown prompts bundled with `paper_writing`."""
from __future__ import annotations

from pathlib import Path
from typing import Any

PROMPTS_DIR = Path(__file__).resolve().parent


def load_prompt(name: str, **variables: Any) -> str:
    """Read `<name>.md` and interpolate `{{VAR}}` placeholders cleanly."""
    path = PROMPTS_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    text = path.read_text(encoding="utf-8")
    for k, v in variables.items():
        text = text.replace(f"{{{{{k}}}}}", str(v))
    return text
