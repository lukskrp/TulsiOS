# Express's compatibility environment (ADR 0061): where mise works and where
# everything it installed runs.
#
# The runtimes come from the Nix store: mise, Node (npm), Python, uv, Bun, git and
# the CA certificates are in the environment's /usr/bin, so mise only adds the tools
# themselves (npm and pipx packages, prebuilt programs). The rest is Run Anyway's
# environment (ADR 0049: buildFHSEnv with appimage-run's free library set), so
# prebuilt programs (Codex's and OpenCode's native binaries, `node@22`, …) start
# without nix-ld.
#
# `tulsi-express-env COMMAND ARGS…` runs COMMAND in it, with $TULSI_EXPRESS_PATH (the
# Express tools' bin folders) first on PATH, then the environment's /usr/bin: so
# TulsiOS's npm/pip install shims (ADR 0013) don't get in the way here.
{
  buildFHSEnv,
  appimageTools,
  writeShellScript,
  mise,
  nodejs,
  python3,
  uv,
  bun,
  git,
  cacert,
}:

let
  inner = writeShellScript "tulsi-express-inner" ''
    PATH="''${TULSI_EXPRESS_PATH:+$TULSI_EXPRESS_PATH:}/usr/bin:/bin:$PATH"
    export PATH
    export SSL_CERT_FILE=''${SSL_CERT_FILE:-/etc/ssl/certs/ca-bundle.crt}
    export NODE_EXTRA_CA_CERTS=''${NODE_EXTRA_CA_CERTS:-$SSL_CERT_FILE}
    exec "$@"
  '';
in
buildFHSEnv (
  appimageTools.defaultFhsEnvArgs
  // {
    name = "tulsi-express-env";
    targetPkgs =
      pkgs:
      appimageTools.defaultFhsEnvArgs.targetPkgs pkgs
      ++ [
        mise
        nodejs
        python3
        uv
        bun
        git
        cacert
      ];
    runScript = inner;
    meta.description = "Express's compatibility environment: mise and the runtimes from Nix";
  }
)
