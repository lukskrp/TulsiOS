# tulsi.appearance — dark or light, as the installer looked when it finished
# (ADR 0069).
#
# The installer (Calamares with TulsiOS's patch) starts dark and has a switch in
# its sidebar; configuration.nix gets the choice. Each desktop follows it:
#
# - Ocimum Desktop: Mint-Y-Dark or Mint-Y (GTK and Cinnamon themes);
# - dwm: the same GTK theme, and GTK's prefer-dark setting;
# - SonicDE: "TulsiOS (Silver)" based on Silver Dark or Silver Light.
#
# Unset (null), each desktop keeps its own default: dark on Ocimum and dwm,
# light on SonicDE. These are defaults for new users; everyone can change their
# own look in the desktop's settings or with the Themes app.
{ lib, ... }:

{
  options.tulsi.appearance = lib.mkOption {
    type = lib.types.nullOr (
      lib.types.enum [
        "dark"
        "light"
      ]
    );
    default = null;
    example = "light";
    description = ''
      The desktop's look for new users: "dark" or "light" (the installer's switch).
      null keeps each desktop's own default (dark on Ocimum Desktop and dwm, light on
      SonicDE).
    '';
  };
}
