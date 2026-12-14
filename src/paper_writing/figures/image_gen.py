"""Optional BYOK text-to-image client (OpenAI / OpenAI-compatible / Gemini Imagen).

If no image-generation API key is configured, the figure pipeline gracefully falls back
to pure vector rendering (Matplotlib / SVG / TikZ) plus user-uploaded screenshots.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, Optional
import urllib.error
import urllib.request

from paper_writing.llm.client import redact_secrets


@dataclass
class ImageGenConfig:
    """In-memory BYOK image generation credentials. Never persisted to disk."""

    provider: str = ""          # "" (disabled) | openai | gemini
    api_key: str = ""
    base_url: str = ""
    model: str = "gpt-image-1"
    timeout_s: int = 120

    @property
    def enabled(self) -> bool:
        return bool(self.provider.strip() and self.api_key.strip())

    def with_override(
        self,
        *,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> "ImageGenConfig":
        return ImageGenConfig(
            provider=(provider if provider else self.provider).strip().lower(),
            api_key=(api_key if api_key else self.api_key).strip(),
            base_url=(base_url if base_url else self.base_url).strip(),
            model=(model if model else self.model).strip(),
            timeout_s=self.timeout_s,
        )


class ImageGenError(RuntimeError):
    """Sanitized image generation error guaranteed never to expose API keys."""


class ImageGenClient:
    """BYOK client for generating illustrative figure panels when enabled."""

    def __init__(self, config: ImageGenConfig) -> None:
        self.config = config

    def generate(self, prompt: str, out_path: Path, *, size: str = "1024x1024") -> Dict[str, Any]:
        if not self.config.enabled:
            return {
                "ok": False,
                "fallback": "vector_only",
                "reason": "No image-generation API key configured; using pure vector mode.",
            }
        provider = self.config.provider.lower()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if provider in ("openai", "openai-compatible"):
            return self._call_openai_image(prompt, out_path, size)
        if provider in ("gemini", "imagen"):
            return self._call_gemini_imagen(prompt, out_path)
        raise ImageGenError(f"Unsupported image-gen provider: {provider!r}. Use `openai` or `gemini`.")

    def _call_openai_image(self, prompt: str, out_path: Path, size: str) -> Dict[str, Any]:
        base = (self.config.base_url or "https://api.openai.com/v1").rstrip("/")
        url = base if base.endswith("/images/generations") else f"{base}/images/generations"
        payload = {
            "model": self.config.model or "gpt-image-1",
            "prompt": prompt,
            "size": size,
            "response_format": "b64_json",
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "paper-writing/0.1",
                "Authorization": f"Bearer {self.config.api_key}",
            },
            method="POST",
        )
        data = self._send(req)
        items = data.get("data") or []
        if not items or not items[0].get("b64_json"):
            raise ImageGenError("Image API returned no b64_json payload.")
        out_path.write_bytes(base64.b64decode(items[0]["b64_json"]))
        return {"ok": True, "path": str(out_path), "provider": "openai", "model": payload["model"]}

    def _call_gemini_imagen(self, prompt: str, out_path: Path) -> Dict[str, Any]:
        model = self.config.model or "imagen-3.0-generate-002"
        base = (self.config.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        url = f"{base}/models/{model}:predict"
        payload = {"instances": [{"prompt": prompt}], "parameters": {"sampleCount": 1}}
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "paper-writing/0.1",
                "x-goog-api-key": self.config.api_key,
            },
            method="POST",
        )
        data = self._send(req)
        preds = data.get("predictions") or []
        b64 = preds[0].get("bytesBase64Encoded") if preds else None
        if not b64:
            raise ImageGenError("Gemini Imagen returned no image bytes.")
        out_path.write_bytes(base64.b64decode(b64))
        return {"ok": True, "path": str(out_path), "provider": "gemini", "model": model}

    def _send(self, req: urllib.request.Request) -> Dict[str, Any]:
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            err = ""
            try:
                err = exc.read().decode("utf-8", errors="replace")[:400]
            except Exception:
                pass
            raise ImageGenError(redact_secrets(f"Image API HTTP {exc.code}: {err}")) from exc
        except Exception as exc:
            raise ImageGenError(redact_secrets(f"Image API request failed: {exc}")) from exc
