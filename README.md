# open_skill

独立开发铰链柜门和冰箱门的 OPEN 技能，并用冻结策略的执行结果训练 ManiBridge 选择交接构型。目标是让 Fetch、Galaxea R1 Pro、Stretch SE3、Panther MH3 Pro 和 Unitree G1 + Dex3-1 共用一份 π₀.₅。独立开发无需检出 Co-NaMa。

## 新服务器快速开始

主环境的目标是与 Co-NaMa 主容器对齐 CUDA 基础，使用独立 OpenPI `uv` 环境。当前 Dockerfile 仍是已有 CUDA 12.2.2 配方，调整和目标机验证尚未实施。具体方案见 [Docker 开发环境](docs/DOCKER.md#主环境与-openpi-的确定方向)。

默认使用 Docker。宿主已配置 NVIDIA 驱动和 Container Toolkit 时，在仓库根设置两个路径，按服务器用途选择一套环境。已有镜像可跳过 build。

```bash
export REPO_DIR="$(pwd -P)"
export DATASET_DIR=/data0/dataset  # 换成本机已有的数据根
mkdir -p -m 2775 outputs
```

**RTX 采集机 · Isaac Sim 5.1**　确认接受 NVIDIA 许可后执行。

```bash
tools/docker_isaacsim.sh build
ACCEPT_EULA=Y tools/docker_isaacsim.sh run
```

**训练、推理和 ManiBridge · OpenPI**

```bash
tools/docker.sh build
tools/docker.sh run
```

进入容器后执行 `cd "$REPO_DIR"`。两个目录均按宿主原路径挂载，无需在宿主安装 Python。Isaac 容器使用 `/isaac-sim/python.sh`，OpenPI 容器使用 `python`。[启动 worker、连接客户端与重新进入容器](docs/DOCKER.md)

## 按任务准备资源

| 开发任务 | 本机需要什么 | 从哪里开始 |
| --- | --- | --- |
| RTX 采集 | [Isaac Sim 5.1](docs/DOCKER.md#isaac-sim-51)、一款物理本体、场景与相机配置 | 运行 `/isaac-sim/python.sh -m tools.preflight` 查看 USD 路径，再[配置并检查一条作业](docs/ISAAC_OPEN.md#从空数据根准备采集机) |
| A100 训练 | [示范数据](docs/MULTISERVER.md#项目采集数据)、π₀.₅ 基座、分词器、[OpenPI 环境](docs/DOCKER.md#openpi-训练与推理) | 先[读取一个训练窗口](docs/MULTISERVER.md#训练快照)，模型初始化入口为 `python -m src.pi05 --help` |
| 自主闭环 | 采集环境、[候选或冻结策略](docs/MULTISERVER.md#模型部署包)、本体推理回调 | 用 [`batch --policy`](docs/ISAAC_OPEN.md#分片和重试) 记录执行结果 |
| ManiBridge 离线 | [同门多起点的成败记录和选位前观测](docs/MULTISERVER.md#自主执行和交接记录) | 用 `python -m tools.eval_open summary outputs/handoff_open/run-a` 汇总已有运行，无需 Isaac 或基座 |

在 OpenPI 容器中按需准备公开资源。已有副本可直接使用。[资源位置与容量](docs/MULTISERVER.md#公开来源)

```bash
python -m tools.open_data sources --plan                           # 查看缺项，不下载
python -m tools.open_data sources --download pi05_base tokenizer   # 仅训练或模型开发需要
```

本体资产放在不进入 Git 的 `robots/`，场景和训练数据使用数据集目录。项目数据放在 `$DATASET_DIR/open_skill/`，权重放在 `checkpoints/`，运行结果写入 `outputs/<任务>/<run_id>/`。各机独立配置环境，源码修改直接生效。

当前仓库提供采集、数据处理和评测工具。实际物理场景、开门教师和本体驱动需要按部署准备。OpenPI 联合训练、真实策略推理回调和 ManiBridge 评分训练仍待开发。

## 文档

| 文档 | 内容 |
| --- | --- |
| [仓库结构与职责](docs/ARCHITECTURE.md) | 代码边界、与主仓的分工、实际开发和验收顺序 |
| [Docker 环境](docs/DOCKER.md) | 两套环境的构建、启动、挂载与调试 |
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
