# PySide6 with only what the Qt Software Center uses (ADR 0066). The stock package
# binds every Qt module it can find, and on Linux adds QtWebEngine (about 420 MB),
# QtMultimedia and more. This one needs nothing SonicDE doesn't already have: qtbase,
# qtdeclarative and qtsvg, the same Qt builds as Sonic's (python3Packages.qt6 is pkgs.qt6).
# QtQuick needs QtOpenGL's binding.
{ python3Packages }:

let
  qt6 = python3Packages.qt6;
in
python3Packages.pyside6.overrideAttrs (old: {
  pname = "pyside6-slim";
  buildInputs = [
    python3Packages.ninja
    python3Packages.packaging
    python3Packages.setuptools
    qt6.qtbase
    qt6.qtdeclarative
    qt6.qtsvg
  ];
  cmakeFlags = old.cmakeFlags ++ [
    "-DMODULES=Core;Gui;Widgets;DBus;Network;OpenGL;Qml;Quick;QuickControls2;Svg"
  ];
  meta = old.meta // {
    description = "Python bindings for Qt, only the modules the Qt Software Center uses";
  };
})
