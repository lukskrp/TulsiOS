# tulsi.state — the declarative contract between TulsiOS tools and NixOS.
#
# GUIs, the CLI and the agent never write Nix code; they edit a JSON state
# file (see state/schema.json). This module turns that file into NixOS config.
# The Nix store is never mutated directly: every change becomes a new system
# generation, so rollback is always available.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.state;
  # Only read when enabled: `services` below takes its attribute names from the
  # file, and the module system needs those names even under mkIf false.
  state = if cfg.enable then lib.importJSON cfg.file else { };

  # Packages that need their NixOS module rather than only themselves: installing
  # one from the Software Center turns the module on (and removing it, off). The
  # option paths are written out below (not computed from the state), so the module
  # system knows them without reading the state first.
  # Steam: 32-bit graphics, its controllers' udev rules, its runtime (ADR 0054's
  # addendum). The module installs its own wrapped package.
  # Tailscale: its daemon (tailscaled), as a service; the module installs the CLI
  # (ADR 0054's second addendum).
  modulePackages = {
    steam = true;
    tailscale = true;
  };
  # Unfree packages a module brings along with the one whose licence was accepted.
  licenceCompanions = {
    steam = [
      "steam-unwrapped"
      "steam-run"
    ];
  };

  allPackageNames = state.packages or [ ];
  packageNames = lib.filter (n: !(modulePackages ? ${n})) allPackageNames;
  withModules = lib.filter (n: modulePackages ? ${n}) allPackageNames;
  firefoxExtensions = state.browserExtensions.firefox or [ ];
  chromiumExtensions = state.browserExtensions.chromium or [ ];
  services = state.services or { };
  # Packages made on this machine: tulsi/pkgs/<name>/package.nix next to state.json.
  localPackages = state.localPackages or [ ];
  localPackageFile = name: dirOf cfg.file + "/pkgs/${name}/package.nix";
  # Licences a person accepted, limited to what tulsid allows (tulsi.daemon.unfreeAgents
  # and unfreeApps, ADR 0054) and to local packages.
  acceptedDirectly = lib.intersectLists (state.acceptedLicenses or [ ]) (
    (config.tulsi.daemon.unfreeAgents or [ ])
    ++ (config.tulsi.daemon.unfreeApps or [ ])
    ++ localPackages
  );
  acceptedUnfree =
    acceptedDirectly ++ lib.concatMap (n: licenceCompanions.${n} or [ ]) acceptedDirectly;

  # "vlc" or "python3Packages.requests" -> derivation, with a readable error.
  resolvePackage =
    name:
    let
      path = lib.splitString "." name;
    in
    if builtins.elem name localPackages then
      pkgs.callPackage (localPackageFile name) { }
    else if lib.hasAttrByPath path pkgs then
      lib.getAttrFromPath path pkgs
    else
      throw "tulsi.state: unknown package '${name}' in ${toString cfg.file}";

  # Downloads that local packages are built from, kept as part of the system (state.json
  # `keepSources`, ADR 0018): they can be fetched from nowhere else, and an upgrade may
  # need to build the package again. Nix's cleanup leaves them while a generation has them.
  keptSources = lib.concatMap (
    name:
    let
      src = (resolvePackage name).src or null;
    in
    lib.optional (src != null && lib.isDerivation src) src
  ) (lib.intersectLists (state.keepSources or [ ]) localPackages);

  # AMO accepts the add-on GUID in its "latest" download URL.
  firefoxExtensionSettings = lib.listToAttrs (
    map (id: {
      name = id;
      value = {
        installation_mode = "force_installed";
        install_url = "https://addons.mozilla.org/firefox/downloads/latest/${id}/latest.xpi";
      };
    }) firefoxExtensions
  );
in
{
  options.tulsi.state = {
    enable = lib.mkEnableOption "the TulsiOS declarative state file";

    file = lib.mkOption {
      type = lib.types.path;
      example = lib.literalExpression "./tulsi/state.json";
      description = ''
        JSON file (schema: state/schema.json) holding user-chosen packages,
        browser extensions and service toggles. Managed by tulsid, the
        Software Center and the Ocimum Assistant.
      '';
    };
  };

  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      { environment.systemPackages = map resolvePackage packageNames; }

      # Steam: its module, not just the package.
      { programs.steam.enable = lib.mkIf (builtins.elem "steam" withModules) true; }
      # Tailscale: tailscaled, not just the CLI. `tulsi service enable/disable
      # tailscale` sets the same option from `services` above, and wins.
      {
        services.tailscale.enable = lib.mkIf (builtins.elem "tailscale" withModules) (lib.mkDefault true);
      }

      (lib.mkIf (keptSources != [ ]) { system.extraDependencies = keptSources; })

      # Unfree agent CLIs whose licence was accepted in the Software Center.
      (lib.mkIf (acceptedUnfree != [ ]) {
        nixpkgs.config.allowUnfreePredicate = pkg: builtins.elem (lib.getName pkg) acceptedUnfree;
      })

      (lib.mkIf (firefoxExtensions != [ ]) {
        programs.firefox.enable = lib.mkDefault true;
        programs.firefox.policies.ExtensionSettings = firefoxExtensionSettings;
      })

      (lib.mkIf (chromiumExtensions != [ ]) {
        programs.chromium.enable = lib.mkDefault true;
        programs.chromium.extensions = chromiumExtensions;
      })

      # Phase 1: only `enable` is supported per service. Unknown service names
      # fail at evaluation time with the usual "option does not exist" error.
      { services = lib.mapAttrs (_: svc: { enable = svc.enable or false; }) services; }
    ]
  );
}
