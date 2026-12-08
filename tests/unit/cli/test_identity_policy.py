"""Identity presentation must not disable unrelated CLI capabilities."""

from click.testing import CliRunner

from repowise.cli.main import cli


def test_cli_commands_remain_available_in_pseudonymized_mode(monkeypatch):
    monkeypatch.setenv("REPOWISE_IDENTITY_MODE", "pseudonymized")
    runner = CliRunner()
    for command in ("export", "changes", "why", "ask", "publish"):
        result = runner.invoke(cli, [command, "--help"])
        assert result.exit_code == 0, result.output


def test_standalone_augment_hook_remains_available_in_pseudonymized_mode(monkeypatch):
    import sys

    from repowise.cli import augment_hook, self_heal
    from repowise.cli.commands import augment_cmd

    monkeypatch.setenv("REPOWISE_IDENTITY_MODE", "pseudonymized")
    monkeypatch.setattr(sys, "argv", ["repowise-augment"])
    monkeypatch.setattr(self_heal, "run_editor_migrations", lambda: None)
    calls = []
    monkeypatch.setattr(augment_cmd, "_run_augment", lambda **kwargs: calls.append(kwargs))
    try:
        augment_hook.main()
    except SystemExit as exc:
        assert exc.code == 0
    assert len(calls) == 1


def test_serve_uses_cached_frontend_in_pseudonymized_mode(monkeypatch):
    from repowise.cli.commands.serve_cmd import _frontend

    monkeypatch.setenv("REPOWISE_IDENTITY_MODE", "pseudonymized")
    monkeypatch.setenv("REPOWISE_INCOMPLETE_IDENTITY_PREVIEW", "1")
    monkeypatch.setattr(_frontend._web_assets, "_find_local_web", lambda: None)
    monkeypatch.setattr(_frontend._web_assets, "_web_is_cached", lambda _: True)
    assert _frontend._resolve_web_bundle(refresh_ui=False) == (True, None)
