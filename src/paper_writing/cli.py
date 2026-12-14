"""Command-line interface for `I-have-sloved-paper-writing` (lazy imports for instant startup)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from paper_writing import __version__
from paper_writing.config import load_settings
from paper_writing.llm.client import LLMError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="paper-writing",
        description="End-to-end academic paper writing, citation verification, and LaTeX typesetting studio.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_serve = sub.add_parser("serve", help="Launch the interactive Web Studio UI.")
    s_serve.add_argument("--host", default=None)
    s_serve.add_argument("--port", type=int, default=None)

    s_init = sub.add_parser("init", help="Initialize a new LaTeX paper workspace from a venue template.")
    s_init.add_argument("project_name")
    s_init.add_argument("--venue", default="icml2026")
    s_init.add_argument("--title", default="Untitled Research Manuscript")
    s_init.add_argument("--source", default="", help="Optional draft file, ZIP, PDF, or GitHub URL to ingest.")

    s_write = sub.add_parser("write", help="Run the full writing, citation, and compilation pipeline.")
    s_write.add_argument("project_name")
    s_write.add_argument("--venue", default="icml2026")
    s_write.add_argument("--tier", choices=["balanced", "high", "pro"], default="balanced", help="3-tier mixed routing preset (default: balanced)")
    s_write.add_argument("--preview-mode", action="store_true")
    s_write.add_argument("--provider", default=None, help="anthropic | openai | claude-cli | codex-cli | gemini-cli")
    s_write.add_argument("--api-key", default=None)
    s_write.add_argument("--base-url", default=None)

    s_comp = sub.add_parser("compile", help="Compile a project with sandboxed pdflatex + bibtex and check conformance.")
    s_comp.add_argument("project_dir")
    s_comp.add_argument("--venue", default="icml2026")

    s_cite = sub.add_parser("verify-cites", help="Search OpenAlex/CrossRef/arXiv and merge verified BibTeX entries.")
    s_cite.add_argument("--bib", required=True)
    s_cite.add_argument("--query", action="append", required=True)
    s_cite.add_argument("--limit", type=int, default=4)

    s_imp = sub.add_parser("import-template", help="Import a community venue template from a PDF or LaTeX archive.")
    s_imp.add_argument("--source", required=True)
    s_imp.add_argument("--id", required=True)
    s_imp.add_argument("--name", default=None)

    sub.add_parser("list-templates", help="List available venue templates.")

    s_zip = sub.add_parser("export-zip", help="Export an Overleaf-ready ZIP bundle.")
    s_zip.add_argument("project_dir")

    s_dl = sub.add_parser("download-assets", help="Download optional visual asset pack (GitHub Release or Hugging Face Hub).")
    s_dl.add_argument("--repo", default=None, help="Optional Hugging Face dataset repo ID, e.g. racoonykc/paper-writing-assets")
    s_dl.add_argument("--url", default=None, help="Optional direct archive URL (defaults to official v0.1.0 release pack)")
    s_dl.add_argument("--filename", default="assets_pack.tar.gz")
    s_dl.add_argument("--revision", default="main")
    s_dl.add_argument("--hf-token", default=None)
    return p


def _run(args: argparse.Namespace) -> int:
    settings = load_settings()

    if args.cmd == "serve":
        from paper_writing.web.server import run_studio_server
        run_studio_server(
            settings,
            host=args.host or settings.studio_host,
            port=args.port or settings.studio_port,
        )
        return 0

    if args.cmd == "list-templates":
        from paper_writing.layout.venue import list_venues
        print(json.dumps([v.summary_dict() for v in list_venues(settings.templates_dir)], ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "import-template":
        from paper_writing.layout.venue import import_venue_template
        v = import_venue_template(Path(args.source), settings.templates_dir, args.id, display_name=args.name)
        print(json.dumps(v.summary_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "init":
        from paper_writing.ingest.bundle import ingest_into_materials
        from paper_writing.layout.venue import load_venue
        from paper_writing.pipeline.workspace import init_project_workspace
        venue = load_venue(settings.templates_dir, args.venue)
        proj = init_project_workspace(settings.projects_dir, args.project_name, venue, title=args.title)
        if args.source:
            ingest_into_materials(args.source, proj / "materials")
        print(f"Initialized project at {proj}")
        return 0

    if args.cmd == "compile":
        from paper_writing.latex.compiler import compile_latex
        from paper_writing.layout.conformance import check_project_conformance
        from paper_writing.layout.venue import load_venue
        venue = load_venue(settings.templates_dir, args.venue)
        proj = Path(args.project_dir).expanduser().resolve()
        comp = compile_latex(proj)
        conf = check_project_conformance(proj, venue, comp.to_dict())
        print(json.dumps({"compile": comp.to_dict(), "conformance": conf.to_dict()}, ensure_ascii=False, indent=2))
        return 0 if comp.ok else 1

    if args.cmd == "verify-cites":
        from paper_writing.citations.verifier import merge_references_into_bib, search_references
        refs = []
        for q in args.query:
            refs.extend(search_references(q, limit=args.limit))
        stats = merge_references_into_bib(Path(args.bib), refs)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "write":
        from paper_writing.layout.venue import load_venue
        from paper_writing.llm.client import LLMClient
        from paper_writing.pipeline.workspace import init_project_workspace
        from paper_writing.pipeline.writer import run_paper_pipeline
        venue = load_venue(settings.templates_dir, args.venue)
        llm_cfg = settings.llm.with_override(
            provider=args.provider,
            api_key=args.api_key,
            base_url=args.base_url,
            tier=args.tier,
        )
        # Validate credentials BEFORE creating any project folder on disk
        if llm_cfg.provider in ("anthropic", "openai", "openai-compatible", "openrouter", "deepseek", "gemini") and not llm_cfg.api_key:
            raise LLMError(f"Missing API key for {llm_cfg.provider!r} provider.")
        proj = settings.projects_dir / args.project_name
        if not proj.exists():
            proj = init_project_workspace(settings.projects_dir, args.project_name, venue)
        client = LLMClient(llm_cfg)
        out = run_paper_pipeline(
            proj,
            venue,
            client,
            tier=args.tier,
            preview_mode=args.preview_mode,
            on_progress=lambda stage, msg: print(f"[{stage}] {msg}", flush=True),
        )
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["compile"]["ok"] else 1

    if args.cmd == "export-zip":
        from paper_writing.pipeline.workspace import export_project_zip
        out = export_project_zip(Path(args.project_dir))
        print(f"Exported {out}")
        return 0

    if args.cmd == "download-assets":
        from paper_writing.figures.assets import download_asset_pack, inspect_local_assets
        assets_dir = settings.workspace_dir / "assets"
        res = download_asset_pack(
            assets_dir,
            repo_id=args.repo,
            url=args.url,
            filename=args.filename,
            revision=args.revision,
            hf_token=args.hf_token,
        )
        print(json.dumps({**res, "local_assets": inspect_local_assets(assets_dir)}, ensure_ascii=False, indent=2))
        return 0

    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except LLMError as exc:
        msg = str(exc)
        print(f"Error: {msg}", file=sys.stderr)
        if any(k in msg.lower() for k in ("missing api key", "http 401", "http 403", "unauthorized", "not found on path")):
            print(
                "Hint: Set LLM_API_KEY in .env, pass --api-key, or use a local subscription CLI "
                "(--provider claude-cli | codex-cli | gemini-cli). See docs/CONFIGURATION.md.",
                file=sys.stderr,
            )
        return 2
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
