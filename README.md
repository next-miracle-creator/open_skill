# open_skill

Co-NaMa 的物理 OPEN 与 ManiBridge 开发仓库。这里采集开门示范，联合微调 π₀.₅，并用冻结策略的自主执行数据训练交接构型评分。两项工作可以独立开发和评测，最终接入 Co-NaMa 的 interactive ObjectNav。

目标是用**同一份冻结的 π₀.₅**，通过各本体的部署配置，在六款 Isaac 本体以及 Panther、Unitree G1 两台实机上完成 `OpenCabinet` 和 `OpenFridge`。ManiBridge 评估这份策略从候选构型接手指定门的表现。

## 开发入口

| 路径 | 用途 |
| --- | --- |
| `src/actions.py` | 原生命令布局、动作掩码与重建核对。 |
| `src/pi05.py` | 恢复官方 `pi05_base` 并核对共享 80 维动作投影与训练参数。 |
| `tools/` | RoboCasa 参照策略服务和闭环、Fetch 和 G1 源轨迹回放、数据及观测核对。 |
| `config/`、`test/` | 已核对的来源版本与动作协议测试。 |

公开示范沿用 `DATASET_DIR` 下的来源目录，通过验收的项目数据发布到 `DATASET_DIR/open_skill/`。准备好的权重放在 `checkpoints/`，各次运行写到 `outputs/<任务>/<run_id>/`。从仓库根目录运行 Python 命令，显式传入使用的数据、权重和输出路径。

目前已有源策略、源回放、动作核对与基座初始化。下一项实验是项目 Isaac 中的目标本体物理采集，随后是共同微调、闭环验收与 ManiBridge 的同门换位采集。

## 文档

| 文档 | 内容 |
| --- | --- |
| [仓库结构与职责](docs/ARCHITECTURE.md) | 代码边界、与主仓的分工、实际开发和验收顺序 |
| [多服务器运行与交付](docs/MULTISERVER.md) | RTX 8000 采集、A100 训练、冻结与跨机器发布，环境和存储预算 |
| [采集、共同训练和闭环测试](docs/DATA_AND_EVALUATION.md) | 两类门、六本体配置、动作与相机时钟、写盘、混合训练和冻结 |
| [ManiBridge 设计与验收](docs/MANI_BRIDGE.md) | 冻结策略的配对成败、连续域评分、多峰提案、对照及搜索评价 |
| [接回 Co-NaMa](docs/CONAMA_INTEGRATION.md) | 调用及回执、状态与观测、物理接入和 POMDP |
| [公开资产与参考运行](docs/REPRODUCIBILITY.md) | 软件与来源版本，本机命令以及在新机器重建参考部署的办法 |
| [历史证据](docs/REFERENCE_RESULTS.md) · [会话决策](docs/DECISIONS.md) | 已完成的源试验、失败、待验证项和设计演进 |
