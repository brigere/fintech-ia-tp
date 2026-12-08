"""Which model to use, read from the environment."""

from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlparse

DEEPSEEK_URL = "https://api.deepseek.com"
DEFAULTS = {
    # provider: (model, base URL, key variable); each the cheapest sensible choice
    "openai_compatible": ("deepseek-flash", DEEPSEEK_URL, "DEEPSEEK_API_KEY"),
    "anthropic": ("claude-haiku-5-5", None, "ANTHROPIC_API_KEY"),
}


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    model: str
    base_url: str | None
    key_variable: str
    label: str  # who receives the data, for the consent notice
    options: dict | None  # provider-specific request fields


def llm_settings(environment: Mapping[str, str]) -> LLMSettings:
    provider = environment.get("LLM_PROVIDER", "openai_compatible")
    if provider not in DEFAULTS:
        raise ValueError(f"LLM_PROVIDER must be one of: {', '.join(DEFAULTS)}")
    model, base_url, key_variable = DEFAULTS[provider]
    model = environment.get("LLM_MODEL", model)
    base_url = environment.get("LLM_BASE_URL", base_url)
    key_variable = environment.get("LLM_API_KEY_ENV", key_variable)
    host = urlparse(base_url).hostname if base_url else None
    deepseek = bool(host) and host.endswith("deepseek.com")
    label = "DeepSeek" if deepseek else host or "Anthropic"
    if base_url is None and provider == "openai_compatible":
        label = "OpenAI"
    # DeepSeek thinks by default, which costs more output tokens.
    cheap_thinking = deepseek or model == "claude-haiku-5-5"
    options = {"thinking": {"type": "disabled"}} if cheap_thinking else None
    return LLMSettings(provider, model, base_url, key_variable, label, options)
