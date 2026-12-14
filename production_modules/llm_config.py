"""
Shared provider configuration and HTTP connection pooling for OpenRouter and Groq.
"""

import os
import httpx
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_OPENROUTER_MODEL = "openrouter/free"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"

PROVIDERS: dict[str, dict] = {
    "openrouter": {
        "label": "OpenRouter (Free)",
        "env_keys": ("OPENROUTER_API_KEY", "OPENAI_API_KEY"),
        "base_url_env": "OPENROUTER_BASE_URL",
        "default_base_url": OPENROUTER_BASE_URL,
        "model_env": "DEFAULT_MODEL",
        "default_model": DEFAULT_OPENROUTER_MODEL,
        "extra_kwargs": {"extra_body": {"reasoning": {"effort": "minimal"}}},
    },
    "groq": {
        "label": "Groq (GROQ_FDE)",
        "env_keys": ("GROQ_FDE", "GROQ_API_KEY"),
        "base_url_env": "GROQ_BASE_URL",
        "default_base_url": GROQ_BASE_URL,
        "model_env": "GROQ_MODEL",
        "default_model": DEFAULT_GROQ_MODEL,
        "extra_kwargs": {},
    },
}

_HTTP_CLIENTS: dict[float, httpx.Client] = {}


def _get_http_client(timeout: float) -> httpx.Client:
    """Reuse a pooled httpx.Client per timeout to avoid repeated TLS handshakes."""
    client = _HTTP_CLIENTS.get(timeout)
    if client is None or client.is_closed:
        client = httpx.Client(timeout=timeout)
        _HTTP_CLIENTS[timeout] = client
    return client


def normalize_provider(provider: str | None = None) -> str:
    """Resolve and validate the provider name."""
    name = (provider or os.getenv("DEFAULT_PROVIDER", "openrouter")).strip().lower()
    if name not in PROVIDERS:
        raise ValueError(f"Unsupported provider '{name}'. Choose from: {list(PROVIDERS)}")
    return name


def get_default_model(provider: str | None = None) -> str:
    """Return the configured model ID for the given provider."""
    cfg = PROVIDERS[normalize_provider(provider)]
    return os.getenv(cfg["model_env"], cfg["default_model"])


def _resolve_api_key(env_keys: tuple[str, ...]) -> str:
    for key_name in env_keys:
        val = os.getenv(key_name)
        if val and not val.startswith("your_"):
            return val
    return ""


def get_provider_kwargs(provider: str | None = None) -> dict:
    """Return ChatOpenAI keyword arguments for the selected provider."""
    cfg = PROVIDERS[normalize_provider(provider)]
    api_key = _resolve_api_key(cfg["env_keys"])
    base_url = os.getenv(cfg["base_url_env"], cfg["default_base_url"])
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
    return {
        "api_key": api_key,
        "base_url": base_url,
        "timeout": timeout,
        "max_retries": 1,
        "http_client": _get_http_client(timeout),
        **cfg["extra_kwargs"],
    }


def list_providers() -> list[dict]:
    """Return provider metadata and whether an API key is configured (never exposes secrets)."""
    return [
        {
            "id": pid,
            "label": cfg["label"],
            "model": get_default_model(pid),
            "configured": bool(_resolve_api_key(cfg["env_keys"])),
        }
        for pid, cfg in PROVIDERS.items()
    ]
