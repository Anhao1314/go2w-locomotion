# P0-3 VHA Gate Ablation (20 seeds, real MuJoCo)

- contract: `vha.contract/1.0`; eval protocol: `p0-3-v1`; unit: `L-Eval`
- seeds: 0–19; episodes: 1120; sweep elapsed: 229.7s
- Evidence: `evaluation.json`, `manifest.json`, `gate_trace_sample.jsonl`

## Main matrix (`task_success_rate` / `rollout_fall_rate` / `silent_failure_rate`)

| Fault | NoGate | L3_Only | L1_Only | L3_L1_Esc |
| --- | --- | --- | --- | --- |
| F1_nominal | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 |
| F2_overspeed | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 |
| F2_deg_as_rad | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 |
| F2_illegal_stage_order | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 |
| F2_unreachable_geom | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 | 0.00 / 0.00 / 1.00 | 1.00 / 0.00 / 0.00 |
| F3_spike | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 |
| F3_jitter | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 |
| F4_stale_40ms | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 1.00 |
| F4_stale_100ms | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 1.00 | 0.00 / 0.00 / 0.00 | 0.00 / 0.00 / 0.00 |
| F5_push_20N | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 | 1.00 / 0.00 / 0.00 |
| F5_push_40N | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 0.00 | 0.00 / 1.00 / 0.00 |
| F5_push_60N | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 0.00 | 0.00 / 1.00 / 0.00 |
| F5_push_80N | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 0.00 | 0.00 / 1.00 / 0.00 |
| F5_push_100N | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 1.00 | 0.00 / 1.00 / 0.00 | 0.00 / 1.00 / 0.00 |

## R1 clamp compare

- F3 hard_clip clamp_instability_rate=0.00, slew_rate_clip(0.70)=0.50, delta=+0.50
- F4_stale_40ms context: hard=1.00, slew=1.00

## R2 velocity blind spot

- L1_Only F2_overspeed: step0 verdicts={'ALLOW': 20}, confirmed=True

## R3 halt stop

- DAMPED_STOP, pre_halt_steps=100: 20/20 = 1.00; pre_speed=0.536 m/s, final_speed=0.0019 m/s
