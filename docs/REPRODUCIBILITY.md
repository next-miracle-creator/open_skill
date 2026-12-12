# 公开资产、本机环境和参考入口

独立检出 `open_skill` 后，从仓库根目录运行。先按所选任务准备环境和外部文件，命令接收实际路径。数据、权重与 SDK 都可从固定发布版本获取。 [来源版本](../config/sources.toml) · [容器配方](DOCKER.md) · [跨机交付](MULTISERVER.md)

## 按任务准备输入

| 任务 | 代码和环境 | 最少需要的外部输入 | 入口及状态 |
| --- | --- | --- | --- |
| 检查 Fetch 源动作 | Python 3.11 与本仓的 `fetch-check` 依赖 | ManiSkill-HAB 的 `fridge.h5`、`fridge.json`，以及匹配的 Fetch URDF | [动作检查命令](#独立检查-fetch-源动作)，可直接运行 |
| 复跑公开物理示范 | 对应来源的 RoboCasa／MuJoCo、ManiSkill-HAB／SAPIEN 或 LocoManiLab 环境 | 所选任务的公开数据、源资产和复位条件。仅策略推理或身体解码需要对应权重 | [参考入口](#运行命令)，按来源分别准备 |
| 启动 π₀.₅ 参考服务 | 本仓 OpenPI 环境 | 一个完整 checkpoint 的 `params/` 和 `assets/`，以及可读取的 tokenizer 缓存或上游下载 | `python -m tools.reference.serve_robocasa --policy atomic65 --checkpoint <目录>` |
| 采集项目 Isaac 物理 OPEN | 本仓 Isaac Sim 5.1 worker 和采集客户端 | 可动机器人和门的 USD、命令或教师、相机和终局配置 | [启动和资产准备](ISAAC_OPEN.md) |
| 共同微调与交接评分 | 本仓 OpenPI 环境和对应训练实现 | 共同微调用 `pi05_base` 和合格示范。交接评分用冻结策略在多起点的自主执行数据 | 初始化与动作工具可运行，正式混合训练和评分训练待实现 |

### 最小的 Isaac 开门作业

一个局部场景可以只放地面、机器人和一扇柜门或冰箱门。作业引用一个具备动力学和碰撞的本体 USD，以及一个具备把手碰撞与活动铰链的门资产。准备资产目录时连同 USD 引用的网格、碰撞层和纹理一起转运，保持包内相对路径。可以在共享数据盘引用完整本体包，例如本机 `$DATASET_DIR/ROBOTS/imported/fetch_physics/` 是一个 Fetch 候选目录。物理资产是否适用由实际接触确认。

作业给出**门扇与铰链、机器人起点、工作手与 TCP、控制协议、部署相机和开门判据**。独立 worker 负责复位、执行、取图和读取门终态，采集客户端负责动作来源、视频编码和轨迹写盘。同一套作业格式可覆盖两类门和各机器人配置。完整搜索、地图和系统场景在接入实验中按接口加入。 [worker 与作业格式](ISAAC_OPEN.md) · [采集与验收设计](OPEN_DATA_COLLECTION.md)

### 独立检查 Fetch 源动作

在普通 Python 环境中运行。将 `DATASET_DIR` 指向实际挂载的数据根，`FETCH_URDF` 指向与源轨迹匹配的本体 URDF。下面的例子使用共享资产目录中的 Fetch 版本。该命令按记录的本体状态重建末端几何，检查命令布局并导出动作。物理重放另见下方的 ManiSkill-HAB 入口。

```bash
python3.11 -m venv .venv/fetch-check
.venv/fetch-check/bin/python -m pip install -e '.[fetch-check]'
FETCH_URDF="$DATASET_DIR/ROBOTS/imported/fetch_physics/robot.prepared.urdf"
.venv/fetch-check/bin/python -m tools.reference.check_shared_open_actions \
  --fetch-data "$DATASET_DIR/ManiSkill-HAB/SetTable/open" \
  --fetch-urdf "$FETCH_URDF" --fetch-episodes 1 2 \
  --output outputs/reference/fetch-action-check
```

## 数据、权重与快照

| 位置 | 内容 |
| --- | --- |
| `$DATASET_DIR/RoboCasa/demos/` | 人工 pretrain 柜门和冰箱、人工 target 柜门、两类门的 MimicGen 归档及索引。场景资源沿用 `$DATASET_DIR/RoboCasa/assets/v1.0.0/`。 |
| `$DATASET_DIR/ManiSkill-HAB/` | `SetTable/open/` 有 Fetch 原始轨迹和索引，`assets/data/` 有 ReplicaCAD、任务计划和复位数据。 |
| `$DATASET_DIR/LocoManiLab/demos/` | 两类仿真 Dex3 数据及独立实机冰箱记录。 |
| `$DATASET_DIR/NVIDIA-Kinova/open/` | 柜门和冰箱的发布轨迹。 |
| `checkpoints/` | `pi05_base`、`pi05-atomic65-35000`、Human300、SONIC、AMO，以及 G1 Inspire 的已下载元数据。本机 Human300 已在本仓目录中以硬链接保存，作为冻结快照读取。新机器按所选任务准备对应快照即可。 |
| `outputs/reference/robocasa_prepare/` | 之前的原始评测、诊断和准备记录。运行逻辑和结果索引分别由当前入口与[历史证据](REFERENCE_RESULTS.md)维护。 |

Git 中 `config/manifests/` 提供可直接下载的清单。各来源 JSON 校验表的 `path` 相对于数据卷中原发布清单所在目录。`python -m tools.open_data sources --manifests` 列出当前配置的清单路径。Google 基座清单保持其原生对象键，`name` 以 `checkpoints/pi05_base/` 开头。旧混合下载清单保留在历史 `preparation/` 记录内。 [换机同步与下载](MULTISERVER.md#公开来源)

## 运行命令

```bash
export DATASET_DIR="${DATASET_DIR:-/data0/dataset}"
```

进入各上游环境后可直接用 `python -m tools.reference.<入口>`。已有工作站用 `tools/reference.sh` 启动。该脚本只选择解释器、SDK 和小量进程环境，模型、数据和结果仍通过命令行显式指定。工作站的环境默认在 `.venv/`，Fetch/G1 SDK 默认读取 `${XDG_CACHE_HOME:-$HOME/.cache}/conama-open-replay/`。已有兼容布局在不同路径时可用 `OPEN_SKILL_ENV_DIR`、`OPEN_REPLAY_SDK_DIR` 指定。命令可在相应模式后加 `--help` 查看。

### RoboCasa / PandaOmron

在两个终端分别启动策略服务和客户端，独立试验时按任务重启服务。可将下面的权重替换为 Human300 并调整 `--policy human300`。参考源环境用原生 20 Hz 逻辑时钟、50 步动作块、每次执行前 5 步，环境可等待下一次推理。实际动作、门部件、步数与超时来自原生裁判。服务校验 checkpoint 的归一化文件，并可用本地 PaliGemma tokenizer。

```bash
tools/reference.sh serve --policy atomic65 \
  --checkpoint checkpoints/pi05-atomic65-35000 --port 18765
# 在第二个终端执行。每次使用新的输出路径。
tools/reference.sh robocasa --task OpenCabinet --split pretrain \
  --seed 4 --port 18765 --output outputs/robocasa/cabinet-seed4
tools/reference.sh robocasa --task OpenFridge --split target \
  --seed 0 --port 18765 --output outputs/robocasa/fridge-seed0
```

源码重建使用 RoboCasa v1.0、固定版 robosuite 和 RoboCasa OpenPI fork。OpenPI 用 Python 3.11 和固定提交的 `uv.lock`。可以在 OpenPI 源目录按下例创建环境，`env_dir` 用运行仓库下的绝对路径。配套视频和消息依赖保留在 RoboCasa 执行环境或其独立 `client-deps/`。RoboCasa v1.0、MuJoCo 3.3.1、NumPy 2.2.5、SciPy 1.15.3 的源仿真环境与 JAX 服务分开。对 RoboCasa 资源沿用上游目录要求，在项目工作站从共享资源链接 `textures`、`objects`、`generative_textures` 和所需 fixtures。

```bash
# 在 open_skill 根目录中执行，先按 sources.toml 准备对应源码。
env_dir="$(pwd -P)/.venv"
openpi_src="$env_dir/sources/openpi-ca4c6d710db75e276bc7c866a57bd7e4aee5b6e8"
(
  cd "$openpi_src"
  GIT_LFS_SKIP_SMUDGE=1 UV_PROJECT_ENVIRONMENT="$env_dir/openpi" \
    uv sync --frozen --no-dev --python 3.11
)
uv pip install --python "$env_dir/openpi/bin/python" pytest==8.3.5
```

该 OpenPI fork 导入其 RoboCasa 数据辅助模块。源码环境能同时满足这部分导入时可直接运行；在工作站的分离环境中，`.venv/policy-data/robocasa/` 只链接固定 RoboCasa 的 `macros.py` 和 `utils/{dataset_registry.py,dataset_registry_utils.py,groot_utils}`，用空的 `__init__.py` 与默认宏配置构成数据模块。PaliGemma tokenizer 的本地缓存通过 `OPENPI_DATA_HOME` 指定，缓存目录内的模型文件使用实际文件。锁定版 LeRobot 的 revision 与包声明版本可能产生依赖检查警告，参考工作站以原生部署实测记录为准。 [RoboCasa 安装](https://github.com/robocasa/robocasa/tree/v1.0) · [固定 OpenPI fork](https://github.com/robocasa-benchmark/openpi/tree/ca4c6d710db75e276bc7c866a57bd7e4aee5b6e8)

### Fetch / ManiSkill-HAB

配置固定的 ManiSkill-HAB、ManiSkill 和 SAPIEN `3.0.0b1`，并准备对应的场景资源。局部依赖准备后可用 `python -m tools.reference.replay_fetch` 启动。

```bash
export MS_ASSET_DIR="$DATASET_DIR/ManiSkill-HAB/assets/data"
scene="$MS_ASSET_DIR/scene_datasets/replica_cad_dataset/rearrange"
tools/reference.sh fetch --data "$DATASET_DIR/ManiSkill-HAB/SetTable/open" \
  --task-plans "$scene/task_plans/set_table/open/train/fridge.json" \
  --spawn-data "$scene/spawn_data/set_table/open/train/spawn_data.pt" \
  --episode 1 --output outputs/replay/fetch-fridge-ep1
```

已核对的原生任务使用稳定场景 ID、门实例、初始状态和把手位置，初始化列表的序号可能改变。已有生成的共享命令可通过 `--shared-commands` 做对照。独立部署参考按已固定的软件版本和原生 GPU 物理路径重放。[ManiSkill-HAB](https://arth-shukla.github.io/mshab/)

### Unitree G1 / LocoManiLab

采用固定的 LocoManiLab 数据、场景 13、humanoid_benchmark 和 G1 后端，工作站回放用 MuJoCo 3.3.1、SciPy 1.15.3、SONIC v1_1。在自己的 SDK 树放置或链接 `checkpoints/g1-sonic/sonic/` 到源运行器所需的位置，AMO 诊断则用对应 `g1-amo/`。同一个可写场景缓存须串行使用；参考入口在对应的 SDK 缓存根上加锁。独立环境可通过固定的 `python -m tools.reference.replay_g1` 与各自的可写场景资源运行。

```bash
sdk_dir="${OPEN_REPLAY_SDK_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/conama-open-replay}"
backend="$sdk_dir/sources/g1_backend-25d262a56a6f034e679c0f4bc6be63585233ad20"
tools/reference.sh g1 --data "$DATASET_DIR/LocoManiLab/demos/g1-dex3-scene13" \
  --task IThorKitchenOpenFridge --episode 1 --sonic-chunks native80 \
  --policy-config "$backend/checkpoints/sonic/v1_1/g1/policy.yaml" \
  --output outputs/replay/g1-fridge-ep1
```

柜门使用 `g1-dex3-cabinet-scene13` 与 `IThorKitchenOpenCabinet`，示例 episode 为 0。两类分别记录结果。公开数据缺逐轨迹复位文件，源重放以声明的固定场景和 seed 解释。`packed32` 是动作分组比较，当前共享训练候选为 `native80`。 [LocoManiLab](https://locomanilab.github.io/) · [humanoid_benchmark](https://github.com/LocoManiLab/humanoid_benchmark) · [G1 控制端](https://github.com/LocoManiLab/g1_backend)

### π₀.₅ 输入和动作工具

用 OpenPI 环境运行 `python -m src.pi05 --params checkpoints/pi05_base/params --output <新结果路径>`，核对共享 80 维投影初始化。已有动作布局测试用 `python -m unittest discover -s test`。`python -m src.actions` 输入原始 G1 轨迹根来核对 SONIC 布局。数据、动作和视角另有 `tools.reference.check_open_demos`、`tools.reference.check_shared_open_actions` 与 `tools.reference.probe_pi05_open_observations`，参数使用各自的 `--help`。Fetch 与 G1 动作检查可以分别提供各自的数据参数。G1 几何检查在原生 SDK 环境中执行。
