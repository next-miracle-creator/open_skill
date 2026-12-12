# open_skill

独立开发指定铰链门的物理 OPEN 技能和 ManiBridge。五款机器人使用各自的相机、手和控制器，共同微调一份 π₀.₅。操作模型冻结后，ManiBridge 比较同一扇门不同交接构型的开门率。Co-NaMa 通过[系统接口](docs/CONAMA_INTEGRATION.md)接入，独立开发无需检出主仓。

本期仿真覆盖 Fetch、Galaxea R1 Pro、Stretch SE3、Panther MH3 Pro、Unitree G1 + Dex3-1。后续实机为 Panther 和 G1。任务为 `OpenCabinet` 和 `OpenFridge`，Galbot One Golf 暂缓。

## 在新服务器开始

从仓库根执行。以下检查只需 Python 3.11、NumPy 和本地视频编码器。可用已有环境，或在干净工作树使用下面的命令。Docker 环境由本仓的两份配方提供，按任务挂载宿主路径。

```bash
cd /path/to/open_skill
export DATASET_DIR=/path/to/datasets
python3.11 -m venv .venv/client
source .venv/client/bin/activate
python -m pip install -e '.[media,assets]'
python -m tools.preflight
python -m unittest discover -s test
```

`tools.preflight` 列出五款本体的候选资产与缺口。指定 `--job` 才按选定作业检查本地文件、FFmpeg 和输出权限。模板中的场景和相机需按实际物理资产配置。单元测试用临时合成数据，不加载 Isaac、JAX 或正式权重。

| 我要做什么 | 入口 | 当前边界 |
| --- | --- | --- |
| 准备数据和基座 | [换机下载与校验](docs/MULTISERVER.md#公开来源) · `tools.open_data sources` | 上游清单随 Git 交付。机器人和场景 USD 单独挂载 |
| 在 RTX 上采集 | [作业、批次与回放](docs/ISAAC_OPEN.md) · `src.isaac_worker`、`tools.isaac_open` | 提供物理进程、控制回调、采集与重放。真实夹持教师和本体驱动仍需接入 |
| 在训练机读取 | [训练输入与版本](docs/MULTISERVER.md#训练快照) · `tools.open_data`、`src.dataset` | 支持审核发布、跨分片检查、取窗和掩码。源数据混合及 OpenPI 优化循环待开发 |
| 打包和验收策略 | [部署交付](docs/MULTISERVER.md#模型部署包) · `tools.export_pi05`、`tools.eval_open` | 打包已有推理参数、校验、汇总和冻结。训练后端导出参数及实际推理回调待开发 |
| 开发 ManiBridge | [交接数据](docs/MULTISERVER.md#自主执行和交接记录) · `src.bridge`、`tools.eval_open` | 可发布含成败的交接记录。独立评分模型及同门选位实验待开发 |
| 复跑上游对照 | [参考环境](docs/REPRODUCIBILITY.md) · `tools/reference.sh`、`tools/reference/` | 各自使用来源 SDK，不要求其他服务器安装 |

项目数据发布到 `$DATASET_DIR/open_skill/`，权重放在 `checkpoints/`，各次运行独立写入 `outputs/<任务>/<run_id>/`。不要同步本机的 `.venv/`。从头分发代码、配置资产及并行分工见[多服务器运行与交付](docs/MULTISERVER.md)。

## 文档

| 文档 | 内容 |
| --- | --- |
| [仓库结构与职责](docs/ARCHITECTURE.md) | 代码边界、与主仓的分工、实际开发和验收顺序 |
| [Docker 环境](docs/DOCKER.md) | 独立 Isaac Sim 5.1 和 OpenPI 环境配方，按需同路径挂载 |
| [Isaac OPEN 执行与资源](docs/ISAAC_OPEN.md) | worker、机器人资产、任务配置、采集和原生命令回放 |
| [多服务器运行与交付](docs/MULTISERVER.md) | RTX 8000 采集、A100 训练、冻结与跨机器发布，环境和存储预算 |
| [采集、共同训练和闭环测试](docs/DATA_AND_EVALUATION.md) | 两类门、五款本体配置、动作与相机时钟、写盘、混合训练和冻结 |
| [共享 π₀.₅ 核心与任务相关构型](docs/POLICY_CORE.md) | 跨本体研究的控制变量、开门时真正相关的身体部分，以及共享核心的实验设计 |
| [物理 OPEN 技能的定义、来源与验收](docs/OPEN_SKILL.md) | MoMa-LLM 等系统的技能实现、目标绑定、三类执行证据、联合训练与 ManiBridge 的边界 |
| [Unitree G1 + Dex3 开门](docs/G1_DEX3_OPEN.md) | 确定的实机手型、源数据与动态本体、物理增广、混合训练和验收 |
| [跨本体 OPEN 仿真采集与开源资源](docs/OPEN_DATA_COLLECTION.md) | 五款本体的共享门任务、逐本体采集、配对与自然布局、增广及开源复用 |
| [ManiBridge 设计与验收](docs/MANI_BRIDGE.md) | 冻结策略的配对成败、连续域评分、多峰提案、对照及搜索评价 |
| [接回 Co-NaMa](docs/CONAMA_INTEGRATION.md) | 调用及回执、状态与观测、物理接入和 POMDP |
| [公开资产与参考运行](docs/REPRODUCIBILITY.md) | 软件与来源版本，本机命令以及在新机器重建参考部署的办法 |
| [历史证据](docs/REFERENCE_RESULTS.md) · [会话决策](docs/DECISIONS.md) | 已完成的源试验、失败、待验证项和设计演进 |
