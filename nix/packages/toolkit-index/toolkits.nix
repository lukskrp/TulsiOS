# Which toolkit each of these packages is made with, from the inputs its own
# derivation names (and its `unwrapped` one's, for wrappers): JSON, attribute
# name to "gtk", "qt" or "both". Packages naming neither are left out.
{
  nixpkgsSrc,
  attrsFile,
}:
let
  pkgs = import nixpkgsSrc {
    config.allowUnfree = true;
    config.allowAliases = false;
  };
  inherit (pkgs) lib;
  qt = [
    "qtbase"
    "qtdeclarative"
    "qtwebengine"
    "qtwayland"
    "wrap-qt5-apps-hook"
    "wrap-qt6-apps-hook"
    "pyqt5"
    "pyqt6"
    "pyside2"
    "pyside6"
  ];
  gtk = [
    "gtk+"
    "gtk+3"
    "gtk2"
    "gtk3"
    "gtk4"
    "libadwaita"
    "gtkmm"
    "gtkmm3"
    "gtkmm4"
  ];
  nameOf =
    x: if builtins.isAttrs x then x.pname or (builtins.parseDrvName (x.name or "")).name else "";
  inputsOf =
    p:
    lib.flatten [
      (p.buildInputs or [ ])
      (p.nativeBuildInputs or [ ])
      (p.propagatedBuildInputs or [ ])
    ];
  kind =
    attr:
    let
      r = builtins.tryEval (
        let
          p = lib.attrByPath (lib.splitString "." attr) null pkgs;
          inner = if builtins.isAttrs (p.unwrapped or null) then inputsOf p.unwrapped else [ ];
          names = map nameOf (inputsOf p ++ inner);
          q = lib.any (n: builtins.elem n qt) names;
          g = lib.any (n: builtins.elem n gtk) names;
        in
        if !(builtins.isAttrs p) then
          ""
        else if q && g then
          "both"
        else if q then
          "qt"
        else if g then
          "gtk"
        else
          ""
      );
    in
    if r.success then r.value else "";
in
lib.filterAttrs (_: v: v != "") (
  lib.genAttrs (builtins.fromJSON (builtins.readFile attrsFile)) kind
)
