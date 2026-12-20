{
  description = "TulsiOS — a NixOS-based distribution with the Ocimum Desktop";

  inputs = {
    # tulsipkgs: TulsiOS's fork of nixpkgs (Ocimum Desktop, GTK3-O, …).
    # Branch tulsi-unstable = upstream nixos-unstable + TulsiOS packages.
    nixpkgs.url = "github:lukskrp/tulsipkgs/tulsi-unstable";
    # Starah: levels of privilege for AI agents (ADR 0011).
    starah = {
      url = "github:lukskrp/starah";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    # Lanzaboote: Secure Boot with the computer's own keys (ADR 0063), off unless
    # the person turns it on in Drivers. Pinned to a release.
    lanzaboote = {
      url = "github:nix-community/lanzaboote/v1.2.0";
      inputs.nixpkgs.follows = "nixpkgs";
      # Only its own development checks use it.
      inputs.pre-commit.follows = "";
    };
  };

  outputs =
    {
      self,
      nixpkgs,
      starah,
      lanzaboote,
      ...
    }:
    let
      lib = nixpkgs.lib;
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems =
        f:
        lib.genAttrs systems (
          system:
          f (
            import nixpkgs {
              inherit system;
              overlays = [ self.overlays.default ];
            }
          )
        );
    in
    {
      # Adds TulsiOS packages to any nixpkgs.
      overlays.default = import ./nix/overlays { nixpkgs-src = nixpkgs.outPath; };

      # All TulsiOS NixOS modules (tulsi.state, tulsi.daemon, ocimum.*, ...),
      # plus defaults that need this flake's inputs.
      nixosModules.default =
        {
          config,
          lib,
          pkgs,
          ...
        }:
        {
          imports = [
            ./nix/modules
            starah.nixosModules.default
            lanzaboote.nixosModules.lanzaboote
          ];
          # A bootstrapped system flake uses this source tree as its input…
          tulsi.daemon.bootstrap.source = lib.mkDefault self.outPath;
          # …and installed machines follow the release branch, pinned to it (ADR 0017).
          # A tree with uncommitted changes has no revision: the pin still finds this
          # source by its narHash; only `tulsi upgrade` would see an unknown revision.
          tulsi.installer.sourceInfo = lib.mkDefault {
            rev = self.rev or "0000000000000000000000000000000000000000";
            inherit (self) narHash lastModified;
          };
          # …and needs the pinned inputs' sources to evaluate offline (as does the
          # installer, which builds the new system from the same flake).
          system.extraDependencies =
            lib.mkIf (config.tulsi.daemon.bootstrap.enable || config.tulsi.installer.enable)
              [
                nixpkgs.outPath
                starah.outPath
                # Secure Boot's boot loader tool is built from these (ADR 0063).
                lanzaboote.outPath
                lanzaboote.inputs.crane.outPath
                lanzaboote.inputs.rust-overlay.outPath
              ];
          # What each installer extra downloads (per-extra manifests for the
          # online check, ADR 0047). Pure evaluation: no builds, no network.
          tulsi.installer.extrasClosures = lib.mkDefault (
            pkgs.callPackage ./nix/lib/extras-closures.nix { inherit self; }
          );
          # The pinned nixpkgs, for tulsi-mcp's packaging tools (agent-built local packages).
          environment.etc."tulsi/nixpkgs".source = nixpkgs.outPath;
          tulsi.daemon.packageIndex = lib.mkDefault (
            pkgs.callPackage ./nix/packages/package-index.nix { nixpkgsSrc = nixpkgs.outPath; }
          );
          # Which program comes from which package, for matching (ADR 0018).
          tulsi.daemon.programIndex = lib.mkDefault (pkgs.callPackage ./nix/packages/program-index.nix { });
          # Which package is made with which toolkit, for the Software Center's marks
          # (ADR 0065); over the package index in use (a test's small one, too).
          tulsi.toolkit.index = lib.mkDefault (
            pkgs.callPackage ./nix/packages/toolkit-index {
              nixpkgsSrc = nixpkgs.outPath;
              inherit (config.tulsi.daemon) packageIndex;
            }
          );
          # GTK3-O comes from tulsipkgs.
          ocimum.gtk3o.package = lib.mkDefault pkgs.gtk3-o;
        };

      packages = forAllSystems (
        pkgs:
        {
          inherit (pkgs)
            tulsi-tools
            gtk3-o
            tulsi-package-index
            tulsi-program-index
            tulsi-toolkit-index
            tulsi-terminal
            ocimum-software-center
            tulsi-software-core
            sonic-software-center
            ocimum-nix-editor
            ocimum-themes
            ocimum-file-history
            tulsi-wiki
            tulsi-drivers
            tulsi-firewall
            tulsi-windows-box
            tulsi-express
            tulsi-run
            tulsi-home
            tulsi-update-manager
            tulsi-backup
            tulsi-stick
            ocimum-assistant
            tulsi-file-tools
            ocimum-greeter
            tulsi-installer
            calamares-tulsios-extensions
            photogimp
            ;
          default = pkgs.tulsi-tools;
        }
        # The live ISO (hybrid: also the dd image for USB sticks), ADR 0016.
        // lib.optionalAttrs (pkgs.stdenv.hostPlatform.system == "x86_64-linux") {
          iso = self.nixosConfigurations.tulsi-iso.config.system.build.isoImage;
          # SonicDE installs online: each release pushes this closure to the cache (ADR 0020).
          sonic-cache = import ./nix/lib/sonic-cache.nix { inherit self pkgs; };
          cosmic-cache = import ./nix/lib/cosmic-cache.nix { inherit self pkgs; };
          kde-cache = import ./nix/lib/kde-cache.nix { inherit self pkgs; };
          dwm-cache = import ./nix/lib/dwm-cache.nix { inherit self pkgs; };
          # The installer's extra software (LibreOffice), downloaded when ticked (ADR 0032).
          extras-cache = import ./nix/lib/extras-cache.nix { inherit self pkgs; };
          # The ISO's installer: Calamares with TulsiOS's patch (ADR 0069), which no other
          # cache has. Each release pushes it, so ISO builds and CI's live-session download it.
          installer-cache = self.nixosConfigurations.tulsi-iso.config.tulsi.installer.calamares.finalPackage;
        }
      );

      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell {
          packages = with pkgs; [
            cargo
            rustc
            rustfmt
            clippy
            rust-analyzer
            nixfmt
            nil
            jq
            git
            (python3.withPackages (ps: [
              ps.pygobject3
              ps.pytest
              ps.anthropic
            ]))
            gtk3
            gtksourceview4
            nixd
            libsecret
            xapp
            gobject-introspection
          ];
          # Cargo looks up subcommands (fmt, clippy) in $CARGO_HOME/bin before
          # PATH; keep a user-wide rustup install from shadowing the pinned tools.
          shellHook = ''
            export CARGO_HOME="$PWD/.cargo-home"
          '';
        };
      });

      formatter = forAllSystems (pkgs: pkgs.nixfmt-tree);

      nixosConfigurations.tulsi-vm = lib.nixosSystem {
        modules = [
          self.nixosModules.default
          ./nix/hosts/vm
        ];
      };

      nixosConfigurations.tulsi-iso = lib.nixosSystem {
        modules = [
          self.nixosModules.default
          (import ./nix/hosts/iso { inherit self; })
        ];
      };

      checks.x86_64-linux =
        let
          pkgs = import nixpkgs {
            system = "x86_64-linux";
            overlays = [ self.overlays.default ];
          };
          test = file: pkgs.testers.runNixOSTest (import file { inherit self; });
        in
        {
          inherit (pkgs)
            tulsi-tools
            ocimum-software-center
            ocimum-nix-editor
            ocimum-themes
            tulsi-drivers
            tulsi-firewall
            tulsi-windows-box
            tulsi-express
            tulsi-run
            tulsi-home
            tulsi-update-manager
            tulsi-backup
            tulsi-stick
            ocimum-assistant
            tulsi-file-tools
            ocimum-greeter
            tulsi-installer
            calamares-tulsios-extensions
            photogimp
            ;
          gtk3-o-abi = pkgs.gtk3-o.abiCheck;
          # ADR 0023: every package on the AI Agents page is in the index, and the
          # unfree ones can be installed (tulsi.daemon.unfreeAgents). ADR 0054: the
          # Unfree section's apps are on tulsi.daemon.unfreeApps.
          ai-agents-index = pkgs.callPackage ./nix/tests/ai-agents-index.nix {
            inherit (self.nixosConfigurations.tulsi-vm.config.tulsi.daemon) unfreeAgents unfreeApps;
          };
          vm-toplevel = self.nixosConfigurations.tulsi-vm.config.system.build.toplevel;
          state-packages = test ./nix/tests/state-packages.nix;
          tulsid = test ./nix/tests/tulsid.nix;
          software-center = test ./nix/tests/software-center.nix;
          browser-extensions = test ./nix/tests/browser-extensions.nix;
          mcp = test ./nix/tests/mcp.nix;
          assistant = test ./nix/tests/assistant.nix;
          ocimum-desktop = test ./nix/tests/ocimum-desktop.nix;
          greeter-login = test ./nix/tests/ocimum-greeter.nix;
          starah-setup = test ./nix/tests/starah-setup.nix;
          # ADR 0052: Open With Starah from the file manager.
          starah-open = test ./nix/tests/starah-open.nix;
          # ADR 0055: Agent Activity (changes with their approval, session snapshots).
          agent-activity = test ./nix/tests/agent-activity.nix;
          # ADR 0058: Bring Your Things from Windows (NTFS, read-only, no overwrites).
          windows-import = test ./nix/tests/windows-import.nix;
          adopt = test ./nix/tests/adopt.nix;
          # ADR 0019: the Nix Editor with nixd, offline, and its guide.
          nix-editor = test ./nix/tests/nix-editor.nix;
          # ADR 0021: themes from palettes, on Ocimum.
          ocimum-themes-vm = test ./nix/tests/ocimum-themes.nix;
          # ADR 0022: TulsiOS skills for coding-agent CLIs.
          agent-skills = test ./nix/tests/agent-skills.nix;
          agent-skills-commands = pkgs.callPackage ./nix/tests/agent-skills-commands.nix { };
          # ADR 0025: old system versions are removed weekly.
          cleanup = test ./nix/tests/cleanup.nix;
          # ADR 0026: coding agents started in a terminal change the system through Starah.
          agent-gating = test ./nix/tests/agent-gating.nix;
          # ADR 0027: home folder snapshots, File History, the Welcome window, the trash.
          home-snapshots = test ./nix/tests/home-snapshots.nix;
          # ADR 0029: drivers take effect at the next restart, on trial; undone unless kept.
          drivers-trial = test ./nix/tests/drivers-trial.nix;
          # ADR 0056: upgrades at the next restart, kept or undone by a health check.
          safe-upgrade = test ./nix/tests/safe-upgrade.nix;
          # ADR 0029: NVIDIA's driver builds for the kernel and XLibre loads it.
          drivers-nvidia = test ./nix/tests/drivers-nvidia.nix;
          # ADR 0031: Fresh is the terminal editor; nano is gone.
          editor = test ./nix/tests/editor.nix;
          # ADR 0035: codecs for every app, and what opens what.
          codecs = test ./nix/tests/codecs.nix;
          # ADR 0036: web apps (Web App Manager, tulsi-webapp).
          webapps = test ./nix/tests/webapps.nix;
          # ADR 0037: right-click file actions.
          file-actions = test ./nix/tests/file-actions.nix;
          # ADR 0041: Lunduke Paint by default; VLC, when ticked, plays everything.
          # ADR 0046: GIMP starts with PhotoGIMP (Photoshop's layout and shortcuts).
          default-apps = test ./nix/tests/default-apps.nix;
          # ADR 0045: Network Displays casts to TVs (Miracast/Chromecast); the
          # firewall and Wi-Fi are ready once it is installed.
          network-displays = test ./nix/tests/network-displays.nix;
          # ADR 0042: applets downloaded from Cinnamon Spices run on Ocimum.
          ocimum-spices = test ./nix/tests/ocimum-spices.nix;
          # ADR 0048: firewalld with Home/Public profiles, the Firewall app.
          firewall = test ./nix/tests/firewall.nix;
          # ADR 0060: Windows Box, a Windows VM (rootless Podman, dockur) whose
          # programs open as windows through FreeRDP; stand-ins for Windows.
          windows-box = test ./nix/tests/windows-box.nix;
          # ADR 0061: Express, mise tools in ~/Express (runtimes from Nix, history and
          # undo), agents from it under Starah with ~/Express read-only.
          express = test ./nix/tests/express.nix;
          # ADR 0064: the home system, Arch Linux in ~/.local/system (pacman in a
          # rootless namespace, a PKGBUILD built by makepkg, exports, btrfs rollback).
          home-system = test ./nix/tests/home-system.nix;
          # ADR 0043: Night Light with each display's brightness and gamma; screenshots unaffected.
          night-light = test ./nix/tests/night-light.nix;
          # ADR 0050: Bluetooth and sound on dwm and Ocimum, with the install defaults.
          bluetooth-audio = test ./nix/tests/bluetooth-audio.nix;
          # ADR 0062: zram swap with the kernel tuned for it, and turned off on request.
          zram = test ./nix/tests/zram.nix;
          # ADR 0063: Secure Boot with own keys: on trial, kept, enrolled, enforced.
          secure-boot = test ./nix/tests/secure-boot.nix;
          # Mint parity for printers/scanners: CUPS drivers, Avahi, SANE+AirScan,
          # simple-scan on Ocimum/dwm and skanlite on SonicDE.
          printing-scanning = test ./nix/tests/printing-scanning.nix;
          # Update Manager + Timeshift, Tulsi-style: release checks, older
          # versions, and /home snapshots in one window.
          updater = test ./nix/tests/updater.nix;
          # Backup for people: files plus the software list, to USB and back.
          backup = test ./nix/tests/backup.nix;
          # tulsistick: write ISOs to sticks with verification, format sticks.
          usb-stick = test ./nix/tests/usb-stick.nix;
          # ADR 0020: SonicDE, the KDE-style desktop on X11.
          sonic-desktop = test ./nix/tests/sonic-desktop.nix;
          # SonicDE's Qt Software Center (ADR 0066).
          software-center-qt = test ./nix/tests/software-center-qt.nix;
          nix-guide = pkgs.callPackage ./nix/tests/nix-guide.nix { };
          # ADR 0016: the dwm session, and installing each desktop onto an empty disk.
          dwm-session = test ./nix/tests/dwm-session.nix;
          hyprland-session = test ./nix/tests/hyprland-session.nix;
          cosmic-desktop = test ./nix/tests/cosmic-desktop.nix;
          kde-desktop = test ./nix/tests/kde-desktop.nix;
          install-dwm = pkgs.testers.runNixOSTest (
            import ./nix/tests/install.nix {
              inherit self;
              desktop = "dwm";
            }
          );
          install-hyprland = pkgs.testers.runNixOSTest (
            import ./nix/tests/install.nix {
              inherit self;
              desktop = "hyprland";
            }
          );
          install-ocimum = pkgs.testers.runNixOSTest (
            import ./nix/tests/install.nix {
              inherit self;
              desktop = "ocimum";
            }
          );
          # SonicDE installs online (ADR 0020): from a cache node, not the installer's store.
          install-sonic = pkgs.testers.runNixOSTest (
            import ./nix/tests/install.nix {
              inherit self;
              desktop = "sonic";
            }
          );
          # Installing with the ISO's own reference installs, onto QEMU hardware they
          # weren't made for, in a combination neither has (dwm with UEFI).
          install-iso-references = pkgs.testers.runNixOSTest (
            import ./nix/tests/install.nix {
              inherit self;
              desktop = "hyprland";
              references = import ./nix/hosts/iso/references.nix {
                inherit self;
                testing = true;
              };
            }
          );
          # "GTK only" (ADR 0065, 0067): the ISO's Ocimum reference install with
          # tulsi.toolkit.only has nothing made with Qt. (dwm's is checked in
          # checks.default-apps.) On failure it names what refers to the Qt paths.
          gtk-only-closure =
            let
              system = builtins.head (builtins.filter (s: s.config.tulsi.toolkit.only)
                (import ./nix/hosts/iso/references.nix { inherit self; }));
            in
            assert system.config.tulsi.toolkit.only && system.config.tulsi.desktop.session == "ocimum";
            pkgs.runCommand "gtk-only-closure"
              {
                closure = pkgs.closureInfo { rootPaths = [ system.config.system.build.toplevel ]; };
              }
              ''
                re='-(qt[a-z0-9]*-[56][.]|python3[.0-9]*-(pyqt|pyside))'
                if grep -E -- "$re" $closure/store-paths > qt; then
                  echo "Qt in the GTK-only reference install (Ocimum):"
                  sed 's/^/  /' qt
                  echo "referred to by:"
                  # registration: path, hash, size, deriver, number of references, references
                  awk -v re="$re" '
                    s == 0 { p = $0; s = 1; next }
                    s < 4 { s++; next }
                    s == 4 { n = $0; s = (n > 0) ? 5 : 0; next }
                    { if ($0 ~ re && p !~ re) print "  " p " -> " $0; if (--n == 0) s = 0 }
                  ' $closure/registration | sort -u
                  exit 1
                fi
                echo "no Qt in $(wc -l < $closure/store-paths) store paths" > $out
              '';
          # The ISO's live session (Ocimum + Calamares), without building an ISO.
          live-session = test ./nix/tests/live-session.nix;
          # Wave 5.4: forked packagechooser pages (icons, checkboxes, GTK-only guard).
          calamares-pages = test ./nix/tests/calamares-pages.nix;
          # The live ISO boots (UEFI and BIOS) into the live session with Calamares.
          iso-boot = pkgs.testers.runNixOSTest (import ./nix/tests/iso-boot.nix { inherit self pkgs; });
          # A state with a local package (tulsi/pkgs/<name>/package.nix) installs it.
          local-package-eval =
            let
              system = lib.nixosSystem {
                modules = [
                  self.nixosModules.default
                  ./nix/hosts/vm
                  { tulsi.state.file = lib.mkForce ./nix/tests/local/state.json; }
                ];
              };
              names = map (p: p.pname or "") system.config.environment.systemPackages;
              kept = map (d: d.name or "") system.config.system.extraDependencies;
            in
            assert builtins.elem "frob" names;
            # A kept download is part of the system, so cleanup leaves it (ADR 0018).
            assert builtins.elem "kept-1.0-kept.tar.gz" kept;
            pkgs.writeText "local-package-eval" "frob and kept are installed from tulsi/pkgs; kept's download is kept";
          # ADR 0054's addendum: Steam installed from the Software Center (state.json,
          # licence accepted) turns on programs.steam; without it, nothing of Steam.
          steam-state =
            let
              system =
                file:
                (lib.nixosSystem {
                  modules = [
                    self.nixosModules.default
                    ./nix/hosts/vm
                    { tulsi.state.file = lib.mkForce file; }
                  ];
                }).config;
              on = system ./nix/tests/steam/state.json;
              off = system ./nix/tests/local/state.json;
              names = map lib.getName on.environment.systemPackages;
              allowed = on.nixpkgs.config.allowUnfreePredicate;
            in
            assert on.programs.steam.enable;
            assert on.hardware.graphics.enable32Bit;
            # The module's Steam, not a second one from the package list.
            assert builtins.length (lib.filter (n: n == "steam") names) == 1;
            assert builtins.elem "heroic" names;
            # Accepting Steam's licence allows what its module brings, nothing else.
            assert allowed { pname = "steam-unwrapped"; };
            assert !(allowed { pname = "spotify"; });
            assert !off.programs.steam.enable;
            pkgs.writeText "steam-state" "steam in state.json turns on programs.steam; heroic is a package";
          # Tailscale from the Software Center turns on tailscaled, and its interface is
          # a Home network for the firewall (ADR 0054's second addendum).
          tailscale-state =
            let
              system =
                file:
                (lib.nixosSystem {
                  modules = [
                    self.nixosModules.default
                    ./nix/hosts/vm
                    { tulsi.state.file = lib.mkForce file; }
                  ];
                }).config;
              on = system ./nix/tests/tailscale/state.json;
              off = system ./nix/tests/local/state.json;
              names = map lib.getName on.environment.systemPackages;
            in
            assert on.services.tailscale.enable;
            # The module's tailscale, not a second one from the package list.
            assert builtins.length (lib.filter (n: n == "tailscale") names) == 1;
            assert builtins.elem "rustdesk" names;
            assert on.services.firewalld.zones.home.interfaces == [ "tailscale0" ];
            assert !off.services.tailscale.enable;
            assert off.services.firewalld.zones.home.interfaces == [ ];
            pkgs.writeText "tailscale-state" "tailscale in state.json turns on tailscaled; tailscale0 is Home";
          # The installer's dark/light switch (ADR 0069) reaches each desktop's look.
          appearance =
            let
              system =
                session: appearance:
                (lib.nixosSystem {
                  modules = [
                    self.nixosModules.default
                    ./nix/hosts/desktop
                    {
                      tulsi.desktop.session = session;
                      tulsi.appearance = appearance;
                      fileSystems."/" = {
                        device = "/dev/sda1";
                        fsType = "ext4";
                      };
                      boot.loader.grub.device = "nodev";
                      system.stateVersion = lib.trivial.release;
                    }
                  ];
                }).config;
              ocimum =
                a:
                let
                  o = (system "ocimum" a).services.xserver.desktopManager.cinnamon.extraGSettingsOverrides;
                in
                [
                  (lib.hasInfix "gtk-theme='Mint-Y'\n" o)
                  (lib.hasInfix "gtk-theme='Mint-Y-Dark'\n" o)
                ];
              dwm = a: (system "dwm" a).environment.etc."xdg/gtk-3.0/settings.ini".text;
              sonic =
                a:
                let
                  defaults = lib.findFirst (p: (p.name or "") == "sonic-tulsi-defaults") null (
                    system "sonic" a
                  ).environment.systemPackages;
                in
                defaults.base;
            in
            assert ocimum "light" == [ true false ];
            assert ocimum "dark" == [ false true ];
            assert ocimum null == [ false true ];
            assert lib.hasInfix "gtk-theme-name=Mint-Y\n" (dwm "light");
            assert lib.hasInfix "gtk-application-prefer-dark-theme=0" (dwm "light");
            assert lib.hasInfix "gtk-theme-name=Mint-Y-Dark\n" (dwm null);
            assert sonic "dark" == "org.kde.silverdarkbottompanel.desktop";
            assert sonic "light" == "org.kde.silverlightbottompanel.desktop";
            assert sonic null == "org.kde.silverlightbottompanel.desktop";
            pkgs.writeText "appearance" "tulsi.appearance sets Ocimum's, dwm's and SonicDE's look; unset keeps their defaults";
        };
    };
}
