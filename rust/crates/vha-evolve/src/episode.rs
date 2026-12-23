use crate::{EvolveError, EvolveResult};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

pub const EPISODE_SCHEMA_VERSION: &str = "vha.episode/v0.1";

fn default_episode_schema() -> String {
    EPISODE_SCHEMA_VERSION.to_string()
}

#[derive(
    Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Default, Serialize, Deserialize,
)]
#[serde(rename_all = "snake_case")]
pub enum FailureClass {
    Perception,
    Grounding,
    Skill,
    SafetyIntervention,
    EnvironmentDisturbance,
    Planning,
    #[default]
    Unknown,
}

impl FailureClass {
    pub fn as_str(self) -> &'static str {
        match self {
            FailureClass::Perception => "perception",
            FailureClass::Grounding => "grounding",
            FailureClass::Skill => "skill",
            FailureClass::SafetyIntervention => "safety_intervention",
            FailureClass::EnvironmentDisturbance => "environment_disturbance",
            FailureClass::Planning => "planning",
            FailureClass::Unknown => "unknown",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EvalSplit {
    Regression,
    Independent,
    Holdout,
    Smoke,
    #[default]
    Unknown,
}

/// 与 docs/EVOLUTION_P0.md 对齐的 episode 级证据记录。
/// 这是**自进化的最小输入**，不替代各实验自己的完整 evaluation.json。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct EpisodeRecord {
    #[serde(default = "default_episode_schema")]
    pub schema_version: String,
    pub episode_id: String,
    #[serde(default)]
    pub mission_id: String,
    pub task_family: String,
    #[serde(default)]
    pub agent_version: String,
    #[serde(default)]
    pub scenario_seed: u64,
    pub success: bool,
    #[serde(default)]
    pub failure_class: Option<FailureClass>,
    #[serde(default)]
    pub failure_code: Option<String>,
    #[serde(default)]
    pub recovery_attempts: u32,
    #[serde(default)]
    pub recovery_success: bool,
    #[serde(default)]
    pub safety_interventions: u32,
    #[serde(default)]
    pub steps: u64,
    #[serde(default)]
    pub wall_time_ms: Option<u64>,
    #[serde(default)]
    pub token_cost: Option<u64>,
    #[serde(default)]
    pub eval_split: EvalSplit,
    #[serde(default)]
    pub notes: Option<String>,
}

impl EpisodeRecord {
    pub fn is_failure(&self) -> bool {
        !self.success || self.failure_class.is_some() || self.safety_interventions > 0
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct FailureCluster {
    pub task_family: String,
    pub failure_class: FailureClass,
    pub failure_code: String,
    pub count: usize,
    pub episode_ids: Vec<String>,
    pub safety_interventions: u32,
    pub recovery_successes: usize,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MiningReport {
    pub schema_version: String,
    pub episodes: usize,
    pub failures: usize,
    pub clusters: Vec<FailureCluster>,
}

pub fn load_episodes(path: impl AsRef<Path>) -> EvolveResult<Vec<EpisodeRecord>> {
    let raw = fs::read_to_string(path)?;
    let value: Value = serde_json::from_str(&raw)?;
    let episodes_value = match &value {
        Value::Array(_) => value,
        Value::Object(map) => map.get("episodes").cloned().ok_or_else(|| {
            EvolveError::Invalid("episode file object must contain 'episodes'".into())
        })?,
        _ => {
            return Err(EvolveError::Invalid(
                "episode file must be an array or an object with 'episodes'".into(),
            ))
        }
    };
    let episodes: Vec<EpisodeRecord> = serde_json::from_value(episodes_value)?;
    Ok(episodes)
}

pub fn mine_failures(episodes: &[EpisodeRecord]) -> MiningReport {
    #[derive(Default)]
    struct Acc {
        episode_ids: Vec<String>,
        safety_interventions: u32,
        recovery_successes: usize,
    }

    let mut groups: BTreeMap<(String, FailureClass, String), Acc> = BTreeMap::new();
    let mut failure_count = 0usize;
    for episode in episodes {
        if !episode.is_failure() {
            continue;
        }
        failure_count += 1;
        let class = episode.failure_class.unwrap_or(FailureClass::Unknown);
        let code = episode
            .failure_code
            .clone()
            .filter(|value| !value.trim().is_empty())
            .unwrap_or_else(|| "unspecified".to_string());
        let entry = groups
            .entry((episode.task_family.clone(), class, code))
            .or_default();
        entry.episode_ids.push(episode.episode_id.clone());
        entry.safety_interventions += episode.safety_interventions;
        if episode.recovery_success {
            entry.recovery_successes += 1;
        }
    }

    let mut clusters: Vec<FailureCluster> = groups
        .into_iter()
        .map(|((task_family, failure_class, failure_code), acc)| {
            let mut episode_ids = acc.episode_ids;
            episode_ids.sort();
            episode_ids.dedup();
            FailureCluster {
                task_family,
                failure_class,
                failure_code,
                count: episode_ids.len(),
                episode_ids,
                safety_interventions: acc.safety_interventions,
                recovery_successes: acc.recovery_successes,
            }
        })
        .collect();
    clusters.sort_by(|a, b| {
        b.count
            .cmp(&a.count)
            .then_with(|| a.task_family.cmp(&b.task_family))
            .then_with(|| a.failure_class.cmp(&b.failure_class))
            .then_with(|| a.failure_code.cmp(&b.failure_code))
    });

    MiningReport {
        schema_version: "vha.mining_report/v0.1".to_string(),
        episodes: episodes.len(),
        failures: failure_count,
        clusters,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ep(
        id: &str,
        success: bool,
        class: Option<FailureClass>,
        code: Option<&str>,
    ) -> EpisodeRecord {
        EpisodeRecord {
            schema_version: EPISODE_SCHEMA_VERSION.to_string(),
            episode_id: id.to_string(),
            mission_id: "m".to_string(),
            task_family: "sequence".to_string(),
            agent_version: "v0".to_string(),
            scenario_seed: 1,
            success,
            failure_class: class,
            failure_code: code.map(str::to_string),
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
    fn mines_and_sorts_clusters() {
        let episodes = vec![
            ep("e1", false, Some(FailureClass::Skill), Some("blocked")),
            ep("e2", false, Some(FailureClass::Skill), Some("blocked")),
            ep(
                "e3",
                false,
                Some(FailureClass::SafetyIntervention),
                Some("fallback"),
            ),
            ep("e4", true, None, None),
        ];
        let report = mine_failures(&episodes);
        assert_eq!(report.episodes, 4);
        assert_eq!(report.failures, 3);
        assert_eq!(report.clusters.len(), 2);
        assert_eq!(report.clusters[0].failure_class, FailureClass::Skill);
        assert_eq!(report.clusters[0].count, 2);
        assert_eq!(report.clusters[0].episode_ids, vec!["e1", "e2"]);
    }

    #[test]
    fn success_with_safety_intervention_is_still_a_failure() {
        let mut episode = ep("e1", true, None, None);
        episode.safety_interventions = 1;
        let report = mine_failures(&[episode]);
        assert_eq!(report.failures, 1);
        assert_eq!(report.clusters[0].failure_class, FailureClass::Unknown);
        assert_eq!(report.clusters[0].failure_code, "unspecified");
    }
}
