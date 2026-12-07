# 资产清单与运行方法

## 存储位置

在仓库根目录运行下列示例。`DATASET_DIR` 沿用 Co-NaMa 的习惯，工作站使用 `/data0/dataset`。代码、数据和模型可以分开挂载。同一次运行的进程与容器使用一致的路径。

| 工作站上的位置 | 内容 |
| --- | --- |
| `$DATASET_DIR/RoboCasa/demos/` | 柜门、冰箱的 `pretrain/`、`target/`、MimicGen 归档与源清单；环境资产仍在 `RoboCasa/assets/`。 |
| `$DATASET_DIR/ManiSkill-HAB/` | `SetTable/open/` 保存 Fetch 的原始轨迹和索引；`assets/` 保存配套场景、任务计划、复位参数和下载校验信息。 |
| `$DATASET_DIR/LocoManiLab/demos/` | 场景 13 两类 Dex3 示例及第三方实机冰箱记录，保留每套数据原有的 `meta/`、`data/`、`videos/`。 |
| `$DATASET_DIR/NVIDIA-Kinova/` | 两类开门数据及其下载清单。 |
| `$DATASET_DIR/open_skill/` | 本项目发布的训练和评测数据。通过验收后按版本整理，例如 `isaac_open_v1/`、`handoff_open_v1/`。 |
| `checkpoints/` | 官方 `pi05_base`、RoboCasa Atomic65、SONIC、AMO 与 G1 Inspire 的已下载归一化资料。Human300 直接链接现有 Co-NaMa 快照。模型、归一化参数与部署配置按实际版本使用。 |
| `outputs/` | 每次运行使用独立目录。原始运行和日志在对应任务目录，历史实验的完整输出在 `reference/robocasa_prepare/`。 |

来源修订见 [sources.toml](../config/sources.toml)。源下载清单保留原始相对路径和校验值。历史清单里混有数据与权重时，可在原工作站用旧目录下的兼容链接核对，也可以从清单中的源地址重新准备。未纳入 Git 的本机环境、SDK 和下载缓存仍可用于复现。详见 [原工作站操作记录](../../.robocasa-prepare/OPERATION.md)。

RTX 8000 采集机先把原始示范写到 `outputs/isaac_open/<run_id>/`，验收后发布数据快照。A100 训练机读取选定快照与基座，写入 `outputs/pi05/<run_id>/`。闭环验收选定的冻结模型可放到 `checkpoints/<模型版本>/`，由评测和 ManiBridge 显式选择。运行记录随各自输出保存，至少记下代码提交、输入版本、实际部署配置和评测结果。项目沿用来源项目已有的代码、数据和模型读写方式。[OpenPI](https://github.com/Physical-Intelligence/openpi) · [LeRobot 数据格式](https://huggingface.co/docs/lerobot/lerobot-dataset-v3) · [RoboCasa](https://github.com/robocasa/robocasa)

## 运行已有参考实验

使用对应的仿真或 OpenPI 环境运行下列命令。新服务器根据固定版本准备各自环境与原生资源。已有工作站的环境可按历史操作记录复用。实际运行给每次试验新路径，避免混用输出。

```bash
export DATASET_DIR="${DATASET_DIR:-/data0/dataset}"
```

### RoboCasa 参照策略

在 RoboCasa OpenPI 服务端环境运行第一条命令。在 RoboCasa v1.0 客户端环境运行后两条命令。原生场景资源按照 RoboCasa 的目录要求准备。两个环境使用相同端口，严格比较时每个任务单独重启服务。

```bash
JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false \
  python -m tools.serve_robocasa --policy atomic65 \
  --checkpoint checkpoints/pi05-atomic65-35000 --port 18765

MUJOCO_GL=egl python -m tools.evaluate_robocasa --task OpenCabinet --split pretrain \
  --seed 4 --port 18765 --output outputs/robocasa/cabinet-seed4
MUJOCO_GL=egl python -m tools.evaluate_robocasa --task OpenFridge --split target \
  --seed 0 --port 18765 --output outputs/robocasa/fridge-seed0
```

### Fetch 与 G1 源回放

Fetch 使用对应的 ManiSkill-HAB 和 SAPIEN 环境。运行时读取原生复位场景和 Fetch 的已记录控制量。可使用 `--shared-commands` 指定已有动作核查生成的 NPZ。

```bash
export MS_ASSET_DIR="$DATASET_DIR/ManiSkill-HAB/assets/data"
scene="$MS_ASSET_DIR/scene_datasets/replica_cad_dataset/rearrange"
python -m tools.replay_fetch --data "$DATASET_DIR/ManiSkill-HAB/SetTable/open" \
  --task-plans "$scene/task_plans/set_table/open/train/fridge.json" \
  --spawn-data "$scene/spawn_data/set_table/open/train/spawn_data.pt" \
  --episode 1 --output outputs/replay/fetch-fridge-ep1
```

G1 使用场景 13 的基准复位和 Dex3／SONIC。把 `G1_BACKEND_DIR` 设为已配好场景和控制器的原生 SDK 路径，把本仓库 `checkpoints/g1-sonic/` 中的 ONNX 准备到该 SDK 所需位置。同一份可写上游场景缓存由各进程分开使用，或者串行回放。

```bash
MUJOCO_GL=egl python -m tools.replay_g1 \
  --data "$DATASET_DIR/LocoManiLab/demos/g1-dex3-scene13" \
  --task IThorKitchenOpenFridge --episode 1 --sonic-chunks native80 \
  --policy-config "$G1_BACKEND_DIR/checkpoints/sonic/v1_1/g1/policy.yaml" \
  --output outputs/replay/g1-fridge-ep1
```

柜门使用 `g1-dex3-cabinet-scene13`、`IThorKitchenOpenCabinet` 和 episode 0，输出使用另一个目录。G1 轨迹缺逐轨迹复位文件，结果按声明的固定复位解释。`packed32` 保留作动作分组对照，`native80` 对应当前共同训练候选。

### 动作与模型接口

```bash
python -m unittest discover -s test
python -m src.actions \
  "$DATASET_DIR/LocoManiLab/demos/g1-dex3-scene13" \
  "$DATASET_DIR/LocoManiLab/demos/g1-dex3-cabinet-scene13" \
  --output outputs/audit/g1-action-layouts.json
JAX_PLATFORMS=cpu python -m src.pi05 --params checkpoints/pi05_base/params \
  --output outputs/audit/openpi-initialization.json
```

`tools.check_open_demos` 读取源 LeRobot，`tools.check_shared_open_actions` 核对 Fetch 与 G1 原生命令，Fetch 的 FK 通过 `PYTHONPATH` 引用 Co-NaMa。`tools.probe_pi05_open_observations` 用基座检查 Fetch HDF5 和 G1 图像、状态的模型输出，`--mixed-batch` 检查同一批中的逐样本图像槽掩码。命令参数见各自的 `--help`。

## 已有证据的适用范围

| 证据 | 可依赖的范围 |
| --- | --- |
| RoboCasa Atomic65 参考 | 原先同一权重在 PandaOmron 的一条柜门和一条冰箱任务成功。2026-12-07 新入口完成了原生柜门的 210 次策略推理和 1,050 步控制，最终未打开。与旧的 264 步成功记录对齐了任务、种子、实际记录的初态和模型元数据。新跑关闭了视频，对结果差异的来源仍待验证。 [同门对照](evidence/robocasa-cabinet-reference-comparison-20261207.json) |
| Fetch 源数据 | 1,000 条冰箱轨迹含 633 条源终态成功。已有原生与共享命令的源物理正例。新仓库的 GPU 原生重跑在第 29 步打开指定冰箱门。 [本次重跑](evidence/fetch-native-fridge-20261207.json) |
| G1 两类源轨迹 | 102 条公开示范。两种动作布局均逐位精确还原。已有 Dex3 源物理正例，直接共享腕姿方案有失败记录。 [两类全量核对](evidence/g1-sonic-layouts-audit-20261206.json) |
| 2026-12-07 新仓库复验 | 同一入口重新执行 102 条动作布局核对，结果与原记录逐字段一致。G1 Dex3 的 80 维源回放分别打开冰箱和柜门，手指与目标门接触分别记录 50、174 帧。 [冰箱](evidence/g1-dex3-native80-fridge-20261207.json) · [柜门](evidence/g1-dex3-native80-cabinet-20261207.json) |
| OpenPI 基座 | 可以恢复 80 维模型的初始化参数，已核对约 5,015 万可训练参数。新仓库重跑所得初始化结果逐字段一致。基座原 32 维的单／双视在同一批次隔离掩码，替换无效槽前后的两行输出差均为 0.0。 [初始参数](evidence/pi05-shared-native80-initialization-20261206.json) · [GPU 合批重跑](evidence/pi05-open-observations-20261207.json) |
| 采集文件链路 | 用既有 PandaOmron 和 G1 的真实源记录完成小规模视频、Parquet、动作时钟与尾窗回环。项目 Isaac 的多视渲染与物理采集另行验收。 [回环探针](evidence/isaac-open-dataflow-file-probe-20261206.json) |
