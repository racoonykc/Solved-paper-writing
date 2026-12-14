"""Sandboxed LaTeX compiler (`pdflatex -no-shell-escape` + `bibtex` + `pdftoppm`)."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Dict, List


@dataclass
class CompileResult:
    ok: bool
    pdf_path: Path | None
    pages: int = 0
    page_pngs: List[Path] = field(default_factory=list)
    undefined_citations: List[str] = field(default_factory=list)
    undefined_refs: List[str] = field(default_factory=list)
    overfull_hboxes_pt: List[float] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "pdf_path": str(self.pdf_path) if self.pdf_path else None,
            "pages": self.pages,
            "page_pngs": [str(p) for p in self.page_pngs],
            "undefined_citations": self.undefined_citations,
            "undefined_refs": self.undefined_refs,
            "overfull_hboxes_pt": self.overfull_hboxes_pt,
            "errors": self.errors[:10],
        }


def compile_latex(project_dir: Path, *, main_tex: str = "main.tex", render_dpi: int = 150, timeout_s: int = 90) -> CompileResult:
    """Compile a LaTeX project safely with `-no-shell-escape` and render PNG page previews."""
    proj = Path(project_dir).resolve()
    tex_file = proj / main_tex
    if not tex_file.exists():
        return CompileResult(ok=False, pdf_path=None, errors=[f"Missing {main_tex} in {proj}"])
    if not shutil.which("pdflatex"):
        return CompileResult(ok=False, pdf_path=None, errors=["`pdflatex` not found on PATH. Install TeX Live or use Docker."])

    env = dict(os.environ)
    env["openin_any"] = "p"     # Prevent reading files outside project directory
    env["openout_any"] = "p"

    stem = tex_file.stem
    pdflatex_cmd = ["pdflatex", "-no-shell-escape", "-interaction=nonstopmode", main_tex]
    bibtex_cmd = ["bibtex", stem]

    errors: List[str] = []
    try:
        subprocess.run(pdflatex_cmd, cwd=proj, env=env, capture_output=True, text=True, timeout=timeout_s, check=False)
        if (proj / "references.bib").exists() and shutil.which("bibtex"):
            subprocess.run(bibtex_cmd, cwd=proj, env=env, capture_output=True, text=True, timeout=timeout_s, check=False)
        subprocess.run(pdflatex_cmd, cwd=proj, env=env, capture_output=True, text=True, timeout=timeout_s, check=False)
        r_last = subprocess.run(pdflatex_cmd, cwd=proj, env=env, capture_output=True, text=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired:
        return CompileResult(ok=False, pdf_path=None, errors=[f"pdflatex timed out after {timeout_s}s."])

    pdf_path = proj / f"{stem}.pdf"
    log_path = proj / f"{stem}.log"
    log_text = log_path.read_text(encoding="utf-8", errors="ignore") if log_path.exists() else (r_last.stdout or "")

    undef_cites = sorted(set(re.findall(r"Citation `([^']+)' on page \d+ undefined", log_text)))
    undef_refs = sorted(set(re.findall(r"Reference `([^']+)' on page \d+ undefined", log_text)))
    overfulls = [float(x) for x in re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\)", log_text)]
    latex_errs = [line.strip() for line in log_text.splitlines() if line.startswith("! ")]
    errors.extend(latex_errs[:10])

    m_pages = re.search(rf"Output written on {re.escape(stem)}\.pdf \((\d+) pages?", log_text)
    pages = int(m_pages.group(1)) if m_pages else 0

    page_pngs: List[Path] = []
    if pdf_path.exists() and shutil.which("pdftoppm"):
        pages_dir = proj / "build_pages"
        pages_dir.mkdir(parents=True, exist_ok=True)
        for old in pages_dir.glob("*.png"):
            old.unlink()
        subprocess.run(
            ["pdftoppm", "-png", "-r", str(render_dpi), str(pdf_path), str(pages_dir / "p")],
            capture_output=True, text=True, timeout=timeout_s, check=False,
        )
        page_pngs = sorted(
            pages_dir.glob("p-*.png"),
            key=lambda p: int(p.stem.split("-")[-1]) if p.stem.split("-")[-1].isdigit() else 0,
        )
        if pages == 0:
            pages = len(page_pngs)

    return CompileResult(
        ok=pdf_path.exists() and (len(latex_errs) == 0),
        pdf_path=pdf_path if pdf_path.exists() else None,
        pages=pages,
        page_pngs=page_pngs,
        undefined_citations=undef_cites,
        undefined_refs=undef_refs,
        overfull_hboxes_pt=overfulls,
        errors=errors,
    )
