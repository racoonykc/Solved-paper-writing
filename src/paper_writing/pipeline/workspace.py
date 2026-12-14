"""Fenced Overleaf-style LaTeX project workspace initializer and ZIP exporter."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import time
from typing import Any, Dict, Optional
import zipfile

from paper_writing.layout.venue import VenueTemplate


DEFAULT_SECTION_STUBS: Dict[str, str] = {
    "00_abstract": "\\begin{abstract}\nDraft abstract pending generation.\n\\end{abstract}\n",
    "01_intro": "\\section{Introduction}\\label{sec:intro}\nIntroduction pending generation.\n",
    "02_related_work": "\\section{Related Work}\\label{sec:related}\nRelated work pending generation.\n",
    "03_method": "\\section{Method}\\label{sec:method}\nMethodology pending generation.\n",
    "04_experiments": "\\section{Experiments}\\label{sec:exp}\nExperiments pending generation.\n",
    "05_conclusion": "\\section{Conclusion}\\label{sec:conclusion}\nConclusion pending generation.\n",
    "06_impact": "This work advances automated scientific communication and reproducible typesetting.\n",
}


def init_project_workspace(
    projects_root: Path,
    project_name: str,
    venue: VenueTemplate,
    *,
    title: str = "Untitled Research Manuscript",
    author: str = "Anonymous Authors",
    affiliation: str = "Anonymous Institution",
    email: str = "author@example.edu",
    draft_text: str = "",
) -> Path:
    """Create a clean, compile-ready LaTeX project initialized from `venue.yaml`."""
    safe_name = re.sub(r"[^a-zA-Z0-9_\-]", "_", project_name.strip()) or f"paper_{int(time.time())}"
    proj = projects_root / safe_name
    for sub in ["sections", "floats", "figures", "materials"]:
        (proj / sub).mkdir(parents=True, exist_ok=True)

    # Copy venue style files into project root
    for f in venue.latex_dir.glob("*"):
        if f.is_file() and f.name != "main_template.tex":
            shutil.copy2(f, proj / f.name)

    # Render main.tex from main_template.tex
    tpl_path = venue.latex_dir / "main_template.tex"
    main_tex = tpl_path.read_text(encoding="utf-8")
    running = title[:72]
    replacements = {
        "{{TITLE}}": title,
        "{{RUNNING_TITLE}}": running,
        "{{AUTHOR}}": author,
        "{{AFFILIATION}}": affiliation,
        "{{EMAIL}}": email,
    }
    for k, v in replacements.items():
        main_tex = main_tex.replace(k, v)
    (proj / "main.tex").write_text(main_tex, encoding="utf-8")

    # Initialize fenced section slots
    for sid, stub in DEFAULT_SECTION_STUBS.items():
        sec_path = proj / "sections" / f"{sid}.tex"
        if not sec_path.exists():
            fenced = (
                f"% <<< SECTION_SLOT: {sid} >>>\n"
                f"{stub}"
                f"% <<< END_SECTION_SLOT: {sid} >>>\n"
            )
            sec_path.write_text(fenced, encoding="utf-8")

    # Ensure empty valid references.bib
    bib_path = proj / "references.bib"
    if not bib_path.exists():
        bib_path.write_text("% Verified BibTeX references\n", encoding="utf-8")

    if draft_text.strip():
        (proj / "materials" / "draft.md").write_text(draft_text.strip() + "\n", encoding="utf-8")

    meta: Dict[str, Any] = {
        "project_name": safe_name,
        "venue_id": venue.id,
        "title": title,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (proj / "project.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return proj


def export_project_zip(project_dir: Path, out_zip: Optional[Path] = None) -> Path:
    """Package a clean Overleaf-ready `.zip` (excluding build caches, raw materials, and internal metadata)."""
    proj = Path(project_dir).resolve()
    target = out_zip or (proj.parent / f"{proj.name}.zip")
    skip_dirs = {"_live_build", "build_pages", "materials", ".git", "__pycache__"}
    skip_files = {"project.json", "outline.json", "figures_registry.json", "main.pdf"}
    skip_exts = {".aux", ".log", ".out", ".bbl", ".blg", ".fls", ".fdb_latexmk", ".synctex.gz"}

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(proj.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(proj)
            if any(part in skip_dirs for part in rel.parts):
                continue
            if rel.name in skip_files:
                continue
            if f.suffix.lower() in skip_exts:
                continue
            zf.write(f, arcname=str(rel))
    return target
