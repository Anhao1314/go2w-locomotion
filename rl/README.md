# Phase-1 Go2W navigation — frozen

历史轮足导航适配器，当前 Go2 关节级毕设代码位于 [locomotion](../locomotion/README.md)。

| 职责 | 入口 |
| --- | --- |
| 环境与地形 | [go2w_env.py](go2w_env.py), [terrain.py](terrain.py) |
| 分层控制 | [high_level_env_wrapper.py](high_level_env_wrapper.py), [low_level_controller.py](low_level_controller.py), [cpp_s0_controller.py](cpp_s0_controller.py) |
| 训练与评估 | [train.py](train.py), [eval.py](eval.py), [experiment_io.py](experiment_io.py) |
| 监控 | [monitor.py](monitor.py), [webpanel.py](webpanel.py) |

[历史报告](../docs/PHASE1_REPORT.md) · [复现](../docs/USAGE.md) · [冻结契约](../docs/ARCHITECTURE.md#仓库布局契约)

仅为复现及证据核查维护；新 Go2 研究不得混入本区域。
