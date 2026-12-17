# tulsi.firewall: firewalld with two profiles, Home and Public (ADR 0048).
#
# - The firewall is firewalld (NixOS's `networking.firewall.backend = "firewalld"`),
#   so everything TulsiOS opens with `networking.firewall.allowed*` (LocalSend,
#   printers and scanners, Network Displays, …) still applies, and NetworkManager
#   puts each network in a zone.
# - Two zones are the profiles people choose per network in the Firewall app:
#   * home: what TulsiOS's features need, plus the person's own rules for home;
#   * public: nothing reaches this computer except DHCPv6 and mDNS answers, plus
#     the person's own rules for public networks.
#   A network nobody has classified yet is public (firewalld's default zone), and
#   the first time it connects the Firewall prompt asks, as Windows does: "Do you
#   trust this network?" Home or Public is saved on the NetworkManager connection.
# - The person's own rules (`tulsi.firewall.allowed`) come from the Firewall app
#   (tulsi-firewall), saved in configuration.nix through `tulsi config`, so they
#   are in History and can be undone.
# - firewall-config, firewalld's own GTK window, is there for advanced changes.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.firewall;
  fw = config.networking.firewall;
  anyDesktop = config.ocimum.desktop.enable || config.tulsi.hyprland.enable || config.tulsi.cosmic.enable || config.tulsi.kde.enable || config.sonic.desktop.enable || config.tulsi.dwm.enable;

  # What TulsiOS's own features opened, as firewalld ports (as nixos-fw-default has them).
  portOf = protocol: port: { inherit protocol port; };
  featurePorts =
    map (portOf "tcp") (fw.allowedTCPPorts ++ fw.allowedTCPPortRanges)
    ++ map (portOf "udp") (fw.allowedUDPPorts ++ fw.allowedUDPPortRanges);

  firewalldGui = pkgs.firewalld.override { withGui = true; };
  # GTK only (ADR 0065): firewall-config without the Qt tray applet, whose Python
  # brings PyQt6 and with it all of Qt 6, QtWebEngine included (about 800 MB).
  pythonGtk = pkgs.python3.withPackages (ps: [
    ps.dbus-python
    ps.nftables
    ps.pygobject3
  ]);
  isQt = p: lib.hasInfix "wrap-qt" (p.name or "") || (p.pname or "") == "qtbase";
  firewalldGtk = firewalldGui.overrideAttrs (old: {
    nativeBuildInputs = lib.filter (p: !isQt p) old.nativeBuildInputs;
    buildInputs = map (p: if lib.hasSuffix "-env" (p.name or "") then pythonGtk else p) (
      lib.filter (p: !isQt p) old.buildInputs
    );
    postInstall = old.postInstall + ''
      rm $out/bin/firewall-applet $out/etc/xdg/autostart/firewall-applet.desktop
    '';
    preFixup = ''
      makeWrapperArgs+=("''${gappsWrapperArgs[@]}")
    '';
    postFixup = ''
      chmod +x $out/share/firewalld/*.py
      patchShebangs --host $out/share/firewalld/*.py
      wrapPythonProgramsIn "$out/bin" "$out ${pythonGtk}"
    '';
  });

  rulesFor = profile: lib.filter (r: lib.elem profile r.profiles) cfg.allowed;
  portsFor =
    profile:
    map (r: portOf r.protocol r.port) (lib.filter (r: r.port != null) (rulesFor profile));
  servicesFor =
    profile: map (r: r.service) (lib.filter (r: r.service != null) (rulesFor profile));

  # Like nixos-fw-default: drop (or reject) the rest, answer pings if allowed.
  base = {
    target = if fw.rejectPackets then "%%REJECT%%" else "DROP";
    icmpBlockInversion = true;
    icmpBlocks = lib.mkIf fw.allowPing [ "echo-request" ];
  };

  rule = lib.types.submodule {
    options = {
      name = lib.mkOption {
        type = lib.types.str;
        description = "What the rule is for, as the Firewall app shows it.";
      };
      port = lib.mkOption {
        type = lib.types.nullOr lib.types.port;
        default = null;
        description = "A port to open (with `protocol`), or null for a `service`.";
      };
      protocol = lib.mkOption {
        type = lib.types.enum [
          "tcp"
          "udp"
        ];
        default = "tcp";
        description = "The port's protocol.";
      };
      service = lib.mkOption {
        type = lib.types.nullOr lib.types.str;
        default = null;
        description = "A firewalld service name (e.g. \"ssh\", \"kdeconnect\"), instead of a port.";
      };
      profiles = lib.mkOption {
        type = lib.types.listOf (
          lib.types.enum [
            "home"
            "public"
          ]
        );
        default = [ "home" ];
        description = "On which networks the rule applies.";
      };
    };
  };
in
{
  options.tulsi.firewall = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = anyDesktop && !config.tulsi.installer.enable;
      defaultText = lib.literalMD "on with any TulsiOS desktop, except the live installer";
      description = "firewalld with Home and Public profiles, the Firewall app and firewall-config.";
    };
    active = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Whether the firewall filters at all (the Firewall app's On/Off switch); the app stays either way.";
    };
    allowed = lib.mkOption {
      type = lib.types.listOf rule;
      default = [ ];
      example = lib.literalExpression ''[ { name = "Web server"; port = 8080; } { name = "SSH"; service = "ssh"; profiles = [ "home" "public" ]; } ]'';
      description = "The person's own openings, from the Firewall app.";
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = lib.all (r: (r.port == null) != (r.service == null)) cfg.allowed;
        message = "Each tulsi.firewall.allowed rule needs either a port or a service, not both.";
      }
    ];

    # Looking is free: the person at the computer may read firewalld's state (the
    # Firewall app's list of what is open, firewall-config without a password just
    # to look). Changing it still asks, as firewalld's own policy says.
    security.polkit.extraConfig = ''
      polkit.addRule(function(action, subject) {
        if ((action.id == "org.fedoraproject.FirewallD1.info" ||
             action.id == "org.fedoraproject.FirewallD1.config.info") && subject.local && subject.active)
          return polkit.Result.YES;
      });
    '';

    # firewalld's GUI build also starts its Qt tray applet at login; the Firewall app
    # and its network prompt do that job here, in GTK.
    environment.etc."xdg/autostart/firewall-applet.desktop".text = ''
      [Desktop Entry]
      Type=Application
      Name=Firewall Applet
      Hidden=true
    '';

    # Off (the app's switch): no firewall at all, the app and firewall-config stay.
    networking.firewall.enable = cfg.active;
    networking.firewall.backend = "firewalld";
    # firewalld's own backend is nftables (iptables in firewalld is deprecated);
    # iptables-nft keeps `iptables` working for tools that still use it (Docker, …).
    networking.nftables.enable = lib.mkDefault true;
    environment.systemPackages = [
      (pkgs.callPackage ../packages/tulsi-firewall.nix { })
      config.services.firewalld.package
    ];
    services.firewalld = {
      enable = cfg.active;
      # With firewall-config, firewalld's GTK window (Advanced… in the Firewall app).
      package = if config.tulsi.toolkit.gtkOnly then firewalldGtk else firewalldGui;
      # Unclassified networks are public until the person says otherwise (the prompt).
      settings.DefaultZone = "public";
      zones = {
        home = base // {
          short = "Home";
          description = "Networks you trust, such as your home Wi-Fi: what TulsiOS's features need is open (LocalSend, printers, casting to a TV), and your own rules for home networks.";
          services = [
            "dhcpv6-client"
            "mdns"
          ]
          ++ servicesFor "home";
          ports = featurePorts ++ portsFor "home";
          # A tailnet is the person's own devices: Tailscale's interface is Home, not
          # the default Public, so SSH, LocalSend and the like work between them
          # (ADR 0054's second addendum). NetworkManager doesn't manage it, so the
          # prompt never asks about it.
          interfaces = lib.optional config.services.tailscale.enable config.services.tailscale.interfaceName;
        };
        public = base // {
          short = "Public";
          description = "Networks you don't trust, such as a café's or hotel's Wi-Fi: nothing on the network can reach this computer, except your own rules for public networks.";
          services = [
            "dhcpv6-client"
            "mdns"
          ]
          ++ servicesFor "public";
          ports = portsFor "public";
        };
        # GNOME Network Displays puts its Wi-Fi Direct link to a TV here (it creates
        # the same zone itself when it can; declared so it's there from the start).
        P2P-WiFi-Display = {
          target = "%%REJECT%%";
          short = "GNOME Network Displays WiFi-Display";
          description = "For GNOME Network Displays' Wi-Fi Direct (Miracast) connections to TVs.";
          services = [
            "dhcp"
            "dns"
          ];
          ports = [
            (portOf "tcp" 7236)
            (portOf "tcp" 7237)
          ];
          protocols = [
            "icmp"
            "ipv6-icmp"
          ];
        };
      };
    };
  };
}
