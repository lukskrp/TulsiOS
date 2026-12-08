# File History and the TulsiOS Welcome window (ADR 0027): earlier versions of
# files from /home's snapshots, and the first-login window that offers them.
# Also Agent Activity (ADR 0055) and Bring Your Things from Windows (ADR 0058).
{
  lib,
  callPackage,
  python3Packages,
  wrapGAppsHook3,
  gobject-introspection,
  gtk3,
  glib,
  trash-cli,
  snapper,
  xdg-utils,
  udisks,
  util-linux,
  xdg-user-dirs,
  tulsi-i18n ? callPackage ./tulsi-i18n.nix { },
}:

let
  root = ../../apps/ocimum-file-history;
in
python3Packages.buildPythonApplication {
  pname = "ocimum-file-history";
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
    "ocimum_file_history.history"
    "ocimum_file_history.welcome"
    "ocimum_file_history.agent_activity"
    "ocimum_file_history.windows_import"
  ];

  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=(
      "''${gappsWrapperArgs[@]}"
      --suffix PATH : ${
        lib.makeBinPath [
          glib # gio trash
          trash-cli
          snapper
          xdg-utils
          udisks # udisksctl: mount Windows read-only (ADR 0058)
          util-linux # lsblk
          xdg-user-dirs
        ]
      }
    )
  '';

  postInstall = ''
    install -Dm644 data/org.tulsi.FileHistory.desktop data/org.tulsi.Welcome.desktop \
      data/org.tulsi.AgentActivity.desktop data/org.tulsi.WindowsImport.desktop \
      -t $out/share/applications
    install -Dm644 data/tulsi-welcome-autostart.desktop $out/etc/xdg/autostart/tulsi-welcome.desktop
    install -Dm644 data/file-history.nemo_action -t $out/share/nemo/actions
    install -Dm644 data/file-history-servicemenu.desktop $out/share/kio/servicemenus/tulsi-file-history.desktop
  '';

  meta = {
    description = "File History and the TulsiOS Welcome window";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "ocimum-file-history";
  };
}
