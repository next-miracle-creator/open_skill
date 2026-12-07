# Co-NaMa Manipulation

Co-NaMa 的操作开发仓库。这里开发从物理开门示范、共同微调 π₀.₅、目标本体闭环验收到 ManiBridge 连续交接构型评分的完整链路。模块可以用独立场景训练和测试，最终接回 Co-NaMa 的 interactive ObjectNav。

**交付目标**是同一份冻结的 π₀.₅，经各本体的部署配置，在六款 Isaac 本体和 Panther、Unitree G1 两台实机上完成 `OpenCabinet` 与 `OpenFridge`。ManiBridge 使用这份策略的自主操作结果，学习在选位前已经取得的证据下，哪个可交付构型更容易打开指定门。

| 文档 | 用途 |
| --- | --- |
| [仓库结构与职责](docs/ARCHITECTURE.md) | 划定两仓归属、说明代码和大资产怎样组织，规定开发与验收依赖。 |
| [数据、共同训练与 ManiBridge 评测](docs/DATA_AND_EVALUATION.md) | 定义示范、独立部署、桥接标签以及训练与实验的时点。 |
| [接回 Co-NaMa](docs/CONAMA_INTEGRATION.md) | 说明一次 `OPEN(O8)` 如何连接真实配置、技能和搜索端点。 |
| [复用清单与运行方法](docs/REPRODUCIBILITY.md) | 现有资产怎么复用，源回放、动作审计与基座初始化怎么运行。 |
| [两条会话的决策记录](docs/DECISIONS.md) | 记录原方案、最终边界、证据适用范围和待验证决定。 |

## 已可运行的入口

- `benchmarks/robocasa/run.sh` 运行原生 PandaOmron 的 RoboCasa 参照策略服务及闭环客户端。
- `benchmarks/replay.sh` 使用已有环境运行 Fetch 或 G1 Dex3 的源示范物理回放。
- `conama_manipulation.policy.action_chunks` 校验原生命令和时间、动作坐标掩码。
- `conama_manipulation.policy.openpi_init` 恢复官方 `pi05_base` 并检查共享 80 维动作投影与训练参数范围。
- `tools/` 中保留数据抽查、跨本体动作核对和基座观测前向工具。

本次迁入了已经有来源依据的工具、配置和小型证据。项目 Isaac 的物理采集 worker、正式混合训练、共享权重导出和 ManiBridge 模型仍处于开发范围。权重、视频、数据和原生仿真资产按外部路径加载，当前工作站可复用已有 `.robocasa-prepare`。
