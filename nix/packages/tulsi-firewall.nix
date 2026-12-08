# Firewall (ADR 0048): the app and `tulsi-firewall`, which change TulsiOS's
# firewalld setup as a `tulsi config` edit (History, undo) and each network's
# Home/Public profile through NetworkManager.
{
  lib,
  callPackage,
  python3Packages,
  wrapGAppsHook3,
  gobject-introspection,
  gtk3,
  tulsi-i18n ? callPackage ./tulsi-i18n.nix { },
}:

let
  root = ../../apps/tulsi-firewall;
in
python3Packages.buildPythonApplication {
  pname = "tulsi-firewall";
  version = "0.1.0";
  pyproject = true;

  src = lib.fileset.toSource {
    inherit root;
    fileset = root;
  };

  build-system = [ python3Packages.setuptools ];
  nativeBuildInputs = [
    wrapGAppsHook3
    gobject-introspection
  ];
  buildInputs = [ gtk3 ];
  dependencies = [
    python3Packages.pygobject3
    tulsi-i18n
  ];

  nativeCheckInputs = [ python3Packages.pytestCheckHook ];
  pythonImportsCheck = [
    "tulsi_firewall.cli"
    "tulsi_firewall.app"
  ];

  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}")
  '';

  postInstall = ''
    install -Dm644 data/org.tulsi.Firewall.desktop -t $out/share/applications
    # At login, on every desktop: asks about each network nobody has classified yet.
    install -Dm644 data/tulsi-firewall-prompt.desktop -t $out/etc/xdg/autostart
  '';

  meta = {
    description = "TulsiOS's simple firewall app: Home and Public networks, allowed apps and ports";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "tulsi-firewall";
  };
}
