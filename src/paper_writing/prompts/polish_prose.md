# Venue-Calibrated Prose Polish & Page-Fit Pass

Refine the drafted LaTeX section below to satisfy strict conference standards and exact page-budget fit.

## Diagnostics to Fix
{{DIAGNOSTICS}}

## Rules
1. Preserve 100% of verified numbers, citations, labels, and float references.
2. Enforce sentence cadence (<=2 commas per sentence; zero semicolons in Abstract; >=90% Abstract last-line fill).
3. Eliminate any overfull equations (wrap with `aligned`), vague hype, or engineering filenames.
4. Adjust length by `{{DELTA_WORDS}}` words if requested to hit the exact target page count.
5. Return ONLY the revised LaTeX text for this section.

## Current Section LaTeX
{{SECTION_TEX}}
