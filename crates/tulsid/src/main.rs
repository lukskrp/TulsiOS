//! tulsid, the TulsiOS system daemon.
//!
//! Owns `<flakeDir>/tulsi/state.json`, serves `org.tulsi.Manager1` on the
//! system bus, authorizes changes through polkit, rebuilds the system and
//! records every successful change as a git commit in `<flakeDir>`.
//!
//! usage: tulsid [--config FILE] [--session]

mod config;
mod git;
mod health;
mod index;
mod localpkg;
mod matching;
mod nixfile;
mod polkit;
mod service;
mod trial;
mod upgrade;

use std::path::PathBuf;
use std::process::ExitCode;

use tulsi_client::{BUS_NAME, OBJECT_PATH};

const DEFAULT_CONFIG: &str = "/etc/tulsi/tulsid.json";

#[tokio::main]
async fn main() -> ExitCode {
    match run().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("tulsid: {e}");
            ExitCode::FAILURE
        }
    }
}

async fn run() -> Result<(), String> {
    let mut config_path = PathBuf::from(DEFAULT_CONFIG);
    let mut session = false;
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--config" => config_path = args.next().ok_or("--config needs a value")?.into(),
            "--session" => session = true,
            "--version" => {
                println!("tulsid {}", env!("CARGO_PKG_VERSION"));
                return Ok(());
            }
            other => return Err(format!("unknown argument {other:?}")),
        }
    }

    let cfg = config::Config::load(&config_path)?;
    git::init_repo(&cfg).await?;

    // A broken index only disables search; the daemon keeps working.
    let index = match &cfg.package_index {
        None => None,
        Some(path) => match index::Index::load(path) {
            Ok(idx) => {
                eprintln!("tulsid: package index: {} packages", idx.len());
                Some(idx)
            }
            Err(e) => {
                eprintln!("tulsid: warning: {e}; search disabled");
                None
            }
        },
    };

    let programs = match (&cfg.program_index, &index) {
        (Some(path), Some(idx)) => match matching::ProgramIndex::load(path, idx) {
            Ok(p) => {
                eprintln!("tulsid: program index: {} programs", p.len());
                p
            }
            Err(e) => {
                eprintln!("tulsid: warning: {e}; matching by program disabled");
                matching::ProgramIndex::default()
            }
        },
        _ => matching::ProgramIndex::default(),
    };

    let manager = service::Manager::new(cfg, index, programs);
    let builder = if session {
        zbus::connection::Builder::session()
    } else {
        zbus::connection::Builder::system()
    }
    .map_err(|e| format!("D-Bus: {e}"))?;

    let conn = builder
        .name(BUS_NAME)
        .and_then(|b| b.serve_at(OBJECT_PATH, manager))
        .map_err(|e| format!("D-Bus: {e}"))?
        .build()
        .await
        .map_err(|e| format!("D-Bus: {e}"))?;

    eprintln!("tulsid {} ready on {BUS_NAME}", env!("CARGO_PKG_VERSION"));
    // A change on trial (ADR 0029): on test now, or undone.
    if let Ok(iface) = conn
        .object_server()
        .interface::<_, service::Manager>(OBJECT_PATH)
        .await
    {
        iface.get().await.check_trial(&conn).await;
    }
    std::future::pending::<()>().await;
    Ok(())
}
