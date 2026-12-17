# Parallel Section Authoring Prompt

Write **ONLY** the raw LaTeX body for section `{{SECTION_ID}}` (`{{SECTION_TITLE}}`), obeying the exact word budget, citation keys, and venue prose rules below.

## Word Budget & Target Role
- Word budget: {{WORD_MIN}}–{{WORD_MAX}} words
- Section goal: {{SECTION_GOAL}}
- Assigned floats available in this paper (ONLY use `\ref{...}` for labels listed here): {{ASSIGNED_FLOATS}}

## Mandatory Venue Writing Rules
1. Keep sentences crisp and readable: at most **2 commas per sentence** (at most **1 comma per sentence** in Abstract; **zero semicolons** in Abstract).
2. In `00_abstract`: start from impact/motivation, bold the method name (and bold acronym initials if abbreviated), summarize verified results + boundaries, and fill **>=90%** of the final line. Wrap inside `\begin{abstract}...\end{abstract}`.
3. In `01_intro`: start with `\section{Introduction}\label{sec:intro}`, include any assigned `\input{floats/...}` directive if specified, and end with an itemized list of **3 structured contributions** (Diagnosis/Baseline, Method, Empirical Verification).
4. In `06_impact`: output **ONLY** the plain paragraph body text — do **NOT** output `\section{Impact Statement}` or `\section*{Impact Statement}` (the main template already emits that heading).
5. Ground **every** dataset, evaluation metric, and baseline with real BibTeX keys from `AVAILABLE_CITE_KEYS`. Never invent a citation key that is not in `AVAILABLE_CITE_KEYS`.
6. Abstract all methodology cleanly; **never** mention raw filenames (`*.py`, `*.json`, `*.yaml`), raw paths, or shell commands.
7. **Final-Artifact-Only Presentation (Zero Behind-the-Scenes Leaks)**: Present ONLY the finalized benchmark/method specifications and scientific findings. Strictly **forbid**: (a) rework/iteration/task-replacement history ("we replaced N tasks", "earlier version saturated", "pre- vs. post-cleaning", "re-ran timed-out jobs"), (b) internal version/date/batch/priority tags (`v2026...`, `P0/P1`, `MVP`, `final_v2`, `clean_task_pack`), (c) internal model aliases, job IDs, or handoff/draft meta-language (`handoff`, `pending backfill`, `previous draft`, `as discussed`), (d) superseded pre-cleaning scores or abandoned detours outside formal ablations, and (e) self-referential writing/pipeline commentary.
8. Keep display equations compact so every single equation fits strictly within one column (`\columnwidth`) with zero overfull boxes.
9. **CRITICAL OUTPUT FORMAT**: Output **RAW LaTeX ONLY**. NEVER wrap your output in JSON (such as `{"latex": "..."}`), NEVER wrap it in Markdown code fences (` ``` `), and NEVER include `\documentclass` or `\begin{document}`.

## Available Verified BibTeX Keys
{{AVAILABLE_CITE_KEYS}}

## Source Facts & Outline Plan
{{SECTION_PLAN}}
