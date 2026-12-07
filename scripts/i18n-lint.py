#!/usr/bin/env python3
"""Checks the translatable strings of TulsiOS' Python apps (ADR 0024).

Errors (always exit 1):
  - _(), ngettext() or pgettext() given an f-string, a concatenation or a
    variable: xgettext can't extract those. Use named placeholders instead:
    _("Restore {name}?").format(name=path.name)
  - a formatted string (f-string) shown in a UI call: same fix.

Unmarked (reported; exit 1 with --strict):
  - a plain English literal passed to a UI call (a label, title, button,
    dialog text, help text) that is not wrapped in _().

usage: scripts/i18n-lint.py [--strict] [PATH ...]     (default: apps/)
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MARKERS = {"_", "N_", "ngettext", "pgettext"}

# Calls whose positional arguments are shown to the person.
UI_FUNCS = {
    "Label", "Button", "CheckButton", "ToggleButton", "MenuItem",
    "QLabel", "QPushButton", "QCheckBox", "QAction", "QMessageBox", "QMenu",
    "set_label", "set_title", "set_markup", "set_text", "set_tooltip_text",
    "set_subtitle", "add_button", "format_second_markup", "set_secondary_text",
    "setText", "setWindowTitle", "setToolTip", "setPlaceholderText", "setStatusTip",
    "notify", "_label",
    "add_argument_group",
}

# Keyword arguments whose string values are shown to the person.
UI_KEYWORDS = {"label", "title", "text", "tooltip_text", "markup", "subtitle",
               "secondary_text", "help", "description", "epilog", "placeholder_text"}


def func_name(node: ast.AST) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def is_plain_text(node: ast.AST) -> bool:
    return (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and any(c.isalpha() for c in node.value))


def check_file(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    unmarked: list[str] = []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as e:
        return [f"{path}:{e.lineno}: ERROR syntax: {e.msg}"], []
    rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = func_name(node.func)
        where = f"{rel}:{node.lineno}"
        if name in MARKERS:
            # Index of the translatable argument: pgettext(ctx, msg), ngettext(s, p, n).
            positions = {"_": [0], "N_": [0], "ngettext": [0, 1], "pgettext": [1]}[name]
            for i in positions:
                if i < len(node.args):
                    arg = node.args[i]
                    if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
                        errors.append(f"{where}: ERROR {name}() needs a plain string literal, "
                                      f"not {type(arg).__name__}; use named placeholders with .format()")
            continue
        if name in UI_FUNCS:
            values = list(node.args) + [kw.value for kw in node.keywords]
        else:
            values = [kw.value for kw in node.keywords if kw.arg in UI_KEYWORDS]
        for value in values:
            if isinstance(value, ast.JoinedStr) and any(
                    isinstance(p, ast.Constant) and any(c.isalpha() for c in str(p.value))
                    for p in value.values):
                errors.append(f"{where}: ERROR f-string shown in UI ({name}); "
                              "wrap a plain string in _() and use .format(named=...)")
            elif is_plain_text(value) and (name in UI_FUNCS or any(
                    kw.value is value and kw.arg in UI_KEYWORDS for kw in node.keywords)):
                unmarked.append(f"{where}: unmarked UI string {value.value!r}")
    return errors, unmarked


def main(argv: list[str]) -> int:
    strict = "--strict" in argv
    targets = [Path(a) for a in argv if a != "--strict"] or [ROOT / "apps"]
    files: list[Path] = []
    for target in targets:
        files += [target] if target.is_file() else sorted(target.rglob("*.py"))
    files = [f for f in files if "tests" not in f.parts and "__pycache__" not in f.parts]
    errors: list[str] = []
    unmarked: list[str] = []
    for f in files:
        e, u = check_file(f)
        errors += e
        unmarked += u
    for line in errors + unmarked:
        print(line)
    print(f"{len(files)} files: {len(errors)} errors, {len(unmarked)} unmarked UI strings")
    return 1 if errors or (strict and unmarked) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
