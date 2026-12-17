from agent_to_agent.config import Settings


def test_defaults_when_env_is_empty(monkeypatch):
    for var in ("HOST", "PORT", "PUBLIC_URL", "LOG_LEVEL"):
        monkeypatch.delenv(var, raising=False)
    settings = Settings.from_env()
    assert settings == Settings()
    assert settings.base_url == "http://127.0.0.1:8000"


def test_env_overrides_and_public_url_wins(monkeypatch):
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("PUBLIC_URL", "https://agents.example.com/inspection/")
    settings = Settings.from_env()
    assert (settings.port, settings.log_level) == (9000, "debug")
    assert settings.base_url == "https://agents.example.com/inspection"
