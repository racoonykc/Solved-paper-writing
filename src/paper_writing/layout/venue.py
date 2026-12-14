"""Venue template loader (`venue.yaml`) and community template importer (PDF / LaTeX archive)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from typing import Any, Dict, List, Optional
import zipfile

import yaml


@dataclass
class VenueTemplate:
    id: str
    name: str
    description: str
    root_dir: Path
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def document(self) -> Dict[str, Any]:
        return self.raw.get("document") or {}

    @property
    def columns(self) -> int:
        return int(self.document.get("columns", 2))

    @property
    def body_page_limit(self) -> int:
        return int(self.document.get("body_page_limit", 8))

    @property
    def visual_theme(self) -> Dict[str, Any]:
        return self.raw.get("visual_theme") or {}

    @property
    def writing_rules(self) -> Dict[str, Any]:
        return self.raw.get("writing_rules") or {}

    @property
    def citation_budget(self) -> Dict[str, Any]:
        return self.raw.get("citation_budget") or {}

    @property
    def sections(self) -> List[Dict[str, Any]]:
        return list(self.raw.get("sections") or [])

    @property
    def latex_dir(self) -> Path:
        return self.root_dir / "latex"

    def summary_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "columns": self.columns,
            "body_page_limit": self.body_page_limit,
            "citation_target": self.citation_budget.get("total_target", 60),
            "default": bool(self.raw.get("default", False)),
        }


def list_venues(templates_dir: Path) -> List[VenueTemplate]:
    """Discover all valid `templates/<id>/venue.yaml` bundles."""
    venues: List[VenueTemplate] = []
    if not templates_dir.exists():
        return venues
    for child in sorted(templates_dir.iterdir()):
        yml = child / "venue.yaml"
        if child.is_dir() and yml.exists():
            data = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
            venues.append(
                VenueTemplate(
                    id=str(data.get("id") or child.name),
                    name=str(data.get("name") or child.name),
                    description=str(data.get("description") or "").strip(),
                    root_dir=child,
                    raw=data,
                )
            )
    venues.sort(key=lambda v: (not bool(v.raw.get("default", False)), v.id))
    return venues


def load_venue(templates_dir: Path, venue_id: str = "icml2026") -> VenueTemplate:
    for v in list_venues(templates_dir):
        if v.id == venue_id:
            return v
    available = [v.id for v in list_venues(templates_dir)]
    raise FileNotFoundError(f"Venue template {venue_id!r} not found. Available: {available}")


def _detect_pdf_pages_and_columns(pdf_path: Path) -> tuple[int, int]:
    """Inspect a PDF using `pdfinfo` / `pdftotext` to estimate page count and column count."""
    pages = 8
    columns = 2
    if shutil.which("pdfinfo"):
        r = subprocess.run(["pdfinfo", str(pdf_path)], capture_output=True, text=True, check=False)
        m = re.search(r"Pages:\s+(\d+)", r.stdout or "")
        if m:
            pages = max(1, int(m.group(1)))
    if shutil.which("pdftotext"):
        r = subprocess.run(
            ["pdftotext", "-f", "1", "-l", "2", "-bbox", str(pdf_path), "-"],
            capture_output=True, text=True, check=False,
        )
        xs = [float(x) for x in re.findall(r'xMin="([0-9.]+)"', r.stdout or "")]
        if xs:
            mid = (min(xs) + max(xs)) / 2.0
            right_starts = sum(1 for x in xs if x > mid + 10.0)
            columns = 2 if (right_starts / max(1, len(xs))) > 0.22 else 1
    return pages, columns


def import_venue_template(
    source_path: Path,
    templates_dir: Path,
    venue_id: str,
    display_name: Optional[str] = None,
) -> VenueTemplate:
    """Import a new community venue template from an exemplar PDF or LaTeX archive (.zip/.tar.gz)."""
    safe_id = re.sub(r"[^a-zA-Z0-9_\-]", "_", venue_id.strip()).lower()
    if not safe_id:
        raise ValueError("venue_id must contain alphanumeric characters.")

    src = Path(source_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Template source not found: {src}")

    dst_dir = templates_dir / safe_id
    latex_dir = dst_dir / "latex"
    latex_dir.mkdir(parents=True, exist_ok=True)

    # Start from the flagship ICML 2026 baseline spec and override detected geometry & LaTeX shell.
    base = load_venue(templates_dir, "icml2026")
    spec = yaml.safe_load(yaml.safe_dump(base.raw))
    spec["id"] = safe_id
    spec["name"] = display_name or f"Custom Venue ({safe_id})"
    spec["default"] = False

    suffixes = "".join(src.suffixes).lower()
    detected_pages = base.body_page_limit
    detected_cols = base.columns
    copied_styles: List[str] = []

    if suffixes.endswith(".pdf"):
        detected_pages, detected_cols = _detect_pdf_pages_and_columns(src)
        # Copy baseline style files as compile fallback when importing from PDF-only exemplar.
        for f in base.latex_dir.glob("*"):
            if f.is_file():
                shutil.copy2(f, latex_dir / f.name)
                if f.suffix in (".sty", ".bst", ".cls"):
                    copied_styles.append(f.name)
    elif suffixes.endswith((".zip", ".tar.gz", ".tgz", ".tar")):
        tmp_extract = dst_dir / "_extract_tmp"
        if tmp_extract.exists():
            shutil.rmtree(tmp_extract)
        tmp_extract.mkdir(parents=True, exist_ok=True)
        try:
            if suffixes.endswith(".zip"):
                with zipfile.ZipFile(src, "r") as zf:
                    zf.extractall(tmp_extract)
            else:
                with tarfile.open(src, "r:*") as tf:
                    tf.extractall(tmp_extract)

            tex_blob = ""
            for f in sorted(tmp_extract.rglob("*")):
                if not f.is_file():
                    continue
                if f.suffix in (".sty", ".bst", ".cls"):
                    shutil.copy2(f, latex_dir / f.name)
                    copied_styles.append(f.name)
                elif f.suffix == ".tex":
                    txt = f.read_text(encoding="utf-8", errors="ignore")
                    if "\\documentclass" in txt:
                        tex_blob = txt
            if tex_blob:
                detected_cols = 2 if ("twocolumn" in tex_blob or "icml" in tex_blob.lower()) else 1
                (latex_dir / "main_template.tex").write_text(tex_blob, encoding="utf-8")
            if not (latex_dir / "main_template.tex").exists():
                shutil.copy2(base.latex_dir / "main_template.tex", latex_dir / "main_template.tex")
        finally:
            shutil.rmtree(tmp_extract, ignore_errors=True)
    else:
        raise ValueError(f"Unsupported template source format: {src.name} (expected .pdf, .zip, or .tar.gz)")

    spec["description"] = f"Imported community venue template from {src.name} ({detected_pages}p, {detected_cols}-col)."
    spec["document"]["columns"] = detected_cols
    spec["document"]["body_page_limit"] = min(max(detected_pages, 4), 16)
    spec["document"]["body_pages_target"] = float(spec["document"]["body_page_limit"])
    if copied_styles:
        spec["document"]["style_files"] = sorted(set(copied_styles))

    (dst_dir / "venue.yaml").write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return load_venue(templates_dir, safe_id)
