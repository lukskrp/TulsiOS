# tulsi.bluetoothSound: Bluetooth and sound as installed machines have them
# (ADR 0050). nix/hosts/desktop turns it on; the desktops bring their own
# Bluetooth and volume tools (Ocimum: Blueman and Cinnamon's sound applet;
# SonicDE: BlueDevil and plasma-pa; dwm: Blueman, pasystray and pavucontrol).
{ config, lib, ... }:
{
  options.tulsi.bluetoothSound.enable = lib.mkEnableOption ''
    Bluetooth (BlueZ) and sound (PipeWire with WirePlumber, ALSA and PulseAudio
    clients), with Bluetooth's battery levels and fast reconnects'';

  config = lib.mkIf config.tulsi.bluetoothSound.enable {
    services.pipewire = {
      enable = lib.mkDefault true;
      alsa.enable = lib.mkDefault true;
      pulse.enable = lib.mkDefault true;
    };
    security.rtkit.enable = lib.mkDefault true;

    # Experimental: the battery level of headsets, mice and keyboards (BlueZ's
    # battery provider), shown by Blueman, BlueDevil and PipeWire.
    # FastConnectable: paired headsets reconnect faster. powerOnBoot stays on, so a
    # paired keyboard works at the greeter.
    hardware.bluetooth = {
      enable = lib.mkDefault true;
      settings.General = {
        Experimental = lib.mkDefault true;
        FastConnectable = lib.mkDefault true;
      };
    };
  };
}
