"""High-level conversational Studio agent orchestrating workspaces, tools, and layout gates."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from paper_writing.citations.verifier import merge_references_into_bib, search_references
from paper_writing.config import LLMConfig, Settings
from paper_writing.ingest.bundle import ingest_into_materials
from paper_writing.latex.compiler import compile_latex
from paper_writing.layout.gates import evaluate_template_switch
from paper_writing.layout.venue import import_venue_template, load_venue
from paper_writing.llm.client import LLMClient, LLMError, parse_json_object
from paper_writing.pipeline.workspace import init_project_workspace
from paper_writing.pipeline.writer import run_paper_pipeline
from paper_writing.prompts.loader import load_prompt


class StudioAgent:
    """Stateless per-turn orchestrator. Credentials are supplied in-memory and never persisted."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def handle_turn(
        self,
        *,
        user_message: str,
        history: List[Dict[str, Any]],
        active_venue_id: str,
        active_project: Optional[str],
        llm_config: LLMConfig,
    ) -> Dict[str, Any]:
        venue = load_venue(self.settings.templates_dir, active_venue_id)
        system_prompt = load_prompt(
            "concierge",
            VENUE_SUMMARY=json.dumps(venue.summary_dict(), ensure_ascii=False, indent=2),
        )

        # Build compact message window
        msgs: List[Dict[str, str]] = []
        for item in history[-10:]:
            role = item.get("role")
            if role in ("user", "assistant"):
                msgs.append({"role": role, "content": str(item.get("text") or "")[:2500]})
        ctx_prefix = f"[Context: venue={venue.id}, active_project={active_project or 'none'}]\n"
        msgs.append({"role": "user", "content": ctx_prefix + user_message})

        client = LLMClient(llm_config)
        try:
            resp = client.complete(
                system=system_prompt,
                messages=msgs,
                tier=llm_config.default_tier,
                stage="orchestrator",
                max_tokens=2048,
            )
        except LLMError as exc:
            return {
                "thinking": "",
                "reply": f"LLM call could not complete: {exc}",
                "tool_events": [],
                "widgets": [],
                "active_project": active_project,
                "active_venue_id": venue.id,
            }

        parsed = parse_json_object(resp.text)
        if not parsed:
            return {
                "thinking": resp.thinking,
                "reply": resp.text,
                "tool_events": [],
                "widgets": [],
                "active_project": active_project,
                "active_venue_id": venue.id,
            }

        thinking = str(parsed.get("thinking") or resp.thinking or "").strip()
        reply = str(parsed.get("reply") or "").strip()
        widgets = list(parsed.get("widgets") or [])
        tool_events: List[Dict[str, Any]] = []

        for call in parsed.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue
            op = str(call.get("op") or "").strip()
            args = call.get("args") if isinstance(call.get("args"), dict) else {}
            ev, active_project, active_venue_id, extra_widget = self._execute_tool(
                op=op,
                args=args,
                active_project=active_project,
                active_venue_id=active_venue_id,
                client=client,
            )
            tool_events.append(ev)
            if extra_widget:
                widgets.append(extra_widget)

        return {
            "thinking": thinking,
            "reply": reply,
            "tool_events": tool_events,
            "widgets": widgets,
            "active_project": active_project,
            "active_venue_id": active_venue_id,
        }

    def _execute_tool(
        self,
        *,
        op: str,
        args: Dict[str, Any],
        active_project: Optional[str],
        active_venue_id: str,
        client: LLMClient,
    ) -> tuple[Dict[str, Any], Optional[str], str, Optional[Dict[str, Any]]]:
        try:
            if op == "init_workspace":
                vid = str(args.get("venue_id") or active_venue_id)
                venue = load_venue(self.settings.templates_dir, vid)
                pname = str(args.get("project_name") or active_project or "untitled_paper")
                proj = init_project_workspace(
                    self.settings.projects_dir,
                    pname,
                    venue,
                    title=str(args.get("title") or "Untitled Research Manuscript"),
                    draft_text=str(args.get("draft_text") or ""),
                )
                return {"op": op, "ok": True, "project": proj.name, "venue_id": venue.id}, proj.name, venue.id, None

            if op == "ingest_source":
                pname = str(args.get("project_name") or active_project or "ingested_paper")
                proj = self.settings.projects_dir / pname
                if not proj.exists():
                    venue = load_venue(self.settings.templates_dir, active_venue_id)
                    proj = init_project_workspace(self.settings.projects_dir, pname, venue)
                info = ingest_into_materials(str(args.get("source") or ""), proj / "materials")
                return {"op": op, "ok": True, **info}, proj.name, active_venue_id, None

            if op == "verify_citations":
                pname = str(args.get("project_name") or active_project or "")
                proj = self.settings.projects_dir / pname
                refs = []
                for q in (args.get("queries") or [])[:8]:
                    refs.extend(search_references(str(q), limit=4))
                stats = merge_references_into_bib(proj / "references.bib", refs)
                return {"op": op, "ok": True, **stats}, active_project, active_venue_id, None

            if op == "compile_project":
                pname = str(args.get("project_name") or active_project or "")
                proj = self.settings.projects_dir / pname
                res = compile_latex(proj)
                return {"op": op, "ok": res.ok, "pages": res.pages, "errors": res.errors[:3]}, active_project, active_venue_id, None

            if op == "run_writing_pipeline":
                pname = str(args.get("project_name") or active_project or "")
                proj = self.settings.projects_dir / pname
                venue = load_venue(self.settings.templates_dir, active_venue_id)
                out = run_paper_pipeline(
                    proj,
                    venue,
                    client,
                    tier=str(args.get("tier") or client.config.default_tier or "balanced"),
                    preview_mode=bool(args.get("preview_mode", False)),
                )
                return {"op": op, "ok": out["compile"]["ok"], "pages": out["compile"]["pages"]}, active_project, active_venue_id, None

            if op == "import_template":
                imported = import_venue_template(
                    Path(str(args.get("source_path") or "")),
                    self.settings.templates_dir,
                    str(args.get("venue_id") or "custom_venue"),
                )
                return {"op": op, "ok": True, "venue": imported.summary_dict()}, active_project, imported.id, None

            if op == "switch_template":
                curr = load_venue(self.settings.templates_dir, active_venue_id)
                target = load_venue(self.settings.templates_dir, str(args.get("target_venue_id") or active_venue_id))
                gate = evaluate_template_switch(curr, target)
                if gate.requires_confirmation and not bool(args.get("confirmed", False)):
                    widget = {
                        "type": "choices",
                        "title": f"Layout Change Gate: {gate.summary}",
                        "options": gate.options,
                    }
                    return {"op": op, "ok": True, "gated": True, "summary": gate.summary}, active_project, active_venue_id, widget
                return {"op": op, "ok": True, "switched_to": target.id}, active_project, target.id, None

            return {"op": op, "ok": False, "error": f"Unknown tool op: {op}"}, active_project, active_venue_id, None
        except Exception as exc:
            return {"op": op, "ok": False, "error": str(exc)}, active_project, active_venue_id, None
