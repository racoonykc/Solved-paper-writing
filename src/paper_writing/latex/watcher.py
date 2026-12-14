"""Change-triggered isolated live LaTeX builder (never collides with active section writes)."""
from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import threading
import time
from typing import Any, Dict

from paper_writing.latex.compiler import CompileResult, compile_latex


def compute_source_fingerprint(project_dir: Path) -> str:
    """Hash mtimes and sizes of editable TeX/Bib/figure inputs for change detection."""
    h = hashlib.sha256()
    patterns = ["*.tex", "*.bib", "sections/*.tex", "floats/*.tex", "figures/*.pdf", "figures/*.png"]
    for pat in patterns:
        for f in sorted(project_dir.glob(pat)):
            if f.is_file():
                st = f.stat()
                h.update(f"{f.relative_to(project_dir)}:{st.st_mtime_ns}:{st.st_size}\n".encode("utf-8"))
    return h.hexdigest()[:16]


class LivePreviewManager:
    """Maintains per-project isolated live-build snapshots updated whenever TeX sources change."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: Dict[str, Dict[str, Any]] = {}

    def refresh_if_changed(self, project_dir: Path, *, force: bool = False) -> Dict[str, Any]:
        key = str(project_dir.resolve())
        fp = compute_source_fingerprint(project_dir)
        with self._lock:
            prev = self._state.get(key)
            if not force and prev and prev.get("fingerprint") == fp and prev.get("ok"):
                return prev

        iso_dir = project_dir / "_live_build"
        if iso_dir.exists():
            shutil.rmtree(iso_dir, ignore_errors=True)
        iso_dir.mkdir(parents=True, exist_ok=True)

        # Copy editable inputs into isolated build folder
        for item in project_dir.iterdir():
            if item.name in ("_live_build", "build_pages"):
                continue
            dst = iso_dir / item.name
            if item.is_dir() and item.name in ("sections", "floats", "figures"):
                shutil.copytree(item, dst, dirs_exist_ok=True)
            elif item.is_file() and item.suffix in (".tex", ".bib", ".sty", ".bst", ".cls"):
                shutil.copy2(item, dst)

        res: CompileResult = compile_latex(iso_dir)
        snapshot = {
            **res.to_dict(),
            "fingerprint": fp,
            "updated_at": time.strftime("%H:%M:%S"),
        }
        with self._lock:
            self._state[key] = snapshot
        return snapshot
