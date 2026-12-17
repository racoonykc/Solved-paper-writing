# Section-by-Section Narrative & Citation Planner

Return **ONLY a single compact JSON object** (no prose before or after, no markdown fences).

## Venue Constraints
{{VENUE_SPEC}}

## Source Material
{{SOURCE_MATERIAL}}

## Strict JSON Schema
Keep values concise so the entire JSON object fits comfortably under 1500 tokens:
```json
{
  "00_abstract": {"goal": "1-sentence goal", "key_points": ["..."], "citation_queries": []},
  "01_intro": {"goal": "1-sentence goal", "key_points": ["..."], "citation_queries": ["specific ML/CS paper topic 1", "specific ML/CS paper topic 2"]},
  "02_related_work": {"goal": "1-sentence goal", "key_points": ["..."], "citation_queries": ["specific ML/CS method family 1", "specific ML/CS method family 2", "specific ML/CS method family 3"]},
  "03_method": {"goal": "1-sentence goal", "key_points": ["..."], "citation_queries": ["relevant technical method"]},
  "04_experiments": {"goal": "1-sentence goal", "key_points": ["..."], "citation_queries": ["benchmark dataset name 1", "baseline method name 2"]},
  "05_conclusion": {"goal": "1-sentence goal", "key_points": ["..."], "citation_queries": []},
  "06_impact": {"goal": "1-sentence goal", "key_points": ["..."], "citation_queries": []}
}
```

## Rules
1. Every `citation_queries` entry MUST be a clean 3–6 word academic search phrase naming real ML/CS algorithms, architectures, or benchmarks directly relevant to the source material.
2. Never include raw filenames (`*.py`, `*.json`), shell commands, or behind-the-scenes development history (e.g., task replacements, data-cleaning rework logs, internal version/date codes, `P0/P1`/`MVP` labels, superseded draft scores, or handoff chatter). Present ONLY the final benchmark/method specifications and formal scientific ablations.
3. Preserve all exact quantitative numbers from the source material in `key_points`.
