# TulsiOS' translation helper (ADR 0024): the tulsi_i18n module that the Python
# apps import for _(), ngettext() and N_(). The catalogue is tulsios-locale.
{
  lib,
  python3Packages,
}:

let
  root = ../../apps/tulsi-i18n;
in
python3Packages.buildPythonPackage {
  pname = "tulsi-i18n";
  version = "0.1.0";
  pyproject = true;

  src = lib.fileset.toSource {
    inherit root;
    fileset = root;
  };

  build-system = [ python3Packages.setuptools ];
  pythonImportsCheck = [ "tulsi_i18n" ];

  meta = {
    description = "TulsiOS' gettext helper for its apps' strings";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
  };
}
