"""Preview Mode provenance tracker (`REAL` vs `PREVIEW TARGET`) and `PROVENANCE.md` generator."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class AssetProvenance:
    asset_id: str
    filename: str
    kind: str           # figure | table
    status: str         # REAL | PREVIEW_TARGET
    note: str


def write_provenance_report(project_dir: Path, assets: List[AssetProvenance]) -> Path:
    """Emit a transparent `PROVENANCE.md` documenting verified vs. preview-target artifacts."""
    lines = [
        "# Manuscript Asset Provenance Report",
        "",
        "Every figure and table is explicitly tagged as either **REAL** (derived strictly from provided",
        "experimental measurements) or **PREVIEW_TARGET** (illustrative target curve generated in Preview Mode",
        "to validate end-to-end visual pacing before final experiments complete).",
        "",
        "| ID | File | Kind | Status | Notes |",
        "|---|---|---|---|---|",
    ]
    for a in assets:
        badge = "REAL" if a.status == "REAL" else "PREVIEW_TARGET"
        lines.append(f"| {a.asset_id} | `{a.filename}` | {a.kind} | **{badge}** | {a.note} |")
    lines.append("")
    out = project_dir / "PROVENANCE.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
