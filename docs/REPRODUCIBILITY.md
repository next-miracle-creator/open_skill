# 复用清单与运行方法

## 当前工作站

在仓库根目录运行以下命令。已准备的冻结环境、来源目录、权重与校验清单继续从工作站的缓存读取。迁移资产到新数据盘时，只改路径变量。服务器会核对参考权重的归一化统计。源码和数据修订见[固定来源清单](../configs/sources.toml)，完整的旧缓存建置与原始证据可在 `.robocasa-prepare/OPERATION.md` 查到。

```bash
export CONAMA_MANIP_ASSETS=/data0/maziqi/.robocasa-prepare
export CONAMA_REPO=/data0/maziqi/Co-NaMa
export PYTHONPATH="$PWD/src"
python_openpi="$CONAMA_MANIP_ASSETS/openpi-env/bin/python"
run_parent="$(mktemp -d)"
```

当前资产根含 `sources/`、`open-data/`、`shared-open-runtime/`、`openpi-env/`、`robocasa-env/` 和已校验的 checkpoint。 `shared-open-runtime/` 可链接外部位置。大规模 Isaac 采集、训练 data snapshot、权重导出和日志使用有足够空间的外置工作盘。2026-12-07 建仓时 `/data0` 约剩 2.5 GiB，系统盘约剩 16 GiB，本仓库提交只包含代码、文档、配置和小型结果。Isaac 侧继续用 RTX 8000。正式 LoRA 的 A100 80 GB 和 500 GB 训练空间预算适用于只传已发布所需数据的训练节点，原始采集和长期归档另计。

## 复现参考部署和源回放

**RoboCasa Atomic65。** 在一个终端启动服务，在另一个终端发起 native rollout。下例分别对应已验证的柜门种子 4 和冰箱种子 0。两端使用同一个端口。需要独立重复比较时按任务分别重启策略服务。

```bash
bash benchmarks/robocasa/run.sh serve --policy atomic65 \
  --checkpoint "$CONAMA_MANIP_ASSETS/weights/pi05-atomic65-35000" --port 18765
```

```bash
bash benchmarks/robocasa/run.sh rollout --task OpenCabinet --split pretrain \
  --seed 4 --port 18765 --output "$run_parent/robocasa-cabinet"
bash benchmarks/robocasa/run.sh rollout --task OpenFridge --split target \
  --seed 0 --port 18765 --output "$run_parent/robocasa-fridge"
```

**Fetch 与 Unitree G1 的源回放。** Fetch 使用原生任务计划，G1 使用场景 13 的基准复位和 Dex3／SONIC。G1 已发布轨迹缺少逐轨迹原始复位文件，因此结果以声明的固定复位解释。运行需要已准备的 scene 和 controller 文件。启动器不下载新资产。

```bash
bash benchmarks/replay.sh fetch --episode 1 --output "$run_parent/fetch"
bash benchmarks/replay.sh g1 --episode 1 --sonic-chunks native80 \
  --output "$run_parent/g1-fridge"
G1_REPLAY_TASK=IThorKitchenOpenCabinet bash benchmarks/replay.sh g1 \
  --episode 0 --sonic-chunks native80 --output "$run_parent/g1-cabinet"
```

可通过 `--shared-commands` 指定已有动作核查生成的 NPZ 测共享末端命令。G1 的 `packed32` 是参考比较，正式共同训练候选采用 `native80`。源回放执行记录动作，项目策略的自主推理和目标 Isaac 兼容性各自另测。

## 编解码与策略初始化

```bash
"$python_openpi" -m unittest discover -s tests
"$python_openpi" -m conama_manipulation.policy.action_chunks \
  "$CONAMA_MANIP_ASSETS/open-data/g1-dex3-scene13" \
  "$CONAMA_MANIP_ASSETS/open-data/g1-dex3-cabinet-scene13" \
  --output "$run_parent/g1-action-layouts.json"
JAX_PLATFORMS=cpu "$python_openpi" -m conama_manipulation.policy.openpi_init \
  --params "$CONAMA_MANIP_ASSETS/shared-open-runtime/weights/pi05_base/params" \
  --output "$run_parent/openpi-initialization.json"
```

`tools/check_open_demos.py` 核对 LeRobot 文件与固定版原生读取器。`tools/check_shared_open_actions.py` 核对 Fetch 与 G1 的记录控制量，Fetch 的 FK 通过 `PYTHONPATH="$CONAMA_REPO:$PYTHONPATH"` 引用 Co-NaMa，数据和 URDF 路径通过命令行传入。`tools/probe_pi05_open_observations.py` 读取源 Fetch 的 HDF5 和 G1 图像、状态，对基座策略检查输出形状。具体参数可由各入口的 `--help` 查看。

使用 `--mixed-batch` 可以验证同一批内逐样本屏蔽的图像槽。该命令只执行模型前向。

```bash
JAX_PLATFORMS=cuda XLA_PYTHON_CLIENT_PREALLOCATE=false \
  OPENPI_DATA_HOME="$CONAMA_MANIP_ASSETS/openpi-cache" \
  "$python_openpi" tools/probe_pi05_open_observations.py \
  --fetch-h5 "$CONAMA_MANIP_ASSETS/open-data/fetch-ms-hab/open/fridge.h5" \
  --g1-dataset "$CONAMA_MANIP_ASSETS/open-data/g1-dex3-scene13" \
  --checkpoint "$CONAMA_MANIP_ASSETS/shared-open-runtime/weights/pi05_base" \
  --mixed-batch --output "$run_parent/openpi-observations.json"
```

## 已有证据的适用范围

| 证据 | 可依赖的范围 |
| --- | --- |
| RoboCasa Atomic65 参考 | 原先同一权重在 PandaOmron 的一条柜门和一条冰箱任务成功。2026-12-07 新入口完成了原生柜门的 210 次策略推理和 1,050 步控制，最终未打开。与旧的 264 步成功记录对齐了任务、种子、实际记录的初态和模型元数据。新跑关闭了视频，对结果差异的来源仍待验证。 [同门对照](../evidence/robocasa-cabinet-reference-comparison-20261207.json) |
| Fetch 源数据 | 1,000 条冰箱轨迹含 633 条源终态成功。已有原生与共享命令的源物理正例。新仓库的 GPU 原生重跑在第 29 步打开指定冰箱门。 [本次重跑](../evidence/fetch-native-fridge-20261207.json) |
| G1 两类源轨迹 | 102 条公开示范。两种动作布局均逐位精确还原。已有 Dex3 源物理正例，直接共享腕姿方案有失败记录。 [两类全量核对](../evidence/g1-sonic-layouts-audit-20261206.json) |
| 2026-12-07 新仓库复验 | 同一入口重新执行 102 条动作布局核对，结果与原记录逐字段一致。G1 Dex3 的 80 维源回放分别打开冰箱和柜门，手指与目标门接触分别记录 50、174 帧。 [冰箱](../evidence/g1-dex3-native80-fridge-20261207.json) · [柜门](../evidence/g1-dex3-native80-cabinet-20261207.json) |
| OpenPI 基座 | 可以恢复 80 维模型的初始化参数，已核对约 5,015 万可训练参数。新仓库重跑所得初始化结果逐字段一致。基座原 32 维的单／双视在同一批次隔离掩码，替换无效槽前后的两行输出差均为 0.0。 [初始参数](../evidence/pi05-shared-native80-initialization-20261206.json) · [GPU 合批重跑](../evidence/pi05-open-observations-20261207.json) |
| 采集文件链路 | 用既有 PandaOmron 和 G1 的真实源记录完成小规模视频、Parquet、动作时钟与尾窗回环。项目 Isaac 的多视渲染与物理采集另行验收。 [回环探针](../evidence/isaac-open-dataflow-file-probe-20261206.json) |

原始大文件与未迁移的工作站脚本仍可通过 `.robocasa-prepare/OPERATION.md` 追溯。将源码或资产移到其他机器时，根据原始来源的许可和安装要求引用，记录实际快照及其哈希。
