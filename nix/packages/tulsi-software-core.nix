# What both Software Centers share (ADR 0066): the catalogue (featured, categories,
# AI agents, web apps, donations), the view-model, toolkit marks, the home-system and
# Express wrappers, tulsi-adopt's command line, recipes and wizard texts, and
# tulsi-ai-check / tulsi-webapp. No GTK, no Qt.
{
  lib,
  callPackage,
  python3Packages,
  tulsi-i18n ? callPackage ./tulsi-i18n.nix { },
}:

let
  root = ../../apps/tulsi-software-core;
in
python3Packages.buildPythonPackage {
  pname = "tulsi-software-core";
  version = "0.1.0";
  pyproject = true;

  src = lib.fileset.toSource {
    inherit root;
    fileset = root;
  };

  build-system = [ python3Packages.setuptools ];
  dependencies = [ tulsi-i18n ];

  nativeCheckInputs = [ python3Packages.pytestCheckHook ];
  preCheck = ''
    export TULSI_AGENT_CLIS=${../../data/agent-clis.json}
  '';
  pythonImportsCheck = [
    "tulsi_software.model"
    "tulsi_software.categories"
    "tulsi_software.adopt"
    "tulsi_software.recipe"
  ];

  meta = {
    description = "The TulsiOS Software Centers' shared, toolkit-free logic and catalogue";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
  };
}
