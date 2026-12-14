"""Optional visual asset-pack downloader (GitHub Releases & Hugging Face Hub).

Keeps the GitHub repository lightweight (<500 KB) while letting users pull optional
heavy visual packs (icons, layouts, plotting recipes) in one command.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tarfile
from typing import Any, Dict, Optional
import urllib.parse
import urllib.request
import zipfile

DEFAULT_RELEASE_ASSET_URL = (
    "https://github.com/racoonykc/I-have-sloved-paper-writing/releases/download/v0.1.0/assets_pack.tar.gz"
)


def download_asset_pack(
    target_dir: Path,
    *,
    repo_id: Optional[str] = None,
    url: Optional[str] = None,
    filename: str = "assets_pack.tar.gz",
    revision: str = "main",
    hf_token: Optional[str] = None,
    timeout_s: int = 180,
) -> Dict[str, Any]:
    """Download and extract an optional visual asset archive from GitHub Releases or Hugging Face Hub."""
    target_dir.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "paper-writing/0.1"}

    if url:
        resolved_url = url.strip()
        source_label = resolved_url
    elif repo_id:
        repo = repo_id.strip().strip("/")
        if "/" not in repo:
            raise ValueError(f"Expected Hugging Face dataset repo_id like 'org/dataset', got: {repo_id!r}")
        safe_file = urllib.parse.quote(filename.lstrip("/"))
        resolved_url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{safe_file}"
        source_label = f"hf://{repo}/{filename}"
        tok = (hf_token or os.environ.get("HF_TOKEN") or "").strip()
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
    else:
        resolved_url = DEFAULT_RELEASE_ASSET_URL
        source_label = resolved_url

    archive_path = target_dir / Path(filename).name
    req = urllib.request.Request(resolved_url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        archive_path.write_bytes(resp.read())

    extracted = 0
    low = archive_path.name.lower()
    if low.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(target_dir)
            extracted = len(zf.namelist())
    elif low.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(archive_path, "r:*") as tf:
            tf.extractall(target_dir)
            extracted = len(tf.getnames())
    else:
        extracted = 1

    archive_path.unlink(missing_ok=True)
    meta = {
        "source": source_label,
        "filename": filename,
        "extracted_entries": extracted,
    }
    (target_dir / "asset_pack_manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return {"ok": True, "target_dir": str(target_dir), **meta}


# Backward-compatible alias
def download_hf_asset_pack(
    repo_id: str,
    target_dir: Path,
    *,
    filename: str = "assets_pack.tar.gz",
    revision: str = "main",
    hf_token: Optional[str] = None,
    timeout_s: int = 180,
) -> Dict[str, Any]:
    return download_asset_pack(
        target_dir,
        repo_id=repo_id,
        filename=filename,
        revision=revision,
        hf_token=hf_token,
        timeout_s=timeout_s,
    )


def inspect_local_assets(assets_dir: Path) -> Dict[str, Any]:
    """Report which optional visual asset packs are present locally."""
    if not assets_dir.exists():
        return {"installed": False, "packs": {}}
    packs: Dict[str, int] = {}
    for sub in ["icons", "layouts", "recipes", "photos"]:
        d = assets_dir / sub
        if d.is_dir():
            packs[sub] = sum(1 for f in d.rglob("*") if f.is_file())
    return {"installed": bool(packs), "assets_dir": str(assets_dir), "packs": packs}
