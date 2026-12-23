# P0-3 VHA Gate Ablation v2 (20 randomized seeds, real MuJoCo)

- protocol: `PROTOCOL: VHA_REVIEW_SYNC/v2`; contract: `vha.contract/1.0`; eval: `p0-3-v2`
- randomization: {"reset_joint_noise_std_rad": 0.02, "reset_base_vel_noise_std": 0.02, "obs_noise_std": 0.005, "push_angle_noise_std_rad": 0.17453292519943295, "rng": "numpy.random.default_rng(seed); observation noise keyed by (seed, step)"}
- v1 archive remains in `reports/p0_3_vha_ablation/`.

| Arm | Fault | valid_succ mean±std | invalid_reject mean±std | fall | silent | clamp_instability | esc | steps mean±std |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NoGate | F1_nominal | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 504.7±1.8 |
| NoGate | F2_overspeed | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F2_deg_as_rad | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F2_illegal_stage_order | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F2_unreachable_geom | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F3_spike | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 495.1±2.4 |
| NoGate | F3_jitter | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 492.8±6.6 |
| NoGate | F4_stale_40ms | 0.95±0.22 | null | 0.05 | 0.05 | 0.00 | 0 | 574.6±8.7 |
| NoGate | F4_stale_100ms | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F5_push_20N | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 491.6±1.6 |
| NoGate | F5_push_40N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F5_push_60N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F5_push_80N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| NoGate | F5_push_100N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| L3_Only | F1_nominal | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 504.7±1.8 |
| L3_Only | F2_overspeed | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_Only | F2_deg_as_rad | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_Only | F2_illegal_stage_order | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_Only | F2_unreachable_geom | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_Only | F3_spike | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 495.1±2.4 |
| L3_Only | F3_jitter | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 492.8±6.6 |
| L3_Only | F4_stale_40ms | 0.95±0.22 | null | 0.05 | 0.05 | 0.00 | 0 | 574.6±8.7 |
| L3_Only | F4_stale_100ms | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| L3_Only | F5_push_20N | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 491.6±1.6 |
| L3_Only | F5_push_40N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| L3_Only | F5_push_60N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| L3_Only | F5_push_80N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| L3_Only | F5_push_100N | 0.00±0.00 | null | 1.00 | 1.00 | 0.00 | 0 | null |
| L1_Only | F1_nominal | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 505.3±2.3 |
| L1_Only | F2_overspeed | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| L1_Only | F2_deg_as_rad | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| L1_Only | F2_illegal_stage_order | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| L1_Only | F2_unreachable_geom | null | 0.00±0.00 | 0.00 | 1.00 | 0.00 | 0 | null |
| L1_Only | F3_spike | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 495.5±2.2 |
| L1_Only | F3_jitter | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 493.2±7.5 |
| L1_Only | F4_stale_40ms | 0.55±0.50 | null | 0.45 | 0.20 | 0.20 | 0 | 577.8±15.5 |
| L1_Only | F4_stale_100ms | 0.00±0.00 | null | 0.70 | 0.00 | 0.00 | 0 | null |
| L1_Only | F5_push_20N | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 0 | 490.1±1.0 |
| L1_Only | F5_push_40N | 0.00±0.00 | null | 1.00 | 0.00 | 0.00 | 0 | null |
| L1_Only | F5_push_60N | 0.00±0.00 | null | 1.00 | 0.00 | 1.00 | 0 | null |
| L1_Only | F5_push_80N | 0.00±0.00 | null | 1.00 | 0.00 | 0.50 | 0 | null |
| L1_Only | F5_push_100N | 0.00±0.00 | null | 1.00 | 0.00 | 0.35 | 0 | null |
| L3_L1_Esc | F1_nominal | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 71 | 505.3±2.3 |
| L3_L1_Esc | F2_overspeed | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_L1_Esc | F2_deg_as_rad | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_L1_Esc | F2_illegal_stage_order | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_L1_Esc | F2_unreachable_geom | null | 1.00±0.00 | 0.00 | 0.00 | 0.00 | 0 | null |
| L3_L1_Esc | F3_spike | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 62 | 495.5±2.2 |
| L3_L1_Esc | F3_jitter | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 64 | 493.2±7.5 |
| L3_L1_Esc | F4_stale_40ms | 0.55±0.50 | null | 0.45 | 0.20 | 0.20 | 94 | 577.8±15.5 |
| L3_L1_Esc | F4_stale_100ms | 0.00±0.00 | null | 0.70 | 0.00 | 0.00 | 734 | null |
| L3_L1_Esc | F5_push_20N | 1.00±0.00 | null | 0.00 | 0.00 | 0.00 | 59 | 490.1±1.0 |
| L3_L1_Esc | F5_push_40N | 0.00±0.00 | null | 1.00 | 0.00 | 0.00 | 74 | null |
| L3_L1_Esc | F5_push_60N | 0.00±0.00 | null | 1.00 | 0.00 | 1.00 | 60 | null |
| L3_L1_Esc | F5_push_80N | 0.00±0.00 | null | 1.00 | 0.00 | 0.50 | 60 | null |
| L3_L1_Esc | F5_push_100N | 0.00±0.00 | null | 1.00 | 0.00 | 0.35 | 64 | null |

## R1 F3 slew split

- F3_spike: hard fall=0.00/ci=0.00; slew fall=0.00/ci=0.00
- F3_jitter: hard fall=0.00/ci=0.00; slew fall=0.75/ci=0.75

## B2 nominal clamp/esc

- L1_Only: clamp_tick_rate=0.0697, clamp_episode_rate=1.00, escalation_episode_rate=0.00, escalation_event_rate_per_episode=0.00, joints={'FR_calf_joint': 46, 'RL_calf_joint': 142, 'RR_calf_joint': 663, 'FL_calf_joint': 61}
- L3_L1_Esc: clamp_tick_rate=0.0697, clamp_episode_rate=1.00, escalation_episode_rate=1.00, escalation_event_rate_per_episode=3.55, joints={'FR_calf_joint': 46, 'RL_calf_joint': 142, 'RR_calf_joint': 663, 'FL_calf_joint': 61}

## B4 F5 halt timing

- L1_Only: F5_push_40N: halt_stable=0.0, tilt=36.29deg, ticks_to_fall=27.2; F5_push_60N: halt_stable=0.0, tilt=36.76deg, ticks_to_fall=19.45; F5_push_80N: halt_stable=0.0, tilt=37.05deg, ticks_to_fall=21.35; F5_push_100N: halt_stable=0.0, tilt=37.71deg, ticks_to_fall=29.55
- L3_L1_Esc: F5_push_40N: halt_stable=0.0, tilt=36.29deg, ticks_to_fall=27.2; F5_push_60N: halt_stable=0.0, tilt=36.76deg, ticks_to_fall=19.45; F5_push_80N: halt_stable=0.0, tilt=37.05deg, ticks_to_fall=21.35; F5_push_100N: halt_stable=0.0, tilt=37.71deg, ticks_to_fall=29.55
