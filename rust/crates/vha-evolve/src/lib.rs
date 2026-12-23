//! `vha-evolve` — VHA 自进化 P0（E0 记忆 + E1 策略）。
//!
//! 约束：
//! - 只生成 E0 `memory_note` 与 E1 `strategy_config`；不生成/不执行技能代码；
//! - 所有候选必须先进入 `vha-registry`，经 `EvolutionGate` 裁决后才能 promote；
//! - `risk_tier >= 2` 永远需要人工批准（由 registry 再兜底）；
//! - 评测证据不足时只能 `shadow_only`，不能 `promote`。

pub mod episode;
pub mod gate;
pub mod propose;

use std::fmt;
use vha_registry::RegistryError;

#[derive(Debug)]
pub enum EvolveError {
    Io(std::io::Error),
    Json(serde_json::Error),
    Registry(RegistryError),
    Invalid(String),
}

impl fmt::Display for EvolveError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            EvolveError::Io(err) => write!(f, "io error: {err}"),
            EvolveError::Json(err) => write!(f, "json error: {err}"),
            EvolveError::Registry(err) => write!(f, "registry error: {err}"),
            EvolveError::Invalid(msg) => write!(f, "invalid input: {msg}"),
        }
    }
}

impl std::error::Error for EvolveError {}

impl From<std::io::Error> for EvolveError {
    fn from(value: std::io::Error) -> Self {
        EvolveError::Io(value)
    }
}

impl From<serde_json::Error> for EvolveError {
    fn from(value: serde_json::Error) -> Self {
        EvolveError::Json(value)
    }
}

impl From<RegistryError> for EvolveError {
    fn from(value: RegistryError) -> Self {
        EvolveError::Registry(value)
    }
}

pub type EvolveResult<T> = Result<T, EvolveError>;
