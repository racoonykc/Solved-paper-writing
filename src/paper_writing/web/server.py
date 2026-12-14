"""Minimal-dependency HTTP server for the Academic Paper Writing Studio.

BYOK Security Guarantee:
- Per-request LLM credentials are read exclusively from HTTP headers
  (`X-LLM-Provider`, `X-LLM-API-Key`, `X-LLM-Base-URL`, `X-LLM-Model`).
- Credentials exist strictly in memory for the request lifetime and are NEVER
  written to session JSON files, project metadata, or logs.
"""
from __future__ import annotations

import base64
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict, List, Optional
import urllib.parse
import uuid

from paper_writing.config import LLMConfig, Settings
from paper_writing.figures.image_gen import ImageGenConfig
from paper_writing.ingest.bundle import ingest_into_materials
from paper_writing.layout.venue import import_venue_template, list_venues, load_venue
from paper_writing.latex.watcher import LivePreviewManager
from paper_writing.llm.client import LLMClient, LLMError
from paper_writing.pipeline.agent import StudioAgent
from paper_writing.pipeline.workspace import export_project_zip, init_project_workspace
from paper_writing.pipeline.writer import run_paper_pipeline

STATIC_DIR = Path(__file__).resolve().parent / "static"


class StudioState:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.agent = StudioAgent(settings)
        self.live_preview = LivePreviewManager()
        self._jobs_lock = threading.Lock()
        self.jobs: Dict[str, Dict[str, Any]] = {}

    def start_async_pipeline(
        self,
        *,
        project_name: str,
        venue_id: str,
        llm_cfg: LLMConfig,
        tier: str = "balanced",
        preview_mode: bool = False,
    ) -> Dict[str, Any]:
        """Launch a non-blocking background writing job (credentials live strictly in RAM)."""
        jid = f"job_{uuid.uuid4().hex[:8]}"
        job_rec: Dict[str, Any] = {
            "job_id": jid,
            "project": project_name,
            "venue_id": venue_id,
            "tier": tier,
            "status": "running",
            "events": [],
            "result": None,
            "error": None,
            "started_at": time.strftime("%H:%M:%S"),
        }
        with self._jobs_lock:
            self.jobs[jid] = job_rec

        def _worker() -> None:
            try:
                venue = load_venue(self.settings.templates_dir, venue_id)
                proj = self.settings.projects_dir / project_name
                if not proj.exists():
                    proj = init_project_workspace(self.settings.projects_dir, project_name, venue)
                client = LLMClient(llm_cfg)

                def _cb(stage: str, msg: str) -> None:
                    with self._jobs_lock:
                        job_rec["events"].append({"stage": stage, "msg": msg, "ts": time.strftime("%H:%M:%S")})

                res = run_paper_pipeline(proj, venue, client, tier=tier, preview_mode=preview_mode, on_progress=_cb)
                with self._jobs_lock:
                    job_rec["result"] = res
                    job_rec["status"] = "completed"
            except Exception as exc:
                with self._jobs_lock:
                    job_rec["error"] = str(exc)
                    job_rec["status"] = "failed"

        threading.Thread(target=_worker, daemon=True).start()
        return job_rec

    def session_path(self, chat_id: str) -> Path:
        safe = re.sub(r"[^a-zA-Z0-9_\-]", "", chat_id) or "default"
        return self.settings.sessions_dir / f"{safe}.json"

    def list_sessions(self) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for p in sorted(self.settings.sessions_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                items.append({
                    "chat_id": data.get("chat_id", p.stem),
                    "title": data.get("title", "New Paper Session"),
                    "venue_id": data.get("venue_id", "icml2026"),
                    "project": data.get("active_project"),
                    "updated_at": data.get("updated_at", ""),
                })
            except Exception:
                continue
        return items

    def load_or_create_session(self, chat_id: Optional[str] = None) -> Dict[str, Any]:
        cid = re.sub(r"[^a-zA-Z0-9_\-]", "", chat_id or "") or f"chat_{uuid.uuid4().hex[:8]}"
        path = self.session_path(cid)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        data = {
            "chat_id": cid,
            "title": "New Paper Session",
            "venue_id": "icml2026",
            "active_project": None,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "messages": [],
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def save_session(self, data: Dict[str, Any]) -> None:
        data["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        path = self.session_path(str(data.get("chat_id") or "default"))
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _extract_byok_config(headers: Any, base_cfg: LLMConfig) -> LLMConfig:
    return base_cfg.with_override(
        provider=headers.get("X-LLM-Provider"),
        api_key=headers.get("X-LLM-API-Key"),
        base_url=headers.get("X-LLM-Base-URL"),
        tier=headers.get("X-LLM-Tier"),
        model=headers.get("X-LLM-Model"),
        model_pro=headers.get("X-LLM-Model-Pro"),
        model_balanced=headers.get("X-LLM-Model-Balanced"),
        model_eco=headers.get("X-LLM-Model-Eco"),
    )


def _extract_image_gen_config(headers: Any) -> ImageGenConfig:
    """Read optional BYOK text-to-image headers strictly into RAM (never persisted)."""
    return ImageGenConfig(
        provider=(headers.get("X-IMG-Provider") or "").strip().lower(),
        api_key=(headers.get("X-IMG-API-Key") or "").strip(),
        base_url=(headers.get("X-IMG-Base-URL") or "").strip(),
        model=(headers.get("X-IMG-Model") or "gpt-image-1").strip(),
    )


def create_server(settings: Settings, *, host: str = "127.0.0.1", port: int = 8816) -> ThreadingHTTPServer:
    state = StudioState(settings)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return  # Keep stdout clean; never log request headers or keys

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, download_name: Optional[str] = None) -> None:
            if not path.exists() or not path.is_file():
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            data = path.read_bytes()
            ctype, _ = mimetypes.guess_type(str(path))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            if download_name:
                self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> Dict[str, Any]:
            n = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(n) if n > 0 else b"{}"
            return json.loads(raw.decode("utf-8", errors="replace")) if raw else {}

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path in ("/", "/studio"):
                self._send_file(STATIC_DIR / "index.html")
                return
            if path.startswith("/static/"):
                rel = path[len("/static/") :]
                target = (STATIC_DIR / rel).resolve()
                if STATIC_DIR.resolve() not in target.parents:
                    self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
                    return
                self._send_file(target)
                return

            if path == "/api/health":
                self._send_json({"ok": True, **state.settings.to_public_dict()})
                return

            if path == "/api/templates":
                self._send_json({"templates": [v.summary_dict() for v in list_venues(state.settings.templates_dir)]})
                return

            if path == "/api/sessions":
                self._send_json({"sessions": state.list_sessions()})
                return

            m_sess = re.match(r"^/api/sessions/([A-Za-z0-9_\-]+)$", path)
            if m_sess:
                self._send_json(state.load_or_create_session(m_sess.group(1)))
                return

            m_live = re.match(r"^/api/projects/([A-Za-z0-9_\-]+)/live-preview$", path)
            if m_live:
                proj = state.settings.projects_dir / m_live.group(1)
                if not proj.exists():
                    self._send_json({"ok": False, "error": "Project not found"}, HTTPStatus.NOT_FOUND)
                    return
                snap = state.live_preview.refresh_if_changed(proj)
                page_urls = [
                    f"/api/projects/{proj.name}/live-file/build_pages/{Path(p).name}"
                    for p in (snap.get("page_pngs") or [])
                ]
                self._send_json({
                    "ok": snap.get("ok", False),
                    "pages": snap.get("pages", 0),
                    "page_urls": page_urls,
                    "pdf_url": f"/api/projects/{proj.name}/live-file/main.pdf" if snap.get("pdf_path") else None,
                    "updated_at": snap.get("updated_at"),
                    "errors": snap.get("errors", []),
                })
                return

            m_sources = re.match(r"^/api/projects/([A-Za-z0-9_\-]+)/sources$", path)
            if m_sources:
                proj = state.settings.projects_dir / m_sources.group(1)
                if not proj.exists():
                    self._send_json({"files": []})
                    return
                files: List[Dict[str, str]] = []
                for pat in ["PROVENANCE.md", "main.tex", "references.bib", "sections/*.tex", "floats/*.tex"]:
                    for f in sorted(proj.glob(pat)):
                        if f.is_file():
                            files.append({
                                "path": str(f.relative_to(proj)),
                                "content": f.read_text(encoding="utf-8", errors="ignore")[:30000],
                            })
                self._send_json({"files": files})
                return

            m_zip = re.match(r"^/api/projects/([A-Za-z0-9_\-]+)/export\.zip$", path)
            if m_zip:
                proj = state.settings.projects_dir / m_zip.group(1)
                if not proj.exists():
                    self._send_json({"error": "Project not found"}, HTTPStatus.NOT_FOUND)
                    return
                out_zip = export_project_zip(proj, state.settings.cache_dir / f"{proj.name}.zip")
                self._send_file(out_zip, download_name=f"{proj.name}.zip")
                return

            m_lfile = re.match(r"^/api/projects/([A-Za-z0-9_\-]+)/live-file/(.+)$", path)
            if m_lfile:
                proj = (state.settings.projects_dir / m_lfile.group(1) / "_live_build").resolve()
                target = (proj / m_lfile.group(2)).resolve()
                if proj not in target.parents and target != proj:
                    self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
                    return
                self._send_file(target)
                return

            m_figs = re.match(r"^/api/projects/([A-Za-z0-9_\-]+)/figures$", path)
            if m_figs:
                proj = state.settings.projects_dir / m_figs.group(1)
                reg_p = proj / "figures_registry.json"
                items: List[Dict[str, Any]] = []
                if reg_p.exists():
                    reg = json.loads(reg_p.read_text(encoding="utf-8", errors="ignore"))
                    for fid, meta in (reg.get("figures") or {}).items():
                        png = Path(str(meta.get("png_path") or ""))
                        items.append({
                            "fig_id": fid,
                            "title": meta.get("title", fid),
                            "provenance": meta.get("provenance", "REAL"),
                            "thumb_url": f"/api/projects/{proj.name}/figure/{png.name}" if png.exists() else None,
                        })
                self._send_json({"figures": items})
                return

            m_figf = re.match(r"^/api/projects/([A-Za-z0-9_\-]+)/figure/([A-Za-z0-9_.\-]+)$", path)
            if m_figf:
                fig_root = (state.settings.projects_dir / m_figf.group(1) / "figures").resolve()
                target = (fig_root / m_figf.group(2)).resolve()
                if fig_root not in target.parents:
                    self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
                    return
                self._send_file(target)
                return

            m_job = re.match(r"^/api/jobs/([A-Za-z0-9_\-]+)$", path)
            if m_job:
                with state._jobs_lock:
                    rec = state.jobs.get(m_job.group(1))
                if not rec:
                    self._send_json({"error": "Job not found"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json(rec)
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/llm/test":
                cfg = _extract_byok_config(self.headers, state.settings.llm)
                try:
                    res = LLMClient(cfg).test_connection()
                    self._send_json(res)
                except LLMError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/sessions":
                body = self._read_json_body()
                sess = state.load_or_create_session(body.get("chat_id"))
                if body.get("venue_id"):
                    sess["venue_id"] = str(body["venue_id"])
                    state.save_session(sess)
                self._send_json(sess)
                return

            if path == "/api/chat":
                body = self._read_json_body()
                sess = state.load_or_create_session(body.get("chat_id"))
                text = str(body.get("message") or "").strip()
                venue_id = str(body.get("venue_id") or sess.get("venue_id") or "icml2026")
                if not text:
                    self._send_json({"error": "Empty message"}, HTTPStatus.BAD_REQUEST)
                    return

                if len(sess["messages"]) == 0:
                    sess["title"] = text[:42]
                sess["venue_id"] = venue_id
                sess["messages"].append({"role": "user", "text": text, "ts": time.strftime("%H:%M:%S")})
                state.save_session(sess)

                # Extract BYOK credentials strictly in RAM; never save to session
                llm_cfg = _extract_byok_config(self.headers, state.settings.llm)
                img_cfg = _extract_image_gen_config(self.headers)
                turn = state.agent.handle_turn(
                    user_message=text,
                    history=sess["messages"][:-1],
                    active_venue_id=venue_id,
                    active_project=sess.get("active_project"),
                    llm_config=llm_cfg,
                )
                turn["image_gen_enabled"] = img_cfg.enabled
                sess["active_project"] = turn.get("active_project")
                sess["venue_id"] = turn.get("active_venue_id") or venue_id
                assistant_msg = {
                    "role": "assistant",
                    "text": turn.get("reply", ""),
                    "thinking": turn.get("thinking", ""),
                    "tool_events": turn.get("tool_events", []),
                    "widgets": turn.get("widgets", []),
                    "ts": time.strftime("%H:%M:%S"),
                }
                sess["messages"].append(assistant_msg)
                state.save_session(sess)
                self._send_json({"session": sess, "turn": assistant_msg})
                return

            if path == "/api/templates/import":
                body = self._read_json_body()
                try:
                    v = import_venue_template(
                        Path(str(body.get("source_path") or "")),
                        state.settings.templates_dir,
                        str(body.get("venue_id") or "custom_venue"),
                        display_name=body.get("name"),
                    )
                    self._send_json({"ok": True, "template": v.summary_dict()})
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            m_up = re.match(r"^/api/sessions/([A-Za-z0-9_\-]+)/upload$", path)
            if m_up:
                body = self._read_json_body()
                sess = state.load_or_create_session(m_up.group(1))
                fname = re.sub(r"[^A-Za-z0-9_.\-]", "_", str(body.get("filename") or "upload.bin"))
                raw_b64 = str(body.get("content_b64") or "")
                if not raw_b64:
                    self._send_json({"ok": False, "error": "Missing content_b64"}, HTTPStatus.BAD_REQUEST)
                    return
                raw_bytes = base64.b64decode(raw_b64)
                pname = sess.get("active_project") or f"paper_{sess['chat_id']}"
                proj = state.settings.projects_dir / pname
                if not proj.exists():
                    venue = load_venue(state.settings.templates_dir, sess.get("venue_id") or "icml2026")
                    proj = init_project_workspace(state.settings.projects_dir, pname, venue)
                    sess["active_project"] = proj.name
                dst = proj / "materials" / fname
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(raw_bytes)
                info = ingest_into_materials(str(dst), proj / "materials")
                state.save_session(sess)
                self._send_json({"ok": True, "project": proj.name, "filename": fname, **info})
                return

            m_async = re.match(r"^/api/projects/([A-Za-z0-9_\-]+)/run-async$", path)
            if m_async:
                body = self._read_json_body()
                llm_cfg = _extract_byok_config(self.headers, state.settings.llm)
                rec = state.start_async_pipeline(
                    project_name=m_async.group(1),
                    venue_id=str(body.get("venue_id") or "icml2026"),
                    llm_cfg=llm_cfg,
                    tier=str(body.get("tier") or llm_cfg.default_tier or "balanced"),
                    preview_mode=bool(body.get("preview_mode", False)),
                )
                self._send_json({"ok": True, "job": rec}, HTTPStatus.ACCEPTED)
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    return ThreadingHTTPServer((host, port), Handler)


def run_studio_server(settings: Settings, *, host: str = "127.0.0.1", port: int = 8816) -> None:
    srv = create_server(settings, host=host, port=port)
    print(f"Paper Writing Studio listening on http://{host}:{port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
