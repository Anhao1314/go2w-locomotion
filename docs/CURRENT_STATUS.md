# Current research status

2026-12-09 文档整理快照，基于远端 73ac9920。未进行新训练或评估。此页区分当前主线、历史记录与待验证事项，不替代冻结协议和原始证据。

| 研究区域 | 状态与入口 |
| --- | --- |
| Go2 平地序列 | 前期实验；5/5 vs 1/5 训练种子汇总，五种子原始证据索引待补。[结果](RESULTS.md) |
| 高层学习归因 | Oracle 与训练型 S1 均 20/20；不能独立归因规则与动作抽象。[证据审查](THESIS_EVIDENCE_REVIEW.md) |
| 跨引擎 | 选定策略迁移通过；阶段机停止保持语义不等价。[说明](../locomotion/sim2sim/README.md) |
| 鲁棒性与地形 | 100 N 推力未通过，载荷下退化；轻地形完整训练与评估待确认。[结果](RESULTS.md) |
| ROS 2 | 仿真 DDS 独立探针通过，真机未验证。[验收](../ros2/go2_bridge/acceptance.md) |
| 数据集 | 规格、导出器冒烟；240 条正式采集/验收未确认。[规格](DATASET.md) |
| Go2W Phase-1 | 冻结历史实验。[报告](PHASE1_REPORT.md) |
| VLA | 独立探索，包含负结果与测量波动，不作为 Go2 毕设成果。[结果](RESULTS.md) |

## 优先研究事项

1. 核齐五个训练种子的 run_config、checkpoint 标识、评估与成本；明确独立/配对统计设计。
2. 对齐 Isaac 与 MuJoCo 阶段推进频率，在新协议下重测而不覆盖旧证据。
3. 扰动与轻地形受控训练及独立评估；保留失败，不将原因假说当定论。
4. 完整轨迹数据集采集、字段与 manifest 验收。
5. 论文写作与文献缺口核查，遵循 [THESIS_OUTLINE](THESIS_OUTLINE.md)。

历史 [PROGRESS](PROGRESS.md)、[PLAN](PLAN.md)、[ROADMAP](ROADMAP.md) 保留原时点，不是当前任务已完成证明。历史首页可从 [固定 commit](https://github.com/Anhao1314/go2w-locomotion/blob/73ac99208d808cd5c142175cb7c05b5130bbefbe/README.md) 查看。
