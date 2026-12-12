# open_skill

独立开发铰链柜门和冰箱门的 OPEN 技能，并用冻结策略的执行结果训练 ManiBridge 选择交接构型。目标是让 Fetch、Galaxea R1 Pro、Stretch SE3、Panther MH3 Pro 和 Unitree G1 + Dex3-1 共用一份 π₀.₅。独立开发无需检出 Co-NaMa。

## 新服务器快速开始

### 1. 取得代码

在 Linux 上准备 Git、Python 3.11（含 venv 和 pip）。收到 `open_skill.bundle` 和 `SHA256SUMS` 后，在存放这两个文件的目录执行。已有 Git 工作树时直接进入仓库。

```bash
sha256sum -c SHA256SUMS
git clone -b main ./open_skill.bundle open_skill
cd open_skill
git rev-parse --short HEAD
```

### 2. 建立轻量环境

从仓库根运行。把数据根换成本机的绝对路径。可以先用空目录，已有数据卷则直接指向包含 `ROBOTS/`、`open_skill/` 等子目录的那一层。只读数据卷请先确认挂载成功。

```bash
export DATASET_DIR="$HOME/datasets"
mkdir -p "$DATASET_DIR" outputs checkpoints
python3.11 -m venv .venv/client
source .venv/client/bin/activate
python -m pip install -e '.[media,assets]'
python -m unittest discover -s test -v
```

**看到 `OK` 且没有跳过视频用例，就能开发采集客户端、数据读取和交接记录。** 测试只用临时合成数据，无需 GPU、Docker、权重或机器人资产。下次登录只需进入仓库，重新设置 `DATASET_DIR` 并激活同一环境。[缺少 Python 3.11 或服务器无法联网](docs/MULTISERVER.md#轻量环境的替代安装)

### 3. 只准备本机任务需要的资源

```bash
python -m tools.preflight
python -m tools.open_data sources --plan
```

第一条列出五款本体的 USD 路径和待验证项。第二条按来源估算缺少的文件和容量。两条命令都不下载文件。空数据根下出现 `present: false` 和非零 `need` 属正常情况。

| 本机任务 | 准备顺序 | 何时可以开始 |
| --- | --- | --- |
| RTX 采集 | [同步一套物理本体与场景，配置作业](docs/ISAAC_OPEN.md#从空数据根准备采集机) → [Isaac Sim 5.1](docs/DOCKER.md#isaac-sim-51) | 宿主运行 `python -m tools.preflight --job config/fetch-cabinet.toml`，无缺项后用 worker 的 `inspect` 核实初态 |
| A100 训练 | [领取示范快照](docs/MULTISERVER.md#项目采集数据) → [基座与分词器](docs/MULTISERVER.md#公开来源) → [OpenPI 环境](docs/DOCKER.md#openpi-训练与推理) | 快照通过 `tools.open_data verify` 可开发读取器。基座和 OpenPI 就绪后再做参数初始化 |
| 自主闭环 | 采集机的物理环境 + [候选或冻结部署包](docs/MULTISERVER.md#模型部署包) + 对应推理回调 | `python -m tools.export_pi05 verify checkpoints/open_candidate_a` 核对包与部署标识 |
| ManiBridge 离线 | [交接快照和选位前的公共观测](docs/MULTISERVER.md#自主执行和交接记录) | `python -m tools.eval_open verify "$DATASET_DIR/open_skill/handoff_open_v1"` 核对成败分母。只读记录无需 Isaac 或基座 |

有公开数据需求时才下载。以下任选一行，在轻量环境执行，需有 `curl` 及相应目录写权限。已有副本可[按目录同步并校验](docs/MULTISERVER.md#公开来源)。

```bash
python -m tools.open_data sources --download --hash tokenizer            # 约 4 MiB，可单独测试下载
python -m tools.open_data sources --download --hash locomanilab_dex3     # 约 143 MiB，G1 参考数据
python -m tools.open_data sources --download --hash pi05_base tokenizer  # 约 11.6 GiB，共享训练
```

## 仓库交付边界

Git 提供代码、环境配方、作业模板及下载清单。机器人和场景资产由采集端准备，项目快照放在 `$DATASET_DIR/open_skill/`，权重放在 `checkpoints/`，运行结果写入 `outputs/<任务>/<run_id>/`。各机本地重建 `.venv/`。[离线分发与多机交付](docs/MULTISERVER.md)

现有工具支持批次录制、回放、审核发布、数据取窗、已导出参数的打包与执行结果统计。物理教师和本体控制适配、OpenPI 混合训练和真实推理回调、ManiBridge 评分训练仍需开发。示例场景、已训练的目标策略和正式交接数据均未随代码提供。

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
