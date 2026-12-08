# Verification map

从仓库根目录：

```bash
python -m unittest discover -s tests -p 'test_*.py'
python scripts/eval_protocol.py --verify
```

| 验证范围 | 代表测试 |
| --- | --- |
| Go2 指标及协议 | [test_locomotion_metrics.py](test_locomotion_metrics.py), [test_eval_protocol.py](test_eval_protocol.py), [test_dataset_recorder.py](test_dataset_recorder.py) |
| 迁移 | [test_sim2sim_go2_env.py](test_sim2sim_go2_env.py), [test_sim2sim_policy_export.py](test_sim2sim_policy_export.py), [test_sim2sim_stage_logic.py](test_sim2sim_stage_logic.py) |
| ROS 2 | [test_ros2_bridge_core.py](test_ros2_bridge_core.py), [test_ros2_bridge_adapter.py](test_ros2_bridge_adapter.py) |
| MoRA | [test_mora_runtime.py](test_mora_runtime.py), [test_mora_memory.py](test_mora_memory.py), [test_mora_progress.py](test_mora_progress.py) |
| Phase-1 | [test_navigation_integrity.py](test_navigation_integrity.py), [test_low_level_controller.py](test_low_level_controller.py), [test_dagger.py](test_dagger.py) |
| C++ / Python 绑定 | [test_cpp_binding.py](test_cpp_binding.py), [C++ tests](../cpp/tests) |
| VLA | [test_vla_expert.py](test_vla_expert.py) |

完整检查以 [CI](../.github/workflows/ci.yml) 为准。CI 不含完整 Isaac 训练；测试守卫与跳过项应如实记录。工程测试不能证明学习策略性能。
