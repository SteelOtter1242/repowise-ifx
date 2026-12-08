"""Output-only contributor identities; never use these values for analysis."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from repowise.core.author_identity import IdentityKind
from repowise.core.settings.model import SettingError
from repowise.core.settings.resolve import resolve


class IdentityPresentationError(ValueError):
    """Protected output cannot be produced with the selected policy."""


@dataclass(frozen=True)
class IdentityProvenance:
    mode: str
    version: int = 1
    scope: str = ""
    key_version: str = ""

    def to_dict(self) -> dict[str, str | int]:
        return {
            "mode": self.mode,
            "version": self.version,
            "scope": self.scope,
            "key_version": self.key_version,
        }


@dataclass(frozen=True)
class PresentedIdentity:
    key: str
    name: str
    email: str | None
    kind: IdentityKind
    provenance: IdentityProvenance


@dataclass(frozen=True)
class IdentityPresenter:
    """Present a resolved identity using one process-wide, immutable policy."""

    provenance: IdentityProvenance = field(default_factory=lambda: IdentityProvenance(mode="raw"))
    _secret: bytes = field(default=b"", repr=False, compare=False)

    def __post_init__(self) -> None:
        policy = self.provenance
        if policy.mode not in {"raw", "pseudonymized"} or policy.version != 1:
            raise IdentityPresentationError("Unsupported identity presentation policy")
        if self.protected and (
            not 32 <= len(self._secret) <= 4096
            or not policy.scope.strip()
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", policy.key_version)
        ):
            raise IdentityPresentationError(
                "Pseudonymized output requires a 32-to-4096-byte key, scope, and safe key version"
            )

    @property
    def protected(self) -> bool:
        return self.provenance.mode == "pseudonymized"

    def present(
        self,
        key: str,
        name: str,
        email: str | None,
        kind: IdentityKind = "human",
    ) -> PresentedIdentity:
        if not self.protected:
            return PresentedIdentity(key, name, email, kind, self.provenance)
        if not key:
            raise IdentityPresentationError("Cannot present an unresolved identity")
        message = json.dumps(
            ["repowise.identity", 1, self.provenance.scope, key],
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")
        digest = hmac.new(self._secret, message, hashlib.sha256).hexdigest()
        token = digest[:32]
        return PresentedIdentity(
            key=f"pid1_{self.provenance.key_version}_{digest}",
            name=f"Contributor-{token}",
            email=f"contributor-{token}@pseudonym.invalid" if email else email,
            kind=kind,
            provenance=self.provenance,
        )

    def accept(self, identity: PresentedIdentity) -> PresentedIdentity:
        """Accept explicitly typed presented input without hashing it twice."""
        if identity.provenance != self.provenance:
            raise IdentityPresentationError("Identity presentation policies do not match")
        return identity


def _read_secret(filename: str) -> bytes:
    if os.name != "posix":
        raise IdentityPresentationError("Protected key files require POSIX ownership checks")
    try:
        descriptor = os.open(
            Path(filename).expanduser(), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
        )
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_mode & 0o077
                or info.st_uid != os.geteuid()
            ):
                raise IdentityPresentationError(
                    "Identity key must be an owner-only regular file owned by this user"
                )
            secret = stream.read(4097)
    except OSError:
        raise IdentityPresentationError("Cannot read the identity key file") from None
    if not 32 <= len(secret) <= 4096:
        raise IdentityPresentationError("Identity key file must contain 32 to 4096 bytes")
    return secret


def load_identity_presenter(
    environ: Mapping[str, str] | None = None,
) -> IdentityPresenter:
    """Read trusted environment settings only; repository settings cannot weaken them."""
    env = os.environ if environ is None else environ
    try:
        mode = resolve("REPOWISE_IDENTITY_MODE", environ=env).value
        if mode == "raw":
            return IdentityPresenter()
        scope = resolve("REPOWISE_IDENTITY_SCOPE", environ=env).value
        version = resolve("REPOWISE_IDENTITY_KEY_VERSION", environ=env).value
        filename = resolve("REPOWISE_IDENTITY_KEY_FILE", environ=env).value
    except SettingError:
        raise IdentityPresentationError("Invalid identity presentation configuration") from None
    if not isinstance(filename, str) or not filename:
        raise IdentityPresentationError("Pseudonymized output requires an identity key file")
    return IdentityPresenter(
        IdentityProvenance(mode=mode, scope=scope, key_version=version),
        _read_secret(filename),
    )


@lru_cache(maxsize=1)
def get_identity_presenter() -> IdentityPresenter:
    """Policy is fixed until process restart, including its loaded key material."""
    return load_identity_presenter()


def get_startup_identity_presenter() -> IdentityPresenter:
    """Reject a request for protected output after raw policy initialization."""
    presenter = get_identity_presenter()
    if os.environ.get("REPOWISE_IDENTITY_MODE") == "pseudonymized" and not presenter.protected:
        raise IdentityPresentationError("Identity presentation policy changed; restart the process")
    return presenter


