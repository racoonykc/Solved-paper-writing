"""Mandatory layout-change confirmation gate for column-count or page-limit changes."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from paper_writing.layout.venue import VenueTemplate


@dataclass
class LayoutChangeGate:
    requires_confirmation: bool
    column_changed: bool
    page_limit_changed: bool
    summary: str
    options: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "requires_confirmation": self.requires_confirmation,
            "column_changed": self.column_changed,
            "page_limit_changed": self.page_limit_changed,
            "summary": self.summary,
            "options": self.options,
        }


def evaluate_template_switch(current: VenueTemplate, target: VenueTemplate) -> LayoutChangeGate:
    """Detect breaking geometry shifts (columns or page limit) that require explicit user sign-off."""
    col_changed = current.columns != target.columns
    page_changed = current.body_page_limit != target.body_page_limit
    needs = col_changed or page_changed

    changes: List[str] = []
    if col_changed:
        changes.append(f"columns {current.columns}-col -> {target.columns}-col")
    if page_changed:
        changes.append(f"body page limit {current.body_page_limit}p -> {target.body_page_limit}p")

    summary = (
        f"Switching from {current.id} to {target.id} changes {', '.join(changes)}."
        if needs
        else f"Switching from {current.id} to {target.id} preserves geometry ({target.columns}-col, {target.body_page_limit}p)."
    )

    options = [
        {
            "id": "auto_reflow",
            "label": "Auto-reflow to target venue (Recommended)",
            "description": "Re-allocate section word budgets, float spans, and page plan to match the new template.",
            "recommended": True,
        },
        {
            "id": "shell_only",
            "label": "Swap LaTeX shell only, keep current content",
            "description": "Replace .sty/.bst and preamble while preserving current section text and figure placements.",
        },
        {
            "id": "custom",
            "label": "Specify custom adjustments",
            "description": "Tell the assistant exactly which sections or floats to adjust.",
        },
    ]
    return LayoutChangeGate(
        requires_confirmation=needs,
        column_changed=col_changed,
        page_limit_changed=page_changed,
        summary=summary,
        options=options,
    )
