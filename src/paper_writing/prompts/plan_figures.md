# Visual Planning & Figure Specification

Design publication-grade vector figures tailored to the venue visual palette and column geometry.

## Venue Visual Theme
{{VISUAL_THEME}}

## Source Experimental Data
{{SOURCE_DATA}}

## Mode
- `preview_mode={{PREVIEW_MODE}}`
- If `preview_mode=false`: plot ONLY verified numerical results from the source material; create clear structured TODO specifications for missing plots.
- If `preview_mode=true`: generate clean vector target plots for planned experiments and tag every non-measured figure `PREVIEW TARGET` for automatic documentation in `PROVENANCE.md`.

Return JSON with `"figures": [{"id": ..., "title": ..., "span": "single|double", "provenance": "REAL|PREVIEW_TARGET", "caption": ..., "plot_data": {...}}]`.
