# Which toolkit each package in the package index is made with (ADR 0065), for the
# Software Center's marks: JSON, attribute name to "gtk", "qt" or "both". Packages
# that name neither (command-line tools, Electron apps, …) are left out.
#
# Read from each package's own inputs (qtbase or wrapQtAppsHook; gtk3, gtk4 or
# libadwaita), not its closure: pure evaluation, no builds, a few minutes for all of
# nixpkgs. extra.json adds wrappers whose inputs don't show it (Lutris' FHS
# environment). Built once on the build host and cached, like the package index.
{
  runCommand,
  nix,
  python3,
  nixpkgsSrc,
  packageIndex,
}:

runCommand "tulsi-toolkit-index"
  {
    nativeBuildInputs = [
      nix
      python3
    ];
  }
  ''
    export NIX_STATE_DIR=$TMPDIR NIX_PATH= HOME=$TMPDIR
    python3 ${./classify.py} ${./toolkits.nix} ${nixpkgsSrc} ${packageIndex} ${./extra.json} $out
  ''
