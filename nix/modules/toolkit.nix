# tulsi.toolkit — software made with GTK only, on Ocimum Desktop and dwm
# (ADR 0065, 0067).
#
# Ocimum Desktop and dwm are GTK; SonicDE is Qt. A small computer pays twice, in
# disk and in memory, for a second toolkit. `tulsi.toolkit.only` (the installer's
# "Toolkit" page, "GTK only") means nothing made with Qt is installed. Three things
# brought Qt in before: firewalld's GUI build (its Qt tray applet; firewall-config
# is GTK), HP's printer-setup windows in hplip (Qt 5; printing doesn't need them)
# and Brave's optional Qt theme shims. Their GTK-only builds are used instead
# (firewall.nix, printing-scanning.nix, and the browser below);
# checks.gtk-only-closure keeps it so.
#
# SonicDE uses both toolkits, and `only` is refused there: Qt's own stack brings GTK
# along (qtbase's GTK theme plugin, Plasma's dependencies), and so do TulsiOS's own
# tools, so "Qt only" would need a second build of all of Qt and KDE (ADR 0067).
#
# With or without `only`, the Software Center marks the apps of the other family,
# from the toolkit index (/etc/tulsi/toolkit.json).
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.toolkit;
in
{
  options.tulsi.toolkit = {
    only = lib.mkEnableOption ''
      software made with GTK only, nothing made with Qt, on Ocimum Desktop and dwm
      (the installer's "Toolkit" page, ADR 0065 and 0067). Not with SonicDE, which
      uses both toolkits'';

    family = lib.mkOption {
      type = lib.types.enum [
        "gtk"
        "qt"
      ];
      readOnly = true;
      default = if config.sonic.desktop.enable || config.tulsi.kde.enable then "qt" else "gtk";
      defaultText = lib.literalMD ''"qt" on SonicDE, otherwise "gtk"'';
      description = "The toolkit family of the desktop's own apps.";
    };

    gtkOnly = lib.mkOption {
      type = lib.types.bool;
      readOnly = true;
      default = cfg.only && cfg.family == "gtk";
      defaultText = lib.literalExpression ''only && family == "gtk"'';
      description = "Whether nothing made with Qt is installed (`only`, on a GTK desktop).";
    };

    index = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = ''
        Which packages are made with which toolkit: JSON, attribute name to "gtk",
        "qt" or "both" (nix/packages/toolkit-index). The Software Center marks
        apps of the other family with it. null: no marks.
      '';
    };
  };

  config = lib.mkMerge [
    {
      assertions = [
        {
          assertion = cfg.only -> cfg.family == "gtk";
          message = ''
            tulsi.toolkit.only is for Ocimum Desktop and dwm (GTK only). SonicDE uses
            both GTK and Qt, so it can't keep to one toolkit (ADR 0067): remove
            `tulsi.toolkit.only = true;` from configuration.nix.'';
        }
      ];
      environment.etc."tulsi/toolkit.json".text = builtins.toJSON {
        inherit (cfg) family only;
        index = if cfg.index == null then null else "${cfg.index}";
      };
    }

    # Brave without its Qt theme shims (it falls back to GTK, which it uses anyway).
    (lib.mkIf cfg.gtkOnly {
      ocimum.desktop.browser.package = lib.mkDefault (
        (pkgs.brave-origin.override { qt6.qtbase = pkgs.emptyDirectory; }).overrideAttrs (old: {
          postFixup = (old.postFixup or "") + ''
            rm -f $out/opt/*/*/libqt5_shim.so $out/opt/*/*/libqt6_shim.so
          '';
        })
      );
    })
  ];
}
