"""Iterative visual refinement registry with 0-error consecutive low-delta early stopping."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import time
from typing import Any, Dict, List

import numpy as np
from PIL import Image


@dataclass
class EarlyStopPolicy:
    max_rounds: int = 8
    pixel_diff_threshold: float = 0.022
    consecutive_low_delta_required: int = 2


@dataclass
class RefinementTracker:
    policy: EarlyStopPolicy = field(default_factory=EarlyStopPolicy)
    low_delta_streak: int = 0
    history: List[Dict[str, Any]] = field(default_factory=list)

    def should_stop(self, *, round_idx: int, has_error: bool, prev_png: Path | None, curr_png: Path) -> tuple[bool, float]:
        diff = compute_pixel_diff_ratio(prev_png, curr_png) if prev_png and prev_png.exists() else 1.0
        if not has_error and diff <= self.policy.pixel_diff_threshold:
            self.low_delta_streak += 1
        else:
            self.low_delta_streak = 0
        self.history.append({"round": round_idx, "has_error": has_error, "pixel_diff": round(diff, 4)})
        stop = (self.low_delta_streak >= self.policy.consecutive_low_delta_required) or (round_idx >= self.policy.max_rounds)
        return stop, diff


def compute_pixel_diff_ratio(img_a: Path, img_b: Path) -> float:
    a = Image.open(img_a).convert("RGB")
    b = Image.open(img_b).convert("RGB").resize(a.size)
    arr_a = np.asarray(a, dtype=np.float32) / 255.0
    arr_b = np.asarray(b, dtype=np.float32) / 255.0
    return float(np.mean(np.abs(arr_a - arr_b) > 0.03))


def update_figure_registry(project_dir: Path, fig_id: str, entry: Dict[str, Any]) -> Path:
    reg_path = project_dir / "figures_registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else {"figures": {}}
    reg.setdefault("figures", {})[fig_id] = {**entry, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    reg_path.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    return reg_path
