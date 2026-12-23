use serde_json::json;
use std::fs;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};
use vha_registry::{
    artifact_key, ApprovalState, ArtifactDraft, ArtifactKind, ArtifactStatus, ArtifactStore,
    RegistryError,
};

fn temp_store() -> ArtifactStore {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let root: PathBuf =
        std::env::temp_dir().join(format!("vha-registry-test-{}-{nanos}", std::process::id()));
    ArtifactStore::open(&root).unwrap()
}

fn cleanup(store: &ArtifactStore) {
    let _ = fs::remove_dir_all(store.root());
}

fn draft(name: &str, risk_tier: u8, payload: serde_json::Value) -> ArtifactDraft {
    let mut d = ArtifactDraft::new(
        ArtifactKind::StrategyConfig,
        name,
        "test_mutation",
        risk_tier,
        payload,
    );
    d.provenance
        .insert("source".to_string(), "unit-test".to_string());
    d
}

#[test]
fn insert_is_content_addressed_and_idempotent() {
    let store = temp_store();
    let d = draft("agent.strategy", 1, json!({"rules": []}));

    let first = store.insert(&d).unwrap();
    let second = store.insert(&d).unwrap();
    assert_eq!(first.artifact_id, second.artifact_id);
    assert_eq!(first.payload_sha256, second.payload_sha256);
    assert_eq!(store.list().unwrap().len(), 1);
    assert_eq!(
        store.artifact_state(&first.artifact_id).unwrap().status,
        ArtifactStatus::Candidate
    );
    assert_eq!(
        store.get(&first.artifact_id).unwrap().name,
        "agent.strategy"
    );

    cleanup(&store);
}

#[test]
fn promotion_requires_approval_for_high_risk() {
    let store = temp_store();
    let d = draft(
        "agent.strategy",
        2,
        json!({"rules": [{"action": "replan"}]}),
    );
    let manifest = store.insert(&d).unwrap();
    assert!(manifest.requires_human_approval);
    assert_eq!(
        store
            .artifact_state(&manifest.artifact_id)
            .unwrap()
            .approval,
        ApprovalState::PendingHuman
    );

    let err = store
        .promote(&manifest.artifact_id, None, Some("try auto".to_string()))
        .unwrap_err();
    assert!(matches!(err, RegistryError::HumanApprovalRequired(_)));

    store.approve(&manifest.artifact_id, "tester").unwrap();
    store
        .promote(&manifest.artifact_id, None, Some("approved".to_string()))
        .unwrap();
    assert_eq!(
        store
            .active(ArtifactKind::StrategyConfig, "agent.strategy")
            .unwrap()
            .unwrap()
            .artifact_id,
        manifest.artifact_id
    );

    cleanup(&store);
}

#[test]
fn promote_and_rollback_restore_previous_artifact() {
    let store = temp_store();
    let v1 = store
        .insert(&draft("agent.strategy", 1, json!({"rules": [1]})))
        .unwrap();
    let v2 = store
        .insert(&draft("agent.strategy", 1, json!({"rules": [1, 2]})))
        .unwrap();
    let key = artifact_key(ArtifactKind::StrategyConfig, "agent.strategy");

    store
        .promote(&v1.artifact_id, Some("eval-v1".to_string()), None)
        .unwrap();
    store
        .promote(&v2.artifact_id, Some("eval-v2".to_string()), None)
        .unwrap();
    assert_eq!(
        store.active_map().unwrap().get(&key).unwrap(),
        &v2.artifact_id
    );
    assert_eq!(
        store.artifact_state(&v1.artifact_id).unwrap().status,
        ArtifactStatus::Superseded
    );

    let restored = store.rollback(&key).unwrap();
    assert_eq!(restored, v1.artifact_id);
    assert_eq!(
        store.active_map().unwrap().get(&key).unwrap(),
        &v1.artifact_id
    );
    assert_eq!(
        store.artifact_state(&v2.artifact_id).unwrap().status,
        ArtifactStatus::RolledBack
    );
    assert_eq!(
        store.artifact_state(&v1.artifact_id).unwrap().status,
        ArtifactStatus::Active
    );
    assert!(store
        .history()
        .unwrap()
        .iter()
        .any(|e| e.event == "rolled_back"));

    cleanup(&store);
}

#[test]
fn rejected_artifact_cannot_be_promoted() {
    let store = temp_store();
    let manifest = store
        .insert(&draft("agent.strategy", 0, json!({"rules": []})))
        .unwrap();
    store
        .reject(&manifest.artifact_id, Some("bad".to_string()))
        .unwrap();
    let err = store
        .promote(&manifest.artifact_id, None, None)
        .unwrap_err();
    assert!(matches!(err, RegistryError::Invalid(_)));

    cleanup(&store);
}

#[test]
fn parent_diff_is_recorded() {
    let store = temp_store();
    let parent = store
        .insert(&draft("agent.strategy", 1, json!({"rules": [], "a": 1})))
        .unwrap();
    let mut child_draft = draft("agent.strategy", 1, json!({"rules": [{"x": 1}], "a": 1}));
    child_draft.parent = Some(parent.artifact_id.clone());
    let child = store.insert(&child_draft).unwrap();
    assert_eq!(child.parent.as_deref(), Some(parent.artifact_id.as_str()));
    assert!(child.diff.get("changed").is_some());
    assert_eq!(child.diff["changed"]["rules"]["new"][0]["x"], 1);

    cleanup(&store);
}
