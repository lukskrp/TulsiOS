#!/bin/sh
# Regenerates po/tulsios.pot from the files in po/POTFILES, then merges it into
# every po/<code>.po (ADR 0024). Needs gettext: `nix develop`, or
# `nix shell nixpkgs#gettext`. Run from anywhere in the repo.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

ident='--from-code=UTF-8 --add-comments=Translators: --package-name=TulsiOS --msgid-bugs-address=https://github.com/lukskrp/TulsiOS'

grep -E '\.py$' po/POTFILES > "$tmp/py.list" || true
grep -E '\.desktop\.in$' po/POTFILES > "$tmp/desktop.list" || true

if [ -s "$tmp/py.list" ]; then
  # shellcheck disable=SC2086
  xgettext --language=Python $ident \
    -k_ -kN_ -kngettext:1,2 -kpgettext:1c,2 \
    -f "$tmp/py.list" -o "$tmp/py.pot"
fi
if [ -s "$tmp/desktop.list" ]; then
  # shellcheck disable=SC2086
  xgettext --language=Desktop $ident \
    -k -kName -kGenericName -kComment -kKeywords \
    -f "$tmp/desktop.list" -o "$tmp/desktop.pot"
fi

set --
for p in "$tmp/py.pot" "$tmp/desktop.pot"; do
  [ -f "$p" ] && set -- "$@" "$p"
done
msgcat --sort-output "$@" -o po/tulsios.pot
echo "wrote po/tulsios.pot: $(grep -c '^msgid ' po/tulsios.pot) entries"

for po in po/*.po; do
  [ -e "$po" ] || continue
  msgmerge --quiet --update --backup=none "$po" po/tulsios.pot
done
