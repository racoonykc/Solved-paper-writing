"""Universal source ingester: GitHub repo URL, ZIP/tarball archive, PDF, LaTeX, or raw notes."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from typing import Any, Dict, List
import zipfile


def ingest_into_materials(source: str, materials_dir: Path) -> Dict[str, Any]:
    """Normalize any research source into `materials_dir` and produce a concise `source_summary.md`."""
    materials_dir.mkdir(parents=True, exist_ok=True)
    src = source.strip()

    extracted_files: List[str] = []
    if re.match(r"^https?://", src) and ("github.com" in src or src.endswith(".git")):
        repo_dst = materials_dir / "repo"
        if repo_dst.exists():
            shutil.rmtree(repo_dst)
        r = subprocess.run(
            ["git", "clone", "--depth", "1", src, str(repo_dst)],
            capture_output=True, text=True, timeout=90, check=False,
        )
        if r.returncode != 0:
            raise RuntimeError(f"git clone failed: {r.stderr[:240]}")
        extracted_files = _collect_readable_files(repo_dst)
    else:
        p = Path(src).expanduser()
        if p.exists() and p.is_file():
            low = p.name.lower()
            if low.endswith(".zip"):
                with zipfile.ZipFile(p, "r") as zf:
                    zf.extractall(materials_dir / "archive")
                extracted_files = _collect_readable_files(materials_dir / "archive")
            elif low.endswith((".tar.gz", ".tgz", ".tar")):
                with tarfile.open(p, "r:*") as tf:
                    tf.extractall(materials_dir / "archive")
                extracted_files = _collect_readable_files(materials_dir / "archive")
            elif low.endswith(".pdf"):
                dst = materials_dir / p.name
                if p.resolve() != dst.resolve():
                    shutil.copy2(p, dst)
                if shutil.which("pdftotext"):
                    r = subprocess.run(["pdftotext", str(dst), "-"], capture_output=True, text=True, check=False)
                    (materials_dir / "extracted_pdf.txt").write_text(r.stdout or "", encoding="utf-8")
                extracted_files = [str(dst)]
            else:
                dst = materials_dir / p.name
                if p.resolve() != dst.resolve():
                    shutil.copy2(p, dst)
                extracted_files = [str(dst)]
        elif p.exists() and p.is_dir():
            dst = materials_dir / p.name
            shutil.copytree(p, dst, dirs_exist_ok=True)
            extracted_files = _collect_readable_files(dst)
        else:
            # Treat directly as raw prose / research notes
            notes = materials_dir / "notes.md"
            notes.write_text(src, encoding="utf-8")
            extracted_files = [str(notes)]

    summary_text = _build_source_summary(materials_dir, extracted_files)
    summary_path = materials_dir / "source_summary.md"
    summary_path.write_text(summary_text, encoding="utf-8")
    return {
        "materials_dir": str(materials_dir),
        "summary_path": str(summary_path),
        "file_count": len(extracted_files),
    }


def _collect_readable_files(root: Path) -> List[str]:
    exts = {".md", ".tex", ".txt", ".bib", ".csv", ".json", ".yaml", ".yml", ".py", ".png", ".pdf"}
    out: List[str] = []
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.suffix.lower() in exts and ".git" not in f.parts:
            out.append(str(f))
    return out


def _build_source_summary(materials_dir: Path, files: List[str], max_chars: int = 16000) -> str:
    chunks = ["# Normalized Source Material Bundle", ""]
    total = 0
    priority_exts = {".md", ".tex", ".txt", ".csv"}
    ordered = sorted(files, key=lambda x: (Path(x).suffix.lower() not in priority_exts, x))
    for fp in ordered:
        p = Path(fp)
        if p.suffix.lower() not in {".md", ".tex", ".txt", ".csv", ".yaml", ".yml"}:
            continue
        body = p.read_text(encoding="utf-8", errors="ignore").strip()
        if not body:
            continue
        snippet = body[:3500]
        block = f"## File: {p.name}\n\n{snippet}\n\n"
        if total + len(block) > max_chars:
            break
        chunks.append(block)
        total += len(block)
    return "\n".join(chunks)
