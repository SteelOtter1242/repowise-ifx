"""Tcl naming helpers for the declarative parser."""

from __future__ import annotations

from tree_sitter import Node


def tcl_leaf_name(raw_name: str, _node_type: str) -> str:
    """``::ns::f`` / ``ns::f`` -> ``f``: calls name a proc by any qualification."""
    name = raw_name.strip().strip("{}")
    return name.rpartition("::")[2]


def is_tcl_switch_arm(command: Node) -> bool:
    """True for a ``command`` the grammar made of a ``switch`` arm's pattern.

    The grammar parses a braced ``switch`` body as commands, so each arm
    (``pattern { body }``) reads as a command named by its pattern.
    """
    return _owning_switch(command) is not None


def _owning_switch(command: Node) -> Node | None:
    body = command.parent
    words = body.parent if body is not None else None
    owner = words.parent if words is not None else None
    if body is None or body.type != "braced_word" or owner is None or owner.type != "command":
        return None
    name = owner.child_by_field_name("name")
    return owner if name is not None and name.text == b"switch" else None


def tcl_switch_arm_bodies(switch: Node) -> list[Node]:
    """The body of each arm of a braced ``switch``, fall-through arms folded.

    The grammar splits the body into commands by line, not by arm, so the
    words are re-paired in order as ``pattern body``; a ``-`` body falls
    through to the next arm and is not an arm of its own. An unbraced body
    (``switch $x a {..} b {..}``) yields none.
    """
    words = switch.child_by_field_name("arguments")
    if words is None or not words.named_children:
        return []
    body = words.named_children[-1]
    if body.type != "braced_word":
        return []
    flat: list[Node] = []
    for cmd in body.named_children:
        if cmd.type != "command":
            continue
        name = cmd.child_by_field_name("name")
        args = cmd.child_by_field_name("arguments")
        flat.extend(n for n in (name, *(args.named_children if args else ())) if n is not None)
    return [arm for arm in flat[1::2] if arm.type == "braced_word"]


def is_tcl_switch_arm_body(node: Node) -> bool:
    """True for the braced body of one arm of a ``switch``."""
    if node.type != "braced_word" or node.parent is None:
        return False
    command = node.parent.parent if node.parent.type == "word_list" else node.parent
    if command is None or command.type != "command":
        return False
    switch = _owning_switch(command)
    return switch is not None and any(arm.id == node.id for arm in tcl_switch_arm_bodies(switch))
