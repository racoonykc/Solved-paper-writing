"""End-to-end parallel section drafting, multi-source citation grounding, figure preview, and conformance pipeline."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Optional

from paper_writing.citations.verifier import list_bib_keys, merge_references_into_bib, search_references
from paper_writing.figures.generator import render_bar_comparison
from paper_writing.figures.preview import AssetProvenance, write_provenance_report
from paper_writing.latex.compiler import compile_latex
from paper_writing.layout.budget import compute_section_budgets
from paper_writing.layout.conformance import check_project_conformance
from paper_writing.layout.venue import VenueTemplate
from paper_writing.llm.client import LLMClient, parse_json_object
from paper_writing.prompts.loader import load_prompt


ProgressCallback = Callable[[str, str], None]


def _load_deduplicated_source(mat_dir: Path) -> str:
    """Read normalized source material without duplicating draft.md + source_summary.md."""
    summary_p = mat_dir / "source_summary.md"
    if summary_p.exists():
        txt = summary_p.read_text(encoding="utf-8", errors="ignore").strip()
        if txt:
            return txt
    parts: List[str] = []
    seen_hashes: set[str] = set()
    for fname in ["draft.md", "notes.md", "extracted_pdf.txt"]:
        p = mat_dir / fname
        if p.exists():
            body = p.read_text(encoding="utf-8", errors="ignore").strip()
            if body and body[:200] not in seen_hashes:
                seen_hashes.add(body[:200])
                parts.append(body)
    return "\n\n".join(parts).strip() or "Write a clear, well-structured conference paper draft."


def _sanitize_section_latex(sid: str, raw_text: str) -> str:
    """Unwrap accidental JSON wrappers, strip markdown fences, and enforce slot hygiene."""
    txt = (raw_text or "").strip()
    if not txt:
        return ""

    # Strip outer markdown code fences if present
    if txt.startswith("```"):
        lines = txt.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        txt = "\n".join(lines).strip()

    # Unwrap accidental JSON wrapper like {"latex": "..."} or {"content": "..."}
    if txt.startswith("{") and txt.endswith("}"):
        obj = parse_json_object(txt)
        if obj:
            for k in ("latex", "tex", "content", "body", "text", sid):
                val = obj.get(k)
                if isinstance(val, str) and val.strip():
                    txt = val.strip()
                    break

    # Remove forbidden outer document wrappers if model leaked them
    txt = re.sub(r"\\documentclass(?:\[[^\]]*\])?\{[^}]*\}", "", txt)
    txt = txt.replace("\\begin{document}", "").replace("\\end{document}", "").strip()

    # 06_impact must NOT duplicate \section*{Impact Statement}
    if sid == "06_impact":
        txt = re.sub(r"\\section\*?\{Impact Statement\}\s*", "", txt, flags=re.I).strip()

    # 00_abstract must be wrapped in \begin{abstract}...\end{abstract}
    if sid == "00_abstract" and "\\begin{abstract}" not in txt:
        txt = f"\\begin{{abstract}}\n{txt}\n\\end{{abstract}}"

    return txt.strip()


def _extract_topic_title(source_text: str) -> str:
    """Extract the real paper title/topic line, skipping boilerplate ingest headers."""
    skip_prefixes = ("normalized source material", "file:", "core idea", "key experimental", "summary")
    for raw in source_text.splitlines():
        line = raw.strip("# ").strip()
        if not line or len(line) < 8:
            continue
        if any(line.lower().startswith(p) for p in skip_prefixes):
            continue
        return line[:120]
    return "machine learning systems"


def _fallback_queries_from_source(source_text: str) -> List[str]:
    """Derive clean domain search queries when outline lacks explicit queries."""
    title = _extract_topic_title(source_text)
    cleaned_lines = []
    for raw in source_text.splitlines():
        low = raw.strip("# ").strip().lower()
        if any(low.startswith(p) for p in ("normalized source material", "file:", "core idea", "key experimental")):
            continue
        cleaned_lines.append(raw)
    cleaned = "\n".join(cleaned_lines)
    stop = {
        "this", "that", "with", "from", "have", "into", "their", "using", "based", "paper",
        "model", "models", "draft", "source", "material", "bundle", "core", "idea", "numbers",
        "compared", "standard", "without", "drops", "reducing", "average", "full", "when",
    }
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-]{3,}", cleaned)
    uniq: List[str] = []
    for w in words:
        wl = w.lower()
        if wl not in stop and wl not in [u.lower() for u in uniq]:
            uniq.append(w)
        if len(uniq) >= 18:
            break
    queries = [title]
    for i in range(0, min(len(uniq), 15), 3):
        chunk = " ".join(uniq[i : i + 3])
        if len(chunk) >= 8:
            queries.append(chunk)
    return queries[:6]


def _ensure_preview_floats(project_dir: Path, venue: VenueTemplate) -> tuple[Dict[str, List[str]], List[AssetProvenance]]:
    """Generate Preview Mode vector figures + matching `floats/*.tex` so they render cleanly in PDF."""
    floats_dir = project_dir / "floats"
    floats_dir.mkdir(parents=True, exist_ok=True)
    provenance: List[AssetProvenance] = []
    assigned: Dict[str, List[str]] = {}

    f1 = render_bar_comparison(
        project_dir / "figures" / "f01_preview_overview",
        venue,
        title="Overview Benchmark Comparison (Preview)",
        ylabel="Throughput / Score",
        labels=["Baseline A", "Baseline B", "Ours (Target)"],
        values=[1.00, 1.48, 2.34],
        highlight_index=2,
        preview_watermark=True,
    )
    (floats_dir / "f01_teaser.tex").write_text(
        "\\begin{figure}[!t]\n"
        "\\centering\n"
        "\\includegraphics[width=\\columnwidth]{figures/f01_preview_overview.pdf}\n"
        "\\figcapgap\n"
        "\\caption{Preview target overview comparing baseline decoding against the proposed approach. "
        "Tagged as \\texttt{PREVIEW\\_TARGET} in \\texttt{PROVENANCE.md}; replace with final experimental logs.}\n"
        "\\label{fig:teaser}\n"
        "\\figaftergap\n"
        "\\end{figure}\n",
        encoding="utf-8",
    )
    provenance.append(
        AssetProvenance(
            asset_id="Fig. 1",
            filename=Path(f1["pdf"]).name,
            kind="figure",
            status="PREVIEW_TARGET",
            note="Illustrative teaser target chart generated in Preview Mode (`\\label{fig:teaser}`).",
        )
    )
    assigned["01_intro"] = ["\\input{floats/f01_teaser} (label: fig:teaser)"]

    f2 = render_bar_comparison(
        project_dir / "figures" / "f02_preview_ablation",
        venue,
        title="Component Ablation (Preview)",
        ylabel="Relative Gain (x)",
        labels=["No Sharing", "Fixed Horizon", "Full Method"],
        values=[1.61, 1.85, 2.34],
        highlight_index=2,
        preview_watermark=True,
    )
    (floats_dir / "f02_ablation.tex").write_text(
        "\\begin{figure}[!t]\n"
        "\\centering\n"
        "\\includegraphics[width=\\columnwidth]{figures/f02_preview_ablation.pdf}\n"
        "\\figcapgap\n"
        "\\caption{Preview target ablation isolating each architectural component. "
        "Tagged as \\texttt{PREVIEW\\_TARGET} in \\texttt{PROVENANCE.md}.}\n"
        "\\label{fig:ablation}\n"
        "\\figaftergap\n"
        "\\end{figure}\n",
        encoding="utf-8",
    )
    provenance.append(
        AssetProvenance(
            asset_id="Fig. 2",
            filename=Path(f2["pdf"]).name,
            kind="figure",
            status="PREVIEW_TARGET",
            note="Illustrative ablation target chart generated in Preview Mode (`\\label{fig:ablation}`).",
        )
    )
    assigned["04_experiments"] = ["\\input{floats/f02_ablation} (label: fig:ablation)"]
    write_provenance_report(project_dir, provenance)
    return assigned, provenance


def _strip_dangling_refs_and_cites(project_dir: Path, valid_keys: set[str], valid_labels: set[str]) -> None:
    """Deterministically clean any hallucinated cite keys or dangling figure/table refs before final compile."""
    sec_dir = project_dir / "sections"
    for f in sorted(sec_dir.glob("*.tex")):
        txt = f.read_text(encoding="utf-8", errors="ignore")

        def _clean_cite(m: re.Match[str]) -> str:
            cmd = m.group(1)
            keys = [k.strip() for k in m.group(2).split(",") if k.strip() in valid_keys]
            return f"\\{cmd}{{{','.join(keys)}}}" if keys else ""

        txt = re.sub(r"\\(cite[pt]?)\{([^}]*)\}", _clean_cite, txt)

        def _clean_ref(m: re.Match[str]) -> str:
            cmd = m.group(1)
            lbl = m.group(2).strip()
            if lbl in valid_labels:
                return m.group(0)
            if cmd == "eqref" or lbl.startswith("eq:"):
                return "the formulation above"
            return "the main results" if lbl.startswith("tab:") else "our analysis"

        txt = re.sub(r"(?:Equation|Eq\.|Figure|Fig\.|Table|Tab\.|Section|Sec\.)?~?\\(eqref|ref|cref|Cref)\{([^}]*)\}", _clean_ref, txt)
        f.write_text(txt, encoding="utf-8")


def run_paper_pipeline(
    project_dir: Path,
    venue: VenueTemplate,
    client: LLMClient,
    *,
    tier: str = "balanced",
    preview_mode: bool = False,
    on_progress: Optional[ProgressCallback] = None,
) -> Dict[str, Any]:
    """Execute the 5-stage writing & typesetting pipeline inside `project_dir`."""
    emit = on_progress or (lambda stage, msg: None)
    source_material = _load_deduplicated_source(project_dir / "materials")
    budgets = compute_section_budgets(venue)

    # Stage 1: Narrative & Citation Outline (with 1 automatic retry if JSON fails)
    emit("outline", f"Planning section-by-section narrative (tier={tier}, model={client.config.model_for_stage('outline', tier=tier)})...")
    outline_prompt = load_prompt(
        "outline",
        VENUE_SPEC=json.dumps(venue.summary_dict(), ensure_ascii=False, indent=2),
        SOURCE_MATERIAL=source_material[:12000],
    )
    outline: Dict[str, Any] = {}
    for attempt in range(2):
        outline_resp = client.complete(
            system="You are a senior conference paper architect. Return strictly valid JSON with keys 00_abstract..06_impact.",
            messages=[{"role": "user", "content": outline_prompt}],
            tier=tier,
            stage="outline",
            max_tokens=8192,
        )
        outline = parse_json_object(outline_resp.text) or {}
        if outline:
            break
        emit("outline", f"Outline JSON parse empty on attempt {attempt + 1}; retrying...")
    (project_dir / "outline.json").write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")

    # Stage 2: Multi-Source Real Citation Verification (OpenAlex + CrossRef + arXiv + optional S2 / local SQLite)
    emit("citations", "Verifying real literature references across OpenAlex / CrossRef / arXiv...")
    queries: List[str] = []
    for sec_plan in outline.values():
        if isinstance(sec_plan, dict):
            queries.extend(str(q).strip() for q in (sec_plan.get("citation_queries") or [])[:4] if str(q).strip())
    if len(queries) < 4:
        queries.extend(_fallback_queries_from_source(source_material))

    local_db_env = os.environ.get("CITATIONS_LOCAL_DB", "").strip()
    local_db = Path(local_db_env) if local_db_env else None
    topic_hint = _extract_topic_title(source_material)
    verified_refs = []
    for q in queries[:10]:
        try:
            verified_refs.extend(search_references(q, limit=4, local_db=local_db, topic_hint=topic_hint))
        except Exception as exc:
            emit("citations", f"Warning: citation query '{q[:40]}' failed: {exc}")
    bib_stats = merge_references_into_bib(project_dir / "references.bib", verified_refs)
    available_keys = list_bib_keys(project_dir / "references.bib")
    emit("citations", f"Verified {bib_stats['total']} BibTeX entries in references.bib.")

    # Stage 3: Preview-Mode Figures + Concrete `floats/*.tex` + `PROVENANCE.md`
    assigned_floats_map: Dict[str, List[str]] = {}
    if preview_mode:
        emit("figures", "Generating Preview Mode vector figures, LaTeX floats, and PROVENANCE.md...")
        assigned_floats_map, _ = _ensure_preview_floats(project_dir, venue)

    # Stage 4: Parallel Section Drafting with Retry + JSON/Fence Sanitization
    emit("drafting", f"Drafting sections in parallel (tier={tier}, model={client.config.model_for_stage('section_draft', tier=tier)})...")
    section_ids = [s["id"] for s in venue.sections]

    def _draft_one(sid: str) -> tuple[str, str]:
        b = budgets.get(sid, {"title": sid, "word_min": 180, "word_max": 350, "goal": ""})
        plan_obj = outline.get(sid, {})
        floats_for_sec = list(assigned_floats_map.get(sid, []))
        if sid == "04_experiments":
            floats_for_sec.append("Include at least one compact single-column booktabs \\begin{table}[!t]...\\end{table} summarizing the quantitative results from the source material.")
        # Allocate generous token headroom so extended-thinking models never exhaust tokens before emitting LaTeX
        max_tok = 16000 if sid in ("03_method", "04_experiments") else 12000
        min_expected_words = 40 if sid != "06_impact" else 20
        prompt = load_prompt(
            "draft_section",
            SECTION_ID=sid,
            SECTION_TITLE=b["title"],
            WORD_MIN=b["word_min"],
            WORD_MAX=b["word_max"],
            SECTION_GOAL=b["goal"],
            ASSIGNED_FLOATS=", ".join(floats_for_sec) if floats_for_sec else "none (do not emit figure/table \\ref{} unless defined in this section)",
            AVAILABLE_CITE_KEYS=", ".join(available_keys[:60]) or "(none)",
            SECTION_PLAN=json.dumps(plan_obj, ensure_ascii=False, indent=2) + "\n\nSource material:\n" + source_material[:7000],
        )
        tex = ""
        for attempt in range(2):
            resp = client.complete(
                system="You are an expert ICML/NeurIPS author. Output raw LaTeX only — NEVER JSON, NEVER markdown fences.",
                messages=[{"role": "user", "content": prompt}],
                tier=tier,
                stage="section_draft",
                max_tokens=max_tok if attempt == 0 else max(max_tok + 8000, 24000),
            )
            tex = _sanitize_section_latex(sid, resp.text)
            if len(tex.split()) >= min_expected_words:
                break
            emit("drafting", f"Section {sid} short/empty ({len(tex.split())}w) on attempt {attempt + 1}; retrying with higher token budget...")
        # Ensure preview floats are actually included in their assigned sections
        if preview_mode and sid == "01_intro" and "floats/f01_teaser" not in tex:
            tex = tex.replace("\\section{Introduction}", "\\section{Introduction}\n\\input{floats/f01_teaser}\n", 1) if "\\section{Introduction}" in tex else ("\\input{floats/f01_teaser}\n" + tex)
        if preview_mode and sid == "04_experiments" and "floats/f02_ablation" not in tex:
            tex = tex.replace("\\section{Experiments}", "\\section{Experiments}\n\\input{floats/f02_ablation}\n", 1) if "\\section{Experiments}" in tex else ("\\input{floats/f02_ablation}\n" + tex)
        return sid, tex

    with ThreadPoolExecutor(max_workers=min(4, max(1, len(section_ids)))) as pool:
        for sid, tex in pool.map(_draft_one, section_ids):
            sec_path = project_dir / "sections" / f"{sid}.tex"
            fenced = f"% <<< SECTION_SLOT: {sid} >>>\n{tex}\n% <<< END_SECTION_SLOT: {sid} >>>\n"
            sec_path.write_text(fenced, encoding="utf-8")

    # Collect all defined labels across sections & floats and scrub any dangling refs/cites
    valid_labels: set[str] = set()
    for folder in (project_dir / "sections", project_dir / "floats"):
        if folder.exists():
            for tf in folder.glob("*.tex"):
                valid_labels.update(re.findall(r"\\label\{([^}]+)\}", tf.read_text(encoding="utf-8", errors="ignore")))
    _strip_dangling_refs_and_cites(project_dir, set(available_keys), valid_labels)

    # Stage 5: Sandboxed Compile + Conformance Audit
    emit("compile", "Compiling LaTeX with pdflatex + bibtex and auditing venue conformance...")
    comp = compile_latex(project_dir)
    report = check_project_conformance(project_dir, venue, comp.to_dict())
    emit("done", f"Finished ({comp.pages} pages, citations={bib_stats['total']}, conformance={'PASS' if report.passed else 'NEEDS_REVIEW'}).")

    return {
        "compile": comp.to_dict(),
        "conformance": report.to_dict(),
        "citations": bib_stats,
        "preview_mode": preview_mode,
    }
