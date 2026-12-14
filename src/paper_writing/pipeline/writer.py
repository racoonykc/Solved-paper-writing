"""End-to-end parallel section drafting, citation grounding, figure preview, and conformance pipeline."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from paper_writing.citations.verifier import list_bib_keys, merge_references_into_bib, search_openalex
from paper_writing.figures.generator import render_bar_comparison
from paper_writing.figures.preview import AssetProvenance, write_provenance_report
from paper_writing.latex.compiler import compile_latex
from paper_writing.layout.budget import compute_section_budgets
from paper_writing.layout.conformance import check_project_conformance
from paper_writing.layout.venue import VenueTemplate
from paper_writing.llm.client import LLMClient, parse_json_object
from paper_writing.prompts.loader import load_prompt


ProgressCallback = Callable[[str, str], None]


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

    # Load normalized source materials
    mat_dir = project_dir / "materials"
    source_parts: List[str] = []
    for fname in ["draft.md", "source_summary.md", "notes.md"]:
        p = mat_dir / fname
        if p.exists():
            source_parts.append(p.read_text(encoding="utf-8", errors="ignore"))
    source_material = "\n\n".join(source_parts).strip() or "Write a clear methodological paper draft."

    budgets = compute_section_budgets(venue)

    # Stage 1: Narrative & Citation Outline (uses tier-routed `outline` model slot)
    emit("outline", f"Planning section-by-section narrative (tier={tier}, model={client.config.model_for_stage('outline', tier=tier)})...")
    outline_prompt = load_prompt(
        "outline",
        VENUE_SPEC=json.dumps(venue.summary_dict(), ensure_ascii=False, indent=2),
        SOURCE_MATERIAL=source_material[:12000],
    )
    outline_resp = client.complete(
        system="You are a senior conference paper architect. Return strictly valid JSON.",
        messages=[{"role": "user", "content": outline_prompt}],
        tier=tier,
        stage="outline",
        max_tokens=3000,
    )
    outline = parse_json_object(outline_resp.text) or {}
    (project_dir / "outline.json").write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")

    # Stage 2: Verified Citations via OpenAlex
    emit("citations", "Verifying real literature references via OpenAlex...")
    queries: List[str] = []
    for sec_plan in outline.values():
        if isinstance(sec_plan, dict):
            queries.extend(str(q) for q in (sec_plan.get("citation_queries") or [])[:4])
    if not queries:
        queries = [source_material.splitlines()[0][:100]]

    verified_refs = []
    for q in queries[:12]:
        try:
            verified_refs.extend(search_openalex(q, limit=4))
        except Exception:
            continue
    bib_stats = merge_references_into_bib(project_dir / "references.bib", verified_refs)
    available_keys = list_bib_keys(project_dir / "references.bib")
    emit("citations", f"Verified {bib_stats['total']} BibTeX entries.")

    # Stage 3: Optional Preview-Mode Figure Synthesis + Provenance Report
    provenance_items: List[AssetProvenance] = []
    if preview_mode:
        emit("figures", "Generating Preview Mode target chart and PROVENANCE.md...")
        fig_out = render_bar_comparison(
            project_dir / "figures" / "f01_preview_overview",
            venue,
            title="Preliminary Target Comparison (Preview)",
            ylabel="Score (%)",
            labels=["Baseline A", "Baseline B", "Ours (Target)"],
            values=[72.0, 79.5, 88.0],
            highlight_index=2,
            preview_watermark=True,
        )
        provenance_items.append(
            AssetProvenance(
                asset_id="Fig. 1",
                filename=Path(fig_out["pdf"]).name,
                kind="figure",
                status="PREVIEW_TARGET",
                note="Illustrative target chart generated under Preview Mode; replace with final measurements.",
            )
        )
        write_provenance_report(project_dir, provenance_items)

    # Stage 4: Parallel Section Drafting (uses tier-routed `section_draft` model slot)
    emit("drafting", f"Drafting sections in parallel (tier={tier}, model={client.config.model_for_stage('section_draft', tier=tier)})...")
    section_ids = [s["id"] for s in venue.sections]

    def _draft_one(sid: str) -> tuple[str, str]:
        b = budgets.get(sid, {"title": sid, "word_min": 180, "word_max": 350, "goal": ""})
        plan_obj = outline.get(sid, {})
        prompt = load_prompt(
            "draft_section",
            SECTION_ID=sid,
            SECTION_TITLE=b["title"],
            WORD_MIN=b["word_min"],
            WORD_MAX=b["word_max"],
            SECTION_GOAL=b["goal"],
            ASSIGNED_FLOATS=json.dumps(plan_obj.get("assigned_floats", []) if isinstance(plan_obj, dict) else []),
            AVAILABLE_CITE_KEYS=", ".join(available_keys[:60]) or "(none yet)",
            SECTION_PLAN=json.dumps(plan_obj, ensure_ascii=False, indent=2) + "\n\nSource excerpt:\n" + source_material[:6000],
        )
        resp = client.complete(
            system="You are an expert ICML/NeurIPS author writing crisp, verified LaTeX.",
            messages=[{"role": "user", "content": prompt}],
            tier=tier,
            stage="section_draft",
            max_tokens=3200,
        )
        tex = resp.text.strip()
        # Strip accidental markdown fences
        if tex.startswith("```"):
            tex = "\n".join(line for line in tex.splitlines() if not line.strip().startswith("```")).strip()
        return sid, tex

    with ThreadPoolExecutor(max_workers=min(4, max(1, len(section_ids)))) as pool:
        for sid, tex in pool.map(_draft_one, section_ids):
            sec_path = project_dir / "sections" / f"{sid}.tex"
            fenced = f"% <<< SECTION_SLOT: {sid} >>>\n{tex}\n% <<< END_SECTION_SLOT: {sid} >>>\n"
            sec_path.write_text(fenced, encoding="utf-8")

    # Stage 5: Sandboxed Compile + Conformance Audit
    emit("compile", "Compiling LaTeX with pdflatex + bibtex and auditing venue conformance...")
    comp = compile_latex(project_dir)
    report = check_project_conformance(project_dir, venue, comp.to_dict())
    emit("done", f"Finished ({comp.pages} pages, conformance={'PASS' if report.passed else 'NEEDS_REVIEW'}).")

    return {
        "compile": comp.to_dict(),
        "conformance": report.to_dict(),
        "citations": bib_stats,
        "preview_mode": preview_mode,
    }
