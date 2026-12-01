//! In-memory package search index (built by nix/packages/package-index.nix).
//!
//! File format: JSON array of `[attr, pname, version, description, unfree,
//! mainProgram]` (`mainProgram` since ADR 0057; older indexes lack it).

use std::collections::HashMap;
use std::path::Path;

use tulsi_client::PackageInfo;

#[derive(Debug, Clone, serde::Deserialize)]
struct Row(
    String,
    String,
    String,
    String,
    bool,
    #[serde(default)] String,
);

pub struct Index {
    entries: Vec<Row>,
    by_attr: HashMap<String, usize>,
    /// Lower-case pname -> rows, shortest attribute first.
    by_pname: HashMap<String, Vec<usize>>,
    /// Every row, A–Z ignoring case, for browsing (ADR 0051).
    browse_all: Vec<usize>,
    /// The same without nested attributes (`python3Packages.x`).
    browse_top: Vec<usize>,
}

/// One page of [`Index::browse`].
#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize)]
pub struct BrowsePage {
    /// Rows in the whole (filtered) list.
    pub total: usize,
    /// Position of the first package on this page.
    pub offset: usize,
    pub packages: Vec<PackageInfo>,
}

impl Index {
    pub fn load(path: &Path) -> Result<Self, String> {
        let text = std::fs::read_to_string(path)
            .map_err(|e| format!("cannot read package index {}: {e}", path.display()))?;
        Self::from_json(&text)
    }

    pub fn from_json(text: &str) -> Result<Self, String> {
        let entries: Vec<Row> =
            serde_json::from_str(text).map_err(|e| format!("invalid package index: {e}"))?;
        let by_attr = entries
            .iter()
            .enumerate()
            .map(|(i, row)| (row.0.clone(), i))
            .collect();
        let mut by_pname: HashMap<String, Vec<usize>> = HashMap::new();
        for (i, row) in entries.iter().enumerate() {
            by_pname.entry(row.1.to_lowercase()).or_default().push(i);
        }
        for rows in by_pname.values_mut() {
            rows.sort_by_key(|&i| (entries[i].4, entries[i].0.len(), entries[i].0.clone()));
        }
        let mut browse_all: Vec<usize> = (0..entries.len()).collect();
        browse_all.sort_by_cached_key(|&i| (entries[i].0.to_lowercase(), entries[i].0.clone()));
        let browse_top = browse_all
            .iter()
            .copied()
            .filter(|&i| !entries[i].0.contains('.'))
            .collect();
        Ok(Self {
            entries,
            by_attr,
            by_pname,
            browse_all,
            browse_top,
        })
    }

    /// A page of every package A–Z (ignoring case). A non-empty `start` jumps
    /// to the first attribute at or after it ("m" → the first M package) and
    /// overrides `offset`. `top_level_only` leaves out nested attributes.
    pub fn browse(
        &self,
        offset: usize,
        limit: usize,
        start: &str,
        top_level_only: bool,
    ) -> BrowsePage {
        let order = if top_level_only {
            &self.browse_top
        } else {
            &self.browse_all
        };
        let start = start.trim().to_lowercase();
        let offset = if start.is_empty() {
            offset.min(order.len())
        } else {
            order.partition_point(|&i| self.entries[i].0.to_lowercase() < start)
        };
        let packages = order[offset..]
            .iter()
            .take(limit)
            .map(|&i| info(&self.entries[i]))
            .collect();
        BrowsePage {
            total: order.len(),
            offset,
            packages,
        }
    }

    pub fn contains(&self, attr: &str) -> bool {
        self.by_attr.contains_key(attr)
    }

    /// Packages whose pname is `name` (any case), free and top-level first.
    pub fn by_pname(&self, name: &str) -> Vec<PackageInfo> {
        self.by_pname
            .get(&name.to_lowercase())
            .map(|rows| rows.iter().map(|&i| info(&self.entries[i])).collect())
            .unwrap_or_default()
    }

    pub fn len(&self) -> usize {
        self.entries.len()
    }

    pub fn get(&self, attr: &str) -> Option<PackageInfo> {
        self.by_attr.get(attr).map(|&i| info(&self.entries[i]))
    }

    /// Best matches first: exact attribute, attribute prefix, name match,
    /// attribute substring, then all words in the description. Ties prefer
    /// free software, then shorter (usually top-level) attribute names.
    pub fn search(&self, query: &str, limit: usize) -> Vec<PackageInfo> {
        let query = query.trim().to_lowercase();
        if query.is_empty() {
            return Vec::new();
        }
        let words: Vec<&str> = query.split_whitespace().collect();

        let mut hits: Vec<(u8, usize, &Row)> = self
            .entries
            .iter()
            .filter_map(|row| score(row, &query, &words).map(|s| (s, row.0.len(), row)))
            .collect();
        hits.sort_by(|a, b| (a.0, a.2 .4, a.1, &a.2 .0).cmp(&(b.0, b.2 .4, b.1, &b.2 .0)));
        hits.into_iter()
            .take(limit)
            .map(|(_, _, row)| info(row))
            .collect()
    }

    /// Up to `n` attribute names similar to `attr`, for "did you mean" hints:
    /// close typos first (edit distance ≤ 2 on top-level names), then
    /// search matches.
    pub fn suggest(&self, attr: &str, n: usize) -> Vec<String> {
        let wanted = attr.to_lowercase();
        // A swapped letter pair ("vcl" for "vlc") is distance 2.
        let max_distance = if wanted.chars().count() <= 2 { 1 } else { 2 };
        let mut close: Vec<(usize, &str)> = self
            .entries
            .iter()
            .map(|row| row.0.as_str())
            .filter(|a| !a.contains('.'))
            .filter_map(|a| {
                let d = levenshtein(&wanted, &a.to_lowercase(), max_distance)?;
                Some((d, a))
            })
            .collect();
        close.sort_by_key(|&(d, a)| (d, a.len(), a));

        let mut out: Vec<String> = close.into_iter().map(|(_, a)| a.to_string()).collect();
        for p in self.search(attr, n) {
            if !out.contains(&p.attr) {
                out.push(p.attr);
            }
        }
        out.truncate(n);
        out
    }
}

/// Edit distance between `a` and `b`, or None if it exceeds `max`.
fn levenshtein(a: &str, b: &str, max: usize) -> Option<usize> {
    let a: Vec<char> = a.chars().collect();
    let b: Vec<char> = b.chars().collect();
    if a.len().abs_diff(b.len()) > max {
        return None;
    }
    let mut prev: Vec<usize> = (0..=b.len()).collect();
    for (i, ca) in a.iter().enumerate() {
        let mut cur = vec![i + 1; b.len() + 1];
        for (j, cb) in b.iter().enumerate() {
            let cost = usize::from(ca != cb);
            cur[j + 1] = (prev[j] + cost).min(prev[j + 1] + 1).min(cur[j] + 1);
        }
        if cur.iter().min().copied().unwrap_or(0) > max {
            return None;
        }
        prev = cur;
    }
    let d = prev[b.len()];
    (d <= max).then_some(d)
}

fn score(row: &Row, query: &str, words: &[&str]) -> Option<u8> {
    let attr = row.0.to_lowercase();
    let pname = row.1.to_lowercase();
    if attr == query {
        return Some(0);
    }
    if pname == query {
        return Some(1);
    }
    if attr.starts_with(query) || pname.starts_with(query) {
        return Some(2);
    }
    if attr.contains(query) || pname.contains(query) {
        return Some(3);
    }
    let desc = row.3.to_lowercase();
    if words
        .iter()
        .all(|w| attr.contains(w) || pname.contains(w) || desc.contains(w))
    {
        return Some(4);
    }
    None
}

fn info(row: &Row) -> PackageInfo {
    PackageInfo {
        attr: row.0.clone(),
        pname: row.1.clone(),
        version: row.2.clone(),
        description: row.3.clone(),
        unfree: row.4,
        installed: false,
        license: None,
        license_accepted: false,
        local: false,
        origin: String::new(),
        main_program: row.5.clone(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const FIXTURE: &str = r#"[
        ["cowsay","cowsay","3.8.4","Program which generates ASCII pictures of a cow with a message",false,"cowsay"],
        ["firefox","firefox","145.0","Web browser built from Firefox source tree",false],
        ["firefox-esr","firefox-esr","140.5esr","Web browser built from Firefox source tree",false],
        ["gimp","gimp","3.0.6","GNU Image Manipulation Program",false],
        ["python3Packages.cowsay","cowsay","6.1","Python cowsay clone",false],
        ["steam","steam","1.0","Digital distribution platform",true],
        ["vlc","vlc","3.0.21","Cross-platform media player and streaming server",false]
    ]"#;

    fn index() -> Index {
        Index::from_json(FIXTURE).unwrap()
    }

    fn attrs(results: Vec<PackageInfo>) -> Vec<String> {
        results.into_iter().map(|p| p.attr).collect()
    }

    #[test]
    fn exact_match_first_then_shorter_attrs() {
        assert_eq!(
            attrs(index().search("cowsay", 10)),
            ["cowsay", "python3Packages.cowsay"]
        );
        assert_eq!(
            attrs(index().search("firefox", 10)),
            ["firefox", "firefox-esr"]
        );
    }

    #[test]
    fn free_before_unfree_on_ties() {
        let idx = Index::from_json(
            r#"[["svp","svp","4.7","video player booster",true],
                ["mpv","mpv","0.40","video player",false]]"#,
        )
        .unwrap();
        assert_eq!(attrs(idx.search("video player", 10)), ["mpv", "svp"]);
    }

    #[test]
    fn description_words_match() {
        assert_eq!(attrs(index().search("image manipulation", 10)), ["gimp"]);
        assert_eq!(attrs(index().search("Media Player", 10)), ["vlc"]);
    }

    #[test]
    fn limit_and_empty_query() {
        assert_eq!(index().search("e", 2).len(), 2);
        assert!(index().search("   ", 10).is_empty());
    }

    #[test]
    fn lookup_and_suggest() {
        let idx = index();
        assert_eq!(idx.len(), 7);
        assert!(idx.get("steam").unwrap().unfree);
        assert!(idx.get("nope").is_none());
        assert_eq!(idx.suggest("firef", 1), ["firefox"]);
        assert_eq!(idx.suggest("cowsy", 1), ["cowsay"]);
        assert_eq!(idx.suggest("vcl", 1), ["vlc"]);
        assert!(idx.suggest("qqqqqqqq", 3).is_empty());
    }

    #[test]
    fn main_program_when_the_index_has_it() {
        let idx = index();
        assert_eq!(idx.get("cowsay").unwrap().main_program, "cowsay");
        // Rows of older indexes (five fields) still load, without one.
        assert_eq!(idx.get("vlc").unwrap().main_program, "");
    }

    #[test]
    fn browse_pages_and_jumps() {
        let idx = Index::from_json(
            r#"[["Zed","zed","1","",false],
                ["alpha","alpha","1","",false],
                ["beta","beta","1","",false],
                ["python3Packages.alpha","alpha","1","",false],
                ["mpv","mpv","1","",false]]"#,
        )
        .unwrap();
        let attrs = |p: BrowsePage| p.packages.into_iter().map(|p| p.attr).collect::<Vec<_>>();
        // A–Z ignoring case, nested attributes left out.
        let page = idx.browse(0, 10, "", true);
        assert_eq!((page.total, page.offset), (4, 0));
        assert_eq!(attrs(page), ["alpha", "beta", "mpv", "Zed"]);
        assert_eq!(attrs(idx.browse(1, 2, "", true)), ["beta", "mpv"]);
        assert_eq!(idx.browse(0, 10, "", false).total, 5);
        // Jumping to a letter sets the offset.
        let page = idx.browse(0, 2, "M", true);
        assert_eq!(page.offset, 2);
        assert_eq!(attrs(page), ["mpv", "Zed"]);
        let page = idx.browse(0, 2, "q", false);
        assert_eq!(page.offset, 4);
        assert_eq!(attrs(page), ["Zed"]);
        // Past the end is an empty page, not an error.
        let page = idx.browse(99, 10, "", true);
        assert_eq!((page.offset, page.packages.len()), (4, 0));
    }

    #[test]
    fn edit_distance() {
        assert_eq!(levenshtein("cowsy", "cowsay", 2), Some(1));
        assert_eq!(levenshtein("gimp", "gimp", 2), Some(0));
        assert_eq!(levenshtein("firef", "firefox", 2), Some(2));
        assert_eq!(levenshtein("abc", "xyzabc", 2), None);
    }
}
