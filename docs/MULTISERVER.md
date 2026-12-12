# 多服务器开发与交付

## 代码交付

每台机器使用独立 Git 工作树和本机数据根。若暂无远程仓库，源机在 `open_skill` 根目录运行以下命令，将生成的版本目录传给接收机，再按 [README 快速开始](../README.md#新服务器快速开始) 操作。bundle 仅包含 `main` 已提交的历史。接收机核对提交号，后续推送代码需另配可写 Git 远程。

```bash
version=$(git rev-parse --short main)
dest="outputs/distribution/$version"
mkdir -p "$dest"
git bundle create "$dest/open_skill.bundle" main
git bundle verify "$dest/open_skill.bundle"
(cd "$dest" && sha256sum open_skill.bundle > SHA256SUMS)
```

同一作业的宿主和容器保持相同的绝对路径。采集端通过本机 Unix socket 交互，跨机交付使用版本目录。训练、评测和评分进程各自记录代码提交、输入版本和运行配置。运行目录按 `run_id` 隔离。

### 轻量环境的替代安装

如果只有系统 Python 3.8 或 3.10，可在已有 uv 的联网机上执行下列命令，代替 README 中创建和安装环境的三行。Python 3.11 提供本仓使用的 `tomllib` 等标准库。新建的宿主客户端与 Isaac 自带解释器、OpenPI 环境分别使用。

```bash
uv venv --python 3.11 .venv/client
source .venv/client/bin/activate
uv pip install -e '.[media,assets]'
```

若目标机无法访问 PyPI，在有网、同架构、相容 Linux 和 Python 3.11 的机器先准备离线包，包含 editable 构建依赖。将 `wheels/` 与代码一起转运，保持它在仓库外。目标机仍需预装 Python 3.11 与 venv。

```bash
# 有网机
python3.11 -m pip download --only-binary=:all: -d wheels \
  'setuptools>=64' wheel numpy google-crc32c imageio-ffmpeg
(cd wheels && sha256sum *.whl > SHA256SUMS)

# 接收机，从仓库根执行。假设 wheels 与 open_skill 平级。
(cd ../wheels && sha256sum -c SHA256SUMS)
python3.11 -m venv .venv/client
source .venv/client/bin/activate
python -m pip install --no-index --find-links "$(pwd -P)/../wheels" -e '.[media,assets]'
python -m unittest discover -s test -v
```

看到跳过视频测试时，检查 `python -m pip show imageio-ffmpeg` 与解释器路径。工具优先使用 PATH 中的 FFmpeg，找不到时使用 Python 包附带的二进制。采集需要 libx264。构建 Docker 镜像另需访问其上游，隔离网络可在兼容机器准备镜像后通过 `docker save` 和 `docker load` 转运。

### 训练快照

- **采集端** 用 [批次与审核](ISAAC_OPEN.md#批次与审核)生成带 `attempt.json` 的记录。通过审核的教师示范用 `publish --review` 发布格式 2。保留原始执行、失败和重放证据。同一份清单在各机按序号分片，各片使用唯一数据版本。没有共享盘时可以先在各机本地发布，再按版本转运。
- **训练端** 运行一次 `python -m tools.open_data verify "$A" "$B"` 联合核验所有分片。命令检查摘要、重复尝试、全局划分和每个部署 × 任务 × 划分的一个数值样本。`A` 和 `B` 是本机快照目录。单条命令的格式 1 用于兼容与联调，跨分片需要带分组信息的格式 2。
- **划分约定** 父示范、同一作业、门资产家族、住宅和布局各自不能跨划分。名称须在全语料唯一。同一冰箱出现在三套住宅中仍是同一门族。若这样的分组把多套住宅关联起来，未见门测试需要补独立资产及住宅。
- **训练依赖** 读取已发布快照无需 USD 或 Isaac SDK。`src.dataset.read_shards` 先检查所有划分，再由调用者筛选训练条目。训练时按需解码，`decode(path, index)` 应返回对应帧 H×W×3 的 uint8 RGB。单条走通可用下例。正式批量读取要缓存视频句柄，避免每帧创建进程。

```python
from pathlib import Path
import os
import imageio_ffmpeg
import numpy as np
from src.dataset import TrainingEpisode, read_shards

def decode(path, index):
    frames = imageio_ffmpeg.read_frames(str(path), pix_fmt="rgb24")
    try:
        w, h = next(frames)["size"]
        for _ in range(index + 1):
            data = next(frames)
        return np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)
    finally:
        frames.close()

root = Path(os.environ["DATASET_DIR"]) / "open_skill"
items = read_shards([root / "isaac_open_v1"])
sample = next(item for item in items if item[1]["split"] == "train")
obs, action, valid = TrainingEpisode(*sample).window(0, decode)
assert action.shape == valid.shape == (50, 80)
```

`src.policy.encode` 选择部署图像、有效槽、关节状态和提示，`encode_actions` 仅归一化真实坐标，`decode_prefix` 恢复本体动作前缀。图像填充、缩放、状态分词、混合采样、有效位流匹配和真实控制回调由训练与推理后端接入。当前数值适配覆盖具名关节位置，其他状态如 IMU 或 TCP 需要在训练和执行两侧同时扩展。源 Panda、Fetch、G1 的原生布局不能通过相同机器人名称自动套用到 Isaac。

### 模型部署包

`config/pi05.toml` 记录共享核心配置。初始化检查用 `python -m src.pi05`。训练后端应先导出完整推理参数，LoRA 增量或优化器保存点需要先按相同模型还原。打包工具只做文件协议和数值检查，不会加载 JAX 或合并权重。

```text
outputs/pi05/<run_id>/export/
  params/                       # 训练后端已准备的推理参数
  tokenizer.model
  training.json                 # code_revision、datasets、action_dim=80、action_horizon=50
  stats/<profile.id>.json       # 每项配置一份
```

`training.json` 的 `datasets` 应含所用快照的版本和摘要。归一化文件含有序的 `state_joints`、`state` 和 `action`，后两项均包含等长的 `q01` 与 `q99` 数组。状态统计对应选定关节，动作统计按原生有效宽度保存。每个输入配置在打包时嵌入 `deployment.json`。记录控制器、手、相机、预置和动作协议时，标定与控制版本有变动也要更新配置标识。可在配置里增加标定、解码器、预置和终止条件的固定版本引用。

```bash
python -m tools.export_pi05 pack outputs/pi05/run-a/export checkpoints/open_candidate_a \
  --profiles config/robots/fetch.toml config/robots/unitree_g1.toml
python -m tools.export_pi05 verify checkpoints/open_candidate_a
python -m tools.export_pi05 freeze checkpoints/open_candidate_a checkpoints/open_frozen_a \
  --acceptance outputs/open_eval/run-a/acceptance.json
```

示例仅展示两种配置的传参。冻结时应提供实际通过物理验证的 `validated` 配置，保留该批每个部署的两类门验收证据。模板尚未通过此验证。候选包和冻结包均按整个目录的 `SHA256SUMS` 内容计算标识。冻结复制候选包并附证据，不再访问训练目录。验收 JSON 的 `candidate_id` 是候选校验输出的摘要。其余键为每个配置的 `id`，值含 `OpenCabinet` 与 `OpenFridge` 两项，每项记录整数 `success`、`valid` 和独立报告引用 `report`。工具检查正例与分母，实际可重复性、门型和五款仿真及两台实机的覆盖由实验报告确认。候选通过的部署范围以包内清单为准。

### 自主执行和交接记录

`batch --policy` 传入指定部署包。候选可跑闭环验收。用于 ManiBridge 的批次还须在每条作业内提供 `scene_group`、`candidate_id`、`q_goal` 和 `history`。后者是选位前已封存的公共观测版本及索引，例如 `kitchen_v3/frames_0001_0020`。提前把这份证据按同一数据根相对路径发给评分机。工具只保存引用，评分器不得从终局录像推断选位前信息。配对控制同一部署、门和证据，保持可交付的候选与重复试验。

```bash
python -m tools.eval_open summary outputs/open_eval/run-a
python -m tools.eval_open publish handoff_open_v1 outputs/handoff_open/run-b
python -m tools.eval_open verify "$DATASET_DIR/open_skill/handoff_open_v1"
```

`summary` 按部署、配置和任务汇总。交接发布保留 `handoff.json`、主视视频与末帧索引、摘要清单。每次有效结果使用实际测量的根位姿和具名关节作为 `q_arr` 与 `q_after`，耗时为仿真时间。成功与有效失败都进入分母。需要真实导航时补充进场代价和未交接报告。未完成目录默认报错，核查原因后用 `--exceptions <文件.jsonl>` 声明例外，每行保留作业分组字段、`attempt_id`、`deployment_id`、`status`、`profile`、`robot`、`task`、`target`、`reason` 和 `outcome`。只允许 `no_handoff`、`unknown`、`interrupted`，禁止用例外文件添加正负标签。交接发布要求同一冻结版本，评分训练、校准与选位对照见[ManiBridge](MANI_BRIDGE.md)。

## 各服务器做什么

| 角色 | 输入 | 本机产出 | 交给下游 |
| --- | --- | --- | --- |
| RTX 8000 采集 | `open_skill` 代码版本、Isaac/PhysX、场景和可动本体资产、教师与部署相机配置 | `outputs/isaac_open/<run_id>/` 下逐作业的有效标志、物理结果、视频和命令；优先测合格轨迹/小时 | `$DATASET_DIR/open_skill/isaac_open_<版本>/`，含示范、资产引用和冻结的划分；另保留无需转运的诊断文件 |
| A100 80 GB 训练 | 只读 Isaac 示范快照、筛定的源数据、`pi05_base`、各模式字段和归一化约定 | `outputs/pi05/<run_id>/` 下的配置、输入清单、训练与候选可恢复状态 | 明确的候选模型给评测机；闭环选定后把完整部署包准备到 `checkpoints/<策略版本>/` |
| RTX / 实机闭环验收 | 同一份候选或冻结权重、目标部署配置、独立门和起点 | `outputs/open_eval/<run_id>/` 的逐回合结果和按本体、门型、场景分组的成绩 | 验收表、冻结权重及配置版本；配对起点有复现需要时保留资产和重置引用 |
| ManiBridge 执行与开发 | 已验收的固定技能、可交付域、配对场景与公开证据 | `outputs/handoff_open/<run_id>/` 的自主闭环及进场记录；`outputs/mani_bridge/<run_id>/` 的训练和模型对照 | `$DATASET_DIR/open_skill/handoff_open_<版本>/` 和 `checkpoints/<评分器版本>/`，分别交付配对数据和评分模型 |
| Co-NaMa 端到端 | 对应的技能和评分版本、实际公开地图和搜索预算 | Co-NaMa 自己的搜索 episode 产物 | 按共同预算配对的搜索效果、真实宏动作回执以及模型预测与部署误差 |

各角色可以合用一台机器。相关人员可先定义接口、写数据读取器、候选采样和统计工具，然后拿已发表验证样本做形状或入口联调。只有目标配置采到物理示范时，才有目标本体的共同训练输入。只有同一冻结部署完成过独立开门验收，才开始把其自主执行用于对应 ManiBridge 成绩。

## 路径与版本

每台机器进入自己的 `open_skill` Git 工作树，再设置 `DATASET_DIR`。Docker 也使用这两个本机绝对路径作挂载来源。已经在仓库根时无需再设置 `REPO_DIR`。作业、运行和权重参数用于选择具体输入与产物。[Docker 挂载示例](DOCKER.md)

- Git 管理 `src/`、`tools/`、`config/`、`test/`、`docs/` 以及适合随代码审阅的小结果。各服务器用自己的 Python 环境或项目容器。`checkpoints/`、`outputs/` 和本机环境均由 Git 忽略。
- 上游数据保留发布格式和固定 revision，项目数据用 `$DATASET_DIR/open_skill/isaac_open_<版本>/` 和 `handoff_open_<版本>/`。场景和机器人通过数据根或显式的资产目录读取，原生参考回放使用各自的上游环境。一个版本由目录、清单、文件摘要和任务划分标识。
- 运行选择独立的 `run_id`，例如 `20261207-fetch-cabinet-rtx8000-a`。同一部署可以由多个 worker 分片写各自的作业目录；合并时使用可重复的作业 ID 和尝试 ID，保留哪些已提交、哪些中断、哪些被重试。各候选训练从同一输入快照开始，续跑引用本次运行的保存点。
- 训练保存点与冻结推理交付用途不同。冻结目录至少含实际推理参数、各模式状态与动作归一化、部署配置或固定引用、预处理/tokenizer 版本、动作块与前缀节拍、关节与相机绑定、兼容代码和验收记录引用。评分器另有 checkpoint，记录所用技能／部署版本和评分校准参数。相同 π 参数搭配新观测、手型或执行节拍视为新的部署，需用对应数据验收和评分。

一次运行至少记录这些信息。具体格式可按当前入口使用 JSON 或 TOML。

| 字段 | 内容 |
| --- | --- |
| `run_id`、时间与角色 | 标识这次运行，起止时间和采集/训练/评测类型 |
| 代码与环境 | `open_skill` 提交、SDK／镜像、GPU、驱动和本地补丁。系统集成试验另记 Co-NaMa 提交 |
| 输入 | 原始来源 revision、项目数据快照清单摘要、基座或冻结包摘要、门/景划分和起点协议 |
| 部署与作业 | 本体、手、工作侧、相机、控制模式、配置文件、种子和有效结果定义 |
| 输出与计数 | 实际执行参数、输出路径、成功/有效/未交接或中断次数；训练记录有效窗曝光、可恢复点和独立闭环候选 |

## 发布与转运

### 公开来源

在宿主轻量环境使用 `python -m tools.open_data sources --plan`，也可以在后面追加一个或多个来源名。它以实际配置展开路径，按文件大小估算缺失量，不联网、不创建目录。多行同名代表同一来源的不同清单。容量按当前清单汇总，未计解包、临时文件和训练输出。

| 来源名 | 目标位置 | 约占空间 | 用途 |
| --- | --- | ---: | --- |
| `tokenizer` | `$OPENPI_DATA_HOME/big_vision/paligemma_tokenizer.model` | 4.1 MiB | OpenPI 文本编码 |
| `pi05_base` | 仓库 `checkpoints/pi05_base/` | 11.6 GiB | 共同微调的初始化 |
| `locomanilab_dex3` | `$DATASET_DIR/LocoManiLab/demos/` | 143 MiB | G1 示范，不包含 SONIC 控制器 |
| `robocasa_open_demos` | `$DATASET_DIR/RoboCasa/demos/` | 1.0 GiB | 人工示范 tar |
| `robocasa_mimicgen` | 同上 | 23.4 GiB | 生成示范归档与索引 |
| `maniskill_hab` | `$DATASET_DIR/ManiSkill-HAB/` | 14.5 GiB | Fetch 示范和源端仿真资产 |
| `nvidia_kinova` | `$DATASET_DIR/NVIDIA-Kinova/` | 3.6 GiB | 可选参考数据 |

基座与分词器分别准备。宿主工具在未设置 `OPENPI_DATA_HOME` 时使用仓库下的 `.venv/openpi-cache`。直接在宿主运行 OpenPI 时也要显式导出该变量，避免上游库使用另一个默认缓存。Docker 示例使用同一目录。权重校验使用固定 generation 及 CRC32C，分词器按 SHA256 校验。上游示范按清单逐项核对。

```bash
export OPENPI_DATA_HOME="$(pwd -P)/.venv/openpi-cache"
python -m tools.open_data sources --plan pi05_base tokenizer
python -m tools.open_data sources --download --hash pi05_base tokenizer
```

下载需要 curl。命令使用临时文件，校验后才替换目标，同一命令可重跑。无 `--download` 时仅检查，缺失或不符会返回非零状态。`--hash` 额外读取已存在文件的内容，可识别同大小损坏。`sources` 不指定来源时默认检查全部示范数据。需要下载时建议始终指明来源。

**已有副本时按目录传输。** 下例假设 `source` 为 SSH 别名，源代码目录为 `/srv/open_skill`、数据根为 `/srv/datasets`。只传需要的输入。共享数据卷直接跳过相应的复制。切勿将整份虚拟环境从一台机器搬到另一台。

```bash
export OPENPI_DATA_HOME="$(pwd -P)/.venv/openpi-cache"
mkdir -p checkpoints/pi05_base "$OPENPI_DATA_HOME/big_vision" "$DATASET_DIR/LocoManiLab/demos"
rsync -a --partial source:/srv/open_skill/checkpoints/pi05_base/ checkpoints/pi05_base/
rsync -a --partial source:/srv/open_skill/.venv/openpi-cache/big_vision/paligemma_tokenizer.model "$OPENPI_DATA_HOME/big_vision/"
rsync -a --partial source:/srv/datasets/LocoManiLab/demos/ "$DATASET_DIR/LocoManiLab/demos/"
python -m tools.open_data sources --hash pi05_base tokenizer locomanilab_dex3
```

上述下载不包括目标 Isaac 物理资产、机器人驱动、候选部署包和训练快照。RoboCasa 归档按源任务解包，SDK 与控制器另见[参考环境](REPRODUCIBILITY.md)。采集资源见[配置采集机](ISAAC_OPEN.md#从空数据根准备采集机)。

### 项目采集数据

1. 采集端检查、回放、审核指定门和观测，再用 `tools.open_data publish` 在有写权限的宿主或数据处理进程发布。默认 Docker 示例对数据根只读，发布时另挂可写的项目数据子目录。同一文件系统内以目录改名发布，正式版本含 `dataset.json` 和 `SHA256SUMS`。 [采集、回放和转换命令](ISAAC_OPEN.md#检查回放与转换)
2. 共享挂载直接读正式版本。独立服务器将整个快照同步到本机暂存区，通过校验后再改名。下例的 `collector` 和 `/srv/datasets` 是来源机器的别名和数据根，接收方使用自己的 `DATASET_DIR`。物理回放所需 USD 另外按 `job.json` 的相对数据路径同步。

```bash
export DATASET_DIR="${DATASET_DIR:-/data0/dataset}"
version=isaac_open_v1
mkdir -p "$DATASET_DIR/open_skill/.incoming/$version"
if rsync -a --partial "collector:/srv/datasets/open_skill/$version/" \
    "$DATASET_DIR/open_skill/.incoming/$version/" &&
    python -m tools.open_data verify "$DATASET_DIR/open_skill/.incoming/$version"; then
  test ! -e "$DATASET_DIR/open_skill/$version" &&
    mv -T "$DATASET_DIR/open_skill/.incoming/$version" "$DATASET_DIR/open_skill/$version"
fi
```

冻结权重按版本同步到仓库的 `checkpoints/`，保留对应的归一化与部署元数据。源路径是本机软链接时，使用实际模型目录作同步源。原始采集、评测录像和旧训练点可留在产出机，运行记录保留可追溯的引用。

## 算力和存储

- **RTX 8000 48 GiB 采集。** Isaac 的渲染与接触采集继续使用 RTX 节点。先一个常驻 headless worker 和少量可回放轨迹，测门复位、相机刷新和 CPU 编码。扩并发看合格轨迹/小时、队列、仿真速度及 GPU 显存，第二张卡可以分独立批次。RTX 8000 的合成 80 维 LoRA 探针验证过前向、反传与 AdamW，每秒约 0.63–0.68 个训练窗；真实多源视频读取与训练速度需在训练机测。探针记录（本地 `outputs/reference/robocasa_prepare/pi05-shared-open-hardware-20261206.json`） · [Isaac Sim 5.1 要求](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)
- **A100 80 GB 加 500 GB 可用工作空间。** 这是单机共享 LoRA 的合理起点，条件是本机只保留一份已发布训练集和必要的源数据，滚动保留有限保存点，原始采集与主要录像留在 RTX 或共享存储。显存以真实混合 batch、224×224 输入、状态长度、50×80 动作布局、精度和优化器为准。训练时间用实测有效窗/秒估算，也计入编译、读取、保存与闭环候选次数。[OpenPI 资源说明](https://github.com/Physical-Intelligence/openpi#requirements)
- **数据量按实测压缩轨迹计算。** 第一批可暂按每条 5–20 MB，6,000 条约 30–120 GB，24,000 条约 120–480 GB。保存原始三路 RGB、深度或各类解包副本会显著增加峰值；例如三路 256×256、20 Hz、20 秒的未压缩 RGB 单条约 236 MB。历史探针估算可恢复保存点约 8–15 GB、完整冻结导出约 7–13 GB，精度、Orbax 实际写法与 EMA 会改变体积。留出转换、保存并行写入和临时文件余量。容量不足时优先将大文件分配到合适数据卷，并控制保留的活动副本。
- **闭环推理需要测延迟。** 策略服务可单独占卡，也可与 Isaac 同卡。原生 RoboCasa 的 20 Hz 仿真执行按动作块前缀等待新推理，不能用于推断实机实时性。实机记录从相机采集到命令生效的 p50/p95、控制器在两块之间保持接触的能力，以及实际执行步数。桥接训练规模由场景、正负样本与特征读取决定，独立用 Torch 或现有 GPU 环境即可立项。

[独立 Isaac 启动和路径约定](DOCKER.md#isaac-sim-51) · [当前工作站参考环境](REPRODUCIBILITY.md)
