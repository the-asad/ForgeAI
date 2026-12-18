import os
import pytest
from forgeai.settings import load_settings, ConfigError, DEFAULT_SETTINGS_PATH

FAKE = "fake-test-secret-value-123"


def test_secret_never_rendered(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE)
    monkeypatch.setenv("FORGEAI_LLM_PROVIDER", "gemini")
    s = load_settings(DEFAULT_SETTINGS_PATH, env_path=None)
    assert FAKE not in str(s) and FAKE not in repr(s)
    assert FAKE not in str(s.public_dict()) and FAKE not in s.model_dump_json()
    assert s.public_dict()["secrets_present"]["GEMINI_API_KEY"] is True
    assert s.redact(f"error calling api with {FAKE}") == "error calling api with [REDACTED]"
    s.require_llm()  # ok


def test_missing_key_rejected(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("FORGEAI_LLM_PROVIDER", "gemini")
    s = load_settings(DEFAULT_SETTINGS_PATH, env_path=None)
    with pytest.raises(ConfigError):
        s.require_llm()


def test_hard_limits_enforced(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("optimizer:\n  max_iterations: 4\n")
    with pytest.raises(ConfigError):
        load_settings(p, env_path=None)
    p.write_text("intake:\n  max_clarifying_questions: 6\n")
    with pytest.raises(ConfigError):
        load_settings(p, env_path=None)
    p.write_text("evals:\n  min_cases: 10\n")
    with pytest.raises(ConfigError):
        load_settings(p, env_path=None)


def test_yaml_values_loaded():
    s = load_settings(DEFAULT_SETTINGS_PATH, env_path=None)
    assert s.optimizer.max_iterations == 3 and s.evals.min_cases == 20
