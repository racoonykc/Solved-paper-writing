# Lossless Manuscript Refactoring Prompt

Restructure the uploaded manuscript into the target venue's narrative flow and LaTeX geometry **without losing any experimental claims, tables, or equations**.

## Target Venue
{{VENUE_SPEC}}

## Figure Dispositions
{{FIGURE_DISPOSITIONS}}

## Rules
1. Map every claim, quantitative result, and ablation from the original manuscript into the target section plan.
2. Respect per-figure dispositions (`keep`, `beautify`, `regenerate`, `drop`).
3. Maintain strict factual consistency; if the user provides newer authoritative results, remove superseded conflicting numbers cleanly.
4. **Final-Artifact-Only Rule**: Strip all behind-the-scenes rework/task-replacement history, internal version/date/priority tags (`v2026...`, `P0/P1`, `MVP`), handoff meta-language, raw script filenames, and superseded draft scores so only the clean final artifact is presented.
5. Return a JSON mapping from section ID (`00_abstract` .. `06_impact`) to rewritten LaTeX.
