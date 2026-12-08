# The Software Center on SonicDE (ADR 0066): PySide6 and Kirigami, over the same
# catalogue and view-model as Ocimum's GTK one (tulsi-software-core). It installs
# the same command and menu entries, so SonicDE's panel, the notifications and the
# other TulsiOS tools open it as they open the GTK one.
#
# Kirigami and the desktop style are Sonic's own builds (sonicPackages), whatever
# kdePackages is where this is evaluated.
{
  lib,
  callPackage,
  python3Packages,
  sonicPackages,
  dbus,
  gettext,
  tulsi-i18n ? callPackage ./tulsi-i18n.nix { },
}:

let
  root = ../../apps/sonic-software-center;
  qt6 = python3Packages.qt6;
  pyside6 = callPackage ./pyside6-slim.nix { };
  core = callPackage ./tulsi-software-core.nix { };
  # sonicPackages.kirigami only propagates; the QML module is in .unwrapped.
  kirigami = sonicPackages.kirigami.unwrapped;
  qmlModules = [
    qt6.qtdeclarative
    qt6.qtsvg
    kirigami
    sonicPackages.qqc2-desktop-style
  ];
  po = lib.fileset.toSource {
    root = ../../po;
    fileset = lib.fileset.fileFilter (f: f.hasExt "po") ../../po;
  };
in
python3Packages.buildPythonApplication {
  pname = "sonic-software-center";
  version = "0.1.0";
  pyproject = true;

  src = lib.fileset.toSource {
    inherit root;
    fileset = root;
  };

  build-system = [ python3Packages.setuptools ];

  nativeBuildInputs = [
    qt6.wrapQtAppsHook
    gettext
  ];
  buildInputs = [ qt6.qtbase ] ++ qmlModules;
  dependencies = [
    pyside6
    python3Packages.jeepney
    core
    tulsi-i18n
  ];

  # The tests load every page with Kirigami, offscreen, against a fake tulsid on
  # a private session bus.
  nativeCheckInputs = [
    python3Packages.pytestCheckHook
    dbus
  ];
  preCheck = ''
    export HOME=$TMPDIR QT_QPA_PLATFORM=offscreen QT_QUICK_CONTROLS_STYLE=Basic
    export QT_PLUGIN_PATH=${qt6.qtbase}/${qt6.qtbase.qtPluginPrefix}:${qt6.qtsvg}/${qt6.qtbase.qtPluginPrefix}
    export NIXPKGS_QT6_QML_IMPORT_PATH=${lib.makeSearchPath qt6.qtbase.qtQmlPrefix qmlModules}
    export DBUS_CONFIG=${dbus}/share/dbus-1/session.conf
    export TULSI_AGENT_CLIS=${../../data/agent-clis.json}
  '';
  pythonImportsCheck = [ "sonic_software_center.store" ];

  # Wrap once: Python's wrapper plus Qt's (plugins and QML modules).
  dontWrapQtApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${qtWrapperArgs[@]}")
    makeWrapperArgs+=(--set-default TULSI_AGENT_CLIS ${../../data/agent-clis.json})
  '';

  postInstall = ''
    install -Dm644 data/org.tulsi.SoftwareCenter.desktop -t $out/share/applications
    # The AI Agents shortcut (ADR 0023), with Name[xx]= etc. from each po/xx.po.
    mkdir -p po && cp -r ${po}/. po/ && chmod -R u+w po
    find po -maxdepth 1 -name '*.po' -printf '%f\n' | sed 's/\.po$//' | sort > po/LINGUAS
    if [ -s po/LINGUAS ]; then
      msgfmt --desktop --template=data/org.tulsi.AIAgents.desktop.in -d po \
        -o $out/share/applications/org.tulsi.AIAgents.desktop
    else
      install -Dm644 data/org.tulsi.AIAgents.desktop.in $out/share/applications/org.tulsi.AIAgents.desktop
    fi
    install -Dm644 ${../../apps/ocimum-software-center/data/org.tulsi.AIAgents.svg} \
      $out/share/icons/hicolor/scalable/apps/org.tulsi.AIAgents.svg
  '';

  passthru = { inherit pyside6 core; };

  meta = {
    description = "Install and remove software on TulsiOS without writing Nix (SonicDE, Qt)";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "ocimum-software-center";
  };
}
