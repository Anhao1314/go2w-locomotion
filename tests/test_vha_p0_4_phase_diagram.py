import unittest

from scripts.vha_p0_4_phase_diagram import (
    CALF_MARGIN_RAD,
    ISAAC_JOINT_NAMES,
    compute_aligned_upper,
    make_limits_for_mode,
    load_joint_limits,
)


class TestP04PhaseDiagram(unittest.TestCase):
    def test_compute_aligned_upper_only_moves_calf_upper(self):
        model_lower, model_upper = load_joint_limits()
        f1_max = [float(u) - 0.10 for u in model_upper]
        aligned = compute_aligned_upper(model_upper, f1_max, margin_rad=CALF_MARGIN_RAD)
        for idx, name in enumerate(ISAAC_JOINT_NAMES):
            if name.endswith("_calf_joint"):
                self.assertAlmostEqual(aligned[idx], model_upper[idx], places=12)
                # f1_max + 0.02 is below model upper in this test -> clamp to model upper
            else:
                self.assertAlmostEqual(aligned[idx], model_upper[idx], places=12)

    def test_compute_aligned_upper_raises_calf_upper_when_env_exceeds_model(self):
        model_lower, model_upper = load_joint_limits()
        f1_max = [float(u) - 0.10 for u in model_upper]
        for idx, name in enumerate(ISAAC_JOINT_NAMES):
            if name.endswith("_calf_joint"):
                f1_max[idx] = float(model_upper[idx]) + 0.05
        aligned = compute_aligned_upper(model_upper, f1_max, margin_rad=CALF_MARGIN_RAD)
        calf = [i for i, n in enumerate(ISAAC_JOINT_NAMES) if n.endswith("_calf_joint")]
        for idx in calf:
            self.assertAlmostEqual(aligned[idx], f1_max[idx] + CALF_MARGIN_RAD, places=12)
        for idx, name in enumerate(ISAAC_JOINT_NAMES):
            if idx not in calf:
                self.assertAlmostEqual(aligned[idx], model_upper[idx], places=12)

    def test_mode_limits_difference(self):
        model_lower, model_upper = load_joint_limits()
        aligned_upper = list(model_upper)
        for idx, name in enumerate(ISAAC_JOINT_NAMES):
            if name.endswith("_calf_joint"):
                aligned_upper[idx] = float(model_upper[idx]) + 0.1
        model_limits = make_limits_for_mode(
            "hard_clip_go2_model",
            model_lower=model_lower,
            model_upper=model_upper,
            aligned_lower=model_lower,
            aligned_upper=aligned_upper,
        )
        aligned_limits = make_limits_for_mode(
            "hard_clip_env_aligned",
            model_lower=model_lower,
            model_upper=model_upper,
            aligned_lower=model_lower,
            aligned_upper=aligned_upper,
        )
        slew_limits = make_limits_for_mode(
            "slew_rate_clip_0.70",
            model_lower=model_lower,
            model_upper=model_upper,
            aligned_lower=model_lower,
            aligned_upper=aligned_upper,
        )
        self.assertEqual(model_limits.clamp_max_delta_rad, None)
        self.assertEqual(aligned_limits.clamp_max_delta_rad, None)
        self.assertAlmostEqual(slew_limits.clamp_max_delta_rad, 0.70)
        self.assertNotEqual(model_limits.joint_upper, aligned_limits.joint_upper)
        self.assertEqual(model_limits.joint_upper, slew_limits.joint_upper)


if __name__ == "__main__":
    unittest.main()
