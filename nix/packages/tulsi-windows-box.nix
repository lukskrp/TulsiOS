# Windows Box (ADR 0060): the app and `tulsi-windows-box`, which set up a
# Windows virtual machine (dockur/windows under rootless Podman) and open its
# programs as ordinary windows through FreeRDP's RemoteApp.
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
  root = ../../apps/tulsi-windows-box;
in
python3Packages.buildPythonApplication {
  pname = "tulsi-windows-box";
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
    "tulsi_windows_box.cli"
    "tulsi_windows_box.window"
  ];

  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}")
  '';

  postInstall = ''
    install -Dm644 data/org.tulsi.WindowsBox.desktop -t $out/share/applications
  '';

  meta = {
    description = "Windows Box: a Windows virtual machine whose programs open as ordinary windows";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "tulsi-windows-box";
  };
}
