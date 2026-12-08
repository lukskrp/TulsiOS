# Translating TulsiOS

TulsiOS uses a single gettext catalogue (`tulsios`) in `po/` for its Python apps,
desktop launchers, metainfo, and polkit actions (ADR 0024). All 78 languages in
`po/languages.txt` have machine-generated draft entries marked `#, fuzzy`.

Because `msgfmt` excludes `#, fuzzy` entries when compiling `.mo` files, the
system falls back to English until a reviewer verifies an entry and removes its
`#, fuzzy` flag.

## 1. Before You Start

Read [`po/GLOSSARY.md`](po/GLOSSARY.md) and [`po/README.md`](po/README.md) first.
Every translation must follow them:

- **Keep product and project names untranslated:** TulsiOS, Ocimum, SonicDE,
  XLibre, Starah, Express, Nix, NixOS, AI, etc. (full list in `po/GLOSSARY.md`).
- **Keep terms consistent** across the catalogue (and with Starah's `po/` when
  translating both in the same session).
- **Preserve placeholders and markup verbatim:** `{name}`, `{count}`, `%s`,
  `%d`, `<b>...</b>`, `<big>`, `<tt>`.
- **Preserve layout punctuation and whitespace:** leading `\n`, trailing `:`,
  ellipsis `…`, em dash `—`, `;` keyword separators, and final `.` where the
  English has one.
- **Keep length near the English** for buttons, menu items, and launcher labels.
- **Match plural forms** to the `Plural-Forms:` header in `po/<code>.po`, with
  `{count}` in every form.

## 2. Reviewing Fuzzy Drafts

1. Open `po/<code>.po` (for example `po/sv.po`).
2. Check each `#, fuzzy` entry against `msgid`, `# Translators:` comments, and
   the source location (`#: apps/...`).
3. Fix the `msgstr` (or `msgstr[0..n]`) if needed, then remove the `#, fuzzy`
   line (or `, fuzzy` from `#, fuzzy, python-brace-format`).
   - Do **not** remove `python-brace-format` or `c-format` flags.
   - If you are unsure of a string, leave `#, fuzzy` in place (or clear
     `msgstr ""`) so it safely falls back to English.

### Low-Resource Languages

Machine drafts in lower-resource languages—especially `as`, `ast`, `ca@valencia`,
`fur`, `lg`, `lo`, `oc`, `si`, `sr@latin`, `tg`—should be reviewed carefully by a
native speaker or stronger model before removing `#, fuzzy`.

## 3. Working in Batches with `scripts/i18n-po.py`

In WSL or a Nix shell with `polib`:

```sh
# Check counts (translated / fuzzy / untranslated)
python3 scripts/i18n-po.py status sv

# Export remaining untranslated strings in batches
python3 scripts/i18n-po.py export sv /tmp/batch_sv.json 200

# Import translated JSON (validates placeholders/markup/plurals, flags fuzzy)
python3 scripts/i18n-po.py import sv /tmp/batch_sv.json
```

## 4. Validation & Refreshing After Code Changes

Always validate every modified `.po` file before committing:

```sh
for f in po/*.po; do
  msgfmt -c --check-format -o /dev/null "$f" || echo "BROKEN: $f"
done
```

When Python or `.desktop.in` source strings change:

```sh
scripts/i18n-lint.py
scripts/i18n-update.sh   # regenerates po/tulsios.pot and runs msgmerge -U
```

Then build the locale package to verify `.mo` compilation:

```sh
nix build .#tulsios-locale
```