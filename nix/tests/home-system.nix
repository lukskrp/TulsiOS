# The home system (ADR 0064) without the internet: Arch Linux's bootstrap (pinned,
# from the Nix store), a local mirror of real, signed Arch packages, and a PKGBUILD
# of the person's own. ~/.local is on btrfs, as on an installed TulsiOS, so each
# change is a snapshot and rollback is real.
{ self }:
{
  name = "home-system";

  nodes.machine =
    { modulesPath, pkgs, ... }:
    let
      home = pkgs.callPackage ../packages/tulsi-home.nix { };
      arch =
        file: hash:
        pkgs.fetchurl {
          url = "https://archive.archlinux.org/packages/${file}";
          name = builtins.replaceStrings [ "%3A" ] [ "-" ] (baseNameOf file);
          inherit hash;
        };
      # Real packages, signed by Arch: pacman checks them against the keyring the
      # bootstrap set up. figlet to install, fakeroot for makepkg, the keyring
      # (setup brings it up to date first).
      packages = [
        {
          repo = "extra";
          file = "figlet-2.2.5-6-x86_64.pkg.tar.zst";
          pkg = arch "f/figlet/figlet-2.2.5-6-x86_64.pkg.tar.zst" "sha256-rcPZrnLGIbZubkLvFi+yhswmWKYQ1ETYWh0w7OcQJ6M=";
          sig = arch "f/figlet/figlet-2.2.5-6-x86_64.pkg.tar.zst.sig" "sha256-4I5G7VbTwzTH0RdXOcNnY0imSoQcoS5NnWFzHXsZVe4=";
        }
        {
          repo = "core";
          file = "fakeroot-2:1.37.2-1-x86_64.pkg.tar.zst";
          pkg = arch "f/fakeroot/fakeroot-2%3A1.37.2-1-x86_64.pkg.tar.zst" "sha256-MvkAftV+5SholcgSI40INU07aDEDn3S+BX9y0Hw/4Gc=";
          sig = arch "f/fakeroot/fakeroot-2%3A1.37.2-1-x86_64.pkg.tar.zst.sig" "sha256-J6kPcC+e49B6eLpSn8zta5ktwXCBq5O6uBw4dho1asA=";
        }
        # A library for the .deb below (milestone 3): found with `pacman -F`.
        {
          repo = "extra";
          file = "libyaml-0.2.5-3-x86_64.pkg.tar.zst";
          pkg = arch "l/libyaml/libyaml-0.2.5-3-x86_64.pkg.tar.zst" "sha256-zSOFmCoFDfzi7wrENbNulXTs40e99K0BbuXqeOMLSUA=";
          sig = arch "l/libyaml/libyaml-0.2.5-3-x86_64.pkg.tar.zst.sig" "sha256-VIznMifVKlC66cs8FrBvr6KkMb39BLc5yNN2xv8LaJY=";
        }
        {
          repo = "core";
          file = "archlinux-keyring-20260909-1-any.pkg.tar.zst";
          pkg = arch "a/archlinux-keyring/archlinux-keyring-20260909-1-any.pkg.tar.zst" "sha256-ao6hb1HTswXBgyLViEypWfEsMqPxhocwkP3BhGVgUpM=";
          sig = arch "a/archlinux-keyring/archlinux-keyring-20260909-1-any.pkg.tar.zst.sig" "sha256-WUKs1bXiekUFHER7gFRpZGWHLoNK8aW9PLheKIHPbPg=";
        }
      ];
      mirror = pkgs.runCommand "arch-test-mirror" { nativeBuildInputs = [ pkgs.pacman ]; } (
        pkgs.lib.concatMapStrings (p: ''

          mkdir -p $out/${p.repo}/os/x86_64
          cp ${p.pkg} "$out/${p.repo}/os/x86_64/${p.file}"
          cp ${p.sig} "$out/${p.repo}/os/x86_64/${p.file}.sig"
        '') packages
        + ''

          for r in core extra; do
            (cd $out/$r/os/x86_64 && repo-add -q $r.db.tar.gz *.pkg.tar.zst)
          done
        ''
      );
      pkgbuild = pkgs.writeText "PKGBUILD" ''

        pkgname=hello-home
        pkgver=1.0
        pkgrel=1
        pkgdesc="A PKGBUILD of the person's own"
        arch=(any)
        license=(MIT)
        depends=(bash)
        options=(!strip !debug)
        package() {
          install -Dm755 /dev/stdin "$pkgdir/usr/bin/hello-home" <<'EOF'
        #!/bin/bash
        echo "hello-home runs from $(readlink -f "$0") on $(. /etc/os-release; echo $NAME)"
        EOF
          install -Dm644 /dev/stdin "$pkgdir/usr/share/applications/hello-home.desktop" <<'EOF'
        [Desktop Entry]
        Type=Application
        Name=Hello Home
        Exec=hello-home %U
        TryExec=hello-home
        Icon=utilities-terminal
        EOF
        }
      '';
      # A .deb as if downloaded from some website (milestone 3): a program linked to
      # libyaml (which the home system doesn't have yet), a plugin needing a library
      # Arch doesn't have, a menu entry, and Debian's names for what it depends on.
      helloC = pkgs.writeText "hello.c" ''
        #include <stdio.h>
        #include <yaml.h>
        int main(void) { printf("hello-deb with libyaml %s\n", yaml_get_version_string()); return 0; }
      '';
      helloDesktop = pkgs.writeText "hello-deb.desktop" ''
        [Desktop Entry]
        Type=Application
        Name=Hello Deb
        Exec=/usr/bin/hello-deb
      '';
      helloControl = pkgs.writeText "control" ''
        Package: hello-deb
        Version: 1:1.0-2
        Architecture: amd64
        Maintainer: Someone <someone@example.com>
        Depends: libyaml-0-2 (>= 0.2), figlet
        Description: A .deb from somewhere else
      '';
      helloDeb =
        pkgs.runCommandCC "hello-deb"
          {
            nativeBuildInputs = [
              pkgs.dpkg
              pkgs.patchelf
            ];
            buildInputs = [ pkgs.libyaml ];
          }
          ''
            mkdir -p pkg/DEBIAN pkg/usr/bin pkg/usr/lib/hello-deb pkg/usr/share/applications
            $CC ${helloC} -o pkg/usr/bin/hello-deb -lyaml
            echo 'int plugin(void) { return 1; }' > plugin.c
            $CC -shared plugin.c -o pkg/usr/lib/hello-deb/plugin.so
            patchelf --add-needed libnotinarch.so.1 pkg/usr/lib/hello-deb/plugin.so
            # As built elsewhere: the usual loader, no Nix store paths.
            patchelf --set-interpreter /lib64/ld-linux-x86-64.so.2 --remove-rpath pkg/usr/bin/hello-deb
            patchelf --remove-rpath pkg/usr/lib/hello-deb/plugin.so
            cp ${helloDesktop} pkg/usr/share/applications/hello-deb.desktop
            cp ${helloControl} pkg/DEBIAN/control
            mkdir $out
            dpkg-deb --root-owner-group -Zxz --build pkg $out/hello-deb_1.0-2_amd64.deb
          '';
      # A stand-in for the AUR (ADR 0064 milestone 2): its RPC's answer for one
      # package, and that package's git repository, served as plain files (git's
      # dumb HTTP).
      aurPkgbuild = pkgs.writeText "PKGBUILD" ''

        pkgname=hello-aur
        pkgver=1.0
        pkgrel=1
        pkgdesc="A package from the AUR"
        arch=(any)
        license=(MIT)
        depends=(bash)
        options=(!strip !debug)
        package() {
          install -Dm755 /dev/stdin "$pkgdir/usr/bin/hello-aur" <<'EOF'
        #!/bin/bash
        echo "hello-aur, as reviewed"
        EOF
        }
      '';
      rpcInfo =
        version:
        pkgs.writeText "info" (
          builtins.toJSON {
            version = 5;
            type = "multiinfo";
            resultcount = 1;
            results = [
              {
                Name = "hello-aur";
                PackageBase = "hello-aur";
                Version = version;
                Description = "A package from the AUR";
                Depends = [ "bash" ];
                MakeDepends = [ ];
                NumVotes = 3;
                Popularity = 0.1;
              }
            ];
          }
        );
      fakeAur = pkgs.runCommand "fake-aur" { nativeBuildInputs = [ pkgs.git ]; } ''

        export HOME=$TMPDIR
        mkdir -p $out/rpc/v5 work
        cp ${aurPkgbuild} work/PKGBUILD
        git -C work init -q -b master
        git -C work add PKGBUILD
        git -C work -c user.name=t -c user.email=t@t commit -qm init
        git clone -q --bare work $out/hello-aur.git
        git -C $out/hello-aur.git update-server-info
        cp ${rpcInfo "1.0-1"} $out/rpc/v5/info
        cp ${rpcInfo "1.1-1"} $out/info-1.1
      '';
    in
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.homeSystem = {
        enable = true;
        package = home;
      };
      environment.systemPackages = [
        pkgs.btrfs-progs
        pkgs.git
      ];
      boot.supportedFilesystems = [ "btrfs" ];
      # Offline: the pinned bootstrap from the store, the local mirror, and only
      # fakeroot to build (the PKGBUILD needs nothing compiled).
      environment.etc."home-system-test/env".text = ''

        TULSI_HOME_BOOTSTRAP_FILE='${home.bootstrapTarball}'
        TULSI_HOME_MIRROR='file://${mirror}/$repo/os/$arch'
        TULSI_HOME_BUILD_TOOLS='fakeroot'
        TULSI_HOME_AUR='http://127.0.0.1:8090'
      '';
      environment.etc."home-system-test/hello-home/PKGBUILD".source = pkgbuild;
      environment.etc."home-system-test/hello-deb_1.0-2_amd64.deb".source =
        "${helloDeb}/hello-deb_1.0-2_amd64.deb";
      systemd.services.fake-aur = {
        wantedBy = [ "multi-user.target" ];
        preStart = ''

          rm -rf /var/lib/fake-aur
          cp -r ${fakeAur} /var/lib/fake-aur
          chmod -R u+w /var/lib/fake-aur
        '';
        serviceConfig.ExecStart = "${pkgs.python3}/bin/python3 -m http.server 8090 --bind 127.0.0.1 --directory /var/lib/fake-aur";
      };
      virtualisation.emptyDiskImages = [ 4096 ];
      virtualisation.memorySize = 2048;
    };

  testScript = ''

    import json

    def alice(cmd, check=True):
        run = machine.succeed if check else machine.fail
        return run("su - alice -c 'set -a; . /etc/home-system-test/env; set +a; " + cmd + "'")

    machine.wait_for_unit("multi-user.target")

    # ~/.local on btrfs, as on an installed TulsiOS (ADR 0027).
    machine.succeed("mkfs.btrfs -q /dev/vdb")
    machine.succeed("mkdir -p /home/alice/.local && mount /dev/vdb /home/alice/.local")
    machine.succeed("chown alice:users /home/alice/.local")

    with subtest("not set up until something is installed"):
        assert "isn't set up yet" in alice("tulsi-home info")
        machine.succeed("test ! -e /home/alice/.local/system")

    with subtest("install: Arch's bootstrap, then a signed package from Arch's repositories"):
        out = alice("tulsi-home install figlet 2>&1")
        machine.log(out)
        assert "Installed in your home system: figlet." in out, out
        # The root is a btrfs subvolume in the home, an FHS tree, all alice's.
        machine.succeed("test $(stat -c %i /home/alice/.local/system) = 256")
        machine.succeed("test -d /home/alice/.local/system/usr/bin -a -d /home/alice/.local/system/etc")
        machine.succeed("test $(stat -c %U /home/alice/.local/system/usr/bin/figlet) = alice")
        # Its programs run in the home system...
        assert "Arch Linux" in alice("tulsi-home run cat /etc/os-release")
        # ...and its commands are on PATH (~/.local/bin, now that it exists).
        machine.succeed("grep -q 'tulsi-home (ADR 0064)' /home/alice/.local/bin/figlet")
        assert "|_|" in alice("figlet hi"), "figlet did not run"
        assert "/home/alice/.local/bin" in alice("echo $PATH")
        assert "before: install figlet" in alice("tulsi-home generations")

    with subtest("install a PKGBUILD of one's own: built by makepkg as alice, installed by pacman"):
        alice("cp -rL /etc/home-system-test/hello-home ~/hello-home && chmod -R u+w ~/hello-home")
        out = alice("cd ~ && tulsi-home install ./hello-home 2>&1")
        machine.log(out)
        assert "Installed in your home system" in out, out
        # fakeroot came as a dependency, not as something alice asked for.
        listed = alice("tulsi-home list")
        assert "hello-home" in listed and "your PKGBUILD" in listed, listed
        assert "fakeroot" not in listed and "base " not in listed, listed
        out = alice("hello-home")
        assert "hello-home runs from /usr/bin/hello-home on Arch Linux" in out, out

    with subtest("its app is in the menu, started through the home system"):
        desktop = machine.succeed("cat /home/alice/.local/share/applications/tulsi-home-hello-home.desktop")
        assert "Exec=/run/current-system/sw/bin/tulsi-home run -- hello-home %U" in desktop, desktop
        assert "TryExec" not in desktop and "X-TulsiHome-Package=hello-home" in desktop, desktop

    with subtest("agents may use it, not change it"):
        out = alice("STARAH_AGENT=codex tulsi-home remove figlet 2>&1", check=False)
        assert "only the person" in out, out
        alice("STARAH_AGENT=codex tulsi-home run figlet ok")

    with subtest("rollback: back to before the PKGBUILD, and the rollback can be undone"):
        out = alice("tulsi-home rollback 2>&1")
        assert "back as it was before: install ./hello-home" in out, out
        alice("tulsi-home run hello-home", check=False)
        machine.succeed("test ! -e /home/alice/.local/share/applications/tulsi-home-hello-home.desktop")
        machine.succeed("test ! -e /home/alice/.local/bin/hello-home")
        alice("figlet still")
        out = alice("tulsi-home rollback 2>&1")
        assert "roll back to generation" in out, out
        assert "on Arch Linux" in alice("hello-home")
        machine.succeed("test -e /home/alice/.local/share/applications/tulsi-home-hello-home.desktop")

    with subtest("the AUR: a PKGBUILD is built only as it was looked at"):
        machine.wait_for_unit("fake-aur.service")
        plan = json.loads(alice("tulsi-home plan hello-aur"))
        (build,) = plan["builds"]
        assert build["from"] == "aur" and build["base"] == "hello-aur", plan
        assert "as reviewed" in build["pkgbuild"] and len(build["commit"]) == 40, build
        # Without looking at it (no terminal, no --reviewed), nothing is built.
        out = alice("tulsi-home install hello-aur 2>&1 < /dev/null")
        assert "Nothing was installed." in out, out
        alice("tulsi-home run hello-aur", check=False)
        # The AUR changes after it was looked at: refused.
        machine.succeed(
            "rm -rf /tmp/aur-edit && git clone -q /var/lib/fake-aur/hello-aur.git /tmp/aur-edit"
            " && sed -i s/as.reviewed/tampered/ /tmp/aur-edit/PKGBUILD"
            " && git -C /tmp/aur-edit -c user.name=t -c user.email=t@t commit -qam change"
            " && git -C /tmp/aur-edit push -q origin HEAD:master"
            " && git -C /var/lib/fake-aur/hello-aur.git update-server-info"
        )
        out = alice(f"tulsi-home install hello-aur --reviewed=hello-aur@{build['commit']} 2>&1", check=False)
        assert "changed in the AUR since you looked" in out, out
        alice("tulsi-home run hello-aur", check=False)
        # Looked at again: exactly that is built.
        plan = json.loads(alice("tulsi-home plan hello-aur"))
        (build2,) = plan["builds"]
        assert build2["commit"] != build["commit"] and "tampered" in build2["pkgbuild"], build2
        out = alice(f"tulsi-home install hello-aur --reviewed=hello-aur@{build2['commit']} 2>&1")
        assert "Installed in your home system: hello-aur." in out, out
        assert "tampered" in alice("hello-aur")
        assert "AUR" in alice("tulsi-home list")

    with subtest("updates: found and announced, nothing installed by the check"):
        machine.succeed("test -e /etc/systemd/user/tulsi-home-check.timer")
        assert json.loads(alice("tulsi-home check --json")) == {"repo": [], "aur": []}
        machine.succeed("cp /var/lib/fake-aur/info-1.1 /var/lib/fake-aur/rpc/v5/info")
        assert json.loads(alice("tulsi-home check --json")) == {"repo": [], "aur": ["hello-aur"]}
        assert "1 update for your home system: hello-aur" in alice("tulsi-home check")
        plan = json.loads(alice("tulsi-home plan --update"))
        assert plan["update"] and [b["base"] for b in plan["builds"]] == ["hello-aur"], plan

    with subtest("remove takes its exports with it"):
        out = alice("tulsi-home remove figlet 2>&1")
        assert "Removed from your home system: figlet." in out, out
        machine.succeed("test ! -e /home/alice/.local/bin/figlet")
        assert "figlet" not in alice("tulsi-home list")

    with subtest("a downloaded .deb: made an Arch package, what it needs from Arch Linux"):
        deb = "/etc/home-system-test/hello-deb_1.0-2_amd64.deb"
        plan = json.loads(alice(f"tulsi-home plan {deb}"))
        (build,) = plan["builds"]
        assert build["from"] == "deb" and build["base"] == "hello-deb-deb", build
        assert build["missing"] == ["libnotinarch.so.1"], build
        # libyaml by its file (pacman -F), figlet by Debian's name, which Arch shares.
        assert sorted(plan["dependencies"]) == ["figlet", "libyaml"], plan
        assert "bsdtar" in build["pkgbuild"] and "epoch=1" in build["pkgbuild"], build["pkgbuild"]
        out = alice(f"tulsi-home install {deb} 2>&1")
        machine.log(out)
        assert "Installed in your home system: hello-deb-deb." in out, out
        assert "libnotinarch.so.1" in out, out
        assert "hello-deb with libyaml 0.2.5" in alice("hello-deb")
        listed = alice("tulsi-home list")
        assert "hello-deb-deb" in listed and "a .deb file" in listed, listed
        assert "libyaml" not in listed, listed  # a dependency, not asked for
        info = alice("tulsi-home run pacman -Qi hello-deb-deb")
        assert "1:1.0_2-1" in info and "libyaml" in info and "figlet" in info, info
        desktop = machine.succeed("cat /home/alice/.local/share/applications/tulsi-home-hello-deb.desktop")
        assert "run -- /usr/bin/hello-deb" in desktop, desktop
        # Only built from: its folder is gone, and it isn't looked for in the AUR.
        machine.succeed("test ! -e /home/alice/.cache/tulsi-home/import/hello-deb-deb/PKGBUILD")
        assert "hello-deb" not in alice("tulsi-home check")
        out = alice("tulsi-home remove hello-deb-deb 2>&1")
        assert "Removed" in out, out
        alice("tulsi-home run hello-deb", check=False)

    with subtest("tulsi-home yay bridges user-mode yay to admin-mode pacman with snapshot and export"):
        # Place a lightweight yay shim in the Arch root that exercises --sudo -v and
        # --sudo pacman -S --noconfirm figlet across the real Unix socket bridge.
        yay_shim = "\n".join([
            "#!/bin/sh",
            "set -eu",
            "sudo_cmd=",
            "while [ $# -gt 0 ]; do",
            '  case "$1" in',
            '    --sudo) sudo_cmd="$2"; shift 2 ;;',
            "    --sudoflags|--builddir) shift 2 ;;",
            "    *) break ;;",
            "  esac",
            "done",
            '"$sudo_cmd" -v',
            'exec "$sudo_cmd" pacman "$@"',
            "",
        ])
        machine.succeed(
            f"cat > /home/alice/.local/system/usr/bin/yay <<'YAYEOF'\n{yay_shim}YAYEOF\n"
            "chmod 755 /home/alice/.local/system/usr/bin/yay && chown alice:users /home/alice/.local/system/usr/bin/yay"
        )
        last_before = json.loads(alice("tulsi-home generations --json"))["generations"][-1]["n"]
        # Read-only query skips snapshot
        alice("tulsi-home yay -Qi hello-aur")
        assert json.loads(alice("tulsi-home generations --json"))["generations"][-1]["n"] == last_before
        # Mutating install snapshots, crosses SudoBridge into admin pacman, and exports figlet
        alice("tulsi-home yay -S --noconfirm figlet")
        latest = json.loads(alice("tulsi-home generations --json"))["generations"][-1]
        assert latest["n"] == last_before + 1 and latest["before"] == "yay -S --noconfirm figlet", latest
        machine.succeed("test -x /home/alice/.local/bin/figlet")
        assert "figlet" in alice("tulsi-home list")
        # Rollback cleanly undoes the yay install and its export
        alice("tulsi-home rollback")
        machine.succeed("test ! -e /home/alice/.local/bin/figlet")
        assert "figlet" not in alice("tulsi-home list")

    with subtest("reset deletes it all, snapshots too; TulsiOS is untouched"):
        alice("tulsi-home reset --yes")
        machine.succeed("test ! -e /home/alice/.local/system")
        machine.succeed("test ! -e /home/alice/.local/state/tulsi-home")
        machine.succeed("test ! -e /home/alice/.local/bin/hello-home")
        machine.succeed("test ! -e /usr/bin/figlet")
  '';
}
