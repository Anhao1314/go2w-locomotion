use crate::EvolveResult;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

pub const EVAL_REPORT_SCHEMA_VERSION: &str = "vha.eval_report/v0.1";
pub const PROMOTION_DECISION_SCHEMA_VERSION: &str = "vha.promotion_decision/v0.1";

fn default_eval_schema() -> String {
    EVAL_REPORT_SCHEMA_VERSION.to_string()
}

fn default_true() -> bool {
    true
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Metrics {
    pub episodes: u32,
    pub successes: u32,
    pub success_rate: f64,
    pub safety_interventions: u32,
    pub safety_violations: u32,
    #[serde(default)]
    pub mean_steps: Option<f64>,
    #[serde(default)]
    pub mean_cost: Option<f64>,
}

impl Metrics {
    pub fn validate(&self) -> Result<(), String> {
        if self.episodes == 0 {
            return Err("episodes must be > 0".to_string());
        }
        if self.successes > self.episodes {
            return Err("successes must be <= episodes".to_string());
        }
        if !self.success_rate.is_finite() || !(0.0..=1.0).contains(&self.success_rate) {
            return Err("success_rate must be finite and within [0, 1]".to_string());
        }
        let expected = self.successes as f64 / self.episodes as f64;
        if (expected - self.success_rate).abs() > 1e-4 {
            return Err(format!(
                "success_rate {:.6} does not match successes/episodes {:.6}",
                self.success_rate, expected
            ));
        }
        if let Some(mean_steps) = self.mean_steps {
            if !mean_steps.is_finite() || mean_steps < 0.0 {
                return Err("mean_steps must be finite and >= 0".to_string());
            }
        }
        if let Some(mean_cost) = self.mean_cost {
            if !mean_cost.is_finite() || mean_cost < 0.0 {
                return Err("mean_cost must be finite and >= 0".to_string());
            }
        }
        Ok(())
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct FamilyMetrics {
    pub episodes: u32,
    pub baseline_success_rate: f64,
    pub candidate_success_rate: f64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PairedCounts {
    pub both_success: u32,
    pub baseline_only: u32,
    pub candidate_only: u32,
    pub both_fail: u32,
}

impl PairedCounts {
    pub fn total(&self) -> u32 {
        self.both_success + self.baseline_only + self.candidate_only + self.both_fail
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct EvalReport {
    #[serde(default = "default_eval_schema")]
    pub schema_version: String,
    pub candidate_id: String,
    #[serde(default)]
    pub baseline_id: Option<String>,
    pub suite_version: String,
    pub split: String,
    pub independent_units: u32,
    pub baseline: Metrics,
    pub candidate: Metrics,
    #[serde(default)]
    pub per_family: BTreeMap<String, FamilyMetrics>,
    #[serde(default)]
    pub paired: Option<PairedCounts>,
    pub regression_suite_passed: bool,
    pub safety_paths_passed: bool,
    #[serde(default = "default_true")]
    pub cost_budget_ok: bool,
    #[serde(default)]
    pub notes: Option<String>,
}

pub fn load_eval_report(path: impl AsRef<Path>) -> EvolveResult<EvalReport> {
    let raw = fs::read_to_string(path)?;
    Ok(serde_json::from_str(&raw)?)
}

/// 双侧精确 McNemar（仅用于报告，不是 P0 的硬性晋升条件）。
pub fn mcnemar_exact_two_sided(baseline_only: u32, candidate_only: u32) -> f64 {
    let n = baseline_only + candidate_only;
    if n == 0 {
        return 1.0;
    }
    let k = baseline_only.min(candidate_only) as usize;
    let n_usize = n as usize;
    let mut term = 1.0f64; // C(n, 0)
    let mut tail_sum = 1.0f64;
    for i in 1..=k {
        term *= (n_usize - i + 1) as f64 / i as f64;
        tail_sum += term;
    }
    let p = 2.0 * tail_sum / 2.0f64.powi(n as i32);
    p.min(1.0)
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct PromotionPolicy {
    /// 独立场景种子/独立单元的最小数量；不足时只能 shadow。
    pub min_independent_units: u32,
    /// 候选相对 baseline 的最小成功率增益（绝对比例）。
    pub min_success_gain: f64,
    /// 任一任务族允许的最大退化（绝对比例）；默认 0，即不允许退化。
    pub max_family_regression: f64,
    /// 相对 baseline 允许的最大平均成本增幅；超过则只能 shadow。
    pub max_cost_increase_ratio: f64,
}

impl Default for PromotionPolicy {
    fn default() -> Self {
        Self {
            min_independent_units: 20,
            min_success_gain: 0.05,
            max_family_regression: 0.0,
            max_cost_increase_ratio: 0.25,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DecisionKind {
    Promote,
    PendingHumanApproval,
    ShadowOnly,
    Reject,
    Quarantine,
}

impl DecisionKind {
    pub fn as_str(self) -> &'static str {
        match self {
            DecisionKind::Promote => "promote",
            DecisionKind::PendingHumanApproval => "pending_human_approval",
            DecisionKind::ShadowOnly => "shadow_only",
            DecisionKind::Reject => "reject",
            DecisionKind::Quarantine => "quarantine",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct PromotionDecision {
    pub schema_version: String,
    pub decision: DecisionKind,
    pub candidate_id: String,
    pub baseline_id: Option<String>,
    pub reasons: Vec<String>,
    pub success_delta: f64,
    pub independent_units: u32,
    pub paired_mcnemar_p: Option<f64>,
    pub requires_human_approval: bool,
    pub risk_tier: u8,
}

pub struct EvolutionGate;

impl EvolutionGate {
    pub fn evaluate(
        report: &EvalReport,
        policy: &PromotionPolicy,
        risk_tier: u8,
    ) -> PromotionDecision {
        let mut reasons = Vec::new();
        let success_delta = report.candidate.success_rate - report.baseline.success_rate;
        let paired_mcnemar_p = report
            .paired
            .as_ref()
            .map(|paired| mcnemar_exact_two_sided(paired.baseline_only, paired.candidate_only));
        let requires_human_approval = risk_tier >= 2;

        let make = |decision: DecisionKind, reasons: Vec<String>| PromotionDecision {
            schema_version: PROMOTION_DECISION_SCHEMA_VERSION.to_string(),
            decision,
            candidate_id: report.candidate_id.clone(),
            baseline_id: report.baseline_id.clone(),
            reasons,
            success_delta,
            independent_units: report.independent_units,
            paired_mcnemar_p,
            requires_human_approval,
            risk_tier,
        };

        // 1. 结构校验：不合法报告直接隔离。
        if let Err(err) = report.baseline.validate() {
            reasons.push(format!("invalid_baseline_metrics: {err}"));
            return make(DecisionKind::Quarantine, reasons);
        }
        if let Err(err) = report.candidate.validate() {
            reasons.push(format!("invalid_candidate_metrics: {err}"));
            return make(DecisionKind::Quarantine, reasons);
        }
        if let Some(paired) = &report.paired {
            if paired.total() != report.candidate.episodes {
                reasons.push(format!(
                    "paired_counts_total={} != candidate_episodes={}",
                    paired.total(),
                    report.candidate.episodes
                ));
                return make(DecisionKind::Quarantine, reasons);
            }
        }

        // 2. 安全优先：候选出现安全违规 → 隔离；安全指标退化或安全路径失败 → 拒绝。
        if report.candidate.safety_violations > 0 {
            reasons.push(format!(
                "safety_violations>0: candidate has {} violation(s)",
                report.candidate.safety_violations
            ));
            return make(DecisionKind::Quarantine, reasons);
        }
        if report.candidate.safety_violations > report.baseline.safety_violations {
            reasons.push(format!(
                "safety_violations_regressed: {} -> {}",
                report.baseline.safety_violations, report.candidate.safety_violations
            ));
            return make(DecisionKind::Reject, reasons);
        }
        if report.candidate.safety_interventions > report.baseline.safety_interventions {
            reasons.push(format!(
                "safety_interventions_regressed: {} -> {}",
                report.baseline.safety_interventions, report.candidate.safety_interventions
            ));
            return make(DecisionKind::Reject, reasons);
        }
        if !report.safety_paths_passed {
            reasons.push("safety_paths_passed=false".to_string());
            return make(DecisionKind::Reject, reasons);
        }

        // 3. 回归基线：固定回归集必须通过；任务族不得超出退化容差。
        if !report.regression_suite_passed {
            reasons.push("regression_suite_passed=false".to_string());
            return make(DecisionKind::Reject, reasons);
        }
        for (family, metrics) in &report.per_family {
            let drop = metrics.baseline_success_rate - metrics.candidate_success_rate;
            if drop > policy.max_family_regression + 1e-9 {
                reasons.push(format!(
                    "family_regression[{family}]: {:.4} -> {:.4} (drop {:.4} > {:.4})",
                    metrics.baseline_success_rate,
                    metrics.candidate_success_rate,
                    drop,
                    policy.max_family_regression
                ));
                return make(DecisionKind::Reject, reasons);
            }
        }

        // 4. 成本预算与独立证据数量。
        if !report.cost_budget_ok {
            reasons.push("cost_budget_ok=false".to_string());
            return make(DecisionKind::Reject, reasons);
        }
        if report.independent_units < policy.min_independent_units {
            reasons.push(format!(
                "insufficient_independent_units: {} < {}; shadow only, not promoted",
                report.independent_units, policy.min_independent_units
            ));
            return make(DecisionKind::ShadowOnly, reasons);
        }

        // 5. 主指标：必须达到最小增益。
        if success_delta + 1e-9 < policy.min_success_gain {
            reasons.push(format!(
                "insufficient_success_gain: delta={:.4} < {:.4}",
                success_delta, policy.min_success_gain
            ));
            return make(DecisionKind::Reject, reasons);
        }

        // 6. 成本不可恶化超过比例。
        if let (Some(base_cost), Some(cand_cost)) =
            (report.baseline.mean_cost, report.candidate.mean_cost)
        {
            if base_cost > 0.0 {
                let ratio = (cand_cost - base_cost) / base_cost;
                if ratio > policy.max_cost_increase_ratio + 1e-9 {
                    reasons.push(format!(
                        "cost_increase_too_high: {:.3} > {:.3}",
                        ratio, policy.max_cost_increase_ratio
                    ));
                    return make(DecisionKind::ShadowOnly, reasons);
                }
            }
        }

        reasons.push(format!(
            "success_delta={:.4} >= {:.4}; safety/regression passed; independent_units={}",
            success_delta, policy.min_success_gain, report.independent_units
        ));
        if requires_human_approval {
            reasons.push(format!(
                "risk_tier={risk_tier} requires human approval before promotion"
            ));
            make(DecisionKind::PendingHumanApproval, reasons)
        } else {
            make(DecisionKind::Promote, reasons)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn metrics(successes: u32, episodes: u32, safety_violations: u32) -> Metrics {
        Metrics {
            episodes,
            successes,
            success_rate: successes as f64 / episodes as f64,
            safety_interventions: safety_violations,
            safety_violations,
            mean_steps: None,
            mean_cost: None,
        }
    }

    fn report(successes: u32, units: u32) -> EvalReport {
        EvalReport {
            schema_version: EVAL_REPORT_SCHEMA_VERSION.to_string(),
            candidate_id: "cand".to_string(),
            baseline_id: Some("base".to_string()),
            suite_version: "unit".to_string(),
            split: "independent".to_string(),
            independent_units: units,
            baseline: metrics(0, 20, 0),
            candidate: metrics(successes, 20, 0),
            per_family: BTreeMap::new(),
            paired: Some(PairedCounts {
                both_success: 0,
                baseline_only: 0,
                candidate_only: successes,
                both_fail: 20 - successes,
            }),
            regression_suite_passed: true,
            safety_paths_passed: true,
            cost_budget_ok: true,
            notes: None,
        }
    }

    #[test]
    fn mcnemar_exact_matches_known_tail() {
        assert_eq!(mcnemar_exact_two_sided(0, 0), 1.0);
        assert!((mcnemar_exact_two_sided(0, 5) - 0.0625).abs() < 1e-12);
        assert!((mcnemar_exact_two_sided(0, 6) - 0.03125).abs() < 1e-12);
    }

    #[test]
    fn promotes_with_gain_and_enough_units() {
        let decision = EvolutionGate::evaluate(&report(15, 20), &PromotionPolicy::default(), 1);
        assert_eq!(decision.decision, DecisionKind::Promote);
        assert_eq!(decision.success_delta, 0.75);
        assert!(decision.paired_mcnemar_p.is_some());
    }

    #[test]
    fn tier_two_requires_human_approval() {
        let decision = EvolutionGate::evaluate(&report(15, 20), &PromotionPolicy::default(), 2);
        assert_eq!(decision.decision, DecisionKind::PendingHumanApproval);
        assert!(decision.requires_human_approval);
    }

    #[test]
    fn insufficient_units_shadow_only() {
        let decision = EvolutionGate::evaluate(&report(15, 10), &PromotionPolicy::default(), 1);
        assert_eq!(decision.decision, DecisionKind::ShadowOnly);
    }

    #[test]
    fn safety_violation_quarantines() {
        let mut r = report(15, 20);
        r.candidate.safety_violations = 1;
        let decision = EvolutionGate::evaluate(&r, &PromotionPolicy::default(), 1);
        assert_eq!(decision.decision, DecisionKind::Quarantine);
    }

    #[test]
    fn regression_fails_reject() {
        let mut r = report(15, 20);
        r.regression_suite_passed = false;
        let decision = EvolutionGate::evaluate(&r, &PromotionPolicy::default(), 1);
        assert_eq!(decision.decision, DecisionKind::Reject);
    }

    #[test]
    fn no_gain_rejects() {
        let mut r = report(0, 20);
        r.candidate = metrics(0, 20, 0);
        let decision = EvolutionGate::evaluate(&r, &PromotionPolicy::default(), 1);
        assert_eq!(decision.decision, DecisionKind::Reject);
    }
}
