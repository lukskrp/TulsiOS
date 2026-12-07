# TulsiOS's own tools and apps. Forked upstream software (Ocimum Desktop,
# GTK3-O) lives in tulsipkgs, the nixpkgs fork this flake builds on.
{ nixpkgs-src }:
final: prev: {
  tulsi-tools = final.callPackage ../packages/tulsi-tools.nix { };
  tulsi-package-index = final.callPackage ../packages/package-index.nix { nixpkgsSrc = nixpkgs-src; };
  tulsi-program-index = final.callPackage ../packages/program-index.nix { };
  tulsi-toolkit-index = final.callPackage ../packages/toolkit-index {
    nixpkgsSrc = nixpkgs-src;
    packageIndex = final.tulsi-package-index;
  };
  ocimum-software-center = final.callPackage ../packages/ocimum-software-center.nix { };
  # The Software Center's shared core, and its Qt version for SonicDE (ADR 0066).
  tulsi-software-core = final.callPackage ../packages/tulsi-software-core.nix { };
  sonic-software-center = final.callPackage ../packages/sonic-software-center.nix { };
  tulsi-terminal = final.callPackage ../packages/tulsi-terminal.nix { };
  ocimum-nix-editor = final.callPackage ../packages/ocimum-nix-editor.nix { };
  ocimum-themes = final.callPackage ../packages/ocimum-themes.nix { };
  ocimum-file-history = final.callPackage ../packages/ocimum-file-history.nix { };
  tulsi-wiki = final.callPackage ../packages/tulsi-wiki.nix { };
  tulsi-drivers = final.callPackage ../packages/tulsi-drivers.nix { };
  tulsi-firewall = final.callPackage ../packages/tulsi-firewall.nix { };
  tulsi-windows-box = final.callPackage ../packages/tulsi-windows-box.nix { };
  tulsi-express = final.callPackage ../packages/tulsi-express.nix { };
  tulsi-run = final.callPackage ../packages/tulsi-run.nix { };
  tulsi-home = final.callPackage ../packages/tulsi-home.nix { };
  tulsi-update-manager = final.callPackage ../packages/tulsi-update-manager.nix { };
  tulsi-i18n = final.callPackage ../packages/tulsi-i18n.nix { };
  tulsios-locale = final.callPackage ../packages/tulsios-locale.nix { };
  tulsi-backup = final.callPackage ../packages/tulsi-backup.nix { };
  tulsi-stick = final.callPackage ../packages/tulsi-stick.nix { };
  ocimum-assistant = final.callPackage ../packages/ocimum-assistant.nix { };
  tulsi-file-tools = final.callPackage ../packages/tulsi-file-tools.nix { };
  ocimum-greeter = final.callPackage ../packages/ocimum-greeter.nix { };
  tulsi-installer = final.callPackage ../packages/tulsi-installer.nix { };
  calamares-tulsios-extensions = final.callPackage ../packages/calamares-tulsios-extensions.nix { };
  # Chromecast pulls the stream from an HTTP server on a random port upstream;
  # TulsiOS pins it to TCP 7237 so tulsi.networkDisplays can open it (ADR 0045).
  gnome-network-displays = prev.gnome-network-displays.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [ ../packages/gnome-network-displays-chromecast-port.patch ];
  });
  # PhotoGIMP (Diolinux): GIMP's config set to look and feel like Photoshop.
  photogimp = final.callPackage ../packages/photogimp.nix { };
  # A single GIMP everywhere (Featured page and the installer's extra): the
  # wrapper seeds PhotoGIMP into the person's GIMP config on first launch, then
  # leaves their layout alone (ADR 0046).
  # A shell wrapper around GIMP's own: GIMP's is a C wrapper (makeBinaryWrapper),
  # which has no --run.
  gimp = prev.gimp.overrideAttrs (old: {
    nativeBuildInputs = (old.nativeBuildInputs or [ ]) ++ [ final.makeShellWrapper ];
    postFixup = (old.postFixup or "") + ''
      wrapProgramShell $out/bin/gimp --run "${final.photogimp}/share/photogimp/seed-photogimp"
    '';
  });
}
