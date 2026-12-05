from src.config.settings import Settings, env_file_path


def test_env_file_path_defaults_to_dot_env(monkeypatch):
    monkeypatch.delenv("ENV_FILE_PATH", raising=False)
    assert env_file_path() == ".env"


def test_settings_load_values_from_env_file_path(tmp_path, monkeypatch):
    env_file = tmp_path / "custom.env"
    env_file.write_text(
        "OPENCODE_API_KEY=fake-key\n"
        "OPIK_WORKSPACE=fake-workspace\n"
        "UNDERDOC_HARNESS_PATH=/fake/voice\n"
        "SUBSTACK_PUBLICATION_URL=https://fake.substack.com\n"
        "SUBSTACK_SESSION_TOKEN=fake-substack-token\n"
        "SUBSTACK_USER_ID=1234\n"
    )
    monkeypatch.setenv("ENV_FILE_PATH", str(env_file))
    for name in (
        "OPENCODE_API_KEY",
        "OPIK_WORKSPACE",
        "UNDERDOC_HARNESS_PATH",
        "OPIK_API_KEY",
        "SUBSTACK_PUBLICATION_URL",
        "SUBSTACK_SESSION_TOKEN",
        "SUBSTACK_USER_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=env_file_path())
    assert settings.opencode_api_key.get_secret_value() == "fake-key"
    assert "fake-key" not in repr(settings)
    assert settings.opik_workspace == "fake-workspace"
    assert settings.underdoc_harness_path == "/fake/voice"
    assert settings.opik_api_key is None
    assert settings.substack_publication_url == "https://fake.substack.com"
    assert settings.substack_session_token.get_secret_value() == "fake-substack-token"
    assert "fake-substack-token" not in repr(settings)
    assert settings.substack_user_id == "1234"


def test_settings_defaults():
    settings = Settings(_env_file=None)
    assert settings.server_name == "underdoc"
    assert settings.version
