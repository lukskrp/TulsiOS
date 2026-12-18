# TulsiOS's GRUB theme: NixOS's (its fonts, menu frame and countdown bar) with the
# Tulsi Leaf wallpaper, cropped to fill the screen whatever its shape instead of
# stretched, and the TulsiOS logo above the menu. Used by the live ISO's UEFI boot
# menu and by installed systems that boot with GRUB (BIOS).
{
  runCommand,
  imagemagick,
  librsvg,
  nixos-grub2-theme,
}:

let
  # TulsiOS's own artwork (copies of the Ocimum Desktop leaf and white logo,
  # vendored in data/ so the boot menu cannot drift from the desktop's).
  wallpaper = ../../data/wallpapers/tulsios-leaf.png;
  logo = ../../data/icons/tulsi-start-white.svg;
in
runCommand "tulsios-grub-theme"
  {
    nativeBuildInputs = [
      imagemagick
      librsvg
    ];
  }
  ''
    cp -r ${nixos-grub2-theme} $out
    chmod -R u+w $out

    # GRUB reads plain 8-bit RGB PNGs. The leaf is rendered at 1920x1080
    # (center-cropped, like the ISO's other splash images): the theme's
    # crop scaling then fills any taller/wider mode from a full-resolution
    # master instead of upscaling the 1672x941 original.
    magick ${wallpaper} -resize 1920x1080^ -gravity center -extent 1920x1080 -strip PNG24:$out/background.png
    # The white logo reads on the dark green wallpaper.
    rsvg-convert -w 100 -h 100 ${logo} -o $out/logo.png

    substituteInPlace $out/theme.txt \
      --replace-fail 'width = 319' 'width = 100' \
      --replace-fail 'left = 50%-160 # (image width) / 2 = 160' 'left = 50%-50 # (image width) / 2' \
      --replace-fail 'desktop-image: "background.png"' \
        'desktop-image: "background.png"
    # Fill the screen without distorting the wallpaper (GRUB 2.12+): crop what does not fit.
    desktop-image-scale-method: "crop"
    desktop-image-h-align: "center"
    desktop-image-v-align: "center"'
  ''
