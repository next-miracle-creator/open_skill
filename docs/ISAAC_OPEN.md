# 独立 Isaac OPEN 执行与采集

本仓提供 Isaac Sim 5.1 worker、Unix socket 客户端、机器人部署定义和采集入口。环境从 NVIDIA 官方基础镜像准备。worker 持有真实的 PhysX 场景、机器人和门，客户端可以分别运行程序教师、已有本体控制适配、原生命令重放，或加载联合微调后的策略。ManiBridge 使用同一执行接口在不同初始构型上记录真实开门结果。 [容器准备](DOCKER.md#isaac-sim-51)

## 从空数据根准备采集机

以 Fetch 为例。宿主准备资产和配置，进入 Isaac 容器后从仓库根运行 Python 命令。先执行 `/isaac-sim/python.sh -m tools.preflight`，对照下表选择一款机器人。它只检查顶层 USD 文件是否存在。当前 Git 没有附带可直接开门的场景，五款资产的当前验证程度也不同。

1. 由资产提供方准备本体物理 USD 包、带活动铰链和把手碰撞的场景包、部署相机标定，以及匹配的控制端。只做初态检查可以暂不接教师。若数据卷已有这些文件，跳过复制。
2. 按文件中的实际路径绑定作业，保留 `profile` 相对于作业文件的位置。示例中的 `local_kitchen.usda`、门路径、标定、工具相机和初始姿态均为模板。若场景已含机器人，去掉额外的 `[[assets]]`，直接填写场景中的 robot prim。
3. 静态预检返回 `issues: []` 后再启动物理进程。用独立的 `inspect` 会话确认关节、双路图像和闭门初态，最后才接程序教师和接触回放。仅有搜索配置或上游 Fetch 示范无法替代这一步。

```bash
# 示例假设源机提供了这两份资产包，替换 SSH 别名及源路径。
mkdir -p "$REPO_DIR/robots/imported/fetch_physics" "$DATASET_DIR/open_skill/assets"
rsync -a --partial source:/srv/open_skill/robots/imported/fetch_physics/ "$REPO_DIR/robots/imported/fetch_physics/"
rsync -a --partial source:/srv/datasets/open_skill/assets/ "$DATASET_DIR/open_skill/assets/"

# 在 config 内复制，确保 robots/fetch.toml 相对路径仍有效。
cp -n config/isaac_open.example.toml config/fetch-cabinet.toml
# 编辑配置后，在 Isaac 容器中执行。
cd "$REPO_DIR"
/isaac-sim/python.sh -m tools.preflight --job config/fetch-cabinet.toml
```

若 USD 包内部引用其他路径或含绝对路径，须补齐引用或在源端重新导出为可转运的相对引用。`REPO_DIR` 用于项目内本体资产，`DATASET_DIR` 用于场景等数据。两者都不会改写 USD 内部引用。运行所需的局部场景与资产由各端直接提供，独立采集无需 Mapping 或完整 ObjectNav episode。

## 在服务器上准备什么

1. 检出 `open_skill`，准备本仓 Isaac 5.1 环境。程序教师和录制可在同一容器另开终端。OpenPI 推理客户端在 OpenPI 容器中运行。
2. 准备局部场景 USD、本体物理 USD、门资产及引用的碰撞、网格、材质和纹理。保持各资产包内部的相对路径。可以挂载已经准备好的共享资产目录。场景以米为长度单位，Z 轴向上。机器人和门必须是两个实际存在的 PhysX articulation，门扇由可转动铰链连接。
3. 从[任务配置示例](../config/isaac_open.example.toml)建立一个实际作业。`articulation` 指向带 `PhysicsArticulationRootAPI` 的真实 USD prim，可能位于资产挂载点下面，例如 Fetch 的 `base_link`。配置还需填写传感器标定、原生命令关节列表与门的开闭判据。关节驱动须与位置、速度或力矩命令匹配。场景可已包含所有资产，也可用 `[[assets]]` 引用独立资产包。相对路径以配置文件为基准，支持用 `$DATASET_DIR` 等环境变量引用宿主挂载。机器人初态可用 USD 默认值或作业中的根位姿与关节姿态。

| 本体 | 服务器上的候选资源 | 物理执行需要核对的内容 |
| --- | --- | --- |
| **Fetch** | `$REPO_DIR/robots/imported/fetch_physics/`。保留 `robot.usd`、`configuration/` 和所选物理层，例如 `control_v2.usda`。 | `gripper_link`、双指、升降、臂与可用轮控。主视和工作腕视按部署标定。 |
| **Galaxea R1 Pro** | `$REPO_DIR/robots/imported/r1_pro_2026_search/` 可作构型资料，使用与选定 R1 Pro 匹配的可动夹爪与物理资产。BEHAVIOR 可提供本体和控制参考。 | 工作侧、TCP、夹爪驱动、躯干与轮控按实际资产版本确定。当前搜索资产的零行程夹爪需换成可动末端。 |
| **Stretch SE3** | `$REPO_DIR/robots/imported/stretch_physics/` 的 USD、层和厂商 SG3／工作工具资源。 | 实际升降、伸缩与腕关节，匹配的可动夹爪、头视与工具视。现有搜索手指行程需核对。 |
| **Panther MH3 Pro** | `$REPO_DIR/robots/imported/panther_search/` 可作厂商本体参考，另准备匹配的可动末端及驱动。 | 实际工作侧、TCP、末端碰撞、升降与控制接口。当前固定夹指属于搜索配置。 |
| **Unitree G1** | `$REPO_DIR/robots/sources/unitree_sim_isaaclab_assets/assets/robots/g1-29dof_wholebody_dex3/` 的动态 USD 候选，以及已有站姿和手部控制。 | 实机已确定用原厂 Dex3-1。优先用 SONIC `v1_1` 复验原生控制并核对实际动作。固定根 USD 用于接触诊断。 [G1 专项设计](G1_DEX3_OPEN.md) |
| **Galbot G1（One Golf）** | `$REPO_DIR/robots/imported/galbot_search/` 的本体资源可供后续接入。 | 保留工作臂、随动夹爪和同侧腕视设计。本期暂缓。 |

各服务器将对应本体资源放在项目的 `robots/` 中，场景资产通过数据根提供。手型、镜头和关节名以实际交付的版本为准。五款本体共用 `RobotDeployment`，由作业配置分别指定位置、速度或力矩控制关节、相机、TCP 和可读取的辅助连杆。它们可持有各自的外部控制器。资产里的 USD 搜索代理和门状态应与物理配置分别记录。

## 运行与重放

按 [Docker 启动说明](DOCKER.md#isaac-sim-51) 打开两个终端。两端都在本仓根目录执行，并使用本服务器的 `DATASET_DIR`，默认 `/data0/dataset`。worker 用 Isaac 的 Python 启动，客户端用具有 NumPy、FFmpeg 和所选策略依赖的环境。默认 socket 为仓库内的 `outputs/isaac-open.sock`。分容器时按相同绝对路径挂载仓库和数据根。并发 worker 各自用 `--socket` 指定地址。

```bash
# Isaac 进程
/isaac-sim/python.sh -m src.isaac_worker --gpu 0
```

```bash
# 客户端，先核对真实关节顺序、相机与门的初态。
/isaac-sim/python.sh -m tools.isaac_open --job config/fetch-cabinet.toml inspect
```

命令行客户端结束时会关闭本次 worker 会话。可在同一 worker 会话里通过 `WorkerClient` 连续调用 `reset`，批量执行多门、多本体或多起点。Unix socket 由容器用户和共享组拥有。

```bash
# 换一次 worker 会话后，使用同本体同配置的原生命令重放并记录。
/isaac-sim/python.sh -m tools.isaac_open --job config/fetch-cabinet.toml collect \
  --commands /absolute/path/to/native-commands.npz --output outputs/isaac_open/fetch-command-diagnostic
```

`collect --controller 模块:函数 --steps N` 运行程序教师。回调读取 `(job, metadata, arrays)`。它可读门角和工具状态，也可用 `door.observed_links` 读取资产上定义的把手参考。抓持后可用 `src.hinge.hinged_tool_target` 计算小步工具目标，由本体控制端执行。世界的时间推进在 worker 内完成，闭门角只在复位时设定，操作后读取真实铰链反馈。

`collect --policy 模块:函数 --steps N` 运行自主策略。回调只读取 `PolicyObservation`，其字段是指令、控制时标、按相机名索引的 RGB、测量关节名、位置和速度，以及根姿态的旋转四元数 `wxyz`。传入的根朝向须对应部署可获得的惯性或朝向估计，由具体适配器选择所需字段。门角、门的真实位姿、深度和绝对世界位置留在录制与裁判端；这套默认策略入口预期使用 RGB、状态和指令。用独立的模块或部署配置装入实际的权重和解码器。

两种回调都可返回 `{命令组: 数值数组}` 或 `ControlSample`，结束时返回 `None`。命令组为 `position`、`velocity` 或 `effort`，数组顺序取自相应关节列表。转动关节用弧度，平移关节用米。步数上限与回调主动停止分别记入 `result.json`。编写回调时可先从一次已知动作或现成教师接起，逐本体换入实际 π₀.₅ 适配器。 [技能的执行和冻结约定](OPEN_SKILL.md)

运行回调收到的是采集端的可用本体量，模型实际输入由部署适配器明确选择并转换。若试训使用额外的 IMU、夹持反馈、短历史或提示图，需要使采集、发布、混合读取和运行时在同一观测语义上闭合。保存的相机标定可用于检查；教师状态继续留在离线端。 [策略输入与记录约定](DATA_AND_EVALUATION.md#策略输入怎样定义采集怎样保留可重算的信息)

默认在有利交接位完成近身开门。需要多关节动作或小幅移动时，已有本体执行栈可以照常执行，采集端记录实际命令。有单独的策略动作空间时，回调可返回 `src.trajectory.ControlSample(commands, policy_action, action_mode)`，让同一步的原生命令及策略动作分别写盘。例如 G1 可保存 SONIC 与手部命令作为监督，同时保存其解码后实际提交的关节命令。SONIC 本体适配仍由对应执行栈提供。

采集输出有 `job.json`、`commands.npz`、`state.npz`、`frames.jsonl`、各路 RGB、可选深度和 `result.json`。策略层和执行层动作确有区别时另存 `policy_actions.npz`。动作 `i` 使用观测 `i`，最后一帧记录执行结果。`result.json` 在录制结束后写入，终局取实际铰链和连续保持判据，并记录本次来自教师、策略还是原生命令回放。数据根内的场景和本体路径存成 `$DATASET_DIR/...`，换机时自动按本机根解析。历史配置若记录了其他绝对路径，可用 `--job` 指定本机等效配置，并核对资产版本。

## 检查、回放与转换

```bash
# TEACHER_CALLBACK 指向模块中的单步教师回调。命令回放属于核查证据。
episode=outputs/isaac_open/fetch-cabinet-001
/isaac-sim/python.sh -m tools.isaac_open --job config/fetch-cabinet.toml collect \
  --controller "$TEACHER_CALLBACK" --steps 400 --output "$episode"
/isaac-sim/python.sh -m tools.open_data check "$episode"

# Isaac worker 准备好后，重新执行原生命令，并保留一条独立的实测记录。
/isaac-sim/python.sh -m tools.isaac_open replay "$episode" --output outputs/isaac_open/fetch-cabinet-replay-001
/isaac-sim/python.sh -m tools.open_data compare "$episode" outputs/isaac_open/fetch-cabinet-replay-001 --replay

# 核实原轨迹与回放的指定门结果和画面后，发布明确选中的样本。
/isaac-sim/python.sh -m tools.open_data publish isaac_open_v1 --train "$episode"
/isaac-sim/python.sh -m tools.open_data verify "$DATASET_DIR/open_skill/isaac_open_v1"
```

`check` 校验动作、状态、模拟时间、实际铰链和终局的一致性，解码 RGB 核对尺寸、帧数和时间戳，检查配置要求的深度文件。失败轨迹也可检查。`replay` 复跑原命令，生成一次新的执行及终局。`compare` 验证相同的作业与测量关节布局，报告实测交接差、首次达到开与稳定开条件的步数、实际退出构型和终局。在 `--replay` 模式，命令序列或终局开／闭、成功标志不一致时退出码为 1。报告初态偏差供实验者按其控制精度判断。`compare` 可用于教师与自主策略，比较时省略 `--replay`。图像验收用 `check` 单独完成。

训练入库由调用者依据真实接触、回放与实际可见性审核后明确选择。`publish` 只接受终局成功且结构验证通过的原始教师记录，可显式用 `--validation`、`--test` 指定划分。按场景、门实例和父示范分组，保留回放记录作为证据，避免把源示范与其直接回放计成两个独立样本。

发布目录用 `dataset.json` 登记每轨迹的任务、本体、指令、视角、状态关节、动作协议和划分。每条的 `steps.npz` 包含与动作对应的帧索引、模拟时间、本体状态和动作。视频保留原 RGB 与末帧，原生 `commands.npz` 和 `job.json` 可用于再次回放。教师真值、深度及其他诊断保存在原采集目录。发布格式是本仓的 OpenPI 数据适配输入，动作与状态仍按部署配置映射、归一化和分组读取。 [跨机校验与发布](MULTISERVER.md#发布与转运)

本地已验证官方 5.1 镜像的命令入口及无需 GPU 的 socket 和写盘回路。各目标本体现有资产的真实接触开门、程序教师和共同训练权重按独立配置逐项验收。 [验收与训练](DATA_AND_EVALUATION.md) · [接入 Co-NaMa](CONAMA_INTEGRATION.md)

## 批次与审核

### 配置与静态检查

在仓库根运行 `/isaac-sim/python.sh -m tools.preflight` 查看五个配置。作业顶层的 `profile` 相对于作业文件。`@robot` 展开成该配置的资产路径，默认采用配置的关节顺序，控制频率和必需视角必须一致。记录时将配置嵌入 `job.json`，以后按原记录重放。原先内联的单文件作业仍可单条运行。

- `reference` 表示已有资源仅供参考。补齐可动末端与实际控制后，为真实物理配置使用新标识。批量采集与打包不接受参考配置。
- `candidate` 允许验证。当前 Fetch 与 G1 属于此类。Fetch 腕部相机需要实际标定。G1 的 `sonic_dex3` 对应 `64+7+7`，作业另填实际解码后的电机关节组。程序教师与策略回调都应返回包含两层命令的 `ControlSample`。原生命令回放继续只用 `commands.npz`。
- `validated` 由物理验收后登记。配置名对应确定的手、资产、控制器及观测版本。重新标定、换手或修改低层协议时使用新版本。
- 当前将单臂工具视角映到右腕槽，双臂模板暂取右侧，20 Hz 或 50 Hz 下执行前缀暂取五步。均为配置默认值。部署时以实际标定和验证过的命令为准。轮式模板按所列位置关节顺序发送绝对目标，`linear` 中关节用米，其余用弧度。低层身体维持由执行栈负责。

```bash
/isaac-sim/python.sh -m tools.preflight --job config/isaac_open.example.toml
```

示例引用的 `$DATASET_DIR/open_skill/assets/local_kitchen.usda` 需自行准备，也可以直接换成真实场景。静态检查不展开 USD 依赖，无法判定碰撞体、关节行程和相机外参。使用 `inspect` 核实后再执行。

### 分片和重试

以 [采集清单](../config/collection.toml) 为模板，每个 `[[jobs]]` 只声明一次尝试。指向实际作业文件，起点与目标在该作业中明确配置。`seed` 传给回调工厂，场景随机化需在生成作业时落实。不同门、不同起点使用不同 `job_id`，同一作业重试更换 `attempt_id`。父示范及同组派生保留 `parent_id`。

```bash
# 两台机器使用相同清单。第二台取 --index 1，各自启动本机 worker。
/isaac-sim/python.sh -m tools.isaac_open batch config/collection.toml --shards 2 --index 0 \
  --controller "$TEACHER_FACTORY" --steps 400 --output outputs/isaac_open/run-a

# 闭环验收另起 Isaac worker 会话，在 OpenPI 容器中运行以下命令。
python -m tools.isaac_open batch "$EVAL_PLAN" --policy "$POLICY_FACTORY" \
  --package checkpoints/open_candidate_a --steps 400 --output outputs/open_eval/run-a
```

工厂变量为实际部署代码中的 `模块:函数`。教师工厂接收关键字 `seed, profile`，策略工厂另接收 `package` 路径。它们返回上文单条运行的回调，每次尝试重建内部状态。策略模型可以由工厂按包缓存，动作队列和历史必须清空。实际教师和共享权重推理函数仍需在各端实现。

每批输出按 `<run_id>/<attempt_id>/` 分开存放。`--resume` 只跳过配置、作业、预算、来源和回调匹配且已有终局文件的记录。异常会终止该连接，先保留原始目录和原因，重新启动 worker 并给中断作业新的尝试 ID。该工具不自动重发可能发生过物理效果的命令。每次只给一个进程分配同一尝试目录。

### 审核与发布

用前文的 `check`、`replay`、`compare` 分别检查拟入库样本。先确认指定门、接触、可观测性和控制标签，再将选中的原始教师示范写入审核 JSONL。文件路径相对于审核清单。示例把 `review.jsonl` 放在 `outputs/isaac_open/run-a/`。

```json
{"episode":"fetch-cabinet-001-a","split":"train","approved":true,"review_id":"review-001","replay":"../replays/fetch-cabinet-001-a-replay"}
```

```bash
/isaac-sim/python.sh -m tools.open_data publish isaac_open_run_a --review outputs/isaac_open/run-a/review.jsonl
/isaac-sim/python.sh -m tools.open_data verify "$DATASET_DIR/open_skill/isaac_open_run_a"
```

可多次指定 `--review`。对抽检样本填写 `replay` 后工具检查重放来源、命令一致和终局，未抽检样本省略该字段。初态偏差与视觉核验保留在 `review_id` 对应记录。每个版本单次发布，独立分片在训练机一起校验。[跨机读取与验收](MULTISERVER.md#训练快照)
