"""List models for the QML pages: packages (with everything a row shows) and plain rows."""

from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import QAbstractListModel, QByteArray, QModelIndex, Qt, Signal, Property

from tulsi_software import toolkits
from tulsi_software.model import Package, donation

PACKAGE_ROLES = (
    "attr", "title", "subtitle", "description", "installed", "local", "kept", "unfree",
    "canTry", "mainProgram", "mark", "markTip", "donateUrl", "donateWho", "iconName",
)
FALLBACK_ICON = "package-x-generic"


_available: set[str] | None = None


def icon_dirs() -> list[str]:
    """Where icon themes and pixmaps are: $XDG_DATA_HOME, $XDG_DATA_DIRS, ~/.icons."""
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    data = [home, *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    return [os.path.expanduser("~/.icons")] + [os.path.join(d, "icons") for d in data if d] + \
        [os.path.join(d, "pixmaps") for d in data if d]


def available_icons(dirs: list[str] | None = None) -> set[str]:
    """Every icon name in any theme (or pixmaps), listed once.

    Asking the icon loader instead costs, for each name a theme lacks (most apps
    have no icon installed), a search through every size of every theme; on
    SonicDE, through KDE's icon loader, a category page took many seconds."""
    names: set[str] = set()

    def add(folder: str) -> None:
        try:
            entries = os.listdir(folder)
        except OSError:
            return
        for f in entries:
            stem, ext = os.path.splitext(f)
            if ext in (".png", ".svg", ".svgz", ".xpm"):
                names.add(stem)

    def subdirs(folder: str) -> list[str]:
        try:
            return [os.path.join(folder, d) for d in os.listdir(folder)]
        except OSError:
            return []

    # Only app icons, where themes keep them: THEME/SIZE/apps or THEME/apps/SIZE.
    for top in dirs if dirs is not None else icon_dirs():
        if os.path.basename(top) == "pixmaps":
            add(top)
            continue
        for theme in subdirs(top):
            for sub in subdirs(theme):
                if os.path.basename(sub) == "apps":
                    for size in subdirs(sub):
                        add(size)
                else:
                    add(os.path.join(sub, "apps"))
    return names


def icon_name(names: tuple[str, ...]) -> str:
    """The first of these the icon themes have (as the GTK rows pick), else a generic one."""
    global _available
    if _available is None:
        _available = available_icons()
    return next((n for n in names if n in _available), FALLBACK_ICON)


def package_row(package: Package, kept: bool = False) -> dict[str, Any]:
    """What a package row shows, as plain values for QML."""
    mark = toolkits.current().mark(package.attr)
    gift = donation(package)
    return {
        "attr": package.attr,
        "title": package.title,
        "subtitle": package.subtitle,
        "description": package.description,
        "installed": package.installed,
        "local": package.local,
        "kept": kept,
        "unfree": package.unfree,
        "canTry": package.can_try,
        "mainProgram": package.main_program,
        "mark": mark[0] if mark else "",
        "markTip": mark[1] if mark else "",
        "donateUrl": gift["url"] if gift else "",
        "donateWho": gift["who"] if gift else "",
        # The theme's icon by name, the attribute's last part, then the generic one:
        # looked up when the row is shown (PackageModel.data).
        "iconNames": tuple(n for n in (package.pname, package.attr.rsplit(".", 1)[-1]) if n),
    }


class RowModel(QAbstractListModel):
    """Rows of plain values; roles are the keys given at construction."""

    countChanged = Signal()

    def __init__(self, roles: tuple[str, ...], parent=None):
        super().__init__(parent)
        self._roles = roles
        self._rows: list[dict[str, Any]] = []

    def roleNames(self):  # noqa: N802 - Qt API
        return {Qt.UserRole + i: QByteArray(name.encode()) for i, name in enumerate(self._roles)}

    def rowCount(self, parent=QModelIndex()):  # noqa: N802, B008 - Qt API
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        i = role - Qt.UserRole
        if 0 <= i < len(self._roles):
            return self._rows[index.row()].get(self._roles[i])
        return None

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._rows)

    def rows(self) -> list[dict[str, Any]]:
        return list(self._rows)

    def reset(self, rows: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self._rows = list(rows)
        self.endResetModel()
        self.countChanged.emit()

    def append(self, row: dict[str, Any]) -> None:
        self.insert(len(self._rows), row)

    def insert(self, position: int, row: dict[str, Any]) -> None:
        position = max(0, min(position, len(self._rows)))
        self.beginInsertRows(QModelIndex(), position, position)
        self._rows.insert(position, row)
        self.endInsertRows()
        self.countChanged.emit()

    def update(self, position: int, changes: dict[str, Any]) -> None:
        if 0 <= position < len(self._rows):
            self._rows[position].update(changes)
            index = self.index(position, 0)
            self.dataChanged.emit(index, index)

    def find(self, key: str, value: Any) -> int:
        return next((i for i, r in enumerate(self._rows) if r.get(key) == value), -1)


class PackageModel(RowModel):
    """Package rows; installed and kept follow the system state."""

    def __init__(self, parent=None):
        super().__init__(PACKAGE_ROLES, parent)

    def data(self, index, role=Qt.DisplayRole):
        if role - Qt.UserRole == PACKAGE_ROLES.index("iconName") and index.isValid():
            return icon_name(self._rows[index.row()]["iconNames"])
        return super().data(index, role)

    def set_packages(self, packages: list[Package], installed: set[str], kept: set[str] = frozenset()) -> None:
        for p in packages:
            p.installed = p.attr in installed
        self.reset([package_row(p, p.attr in kept) for p in packages])

    def add_package(self, package: Package, installed: set[str], position: int | None = None,
                    kept: set[str] = frozenset()) -> None:
        package.installed = package.attr in installed
        row = package_row(package, package.attr in kept)
        if position is None:
            self.append(row)
        else:
            self.insert(position, row)

    def replace_package(self, attr: str, package: Package, installed: set[str],
                        kept: set[str] = frozenset()) -> None:
        """A placeholder row (a bare attribute) gets the package's details."""
        position = self.find("attr", attr)
        if position >= 0:
            package.installed = package.attr in installed
            self.update(position, package_row(package, package.attr in kept))

    def sync(self, installed: set[str], kept: set[str] = frozenset()) -> None:
        """Installed and kept after a change (and the Try button, which needs not installed)."""
        for i, row in enumerate(self._rows):
            now = row["attr"] in installed
            keep = row["attr"] in kept
            if row["installed"] != now or row["kept"] != keep:
                # Package.can_try: free, from nixpkgs, not installed, with a program.
                can_try = not now and bool(row["mainProgram"]) and not (row["unfree"] or row["local"])
                self.update(i, {"installed": now, "kept": keep, "canTry": can_try})
