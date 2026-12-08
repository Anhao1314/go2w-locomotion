# AGENTS.md — Research and engineering guidelines

本仓库研究分层具身控制的有效性与边界，而非为分层架构寻找证明。

## 任务与分区

- 先核对实际分支、工作区、实验协议、代码与证据。当前入口：[README](README.md)、[文档导航](docs/README.md)、[论文证据审查](docs/THESIS_EVIDENCE_REVIEW.md)。
- 当前 Go2 毕设代码在 [locomotion](locomotion/README.md)；[mora](mora/README.md) 是跨阶段系统层；[rl](rl/README.md)、[cpp](cpp/README.md)、Go2W 模型与对应脚本属 Phase-1 冻结区，仅为复现及证据核查维护。[布局契约](docs/ARCHITECTURE.md#仓库布局契约) 保持有效。
- VLA 是独立研究线，不混入 Go2 结果；ROS 2 仿真 DDS 验收不等同真机部署。
- 不擅自移动模块、改 import、生成资产路径或测试入口。新任务以最小有判别力的实验为先。

## 证据纪律

- [EXPERIMENT_DESIGN](docs/EXPERIMENT_DESIGN.md) 是冻结协议。新判据、种子、阈值、训练预算或环境变更必须先记录版本与偏差，不追溯改写旧实验。
- [RESULTS](docs/RESULTS.md) 是结果汇总，结合 [THESIS_EVIDENCE_REVIEW](docs/THESIS_EVIDENCE_REVIEW.md) 的限制使用；冲突时回查原始证据，不择取有利数字。
- reports、data、media 为证据区；保留原始结果、失败、中断、证据 manifest 与历史工件。新 run 新目录；不得覆盖旧结果或为展示删除失败。
- 区分训练种子与评估回合、独立与配对统计、预训练与增量成本、模拟器与真机。跨引擎停止保持差异必须明确，不能将几何泛化写成复杂地形泛化。
- 区分计划、冒烟、完整实验、工程 CI 与科学结论。不得虚构测试或以测试数量替代研究效力。

## 开发与验收

遵守 [环境说明](locomotion/README.md)、[测试索引](tests/README.md) 与 [CI](.github/workflows/ci.yml)。从根目录运行协议自检和相关单测；必要时运行类型检查与 C++ 构建测试。Isaac 专用依赖需独立环境及正确的 Kit 导入顺序。

未经明确授权不启动长时 GPU 训练、批量下载、付费任务或真机控制；不读取或提交密钥及私有运行资料。保留现有本地改动；禁止强推与历史改写。交付报告注明基线、修改、验证、失败与未验证事项。文档整理不等同源码重构或新研究结果。
