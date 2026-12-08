import pytest

from stock_advisor.bootstrap import build
from stock_advisor.config import llm_settings


def test_default_is_the_cheapest_deepseek_model_without_thinking():
    settings = llm_settings({})
    assert (settings.provider, settings.model) == ("openai_compatible", "deepseek-flash")
    assert settings.options == {"thinking": {"type": "disabled"}}
    assert (settings.key_variable, settings.label) == ("DEEPSEEK_API_KEY", "DeepSeek")


def test_anthropic_defaults_to_its_cheapest_model():
    settings = llm_settings({"LLM_PROVIDER": "anthropic"})
    assert (settings.model, settings.base_url) == ("claude-haiku-5-5", None)
    assert (settings.key_variable, settings.label) == ("ANTHROPIC_API_KEY", "Anthropic")


def test_deepseek_through_the_anthropic_format():
    settings = llm_settings({
        "LLM_PROVIDER": "anthropic", "LLM_MODEL": "deepseek-flash",
        "LLM_BASE_URL": "https://api.deepseek.com/anthropic",
        "LLM_API_KEY_ENV": "DEEPSEEK_API_KEY"})
    assert settings.label == "DeepSeek" and settings.options == {"thinking": {"type": "disabled"}}


def test_other_services_get_no_vendor_options():
    settings = llm_settings({"LLM_BASE_URL": "https://example.com/v1", "LLM_MODEL": "x"})
    assert settings.options is None and settings.label == "example.com"


def test_unknown_provider_is_rejected():
    with pytest.raises(ValueError):
        llm_settings({"LLM_PROVIDER": "nope"})


@pytest.mark.parametrize("provider", ["openai_compatible", "anthropic"])
def test_live_mode_without_a_key_still_starts_and_explains(monkeypatch, tmp_path, provider):
    monkeypatch.chdir(tmp_path)  # no .env here
    for name in ["DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY", "LLM_MODEL", "LLM_BASE_URL",
                 "LLM_API_KEY_ENV"]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("STOCK_ADVISOR_DB", str(tmp_path / "a.db"))
    reply = build(mode="live").chat.ask("hello")
    assert "_API_KEY" in reply.text and reply.warnings == ["Agent unavailable"]
