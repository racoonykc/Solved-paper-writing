"""Optional Overleaf Git synchronization bridge (memory-only token, never written to `.git/config`)."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Dict


def sync_project_to_overleaf(
    project_dir: Path,
    *,
    overleaf_project_id: str,
    git_token: str,
    commit_message: str = "Sync milestone from Paper Writing Studio",
) -> Dict[str, object]:
    """Push current LaTeX sources to an Overleaf Git repo without persisting the token on disk."""
    if not overleaf_project_id.strip() or not git_token.strip():
        raise ValueError("Both overleaf_project_id and git_token are required.")

    remote_url = f"https://git:{git_token.strip()}@git.overleaf.com/{overleaf_project_id.strip()}"
    with tempfile.TemporaryDirectory(prefix="overleaf_sync_") as tmp:
        repo_dir = Path(tmp) / "repo"
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"

        r_clone = subprocess.run(
            ["git", "clone", remote_url, str(repo_dir)],
            capture_output=True, text=True, env=env, timeout=60, check=False,
        )
        if r_clone.returncode != 0:
            raise RuntimeError("Failed to clone Overleaf project (check project ID and Git token).")

        for item in project_dir.iterdir():
            if item.name in ("_live_build", "build_pages", ".git"):
                continue
            dst = repo_dir / item.name
            if item.is_dir() and item.name in ("sections", "floats", "figures"):
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(item, dst)
            elif item.is_file() and item.suffix in (".tex", ".bib", ".sty", ".bst", ".cls"):
                shutil.copy2(item, dst)

        subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True, capture_output=True)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo_dir, check=False)
        if diff.returncode == 0:
            return {"ok": True, "pushed": False, "message": "Overleaf repository is already up to date."}

        subprocess.run(
            ["git", "-c", "user.name=PaperWritingStudio", "-c", "user.email=studio@localhost", "commit", "-m", commit_message],
            cwd=repo_dir, check=True, capture_output=True,
        )
        r_push = subprocess.run(["git", "push", "origin", "HEAD"], cwd=repo_dir, env=env, capture_output=True, text=True, timeout=60, check=False)
        if r_push.returncode != 0:
            raise RuntimeError("Failed to push commit to Overleaf.")
        return {"ok": True, "pushed": True, "message": commit_message}
