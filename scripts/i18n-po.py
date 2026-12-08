#!/usr/bin/env python3
"""Translation helper for TulsiOS' po catalogues (ADR 0024).

  i18n-po.py status CODE            counts for po/CODE.po
  i18n-po.py export CODE OUT.json [N]  the next N untranslated entries (all if no N)
  i18n-po.py import CODE IN.json    apply translations, flagged fuzzy

A translation is refused, and reported, when it changes the placeholders of its
msgid ({name}, %s, %d...), the markup (<b>...</b>), or when a plural has the
wrong number of forms. Imported entries get the fuzzy flag: msgfmt leaves them
out of the build until a reviewer removes the flag.

Needs polib. In WSL: nix shell nixpkgs#python3 with PYTHONPATH set to the
polib package's site-packages (see po/README.md).
"""

import json
import os
import sys

import polib

PO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "po")


def signature(text):
    """Placeholders and markup of a string, as a sorted list (order-independent)."""
    sig = []
    i = 0
    while True:
        j = text.find("{", i)
        if j < 0:
            break
        k = text.find("}", j)
        if k < 0:
            break
        sig.append(text[j:k + 1])
        i = k + 1
    for conv in "sdif":
        sig += ["%" + conv] * text.count("%" + conv)
    i = 0
    while True:
        j = text.find("<", i)
        if j < 0:
            break
        k = text.find(">", j)
        if k < 0:
            break
        sig.append(text[j:k + 1])
        i = k + 1
    return sorted(sig)


def nplurals(po):
    meta = po.metadata.get("Plural-Forms", "")
    if "nplurals=" not in meta:
        return 2
    return int(meta.split("nplurals=")[1].split(";")[0])


def load(code):
    path = os.path.join(PO_DIR, code + ".po")
    if not os.path.exists(path):
        sys.exit("no such catalogue: " + path)
    return polib.pofile(path), path


def is_untranslated(entry):
    if entry.obsolete or entry.msgid == "":
        return False
    if entry.msgid_plural:
        return not any(entry.msgstr_plural.values())
    return not entry.msgstr


def status(code):
    po, _ = load(code)
    live = [e for e in po if not e.obsolete and e.msgid != ""]
    done = [e for e in live if not is_untranslated(e) and "fuzzy" not in e.flags]
    fuzzy = [e for e in live if "fuzzy" in e.flags]
    todo = [e for e in live if is_untranslated(e)]
    print(code + ": " + str(len(live)) + " strings, " + str(len(done)) + " translated, "
          + str(len(fuzzy)) + " fuzzy (drafts), " + str(len(todo)) + " untranslated")


def export(code, out, count=None):
    po, _ = load(code)
    forms = nplurals(po)
    items = []
    for n, entry in enumerate(po):
        if count is not None and len(items) >= count:
            break
        if not is_untranslated(entry):
            continue
        item = {"id": n, "msgid": entry.msgid}
        if entry.msgid_plural:
            item["msgid_plural"] = entry.msgid_plural
            item["forms"] = forms
        if entry.comment:
            item["comment"] = entry.comment
        if entry.occurrences:
            item["source"] = entry.occurrences[0][0]
        items.append(item)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print("exported " + str(len(items)) + " untranslated strings to " + out)


def import_(code, source):
    po, path = load(code)
    forms = nplurals(po)
    by_msgid = {}
    for entry in po:
        by_msgid[entry.msgid] = entry
    with open(source, encoding="utf-8") as f:
        items = json.load(f)
    accepted = 0
    refused = []
    for item in items:
        entry = by_msgid.get(item.get("msgid"))
        if entry is None or entry.obsolete:
            refused.append((item.get("msgid", "?")[:60], "not in the catalogue"))
            continue
        want = item.get("msgstr")
        if entry.msgid_plural:
            if not isinstance(want, list) or len(want) != forms:
                refused.append((entry.msgid[:60], "needs " + str(forms) + " plural forms"))
                continue
            bad = [w for w in want if signature(w) != signature(entry.msgid)
                   and signature(w) != signature(entry.msgid_plural)]
            if bad or not all(want):
                refused.append((entry.msgid[:60], "empty or changed placeholder in a plural form"))
                continue
            entry.msgstr_plural = {i: w for i, w in enumerate(want)}
        else:
            if not isinstance(want, str) or not want:
                refused.append((entry.msgid[:60], "empty"))
                continue
            if signature(want) != signature(entry.msgid):
                refused.append((entry.msgid[:60], "placeholders or markup differ"))
                continue
            entry.msgstr = want
        if "fuzzy" not in entry.flags:
            entry.flags.append("fuzzy")
        accepted += 1
    po.save(path)
    print("accepted " + str(accepted) + ", refused " + str(len(refused)))
    for msgid, why in refused[:40]:
        print("  refused: " + why + ": " + msgid)


def main(argv):
    if len(argv) >= 2 and argv[0] == "status":
        status(argv[1])
    elif len(argv) in (3, 4) and argv[0] == "export":
        export(argv[1], argv[2], int(argv[3]) if len(argv) == 4 else None)
    elif len(argv) == 3 and argv[0] == "import":
        import_(argv[1], argv[2])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
