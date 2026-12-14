"""Citation budget planner aligned to venue section ratios."""
from __future__ import annotations

from typing import Dict

from paper_writing.layout.venue import VenueTemplate


def plan_citation_budget(venue: VenueTemplate, total_override: int | None = None) -> Dict[str, int]:
    cfg = venue.citation_budget
    total = int(total_override or cfg.get("total_target", 60))
    ratios = cfg.get("section_ratios") or {
        "01_intro": 0.24,
        "02_related_work": 0.46,
        "03_method": 0.12,
        "04_experiments": 0.15,
        "05_conclusion": 0.03,
    }
    return {sec: max(1, round(total * float(r))) for sec, r in ratios.items()}
