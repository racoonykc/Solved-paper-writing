"""End-to-end smoke tests for I-have-sloved-paper-writing."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import threading
import urllib.request
import zipfile

import pytest

from paper_writing.citations.verifier import VerifiedReference, list_bib_keys, merge_references_into_bib, search_local_sqlite
from paper_writing.config import LLMConfig, Settings
from paper_writing.figures.assets import inspect_local_assets
from paper_writing.figures.generator import render_bar_comparison
from paper_writing.figures.image_gen import ImageGenClient, ImageGenConfig
from paper_writing.figures.preview import AssetProvenance, write_provenance_report
from paper_writing.latex.compiler import compile_latex
from paper_writing.layout.budget import compute_section_budgets
from paper_writing.layout.conformance import check_project_conformance
from paper_writing.layout.gates import evaluate_template_switch
from paper_writing.layout.venue import VenueTemplate, list_venues, load_venue
from paper_writing.llm.client import redact_secrets
from paper_writing.pipeline.workspace import export_project_zip, init_project_workspace
from paper_writing.pipeline.writer import (
    _escape_latex_caption,
    _load_deduplicated_source,
    _normalize_figure_section,
    _sanitize_section_latex,
    _strip_dangling_refs_and_cites,
)
from paper_writing.web.server import _extract_image_gen_config, create_server


REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"


def test_icml_venue_loading_and_budget() -> None:
    venues = list_venues(TEMPLATES_DIR)
    assert any(v.id == "icml2026" for v in venues)
    icml = load_venue(TEMPLATES_DIR, "icml2026")
    assert icml.columns == 2
    assert icml.body_page_limit == 8
    budgets = compute_section_budgets(icml)
    assert "00_abstract" in budgets
    assert budgets["02_related_work"]["citation_target"] >= 20


def test_layout_change_gate_triggers_on_column_or_page_change() -> None:
    icml = load_venue(TEMPLATES_DIR, "icml2026")
    single_10p = VenueTemplate(
        id="preprint_10p",
        name="Preprint 10p",
        description="Single-column 10p",
        root_dir=icml.root_dir,
        raw={"document": {"columns": 1, "body_page_limit": 10}},
    )
    gate = evaluate_template_switch(icml, single_10p)
    assert gate.requires_confirmation is True
    assert gate.column_changed is True
    assert gate.page_limit_changed is True

    same_gate = evaluate_template_switch(icml, icml)
    assert same_gate.requires_confirmation is False


def test_secret_redaction_and_byok_override() -> None:
    leaked = "Error with sk-ant-api03-1234567890abcdef and Bearer sk-proj-99999999999999"
    clean = redact_secrets(leaked)
    assert "1234567890" not in clean
    assert "9999999999" not in clean
    assert "[REDACTED]" in clean

    base = LLMConfig(provider="anthropic", api_key="")
    ephemeral = base.with_override(provider="openai", api_key="sk-ephemeral-test-12345678")
    assert base.api_key == ""
    assert ephemeral.provider == "openai"
    assert ephemeral.api_key == "sk-ephemeral-test-12345678"


@pytest.mark.skipif(not shutil.which("pdflatex"), reason="pdflatex not installed locally (use Docker)")
def test_workspace_figure_compile_conformance_and_zip(tmp_path: Path) -> None:
    icml = load_venue(TEMPLATES_DIR, "icml2026")
    proj = init_project_workspace(
        tmp_path / "projects",
        "demo_smoke",
        icml,
        title="Smoke Test Paper for Venue Conformance",
        draft_text="Sample notes.",
    )
    # Add a verified BibTeX entry and cite it in Introduction
    ref = VerifiedReference(
        cite_key="vaswani2017attention",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani", "Noam Shazeer"],
        year=2017,
        venue="NeurIPS",
    )
    stats = merge_references_into_bib(proj / "references.bib", [ref])
    assert stats["total"] == 1
    assert "vaswani2017attention" in list_bib_keys(proj / "references.bib")

    # Generate a real vector chart + provenance report
    fig_out = render_bar_comparison(
        proj / "figures" / "f01_demo",
        icml,
        title="Demo Throughput",
        ylabel="Tokens/s",
        labels=["Base", "Ours"],
        values=[42.0, 98.5],
        highlight_index=1,
    )
    assert Path(fig_out["pdf"]).exists()
    prov = write_provenance_report(
        proj,
        [AssetProvenance("Fig. 1", "f01_demo.pdf", "figure", "REAL", "Smoke test chart")],
    )
    assert prov.exists()

    # Write clean abstract + intro + all sections with enough words so conformance passes strictly
    (proj / "sections" / "00_abstract.tex").write_text(
        "\\begin{abstract}\nWe present \\textbf{SmokeMethod}, a clean verification test for conference typesetting and reproducible layouts.\n\\end{abstract}\n",
        encoding="utf-8",
    )
    (proj / "sections" / "01_intro.tex").write_text(
        "\\section{Introduction}\\label{sec:intro}\nTransformers drive modern models~\\cite{vaswani2017attention} across scientific benchmarks.\n"
        "\\begin{itemize}\n\\item Diagnosis of typesetting failures.\n\\item Method for venue-calibrated generation.\n\\item Empirical verification across suites.\n\\end{itemize}\n",
        encoding="utf-8",
    )
    for sid, heading in [
        ("02_related_work", "Related Work"),
        ("03_method", "Method"),
        ("04_experiments", "Experiments"),
        ("05_conclusion", "Conclusion"),
    ]:
        (proj / "sections" / f"{sid}.tex").write_text(
            f"\\section{{{heading}}}\\label{{sec:{sid}}}\nThis section provides sufficient concrete technical discussion to verify layout conformance cleanly.\n",
            encoding="utf-8",
        )

    comp = compile_latex(proj)
    assert comp.ok, f"LaTeX compile failed: {comp.errors}"
    assert comp.pages >= 1
    assert not comp.undefined_citations

    report = check_project_conformance(proj, icml, comp.to_dict())
    assert report.passed, f"Conformance failed: {report.issues}"

    zpath = export_project_zip(proj)
    assert zpath.exists() and zpath.stat().st_size > 1000
    with zipfile.ZipFile(zpath) as zf:
        names = set(zf.namelist())
    assert "main.tex" in names
    assert "project.json" not in names
    assert not any(n.startswith("materials/") for n in names)


def test_latex_sanitization_dedup_and_img_headers(tmp_path: Path) -> None:
    wrapped = '{"latex": "\\\\section*{Impact Statement}\\n\\nThis work helps researchers."}'
    cleaned = _sanitize_section_latex("06_impact", wrapped)
    assert cleaned == "This work helps researchers."

    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "draft.md").write_text("Original draft", encoding="utf-8")
    (mat / "source_summary.md").write_text("Summary containing Original draft", encoding="utf-8")
    assert _load_deduplicated_source(mat) == "Summary containing Original draft"

    img_cfg = _extract_image_gen_config({"X-IMG-Provider": "openai", "X-IMG-API-Key": "sk-test-1234567890", "X-IMG-Model": "gpt-image-1"})
    assert img_cfg.enabled is True
    assert img_cfg.provider == "openai"

    # Verify dangling \eqref{} is scrubbed cleanly (zero (??) in PDF)
    sec_dir = tmp_path / "proj" / "sections"
    sec_dir.mkdir(parents=True)
    sec_f = sec_dir / "03_method.tex"
    sec_f.write_text("From Eq.~\\eqref{eq:missing} and Eq.~\\eqref{eq:real} we get convergence.", encoding="utf-8")
    _strip_dangling_refs_and_cites(tmp_path / "proj", set(), {"eq:real"})
    out_tex = sec_f.read_text(encoding="utf-8")
    assert "eq:missing" not in out_tex
    assert "\\eqref{eq:real}" in out_tex

    # Verify corporate author bracing in BibTeX
    corp_ref = VerifiedReference(
        cite_key="latent2026demo",
        title="Demo Paper",
        authors=["Latent Labs Team", "Jane Doe"],
        year=2026,
        venue="ICML",
    )
    bib = corp_ref.to_bibtex()
    assert "{Latent Labs Team} and Jane Doe" in bib

    # Verify Unicode diacritic folding & > / < LaTeX escaping in BibTeX + caption escaping + \% word count
    from paper_writing.citations.verifier import _make_cite_key
    from paper_writing.layout.conformance import _strip_latex_commands
    assert _make_cite_key(["J. Pablo Muñoz"], 2025, "Low-Rank KV Compression") == "munoz2025low"
    gt_ref = VerifiedReference(
        cite_key="zhong2024achieving",
        title="Achieving >97% on GSM8K",
        authors=["Q. Zhong"],
        year=2024,
        venue="arXiv preprint",
    )
    assert r"\textgreater{}" in gt_ref.to_bibtex()

    cap = _escape_latex_caption("Speedup 2.34× with 0.0% drop (#4874CB, temp > 1.2) — A & B_1")
    assert r"\%" in cap and r"\#" in cap and r"\&" in cap and r"\_" in cap and r"\textgreater{}" in cap
    assert len(_strip_latex_commands(r"Memory rises by +3.1\% versus +18.4\% across benchmarks.").split()) >= 8

    valid_secs = ["00_abstract", "01_intro", "02_related_work", "03_method", "04_experiments", "05_conclusion", "06_impact"]
    assert _normalize_figure_section("03_results", valid_secs, 1) == "04_experiments"
    assert _normalize_figure_section("unknown_slot", valid_secs, 1) == "01_intro"
    assert _normalize_figure_section("01_intro", valid_secs, 1) == "01_intro"


def test_web_studio_server_zero_key_storage(tmp_path: Path) -> None:
    settings = Settings(workspace_dir=tmp_path / "ws", templates_dir=TEMPLATES_DIR)
    srv = create_server(settings, host="127.0.0.1", port=0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
            health = json.loads(r.read().decode("utf-8"))
        assert health["ok"] is True
        assert health["has_server_key"] is False

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/templates", timeout=5) as r:
            tpls = json.loads(r.read().decode("utf-8"))
        assert len(tpls["templates"]) == 1
        assert tpls["templates"][0]["id"] == "icml2026"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
            html = r.read().decode("utf-8")
        assert "API &amp; Subscription Account Settings" in html
        assert "codex-cli" in html and "gemini-cli" in html
        assert "cfg-img-provider" in html

        # Test file upload endpoint (must not fail with SameFileError)
        import base64
        up_payload = json.dumps({
            "filename": "notes.md",
            "content_b64": base64.b64encode(b"# Sample Notes\nAccuracy 95.2%.\n").decode("ascii"),
        }).encode("utf-8")
        up_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/sessions/test_up/upload",
            data=up_payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(up_req, timeout=5) as r:
            up_res = json.loads(r.read().decode("utf-8"))
        assert up_res["ok"] is True
        assert up_res["filename"] == "notes.md"
    finally:
        srv.shutdown()
        srv.server_close()


def test_three_tier_mixed_stage_routing_and_cli_defaults() -> None:
    cfg = LLMConfig(provider="anthropic", default_tier="balanced")
    assert cfg.model_for_stage("outline", tier="balanced") == "claude-sonnet-4-6"
    assert cfg.model_for_stage("section_draft", tier="balanced") == "claude-haiku-4-5"
    assert cfg.model_for_stage("architecture_figure", tier="high") == "claude-opus-4-6"
    assert cfg.model_for_stage("section_draft", tier="high") == "claude-sonnet-4-6"
    assert cfg.model_for_stage("section_draft", tier="pro") == "claude-opus-4-6"

    codex = cfg.with_override(provider="codex-cli")
    assert codex.model_for_stage("outline", tier="high") == "gpt-5"
    gem = cfg.with_override(provider="gemini-cli")
    assert gem.model_for_stage("outline", tier="balanced") == "gemini-2.5-flash"


def test_optional_image_gen_fallback_and_assets_check(tmp_path: Path) -> None:
    client = ImageGenClient(ImageGenConfig())
    res = client.generate("robot arm diagram", tmp_path / "img.png")
    assert res["ok"] is False
    assert res["fallback"] == "vector_only"
    assert inspect_local_assets(tmp_path / "missing_assets")["installed"] is False
    assert search_local_sqlite("transformer", tmp_path / "missing.db") == []

