# Rust workspace（VHA 自进化 P0）

本目录是 VHA 重写计划中 **Rust 控制面**的第一批落地代码，当前只包含自进化 P0，不包含 L1/L0 实时控制、C++ ABI 或 LLM Agent Runtime。

| crate | 作用 | 测试 |
| --- | --- | --- |
| [`vha-registry`](crates/vha-registry) | 内容寻址的不可变 artifact 存储 + active/审批/回滚状态机 | 2 单测 + 5 集成测试 |
| [`vha-evolve`](crates/vha-evolve) | Episode 失败挖掘、E0/E1 候选提案、Evolution Gate、`vha-evolve` CLI | 11 单测 |

## 快速命令

```bash
# 在仓库根目录运行
cargo test --manifest-path rust/Cargo.toml --workspace
cargo build --manifest-path rust/Cargo.toml --workspace

# CLI 帮助
./rust/target/debug/vha-evolve help

# 只做失败挖掘（真实证据先经 scripts/vha_evolve_adapter.py 转换）
./rust/target/debug/vha-evolve mine \
  --episodes rust/crates/vha-evolve/tests/fixtures/reference_episodes.json
```

完整设计、数据契约、Gate 默认策略与 P0 验收见 [`docs/EVOLUTION_P0.md`](../docs/EVOLUTION_P0.md)。

## P0 边界

- 只生成/管理 **E0 `memory_note`** 与 **E1 `strategy_config`**；
- 不生成可执行技能代码，不修改 L1/L0 安全核，不运行在线学习；
- `risk_tier >= 2` 的 artifact 必须人工 `approve`，registry 会拒绝未批准的 `promote`；
- 参考评测器 [`scripts/vha_evolve_reference_eval.py`](../scripts/vha_evolve_reference_eval.py) 运行在**合成 fixture** 上，只验证机制，不是机器人实验证据；
- active pointer 目前是契约与审计对象，尚未接入 MuJoCo/Isaac 或 `vha-agent` 执行环——那是 P1 的工作。