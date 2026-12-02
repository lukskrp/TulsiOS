# Express (ADR 0061): mise puts a tool in ~/Express from an npm registry (a local
# one here: tests have no internet), with Node from the Nix store; its prebuilt,
# non-Nix program runs in Express's environment; an agent's program starts under
# Starah and sees ~/Express read-only; upgrade is a change of its own and undo
# goes back offline.
{ self }:
{
  name = "express";

  nodes.machine =
    { modulesPath, pkgs, ... }:
    let
      # A program built for another distribution: hello, with the usual loader.
      foreignHello = pkgs.runCommand "foreign-hello" { nativeBuildInputs = [ pkgs.patchelf ]; } ''
        cp ${pkgs.hello}/bin/hello $out
        chmod u+w $out
        patchelf --set-interpreter /lib64/ld-linux-x86-64.so.2 --remove-rpath $out
      '';
      # The stand-in agent: an npm package whose `codex` says who runs it, what it
      # can see, whether it can change ~/Express, then runs the foreign program.
      tarball =
        v:
        pkgs.runCommand "codex-standin-${v}.tgz" { } ''
          mkdir package
          echo '{"name": "codex-standin", "version": "${v}", "bin": {"codex": "codex.sh"}}' > package/package.json
          cat > package/codex.sh <<'EOF'
          #!/bin/sh
          echo "codex-standin ${v} as $(id -un) in $(pwd)"
          echo "home: $(ls -A /home/alice | tr '\n' ' ')"
          if touch /home/alice/Express/changed-by-agent 2>/dev/null; then echo "express: writable"; else echo "express: read-only"; fi
          exec "$(dirname "$(readlink -f "$0")")/foreign-hello"
          EOF
          cp ${foreignHello} package/foreign-hello
          chmod 755 package/codex.sh package/foreign-hello
          tar czf $out package
        '';
      packument =
        latest:
        pkgs.writeText "codex-standin.json" (
          builtins.toJSON {
            name = "codex-standin";
            "dist-tags".latest = latest;
            versions = builtins.listToAttrs (
              map
                (v: {
                  name = v;
                  value = {
                    name = "codex-standin";
                    version = v;
                    bin.codex = "codex.sh";
                    dist.tarball = "http://127.0.0.1:4873/tarballs/codex-standin-${v}.tgz";
                  };
                })
                (if latest == "1.0.0" then [ "1.0.0" ] else [ "1.0.0" latest ])
            );
          }
        );
      registry = pkgs.runCommand "registry" { } ''
        mkdir -p $out/tarballs
        cp ${tarball "1.0.0"} $out/tarballs/codex-standin-1.0.0.tgz
        cp ${tarball "1.1.0"} $out/tarballs/codex-standin-1.1.0.tgz
        cp ${packument "1.0.0"} $out/packument-1.0.0.json
        cp ${packument "1.1.0"} $out/packument-1.1.0.json
      '';
    in
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      users.users.alice = {
        extraGroups = [ "wheel" ];
        linger = true;
      };
      tulsi.state = {
        enable = true;
        file = ./state-test.json;
      };
      tulsi.daemon = {
        enable = true;
        rebuildCommand = [ "${pkgs.coreutils}/bin/true" ];
      };
      services.starah = {
        enable = true;
        session.enable = false;
      };
      tulsi.express.enable = true;
      # `su` shells aren't active local sessions: let wheel steer Starah and TulsiOS here
      # (the person would type the administrator's password).
      security.polkit.extraConfig = ''
        polkit.addRule(function(action, subject) {
          if ((action.id.indexOf("org.starah.") == 0 || action.id.indexOf("org.tulsi.") == 0)
              && subject.isInGroup("wheel")) {
            return polkit.Result.YES;
          }
        });
      '';

      # The local npm registry: /codex-standin is the package's metadata.
      systemd.services.registry = {
        wantedBy = [ "multi-user.target" ];
        preStart = ''
          rm -rf /var/lib/registry
          cp -r ${registry} /var/lib/registry
          chmod -R u+w /var/lib/registry
          cp /var/lib/registry/packument-1.0.0.json /var/lib/registry/codex-standin
        '';
        serviceConfig.ExecStart = "${pkgs.python3}/bin/python3 -m http.server 4873 --bind 127.0.0.1 --directory /var/lib/registry";
      };
      environment.variables.NPM_CONFIG_REGISTRY = "http://127.0.0.1:4873/";
      environment.systemPackages = [ pkgs.git ];
      environment.etc."express-test/codex-in-terminal.sh".source = pkgs.writeShellScript "codex-terminal" ''
        cd /home/alice/proj && exec script -qec codex /dev/null
      '';
      virtualisation.memorySize = 2048;
    };

  testScript = ''
    def alice(cmd, check=True):
        run = machine.succeed if check else machine.fail
        return run(f"su - alice -c 'export XDG_RUNTIME_DIR=/run/user/1000; {cmd}'")

    machine.wait_for_unit("multi-user.target")
    machine.wait_for_unit("starahd.service")
    machine.wait_for_unit("registry.service")
    machine.wait_for_unit("user@1000.service")

    with subtest("~/Express is there at login, bookmarked, and first on PATH"):
        machine.wait_until_succeeds("test -e /home/alice/Express/README.txt", timeout=60)
        machine.succeed("test -x /home/alice/Express/bin/mise")
        machine.succeed("grep -q 'file:///home/alice/Express Express' /home/alice/.config/gtk-3.0/bookmarks")
        path = alice("echo $PATH").strip().split(":")
        # Before the system's programs (only the setuid wrappers, like sudo, come first).
        assert path.index("/home/alice/Express/bin") < path.index("/run/current-system/sw/bin"), path
        assert path.index("/home/alice/Express/bin") <= 1, path
        alice("systemctl --user list-timers | grep -q tulsi-express-upgrade")

    with subtest("add: mise installs it with Node from the Nix store, pinned, as a change"):
        out = alice("tulsi-express add npm:codex-standin 2>&1")
        assert "Express: add codex-standin 1.0.0" in out, out
        toml = machine.succeed("cat /home/alice/Express/mise.toml")
        assert '"npm:codex-standin" = "1.0.0"' in toml, toml
        machine.succeed("test -x /home/alice/Express/bin/codex")
        listed = alice("tulsi-express list")
        assert "codex-standin" in listed and "1.0.0" in listed, listed

    with subtest("its agent gets its own Starah account through TulsiOS (a recorded change)"):
        # `codex` is an agent's program: add asked TulsiOS to declare its account.
        assert "Starah account" in out, out
        machine.succeed("grep -q 'tulsi.agentGating.extraAgents = \\[ \"codex\" \\];' /etc/nixos/configuration.nix")
        machine.succeed("git -C /etc/nixos log -1 --format=%s | grep -q 'Starah accounts for Codex CLI (Express)'")

    with subtest("its prebuilt program runs in Express's environment (and not without it)"):
        hello = alice("find ~/Express/.mise -name foreign-hello -type f | head -1").strip()
        alice(hello, check=False)
        out = alice("cd /tmp && codex < /dev/null")
        assert "codex-standin 1.0.0 as alice" in out and "Hello, world!" in out, out
        # Without a terminal it runs as alice, its system changes marked as the agent's.
        assert "express: writable" in out, out

    with subtest("an agent from Express starts under Starah and can't change Express"):
        alice("mkdir -p ~/proj ~/private")
        # Run as alice above (outside Starah), the stand-in could write here: start clean.
        alice("rm -f ~/Express/changed-by-agent")
        out = alice("/etc/express-test/codex-in-terminal.sh")
        machine.log(out)
        # This test's rebuild is a stand-in, so Starah doesn't have codex's own account
        # yet: it starts as terminal-agent, the account for agents Starah doesn't know.
        assert "as starah-terminal-agent in /home/alice/proj" in out, out
        assert "express: read-only" in out, out
        assert "private" not in out.split("home:")[1].splitlines()[0], out
        assert "Hello, world!" in out, out
        machine.succeed("test ! -e /home/alice/Express/changed-by-agent")

    with subtest("upgrade is a change of its own; undo goes back without the network"):
        machine.succeed("cp /var/lib/registry/packument-1.1.0.json /var/lib/registry/codex-standin")
        out = alice("tulsi-express upgrade 2>&1")
        assert "1.0.0 → 1.1.0" in out, out
        assert "codex-standin 1.1.0" in alice("codex < /dev/null")
        assert "codex-standin 1.0.0 → 1.1.0" in alice("tulsi-express history")
        machine.succeed("systemctl stop registry.service")
        out = alice("tulsi-express undo 2>&1")
        assert "Undid" in out, out
        assert "codex-standin 1.0.0" in alice("codex < /dev/null")

    with subtest("an agent can't add to Express"):
        machine.succeed("id starah-terminal-agent")
        machine.fail("su - starah-terminal-agent -s /bin/sh -c 'HOME=/home/alice tulsi-express add npm:codex-standin'")
  '';
}
