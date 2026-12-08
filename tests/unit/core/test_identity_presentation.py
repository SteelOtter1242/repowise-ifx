"""Output identity contract, using synthetic contributors only."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

from repowise.core.author_identity import build_identity_resolver
from repowise.core.identity_presentation import (
    IdentityPresentationError,
    IdentityPresenter,
    IdentityProvenance,
    get_identity_presenter,
    get_startup_identity_presenter,
    load_identity_presenter,
)


def protected(*, scope: str = "fixture-workspace", secret: bytes = b"x" * 32) -> IdentityPresenter:
    return IdentityPresenter(
        IdentityProvenance("pseudonymized", scope=scope, key_version="k1"), secret
    )


def test_aliases_share_output_identity_without_exposing_originals() -> None:
    resolve = build_identity_resolver(
        [
            ("Alice Example", "alice@example.invalid"),
            ("Alice Example", "alice@users.noreply.github.com"),
        ]
    )
    presenter = protected()
    alice = presenter.present(
        resolve("Alice Example", "alice@example.invalid"), "Alice Example", "alice@example.invalid"
    )
    alias = presenter.present(
        resolve("Alice Example", "alice@users.noreply.github.com"),
        "A. Example",
        "alias@example.invalid",
    )
    assert alice == alias
    assert alice.key.startswith("pid1_k1_")
    assert alice.email and alice.email.endswith("@pseudonym.invalid")
    assert "alice" not in repr(alice).lower()
    assert presenter.accept(alice) is alice


def test_scope_and_key_separate_pseudonyms_and_missing_email_stays_absent() -> None:
    identity = protected().present("name:Fixture", "Fixture", None, "bot")
    assert identity.email is None
    assert identity.kind == "bot"
    assert identity.key != protected(scope="other").present("name:Fixture", "Fixture", None).key
    assert identity.key != protected(secret=b"y" * 32).present("name:Fixture", "Fixture", None).key
    with pytest.raises(IdentityPresentationError, match="policies"):
        protected(scope="other").accept(identity)


def test_raw_mode_preserves_values_and_does_not_require_secrets() -> None:
    presenter = load_identity_presenter({})
    result = presenter.present("name:Fixture", "Fixture", "", "agent")
    assert (result.key, result.name, result.email, result.kind) == (
        "name:Fixture",
        "Fixture",
        "",
        "agent",
    )


def test_protection_requested_after_raw_start_requires_restart(monkeypatch) -> None:
    get_identity_presenter.cache_clear()
    try:
        monkeypatch.setenv("REPOWISE_IDENTITY_MODE", "raw")
        assert not get_startup_identity_presenter().protected
        monkeypatch.setenv("REPOWISE_IDENTITY_MODE", "pseudonymized")
        with pytest.raises(IdentityPresentationError, match="restart"):
            get_startup_identity_presenter()
    finally:
        get_identity_presenter.cache_clear()


def test_protected_configuration_fails_closed(tmp_path) -> None:
    path = tmp_path / "secret"
    path.write_bytes(b"fixture-secret-key-material-32-bytes")
    path.chmod(0o600)
    env = {
        "REPOWISE_IDENTITY_MODE": "pseudonymized",
        "REPOWISE_IDENTITY_SCOPE": "fixture",
        "REPOWISE_IDENTITY_KEY_VERSION": "k1",
        "REPOWISE_IDENTITY_KEY_FILE": str(path),
    }
    presenter = load_identity_presenter(env)
    assert presenter.protected
    assert "fixture-secret" not in repr(presenter)
    with pytest.raises(IdentityPresentationError):
        load_identity_presenter({**env, "REPOWISE_IDENTITY_SCOPE": ""})
    path.chmod(0o644)
    with pytest.raises(IdentityPresentationError, match="owner-only"):
        load_identity_presenter(env)
    with pytest.raises(IdentityPresentationError, match="configuration"):
        load_identity_presenter({**env, "REPOWISE_IDENTITY_MODE": "typo"})
    with pytest.raises(IdentityPresentationError):
        replace(presenter, _secret=b"short")


def test_identity_like_user_input_is_not_trusted_as_already_presented() -> None:
    presenter = protected()
    fake = "pid1_k1_" + "0" * 64
    assert presenter.present(fake, fake, None).key != fake


@pytest.mark.skipif(os.name != "posix", reason="Protected key files require POSIX ownership")
@pytest.mark.timeout(5)
def test_key_files_reject_links_and_pipes_without_blocking(tmp_path) -> None:
    key = tmp_path / "key"
    key.write_bytes(b"x" * 32)
    key.chmod(0o600)
    link = tmp_path / "link"
    link.symlink_to(key)
    pipe = tmp_path / "pipe"
    os.mkfifo(pipe, 0o600)
    env = {
        "REPOWISE_IDENTITY_MODE": "pseudonymized",
        "REPOWISE_IDENTITY_SCOPE": "fixture",
        "REPOWISE_IDENTITY_KEY_VERSION": "k1",
    }
    for path in (link, pipe):
        with pytest.raises(IdentityPresentationError):
            load_identity_presenter({**env, "REPOWISE_IDENTITY_KEY_FILE": str(path)})
