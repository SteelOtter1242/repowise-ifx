"""Tcl ``source`` / ``package require`` import resolution.

A ``source`` path reaches this resolver with surrounding quotes stripped.

Handled forms:

1. Literal relative path (``scripts/x.tcl``, ``./x.tcl``) resolved against
   the sourcing file's directory, then the repo root.
2. Directory-anchored path (``$dir/x.tcl``, ``${SCRIPTS}/x.tcl``,
   ``[file dirname [info script]]/x.tcl``): leading variable or command
   substitution segments are stripped, the tail is tried relative to the
   importer, then by a *unique* multi-segment path suffix. A single bare
   filename after stripping is never matched by suffix.
3. ``package require Name`` links to the one repo file holding
   ``package provide Name``; otherwise it becomes an external node.
4. Anything still interpolated, absolute, or ``[file join ...]``-built is an
   external node, so the reference stays in the graph without a guessed edge.
"""

from __future__ import annotations

import posixpath
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .context import ResolverContext

# One leading variable anchor segment: ``$name/``, ``${name}/``, ``$name(key)/``.
_DIR_ANCHOR = re.compile(r"^(?:\$\{[^}]*\}|\$[A-Za-z_][\w:]*(?:\([^)]*\))?)/")
_DYNAMIC = re.compile(r"[$\[]")
_OPTION = re.compile(r"^-[A-Za-z]\w*\s+")
_PACKAGE = re.compile(r"^[A-Za-z_][\w:.-]*$")
_PROVIDE = re.compile(rb"^\s*package\s+provide\s+(\S+)", re.M)
# The interpreter and toolkit themselves: a version check, not a dependency.
_RUNTIME_PACKAGES = frozenset({"Tcl", "Tk"})


def resolve_tcl_import(
    module_path: str,
    importer_path: str,
    ctx: ResolverContext,
) -> str | None:
    """Resolve a ``source`` / ``package require`` argument to a repo path."""
    raw = module_path.strip()
    while _OPTION.match(raw):
        raw = _OPTION.sub("", raw, count=1)
    raw = raw.strip('"{} ')
    if not raw:
        return None
    if _PACKAGE.match(raw) and not raw.endswith(".tcl") and "/" not in raw:
        if raw in _RUNTIME_PACKAGES:
            return None
        return _resolve_package(raw, ctx) or ctx.add_external_node(raw)

    tail = raw
    stripped = 0
    while True:
        shorter = _strip_anchor(tail)
        if shorter == tail:
            break
        tail = shorter
        stripped += 1

    if _DYNAMIC.search(tail) or tail.startswith(("~", "/")):
        return ctx.add_external_node(raw)

    importer_dir = posixpath.dirname(importer_path)
    bases = (importer_dir,) if stripped else (importer_dir, "")
    for base in bases:
        cand = posixpath.normpath(posixpath.join(base, tail))
        if cand in ctx.path_set:
            return cand
    if stripped and "/" in tail:
        needle = f"/{tail}"
        hits = [p for p in ctx.sorted_paths if p == tail or p.endswith(needle)]
        if len(hits) == 1:
            return hits[0]
    return ctx.add_external_node(raw)


def _strip_anchor(path: str) -> str:
    """*path* without one leading ``$var/`` or ``[cmd ...]/`` segment."""
    if path.startswith("["):
        depth = 0
        for i, ch in enumerate(path):
            depth += (ch == "[") - (ch == "]")
            if depth == 0:
                return path[i + 2 :] if path[i + 1 : i + 2] == "/" else path
        return path
    return _DIR_ANCHOR.sub("", path, count=1)


def _resolve_package(name: str, ctx: ResolverContext) -> str | None:
    """The single ``.tcl`` file declaring ``package provide <name>``."""
    hits = _package_providers(ctx).get(name, [])
    return hits[0] if len(hits) == 1 else None


def _package_providers(ctx: ResolverContext) -> dict[str, list[str]]:
    """``package provide`` name -> declaring files, built once per context."""
    cached = getattr(ctx, "_tcl_package_providers", None)
    if cached is not None:
        return cached
    providers: dict[str, list[str]] = {}
    for path in ctx.sorted_paths:
        if not path.endswith(".tcl"):
            continue
        data = _read(ctx, path)
        if not data or b"provide" not in data:
            continue
        for match in _PROVIDE.finditer(data):
            providers.setdefault(match.group(1).decode("utf-8", errors="replace"), []).append(path)
    ctx._tcl_package_providers = providers  # type: ignore[attr-defined]
    return providers


def _read(ctx: ResolverContext, path: str) -> bytes | None:
    if ctx.source_map is not None and path in ctx.source_map:
        return ctx.source_map[path]
    if ctx.repo_path is None:
        return None
    try:
        return (ctx.repo_path / path).read_bytes()
    except OSError:
        return None
