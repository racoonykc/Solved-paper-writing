"""Publication-grade vector figure generator adhering to the venue palette and typography."""
from __future__ import annotations

from pathlib import Path
import textwrap
from typing import Any, Dict, List, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from paper_writing.layout.venue import VenueTemplate


def apply_venue_plot_style(venue: VenueTemplate) -> Dict[str, str]:
    theme = venue.visual_theme
    palette = theme.get("palette") or {
        "primary": "#4874CB",
        "secondary": "#2E54A1",
        "accent_red": "#C83136",
        "accent_green": "#82B260",
        "accent_amber": "#EDA51F",
        "accent_cyan": "#00B0F0",
    }
    font = theme.get("figure_font", "Liberation Sans")
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": [font, "DejaVu Sans", "Arial"],
        "axes.edgecolor": "#222222",
        "axes.linewidth": 0.9,
        "xtick.color": "#222222",
        "ytick.color": "#222222",
        "text.color": "#1A1A1A",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })
    return palette


def render_bar_comparison(
    out_stem: Path,
    venue: VenueTemplate,
    *,
    title: str,
    ylabel: str,
    labels: Sequence[str],
    values: Sequence[float],
    highlight_index: int = -1,
    preview_watermark: bool = False,
) -> Dict[str, str]:
    """Render a crisp single-column vector PDF + PNG bar chart."""
    pal = apply_venue_plot_style(venue)
    out_stem.parent.mkdir(parents=True, exist_ok=True)

    n = max(1, len(labels))
    wrapped_labels = [textwrap.fill(str(lb), width=11 if n >= 4 else 14) for lb in labels]
    wrapped_title = textwrap.fill(str(title), width=38)
    wrapped_ylabel = textwrap.fill(str(ylabel), width=24)

    colors = [
        pal.get("primary", "#4874CB") if i == (highlight_index % len(values)) else "#9AA5B1"
        for i in range(len(values))
    ]
    fig_w = max(3.6, 0.92 * n)
    fig, ax = plt.subplots(figsize=(fig_w, 2.55))
    x = np.arange(len(labels))
    bars = ax.bar(x, values, width=0.52, color=colors, edgecolor="#222222", linewidth=0.75, zorder=3)
    ax.set_title(wrapped_title, fontsize=8.6, fontweight="bold", pad=8)
    ax.set_ylabel(wrapped_ylabel, fontsize=7.8)
    ax.set_xticks(x)
    ax.set_xticklabels(wrapped_labels, fontsize=7.1 if n >= 4 else 7.6)
    ax.set_ylim(0, max(values) * 1.26 if values else 1.0)
    ax.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for rect, v in zip(bars, values):
        ax.text(
            rect.get_x() + rect.get_width() / 2.0,
            v + (max(values) * 0.03 if values else 0.05),
            f"{v:.2f}" if isinstance(v, float) and not float(v).is_integer() else f"{v:g}",
            ha="center", va="bottom", fontsize=7.5, fontweight="bold",
        )

    if preview_watermark:
        fig.text(
            0.99, -0.03, "Preview target", ha="right", va="top",
            fontsize=7.0, color="#8A94A6", style="italic",
        )

    pdf_path = out_stem.with_suffix(".pdf")
    png_path = out_stem.with_suffix(".png")
    fig.savefig(pdf_path, bbox_inches="tight", pad_inches=0.05, dpi=300)
    fig.savefig(png_path, bbox_inches="tight", pad_inches=0.05, dpi=220)
    plt.close(fig)
    return {"pdf": str(pdf_path), "png": str(png_path)}
