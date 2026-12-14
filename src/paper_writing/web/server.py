"""Minimal-dependency HTTP server for the Academic Paper Writing Studio.

BYOK Security Guarantee:
- Per-request LLM credentials are read exclusively from HTTP headers
  (`X-LLM-Provider`, `X-LLM-API-Key`, `X-LLM-Base-URL`, `X-LLM-Model`).
- Credentials exist strictly in memory for the request lifetime and are NEVER
  written to session JSON files, project metadata, or logs.
"""
from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional
import urllib.parse
import uuid

from paper_writing.config import LLMConfig, Settings
from paper_writing.figures.image_gen import ImageGenConfig
from paper_writing.layout.venue import import_venue_template, list_venues, load_venue
from paper_writing.latex.watcher import LivePreviewManager
from paper_writing.llm.client import LLMClient, LLMError
from paper_writing.pipeline.agent import StudioAgent
from paper_writing.pipeline.workspace import export_project_zip

STATIC_DIR = Path(__file__).resolve().parent / "static"


class StudioState:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.agent = StudioAgent(settings)
        self.live_preview = LivePreviewManager()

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
