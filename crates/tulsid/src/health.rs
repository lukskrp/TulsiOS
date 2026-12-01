//! Is the system healthy after starting with an upgrade on trial? (ADR 0056)
//!
//! Before an upgrade, tulsid measures the running system; after the restart into
//! it, the same again. The upgrade is kept when nothing got worse, and undone
//! (the system before comes back at the next restart) when something did:
//!
//! - a system service failed that hadn't failed before;
//! - a key service that ran before (the login screen, NetworkManager) doesn't;
//! - the computer was online before (a default route) and isn't now;
//! - fewer sound cards or graphics devices than before.
//!
//! It measures what a person would notice first, not everything: a working
//! desktop session can't be checked without one.

use std::time::Duration;

use serde::{Deserialize, Serialize};
use tokio::process::Command;

/// Services whose stopping a person would notice at once.
pub const KEY_UNITS: [&str; 3] = [
    "display-manager.service",
    "NetworkManager.service",
    "dbus.service",
];

#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct Health {
    /// System units in the failed state.
    pub failed_units: Vec<String>,
    /// The [`KEY_UNITS`] that are active.
    pub active: Vec<String>,
    /// A default route exists.
    pub online: bool,
    pub sound_cards: u32,
    pub graphics: u32,
}

/// What got worse from `before` to `now`, for a person (empty: nothing).
pub fn problems(before: &Health, now: &Health) -> Vec<String> {
    let mut out = Vec::new();
    let new_failures: Vec<&str> = now
        .failed_units
        .iter()
        .filter(|u| !before.failed_units.contains(u))
        .map(String::as_str)
        .collect();
    if !new_failures.is_empty() {
        out.push(format!("these services failed: {}", new_failures.join(", ")));
    }
    for unit in &before.active {
        if !now.active.contains(unit) {
            let what = match unit.as_str() {
                "display-manager.service" => "the login screen",
                "NetworkManager.service" => "the network service",
                other => other,
            };
            out.push(format!("{what} isn't running"));
        }
    }
    if before.online && !now.online {
        out.push("the computer isn't connected to a network".into());
    }
    if now.sound_cards < before.sound_cards {
        out.push(format!(
            "{} of {} sound devices are missing",
            before.sound_cards - now.sound_cards,
            before.sound_cards
        ));
    }
    if now.graphics < before.graphics {
        out.push(format!(
            "{} of {} graphics devices are missing",
            before.graphics - now.graphics,
            before.graphics
        ));
    }
    out
}

/// Sound cards in /proc/asound/cards (lines like " 0 [PCH            ]: …").
pub fn count_sound_cards(cards: &str) -> u32 {
    cards
        .lines()
        .filter(|l| {
            let t = l.trim_start();
            t.split_whitespace()
                .next()
                .is_some_and(|n| n.chars().all(|c| c.is_ascii_digit()))
                && t.contains('[')
        })
        .count() as u32
}

/// Whether /proc/net/route has a default route (destination 00000000).
pub fn has_default_route(routes: &str) -> bool {
    routes
        .lines()
        .skip(1)
        .any(|l| l.split_whitespace().nth(1) == Some("00000000"))
}

async fn systemctl(args: &[&str]) -> String {
    Command::new("systemctl")
        .args(args)
        .output()
        .await
        .map(|o| String::from_utf8_lossy(&o.stdout).into_owned())
        .unwrap_or_default()
}

/// The running system's health now.
pub async fn measure() -> Health {
    let failed = systemctl(&["list-units", "--state=failed", "--plain", "--no-legend", "--no-pager"]).await;
    let mut active = Vec::new();
    for unit in KEY_UNITS {
        if systemctl(&["is-active", unit]).await.trim() == "active" {
            active.push(unit.to_string());
        }
    }
    let graphics = std::fs::read_dir("/dev/dri")
        .map(|d| {
            d.filter_map(Result::ok)
                .filter(|e| e.file_name().to_string_lossy().starts_with("card"))
                .count() as u32
        })
        .unwrap_or(0);
    Health {
        failed_units: failed
            .lines()
            .filter_map(|l| l.split_whitespace().next())
            .map(str::to_string)
            .collect(),
        active,
        online: has_default_route(&std::fs::read_to_string("/proc/net/route").unwrap_or_default()),
        sound_cards: count_sound_cards(&std::fs::read_to_string("/proc/asound/cards").unwrap_or_default()),
        graphics,
    }
}

/// After the start: waits for it to finish (at most `wait`), then measures until
/// nothing is worse than `before` or `wait` has passed (a network can take a
/// while). Returns what is still worse.
pub async fn check_after_start(before: &Health, wait: Duration) -> Vec<String> {
    let deadline = tokio::time::Instant::now() + wait;
    // "running" or "degraded" once the start is over.
    let _ = tokio::time::timeout(wait, systemctl(&["is-system-running", "--wait"])).await;
    loop {
        let found = problems(before, &measure().await);
        if found.is_empty() || tokio::time::Instant::now() >= deadline {
            return found;
        }
        tokio::time::sleep(Duration::from_secs(5)).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn healthy() -> Health {
        Health {
            failed_units: vec!["old-broken.service".into()],
            active: vec!["display-manager.service".into(), "NetworkManager.service".into()],
            online: true,
            sound_cards: 2,
            graphics: 1,
        }
    }

    #[test]
    fn the_same_or_better_is_fine() {
        assert!(problems(&healthy(), &healthy()).is_empty());
        let mut better = healthy();
        better.failed_units.clear();
        better.sound_cards = 3;
        assert!(problems(&healthy(), &better).is_empty());
        // Was offline before: being offline now is not the upgrade's fault.
        let mut before = healthy();
        before.online = false;
        let mut now = healthy();
        now.online = false;
        assert!(problems(&before, &now).is_empty());
    }

    #[test]
    fn what_got_worse_is_named() {
        let now = Health {
            failed_units: vec!["old-broken.service".into(), "greetd.service".into()],
            active: vec!["NetworkManager.service".into()],
            online: false,
            sound_cards: 1,
            graphics: 0,
        };
        let found = problems(&healthy(), &now);
        assert_eq!(
            found,
            [
                "these services failed: greetd.service",
                "the login screen isn't running",
                "the computer isn't connected to a network",
                "1 of 2 sound devices are missing",
                "1 of 1 graphics devices are missing",
            ]
        );
    }

    #[test]
    fn proc_files() {
        let cards = " 0 [PCH            ]: HDA-Intel - HDA Intel PCH\n                      HDA Intel PCH at 0xf7f10000 irq 32\n 1 [NVidia         ]: HDA-Intel - HDA NVidia\n";
        assert_eq!(count_sound_cards(cards), 2);
        assert_eq!(count_sound_cards("--- no soundcards ---\n"), 0);
        let routes = "Iface\tDestination\tGateway\tFlags\nenp1s0\t00000000\t0102A8C0\t0003\nenp1s0\t0002A8C0\t00000000\t0001\n";
        assert!(has_default_route(routes));
        assert!(!has_default_route("Iface\tDestination\nenp1s0\t0002A8C0\n"));
    }
}
