//! `vha-registry` — VHA 自进化 P0 的不可变 artifact registry。
//!
//! 设计边界（见 `docs/EVOLUTION_P0.md`）：
//! - artifact 内容寻址：`artifact_id = sha256(canonical draft)`，插入后不可覆盖；
//! - 状态/active 指针/审批/回滚是**可变元数据**，与不可变 manifest 分离；
//! - 风险等级 `>= 2` 的 artifact 必须先人工 `approve`，否则 `promote` 直接拒绝；
//! - 只做存储与状态机，不运行评测，不修改控制核，不执行候选代码。

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fmt;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub const ARTIFACT_SCHEMA_VERSION: &str = "vha.artifact/v0.1";
pub const REGISTRY_SCHEMA_VERSION: &str = "vha.registry/v0.1";

fn default_artifact_schema() -> String {
    ARTIFACT_SCHEMA_VERSION.to_string()
}

fn default_registry_schema() -> String {
    REGISTRY_SCHEMA_VERSION.to_string()
}

fn now_unix() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    let digest = hasher.finalize();
    digest.iter().map(|b| format!("{b:02x}")).collect()
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ArtifactKind {
    MemoryNote,
    StrategyConfig,
    SkillConfig,
    Other,
}

impl ArtifactKind {
    pub fn as_str(self) -> &'static str {
        match self {
            ArtifactKind::MemoryNote => "memory_note",
            ArtifactKind::StrategyConfig => "strategy_config",
            ArtifactKind::SkillConfig => "skill_config",
            ArtifactKind::Other => "other",
        }
    }

    pub fn parse(value: &str) -> Result<Self, RegistryError> {
        match value {
            "memory_note" | "memory" => Ok(ArtifactKind::MemoryNote),
            "strategy_config" | "strategy" => Ok(ArtifactKind::StrategyConfig),
            "skill_config" | "skill" => Ok(ArtifactKind::SkillConfig),
            "other" => Ok(ArtifactKind::Other),
            other => Err(RegistryError::Invalid(format!(
                "unknown artifact kind: {other}"
            ))),
        }
    }
}

impl fmt::Display for ArtifactKind {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.as_str())
    }
}

pub fn risk_tier_requires_human_approval(risk_tier: u8) -> bool {
    risk_tier >= 2
}

/// 候选 artifact 的不可变内容。注意：`created_at_unix` 不参与 hash，
/// 因此同一 draft 重复插入是幂等的。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ArtifactDraft {
    #[serde(default = "default_artifact_schema")]
    pub schema_version: String,
    pub kind: ArtifactKind,
    pub name: String,
    pub parent: Option<String>,
    pub mutation: String,
    pub risk_tier: u8,
    pub payload: Value,
    #[serde(default)]
    pub provenance: BTreeMap<String, String>,
    pub notes: Option<String>,
}

impl ArtifactDraft {
    pub fn new(
        kind: ArtifactKind,
        name: impl Into<String>,
        mutation: impl Into<String>,
        risk_tier: u8,
        payload: Value,
    ) -> Self {
        Self {
            schema_version: ARTIFACT_SCHEMA_VERSION.to_string(),
            kind,
            name: name.into(),
            parent: None,
            mutation: mutation.into(),
            risk_tier,
            payload,
            provenance: BTreeMap::new(),
            notes: None,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ArtifactManifest {
    pub schema_version: String,
    pub artifact_id: String,
    pub kind: ArtifactKind,
    pub name: String,
    pub parent: Option<String>,
    pub mutation: String,
    pub risk_tier: u8,
    pub payload_sha256: String,
    /// 相对 parent payload 的简 diff；无 parent 时为 `{"added": payload}`。
    pub diff: Value,
    pub requires_human_approval: bool,
    pub provenance: BTreeMap<String, String>,
    pub notes: Option<String>,
    pub created_at_unix: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ArtifactStatus {
    Candidate,
    Shadow,
    Active,
    Superseded,
    RolledBack,
    Rejected,
    Quarantined,
}

impl ArtifactStatus {
    pub fn as_str(self) -> &'static str {
        match self {
            ArtifactStatus::Candidate => "candidate",
            ArtifactStatus::Shadow => "shadow",
            ArtifactStatus::Active => "active",
            ArtifactStatus::Superseded => "superseded",
            ArtifactStatus::RolledBack => "rolled_back",
            ArtifactStatus::Rejected => "rejected",
            ArtifactStatus::Quarantined => "quarantined",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ApprovalState {
    NotRequired,
    PendingHuman,
    Approved,
    Rejected,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ArtifactStateRecord {
    pub status: ArtifactStatus,
    pub approval: ApprovalState,
    pub eval_report_sha256: Option<String>,
    pub updated_at_unix: u64,
    pub reason: Option<String>,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct ActivePointer {
    pub current: Option<String>,
    #[serde(default)]
    pub previous: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RegistryState {
    #[serde(default = "default_registry_schema")]
    pub schema_version: String,
    #[serde(default)]
    pub artifacts: BTreeMap<String, ArtifactStateRecord>,
    #[serde(default)]
    pub active: BTreeMap<String, ActivePointer>,
}

impl Default for RegistryState {
    fn default() -> Self {
        Self {
            schema_version: REGISTRY_SCHEMA_VERSION.to_string(),
            artifacts: BTreeMap::new(),
            active: BTreeMap::new(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct HistoryEvent {
    pub at_unix: u64,
    pub event: String,
    pub artifact_id: Option<String>,
    pub key: Option<String>,
    pub detail: Option<String>,
}

#[derive(Debug)]
pub enum RegistryError {
    Io(std::io::Error),
    Json(serde_json::Error),
    NotFound(String),
    Invalid(String),
    HumanApprovalRequired(String),
    NoRollbackTarget(String),
}

impl fmt::Display for RegistryError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            RegistryError::Io(err) => write!(f, "registry io error: {err}"),
            RegistryError::Json(err) => write!(f, "registry json error: {err}"),
            RegistryError::NotFound(id) => write!(f, "artifact not found: {id}"),
            RegistryError::Invalid(msg) => write!(f, "invalid registry operation: {msg}"),
            RegistryError::HumanApprovalRequired(id) => {
                write!(f, "artifact {id} requires human approval before promotion")
            }
            RegistryError::NoRollbackTarget(key) => write!(f, "no rollback target for {key}"),
        }
    }
}

impl std::error::Error for RegistryError {}

impl From<std::io::Error> for RegistryError {
    fn from(value: std::io::Error) -> Self {
        RegistryError::Io(value)
    }
}

impl From<serde_json::Error> for RegistryError {
    fn from(value: serde_json::Error) -> Self {
        RegistryError::Json(value)
    }
}

/// 对 JSON 做最小可读 diff；不追求 RFC 6902 完备性，只用于 artifact 审计。
pub fn json_diff(old: Option<&Value>, new: &Value) -> Value {
    match (old, new) {
        (None, new) => serde_json::json!({ "added": new }),
        (Some(Value::Object(old_map)), Value::Object(new_map)) => {
            let mut added = Map::new();
            let mut removed = Map::new();
            let mut changed = Map::new();
            for (key, new_value) in new_map {
                match old_map.get(key) {
                    None => {
                        added.insert(key.clone(), new_value.clone());
                    }
                    Some(old_value) if old_value != new_value => {
                        changed.insert(
                            key.clone(),
                            serde_json::json!({ "old": old_value, "new": new_value }),
                        );
                    }
                    _ => {}
                }
            }
            for (key, old_value) in old_map {
                if !new_map.contains_key(key) {
                    removed.insert(key.clone(), old_value.clone());
                }
            }
            let mut out = Map::new();
            if !added.is_empty() {
                out.insert("added".to_string(), Value::Object(added));
            }
            if !removed.is_empty() {
                out.insert("removed".to_string(), Value::Object(removed));
            }
            if !changed.is_empty() {
                out.insert("changed".to_string(), Value::Object(changed));
            }
            Value::Object(out)
        }
        (Some(old), new) if old == new => Value::Null,
        (Some(old), new) => serde_json::json!({ "replaced": { "old": old, "new": new } }),
    }
}

pub fn draft_artifact_id(draft: &ArtifactDraft) -> Result<String, RegistryError> {
    let bytes = serde_json::to_vec(draft)?;
    Ok(format!("sha256:{}", sha256_hex(&bytes)))
}

fn validate_artifact_id(id: &str) -> Result<String, RegistryError> {
    let hex = id.strip_prefix("sha256:").ok_or_else(|| {
        RegistryError::Invalid(format!("artifact id must start with sha256:: {id}"))
    })?;
    if hex.len() != 64 || !hex.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(RegistryError::Invalid(format!(
            "artifact id must be sha256:<64 hex>: {id}"
        )));
    }
    Ok(hex.to_ascii_lowercase())
}

pub fn artifact_key(kind: ArtifactKind, name: &str) -> String {
    format!("{}:{}", kind.as_str(), name)
}

#[derive(Debug, Clone)]
pub struct ArtifactStore {
    root: PathBuf,
}

impl ArtifactStore {
    pub fn open(root: impl AsRef<Path>) -> Result<Self, RegistryError> {
        let root = root.as_ref().to_path_buf();
        fs::create_dir_all(root.join("artifacts"))?;
        let store = Self { root };
        if !store.state_path().exists() {
            store.save_state(&RegistryState::default())?;
        }
        Ok(store)
    }

    pub fn root(&self) -> &Path {
        &self.root
    }

    fn state_path(&self) -> PathBuf {
        self.root.join("state.json")
    }

    fn history_path(&self) -> PathBuf {
        self.root.join("history.jsonl")
    }

    pub fn artifact_dir(&self, id: &str) -> Result<PathBuf, RegistryError> {
        let hex = validate_artifact_id(id)?;
        Ok(self.root.join("artifacts").join(hex))
    }

    pub fn manifest_path(&self, id: &str) -> Result<PathBuf, RegistryError> {
        Ok(self.artifact_dir(id)?.join("manifest.json"))
    }

    pub fn payload_path(&self, id: &str) -> Result<PathBuf, RegistryError> {
        Ok(self.artifact_dir(id)?.join("payload.json"))
    }

    pub fn state(&self) -> Result<RegistryState, RegistryError> {
        let path = self.state_path();
        if !path.exists() {
            return Ok(RegistryState::default());
        }
        let bytes = fs::read(path)?;
        Ok(serde_json::from_slice(&bytes)?)
    }

    fn save_state(&self, state: &RegistryState) -> Result<(), RegistryError> {
        let path = self.state_path();
        let tmp = self.root.join("state.json.tmp");
        let mut bytes = serde_json::to_vec_pretty(state)?;
        bytes.push(b'\n');
        fs::write(&tmp, bytes)?;
        fs::rename(&tmp, &path)?;
        Ok(())
    }

    fn append_history(&self, event: HistoryEvent) -> Result<(), RegistryError> {
        let mut file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(self.history_path())?;
        let line = serde_json::to_string(&event)?;
        writeln!(file, "{line}")?;
        Ok(())
    }

    pub fn history(&self) -> Result<Vec<HistoryEvent>, RegistryError> {
        let path = self.history_path();
        if !path.exists() {
            return Ok(Vec::new());
        }
        let mut events = Vec::new();
        for line in fs::read_to_string(path)?.lines() {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            events.push(serde_json::from_str(trimmed)?);
        }
        Ok(events)
    }

    pub fn insert(&self, draft: &ArtifactDraft) -> Result<ArtifactManifest, RegistryError> {
        if draft.name.trim().is_empty() {
            return Err(RegistryError::Invalid(
                "artifact name must not be empty".into(),
            ));
        }
        if draft.mutation.trim().is_empty() {
            return Err(RegistryError::Invalid("mutation must not be empty".into()));
        }
        if draft.risk_tier > 4 {
            return Err(RegistryError::Invalid(format!(
                "risk_tier must be in 0..=4, got {}",
                draft.risk_tier
            )));
        }

        let artifact_id = draft_artifact_id(draft)?;
        let manifest_path = self.manifest_path(&artifact_id)?;
        let mut state = self.state()?;

        if manifest_path.exists() {
            if !state.artifacts.contains_key(&artifact_id) {
                let requires_human_approval = risk_tier_requires_human_approval(draft.risk_tier);
                state.artifacts.insert(
                    artifact_id.clone(),
                    ArtifactStateRecord {
                        status: ArtifactStatus::Candidate,
                        approval: if requires_human_approval {
                            ApprovalState::PendingHuman
                        } else {
                            ApprovalState::NotRequired
                        },
                        eval_report_sha256: None,
                        updated_at_unix: now_unix(),
                        reason: Some("backfilled state on insert".to_string()),
                    },
                );
                self.save_state(&state)?;
            }
            return self.get(&artifact_id);
        }

        let parent_payload = match draft.parent.as_deref() {
            Some(parent_id) => Some(self.load_payload(parent_id)?),
            None => None,
        };
        let diff = json_diff(parent_payload.as_ref(), &draft.payload);
        let payload_bytes = {
            let mut bytes = serde_json::to_vec_pretty(&draft.payload)?;
            bytes.push(b'\n');
            bytes
        };
        let payload_sha256 = sha256_hex(&payload_bytes);
        let requires_human_approval = risk_tier_requires_human_approval(draft.risk_tier);
        let manifest = ArtifactManifest {
            schema_version: draft.schema_version.clone(),
            artifact_id: artifact_id.clone(),
            kind: draft.kind,
            name: draft.name.clone(),
            parent: draft.parent.clone(),
            mutation: draft.mutation.clone(),
            risk_tier: draft.risk_tier,
            payload_sha256,
            diff,
            requires_human_approval,
            provenance: draft.provenance.clone(),
            notes: draft.notes.clone(),
            created_at_unix: now_unix(),
        };

        let dir = self.artifact_dir(&artifact_id)?;
        fs::create_dir_all(&dir)?;
        fs::write(dir.join("payload.json"), payload_bytes)?;
        let mut manifest_bytes = serde_json::to_vec_pretty(&manifest)?;
        manifest_bytes.push(b'\n');
        fs::write(&manifest_path, manifest_bytes)?;

        state.artifacts.insert(
            artifact_id.clone(),
            ArtifactStateRecord {
                status: ArtifactStatus::Candidate,
                approval: if requires_human_approval {
                    ApprovalState::PendingHuman
                } else {
                    ApprovalState::NotRequired
                },
                eval_report_sha256: None,
                updated_at_unix: now_unix(),
                reason: Some("inserted".to_string()),
            },
        );
        self.save_state(&state)?;
        self.append_history(HistoryEvent {
            at_unix: now_unix(),
            event: "inserted".to_string(),
            artifact_id: Some(artifact_id.clone()),
            key: None,
            detail: Some(format!(
                "{}:{} tier={}",
                draft.kind.as_str(),
                draft.name,
                draft.risk_tier
            )),
        })?;
        Ok(manifest)
    }

    pub fn get(&self, id: &str) -> Result<ArtifactManifest, RegistryError> {
        let path = self.manifest_path(id)?;
        if !path.exists() {
            return Err(RegistryError::NotFound(id.to_string()));
        }
        let bytes = fs::read(path)?;
        Ok(serde_json::from_slice(&bytes)?)
    }

    pub fn load_payload(&self, id: &str) -> Result<Value, RegistryError> {
        let path = self.payload_path(id)?;
        if !path.exists() {
            return Err(RegistryError::NotFound(id.to_string()));
        }
        let bytes = fs::read(path)?;
        Ok(serde_json::from_slice(&bytes)?)
    }

    pub fn list(&self) -> Result<Vec<ArtifactManifest>, RegistryError> {
        let artifacts_dir = self.root.join("artifacts");
        if !artifacts_dir.exists() {
            return Ok(Vec::new());
        }
        let mut manifests = Vec::new();
        for entry in fs::read_dir(artifacts_dir)? {
            let entry = entry?;
            let manifest_path = entry.path().join("manifest.json");
            if !manifest_path.exists() {
                continue;
            }
            let bytes = fs::read(manifest_path)?;
            let manifest: ArtifactManifest = serde_json::from_slice(&bytes)?;
            manifests.push(manifest);
        }
        manifests.sort_by(|a, b| {
            a.created_at_unix
                .cmp(&b.created_at_unix)
                .then_with(|| a.artifact_id.cmp(&b.artifact_id))
        });
        Ok(manifests)
    }

    fn state_record_for(
        &self,
        manifest: &ArtifactManifest,
        state: &RegistryState,
    ) -> ArtifactStateRecord {
        state
            .artifacts
            .get(&manifest.artifact_id)
            .cloned()
            .unwrap_or_else(|| ArtifactStateRecord {
                status: ArtifactStatus::Candidate,
                approval: if manifest.requires_human_approval {
                    ApprovalState::PendingHuman
                } else {
                    ApprovalState::NotRequired
                },
                eval_report_sha256: None,
                updated_at_unix: manifest.created_at_unix,
                reason: None,
            })
    }

    pub fn artifact_state(&self, id: &str) -> Result<ArtifactStateRecord, RegistryError> {
        let manifest = self.get(id)?;
        let state = self.state()?;
        Ok(self.state_record_for(&manifest, &state))
    }

    pub fn approve(&self, id: &str, by: &str) -> Result<(), RegistryError> {
        let _manifest = self.get(id)?;
        let mut state = self.state()?;
        let record = state
            .artifacts
            .get_mut(id)
            .ok_or_else(|| RegistryError::NotFound(id.to_string()))?;
        record.approval = ApprovalState::Approved;
        record.updated_at_unix = now_unix();
        record.reason = Some(format!("approved by {by}"));
        self.save_state(&state)?;
        self.append_history(HistoryEvent {
            at_unix: now_unix(),
            event: "approved".to_string(),
            artifact_id: Some(id.to_string()),
            key: None,
            detail: Some(format!("approved by {by}")),
        })
    }

    pub fn mark_shadow(
        &self,
        id: &str,
        eval_report_sha256: Option<String>,
        reason: Option<String>,
    ) -> Result<(), RegistryError> {
        let _manifest = self.get(id)?;
        let mut state = self.state()?;
        let record = state
            .artifacts
            .get_mut(id)
            .ok_or_else(|| RegistryError::NotFound(id.to_string()))?;
        record.status = ArtifactStatus::Shadow;
        if eval_report_sha256.is_some() {
            record.eval_report_sha256 = eval_report_sha256;
        }
        record.updated_at_unix = now_unix();
        record.reason = reason.clone();
        self.save_state(&state)?;
        self.append_history(HistoryEvent {
            at_unix: now_unix(),
            event: "shadow".to_string(),
            artifact_id: Some(id.to_string()),
            key: None,
            detail: reason,
        })
    }

    pub fn promote(
        &self,
        id: &str,
        eval_report_sha256: Option<String>,
        reason: Option<String>,
    ) -> Result<(), RegistryError> {
        let manifest = self.get(id)?;
        let mut state = self.state()?;
        let record = state
            .artifacts
            .get(id)
            .cloned()
            .ok_or_else(|| RegistryError::NotFound(id.to_string()))?;
        if manifest.requires_human_approval && record.approval != ApprovalState::Approved {
            return Err(RegistryError::HumanApprovalRequired(id.to_string()));
        }
        if matches!(
            record.status,
            ArtifactStatus::Rejected | ArtifactStatus::Quarantined
        ) {
            return Err(RegistryError::Invalid(format!(
                "cannot promote artifact in status {}",
                record.status.as_str()
            )));
        }

        let key = artifact_key(manifest.kind, &manifest.name);
        let pointer = state.active.entry(key.clone()).or_default();
        if pointer.current.as_deref() == Some(id) && record.status == ArtifactStatus::Active {
            return Ok(());
        }

        let old_current = pointer.current.clone();
        if let Some(old_id) = old_current.as_deref() {
            if let Some(old_record) = state.artifacts.get_mut(old_id) {
                if old_record.status == ArtifactStatus::Active {
                    old_record.status = ArtifactStatus::Superseded;
                    old_record.updated_at_unix = now_unix();
                }
            }
            if pointer.previous.last().map(String::as_str) != Some(old_id) {
                pointer.previous.push(old_id.to_string());
            }
        }
        pointer.current = Some(id.to_string());

        let new_record = state
            .artifacts
            .get_mut(id)
            .ok_or_else(|| RegistryError::NotFound(id.to_string()))?;
        new_record.status = ArtifactStatus::Active;
        if eval_report_sha256.is_some() {
            new_record.eval_report_sha256 = eval_report_sha256.clone();
        }
        new_record.updated_at_unix = now_unix();
        new_record.reason = reason.clone();

        self.save_state(&state)?;
        self.append_history(HistoryEvent {
            at_unix: now_unix(),
            event: "promoted".to_string(),
            artifact_id: Some(id.to_string()),
            key: Some(key),
            detail: Some(format!(
                "{} -> {}; {}",
                old_current.as_deref().unwrap_or("none"),
                id,
                reason.unwrap_or_default()
            )),
        })?;
        Ok(())
    }

    pub fn reject(&self, id: &str, reason: Option<String>) -> Result<(), RegistryError> {
        self.set_terminal_status(id, ArtifactStatus::Rejected, reason, "rejected", false)
    }

    pub fn quarantine(&self, id: &str, reason: Option<String>) -> Result<(), RegistryError> {
        self.set_terminal_status(id, ArtifactStatus::Quarantined, reason, "quarantined", true)
    }

    fn set_terminal_status(
        &self,
        id: &str,
        status: ArtifactStatus,
        reason: Option<String>,
        event: &str,
        reject_approval: bool,
    ) -> Result<(), RegistryError> {
        let _manifest = self.get(id)?;
        let mut state = self.state()?;
        let record = state
            .artifacts
            .get_mut(id)
            .ok_or_else(|| RegistryError::NotFound(id.to_string()))?;
        record.status = status;
        if reject_approval && record.approval == ApprovalState::PendingHuman {
            record.approval = ApprovalState::Rejected;
        }
        record.updated_at_unix = now_unix();
        record.reason = reason.clone();
        self.save_state(&state)?;
        self.append_history(HistoryEvent {
            at_unix: now_unix(),
            event: event.to_string(),
            artifact_id: Some(id.to_string()),
            key: None,
            detail: reason,
        })
    }

    pub fn rollback(&self, key: &str) -> Result<String, RegistryError> {
        let mut state = self.state()?;
        let pointer = state
            .active
            .get_mut(key)
            .ok_or_else(|| RegistryError::NoRollbackTarget(key.to_string()))?;
        let target = pointer
            .previous
            .pop()
            .ok_or_else(|| RegistryError::NoRollbackTarget(key.to_string()))?;
        let old = pointer.current.clone();
        pointer.current = Some(target.clone());

        if let Some(old_id) = old.as_deref() {
            if let Some(old_record) = state.artifacts.get_mut(old_id) {
                if old_record.status == ArtifactStatus::Active {
                    old_record.status = ArtifactStatus::RolledBack;
                    old_record.updated_at_unix = now_unix();
                }
            }
        }
        let target_record = state
            .artifacts
            .get_mut(&target)
            .ok_or_else(|| RegistryError::NotFound(target.clone()))?;
        target_record.status = ArtifactStatus::Active;
        target_record.updated_at_unix = now_unix();
        target_record.reason = Some(format!(
            "rolled back from {}",
            old.as_deref().unwrap_or("none")
        ));

        self.save_state(&state)?;
        self.append_history(HistoryEvent {
            at_unix: now_unix(),
            event: "rolled_back".to_string(),
            artifact_id: Some(target.clone()),
            key: Some(key.to_string()),
            detail: Some(format!(
                "{} -> {}",
                old.as_deref().unwrap_or("none"),
                target
            )),
        })?;
        Ok(target)
    }

    pub fn active(
        &self,
        kind: ArtifactKind,
        name: &str,
    ) -> Result<Option<ArtifactManifest>, RegistryError> {
        let key = artifact_key(kind, name);
        let state = self.state()?;
        let Some(pointer) = state.active.get(&key) else {
            return Ok(None);
        };
        let Some(id) = pointer.current.as_deref() else {
            return Ok(None);
        };
        Ok(Some(self.get(id)?))
    }

    pub fn active_map(&self) -> Result<BTreeMap<String, String>, RegistryError> {
        let state = self.state()?;
        let mut out = BTreeMap::new();
        for (key, pointer) in state.active {
            if let Some(current) = pointer.current {
                out.insert(key, current);
            }
        }
        Ok(out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn diff_reports_added_changed_removed() {
        let old = serde_json::json!({"a": 1, "b": 2});
        let new = serde_json::json!({"b": 3, "c": 4});
        let diff = json_diff(Some(&old), &new);
        assert_eq!(diff["added"]["c"], 4);
        assert_eq!(diff["removed"]["a"], 1);
        assert_eq!(diff["changed"]["b"]["old"], 2);
        assert_eq!(diff["changed"]["b"]["new"], 3);
    }

    #[test]
    fn artifact_id_is_stable_and_hex() {
        let draft = ArtifactDraft::new(
            ArtifactKind::MemoryNote,
            "note",
            "test",
            0,
            serde_json::json!({"x": 1}),
        );
        let a = draft_artifact_id(&draft).unwrap();
        let b = draft_artifact_id(&draft).unwrap();
        assert_eq!(a, b);
        assert!(a.starts_with("sha256:"));
        assert_eq!(a.len(), 7 + 64);
    }
}
