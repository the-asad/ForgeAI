"""ForgeAI configuration loader.

- Non-secret configuration comes from config/settings.yaml.
- Secrets come ONLY from environment variables, optionally loaded from a local .env file.
- Secrets are held as pydantic SecretStr, so printing / repr / model_dump never reveals them.
- `redact()` scrubs any known secret value from arbitrary text (use it on errors and logs).
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr, field_validator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "config" / "settings.yaml"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"

Provider = Literal["gemini", "groq", "openai_compatible", "ollama"]

# Which environment variable holds the API key for each provider.
PROVIDER_KEY_ENV = {
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openai_compatible": "OPENAI_API_KEY",
    "ollama": None,  # local, no key
}


class ConfigError(RuntimeError):
    """Raised when configuration is missing or invalid. Messages never contain secret values."""


class ProviderSettings(BaseModel):
    """One OpenAI-compatible endpoint. Gemini and Groq both expose /chat/completions."""

    base_url: str
    model: str
    min_interval_s: float = Field(0.0, ge=0.0)  # client-side throttle to respect free-tier RPM
    extra_body: dict = Field(default_factory=dict)  # provider-specific request options


class LLMSettings(BaseModel):
    provider: Provider = "gemini"
    fallback: Optional[Provider] = "groq"
    providers: dict[str, ProviderSettings] = Field(default_factory=dict)
    cache_dir: Optional[str] = ".cache/llm"
    temperature: float = Field(0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(1024, gt=0)
    timeout_s: float = Field(60, gt=0)
    max_retries: int = Field(3, ge=0, le=10)


class JudgeSettings(BaseModel):
    provider: Optional[str] = None  # None = use the pipeline's providers, minus whichever generated the answer
    model: Optional[str] = None
    temperature: float = 0.0
    # Judge-independence policy. Semantic judging of agent answers never runs on the provider/model family
    # that generated the answer. If no independent judge is available, the semantic check is recorded as
    # `independent_judge_unavailable` (counted as not passed). Availability never overrides independence.
    require_independence: bool = True
    # Optional further INDEPENDENT judge providers (must be configured under llm.providers), tried in order.
    independent_fallbacks: list[str] = []


class RetrievalSettings(BaseModel):
    chunk_size: int = Field(800, ge=100)
    chunk_overlap: int = Field(120, ge=0)
    top_k: int = Field(4, ge=1, le=50)
    hybrid_alpha: float = Field(0.5, ge=0.0, le=1.0)
    min_score: float = 0.0

    @field_validator("chunk_overlap")
    @classmethod
    def _overlap_lt_size(cls, v, info):
        size = info.data.get("chunk_size", 800)
        if v >= size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return v


class IntakeSettings(BaseModel):
    max_clarifying_questions: int = Field(5, ge=0, le=5)  # assignment hard limit: at most 5


class GroundabilitySettings(BaseModel):
    evidence_top_k: int = Field(4, ge=1)
    halt_if_supported_ratio_below: float = Field(0.25, ge=0.0, le=1.0)


class EvalSettings(BaseModel):
    min_cases: int = Field(20, ge=20)  # assignment hard minimum: 20
    target_cases: int = Field(24, ge=20)


class OptimizerSettings(BaseModel):
    max_iterations: int = Field(3, ge=0, le=3)  # assignment hard maximum: 3


class Secrets(BaseModel):
    """Secret values. SecretStr renders as '**********' in str/repr/dumps."""

    gemini_api_key: Optional[SecretStr] = None
    groq_api_key: Optional[SecretStr] = None
    openai_api_key: Optional[SecretStr] = None

    def for_provider(self, provider: str) -> Optional[SecretStr]:
        env = PROVIDER_KEY_ENV.get(provider)
        if env is None:
            return None
        return getattr(self, env.lower(), None)

    def values(self) -> list[str]:
        out = []
        for v in (self.gemini_api_key, self.groq_api_key, self.openai_api_key):
            if v is not None and v.get_secret_value():
                out.append(v.get_secret_value())
        return out


class Settings(BaseModel):
    llm: LLMSettings = LLMSettings()
    judge: JudgeSettings = JudgeSettings()
    retrieval: RetrievalSettings = RetrievalSettings()
    intake: IntakeSettings = IntakeSettings()
    groundability: GroundabilitySettings = GroundabilitySettings()
    evals: EvalSettings = EvalSettings()
    optimizer: OptimizerSettings = OptimizerSettings()
    runs_dir: str = "runs"
    secrets: Secrets = Field(default_factory=Secrets, exclude=True)  # never serialized

    # ---- validation of what a real LLM run needs -------------------------------------
    def provider_settings(self, provider: str) -> ProviderSettings:
        if provider not in self.llm.providers:
            raise ConfigError(f"Provider '{provider}' has no entry under llm.providers in settings.yaml.")
        return self.llm.providers[provider]

    def has_key(self, provider: str) -> bool:
        if PROVIDER_KEY_ENV.get(provider) is None:
            return True
        key = self.secrets.for_provider(provider)
        return key is not None and bool(key.get_secret_value().strip())

    def require_llm(self) -> None:
        """Raise ConfigError if the primary provider cannot be used. Never echoes secrets."""
        p = self.llm.provider
        if not self.provider_settings(p).model:
            raise ConfigError(f"No model configured for provider '{p}'.")
        if not self.has_key(p):
            raise ConfigError(
                f"Provider '{p}' needs {PROVIDER_KEY_ENV[p]}. Set it in {DEFAULT_ENV_PATH.name} "
                f"(git-ignored) or as an environment variable."
            )

    def api_key(self, provider: Optional[str] = None) -> Optional[str]:
        """Raw key for the HTTP client only. Do not log the return value."""
        key = self.secrets.for_provider(provider or self.llm.provider)
        return key.get_secret_value() if key else None

    def judge_model(self) -> Optional[str]:
        return self.judge.model

    def public_dict(self) -> dict:
        """Safe-to-persist view (used in run manifests). Contains no secrets."""
        d = self.model_dump()
        d["secrets_present"] = {env: self.has_key(p) for p, env in PROVIDER_KEY_ENV.items() if env}
        return d

    def redact(self, text: str) -> str:
        """Replace any secret value occurring in text with [REDACTED]."""
        for v in self.secrets.values():
            text = text.replace(v, "[REDACTED]")
        return text


def _empty_to_none(v: Optional[str]) -> Optional[str]:
    return v if v and v.strip() else None


def load_settings(
    settings_path: Path | str = DEFAULT_SETTINGS_PATH,
    env_path: Path | str | None = DEFAULT_ENV_PATH,
) -> Settings:
    """Load YAML config + environment secrets. Real environment variables win over .env."""
    if env_path is not None and Path(env_path).exists():
        load_dotenv(env_path, override=False)

    path = Path(settings_path)
    if not path.exists():
        raise ConfigError(f"Settings file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in {path}: {e}") from None

    llm = raw.setdefault("llm", {})
    if _empty_to_none(os.getenv("FORGEAI_LLM_PROVIDER")):
        llm["provider"] = os.environ["FORGEAI_LLM_PROVIDER"].strip()
    if _empty_to_none(os.getenv("FORGEAI_LLM_MODEL")):
        prov = llm.get("provider", "gemini")
        llm.setdefault("providers", {}).setdefault(prov, {})["model"] = os.environ["FORGEAI_LLM_MODEL"].strip()

    secrets = Secrets(
        gemini_api_key=_empty_to_none(os.getenv("GEMINI_API_KEY")),
        groq_api_key=_empty_to_none(os.getenv("GROQ_API_KEY")),
        openai_api_key=_empty_to_none(os.getenv("OPENAI_API_KEY")),
    )
    try:
        return Settings(**raw, secrets=secrets)
    except Exception as e:  # pydantic ValidationError; message contains config values, not secrets
        raise ConfigError(f"Invalid configuration in {path}: {e}") from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
