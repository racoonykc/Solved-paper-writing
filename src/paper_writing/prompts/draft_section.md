# Parallel Section Authoring Prompt

Write **ONLY** the LaTeX body for section `{{SECTION_ID}}` (`{{SECTION_TITLE}}`), obeying the exact word budget, citation keys, and venue prose rules below.

## Word Budget & Target Role
- Word budget: {{WORD_MIN}}–{{WORD_MAX}} words
- Section goal: {{SECTION_GOAL}}
- Assigned floats to reference: {{ASSIGNED_FLOATS}}

## Mandatory Venue Writing Rules
1. Keep sentences crisp and readable: at most **2 commas per sentence** (at most **1 comma per sentence** in Abstract; **zero semicolons** in Abstract).
2. In `00_abstract`: start from impact/motivation, bold the method name (and bold acronym initials if abbreviated), summarize verified results + boundaries, and fill **>=90%** of the final line.
3. In `01_intro`: end with an itemized list of **3 structured contributions** (Diagnosis/Baseline, Method, Empirical Verification).
4. Ground **every** dataset, evaluation metric, and baseline with real BibTeX keys from `AVAILABLE_CITE_KEYS`. Never invent a citation key.
5. Abstract all methodology cleanly; **never** mention raw filenames (`*.py`, `*.json`, `*.yaml`) or shell commands.
6. Keep display equations compact so every single equation fits strictly within one column (`\columnwidth`) with zero overfull boxes.
7. Output raw LaTeX for this section only (no `\documentclass`, no `\begin{document}`, no Markdown code fences).

## Available Verified BibTeX Keys
{{AVAILABLE_CITE_KEYS}}

## Source Facts & Outline Plan
{{SECTION_PLAN}}
