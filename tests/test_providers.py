import pytest

from test_computer import FakeBackend

from squawl.providers import api_key, default_model, detect_provider


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for var in ("SQUAWL_PROVIDER", "SQUAWL_MODEL", "SQUAWL_ANTHROPIC_API_KEY", "SQUAWL_OPENAI_API_KEY",
                "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))


def test_squawl_key_wins_over_standard_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "general")
    monkeypatch.setenv("SQUAWL_ANTHROPIC_API_KEY", "squawl-only")
    assert api_key("anthropic") == "squawl-only"


def test_standard_key_is_fallback(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "general")
    assert detect_provider() == "openai" and api_key("openai") == "general"


def test_squawl_keys_checked_before_standard_ones(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "general")
    monkeypatch.setenv("SQUAWL_OPENAI_API_KEY", "squawl-only")
    assert detect_provider() == "openai"


def test_squawl_provider_and_model(monkeypatch):
    monkeypatch.setenv("SQUAWL_PROVIDER", "openai")
    monkeypatch.setenv("SQUAWL_MODEL", "some-model")
    assert detect_provider() == "openai" and default_model("openai") == "some-model"


def test_bad_squawl_provider(monkeypatch):
    monkeypatch.setenv("SQUAWL_PROVIDER", "nope")
    with pytest.raises(RuntimeError):
        detect_provider()


def test_no_credentials():
    with pytest.raises(RuntimeError, match="SQUAWL_ANTHROPIC_API_KEY"):
        detect_provider()


def test_settings_file(tmp_path, monkeypatch):
    from squawl import config

    f = tmp_path / "env"
    f.write_text("# my settings\nexport SQUAWL_COLOR='#FF7EB6'\nSQUAWL_MODEL=already-set\n\nnot a setting\n")
    f.chmod(0o600)
    monkeypatch.delenv("SQUAWL_COLOR", raising=False)
    monkeypatch.setenv("SQUAWL_MODEL", "from-shell")
    assert config.load(f) == ["SQUAWL_COLOR"]
    import os
    assert os.environ["SQUAWL_COLOR"] == "#FF7EB6" and os.environ["SQUAWL_MODEL"] == "from-shell"


def test_old_sal_variables_still_work(monkeypatch):
    import os
    from squawl import config

    monkeypatch.setenv("SAL_ANTHROPIC_API_KEY", "old-key")
    monkeypatch.delenv("SQUAWL_ANTHROPIC_API_KEY", raising=False)
    config.legacy()
    assert os.environ["SQUAWL_ANTHROPIC_API_KEY"] == "old-key"
    monkeypatch.delenv("SQUAWL_ANTHROPIC_API_KEY")


def test_the_model_is_told_which_system_it_is_on():
    from squawl.providers.common import system_prompt

    assert "This computer runs macOS." in system_prompt(system="macOS")
    assert "This computer runs" not in system_prompt()


def test_effort_depends_on_the_provider_unless_you_say(monkeypatch):
    from squawl import cli
    asked = []
    monkeypatch.setattr(cli, "create_agent", lambda provider, **kw: asked.append((provider, kw["effort"])) or 1 / 0)
    monkeypatch.setattr(cli, "detect", lambda: FakeBackend())
    for extra in (["--provider", "anthropic"], ["--provider", "openai"], ["--provider", "openai", "--effort", "medium"]):
        with pytest.raises(ZeroDivisionError):
            cli.main([*extra, "--no-overlay", "--sounds", "off", "hello"])
    assert asked == [("anthropic", "low"), ("openai", "high"), ("openai", "medium")]
