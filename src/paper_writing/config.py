"""Runtime configuration loaded from environment variables, .env, or per-request BYOK headers."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Dict, Optional

# Official public default models per provider (never private gateway aliases).
PROVIDER_DEFAULT_MODELS: Dict[str, Dict[str, str]] = {
    "anthropic": {
        "pro": "claude-opus-4-6",
        "balanced": "claude-sonnet-4-6",
        "eco": "claude-haiku-4-5",
    },
    "claude-cli": {
        "pro": "claude-opus-4-6",
        "balanced": "claude-sonnet-4-6",
        "eco": "claude-haiku-4-5",
    },
    "openai": {
        "pro": "gpt-4.1",
        "balanced": "gpt-4.1-mini",
        "eco": "gpt-4.1-nano",
    },
    "codex-cli": {
        "pro": "gpt-5",
        "balanced": "o4-mini",
        "eco": "gpt-4.1-mini",
    },
    "gemini-cli": {
        "pro": "gemini-2.5-pro",
        "balanced": "gemini-2.5-flash",
        "eco": "gemini-2.5-flash-lite",
    },
}

# Three-tier mixed routing matrix: maps preset (`balanced` | `high` | `pro`) x stage -> model slot.
TIER_STAGE_ROUTING: Dict[str, Dict[str, str]] = {
    "balanced": {
        "orchestrator": "balanced",
        "outline": "balanced",
        "architecture_figure": "balanced",
        "data_figure": "eco",
        "section_draft": "eco",
        "polish": "balanced",
    },
    "high": {
        "orchestrator": "pro",
        "outline": "pro",
        "architecture_figure": "pro",
        "data_figure": "balanced",
        "section_draft": "balanced",
        "polish": "balanced",
    },
    "pro": {
        "orchestrator": "pro",
        "outline": "pro",
        "architecture_figure": "pro",
        "data_figure": "pro",
        "section_draft": "pro",
        "polish": "pro",
    },
}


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

    provider: str = "anthropic"          # anthropic | openai | claude-cli | codex-cli | gemini-cli
    api_key: str = ""
    base_url: str = ""
    default_tier: str = "balanced"       # balanced (default) | high | pro
    model_pro: str = ""
    model_balanced: str = ""
    model_eco: str = ""
    timeout_s: int = 240

    def _defaults(self) -> Dict[str, str]:
        return PROVIDER_DEFAULT_MODELS.get(self.provider.lower(), PROVIDER_DEFAULT_MODELS["anthropic"])

    def model_for_slot(self, slot: str) -> str:
        s = (slot or "balanced").lower()
        d = self._defaults()
        if s == "pro":
            return self.model_pro or d["pro"]
        if s in ("eco", "fast"):
            return self.model_eco or d["eco"]
        return self.model_balanced or d["balanced"]

    def model_for_stage(self, stage: str, tier: Optional[str] = None) -> str:
        """Resolve concrete model ID for a pipeline stage under the chosen tier preset."""
        preset = (tier or self.default_tier or "balanced").lower()
        if preset == "eco":
            return self.model_for_slot("eco")
        table = TIER_STAGE_ROUTING.get(preset, TIER_STAGE_ROUTING["balanced"])
        slot = table.get(stage, "balanced")
        return self.model_for_slot(slot)

    # Backward-compatible helper
    def model_for_tier(self, tier: str) -> str:
        return self.model_for_slot(tier)

    def with_override(
        self,
        *,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        tier: Optional[str] = None,
        model: Optional[str] = None,
        model_pro: Optional[str] = None,
        model_balanced: Optional[str] = None,
        model_eco: Optional[str] = None,
    ) -> "LLMConfig":
        """Return an ephemeral copy applying per-request BYOK overrides in RAM only."""
        new_provider = (provider or self.provider).strip().lower()
        # If provider changed and no explicit tier models were passed, clear old provider's models so new defaults apply.
        changed_provider = new_provider != self.provider.lower()
        base_pro = "" if changed_provider else self.model_pro
        base_bal = "" if changed_provider else self.model_balanced
        base_eco = "" if changed_provider else self.model_eco

        return LLMConfig(
            provider=new_provider,
            api_key=(api_key if api_key is not None and api_key != "" else self.api_key).strip(),
            base_url=(base_url if base_url is not None and base_url != "" else ("" if changed_provider else self.base_url)).strip(),
            default_tier=(tier or self.default_tier or "balanced").strip().lower(),
            model_pro=(model_pro or model or base_pro).strip(),
            model_balanced=(model_balanced or model or base_bal).strip(),
            model_eco=(model_eco or model or base_eco).strip(),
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
            "default_tier": self.llm.default_tier,
            "has_server_key": bool(self.llm.api_key),
            "base_url_configured": bool(self.llm.base_url),
            "models": {
                "pro": self.llm.model_for_slot("pro"),
                "balanced": self.llm.model_for_slot("balanced"),
                "eco": self.llm.model_for_slot("eco"),
            },
            "tier_routing": TIER_STAGE_ROUTING,
            "provider_defaults": PROVIDER_DEFAULT_MODELS,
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
        default_tier=os.environ.get("LLM_TIER", "balanced").strip().lower(),
        model_pro=os.environ.get("LLM_MODEL_PRO", "").strip(),
        model_balanced=os.environ.get("LLM_MODEL_BALANCED", "").strip(),
        model_eco=os.environ.get("LLM_MODEL_ECO", "").strip(),
        timeout_s=int(os.environ.get("LLM_TIMEOUT_S", "240")),
    )
    return Settings(
        workspace_dir=ws,
        templates_dir=tpl,
        studio_host=os.environ.get("STUDIO_HOST", "127.0.0.1").strip(),
        studio_port=int(os.environ.get("STUDIO_PORT", "8816")),
        llm=llm,
    )
