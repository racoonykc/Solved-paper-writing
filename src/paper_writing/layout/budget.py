"""Page, word, and citation budget allocator derived from `venue.yaml`."""
from __future__ import annotations

from typing import Any, Dict

from paper_writing.layout.venue import VenueTemplate


def compute_section_budgets(venue: VenueTemplate) -> Dict[str, Dict[str, Any]]:
    """Compute exact per-section word ranges and citation targets for a venue."""
    cit_cfg = venue.citation_budget
    total_cites = int(cit_cfg.get("total_target", 60))
    ratios = cit_cfg.get("section_ratios") or {}

    plan: Dict[str, Dict[str, Any]] = {}
    for sec in venue.sections:
        sid = sec["id"]
        wb = sec.get("word_budget") or [200, 400]
        c_ratio = float(ratios.get(sid, 0.0))
        plan[sid] = {
            "id": sid,
            "title": sec.get("title", sid),
            "word_min": int(wb[0]),
            "word_max": int(wb[1]),
            "citation_target": max(0, round(total_cites * c_ratio)),
            "goal": sec.get("goal", ""),
        }
    return plan
