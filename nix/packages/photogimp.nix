# PhotoGIMP (Diolinux): GIMP set up to look and feel like Photoshop — its tools
# in Photoshop's order, Photoshop's shortcuts (V, Ctrl+J, Ctrl+T, …) and a
# Photoshop-like panel arrangement (TulsiOS ADR 0046).
#
# Upstream ships one config set (.config/GIMP/3.0) that its install.sh copies
# into the config dir GIMP reports. This package carries that set plus the
# seed script the gimp wrapper runs before GIMP starts.
{
  lib,
  stdenvNoCC,
  fetchzip,
  gimp,
}:

stdenvNoCC.mkDerivation {
  pname = "photogimp";
  # No release past 3.1; this is master with GIMP 3.2 support (Oct 2026).
  version = "unstable-2026-10-25";

  src = fetchzip {
    url = "https://github.com/Diolinux/PhotoGIMP/archive/fc61a8f4518eaf18659b749e9464ff32b6607739.tar.gz";
    # fetchzip hashes the unpacked tree, not the tarball.
    hash = "sha256-JjK9W59xauzjl88aN1666gCJwUbKurrddFt9rGSMONQ=";
  };

  installPhase = ''
    runHook preInstall
    mkdir -p $out/share/photogimp
    cp -a .config/GIMP/3.0 $out/share/photogimp/config
    install -Dm755 ${./seed-photogimp.sh} $out/share/photogimp/seed-photogimp
    substituteInPlace $out/share/photogimp/seed-photogimp \
      --replace-fail "@APPVERSION@" "${gimp.appVersion}"
    runHook postInstall
  '';

  meta = {
    description = "GIMP set up to look and feel like Photoshop (Diolinux PhotoGIMP)";
    homepage = "https://github.com/Diolinux/PhotoGIMP";
    license = lib.licenses.gpl3Plus;
    platforms = lib.platforms.linux;
  };
}
