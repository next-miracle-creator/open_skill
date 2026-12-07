# 公开资产、本机环境和参考入口

从 `open_skill` 根目录运行。项目长期交接的版本和目录见[多服务器运行手册](MULTISERVER.md)。本页固定已实际准备的原生资料、各参考仿真需要的依赖和入口。准备所需来源以 [sources.toml](../config/sources.toml) 与发布方许可为准。

## 数据、权重与快照

| 位置 | 内容 |
| --- | --- |
| `$DATASET_DIR/RoboCasa/demos/` | 柜门和冰箱的 pretrain、target、MimicGen 归档及索引。场景资源沿用 `$DATASET_DIR/RoboCasa/assets/v1.0.0/`。 |
| `$DATASET_DIR/ManiSkill-HAB/` | `SetTable/open/` 有 Fetch 原始轨迹和索引，`assets/data/` 有 ReplicaCAD、任务计划和复位数据。 |
| `$DATASET_DIR/LocoManiLab/demos/` | 两类仿真 Dex3 数据及独立实机冰箱记录。 |
| `$DATASET_DIR/NVIDIA-Kinova/open/` | 柜门和冰箱的发布轨迹。 |
| `checkpoints/` | `pi05_base`、`pi05-atomic65-35000`、Human300、SONIC、AMO，以及 G1 Inspire 的已下载元数据。工作站的 Human300 链接 Co-NaMa 的完整快照，其他机器可准备独立副本。 |
| `outputs/reference/robocasa_prepare/` | 之前的原始评测、诊断和准备记录。运行逻辑和结果索引分别由当前入口与[历史证据](REFERENCE_RESULTS.md)维护。 |

各来源 JSON 校验表的 `path` 相对于该 JSON 所在目录。Google 基座清单保持其原生对象键，`name` 以 `checkpoints/pi05_base/` 开头。旧混合下载清单原样保留在原始实验的 `preparation/` 记录内，里面的路径仅用于追溯。可在新服务器按清单的来源 revision 下载或同步已校验的资产。

## 运行命令

```bash
export DATASET_DIR="${DATASET_DIR:-/data0/dataset}"
```

进入各上游环境后可直接用 `python -m tools.<入口>`。已有工作站用 `tools/reference.sh` 启动。该脚本只选择解释器、SDK 和小量进程环境，模型、数据和结果仍通过命令行显式指定。工作站的环境默认在 `.venv/`，Fetch/G1 SDK 默认读取 `${XDG_CACHE_HOME:-$HOME/.cache}/conama-open-replay/`。已有兼容布局在不同路径时可用 `OPEN_SKILL_ENV_DIR`、`OPEN_REPLAY_SDK_DIR` 指定。命令可在相应模式后加 `--help` 查看。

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

配置固定的 ManiSkill-HAB、ManiSkill 和 SAPIEN `3.0.0b1`，并准备对应的场景资源。局部依赖准备后可用 `python -m tools.replay_fetch` 启动。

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

采用固定的 LocoManiLab 数据、场景 13、humanoid_benchmark 和 G1 后端，工作站回放用 MuJoCo 3.3.1、SciPy 1.15.3、SONIC v1_1。在自己的 SDK 树放置或链接 `checkpoints/g1-sonic/sonic/` 到源运行器所需的位置，AMO 诊断则用对应 `g1-amo/`。同一个可写场景缓存须串行使用；参考入口在对应的 SDK 缓存根上加锁。独立环境可通过固定的 `python -m tools.replay_g1` 与各自的可写场景资源运行。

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

用 OpenPI 环境运行 `python -m src.pi05 --params checkpoints/pi05_base/params --output <新结果路径>`，核对共享 80 维投影初始化。已有动作布局测试用 `python -m unittest discover -s test`。 `python -m src.actions` 输入原始 G1 轨迹根来核对 SONIC 布局；数据、动作和视角另有 `tools.check_open_demos`、`tools.check_shared_open_actions` 与 `tools.probe_pi05_open_observations`，参数使用各自的 `--help`。Fetch FK 的工具依赖 Co-NaMa 导入。本机复用运行产物及依赖时，注意选用与所核对试验一致的解释器和来源。
