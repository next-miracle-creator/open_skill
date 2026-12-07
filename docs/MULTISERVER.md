# 多服务器开发与交付

`open_skill` 在各服务器使用同一 Git 历史。机器可以分别推进物理采集、共享训练、闭环和评分，数据交接以可读取的版本为单位。每台机器的宿主根目录可以不同，参与同一次运行的宿主进程和容器对该次输入、输出采用同样的绝对路径。Isaac 继续使用 Co-NaMa 的模拟器、资产、镜像和设备分配。现有源回放只依赖各自的 benchmark 环境。[目录和职责](ARCHITECTURE.md) · [来源准备](REPRODUCIBILITY.md)

## 各服务器做什么

| 角色 | 输入 | 本机产出 | 交给下游 |
| --- | --- | --- | --- |
| RTX 8000 采集 | Co-NaMa 代码版本、Isaac/PhysX、场景和可动本体、教师与部署相机配置 | `outputs/isaac_open/<run_id>/` 下逐作业的有效标志、物理结果、视频和命令；优先测合格轨迹/小时 | `$DATASET_DIR/open_skill/isaac_open_<版本>/`，含示范、资产引用和冻结的划分；另保留无需转运的诊断文件 |
| A100 80 GB 训练 | 只读 Isaac 示范快照、筛定的源数据、`pi05_base`、各模式字段和归一化约定 | `outputs/pi05/<run_id>/` 下的配置、输入清单、训练与候选可恢复状态 | 明确的候选模型给评测机；闭环选定后把完整部署包准备到 `checkpoints/<策略版本>/` |
| RTX / 实机闭环验收 | 同一份候选或冻结权重、目标部署配置、独立门和起点 | `outputs/open_eval/<run_id>/` 的逐回合结果和按本体、门型、场景分组的成绩 | 验收表、冻结权重及配置版本；配对起点有复现需要时保留资产和重置引用 |
| ManiBridge 执行与开发 | 已验收的固定技能、可交付域、配对场景与公开证据 | `outputs/handoff_open/<run_id>/` 的自主闭环及进场记录；`outputs/mani_bridge/<run_id>/` 的训练和模型对照 | `$DATASET_DIR/open_skill/handoff_open_<版本>/` 和 `checkpoints/<评分器版本>/`，分别交付配对数据和评分模型 |
| Co-NaMa 端到端 | 对应的技能和评分版本、实际公开地图和搜索预算 | Co-NaMa 自己的搜索 episode 产物 | 按共同预算配对的搜索效果、真实宏动作回执以及模型预测与部署误差 |

各角色可以合用一台机器。相关人员可先定义接口、写数据读取器、候选采样和统计工具，然后拿已发表验证样本做形状或入口联调。只有目标配置采到物理示范时，才有目标本体的共同训练输入。只有同一冻结部署完成过独立开门验收，才开始把其自主执行用于对应 ManiBridge 成绩。

## 路径与版本

- Git 管理 `src/`、`tools/`、`config/`、`test/`、`docs/` 以及适合随代码审阅的小结果。各服务器用自己的 Python 环境或项目容器。`checkpoints/`、`outputs/` 和本机环境均由 Git 忽略。
- 上游数据保留发布格式和固定 revision，项目数据用 `$DATASET_DIR/open_skill/isaac_open_<版本>/` 和 `handoff_open_<版本>/`。场景、共享机器人和原生回放依赖沿用 Co-NaMa 与数据根现有归属。一个版本由目录、清单、文件摘要和任务划分标识。
- 运行选择独立的 `run_id`，例如 `20261207-fetch-cabinet-rtx8000-a`。同一部署可以由多个 worker 分片写各自的作业目录；合并时使用可重复的作业 ID 和尝试 ID，保留哪些已提交、哪些中断、哪些被重试。各候选训练从同一输入快照开始，续跑引用本次运行的保存点。
- 训练保存点与冻结推理交付用途不同。冻结目录至少含实际推理参数、各模式状态与动作归一化、部署配置或固定引用、预处理/tokenizer 版本、动作块与前缀节拍、关节与相机绑定、兼容代码和验收记录引用。评分器另有 checkpoint，记录所用技能／部署版本和评分校准参数。相同 π 参数搭配新观测、手型或执行节拍视为新的部署，需用对应数据验收和评分。

一次运行至少记录这些信息。具体格式可按当前入口使用 JSON 或 TOML。

| 字段 | 内容 |
| --- | --- |
| `run_id`、时间与角色 | 标识这次运行，起止时间和采集/训练/评测类型 |
| 代码与环境 | `open_skill` 和所用 Co-NaMa 的提交，相关 SDK/镜像、GPU、驱动；本地有补丁时记录差异 |
| 输入 | 原始来源 revision、项目数据快照清单摘要、基座或冻结包摘要、门/景划分和起点协议 |
| 部署与作业 | 本体、手、工作侧、相机、控制模式、配置文件、种子和有效结果定义 |
| 输出与计数 | 实际执行参数、输出路径、成功/有效/未交接或中断次数；训练记录有效窗曝光、可恢复点和独立闭环候选 |

## 发布与转运

1. 采集结束后核对样本确由指定门接触打开、动作按本体命令可回放、观测的目标指向有效。按[数据合同](DATA_AND_EVALUATION.md)划分房间、资产和父示范，记录稳定的场景与物理版本。
2. 将待发布目录放入本机共享数据卷的暂存目录，附清单与文件摘要。使用同一文件系统上的目录改名发布；跨盘时先完整复制进目标卷的暂存区，再校验和改名。训练与评测使用已经发布的版本路径。
3. 共享挂载可直接读；独立服务器复制目录内容和清单。比如训练机挂载本地 `$DATASET_DIR` 后，从采集机同步到本机暂存目录。下例的 `collector` 和远端数据根是机器别名与挂载示例。冻结模型和交接数据用同样的方式同步。

```bash
export DATASET_DIR="${DATASET_DIR:-/data0/dataset}"
version=isaac_open_v1
mkdir -p "$DATASET_DIR/open_skill/.incoming/$version"
rsync -a --partial "collector:/data0/dataset/open_skill/$version/" \
  "$DATASET_DIR/open_skill/.incoming/$version/"
if (cd "$DATASET_DIR/open_skill/.incoming/$version" && sha256sum --check SHA256SUMS); then
  test ! -e "$DATASET_DIR/open_skill/$version" &&
    mv -T "$DATASET_DIR/open_skill/.incoming/$version" "$DATASET_DIR/open_skill/$version"
fi
```

示例假定发布目录带相对路径的 `SHA256SUMS`。移动完整权重时，若源路径实际是指向另一个仓库的本机软链接，用实际模型目录作同步源。冻结导出的文件保持各自对应的归一化与元数据。评测录像、低频诊断、旧训练点按需要转运；保留原始路径引用即可追溯。

## 算力和存储

- **RTX 8000 48 GiB 采集。** Isaac 的渲染与接触采集继续使用 RTX 节点。先一个常驻 headless worker 和少量可回放轨迹，测门复位、相机刷新和 CPU 编码。扩并发看合格轨迹/小时、队列、仿真速度及 GPU 显存，第二张卡可以分独立批次。RTX 8000 的合成 80 维 LoRA 探针验证过前向、反传与 AdamW，每秒约 0.63–0.68 个训练窗；真实多源视频读取与训练速度需在训练机测。[探针记录](../outputs/reference/robocasa_prepare/pi05-shared-open-hardware-20261206.json) · [Isaac Sim 5.1 要求](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)
- **A100 80 GB 加 500 GB 可用工作空间。** 这是单机共享 LoRA 的合理起点，条件是本机只保留一份已发布训练集和必要的源数据，滚动保留有限保存点，原始采集与主要录像留在 RTX 或共享存储。显存以真实混合 batch、224×224 输入、状态长度、50×80 动作布局、精度和优化器为准。训练时间用实测有效窗/秒估算，也计入编译、读取、保存与闭环候选次数。[OpenPI 资源说明](https://github.com/Physical-Intelligence/openpi#requirements)
- **数据量按实测压缩轨迹计算。** 第一批可暂按每条 5–20 MB，6,000 条约 30–120 GB，24,000 条约 120–480 GB。保存原始三路 RGB、深度或各类解包副本会显著增加峰值；例如三路 256×256、20 Hz、20 秒的未压缩 RGB 单条约 236 MB。历史探针估算可恢复保存点约 8–15 GB、完整冻结导出约 7–13 GB，精度、Orbax 实际写法与 EMA 会改变体积。留出转换、保存并行写入和临时文件余量。容量不足时优先将大文件分配到合适数据卷，并控制保留的活动副本。
- **闭环推理需要测延迟。** 策略服务可单独占卡，也可与 Isaac 同卡。原生 RoboCasa 的 20 Hz 仿真执行按动作块前缀等待新推理，不能用于推断实机实时性。实机记录从相机采集到命令生效的 p50/p95、控制器在两块之间保持接触的能力，以及实际执行步数。桥接训练规模由场景、正负样本与特征读取决定，独立用 Torch 或现有 GPU 环境即可立项。

[主仓 Isaac 启动和路径约定](../../Co-NaMa/docs/ENVIRONMENT_SETUP.md) · [当前工作站参考环境](REPRODUCIBILITY.md)
