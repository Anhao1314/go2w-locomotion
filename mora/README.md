# MoRA-Train shared layer

跨阶段实验系统层，非已验证通用具身智能系统。

| 职责 | 实现 |
| --- | --- |
| 任务契约 | [task.py](task.py), [types.py](types.py), [adapters/go2w.py](adapters/go2w.py) |
| 执行与策略 | [runtime.py](runtime.py), [planner.py](planner.py), [policy.py](policy.py) |
| 进度与记忆 | [progress.py](progress.py), [memory.py](memory.py) |
| 可观测性 | [observability](observability) |

设计和真实能力见 [MORA_TRAIN](../docs/MORA_TRAIN.md)、[MORA_RESEARCH](../docs/MORA_RESEARCH.md) 与 [测试](../tests/README.md)。保持 TaskAdapter 契约及冻结阶段的复现能力；不要将设计愿景当作已部署功能。
