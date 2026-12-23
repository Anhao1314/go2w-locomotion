use crate::episode::{EpisodeRecord, FailureClass, FailureCluster};
use crate::{EvolveError, EvolveResult};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
use vha_registry::{ArtifactDraft, ArtifactKind};

pub const STRATEGY_SCHEMA_VERSION: &str = "vha.strategy/v0.1";
pub const MEMORY_NOTE_SCHEMA_VERSION: &str = "vha.memory_note/v0.1";

fn default_strategy_schema() -> String {
    STRATEGY_SCHEMA_VERSION.to_string()
}

fn default_on_unknown() -> String {
    "halt_and_ask".to_string()
}

fn default_max_replans() -> u32 {
    1
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RuleWhen {
    pub failure_class: FailureClass,
    #[serde(default)]
    pub failure_code: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StrategyRule {
    pub on: RuleWhen,
    pub action: String,
    pub max_attempts: u32,
    pub forbid_same_waypoint_retry: bool,
    #[serde(default)]
    pub evidence_count: u32,
    #[serde(default)]
    pub source_episodes: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StrategyDefaults {
    #[serde(default = "default_on_unknown")]
    pub on_unknown: String,
    #[serde(default)]
    pub max_retries: u32,
    #[serde(default = "default_max_replans")]
    pub max_replans: u32,
}

impl Default for StrategyDefaults {
    fn default() -> Self {
        Self {
            on_unknown: default_on_unknown(),
            max_retries: 0,
            max_replans: default_max_replans(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StrategyPayload {
    #[serde(default = "default_strategy_schema")]
    pub schema_version: String,
    #[serde(default)]
    pub rules: Vec<StrategyRule>,
    #[serde(default)]
    pub defaults: StrategyDefaults,
}

impl Default for StrategyPayload {
    fn default() -> Self {
        Self {
            schema_version: STRATEGY_SCHEMA_VERSION.to_string(),
            rules: Vec::new(),
            defaults: StrategyDefaults::default(),
        }
    }
}

impl StrategyPayload {
    pub fn from_value(value: &Value) -> EvolveResult<Self> {
        serde_json::from_value(value.clone()).map_err(EvolveError::from)
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct CandidateProposal {
    pub draft: ArtifactDraft,
    pub rationale: String,
}

fn normalize_code(code: &str) -> Option<String> {
    let trimmed = code.trim();
    if trimmed.is_empty() || trimmed == "unspecified" {
        None
    } else {
        Some(trimmed.to_string())
    }
}

fn slugify(value: &str) -> String {
    let mut out = String::new();
    let mut last_underscore = false;
    for ch in value.chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(ch.to_ascii_lowercase());
            last_underscore = false;
        } else if !last_underscore {
            out.push('_');
            last_underscore = true;
        }
    }
    let trimmed = out.trim_matches('_').to_string();
    if trimmed.is_empty() {
        "unknown".to_string()
    } else {
        trimmed
    }
}

/// E1 策略动作映射。注意：这里只产生**声明式规则**，不产生可执行代码。
pub fn action_for_class(class: FailureClass) -> (&'static str, u32, bool) {
    match class {
        FailureClass::SafetyIntervention => ("halt_and_ask", 0, true),
        FailureClass::Skill | FailureClass::Planning => ("replan", 1, true),
        FailureClass::Grounding => ("repair_or_ask", 1, true),
        FailureClass::Perception | FailureClass::EnvironmentDisturbance => {
            ("refresh_observation", 1, true)
        }
        FailureClass::Unknown => ("halt_and_ask", 0, true),
    }
}

fn memory_note_proposal(cluster: &FailureCluster) -> CandidateProposal {
    let code = normalize_code(&cluster.failure_code).unwrap_or_else(|| "unspecified".to_string());
    let name = format!(
        "failure.{}.{}.{}",
        slugify(&cluster.task_family),
        cluster.failure_class.as_str(),
        slugify(&code)
    );
    let payload = json!({
        "schema_version": MEMORY_NOTE_SCHEMA_VERSION,
        "scope": {
            "task_family": cluster.task_family,
            "failure_class": cluster.failure_class.as_str(),
            "failure_code": code,
        },
        "trigger": format!(
            "task_family={} failure_class={} failure_code={}",
            cluster.task_family,
            cluster.failure_class.as_str(),
            code
        ),
        "lesson": format!(
            "Observed {} failure episode(s) in this cluster. Treat this note as a provisional retrieval hint until re-evaluated on independent seeds; never bypass L3/L1 gates.",
            cluster.count
        ),
        "supporting_episodes": cluster.episode_ids,
        "confidence": 0.25,
        "ttl_episodes": 20,
        "source": "vha-evolve.failure_miner/v0.1",
    });
    let mut draft = ArtifactDraft::new(
        ArtifactKind::MemoryNote,
        name,
        "failure_cluster_to_memory_note",
        0,
        payload,
    );
    draft
        .provenance
        .insert("source".to_string(), "vha-evolve.proposer/v0.1".to_string());
    draft
        .provenance
        .insert("evidence_grade".to_string(), "episode_cluster".to_string());
    draft
        .provenance
        .insert("support_count".to_string(), cluster.count.to_string());
    draft.notes = Some(format!(
        "E0 memory note; task_family={} class={} code={}",
        cluster.task_family,
        cluster.failure_class.as_str(),
        code
    ));
    CandidateProposal {
        draft,
        rationale: format!(
            "E0: {} episode(s) failed with {} / {}; store as provisional memory note",
            cluster.count,
            cluster.failure_class.as_str(),
            code
        ),
    }
}

fn strategy_proposal(
    episodes: &[EpisodeRecord],
    clusters: &[FailureCluster],
    active_strategy_id: Option<&str>,
    active_strategy_payload: Option<&Value>,
) -> EvolveResult<Option<CandidateProposal>> {
    if clusters.is_empty() {
        return Ok(None);
    }

    let mut strategy = match active_strategy_payload {
        Some(value) => StrategyPayload::from_value(value)?,
        None => StrategyPayload::default(),
    };

    let existing_keys: BTreeSet<(FailureClass, Option<String>)> = strategy
        .rules
        .iter()
        .map(|rule| {
            (
                rule.on.failure_class,
                rule.on.failure_code.as_deref().and_then(normalize_code),
            )
        })
        .collect();

    // 同一 (class, code) 的多个 cluster 合并证据后只生成一条规则。
    let mut grouped: BTreeMap<(FailureClass, Option<String>), (u32, BTreeSet<String>)> =
        BTreeMap::new();
    for cluster in clusters {
        let key = (cluster.failure_class, normalize_code(&cluster.failure_code));
        let entry = grouped.entry(key).or_default();
        entry.0 += cluster.count as u32;
        for id in &cluster.episode_ids {
            entry.1.insert(id.clone());
        }
    }

    let mut added_rules = Vec::new();
    for ((class, code), (evidence_count, episode_ids)) in grouped {
        let key = (class, code.clone());
        if existing_keys.contains(&key) {
            continue;
        }
        let (action, max_attempts, forbid) = action_for_class(class);
        let mut source_episodes: Vec<String> = episode_ids.into_iter().take(20).collect();
        source_episodes.sort();
        added_rules.push(StrategyRule {
            on: RuleWhen {
                failure_class: class,
                failure_code: code,
            },
            action: action.to_string(),
            max_attempts,
            forbid_same_waypoint_retry: forbid,
            evidence_count,
            source_episodes,
        });
    }

    if added_rules.is_empty() {
        return Ok(None);
    }
    strategy.rules.extend(added_rules);
    let payload = serde_json::to_value(&strategy)?;

    let mut draft = ArtifactDraft::new(
        ArtifactKind::StrategyConfig,
        "agent.strategy",
        "failure_cluster_to_strategy_rule",
        1,
        payload,
    );
    draft.parent = active_strategy_id.map(str::to_string);
    draft
        .provenance
        .insert("source".to_string(), "vha-evolve.proposer/v0.1".to_string());
    draft
        .provenance
        .insert("episode_count".to_string(), episodes.len().to_string());
    draft
        .provenance
        .insert("cluster_count".to_string(), clusters.len().to_string());
    draft.provenance.insert(
        "active_parent".to_string(),
        active_strategy_id.unwrap_or("none").to_string(),
    );
    draft
        .provenance
        .insert("mutation_scope".to_string(), "E1_strategy_only".to_string());
    draft.notes = Some(format!(
        "E1 declarative recovery/strategy rules derived from {} failure cluster(s); no executable code.",
        clusters.len()
    ));
    Ok(Some(CandidateProposal {
        draft,
        rationale: format!(
            "E1: add declarative rules for observed failure clusters (active parent: {})",
            active_strategy_id.unwrap_or("none")
        ),
    }))
}

/// 生成 E0 + E1 候选。调用方负责把 `draft` 插入 registry 并做评测/Gate。
pub fn propose_candidates(
    episodes: &[EpisodeRecord],
    clusters: &[FailureCluster],
    active_strategy_id: Option<&str>,
    active_strategy_payload: Option<&Value>,
) -> EvolveResult<Vec<CandidateProposal>> {
    let mut proposals: Vec<CandidateProposal> = clusters.iter().map(memory_note_proposal).collect();
    if let Some(strategy) = strategy_proposal(
        episodes,
        clusters,
        active_strategy_id,
        active_strategy_payload,
    )? {
        proposals.push(strategy);
    }
    Ok(proposals)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::episode::EvalSplit;
    use serde_json::json;

    fn ep(id: &str, class: FailureClass, code: &str) -> EpisodeRecord {
        EpisodeRecord {
            schema_version: crate::episode::EPISODE_SCHEMA_VERSION.to_string(),
            episode_id: id.to_string(),
            mission_id: "m".to_string(),
            task_family: "reference".to_string(),
            agent_version: "v0".to_string(),
            scenario_seed: 1,
            success: false,
            failure_class: Some(class),
            failure_code: Some(code.to_string()),
            recovery_attempts: 0,
            recovery_success: false,
            safety_interventions: 0,
            steps: 10,
            wall_time_ms: None,
            token_cost: None,
            eval_split: EvalSplit::Independent,
            notes: None,
        }
    }

    #[test]
    fn proposes_e0_notes_and_one_e1_strategy() {
        let episodes = vec![
            ep("e1", FailureClass::Skill, "blocked"),
            ep("e2", FailureClass::Skill, "blocked"),
            ep("e3", FailureClass::SafetyIntervention, "fallback"),
        ];
        let clusters = crate::episode::mine_failures(&episodes).clusters;
        let proposals = propose_candidates(&episodes, &clusters, None, None).unwrap();
        assert_eq!(proposals.len(), 3); // 2 memory notes + 1 strategy
        assert_eq!(
            proposals
                .iter()
                .filter(|p| p.draft.kind == ArtifactKind::MemoryNote)
                .count(),
            2
        );
        let strategy = proposals
            .iter()
            .find(|p| p.draft.kind == ArtifactKind::StrategyConfig)
            .unwrap();
        let payload = StrategyPayload::from_value(&strategy.draft.payload).unwrap();
        assert_eq!(payload.rules.len(), 2);
        let safety_rule = payload
            .rules
            .iter()
            .find(|r| r.on.failure_class == FailureClass::SafetyIntervention)
            .unwrap();
        assert_eq!(safety_rule.action, "halt_and_ask");
        assert_eq!(safety_rule.max_attempts, 0);
        assert!(safety_rule.forbid_same_waypoint_retry);
    }

    #[test]
    fn skips_existing_rule_and_keeps_parent() {
        let episodes = vec![ep("e1", FailureClass::Skill, "blocked")];
        let clusters = crate::episode::mine_failures(&episodes).clusters;
        let active = json!({
            "schema_version": STRATEGY_SCHEMA_VERSION,
            "rules": [{
                "on": {"failure_class": "skill", "failure_code": "blocked"},
                "action": "replan",
                "max_attempts": 1,
                "forbid_same_waypoint_retry": true
            }],
            "defaults": {"on_unknown": "halt_and_ask", "max_retries": 0, "max_replans": 1}
        });
        let proposals =
            propose_candidates(&episodes, &clusters, Some("sha256:parent"), Some(&active)).unwrap();
        assert_eq!(proposals.len(), 1); // only memory note; no new strategy rule
        assert_eq!(proposals[0].draft.kind, ArtifactKind::MemoryNote);

        let other = vec![ep("e2", FailureClass::Grounding, "out_of_envelope")];
        let other_clusters = crate::episode::mine_failures(&other).clusters;
        let proposals = propose_candidates(
            &other,
            &other_clusters,
            Some("sha256:parent"),
            Some(&active),
        )
        .unwrap();
        let strategy = proposals
            .iter()
            .find(|p| p.draft.kind == ArtifactKind::StrategyConfig)
            .unwrap();
        assert_eq!(strategy.draft.parent.as_deref(), Some("sha256:parent"));
        let payload = StrategyPayload::from_value(&strategy.draft.payload).unwrap();
        assert_eq!(payload.rules.len(), 2);
    }
}
