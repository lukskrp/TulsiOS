//! The `org.tulsi.Manager1` D-Bus interface and the change transaction.
//!
//! A change is: authorize (polkit) → apply ops to state → write state.json →
//! run the rebuild command (output streamed as `Progress` signals) → on
//! success commit to git, on failure restore the previous state.json.
//! Only one change runs at a time.

use std::collections::VecDeque;
use std::process::Stdio;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

use tokio::io::{AsyncBufReadExt, BufReader};
use tokio::process::Command;
use tokio::sync::{mpsc, Mutex, OwnedMutexGuard};
use tulsi_client::{
    config_action, Candidate, MatchHint, PackageInfo, Plan, UndoPlan, ACTION_APPLY,
    ACTION_CONFIGURE, ACTION_EXTENSIONS, ACTION_TRIAL, ACTION_UPGRADE, OBJECT_PATH,
};
use tulsi_state::{describe_all, Op, State};
use zbus::message::Header;
use zbus::object_server::SignalEmitter;
use zbus::{interface, Connection};

use crate::config::Config;
use crate::git::FileChange;
use crate::index::Index;
use crate::matching::{NameMap, ProgramIndex};
use crate::trial::{self, Kind, Trial};
use crate::{git, health, localpkg, matching, nixfile, polkit, upgrade};

/// Upper bound for `Search` results.
const MAX_SEARCH_RESULTS: u32 = 500;

/// Lines of rebuild output kept for the error message of a failed job.
const LOG_TAIL: usize = 25;

#[derive(Debug, zbus::DBusError)]
#[zbus(prefix = "org.tulsi.Error")]
pub enum TulsiError {
    #[zbus(error)]
    ZBus(zbus::Error),
    NotAuthorized(String),
    Busy(String),
    Invalid(String),
    NotFound(String),
    Unavailable(String),
    Failed(String),
}

impl From<tulsi_state::Error> for TulsiError {
    fn from(e: tulsi_state::Error) -> Self {
        TulsiError::Invalid(e.to_string())
    }
}

type Result<T> = std::result::Result<T, TulsiError>;

pub struct Manager {
    cfg: Arc<Config>,
    index: Option<Arc<Index>>,
    programs: ProgramIndex,
    names: NameMap,
    lock: Arc<Mutex<()>>,
    next_job: AtomicU64,
}

impl Manager {
    pub fn new(cfg: Config, index: Option<Index>, programs: ProgramIndex) -> Self {
        Self {
            cfg: Arc::new(cfg),
            index: index.map(Arc::new),
            programs,
            names: NameMap::builtin(),
            lock: Arc::new(Mutex::new(())),
            next_job: AtomicU64::new(1),
        }
    }

    fn current_state(&self) -> Result<State> {
        State::load(&self.cfg.state_path()).map_err(|e| TulsiError::Failed(e.to_string()))
    }

    fn index(&self) -> Result<&Index> {
        self.index
            .as_deref()
            .ok_or_else(|| TulsiError::Unavailable("no package index is configured".into()))
    }

    /// Rejects unknown or unfree (when not allowed) top-level packages before
    /// any rebuild. Nested attributes (e.g. python3Packages.x) are not all in
    /// the index, so those are left to the rebuild to check.
    fn check_packages(&self, ops: &[Op]) -> Result<()> {
        // Local expressions are checked even without a package index.
        let lint: Vec<String> = ops
            .iter()
            .filter_map(|o| match o {
                Op::AddLocalPackage {
                    name, expression, ..
                } => Some(
                    localpkg::check_expression(expression)
                        .into_iter()
                        .map(move |p| format!("local package \"{name}\": {p}")),
                ),
                _ => None,
            })
            .flatten()
            .collect();
        if !lint.is_empty() {
            return Err(TulsiError::Invalid(lint.join("\n")));
        }
        let Some(index) = self.index.as_deref() else {
            return Ok(());
        };
        let mut problems = Vec::new();
        let current = self.current_state().ok();
        let accepted = current
            .as_ref()
            .map(|s| s.accepted_licenses.clone())
            .unwrap_or_default();
        let local_now = current.map(|s| s.local_packages).unwrap_or_default();
        let local_names: Vec<&str> = ops
            .iter()
            .filter_map(|o| match o {
                Op::AddLocalPackage { name, .. } => Some(name.as_str()),
                _ => None,
            })
            .collect();
        for op in ops {
            if let Op::AddLocalPackage {
                name, expression, ..
            } = op
            {
                if index.get(name).is_some() {
                    problems.push(format!(
                        "\"{name}\" is already in the Software Center; install it from there, \
                         or give the local package another name"
                    ));
                }
                let _ = expression; // checked at the top
                continue;
            }
            if let Op::AcceptLicense { name } = op {
                let local = local_names.contains(&name.as_str()) || local_now.contains(name);
                if !local && !self.cfg.unfree_agents.contains_key(name.as_str()) {
                    problems.push(format!(
                        "the licence of \"{name}\" cannot be accepted here: it is not one of                          the unfree packages TulsiOS allows (tulsi.daemon.unfreeAgents)"
                    ));
                }
                continue;
            }
            let Op::AddPackage { name } = op else {
                continue;
            };
            if name.contains('.')
                || local_now.contains(name)
                || local_names.contains(&name.as_str())
            {
                continue;
            }
            let licence_ok = |name: &str| {
                accepted.iter().any(|a| a == name)
                    || ops
                        .iter()
                        .any(|o| matches!(o, Op::AcceptLicense { name: n } if n == name))
            };
            match index.get(name) {
                None => {
                    let hints = index.suggest(name, 3);
                    let hint = if hints.is_empty() {
                        String::new()
                    } else {
                        format!(" (did you mean: {}?)", hints.join(", "))
                    };
                    problems.push(format!("unknown package \"{name}\"{hint}"));
                }
                Some(info) if info.unfree && !self.cfg.allow_unfree => {
                    match self.cfg.unfree_agents.get(name.as_str()) {
                        Some(_) if licence_ok(name) => {}
                        Some(l) => problems.push(format!(
                            "\"{name}\" is unfree: a person must accept its licence first                              ({}{}). In the Software Center, installing it asks for this.",
                            l.name,
                            if l.url.is_empty() { String::new() } else { format!(", {}", l.url) }
                        )),
                        None => problems.push(format!(
                            "\"{name}\" is unfree; enable nixpkgs.config.allowUnfree to install it"
                        )),
                    }
                }
                Some(_) => {}
            }
        }
        if problems.is_empty() {
            Ok(())
        } else {
            Err(TulsiError::Invalid(problems.join("\n")))
        }
    }

    fn mark_installed(&self, mut infos: Vec<PackageInfo>) -> Vec<PackageInfo> {
        let state = self.current_state().ok();
        for info in &mut infos {
            if let Some(state) = &state {
                info.installed = state.packages.contains(&info.attr);
                info.license_accepted = state.accepted_licenses.contains(&info.attr);
            }
            if info.unfree && !self.cfg.allow_unfree {
                info.license = self.cfg.unfree_agents.get(info.attr.as_str()).cloned();
            }
        }
        infos
    }

    /// The file changes for local-package ops (expression and meta.json).
    fn local_package_changes(&self, ops: &[Op]) -> Vec<FileChange> {
        let dir = &self.cfg.flake_dir;
        let mut changes = Vec::new();
        for op in ops {
            match op {
                Op::AddLocalPackage {
                    name,
                    expression,
                    version,
                    description,
                    origin,
                    ..
                } => changes.extend(localpkg::add_changes(
                    dir,
                    name,
                    expression,
                    &localpkg::Meta {
                        version: version.clone(),
                        description: description.clone(),
                        origin: origin.clone(),
                    },
                )),
                Op::RemoveLocalPackage { name } => {
                    changes.extend(localpkg::remove_changes(dir, name))
                }
                _ => {}
            }
        }
        changes
    }

    /// Local packages as PackageInfo, optionally only those matching `query`.
    fn local_infos(&self, query: Option<&str>) -> Vec<PackageInfo> {
        let Ok(state) = self.current_state() else {
            return Vec::new();
        };
        let words: Vec<String> = query
            .map(|q| {
                q.to_lowercase()
                    .split_whitespace()
                    .map(str::to_string)
                    .collect()
            })
            .unwrap_or_default();
        state
            .local_packages
            .iter()
            .filter_map(|name| {
                let meta = localpkg::read_meta(&self.cfg.flake_dir, name);
                let hay = format!("{name} {}", meta.description).to_lowercase();
                if !words.iter().all(|w| hay.contains(w.as_str())) {
                    return None;
                }
                Some(PackageInfo {
                    attr: name.clone(),
                    pname: name.clone(),
                    version: meta.version,
                    description: meta.description,
                    unfree: false,
                    installed: state.packages.contains(name),
                    license: None,
                    license_accepted: state.accepted_licenses.contains(name),
                    local: true,
                    origin: meta.origin,
                    main_program: String::new(),
                })
            })
            .collect()
    }

    /// Licences are accepted by people. Starah agents (system users `starah-*`, see
    /// ADR 0011) may install an agent whose licence was accepted, never accept one.
    async fn refuse_agent_licence(
        &self,
        conn: &Connection,
        hdr: &Header<'_>,
        ops: &[Op],
    ) -> Result<()> {
        if !ops.iter().any(|o| matches!(o, Op::AcceptLicense { .. })) {
            return Ok(());
        }
        let sender = hdr
            .sender()
            .ok_or_else(|| TulsiError::NotAuthorized("message has no sender".into()))?;
        let dbus = zbus::fdo::DBusProxy::new(conn).await?;
        let uid = dbus
            .get_connection_unix_user(sender.clone().into())
            .await
            .map_err(|e| TulsiError::Failed(e.to_string()))?;
        if user_name(uid).is_some_and(|u| u.starts_with("starah-")) {
            return Err(TulsiError::NotAuthorized(
                "an AI agent cannot accept a software licence; a person has to, in the                  Software Center"
                    .into(),
            ));
        }
        Ok(())
    }

    async fn authorize(&self, conn: &Connection, hdr: &Header<'_>, action: &str) -> Result<()> {
        if !self.cfg.polkit {
            return Ok(());
        }
        let sender = hdr
            .sender()
            .ok_or_else(|| TulsiError::NotAuthorized("message has no sender".into()))?;
        if polkit::check(conn, sender.as_str(), action).await? {
            Ok(())
        } else {
            Err(TulsiError::NotAuthorized(format!(
                "not authorized for {action} (are you an administrator?)"
            )))
        }
    }

    fn try_lock(&self) -> Result<OwnedMutexGuard<()>> {
        if let Some(t) = trial::load(&self.cfg) {
            if !matches!(t.state, trial::State::Reverted | trial::State::Kept) {
                return Err(TulsiError::Busy(format!(
                    "a change waits for a restart to be tried ({}): restart, then keep it or \
                     undo it first (tulsi-drivers keep | tulsi-drivers undo)",
                    t.summary
                )));
            }
        }
        self.try_lock_trial()
    }

    /// The lock, whatever is on trial (the trial's own keep and undo).
    fn try_lock_trial(&self) -> Result<OwnedMutexGuard<()>> {
        self.lock
            .clone()
            .try_lock_owned()
            .map_err(|_| TulsiError::Busy("another change is in progress".into()))
    }

    /// A state.json change as a file change.
    fn state_change(old: &State, new: &State) -> FileChange {
        FileChange {
            rel: Config::STATE_REL.to_string(),
            old: Some(old.to_json_pretty().into_bytes()),
            new: Some(new.to_json_pretty().into_bytes()),
        }
    }

    /// The user name of the account that sent this message ("" if unknown).
    async fn caller_name(&self, conn: &Connection, hdr: &Header<'_>) -> String {
        let Some(sender) = hdr.sender() else {
            return String::new();
        };
        let Ok(dbus) = zbus::fdo::DBusProxy::new(conn).await else {
            return String::new();
        };
        match dbus.get_connection_unix_user(sender.clone().into()).await {
            Ok(uid) => user_name(uid).unwrap_or_else(|| uid.to_string()),
            Err(_) => String::new(),
        }
    }

    async fn undo_commit(&self, hdr: &Header<'_>, conn: &Connection, commit: &str) -> Result<u64> {
        let dir = &self.cfg.flake_dir;
        let entry = git::entry(dir, commit).await.map_err(TulsiError::Invalid)?;
        let action = undo_action(entry.action());
        self.authorize(conn, hdr, action).await?;
        let guard = self.try_lock()?;
        // Computed under the lock, against whatever happened since.
        let (changes, summary) = git::revert_changes(dir, &entry.commit)
            .await
            .map_err(TulsiError::Invalid)?;
        // Never restore a state file tulsid could not read back.
        for change in &changes {
            if change.rel == Config::STATE_REL {
                let text = String::from_utf8_lossy(change.new.as_deref().unwrap_or_default());
                State::from_json(&text)?;
            }
        }
        let summary = summary
            .strip_prefix("tulsi: ")
            .unwrap_or(&summary)
            .to_string();
        let by = self.caller_name(conn, hdr).await;
        self.start_job(
            guard,
            conn,
            changes,
            format!("tulsi: undo {summary}"),
            action,
            by,
            JobKind::Normal,
        )
    }

    /// Starts the transaction in the background and returns its job id. `action` is
    /// the polkit action the change was authorized with and `by` who asked; the
    /// commit records both.
    #[allow(clippy::too_many_arguments)]
    fn start_job(
        &self,
        guard: OwnedMutexGuard<()>,
        conn: &Connection,
        changes: Vec<FileChange>,
        message: String,
        action: &str,
        by: String,
        kind: JobKind,
    ) -> Result<u64> {
        let job = self.next_job.fetch_add(1, Ordering::Relaxed);
        let emitter = SignalEmitter::new(conn, OBJECT_PATH)?.into_owned();
        let cfg = self.cfg.clone();
        let commit_message = git::commit_message(&message, action, &by);
        let command = match kind {
            JobKind::Normal => cfg.rebuild_command.clone(),
            _ => trial::boot_command(&cfg),
        };
        let old_generation = trial::generation(&cfg.system_profile);
        let action = action.to_string();
        tokio::spawn(async move {
            let _guard = guard;
            eprintln!("tulsid: job {job}: {message}");
            let result =
                run_transaction(&cfg, &emitter, job, &changes, &commit_message, &command).await;
            let (success, text) = match result {
                Ok(commit) => {
                    // An agent's change: Starah records which commit it was and who
                    // approved it (Agent Activity, ADR 0055).
                    if by.starts_with("starah-") {
                        let (by, action, commit, message) =
                            (by.clone(), action.clone(), commit.clone(), message.clone());
                        tokio::spawn(async move {
                            if let Err(e) =
                                tulsi_client::agents::starah_record(&by, &action, &commit, &message)
                                    .await
                            {
                                eprintln!("tulsid: {e}");
                            }
                        });
                    }
                    let done = format!("{message} (commit {commit})");
                    match kind {
                        JobKind::Normal => (true, done),
                        JobKind::StartTrial => (
                            true,
                            start_trial(&cfg, &commit, &message, old_generation, done, Kind::Driver, None)
                                .await,
                        ),
                        JobKind::EndTrial { notice } => {
                            if let Err(e) = trial::disarm(&cfg).await {
                                eprintln!("tulsid: warning: {e}");
                            }
                            match notice {
                                Some(notice) => {
                                    if let Some(mut t) = trial::load(&cfg) {
                                        t.state = trial::State::Reverted;
                                        t.notice = Some(notice);
                                        let _ = trial::save(&cfg, &t);
                                    }
                                }
                                None => trial::remove(&cfg),
                            }
                            (
                                true,
                                format!("{done}. The system before comes back when you restart."),
                            )
                        }
                    }
                }
                Err(e) => (false, e),
            };
            eprintln!(
                "tulsid: job {job} {}: {text}",
                if success { "succeeded" } else { "failed" }
            );
            let _ = Manager::finished(&emitter, job, success, &text).await;
        });
        Ok(job)
    }

    async fn config_job(
        &self,
        hdr: &Header<'_>,
        conn: &Connection,
        contents: &str,
        summary: &str,
        kind: JobKind,
    ) -> Result<u64> {
        let hdr = hdr.clone();
        nixfile::check_syntax(contents)
            .await
            .map_err(TulsiError::Invalid)?;
        let summary = one_line(summary);
        if summary.is_empty() {
            return Err(TulsiError::Invalid(
                "a short summary of the edit is required".into(),
            ));
        }
        let before = git::read(&self.cfg.flake_dir, Config::CONFIG_REL);
        let (action, _) = config_action(
            &String::from_utf8_lossy(before.as_deref().unwrap_or_default()),
            contents,
        );
        self.authorize(conn, &hdr, action).await?;
        let guard = self.try_lock()?;
        let old = git::read(&self.cfg.flake_dir, Config::CONFIG_REL);
        if old != before {
            // Authorized for the edit against `before`, not against this file.
            return Err(TulsiError::Busy(
                "configuration.nix changed meanwhile; try again".into(),
            ));
        }
        if old.as_deref() == Some(contents.as_bytes()) {
            return Ok(0);
        }
        let change = FileChange {
            rel: Config::CONFIG_REL.to_string(),
            old,
            new: Some(contents.as_bytes().to_vec()),
        };
        let by = self.caller_name(conn, &hdr).await;
        self.start_job(
            guard,
            conn,
            vec![change],
            format!("tulsi: edit configuration.nix: {summary}"),
            action,
            by,
            kind,
        )
    }

    /// Undoes the change on trial with a rebuild for the next start. `notice`:
    /// why, when it happens without the person asking.
    async fn revert_trial(
        &self,
        conn: &Connection,
        t: &Trial,
        notice: Option<String>,
        by: String,
    ) -> Result<u64> {
        let guard = if notice.is_some() {
            // At start-up or on GRUB's time limit: wait for anything running.
            self.lock.clone().lock_owned().await
        } else {
            self.try_lock_trial()?
        };
        let (changes, summary) = git::revert_changes(&self.cfg.flake_dir, &t.commit)
            .await
            .map_err(TulsiError::Invalid)?;
        let summary = summary
            .strip_prefix("tulsi: ")
            .unwrap_or(&summary)
            .to_string();
        self.start_job(
            guard,
            conn,
            changes,
            format!("tulsi: undo {summary}"),
            ACTION_CONFIGURE,
            by,
            JobKind::EndTrial { notice },
        )
    }

    /// The upgrade job (`Upgrade`, `UpgradeNow`); `on_trial`: built for the next
    /// start and kept by the health check (ADR 0056).
    async fn upgrade_job(&self, hdr: &Header<'_>, conn: &Connection, on_trial: bool) -> Result<u64> {
        self.authorize(conn, hdr, ACTION_UPGRADE).await?;
        let guard = self.try_lock()?;
        let by = self.caller_name(conn, hdr).await;
        let job = self.next_job.fetch_add(1, Ordering::Relaxed);
        let emitter = SignalEmitter::new(conn, OBJECT_PATH)?.into_owned();
        let cfg = self.cfg.clone();
        tokio::spawn(async move {
            let _guard = guard;
            eprintln!("tulsid: job {job}: upgrade{}", if on_trial { " (on trial)" } else { "" });
            let result = run_upgrade(&cfg, &emitter, job, &by, on_trial).await;
            let (success, text) = match result {
                Ok(text) => (true, text),
                Err(e) => (false, e),
            };
            eprintln!(
                "tulsid: job {job} {}: {text}",
                if success { "succeeded" } else { "failed" }
            );
            let _ = Manager::finished(&emitter, job, success, &text).await;
        });
        Ok(job)
    }

    /// Once the start is over: keeps the upgrade on trial when the system is as
    /// healthy as before it, else undoes it (the system before comes back at the
    /// next restart). Either way a notice says what happened.
    fn check_health_later(&self, conn: &Connection, t: Trial) {
        let conn = conn.clone();
        let wait = std::time::Duration::from_secs(self.cfg.health_wait_secs);
        let before = t.before.clone().unwrap_or_default();
        tokio::spawn(async move {
            let found = health::check_after_start(&before, wait).await;
            let Ok(iface) = conn
                .object_server()
                .interface::<_, Manager>(OBJECT_PATH)
                .await
            else {
                return;
            };
            let manager = iface.get().await;
            let Some(mut t) = trial::load(&manager.cfg) else {
                return;
            };
            if t.state != trial::State::Testing || t.boot_id != trial::boot_id() {
                return; // kept or undone meanwhile
            }
            let what = t.summary.trim_start_matches("tulsi: ").to_string();
            if found.is_empty() {
                let _guard = manager.lock.clone().lock_owned().await;
                if let Err(e) = trial::disarm(&manager.cfg).await {
                    eprintln!("tulsid: warning: {e}");
                }
                t.state = trial::State::Kept;
                t.notice = Some(format!(
                    "Checked after restarting and kept ({what}): everything that worked \
                     before still works."
                ));
                if let Err(e) = trial::save(&manager.cfg, &t) {
                    eprintln!("tulsid: warning: {e}");
                }
                eprintln!("tulsid: health check passed; kept: {what}");
            } else {
                eprintln!("tulsid: health check failed: {}", found.join("; "));
                let notice = format!(
                    "The upgrade was undone, because after restarting {}. The system \
                     before comes back when you restart.",
                    found.join("; ")
                );
                if let Err(e) = manager
                    .revert_trial(&conn, &t, Some(notice), "tulsid".into())
                    .await
                {
                    eprintln!("tulsid: could not undo the upgrade: {e:?}");
                }
            }
        });
    }

    /// At start-up: a change on trial is now on test (started with it), or
    /// undone (started with something else). With GRUB, also its time limit.
    pub async fn check_trial(&self, conn: &Connection) {
        let Some(mut t) = trial::load(&self.cfg) else {
            return;
        };
        let this_boot = trial::boot_id();
        let booted = trial::booted_system(&self.cfg);
        match trial::check(&t, booted.as_deref(), &this_boot) {
            trial::Check::Nothing => {}
            trial::Check::Testing => {
                t.state = trial::State::Testing;
                t.boot_id = this_boot;
                t.tested_at = Some(trial::now());
                if let Err(e) = trial::save(&self.cfg, &t) {
                    eprintln!("tulsid: warning: {e}");
                }
                eprintln!("tulsid: started with the change on trial: {}", t.summary);
            }
            trial::Check::Revert => {
                eprintln!(
                    "tulsid: started without the change on trial; undoing {}",
                    t.summary
                );
                let notice = "You started with the system before the change, so it was undone.";
                if let Err(e) = self
                    .revert_trial(conn, &t, Some(notice.into()), "tulsid".into())
                    .await
                {
                    eprintln!("tulsid: could not undo the change on trial: {e:?}");
                }
                return;
            }
        }
        // An upgrade: kept or undone by the health check, not the person (ADR 0056).
        // (GRUB's time limit below stays as a fallback: it only undoes a trial
        // still being tested.)
        if t.state == trial::State::Testing && t.kind == Kind::Upgrade {
            self.check_health_later(conn, t.clone());
        }
        if t.state == trial::State::Testing && self.cfg.boot_loader != "systemd-boot" {
            let left = (t.tested_at.unwrap_or_else(trial::now) + self.cfg.trial_timeout_secs)
                .saturating_sub(trial::now());
            let conn = conn.clone();
            tokio::spawn(async move {
                tokio::time::sleep(std::time::Duration::from_secs(left)).await;
                let Ok(iface) = conn
                    .object_server()
                    .interface::<_, Manager>(OBJECT_PATH)
                    .await
                else {
                    return;
                };
                let manager = iface.get().await;
                let Some(t) = trial::load(&manager.cfg) else {
                    return;
                };
                if t.state == trial::State::Testing && t.boot_id == trial::boot_id() {
                    let notice = format!(
                        "Nobody kept it within {} of starting, so it was undone.",
                        trial::duration(manager.cfg.trial_timeout_secs)
                    );
                    if let Err(e) = manager
                        .revert_trial(&conn, &t, Some(notice), "tulsid".into())
                        .await
                    {
                        eprintln!("tulsid: could not undo the change on trial: {e:?}");
                    }
                }
            });
        }
    }
}

#[interface(name = "org.tulsi.Manager1")]
impl Manager {
    /// The current state.json contents.
    async fn get_state(&self) -> Result<String> {
        Ok(self.current_state()?.to_json_pretty())
    }

    /// What `ops` would change, without applying anything.
    async fn plan(&self, ops: &str) -> Result<String> {
        let old = self.current_state()?;
        let ops = old.resolve_ops(parse_ops(ops)?);
        self.check_packages(&ops)?;
        let new = old.with_ops(&ops)?;
        let plan = Plan {
            changes: old.diff(&new),
            state: new,
        };
        Ok(serde_json::to_string(&plan).expect("plan serializes"))
    }

    /// Applies `ops`. Returns a job id (0 if there was nothing to change);
    /// watch `Progress` and `Finished` for that id.
    async fn apply(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
        ops: &str,
    ) -> Result<u64> {
        let ops = self.current_state()?.resolve_ops(parse_ops(ops)?);
        self.check_packages(&ops)?;
        self.refuse_agent_licence(conn, &hdr, &ops).await?;
        self.authorize(conn, &hdr, required_action(&ops)).await?;
        let guard = self.try_lock()?;
        let old = self.current_state()?;
        let new = old.with_ops(&ops)?;
        let mut changes = self.local_package_changes(&ops);
        if old.diff(&new).is_empty() && changes.is_empty() {
            return Ok(0);
        }
        changes.insert(0, Self::state_change(&old, &new));
        let by = self.caller_name(conn, &hdr).await;
        self.start_job(
            guard,
            conn,
            changes,
            format!("tulsi: {}", describe_all(&ops)),
            required_action(&ops),
            by,
            JobKind::Normal,
        )
    }

    /// Reverts the most recent change (itself recorded as a new change).
    async fn undo(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
    ) -> Result<u64> {
        let latest = git::history(&self.cfg.flake_dir, 1)
            .await
            .map_err(TulsiError::Failed)?;
        let latest = latest
            .first()
            .ok_or_else(|| TulsiError::Invalid("no history to undo".into()))?;
        self.undo_commit(&hdr, conn, &latest.commit).await
    }

    /// Takes back one earlier change, keeping everything since (itself recorded as
    /// a new change). Needs the polkit action that change needed. Refused, with
    /// nothing changed, if a later change edited the same lines of a file.
    async fn undo_change(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
        commit: &str,
    ) -> Result<u64> {
        self.undo_commit(&hdr, conn, commit).await
    }

    /// What `UndoChange(commit)` would change, as JSON `UndoPlan`; nothing applied.
    async fn plan_undo(&self, commit: &str) -> Result<String> {
        let dir = &self.cfg.flake_dir;
        let entry = git::entry(dir, commit).await.map_err(TulsiError::Invalid)?;
        let (changes, _) = git::revert_changes(dir, commit)
            .await
            .map_err(TulsiError::Invalid)?;
        let plan = UndoPlan {
            commit: entry.commit.clone(),
            summary: entry.summary.clone(),
            changes: describe_file_changes(&changes),
            action: undo_action(entry.action()).to_string(),
        };
        Ok(serde_json::to_string(&plan).expect("plan serializes"))
    }

    /// The current configuration.nix ("" if it does not exist).
    async fn get_config(&self) -> Result<String> {
        let bytes = git::read(&self.cfg.flake_dir, Config::CONFIG_REL).unwrap_or_default();
        String::from_utf8(bytes)
            .map_err(|_| TulsiError::Failed("configuration.nix is not UTF-8".into()))
    }

    /// Checks proposed configuration.nix contents and returns
    /// `{"changed": bool, "diff": "<unified diff>"}`. Nothing is written.
    async fn plan_config(&self, contents: &str) -> Result<String> {
        nixfile::check_syntax(contents)
            .await
            .map_err(TulsiError::Invalid)?;
        let old = git::read(&self.cfg.flake_dir, Config::CONFIG_REL);
        let diff = nixfile::diff(Config::CONFIG_REL, old.as_deref(), contents.as_bytes())
            .await
            .map_err(TulsiError::Failed)?;
        Ok(serde_json::json!({ "changed": !diff.is_empty(), "diff": diff }).to_string())
    }

    /// Replaces configuration.nix and rebuilds; restores it if the rebuild
    /// fails. Returns a job id (0 if nothing changed).
    async fn apply_config(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
        contents: &str,
        summary: &str,
    ) -> Result<u64> {
        self.config_job(&hdr, conn, contents, summary, JobKind::Normal)
            .await
    }

    /// Like `ApplyConfig`, but the change takes effect at the next start and is
    /// on trial until kept (`KeepTrial`); see trial.rs. For drivers (ADR 0029).
    async fn apply_config_trial(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
        contents: &str,
        summary: &str,
    ) -> Result<u64> {
        self.config_job(&hdr, conn, contents, summary, JobKind::StartTrial)
            .await
    }

    /// The change on trial, as JSON `Trial`, or `{"state": "none"}`.
    async fn trial_status(&self) -> Result<String> {
        Ok(trial::status_json(&self.cfg))
    }

    /// Keeps the change on trial: the person started with it and it works. Only
    /// a person can say so, not an agent account.
    async fn keep_trial(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
    ) -> Result<String> {
        self.authorize(conn, &hdr, ACTION_TRIAL).await?;
        let by = self.caller_name(conn, &hdr).await;
        if by.starts_with("starah-") {
            return Err(TulsiError::NotAuthorized(
                "only the person at the computer can say the new driver works".into(),
            ));
        }
        let _guard = self.try_lock_trial()?;
        let t = trial::load(&self.cfg)
            .ok_or_else(|| TulsiError::Invalid("no change is on trial".into()))?;
        match t.state {
            trial::State::Pending => Err(TulsiError::Invalid(
                "restart first: the change takes effect at the next start".into(),
            )),
            trial::State::Reverted => {
                Err(TulsiError::Invalid("that change was already undone".into()))
            }
            trial::State::Kept => Err(TulsiError::Invalid("that change was already kept".into())),
            trial::State::Testing => {
                trial::disarm(&self.cfg).await.map_err(TulsiError::Failed)?;
                trial::remove(&self.cfg);
                eprintln!("tulsid: kept on trial: {} (by {by})", t.summary);
                Ok(format!("Kept: {}", t.summary.trim_start_matches("tulsi: ")))
            }
        }
    }

    /// Undoes the change on trial (before or after restarting); the system
    /// before comes back at the next start. Returns a job id.
    async fn undo_trial(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
    ) -> Result<u64> {
        self.authorize(conn, &hdr, ACTION_TRIAL).await?;
        let t = trial::load(&self.cfg)
            .filter(|t| !matches!(t.state, trial::State::Reverted | trial::State::Kept))
            .ok_or_else(|| TulsiError::Invalid("no change is on trial".into()))?;
        let by = self.caller_name(conn, &hdr).await;
        self.revert_trial(conn, &t, None, by).await
    }

    /// Clears the notice of a change undone by itself.
    async fn dismiss_trial(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
    ) -> Result<()> {
        self.authorize(conn, &hdr, ACTION_TRIAL).await?;
        if trial::load(&self.cfg)
            .is_some_and(|t| matches!(t.state, trial::State::Reverted | trial::State::Kept))
        {
            trial::remove(&self.cfg);
        }
        Ok(())
    }

    /// Whether the release branch this machine follows has a newer TulsiOS, as JSON
    /// `UpgradeInfo`. Needs the network; never fails, problems are in `error`.
    async fn check_upgrade(&self) -> Result<String> {
        let info = upgrade::check(&self.cfg.flake_dir).await;
        Ok(serde_json::to_string(&info).expect("info serializes"))
    }

    /// Moves to the newest release on the branch this machine follows: flake.lock's
    /// `tulsi` pin, then the usual rebuild and commit (restored if the rebuild
    /// fails; undone like any change). Returns a job id at once: fetching the new
    /// release happens in the job, reported through `Progress`.
    async fn upgrade(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
    ) -> Result<u64> {
        // Safe upgrades (ADR 0056): at the next start, kept if healthy.
        let on_trial = self.cfg.safe_upgrades && !self.cfg.boot_loader.is_empty();
        self.upgrade_job(&hdr, conn, on_trial).await
    }

    /// Like `Upgrade`, but switching at once rather than at the next start,
    /// without the health check (`tulsi upgrade --now`); undone like any change.
    async fn upgrade_now(
        &self,
        #[zbus(header)] hdr: Header<'_>,
        #[zbus(connection)] conn: &Connection,
    ) -> Result<u64> {
        self.upgrade_job(&hdr, conn, false).await
    }

    /// The latest `limit` changes as JSON, newest first. `action` is always filled
    /// in (inferred for changes recorded before it was).
    async fn history(&self, limit: u32) -> Result<String> {
        let mut entries = git::history(&self.cfg.flake_dir, limit)
            .await
            .map_err(TulsiError::Failed)?;
        for e in &mut entries {
            e.recorded_action = undo_action(e.action()).to_string();
        }
        Ok(serde_json::to_string(&entries).expect("history serializes"))
    }

    /// Packages matching `query`, best first, as JSON.
    async fn search(&self, query: &str, limit: u32) -> Result<String> {
        let limit = limit.clamp(1, MAX_SEARCH_RESULTS) as usize;
        let mut results = self.local_infos(Some(query));
        results.extend(self.mark_installed(self.index()?.search(query, limit)));
        results.truncate(limit);
        Ok(serde_json::to_string(&results).expect("results serialize"))
    }

    /// A page of every package A–Z for the Software Center's All Software list
    /// (ADR 0051), as JSON `{total, offset, packages}`. A non-empty `start`
    /// jumps to the first package at or after it; `top_level` leaves out
    /// nested attributes such as `python3Packages.x`.
    async fn browse(
        &self,
        offset: u32,
        limit: u32,
        start: &str,
        top_level: bool,
    ) -> Result<String> {
        let limit = limit.clamp(1, MAX_SEARCH_RESULTS) as usize;
        let mut page = self
            .index()?
            .browse(offset as usize, limit, start, top_level);
        page.packages = self.mark_installed(page.packages);
        Ok(serde_json::to_string(&page).expect("page serializes"))
    }

    /// What someone tried to install (a `MatchHint` as JSON) as TulsiOS packages or
    /// services, best first, each with a reason (ADR 0018). Local packages named
    /// like the request come first.
    #[zbus(name = "Match")]
    async fn match_(&self, hint: &str, limit: u32) -> Result<String> {
        let hint: MatchHint = serde_json::from_str(hint)
            .map_err(|e| TulsiError::Invalid(format!("invalid match hint: {e}")))?;
        let limit = limit.clamp(1, MAX_SEARCH_RESULTS) as usize;
        let state = self.current_state().ok();
        let mut results: Vec<Candidate> = Vec::new();
        for name in &hint.names {
            for info in self.local_infos(None) {
                if info.attr.eq_ignore_ascii_case(name.trim()) {
                    results.push(Candidate::Package {
                        reason: format!("made on this computer as `{}`", info.attr),
                        info,
                    });
                }
            }
        }
        for candidate in matching::find(self.index()?, &self.programs, &self.names, &hint, limit) {
            results.push(match candidate {
                Candidate::Package { info, reason } => Candidate::Package {
                    info: self.mark_installed(vec![info]).remove(0),
                    reason,
                },
                Candidate::Service { name, reason, .. } => Candidate::Service {
                    enabled: state
                        .as_ref()
                        .and_then(|s| s.services.get(&name))
                        .is_some_and(|s| s.enable),
                    name,
                    reason,
                },
            });
        }
        results.truncate(limit);
        Ok(serde_json::to_string(&results).expect("candidates serialize"))
    }

    /// Details of one package attribute, as JSON.
    async fn package_info(&self, attr: &str) -> Result<String> {
        if let Some(info) = self.local_infos(None).into_iter().find(|i| i.attr == attr) {
            return Ok(serde_json::to_string(&info).expect("info serializes"));
        }
        let info = self
            .index()?
            .get(attr)
            .ok_or_else(|| TulsiError::NotFound(format!("no package \"{attr}\"")))?;
        let info = self.mark_installed(vec![info]).remove(0);
        Ok(serde_json::to_string(&info).expect("info serializes"))
    }

    #[zbus(property)]
    async fn busy(&self) -> bool {
        self.lock.try_lock().is_err()
    }

    #[zbus(signal)]
    async fn progress(emitter: &SignalEmitter<'_>, job: u64, line: &str) -> zbus::Result<()>;

    #[zbus(signal)]
    async fn finished(
        emitter: &SignalEmitter<'_>,
        job: u64,
        success: bool,
        message: &str,
    ) -> zbus::Result<()>;
}

/// What happens after a job's rebuild and commit.
enum JobKind {
    /// Nothing more: the change is live (`nixos-rebuild switch`).
    Normal,
    /// Built for the next start and put on trial (ADR 0029).
    StartTrial,
    /// The trial's change was undone (built for the next start): back to the
    /// boot loader's own default. `notice`: why, if the person didn't ask.
    EndTrial { notice: Option<String> },
}

/// Records the trial after its change was built for the next start and
/// committed, and makes the next start (only) use it.
async fn start_trial(
    cfg: &Config,
    commit: &str,
    message: &str,
    old_generation: Option<u64>,
    done: String,
    kind: Kind,
    before: Option<health::Health>,
) -> String {
    let new_generation = trial::generation(&cfg.system_profile);
    let (Some(old), Some(new)) = (old_generation, new_generation) else {
        return format!("{done}. It takes effect when you restart.");
    };
    if old == new {
        return format!("{done}. The system didn't change.");
    }
    let t = Trial {
        state: trial::State::Pending,
        kind,
        before,
        commit: commit.to_string(),
        summary: message.to_string(),
        old_generation: Some(old),
        new_generation: Some(new),
        new_system: trial::generation_system(&cfg.system_profile, new),
        boot_loader: cfg.boot_loader.clone(),
        boot_id: trial::boot_id(),
        at: trial::now(),
        tested_at: None,
        notice: None,
    };
    if let Err(e) = trial::save(cfg, &t) {
        return format!("{done}. Warning: it could not be put on trial ({e}); it takes effect when you restart.");
    }
    let armed = trial::arm(cfg, old, new).await;
    if kind == Kind::Upgrade {
        let warning = match armed {
            Err(e) => format!(" (Warning: the boot menu couldn't be set: {e}.)"),
            Ok(()) => String::new(),
        };
        return format!(
            "{done}. Restart the computer to finish: TulsiOS then checks that everything \
             that worked before still works, and keeps the upgrade, or goes back to the \
             system before on its own.{warning}"
        );
    }
    let back = match (cfg.boot_loader.as_str(), armed) {
        ("systemd-boot", Ok(())) => {
            "If the screen stays black, restart again: the system before comes back.".to_string()
        }
        ("systemd-boot", Err(e)) => format!(
            "Warning: the boot menu couldn't be set ({e}); if the new start fails, pick the \
             entry before it in the boot menu."
        ),
        _ => format!(
            "If nobody keeps it within {} of starting, it is undone; if the screen \
             stays black, wait, then restart.",
            trial::duration(cfg.trial_timeout_secs)
        ),
    };
    format!("{done}. It takes effect when you restart; then keep it (tulsi-drivers keep). {back}")
}

/// Changes that only touch browser extensions use their own polkit action, which
/// the tulsi.browserExtensions module may allow without a password; adding a local
/// package uses org.tulsi.configure (see `tulsi_client::ops_action`).
fn required_action(ops: &[Op]) -> &'static str {
    tulsi_client::ops_action(ops)
}

/// The action undoing a change needs: the one it was made with. Anything not
/// recognised counts as the strictest.
/// One line per difference, for a plan: state.json by meaning ("- package vlc"),
/// other files by name.
fn describe_file_changes(changes: &[FileChange]) -> Vec<String> {
    let mut out = Vec::new();
    for c in changes {
        if c.rel == Config::STATE_REL {
            let parse = |b: &Option<Vec<u8>>| {
                State::from_json(&String::from_utf8_lossy(b.as_deref().unwrap_or_default())).ok()
            };
            if let (Some(old), Some(new)) = (parse(&c.old), parse(&c.new)) {
                out.extend(old.diff(&new));
                continue;
            }
        }
        out.push(match (&c.old, &c.new) {
            (None, Some(_)) => format!("+ file {}", c.rel),
            (Some(_), None) => format!("- file {}", c.rel),
            _ => format!("~ file {}", c.rel),
        });
    }
    out
}

fn undo_action(recorded: &str) -> &'static str {
    match recorded {
        ACTION_EXTENSIONS => ACTION_EXTENSIONS,
        ACTION_APPLY => ACTION_APPLY,
        ACTION_UPGRADE => ACTION_UPGRADE,
        _ => ACTION_CONFIGURE,
    }
}

/// The upgrade job: is there a newer release, the flake.lock that pins it, then the
/// ordinary transaction. Returns the message for `Finished`.
async fn run_upgrade(
    cfg: &Config,
    emitter: &SignalEmitter<'static>,
    job: u64,
    by: &str,
    on_trial: bool,
) -> std::result::Result<String, String> {
    let dir = &cfg.flake_dir;
    let say = |line: String| async move {
        let _ = Manager::progress(emitter, job, &line).await;
    };
    say("Looking for a newer TulsiOS release…".into()).await;
    let info = upgrade::check(dir).await;
    if !info.error.is_empty() {
        return Err(info.error);
    }
    if !info.available {
        return Ok(format!(
            "TulsiOS {} is the newest release.",
            info.current_version
        ));
    }
    say(format!(
        "TulsiOS {} is available (you have {}); fetching it…",
        info.available_version, info.current_version
    ))
    .await;
    let old = git::read(dir, Config::LOCK_REL);
    let new = upgrade::updated_lock(dir).await?;
    if old.as_deref() == Some(new.as_slice()) {
        return Ok(format!(
            "TulsiOS {} is the newest release.",
            info.current_version
        ));
    }
    let summary = format!(
        "tulsi: upgrade TulsiOS {} \u{2192} {}",
        info.current_version, info.available_version
    );
    let change = FileChange {
        rel: Config::LOCK_REL.to_string(),
        old,
        new: Some(new),
    };
    let message = git::commit_message(&summary, ACTION_UPGRADE, by);
    if on_trial {
        // How the system is now, to compare with after the restart.
        let before = health::measure().await;
        let old_generation = trial::generation(&cfg.system_profile);
        let command = trial::boot_command(cfg);
        let commit = run_transaction(cfg, emitter, job, &[change], &message, &command).await?;
        let done = format!("{summary} (commit {commit})");
        return Ok(start_trial(
            cfg,
            &commit,
            &summary,
            old_generation,
            done,
            Kind::Upgrade,
            Some(before),
        )
        .await);
    }
    let commit =
        run_transaction(cfg, emitter, job, &[change], &message, &cfg.rebuild_command).await?;
    Ok(format!(
        "{summary} (commit {commit}). Restart the computer to finish."
    ))
}

fn parse_ops(ops: &str) -> Result<Vec<Op>> {
    let ops: Vec<Op> =
        serde_json::from_str(ops).map_err(|e| TulsiError::Invalid(format!("invalid ops: {e}")))?;
    if ops.is_empty() {
        return Err(TulsiError::Invalid("no operations given".into()));
    }
    Ok(ops)
}

/// uid → user name, from /etc/passwd.
fn user_name(uid: u32) -> Option<String> {
    let passwd = std::fs::read_to_string("/etc/passwd").ok()?;
    passwd.lines().find_map(|line| {
        let mut f = line.split(':');
        let name = f.next()?;
        f.next()?;
        (f.next()?.parse::<u32>().ok()? == uid).then(|| name.to_string())
    })
}

/// Collapses a free-text summary into one short line for a commit message.
fn one_line(text: &str) -> String {
    let line: String = text.split_whitespace().collect::<Vec<_>>().join(" ");
    line.chars().take(120).collect()
}

/// The order to write `targets` (path, contents to write; `None` deletes) in, so
/// that state.json never names a local package whose files are missing: files
/// that are written come first, then state.json, then deletions.
fn write_order<'a>(targets: &[(&'a str, Option<&'a [u8]>)]) -> Vec<(&'a str, Option<&'a [u8]>)> {
    let rank = |&(rel, contents): &(&str, Option<&[u8]>)| match (rel == Config::STATE_REL, contents)
    {
        (false, Some(_)) => 0,
        (true, _) => 1,
        (false, None) => 2,
    };
    let mut ordered = targets.to_vec();
    ordered.sort_by_key(rank); // stable: keeps the order within each group
    ordered
}

/// Writes the new file versions, rebuilds, commits. On failure restores the
/// old versions. Returns the commit hash, or an error including the log tail.
async fn run_transaction(
    cfg: &Config,
    emitter: &SignalEmitter<'static>,
    job: u64,
    changes: &[FileChange],
    message: &str,
    command: &[String],
) -> std::result::Result<String, String> {
    let dir = &cfg.flake_dir;
    let applied = async {
        let targets: Vec<_> = changes
            .iter()
            .map(|c| (c.rel.as_str(), c.new.as_deref()))
            .collect();
        for (rel, contents) in write_order(&targets) {
            git::put(dir, rel, contents).await?;
        }
        rebuild(cfg, emitter, job, command).await
    }
    .await;

    match applied {
        Ok(()) => {
            let paths: Vec<&str> = changes.iter().map(|c| c.rel.as_str()).collect();
            git::commit(dir, message, &paths).await
        }
        Err(e) => {
            let mut problems = Vec::new();
            let targets: Vec<_> = changes
                .iter()
                .map(|c| (c.rel.as_str(), c.old.as_deref()))
                .collect();
            for (rel, contents) in write_order(&targets) {
                if let Err(re) = git::put(dir, rel, contents).await {
                    problems.push(re);
                }
            }
            if problems.is_empty() {
                Err(e)
            } else {
                Err(format!(
                    "{e}\nadditionally failed to restore: {}",
                    problems.join("; ")
                ))
            }
        }
    }
}

async fn rebuild(
    cfg: &Config,
    emitter: &SignalEmitter<'static>,
    job: u64,
    command: &[String],
) -> std::result::Result<(), String> {
    let (program, args) = command.split_first().expect("validated non-empty");
    let mut child = Command::new(program)
        .args(args)
        .current_dir(&cfg.flake_dir)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .kill_on_drop(true)
        .spawn()
        .map_err(|e| format!("cannot start {program}: {e}"))?;

    let (tx, mut rx) = mpsc::unbounded_channel::<String>();
    for stream in [
        child
            .stdout
            .take()
            .map(|s| Box::new(s) as Box<dyn tokio::io::AsyncRead + Unpin + Send>),
        child
            .stderr
            .take()
            .map(|s| Box::new(s) as Box<dyn tokio::io::AsyncRead + Unpin + Send>),
    ]
    .into_iter()
    .flatten()
    {
        let tx = tx.clone();
        tokio::spawn(async move {
            let mut lines = BufReader::new(stream).lines();
            while let Ok(Some(line)) = lines.next_line().await {
                if tx.send(line).is_err() {
                    break;
                }
            }
        });
    }
    drop(tx);

    let mut tail = VecDeque::with_capacity(LOG_TAIL);
    while let Some(line) = rx.recv().await {
        let _ = Manager::progress(emitter, job, &line).await;
        if tail.len() == LOG_TAIL {
            tail.pop_front();
        }
        tail.push_back(line);
    }

    let status = child.wait().await.map_err(|e| format!("rebuild: {e}"))?;
    if status.success() {
        Ok(())
    } else {
        let tail: Vec<String> = tail.into();
        Err(format!(
            "rebuild failed ({status}); the previous configuration was restored.\n{}",
            tail.join("\n")
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn state_json_is_written_after_new_files_and_before_deletions() {
        let pkg = b"{ stdenvNoCC }: stdenvNoCC.mkDerivation { }".as_slice();
        let state = b"{}".as_slice();
        let order = |t: &[(&'static str, Option<&'static [u8]>)]| -> Vec<&'static str> {
            write_order(t).into_iter().map(|(rel, _)| rel).collect()
        };
        // Adding: the package files exist before state.json names them.
        let add = [
            (Config::STATE_REL, Some(state)),
            ("tulsi/pkgs/frob/package.nix", Some(pkg)),
            ("tulsi/pkgs/frob/meta.json", Some(pkg)),
        ];
        assert_eq!(
            order(&add),
            [
                "tulsi/pkgs/frob/package.nix",
                "tulsi/pkgs/frob/meta.json",
                Config::STATE_REL
            ]
        );
        // Removing (also undo and rollback of an add): state.json stops naming them first.
        let remove = [
            ("tulsi/pkgs/frob/package.nix", None),
            (Config::STATE_REL, Some(state)),
            ("tulsi/pkgs/frob/meta.json", None),
        ];
        assert_eq!(
            order(&remove),
            [
                Config::STATE_REL,
                "tulsi/pkgs/frob/package.nix",
                "tulsi/pkgs/frob/meta.json"
            ]
        );
    }
}
