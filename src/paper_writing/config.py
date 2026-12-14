"""Runtime configuration loaded from environment variables, .env, or per-request BYOK headers."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Dict, Optional


def _load_dotenv(env_path: Path) -> None:
    """Minimal zero-dependency .env loader (never overwrites existing process env vars)."""
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def repo_root() -> Path:
    """Locate repository root (contains `templates/`) or fallback to CWD."""
    here = Path(__file__).resolve()
    for parent in [here.parent.parent.parent, Path.cwd()]:
        if (parent / "templates").is_dir():
            return parent
    return Path.cwd()


@dataclass
class LLMConfig:
    """In-memory LLM provider settings. Never serialized to disk."""

    provider: str = "anthropic"          # anthropic | openai | claude-cli
    api_key: str = ""
    base_url: str = ""
    model_pro: str = "claude-opus-4-6"
    model_balanced: str = "claude-sonnet-4-6"
    model_eco: str = "claude-haiku-4-5"
    timeout_s: int = 180

    def model_for_tier(self, tier: str) -> str:
        t = (tier or "balanced").lower()
        if t == "pro":
            return self.model_pro
        if t in ("eco", "fast", "haiku"):
            return self.model_eco
        return self.model_balanced

    def with_override(
        self,
        *,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> "LLMConfig":
        """Return an ephemeral copy applying per-request BYOK overrides in RAM only."""
        return LLMConfig(
            provider=(provider or self.provider).strip().lower(),
            api_key=(api_key if api_key is not None and api_key != "" else self.api_key).strip(),
            base_url=(base_url if base_url is not None and base_url != "" else self.base_url).strip(),
            model_pro=model or self.model_pro,
            model_balanced=model or self.model_balanced,
            model_eco=self.model_eco,
            timeout_s=self.timeout_s,
        )


@dataclass
class Settings:
    workspace_dir: Path
    templates_dir: Path
    studio_host: str = "127.0.0.1"
    studio_port: int = 8816
    llm: LLMConfig = field(default_factory=LLMConfig)

    @property
    def projects_dir(self) -> Path:
        p = self.workspace_dir / "projects"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def sessions_dir(self) -> Path:
        p = self.workspace_dir / "sessions"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cache_dir(self) -> Path:
        p = self.workspace_dir / "cache"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def to_public_dict(self) -> Dict[str, object]:
        """Safe diagnostics snapshot — strictly excludes any API keys or tokens."""
        return {
            "workspace_dir": str(self.workspace_dir),
            "templates_dir": str(self.templates_dir),
            "provider": self.llm.provider,
            "has_server_key": bool(self.llm.api_key),
            "base_url_configured": bool(self.llm.base_url),
            "models": {
                "pro": self.llm.model_pro,
                "balanced": self.llm.model_balanced,
                "eco": self.llm.model_eco,
            },
        }


def load_settings(env_file: Optional[Path] = None) -> Settings:
    root = repo_root()
    _load_dotenv(env_file or (root / ".env"))

    ws = Path(os.environ.get("PAPER_WORKSPACE", str(root / "workspace"))).expanduser().resolve()
    tpl = Path(os.environ.get("PAPER_TEMPLATES_DIR", str(root / "templates"))).expanduser().resolve()
    ws.mkdir(parents=True, exist_ok=True)

    provider = os.environ.get("LLM_PROVIDER", "").strip().lower()
    api_key = (
        os.environ.get("LLM_API_KEY")
        or os.environ.get("ANTHROPIC_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    ).strip()
    if not provider:
        if os.environ.get("OPENAI_API_KEY") and not os.environ.get("ANTHROPIC_API_KEY"):
            provider = "openai"
        else:
            provider = "anthropic"

    llm = LLMConfig(
        provider=provider,
        api_key=api_key,
        base_url=os.environ.get("LLM_BASE_URL", "").strip(),
        model_pro=os.environ.get("LLM_MODEL_PRO", "claude-opus-4-6").strip(),
        model_balanced=os.environ.get("LLM_MODEL_BALANCED", "claude-sonnet-4-6").strip(),
        model_eco=os.environ.get("LLM_MODEL_ECO", "claude-haiku-4-5").strip(),
    )
    return Settings(
        workspace_dir=ws,
        templates_dir=tpl,
        studio_host=os.environ.get("STUDIO_HOST", "127.0.0.1").strip(),
        studio_port=int(os.environ.get("STUDIO_PORT", "8816")),
        llm=llm,
    )
