"""`vfioctl schema` -- the command tree as data, walked from the live parsers.

WHY THIS EXISTS (D1, vfioctl-tui). The front end builds its forms from this
document, so a flag added to vfioctl shows up there without an edit on the
other side. The guarantee rests on one property: this walks the SAME
ArgumentParser objects the command line is parsed with -- vfioctl's
root_parser() and guest/build.py's build_parser() -- so there is no second
list of flags that could drift from the first.

IT READS argparse PRIVATES, AND SAYS SO. `_actions`, `_SubParsersAction`,
`_choices_actions` and `_mutually_exclusive_groups` are not public API. They
have been stable for a long time, but a Python upgrade that moves them breaks
this module loudly (AttributeError) rather than quietly, which is the failure
mode wanted here.
"""

from __future__ import annotations

import argparse
from pathlib import Path

KINDS = {
    argparse._StoreTrueAction: "flag",
    argparse._StoreFalseAction: "flag-false",
    argparse._StoreConstAction: "const",
    argparse._AppendAction: "append",
    argparse._CountAction: "count",
    argparse._StoreAction: "value",
}


def _plain(value):
    """A default as JSON can carry it."""
    if value is argparse.SUPPRESS:
        return None
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return str(value)


def action_dict(action: argparse.Action) -> dict:
    kind = KINDS.get(type(action), type(action).__name__)
    if action.type is not None:
        typename = getattr(action.type, "__name__", str(action.type))
    else:
        typename = "bool" if kind in ("flag", "flag-false") else "str"
    hidden = action.help == argparse.SUPPRESS
    return {
        "dest": action.dest,
        "flags": list(action.option_strings),
        "kind": kind,
        "type": typename,
        "default": _plain(action.default),
        "choices": [_plain(c) for c in action.choices] if action.choices else None,
        "metavar": action.metavar,
        "nargs": action.nargs,
        "required": bool(action.required),
        "hidden": hidden,
        "help": None if hidden else action.help,
    }


def parser_dict(parser: argparse.ArgumentParser) -> dict:
    out: dict = {
        "prog": parser.prog,
        "description": parser.description,
        "options": [],
        "positionals": [],
        "exclusive_groups": [
            {"required": bool(g.required),
             "dests": [a.dest for a in g._group_actions]}
            for g in parser._mutually_exclusive_groups
        ],
        "commands": None,
    }
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if isinstance(action, argparse._SubParsersAction):
            helps = {c.dest: c.help for c in action._choices_actions}
            out["commands_required"] = bool(action.required)
            out["commands"] = {}
            for name, sub in action.choices.items():
                entry = parser_dict(sub)
                entry["help"] = helps.get(name)
                out["commands"][name] = entry
            continue
        key = "options" if action.option_strings else "positionals"
        out[key].append(action_dict(action))
    return out


def tree(root: argparse.ArgumentParser,
         guest: argparse.ArgumentParser) -> dict:
    """The whole tree, with `guest` filled in from its own parser.

    The root registers `guest` only so that `vfioctl --help` lists it; the line
    is handed to guest/build.py before the root parser ever runs. So the
    placeholder's help is kept and everything else comes from the parser that
    actually owns those flags.
    """
    doc = parser_dict(root)
    placeholder = (doc.get("commands") or {}).get("guest")
    if placeholder is not None:
        entry = parser_dict(guest)
        entry["help"] = placeholder.get("help")
        doc["commands"]["guest"] = entry
    return {"schema": 1, "command": "schema", "parser": doc}


def count(doc: dict) -> tuple[int, int]:
    """(commands, options) below a parser dict -- for the run's own check."""
    commands = options = 0
    options += len(doc["options"]) + len(doc["positionals"])
    for sub in (doc.get("commands") or {}).values():
        commands += 1
        c, o = count(sub)
        commands += c
        options += o
    return commands, options
