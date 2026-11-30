# ADR 0051: Browsing the Software Center

Status: accepted (2026-11-30).

## Context

- **Only Featured helps people find software.** It has about a dozen apps (ADR 0034).
  Everything else is found only by searching for it by name or purpose. A person
  testing 0.2.0 asked for a category column and a way to scroll or page through more
  software.
- **The package index has no categories.**
  - `tulsi-package-index` is all of nixpkgs (about 138,000 attributes, 25,000 of them
    top-level) as `[attr, pname, version, description, unfree]`.
  - nixpkgs has no category, icon or AppStream metadata.
  - Most entries are libraries, language packages and command-line tools.
- **tulsid's `Search`** returns nothing for an empty query and has no offset, so there
  was no way to list the index.
- **Pages** were switched by a header-bar `StackSwitcher` with seven tabs, which had no
  room for more.

## Decision

- **A sidebar replaces the tabs.**
  - The Software Center's left column lists Featured, ten categories and All Software
    for browsing.
  - After a line, it lists Search, AI Agents, Installed, Extensions, Updates and History.
  - Page names didn't change, so `--page NAME` and the `show-page` action still work. The
    new pages are `cat-<id>` (e.g. `--page cat-games`) and `all`.
- **Curated categories (`categories.json`).**
  - The ten categories are Internet, Office, Graphics & Photos, Audio & Video, Games,
    Education, Development, System & Utilities, Accessibility and Science.
  - They hold about 180 free desktop apps, best first, each with a plain one-line
    description. They're shown with the same rows and Install/Remove buttons as Featured.
  - Every app Featured recommends is also in a category (a unit test checks this).
  - `checks.ai-agents-index` fails if an app is missing from the package index or is
    unfree, as for Featured.
  - A curated list was chosen over generated categories. Matching nixpkgs attributes to
    AppStream or Flathub data is unreliable, and a list of desktop apps that someone
    picked is what people browsing need.
- **All Software lists the whole index A–Z.**
  - tulsid's new `Browse(offset, limit, start, top_level)` returns
    `{total, offset, packages}`. Packages are sorted ignoring case and marked installed
    as in Search.
  - A non-empty `start` jumps to the first package at or after it.
  - `top_level` leaves out nested attributes such as `python3Packages.x`. It's on by
    default, with a "Show libraries and language packages" switch.
  - The page shows 50 rows at a time, with Previous/Next, "Page 3 of 502", and A–Z
    buttons to jump.
  - Each page is a fresh, fast reply from tulsid's in-memory index. Rows aren't kept
    across pages, so the window stays light.

## Consequences

- People can find software by looking around, in both a short curated list and the
  whole index.
- **`categories.json` has to be maintained.** A renamed or removed attribute fails
  `checks.ai-agents-index` instead of showing a dead row.
- **Most packages still have a generic icon** (ROADMAP's known limit). Category rows use
  the app's icon when the icon theme has one.

## Testing

- **Unit tests:**
  - `cargo test -p tulsid`: `browse_pages_and_jumps` covers the order ignoring case,
    paging, letter jumps, nested attributes and past-the-end pages.
  - `tests/test_categories.py`: the file's shape, Featured ⊂ categories, and the paging
    arithmetic.
- **`checks.software-center`:**
  - calls `Browse` over D-Bus for the first page, the next page and a jump to "s";
  - opens `--page cat-internet` and the All Software page, with screenshots.
- **`checks.ai-agents-index`:** every categorised app is in the index and free.
