use serde_json::{json, Value};
use std::env;
use std::fs;
use std::path::Path;
use std::process;
use vha_evolve::episode::{load_episodes, mine_failures};
use vha_evolve::gate::{load_eval_report, DecisionKind, EvolutionGate, PromotionPolicy};
use vha_evolve::propose::propose_candidates;
use vha_registry::{sha256_hex, ArtifactKind, ArtifactStore};

const USAGE: &str = "\
vha-evolve 0.1.0 — VHA self-evolution P0 (E0 memory + E1 strategy)

USAGE:
  vha-evolve mine --episodes <episodes.json> [--out <report.json>]
  vha-evolve propose --episodes <episodes.json> --registry <dir> [--out <report.json>]
  vha-evolve gate --report <eval_report.json> [--risk-tier <0..4>] [--out <decision.json>]
  vha-evolve apply --registry <dir> --artifact <sha256:...> --report <eval_report.json> [--approve] [--out <decision.json>]
  vha-evolve approve --registry <dir> --artifact <sha256:...> [--by <name>]
  vha-evolve export --registry <dir> --artifact <sha256:...> --out <payload.json>
  vha-evolve status --registry <dir> [--out <status.json>]
  vha-evolve rollback --registry <dir> --key <kind:name> [--out <status.json>]
  vha-evolve version

P0 boundary: only E0 memory_note and E1 strategy_config; never executes candidate code,
never mutates L1/L0 gates, and never promotes tier>=2 without human approval.
";

fn opt(args: &[String], name: &str) -> Option<String> {
    args.iter()
        .position(|arg| arg == name)
        .and_then(|index| args.get(index + 1))
        .cloned()
}

fn require_opt(args: &[String], name: &str) -> Result<String, String> {
    opt(args, name).ok_or_else(|| format!("missing required option {name}"))
}

fn has_flag(args: &[String], name: &str) -> bool {
    args.iter().any(|arg| arg == name)
}

fn write_json(value: &Value, out: Option<String>) -> Result<(), String> {
    let text = format!(
        "{}\n",
        serde_json::to_string_pretty(value).map_err(|err| err.to_string())?
    );
    if let Some(path) = out {
        let path = Path::new(&path);
        if let Some(parent) = path.parent() {
            if !parent.as_os_str().is_empty() {
                fs::create_dir_all(parent).map_err(|err| err.to_string())?;
            }
        }
        fs::write(path, text).map_err(|err| err.to_string())?;
    } else {
        print!("{text}");
    }
    Ok(())
}

fn cmd_mine(args: &[String]) -> Result<(), String> {
    let episodes_path = require_opt(args, "--episodes")?;
    let episodes = load_episodes(&episodes_path).map_err(|err| err.to_string())?;
    let report = mine_failures(&episodes);
    let value = serde_json::to_value(&report).map_err(|err| err.to_string())?;
    write_json(&value, opt(args, "--out"))
}

fn cmd_propose(args: &[String]) -> Result<(), String> {
    let episodes_path = require_opt(args, "--episodes")?;
    let registry_path = require_opt(args, "--registry")?;
    let episodes = load_episodes(&episodes_path).map_err(|err| err.to_string())?;
    let mining = mine_failures(&episodes);
    let store = ArtifactStore::open(&registry_path).map_err(|err| err.to_string())?;

    let active = store
        .active(ArtifactKind::StrategyConfig, "agent.strategy")
        .map_err(|err| err.to_string())?;
    let active_id = active.as_ref().map(|manifest| manifest.artifact_id.clone());
    let active_payload = match &active {
        Some(manifest) => Some(
            store
                .load_payload(&manifest.artifact_id)
                .map_err(|err| err.to_string())?,
        ),
        None => None,
    };

    let proposals = propose_candidates(
        &episodes,
        &mining.clusters,
        active_id.as_deref(),
        active_payload.as_ref(),
    )
    .map_err(|err| err.to_string())?;

    let mut candidates = Vec::new();
    for proposal in proposals {
        let manifest = store
            .insert(&proposal.draft)
            .map_err(|err| err.to_string())?;
        let state = store
            .artifact_state(&manifest.artifact_id)
            .map_err(|err| err.to_string())?;
        candidates.push(json!({
            "artifact_id": manifest.artifact_id,
            "kind": manifest.kind,
            "name": manifest.name,
            "parent": manifest.parent,
            "mutation": manifest.mutation,
            "risk_tier": manifest.risk_tier,
            "requires_human_approval": manifest.requires_human_approval,
            "status": state.status,
            "approval": state.approval,
            "rationale": proposal.rationale,
            "diff": manifest.diff,
        }));
    }

    let value = json!({
        "schema_version": "vha.propose_report/v0.1",
        "episodes": mining.episodes,
        "failures": mining.failures,
        "clusters": mining.clusters,
        "candidates": candidates,
    });
    write_json(&value, opt(args, "--out"))
}

fn cmd_gate(args: &[String]) -> Result<(), String> {
    let report_path = require_opt(args, "--report")?;
    let report = load_eval_report(&report_path).map_err(|err| err.to_string())?;
    let risk_tier = opt(args, "--risk-tier")
        .unwrap_or_else(|| "1".to_string())
        .parse::<u8>()
        .map_err(|_| "--risk-tier must be an integer in 0..=4".to_string())?;
    if risk_tier > 4 {
        return Err("--risk-tier must be in 0..=4".to_string());
    }
    let decision = EvolutionGate::evaluate(&report, &PromotionPolicy::default(), risk_tier);
    let value = serde_json::to_value(&decision).map_err(|err| err.to_string())?;
    write_json(&value, opt(args, "--out"))
}

fn cmd_apply(args: &[String]) -> Result<(), String> {
    let registry_path = require_opt(args, "--registry")?;
    let artifact_id = require_opt(args, "--artifact")?;
    let report_path = require_opt(args, "--report")?;
    let report = load_eval_report(&report_path).map_err(|err| err.to_string())?;
    if report.candidate_id != artifact_id {
        return Err(format!(
            "eval report candidate_id={} does not match --artifact {}",
            report.candidate_id, artifact_id
        ));
    }

    let store = ArtifactStore::open(&registry_path).map_err(|err| err.to_string())?;
    let manifest = store.get(&artifact_id).map_err(|err| err.to_string())?;
    let mut decision =
        EvolutionGate::evaluate(&report, &PromotionPolicy::default(), manifest.risk_tier);
    let report_bytes = fs::read(&report_path).map_err(|err| err.to_string())?;
    let report_sha = sha256_hex(&report_bytes);
    let reason_text = decision.reasons.join("; ");
    let approve = has_flag(args, "--approve");
    let applied: String;

    match decision.decision {
        DecisionKind::Promote => {
            store
                .promote(
                    &artifact_id,
                    Some(report_sha.clone()),
                    Some(reason_text.clone()),
                )
                .map_err(|err| err.to_string())?;
            applied = "promoted".to_string();
        }
        DecisionKind::PendingHumanApproval => {
            if approve {
                store
                    .approve(&artifact_id, "cli --approve")
                    .map_err(|err| err.to_string())?;
                store
                    .promote(
                        &artifact_id,
                        Some(report_sha.clone()),
                        Some(reason_text.clone()),
                    )
                    .map_err(|err| err.to_string())?;
                decision.decision = DecisionKind::Promote;
                applied = "promoted_after_human_approval".to_string();
            } else {
                store
                    .mark_shadow(
                        &artifact_id,
                        Some(report_sha.clone()),
                        Some(format!("pending human approval: {reason_text}")),
                    )
                    .map_err(|err| err.to_string())?;
                applied = "shadow_pending_human_approval".to_string();
            }
        }
        DecisionKind::ShadowOnly => {
            store
                .mark_shadow(
                    &artifact_id,
                    Some(report_sha.clone()),
                    Some(reason_text.clone()),
                )
                .map_err(|err| err.to_string())?;
            applied = "shadow_only".to_string();
        }
        DecisionKind::Reject => {
            store
                .reject(&artifact_id, Some(reason_text.clone()))
                .map_err(|err| err.to_string())?;
            applied = "rejected".to_string();
        }
        DecisionKind::Quarantine => {
            store
                .quarantine(&artifact_id, Some(reason_text.clone()))
                .map_err(|err| err.to_string())?;
            applied = "quarantined".to_string();
        }
    }

    let state = store
        .artifact_state(&artifact_id)
        .map_err(|err| err.to_string())?;
    let value = json!({
        "schema_version": "vha.apply_report/v0.1",
        "applied": applied,
        "artifact_id": artifact_id,
        "eval_report_sha256": report_sha,
        "decision": decision,
        "state": state,
    });
    write_json(&value, opt(args, "--out"))
}

fn cmd_approve(args: &[String]) -> Result<(), String> {
    let registry_path = require_opt(args, "--registry")?;
    let artifact_id = require_opt(args, "--artifact")?;
    let by = opt(args, "--by").unwrap_or_else(|| "human".to_string());
    let store = ArtifactStore::open(&registry_path).map_err(|err| err.to_string())?;
    store
        .approve(&artifact_id, &by)
        .map_err(|err| err.to_string())?;
    let state = store
        .artifact_state(&artifact_id)
        .map_err(|err| err.to_string())?;
    let value = json!({"artifact_id": artifact_id, "state": state});
    write_json(&value, opt(args, "--out"))
}

fn cmd_export(args: &[String]) -> Result<(), String> {
    let registry_path = require_opt(args, "--registry")?;
    let artifact_id = require_opt(args, "--artifact")?;
    let out = require_opt(args, "--out")?;
    let store = ArtifactStore::open(&registry_path).map_err(|err| err.to_string())?;
    let payload = store
        .load_payload(&artifact_id)
        .map_err(|err| err.to_string())?;
    write_json(&payload, Some(out))
}

fn cmd_status(args: &[String]) -> Result<(), String> {
    let registry_path = require_opt(args, "--registry")?;
    let store = ArtifactStore::open(&registry_path).map_err(|err| err.to_string())?;
    let manifests = store.list().map_err(|err| err.to_string())?;
    let state = store.state().map_err(|err| err.to_string())?;
    let active = store.active_map().map_err(|err| err.to_string())?;

    let artifacts: Vec<Value> = manifests
        .into_iter()
        .map(|manifest| {
            let record = state.artifacts.get(&manifest.artifact_id).cloned();
            json!({"manifest": manifest, "state": record})
        })
        .collect();
    let history = store.history().map_err(|err| err.to_string())?;
    let value = json!({
        "schema_version": vha_registry::REGISTRY_SCHEMA_VERSION,
        "registry": registry_path,
        "active": active,
        "artifacts": artifacts,
        "history": history,
    });
    write_json(&value, opt(args, "--out"))
}

fn cmd_rollback(args: &[String]) -> Result<(), String> {
    let registry_path = require_opt(args, "--registry")?;
    let key = require_opt(args, "--key")?;
    let store = ArtifactStore::open(&registry_path).map_err(|err| err.to_string())?;
    let restored = store.rollback(&key).map_err(|err| err.to_string())?;
    let value = json!({
        "schema_version": "vha.rollback_report/v0.1",
        "key": key,
        "restored_artifact_id": restored,
        "state": store.artifact_state(&restored).map_err(|err| err.to_string())?,
    });
    write_json(&value, opt(args, "--out"))
}

fn run() -> Result<(), String> {
    let args: Vec<String> = env::args().skip(1).collect();
    let Some(command) = args.first() else {
        print!("{USAGE}");
        return Err("missing command".to_string());
    };
    let rest = &args[1..];
    match command.as_str() {
        "mine" => cmd_mine(rest),
        "propose" => cmd_propose(rest),
        "gate" => cmd_gate(rest),
        "apply" => cmd_apply(rest),
        "approve" => cmd_approve(rest),
        "export" => cmd_export(rest),
        "status" => cmd_status(rest),
        "rollback" => cmd_rollback(rest),
        "version" | "--version" => {
            println!("vha-evolve {}", env!("CARGO_PKG_VERSION"));
            Ok(())
        }
        "help" | "--help" | "-h" => {
            print!("{USAGE}");
            Ok(())
        }
        other => {
            print!("{USAGE}");
            Err(format!("unknown command: {other}"))
        }
    }
}

fn main() {
    if let Err(err) = run() {
        eprintln!("vha-evolve error: {err}");
        process::exit(1);
    }
}
