# tulsi.adopt — imperative installs meet the TulsiOS way (ADR 0013).
#
# - `apt`, `apt-get`, `dnf`, `yum`, `pacman`, `zypper`, `snap`, `brew` exist, and
#   explain how TulsiOS installs software (and open `tulsi-adopt` in a graphical
#   session). They always exit 1, so scripts still notice nothing was installed.
# - So do the install commands of `pip`, `pipx`, `npm -g`, `cargo`, `gem`, `go` and
#   `flatpak` (ADR 0018); their other commands run the real tool if there is one.
# - Downloaded .deb/.rpm/.AppImage/.flatpakref/archives/.run files open in `tulsi-adopt`,
#   which finds the matching TulsiOS package first (tulsid's Match, ADR 0018).
# - Programs built for other distributions: NixOS's ELF-loader stub
#   (/lib64/ld-linux-x86-64.so.2) is replaced by one that also opens `tulsi-adopt`
#   with the program, which offers to have the Assistant package it, or to run it
#   once anyway with `tulsi-run` (ADR 0049).
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.adopt;
  # The Qt one on SonicDE (ADR 0066).
  adopt = "${config.ocimum.softwareCenter.finalPackage}/bin/tulsi-adopt";

  shims = map (
    tool:
    pkgs.writeShellScriptBin tool ''
      exec ${adopt} shim ${tool} "$@"
    ''
  ) cfg.commands;

  # pip, npm, cargo, …: only installing goes to tulsi-adopt; anything else (and
  # `npm install` in a project) runs the real tool when there is one on PATH. Low
  # priority: installing the real tool system-wide replaces the shim.
  languageShims = map (
    tool:
    lib.lowPrio (
      pkgs.writeShellScriptBin tool ''
        install=
        if [ ${tool} = npm ]; then
          sub= global=
          for a in "$@"; do
            case "$a" in
              -g | --global) global=1 ;;
              -*) ;;
              *) [ -n "$sub" ] || sub=$a ;;
            esac
          done
          case "$sub" in install | i | add) [ -z "$global" ] || install=1 ;; esac
        else
          for a in "$@"; do
            case "$a" in
              -*) ;;
              *)
                [ "$a" != install ] || install=1
                break
                ;;
            esac
          done
        fi
        if [ -z "$install" ]; then
          self=$(${pkgs.coreutils}/bin/readlink -f "$0")
          IFS=:
          for dir in $PATH; do
            real="$dir/${tool}"
            if [ -x "$real" ] && [ "$(${pkgs.coreutils}/bin/readlink -f "$real")" != "$self" ]; then
              unset IFS
              exec "$real" "$@"
            fi
          done
          unset IFS
        fi
        exec ${adopt} shim ${tool} "$@"
      ''
    )
  ) cfg.languageCommands;

  desktopItem = pkgs.makeDesktopItem {
    name = "tulsi-adopt";
    desktopName = "Install the TulsiOS Way";
    comment = "Install downloaded software through the Software Center or the Assistant";
    exec = "${adopt} --file %f";
    icon = "system-software-install";
    noDisplay = true;
    mimeTypes = cfg.mimeTypes;
  };

  message = ''
    NixOS and TulsiOS cannot run programs built for other Linux distributions directly.
    TulsiOS can package it for you: see the "Install the TulsiOS Way" window, or ask
    the Assistant. (https://nix.dev/permalink/stub-ld)
  ''
  + lib.optionalString cfg.runAnyway ''
    To run it once anyway, in a compatibility environment: tulsi-run PROGRAM
  '';

  # Run Anyway (ADR 0049): 32-bit too when the system has 32-bit graphics.
  tulsiRun = pkgs.callPackage ../packages/tulsi-run.nix {
    multiArch = config.hardware.graphics.enable32Bit;
  };
  runDefine = lib.optionalString cfg.runAnyway "-DRUN='\"${lib.getExe tulsiRun}\"'";

  # Like nixpkgs' stub-ld (nixos/modules/config/stub-ld.nix), plus opening tulsi-adopt
  # with the program's path in a graphical session; and, when the person turned on
  # "run automatically" (ADR 0049), handing the program to tulsi-run instead.
  # Built for 64-bit (environment.ldso) and 32-bit (environment.ldso32) programs.
  mkStub = staticPkgs: staticPkgs.runCommandCC "tulsi-stub-ld" {
    nativeBuildInputs = [ pkgs.unixtools.xxd ];
    inherit message;
  } ''
    printf "%s" "$message" | xxd -i -n message > main.c
    cat >> main.c <<'EOF'
    #include <fcntl.h>
    #include <stdio.h>
    #include <stdlib.h>
    #include <unistd.h>
    #include <sys/auxv.h>
    #ifdef RUN
    /* The person's own switch: ~/.config/tulsi/run-anyway-automatically. */
    static int automatic(void) {
      char marker[4096];
      const char *config = getenv("XDG_CONFIG_HOME");
      const char *home = getenv("HOME");
      int n;
      if (config && config[0])
        n = snprintf(marker, sizeof marker, "%s/tulsi/run-anyway-automatically", config);
      else if (home && home[0])
        n = snprintf(marker, sizeof marker, "%s/.config/tulsi/run-anyway-automatically", home);
      else
        return 0;
      return n > 0 && n < (int)sizeof marker && access(marker, F_OK) == 0 && access(RUN, X_OK) == 0;
    }
    #endif
    int main(int argc, char *argv[]) {
      const char *exe = (const char *)getauxval(AT_EXECFN);
      if (!exe) exe = argc > 0 ? argv[0] : "?";
    #ifdef RUN
      if (automatic()) {
        /* tulsi-run EXE ARGS…: the same arguments, environment and terminal. */
        char **args = calloc((size_t)argc + 2, sizeof(char *));
        if (args) {
          args[0] = (char *)RUN;
          args[1] = (char *)exe;
          for (int i = 1; i < argc; i++) args[i + 1] = argv[i];
          execv(RUN, args);
        }
      }
    #endif
      fprintf(stderr, "Could not start dynamically linked executable: %s\n", exe);
      fwrite(message, sizeof(unsigned char), message_len, stderr);
      if (getenv("DISPLAY") || getenv("WAYLAND_DISPLAY")) {
        pid_t pid = fork();
        if (pid == 0) {
          setsid();
          /* Don't hold the caller's pipes open: `$(./program)` must not wait for the window. */
          int null = open("/dev/null", O_RDWR);
          if (null >= 0) {
            dup2(null, 0); dup2(null, 1); dup2(null, 2);
            if (null > 2) close(null);
          }
          execl(ADOPT, ADOPT, "--binary", exe, (char *)NULL);
          _exit(127);
        }
      }
      return 127; /* like bash and zsh without a loader */
    }
    EOF
    $CC -Os -DADOPT='"${adopt}"' ${runDefine} main.c -o $out
  '';
  stub = mkStub pkgs.pkgsStatic;
  # The 32-bit stub needs no libc and no cross toolchain: built with the
  # host gcc (-m32 -nostdlib, raw syscalls in tulsi-stub-ld32.c), so an
  # install never bootstraps pkgsi686Linux.pkgsStatic (its musl gcc
  # stage-1 build is what used to take ages on slow machines).
  stub32 = pkgs.runCommand "tulsi-stub-ld32" { nativeBuildInputs = [ pkgs.gcc ]; } ''
    cp ${../packages/tulsi-stub-ld32.c} stub32.c
    gcc -m32 -nostdlib -static -Os -ffreestanding -fno-builtin -fno-stack-protector -DADOPT='"${adopt}"' ${runDefine} stub32.c -o $out
  '';
in
{
  options.tulsi.adopt = {
    enable = lib.mkEnableOption "the TulsiOS way for imperative install attempts";

    commands = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [
        "apt"
        "apt-get"
        "dnf"
        "yum"
        "pacman"
        "yay"
        "zypper"
        "snap"
        "brew"
      ];
      description = "Other systems' package commands that explain the TulsiOS way.";
    };

    languageCommands = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [
        "pip"
        "pip3"
        "pipx"
        "npm"
        "cargo"
        "gem"
        "go"
        "flatpak"
      ];
      description = ''
        Language and app installers whose install commands (`pip install`,
        `npm install -g`, `cargo install`, `flatpak install`, …) open the TulsiOS
        way. Other commands run the real tool when one is on PATH; installing the
        real tool system-wide replaces the shim.
      '';
    };

    mimeTypes = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [
        "application/vnd.debian.binary-package"
        "application/x-deb"
        "application/x-rpm"
        "application/x-redhat-package-manager"
        "application/vnd.appimage"
        "application/x-iso9660-appimage"
        "application/x-compressed-tar"
        "application/x-xz-compressed-tar"
        "application/x-bzip2-compressed-tar"
        "application/x-zstd-compressed-tar"
        "application/zip"
        "application/x-shellscript"
        "application/vnd.flatpak.ref"
        # Windows programs: the window offers Bottles (ADR 0034).
        "application/x-ms-dos-executable"
        "application/x-msdownload"
        "application/x-msi"
        "application/x-ms-installer"
      ];
      description = "Downloaded file types opened with tulsi-adopt by default.";
    };

    runAnyway = lib.mkOption {
      type = lib.types.bool;
      default = pkgs.stdenv.hostPlatform.isx86_64;
      defaultText = lib.literalMD "on, on x86-64";
      description = ''
        `tulsi-run` and appimage-run, and "Run Anyway" in the Install the TulsiOS Way
        window: run a program built for another distribution once, in a
        compatibility environment, without installing it (ADR 0049).
      '';
    };

    foreignBinaries = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = ''
        Replace NixOS's ELF-loader stub so that starting a program built for another
        distribution opens tulsi-adopt. Off when nix-ld or another loader is used.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = config.ocimum.softwareCenter.enable;
        message = "tulsi.adopt needs ocimum.softwareCenter (it provides tulsi-adopt).";
      }
    ];
    environment.systemPackages =
      shims
      ++ languageShims
      ++ [ desktopItem ]
      ++ lib.optionals cfg.runAnyway [
        tulsiRun
        pkgs.appimage-run
      ];
    xdg.mime.enable = true;
    xdg.mime.defaultApplications = lib.genAttrs cfg.mimeTypes (_: "tulsi-adopt.desktop");
    environment.ldso = lib.mkIf (cfg.foreignBinaries && pkgs.stdenv.hostPlatform.isx86_64) stub;
    # 32-bit programs from other distributions get the same window / Run Anyway,
    # but only with 32-bit graphics on (without it they cannot run anyway).
    environment.ldso32 = lib.mkIf (
      cfg.foreignBinaries && pkgs.stdenv.hostPlatform.isx86_64 && config.hardware.graphics.enable32Bit
    ) stub32;
  };
}
