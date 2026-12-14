# Section-by-Section Narrative & Budget Planner

Plan a cohesive academic paper outline matching the target venue specification below.

## Venue Constraints
{{VENUE_SPEC}}

## Source Material
{{SOURCE_MATERIAL}}

## Requirements
1. Allocate concrete claims, equations, figures, tables, and citation queries to each section (`00_abstract` through `06_impact`) so every experimental number in the source material is accounted for without omission.
2. Ensure **zero engineering artifacts** (never reference `.py`, `.json`, `.sh`, or CLI flags in the narrative).
3. Reserve explicit space for honest failure boundaries and a `Limitations and Future Work` paragraph in `05_conclusion`.
4. Return a JSON object mapping each section ID to `{"goal": ..., "paragraphs": [...], "citation_queries": [...], "assigned_floats": [...]}`.
