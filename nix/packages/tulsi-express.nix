# tulsi-express (ADR 0061): the newest agents and tools right away, installed by mise
# into ~/Express, with a history and Undo, and agents that still start under Starah.
{
  lib,
  callPackage,
  python3Packages,
  git,
  libnotify,
  tulsi-i18n ? callPackage ./tulsi-i18n.nix { },
}:

let
  root = ../../apps/tulsi-express;
  env = callPackage ./tulsi-express-env.nix { };
in
python3Packages.buildPythonApplication {
  pname = "tulsi-express";
  version = "0.1.0";
  pyproject = true;

  src = lib.fileset.toSource {
    inherit root;
    fileset = root;
  };

  build-system = [ python3Packages.setuptools ];
  dependencies = [ tulsi-i18n ];

  nativeCheckInputs = [
    python3Packages.pytestCheckHook
    git
  ];
  pythonImportsCheck = [ "tulsi_express.cli" ];

  makeWrapperArgs = [
    "--set-default"
    "TULSI_EXPRESS_ENV"
    "${env}/bin/tulsi-express-env"
    "--set-default"
    "TULSI_AGENT_CLIS"
    "${../../data/agent-clis.json}"
    "--prefix"
    "PATH"
    ":"
    (lib.makeBinPath [
      git
      libnotify
    ])
  ];

  passthru = { inherit env; };

  meta = {
    description = "Express: the newest agents and tools right away, in ~/Express, with mise";
    license = lib.licenses.mit;
    platforms = [ "x86_64-linux" ];
    mainProgram = "tulsi-express";
  };
}
