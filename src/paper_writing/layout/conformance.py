"""Deterministic venue conformance & prose-rule checker."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, List

from paper_writing.layout.venue import VenueTemplate

_ENGINEERING_FILE_RE = re.compile(r"\b[A-Za-z0-9_\-]+\.(?:py|sh|json|yaml|yml|ipynb)\b")


@dataclass
class ConformanceReport:
    passed: bool
    issues: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"passed": self.passed, "issues": self.issues, "metrics": self.metrics}


def _strip_latex_commands(tex: str) -> str:
    txt = re.sub(r"(?<!\\)%.*", "", tex)
    txt = re.sub(r"\\(?:cite[pt]?|ref|label|eqref|cref|Cref|input|begin|end)\{[^}]*\}", " ", txt)
    txt = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", txt)
    txt = re.sub(r"[{}]", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def check_project_conformance(project_dir: Path, venue: VenueTemplate, compile_info: Dict[str, Any] | None = None) -> ConformanceReport:
    """Validate prose rules, abstract constraints, citations, and compile diagnostics."""
    rules = venue.writing_rules
    issues: List[str] = []
    metrics: Dict[str, Any] = {}

    sec_dir = project_dir / "sections"
    abs_path = sec_dir / "00_abstract.tex"
    if abs_path.exists():
        abs_raw = abs_path.read_text(encoding="utf-8", errors="ignore")
        abs_plain = _strip_latex_commands(abs_raw)
        metrics["abstract_words"] = len(abs_plain.split())
        if rules.get("forbid_abstract_semicolon") and ";" in abs_plain:
            issues.append("Abstract contains a semicolon (`;`), which violates the venue rule.")
        if rules.get("require_bold_method_acronym_in_abstract") and "\\textbf{" not in abs_raw:
            issues.append("Abstract does not highlight the method name in bold (`\\textbf{...}`).")

    # Check engineering filename leakage and empty sections across all sections
    if sec_dir.exists():
        empty_secs: List[str] = []
        for tex_file in sorted(sec_dir.glob("*.tex")):
            raw = tex_file.read_text(encoding="utf-8", errors="ignore")
            raw_no_comments = re.sub(r"%.*", "", raw)
            plain_words = len(_strip_latex_commands(raw_no_comments).split())
            if plain_words < 10 and tex_file.stem not in ("06_impact",):
                empty_secs.append(f"{tex_file.name} ({plain_words}w)")
            if rules.get("forbid_engineering_filenames"):
                hits = _ENGINEERING_FILE_RE.findall(raw_no_comments)
                if hits:
                    issues.append(f"{tex_file.name} mentions engineering filenames: {sorted(set(hits))}")
        if empty_secs:
            issues.append(f"Empty or near-empty sections detected: {empty_secs}")

    # Check Introduction 3-bullet contribution rule
    intro_path = sec_dir / "01_intro.tex"
    if intro_path.exists():
        intro_raw = intro_path.read_text(encoding="utf-8", errors="ignore")
        items = re.findall(r"\\item\b", intro_raw)
        metrics["intro_contribution_bullets"] = len(items)
        req_bullets = int(rules.get("contribution_bullet_count", 3))
        if len(items) < req_bullets:
            issues.append(f"Introduction has {len(items)} contribution bullets (expected >= {req_bullets}).")

    # Verify no generated float files in floats/*.tex are orphaned
    floats_dir = project_dir / "floats"
    if floats_dir.exists() and sec_dir.exists():
        all_sec_tex = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in sec_dir.glob("*.tex"))
        orphans = [
            f.name
            for f in sorted(floats_dir.glob("*.tex"))
            if f"floats/{f.stem}" not in all_sec_tex and f"floats/{f.name}" not in all_sec_tex
        ]
        if orphans:
            issues.append(f"Orphaned float files not included in any section: {orphans}")

    # Check compile results if provided
    if compile_info:
        if not compile_info.get("ok"):
            issues.append("LaTeX compilation failed.")
        undef_c = compile_info.get("undefined_citations") or []
        if undef_c:
            issues.append(f"Undefined citations: {undef_c[:10]}")
        undef_r = compile_info.get("undefined_refs") or []
        if undef_r:
            issues.append(f"Undefined cross-references: {undef_r[:10]}")
        overfull = [x for x in (compile_info.get("overfull_hboxes_pt") or []) if x > 5.0]
        if overfull:
            issues.append(f"{len(overfull)} overfull hbox warnings > 5pt (max {max(overfull):.1f}pt).")
        metrics["compiled_pages"] = compile_info.get("pages", 0)
        metrics["overfull_count"] = len(overfull)

    return ConformanceReport(passed=(len(issues) == 0), issues=issues, metrics=metrics)
