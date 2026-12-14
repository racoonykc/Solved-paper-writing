"""Unified BYOK & subscription-CLI LLM client.

Supported providers:
- API Key (BYOK): `anthropic`, `openai` (OpenAI / OpenRouter / DeepSeek / Gemini OpenAI-compat / vLLM)
- Subscription Account CLI (No API key needed locally):
  - `claude-cli`: Claude Pro/Max via `claude login`
  - `codex-cli`:  ChatGPT Plus/Pro via `codex login`
  - `gemini-cli`: Google/Gemini account via `gemini` OAuth login

Security guarantees:
- API keys live strictly in memory for the duration of a call / worker.
- Secret patterns (`sk-*`, `Bearer ...`, `x-api-key`) are redacted from all error messages.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request

from paper_writing.config import LLMConfig

_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{12,}|Bearer\s+[A-Za-z0-9._\-]{12,}|x-api-key[\"':\s]+[A-Za-z0-9._\-]{10,})",
    re.IGNORECASE,
)


def redact_secrets(text: str) -> str:
    """Scrub API keys and bearer tokens before logging or returning error strings."""
    return _SECRET_RE.sub("[REDACTED]", text or "")


@dataclass
class LLMResponse:
    text: str
    thinking: str = ""
    model: str = ""
    provider: str = ""
    usage: Dict[str, int] = None

    def __post_init__(self) -> None:
        if self.usage is None:
            self.usage = {}


class LLMError(RuntimeError):
    """Sanitized LLM invocation error guaranteed never to leak credentials."""


class LLMClient:
    """Zero-dependency HTTP + subscription-CLI LLM client with 3-tier stage routing."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    def complete(
        self,
        *,
        system: str,
        messages: List[Dict[str, str]],
        tier: Optional[str] = None,
        stage: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: float = 0.3,
    ) -> LLMResponse:
        if model:
            chosen_model = model
        elif stage:
            chosen_model = self.config.model_for_stage(stage, tier=tier)
        else:
            chosen_model = self.config.model_for_slot(tier or self.config.default_tier)

        provider = self.config.provider.lower()
        if provider == "anthropic":
            return self._call_anthropic(system, messages, chosen_model, max_tokens, temperature)
        if provider in ("openai", "openai-compatible", "openrouter", "deepseek", "gemini"):
            return self._call_openai_compat(system, messages, chosen_model, max_tokens, temperature)
        if provider == "claude-cli":
            return self._call_claude_cli(system, messages, chosen_model)
        if provider == "codex-cli":
            return self._call_codex_cli(system, messages, chosen_model)
        if provider == "gemini-cli":
            return self._call_gemini_cli(system, messages, chosen_model)
        raise LLMError(
            f"Unsupported LLM provider: {provider!r}. "
            "Use anthropic, openai, claude-cli, codex-cli, or gemini-cli."
        )

    def test_connection(self) -> Dict[str, Any]:
        """Lightweight connectivity probe using the configured in-memory credentials or CLI login."""
        resp = self.complete(
            system="You are a concise health-check responder.",
            messages=[{"role": "user", "content": "Reply with exactly: OK"}],
            tier="eco",
            max_tokens=16,
            temperature=0.0,
        )
        return {
            "ok": True,
            "provider": resp.provider,
            "model": resp.model,
            "reply": resp.text.strip()[:40],
        }

    def _call_anthropic(
        self,
        system: str,
        messages: List[Dict[str, str]],
        model: str,
        max_tokens: Optional[int],
        temperature: float,
    ) -> LLMResponse:
        if not self.config.api_key:
            raise LLMError("Missing API key for Anthropic provider. Provide it in Settings, .env, or switch to a subscription CLI.")

        base = (self.config.base_url or "https://api.anthropic.com").rstrip("/")
        url = base if base.endswith("/v1/messages") else f"{base}/v1/messages"
        # Anthropic Messages API requires max_tokens; use generous default (16384) so thinking models never truncate.
        effective_max = int(max_tokens) if max_tokens is not None else 16384
        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": effective_max,
            "temperature": temperature,
            "system": system,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "paper-writing/0.1",
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
        }
        def _send_anthropic(req_payload: Dict[str, Any]) -> Dict[str, Any]:
            try:
                return self._post_json(url, headers, req_payload)
            except LLMError as exc:
                if "temperature" in str(exc).lower() and "temperature" in req_payload:
                    req_payload.pop("temperature", None)
                    return self._post_json(url, headers, req_payload)
                raise

        data = _send_anthropic(payload)
        text_parts: List[str] = []
        think_parts: List[str] = []
        for blk in data.get("content", []):
            if isinstance(blk, dict):
                if blk.get("type") == "thinking":
                    think_parts.append(str(blk.get("thinking", "")))
                elif blk.get("type") == "text":
                    text_parts.append(str(blk.get("text", "")))

        # Auto-recover when extended thinking exhausts max_tokens (leaving empty/truncated text)
        if data.get("stop_reason") == "max_tokens" and (not "".join(text_parts).strip() or len("".join(text_parts).strip()) < 200):
            boosted = dict(payload)
            boosted["max_tokens"] = max(int(payload.get("max_tokens", 16384)) * 2, 32000)
            data = _send_anthropic(boosted)
            text_parts, think_parts = [], []
            for blk in data.get("content", []):
                if isinstance(blk, dict):
                    if blk.get("type") == "thinking":
                        think_parts.append(str(blk.get("thinking", "")))
                    elif blk.get("type") == "text":
                        text_parts.append(str(blk.get("text", "")))

        return LLMResponse(
            text="\n".join(text_parts).strip(),
            thinking="\n".join(think_parts).strip(),
            model=str(data.get("model", model)),
            provider="anthropic",
            usage=data.get("usage") or {},
        )

    def _call_openai_compat(
        self,
        system: str,
        messages: List[Dict[str, str]],
        model: str,
        max_tokens: Optional[int],
        temperature: float,
    ) -> LLMResponse:
        if not self.config.api_key:
            raise LLMError("Missing API key for OpenAI-compatible provider. Provide it in Settings, .env, or switch to a subscription CLI.")

        base = (self.config.base_url or "https://api.openai.com/v1").rstrip("/")
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        full_msgs = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]} for m in messages
        ]
        payload: Dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "messages": full_msgs,
        }
        if max_tokens is not None:
            payload["max_tokens"] = int(max_tokens)
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "paper-writing/0.1",
            "Authorization": f"Bearer {self.config.api_key}",
        }
        try:
            data = self._post_json(url, headers, payload)
        except LLMError as exc:
            if "temperature" in str(exc).lower() and "temperature" in payload:
                payload.pop("temperature", None)
                data = self._post_json(url, headers, payload)
            else:
                raise
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("OpenAI-compatible endpoint returned no choices.")
        msg = choices[0].get("message") or {}
        return LLMResponse(
            text=str(msg.get("content") or "").strip(),
            thinking=str(msg.get("reasoning_content") or "").strip(),
            model=str(data.get("model", model)),
            provider="openai",
            usage=data.get("usage") or {},
        )

    def _format_cli_prompt(self, system: str, messages: List[Dict[str, str]]) -> str:
        transcript = "\n\n".join(f"[{m['role'].upper()}]\n{m['content']}" for m in messages)
        return f"{system}\n\n---\n\n{transcript}"

    def _call_claude_cli(self, system: str, messages: List[Dict[str, str]], model: str) -> LLMResponse:
        exe = shutil.which("claude")
        if not exe:
            raise LLMError("`claude` CLI not found on PATH. Install Claude Code (`npm i -g @anthropic-ai/claude-code`) and run `claude login`.")
        env = dict(os.environ)
        if self.config.api_key:
            env["ANTHROPIC_API_KEY"] = self.config.api_key
        if self.config.base_url:
            env["ANTHROPIC_BASE_URL"] = self.config.base_url
        return self._run_cli(
            [exe, "-p", "--model", model, "--output-format", "text", "--tools", "", "--no-session-persistence"],
            prompt=self._format_cli_prompt(system, messages),
            provider="claude-cli",
            model=model,
            env=env,
        )

    def _call_codex_cli(self, system: str, messages: List[Dict[str, str]], model: str) -> LLMResponse:
        exe = shutil.which("codex")
        if not exe:
            raise LLMError("`codex` CLI not found on PATH. Install OpenAI Codex CLI (`npm i -g @openai/codex`) and run `codex login`.")
        env = dict(os.environ)
        if self.config.api_key:
            env["OPENAI_API_KEY"] = self.config.api_key
        return self._run_cli(
            [exe, "exec", "--model", model, "-"],
            prompt=self._format_cli_prompt(system, messages),
            provider="codex-cli",
            model=model,
            env=env,
        )

    def _call_gemini_cli(self, system: str, messages: List[Dict[str, str]], model: str) -> LLMResponse:
        exe = shutil.which("gemini")
        if not exe:
            raise LLMError("`gemini` CLI not found on PATH. Install Google Gemini CLI (`npm i -g @google/gemini-cli`) and sign in with your Google account.")
        env = dict(os.environ)
        if self.config.api_key:
            env["GEMINI_API_KEY"] = self.config.api_key
        return self._run_cli(
            [exe, "--model", model, "--prompt", ""],
            prompt=self._format_cli_prompt(system, messages),
            provider="gemini-cli",
            model=model,
            env=env,
        )

    def _run_cli(
        self,
        cmd: List[str],
        *,
        prompt: str,
        provider: str,
        model: str,
        env: Dict[str, str],
    ) -> LLMResponse:
        try:
            proc = subprocess.run(
                cmd,
                input=prompt,
                capture_output=True,
                text=True,
                timeout=self.config.timeout_s,
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise LLMError(f"{provider} timed out after {self.config.timeout_s}s.") from exc
        if proc.returncode != 0:
            raise LLMError(redact_secrets(f"{provider} failed ({proc.returncode}): {proc.stderr[:400]}"))
        return LLMResponse(text=proc.stdout.strip(), model=model, provider=provider)

    def _post_json(self, url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            raise LLMError(redact_secrets(f"HTTP {exc.code} from {url}: {err_body}")) from exc
        except Exception as exc:
            raise LLMError(redact_secrets(f"LLM request failed: {exc}")) from exc


def parse_json_object(raw: str) -> Optional[Dict[str, Any]]:
    """Resilient JSON object extractor for structured agent replies."""
    text = (raw or "").strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None
