# The TulsiOS translation catalogue (ADR 0024): every po/<code>.po compiled to
# share/locale/<code>/LC_MESSAGES/tulsios.mo. msgfmt --check fails the build on a
# broken file; fuzzy (machine-drafted, not yet reviewed) entries are left out.
{
  lib,
  stdenvNoCC,
  gettext,
}:

stdenvNoCC.mkDerivation {
  pname = "tulsios-locale";
  version = "0.1.0";

  src = lib.fileset.toSource {
    root = ../..;
    fileset = lib.fileset.fileFilter (file: lib.hasSuffix ".po" file.name) ../../po;
  };

  nativeBuildInputs = [ gettext ];
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    for po in po/*.po; do
      code=$(basename "$po" .po)
      dir="$out/share/locale/$code/LC_MESSAGES"
      mkdir -p "$dir"
      msgfmt --check --check-format -o "$dir/tulsios.mo" "$po"
    done
    runHook postInstall
  '';

  meta = {
    description = "TulsiOS' translations for its own apps";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
  };
}
