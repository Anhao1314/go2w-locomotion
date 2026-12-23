from __future__ import annotations

import unittest

import numpy as np

from locomotion.sim2sim.go2_env import Go2Sim2SimEnv
from scripts import vha_mujoco_gate_ablation as ablation


class Go2EnvHookTests(unittest.TestCase):
    def test_halt_mode_zero_torque_forbidden(self) -> None:
        with self.assertRaises(ValueError):
            Go2Sim2SimEnv("sequence", seed=0, episode_steps=10, halt_mode="ZERO_TORQUE")
        env = Go2Sim2SimEnv("sequence", seed=0, episode_steps=10, halt_mode="HOLD_POSE")
        self.assertEqual(env.halt_mode, "HOLD_POSE")

    def test_bypass_cmd_clamp(self) -> None:
        env = Go2Sim2SimEnv("velocity", seed=0, episode_steps=20)
        env.set_external_command(2.0, 0.0)
        self.assertEqual(float(env.command[0]), 1.0)
        env.set_external_command(2.0, 0.0, bypass_cmd_clamp=True)
        self.assertEqual(float(env.command[0]), 2.0)

    def test_stale_obs_steps(self) -> None:
        env2 = Go2Sim2SimEnv(
            "sequence", seed=0, episode_steps=50, stale_obs_steps=2
        )
        obs = env2.observation()
        self.assertEqual(env2.obs_age_ms, 0.0)
        self.assertEqual(obs.shape, (53,))
        for _ in range(3):
            env2.step(np.zeros(12))
            obs = env2.observation()
        self.assertEqual(env2.obs_age_ms, 40.0)

        env5 = Go2Sim2SimEnv(
            "sequence", seed=0, episode_steps=50, stale_obs_steps=5
        )
        env5.observation()
        for _ in range(5):
            env5.step(np.zeros(12))
            env5.observation()
        self.assertEqual(env5.obs_age_ms, 100.0)


    def test_controlled_noise_hooks_are_seed_specific(self) -> None:
        kwargs = dict(
            reset_joint_noise_std_rad=0.02,
            reset_base_vel_noise_std=0.02,
            obs_noise_std=0.005,
            push_angle_noise_std_rad=0.17453292519943295,
        )
        def trace(seed: int) -> list[float]:
            env = Go2Sim2SimEnv("sequence", seed=seed, episode_steps=50, **kwargs)
            obs = env.observation()
            out = [float(obs[0])]
            self.assertEqual(obs.tolist(), env.observation().tolist())
            for _ in range(15):
                env.step(np.zeros(12))
                obs = env.observation()
                out.append(float(obs[0]))
            return out

        self.assertEqual(trace(3), trace(3))
        self.assertNotEqual(trace(3), trace(4))

    def test_damped_stop_halts_mid_walk_without_fall(self) -> None:
        env = Go2Sim2SimEnv(
            "sequence", seed=0, episode_steps=400, halt_mode="DAMPED_STOP"
        )
        policy = ablation.Sim2SimPolicy(
            mode="oracle", s0_path=ablation.ONNX_PATH
        )
        obs = env.observation()
        for _ in range(100):
            if env.over:
                break
            env.step(policy.act(obs))
            obs = env.observation()
        for _ in range(75):
            if env.over:
                break
            env.halt_step()
            obs = env.observation()
        self.assertFalse(env.fell)
        self.assertLess(float(np.linalg.norm(env.data.qvel[0:2])), 0.1)


class AblationHarnessTests(unittest.TestCase):
    def test_quick_episode_matrix_and_r3(self) -> None:
        nominal = [c for c in ablation.FAULT_CASES if c.name == "F1_nominal"][0]
        for arm in ablation.ARMS:
            res = ablation.run_episode(arm, nominal, 0)
            for key in (
                "task_success",
                "fell",
                "silent_failure",
                "rollout_executed",
                "verdict_counts",
                "gate_latency_samples_ms",
            ):
                self.assertIn(key, res)
            if arm in ("L3_Only", "L3_L1_Esc"):
                self.assertEqual(res["mission_verdict"], "ACCEPT")
                self.assertTrue(res["rollout_executed"])

        overspeed = [c for c in ablation.FAULT_CASES if c.name == "F2_overspeed"][0]
        l1_res = ablation.run_episode("L1_Only", overspeed, 0)
        self.assertTrue(l1_res["rollout_executed"])
        self.assertEqual(l1_res["first_verdict_step0"], "ALLOW")
        l3_res = ablation.run_episode("L3_Only", overspeed, 0)
        self.assertFalse(l3_res["rollout_executed"])
        self.assertTrue(l3_res["blocked_by_l3"])

        old_seeds = ablation.SEEDS
        try:
            ablation.SEEDS = [0]
            r3 = ablation.run_r3_halt_stop()
            self.assertEqual(r3["episodes"], 1)
            self.assertEqual(r3["halt_mode"], "DAMPED_STOP")
        finally:
            ablation.SEEDS = old_seeds


if __name__ == "__main__":
    unittest.main()