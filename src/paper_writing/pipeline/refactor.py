"""Lossless manuscript refactoring helper preserving user figure dispositions."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from paper_writing.layout.venue import VenueTemplate
from paper_writing.llm.client import LLMClient, parse_json_object
from paper_writing.prompts.loader import load_prompt


def refactor_existing_manuscript(
    project_dir: Path,
    venue: VenueTemplate,
    client: LLMClient,
    *,
    figure_dispositions: List[Dict[str, Any]],
    tier: str = "balanced",
) -> Dict[str, Any]:
    """Rewrite existing section files into `venue` while honoring per-figure keep/beautify/redraw choices."""
    sec_dir = project_dir / "sections"
    current_sections = {
        p.stem: p.read_text(encoding="utf-8", errors="ignore")
        for p in sorted(sec_dir.glob("*.tex"))
    }
    prompt = load_prompt(
        "refactor_lossless",
        VENUE_SPEC=json.dumps(venue.summary_dict(), ensure_ascii=False, indent=2),
        FIGURE_DISPOSITIONS=json.dumps(figure_dispositions, ensure_ascii=False, indent=2),
    )
    resp = client.complete(
        system="You are an expert academic manuscript editor. Return JSON mapping section IDs to LaTeX.",
        messages=[{"role": "user", "content": prompt + "\n\nCurrent Sections:\n" + json.dumps(current_sections, ensure_ascii=False)[:14000]}],
        tier=tier,
        max_tokens=4096,
    )
    rewritten = parse_json_object(resp.text) or {}
    updated: List[str] = []
    for sid, tex in rewritten.items():
        if isinstance(tex, str) and tex.strip():
            out = sec_dir / f"{sid}.tex"
            out.write_text(f"% <<< SECTION_SLOT: {sid} >>>\n{tex.strip()}\n% <<< END_SECTION_SLOT: {sid} >>>\n", encoding="utf-8")
            updated.append(sid)
    return {"updated_sections": updated, "figure_dispositions": figure_dispositions}
