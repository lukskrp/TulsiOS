# tulsi-home (ADR 0064): the home system, an Arch Linux userland in ~/.local/system
# for software installed just for one person (Arch's repositories and the AUR),
# run in rootless bubblewrap namespaces, with a snapshot before every change.
{
  lib,
  callPackage,
  fetchurl,
  python3Packages,
  bubblewrap,
  libarchive,
  btrfs-progs,
  git,
  coreutils,
  desktop-file-utils,
  tulsi-i18n ? callPackage ./tulsi-i18n.nix { },
}:

let
  root = ../../apps/tulsi-home;
  # The Arch Linux bootstrap each TulsiOS release starts home systems from; the
  # first change brings it up to date. Bump it now and then (any month's
  # archlinux-bootstrap-x86_64.tar.zst in archive.archlinux.org/iso/).
  bootstrap = {
    url = "https://archive.archlinux.org/iso/2026.12.01/archlinux-bootstrap-x86_64.tar.zst";
    hash = "sha256-mq6SYfPLu+w5b3PKAXODTw9FHjNnmtdT8agKDex+6ww=";
  };
  # The hash as hex, which is what tulsi-home checks the download against.
  bootstrapSha256 = builtins.convertHash {
    inherit (bootstrap) hash;
    toHashFormat = "base16";
  };
in
python3Packages.buildPythonApplication {
  pname = "tulsi-home";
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
    libarchive
  ];
  pythonImportsCheck = [ "tulsi_home.cli" ];

  makeWrapperArgs = [
    "--set-default"
    "TULSI_HOME_BWRAP"
    "${bubblewrap}/bin/bwrap"
    "--set-default"
    "TULSI_HOME_BSDTAR"
    "${libarchive}/bin/bsdtar"
    "--set-default"
    "TULSI_HOME_BTRFS"
    "${btrfs-progs}/bin/btrfs"
    "--set-default"
    "TULSI_HOME_GIT"
    "${git}/bin/git"
    "--set-default"
    "TULSI_HOME_BOOTSTRAP_URL"
    bootstrap.url
    "--set-default"
    "TULSI_HOME_BOOTSTRAP_SHA256"
    bootstrapSha256
    "--suffix"
    "PATH"
    ":"
    (lib.makeBinPath [
      coreutils
      desktop-file-utils
    ])
  ];

  passthru = {
    inherit bootstrap;
    # For tests (no internet there): the same tarball, from the Nix store.
    bootstrapTarball = fetchurl bootstrap;
  };

  meta = {
    description = "The home system: software just for you, from Arch Linux and the AUR, in ~/.local/system";
    license = lib.licenses.mit;
    platforms = [ "x86_64-linux" ];
    mainProgram = "tulsi-home";
  };
}
