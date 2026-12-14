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
from paper_writing.figures.refiner import update_figure_registry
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


def _escape_latex_caption(text: str) -> str:
    """Escape LaTeX special characters and common Unicode symbols safely inside figure captions."""
    s = (text or "").strip()
    # Replace Unicode punctuation/math symbols before escaping
    s = (
        s.replace("×", r"$\times$")
        .replace("—", "---")
        .replace("–", "--")
        .replace("·", r"$\cdot$")
        .replace("≤", r"$\le$")
        .replace("≥", r"$\ge$")
        .replace("±", r"$\pm$")
    )
    # Escape unescaped %, #, &, _ without double-escaping existing \%, \#, \&, \_
    s = re.sub(r"(?<!\\)%", r"\\%", s)
    s = re.sub(r"(?<!\\)#", r"\\#", s)
    s = re.sub(r"(?<!\\)&", r"\\&", s)
    s = re.sub(r"(?<!\\)_", r"\\_", s)
    s = s.replace(">", r"\textgreater{}").replace("<", r"\textless{}")
    return s


def _normalize_figure_section(raw_sec: str, valid_section_ids: List[str], fig_idx: int) -> str:
    """Guarantee every generated figure maps to a real section slot that supports floats."""
    float_ok = [s for s in valid_section_ids if s not in ("00_abstract", "05_conclusion", "06_impact")]
    if raw_sec in float_ok:
        return raw_sec
    low = (raw_sec or "").lower()
    if any(k in low for k in ("intro", "teaser", "overview")) and "01_intro" in float_ok:
        return "01_intro"
    if any(k in low for k in ("method", "arch", "model")) and "03_method" in float_ok:
        return "03_method"
    if any(k in low for k in ("exp", "result", "eval", "ablat")) and "04_experiments" in float_ok:
        return "04_experiments"
    if fig_idx == 1 and "01_intro" in float_ok:
        return "01_intro"
    return "04_experiments" if "04_experiments" in float_ok else (float_ok[0] if float_ok else "01_intro")


def _plan_and_render_figures(
    project_dir: Path,
    venue: VenueTemplate,
    client: LLMClient,
    source_material: str,
    *,
    tier: str,
    preview_mode: bool,
) -> tuple[Dict[str, List[str]], List[AssetProvenance]]:
    """Plan paper-specific vector figures from source data (REAL or PREVIEW_TARGET) and emit LaTeX floats."""
    floats_dir = project_dir / "floats"
    floats_dir.mkdir(parents=True, exist_ok=True)
    provenance: List[AssetProvenance] = []
    assigned: Dict[str, List[str]] = {}

    fig_specs: List[Dict[str, Any]] = []
    try:
        plan_prompt = load_prompt(
            "plan_figures",
            VISUAL_THEME=json.dumps(venue.visual_theme, ensure_ascii=False, indent=2),
            SOURCE_DATA=source_material[:6000],
            PREVIEW_MODE="true" if preview_mode else "false",
        )
        resp = client.complete(
            system=(
                "You are a scientific visualization designer. Return strictly valid JSON: "
                '{"figures": [{"id": "f01_overview", "section": "01_intro", "label": "fig:teaser", '
                '"title": "Short Chart Title (<=36 chars)", "ylabel": "Metric (unit)", "labels": ["Base", "Method B", "Ours"], '
                '"values": [1.0, 2.0, 3.0], "highlight_index": 2, "provenance": "REAL|PREVIEW_TARGET", "caption": "..."}]}. '
                "Emit 2 concise data-accurate figures (3-4 short bar labels max, <=12 chars each; plain ASCII captions without hex color codes)."
            ),
            messages=[{"role": "user", "content": plan_prompt}],
            tier=tier,
            stage="data_figure",
        )
        parsed = parse_json_object(resp.text) or {}
        raw_figs = parsed.get("figures")
        if isinstance(raw_figs, list):
            fig_specs = [f for f in raw_figs if isinstance(f, dict) and f.get("labels") and f.get("values")][:3]
    except Exception:
        fig_specs = []

    if not fig_specs and preview_mode:
        fig_specs = [
            {
                "id": "f01_preview_overview",
                "section": "01_intro",
                "label": "fig:teaser",
                "title": "Overview Benchmark Comparison",
                "ylabel": "Relative Score",
                "labels": ["Baseline A", "Baseline B", "Ours"],
                "values": [1.0, 1.35, 1.85],
                "highlight_index": 2,
                "provenance": "PREVIEW_TARGET",
                "caption": "Preview target overview comparing baseline approaches against our method (see PROVENANCE.md).",
            },
            {
                "id": "f02_preview_ablation",
                "section": "04_experiments",
                "label": "fig:ablation",
                "title": "Component Ablation",
                "ylabel": "Performance",
                "labels": ["w/o Core", "Partial", "Full"],
                "values": [0.72, 0.85, 0.96],
                "highlight_index": 2,
                "provenance": "PREVIEW_TARGET",
                "caption": "Preview target ablation isolating each design component (see PROVENANCE.md).",
            },
        ]

    valid_section_ids = [s["id"] for s in venue.sections]
    for idx, spec in enumerate(fig_specs, start=1):
        fid = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(spec.get("id") or f"f{idx:02d}_fig"))
        sec = _normalize_figure_section(str(spec.get("section") or ""), valid_section_ids, idx)
        lbl = str(spec.get("label") or ("fig:teaser" if idx == 1 else f"fig:fig{idx}"))
        labels = [str(x).strip() for x in (spec.get("labels") or [])[:5]]
        vals: List[float] = []
        for v in (spec.get("values") or [])[: len(labels)]:
            try:
                vals.append(float(v))
            except (TypeError, ValueError):
                vals.append(0.0)
        if not labels or len(vals) != len(labels):
            continue

        status = "PREVIEW_TARGET" if (preview_mode and str(spec.get("provenance", "")).upper() != "REAL") else "REAL"
        out = render_bar_comparison(
            project_dir / "figures" / fid,
            venue,
            title=str(spec.get("title") or f"Figure {idx}").strip(),
            ylabel=str(spec.get("ylabel") or "Value").strip(),
            labels=labels,
            values=vals,
            highlight_index=int(spec.get("highlight_index", len(vals) - 1)),
            preview_watermark=(status == "PREVIEW_TARGET"),
        )
        cap = _escape_latex_caption(str(spec.get("caption") or f"Quantitative comparison for {spec.get('title', fid)}."))
        float_name = f"{fid}.tex"
        (floats_dir / float_name).write_text(
            "\\begin{figure}[!t]\n"
            "\\centering\n"
            f"\\includegraphics[width=\\columnwidth]{{figures/{Path(out['pdf']).name}}}\n"
            "\\figcapgap\n"
            f"\\caption{{{cap}}}\n"
            f"\\label{{{lbl}}}\n"
            "\\figaftergap\n"
            "\\end{figure}\n",
            encoding="utf-8",
        )
        provenance.append(
            AssetProvenance(
                asset_id=f"Fig. {idx}",
                filename=Path(out["pdf"]).name,
                kind="figure",
                status=status,
                note=f"Section {sec} (`\\label{{{lbl}}}`).",
            )
        )
        update_figure_registry(
            project_dir,
            fid,
            {
                "fig_id": fid,
                "title": str(spec.get("title") or fid),
                "pdf_path": out["pdf"],
                "png_path": out["png"],
                "provenance": status,
                "section": sec,
                "label": lbl,
            },
        )
        assigned.setdefault(sec, []).append(f"\\input{{floats/{fid}}} (label: {lbl})")

    if provenance:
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

    # Stage 3: Data-Driven Vector Figures + Concrete `floats/*.tex` + `PROVENANCE.md`
    emit("figures", "Planning and rendering paper-specific vector figures & provenance report...")
    assigned_floats_map, _ = _plan_and_render_figures(
        project_dir,
        venue,
        client,
        source_material,
        tier=tier,
        preview_mode=preview_mode,
    )

    # Stage 4: Parallel Section Drafting with Retry + JSON/Fence Sanitization
    emit("drafting", f"Drafting sections in parallel (tier={tier}, model={client.config.model_for_stage('section_draft', tier=tier)})...")
    section_ids = [s["id"] for s in venue.sections]

    def _draft_one(sid: str) -> tuple[str, str]:
        b = budgets.get(sid, {"title": sid, "word_min": 180, "word_max": 350, "goal": ""})
        plan_obj = outline.get(sid, {})
        floats_for_sec = list(assigned_floats_map.get(sid, []))
        if sid == "04_experiments":
            floats_for_sec.append("Include at least one compact single-column booktabs \\begin{table}[!t]...\\end{table} summarizing the quantitative results from the source material.")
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
            )
            tex = _sanitize_section_latex(sid, resp.text)
            if len(tex.split()) >= min_expected_words:
                break
            emit("drafting", f"Section {sid} short/empty ({len(tex.split())}w) on attempt {attempt + 1}; retrying...")
        # Ensure all assigned figure floats are included in their section
        for entry in assigned_floats_map.get(sid, []):
            m_inc = re.search(r"\\input\{(floats/[^}]+)\}", entry)
            if m_inc and m_inc.group(1) not in tex:
                inc_cmd = f"\\input{{{m_inc.group(1)}}}\n"
                m_sec = re.search(r"(\\section\{[^}]+\}(?:\\label\{[^}]+\})?)", tex)
                if m_sec:
                    tex = tex[: m_sec.end()] + "\n" + inc_cmd + tex[m_sec.end() :]
                else:
                    tex = inc_cmd + tex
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

    # Stage 5: Sandboxed Compile + Conformance Audit (+ Automatic Prose Polish Repair Pass if needed)
    emit("compile", "Compiling LaTeX with pdflatex + bibtex and auditing venue conformance...")
    comp = compile_latex(project_dir)
    report = check_project_conformance(project_dir, venue, comp.to_dict())

    if not report.passed:
        emit("polish", f"Conformance flagged {len(report.issues)} issue(s); running automatic polish pass...")
        for target_sid in ("00_abstract", "01_intro", "03_method", "04_experiments"):
            sec_path = project_dir / "sections" / f"{target_sid}.tex"
            if not sec_path.exists():
                continue
            cur_tex = sec_path.read_text(encoding="utf-8", errors="ignore")
            polish_prompt = load_prompt(
                "polish_prose",
                DIAGNOSTICS=json.dumps(report.issues, ensure_ascii=False),
                DELTA_WORDS="0",
                SECTION_TEX=cur_tex,
            )
            try:
                p_resp = client.complete(
                    system="You are an expert ICML/NeurIPS copy editor. Output raw fixed LaTeX only.",
                    messages=[{"role": "user", "content": polish_prompt}],
                    tier=tier,
                    stage="polish",
                )
                fixed = _sanitize_section_latex(target_sid, p_resp.text)
                if len(fixed.split()) >= 25:
                    sec_path.write_text(f"% <<< SECTION_SLOT: {target_sid} >>>\n{fixed}\n% <<< END_SECTION_SLOT: {target_sid} >>>\n", encoding="utf-8")
            except Exception:
                continue
        _strip_dangling_refs_and_cites(project_dir, set(available_keys), valid_labels)
        comp = compile_latex(project_dir)
        report = check_project_conformance(project_dir, venue, comp.to_dict())

    emit("done", f"Finished ({comp.pages} pages, citations={bib_stats['total']}, conformance={'PASS' if report.passed else 'NEEDS_REVIEW'}).")

    return {
        "compile": comp.to_dict(),
        "conformance": report.to_dict(),
        "citations": bib_stats,
        "preview_mode": preview_mode,
    }
