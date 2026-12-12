# 源模型与回放的历史证据

这里追溯本地参考试验、源数据规模和失败。正式运行方法见[复用清单](REPRODUCIBILITY.md)。小型可携带的证据保留在 `docs/evidence/`；含原始快照、日志和视频的历史输出在 `outputs/reference/robocasa_prepare/`。历史下载清单和准备记录也在该输出目录内。历史文件中的绝对路径反映生成时的位置。

<a id="atomic65-reuse"></a>

## PandaOmron Atomic65 与公开数据

`ducido/pi05_atomic65_50k/35000` 是从 `pi05_base` 初始化的 RoboCasa 移动 PandaOmron 原生策略，按发布方配置在含两类门的 65 项原子任务上共同训练。70.5% 是发布方的多任务平均值，项目按以下个例复用其原生闭环。RoboCasa 原生冰箱以相应冷藏门谓词为准，双门柜保留源任务判定。[公开模型](https://huggingface.co/ducido/pi05_atomic65_50k)

| RoboCasa 原生试验 |Atomic65-35000 | Human300-75000 同场参照 |
| --- | --- | --- |
| `OpenCabinet` / pretrain / seed 4 | 第 **264** 步打开单扇柜门。53 次推理，稳态推理中位约 0.94 秒每块。记录（本地 `outputs/reference/robocasa_prepare/atomic65-open-native-20261204/OpenCabinet-pretrain-4/episode-000.json`） · 录像（本地 `outputs/reference/robocasa_prepare/atomic65-open-native-20261204/OpenCabinet-pretrain-4/episode-000.mp4`） | 1,050 步超时 |
| `OpenFridge` / target / seed 0 | 第 **206** 步打开冷藏室门。42 次推理，稳态推理中位约 0.97 秒每块。记录（本地 `outputs/reference/robocasa_prepare/atomic65-open-native-20261204/OpenFridge-target-0/episode-000.json`） · 录像（本地 `outputs/reference/robocasa_prepare/atomic65-open-native-20261204/OpenFridge-target-0/episode-000.mp4`） | 第 627 步成功 |

2026-12-07 新入口的同柜门、同 seed 重跑完成 210 次推理和 1,050 步控制，未达到成功判据。已核对起点、目标与模型元数据。两次结果的差异仍待复现分析。在报告中同时保存正反例，证据适用于源端部署和该次运行。[同门对照](evidence/robocasa-cabinet-reference-comparison-20261207.json)

| 数据 | 本地已核对内容 |
| --- | --- |
| RoboCasa 人工 | pretrain 柜门 107 条、37,492 帧，冰箱 105 条、33,138 帧，target 柜门 500 条、184,024 帧。已有原生 OpenPI 读取审计。 |
| RoboCasa MimicGen | 两份官方归档共约 25.09 GB，索引含柜门 8,644 条与冰箱 10,257 条，约 867 万帧。原生 20 Hz、三路 256×256。 |
| Fetch | 冰箱 HDF5 含 1,000 条，633 条终态成功。头与腕的 RGB-D 都随包提供，含 TCP、标定和控制字段。 |
| G1 Dex3 | 仿真柜门与冰箱各 51 条；另有需核对实机字段的 42 条公开冰箱轨迹。 |
| 双 Kinova Gen3 | 78 条柜门、193 条冰箱核对了视频与 Parquet。34 维动作与离线真值状态含义要依发布方记录处理。 |

<a id="native-open-results"></a>

## 2026-12-03 物理闭环记录

| 任务与设置 | 原生判据 | 记录 |
| --- | --- | --- |
| `OpenFridge` / target / seed 0 | 第 627 步成功。打开 `fridge_left_group_fridge_door_joint`，126 次策略调用，底盘相对初始位置最大平移约 9.6 cm。 | 执行数据（本地 `outputs/reference/robocasa_prepare/human300-75000-open-fridge-seed0-20261203-195246/eval/episode-000.json`） · 视频（本地 `outputs/reference/robocasa_prepare/human300-75000-open-fridge-seed0-20261203-195246/eval/episode-000.mp4`） |
| `OpenCabinet` / pretrain / seed 4 | 单扇柜。达到 1,050 步时限，原生判据为假。 | 执行数据（本地 `outputs/reference/robocasa_prepare/human300-75000-open-cabinet-seed4-20261203-194624/eval/episode-000.json`） |
| `OpenCabinet` / pretrain / seed 3 | 双门柜。达到 1,050 步时限，原生判据为假。 | 执行数据（本地 `outputs/reference/robocasa_prepare/human300-75000-open-cabinet-seed3-20261203-195246/eval/episode-000.json`） |
| `OpenMicrowave` / pretrain / seed 7 | 回放可见指定门发生移动。达到 600 步时限，原生判据为假。 | 执行数据（本地 `outputs/reference/robocasa_prepare/human300-75000-open-microwave-seed7-20261203-194819/eval/episode-000.json`） |
| `OpenMicrowave` / pretrain / seed 7 / 参考站位 | 进程以 SIGTERM 退出，最后确认至少执行了 500 步。该条为中断记录，未取得终局标签。 | 执行日志（本地 `outputs/reference/robocasa_prepare/human300-75000-open-microwave-nominal-seed7-20261203-195649/rollout.log`） |

冰箱试验验证了原生 PandaOmron 上的闭环执行和指定门成功标签。以上为部署验收用的个例，柜门成功率及站位效果需通过独立批量试验估计。冰箱试验的稳态服务端推理中位数约 1.40 秒每块。执行端按仿真时钟推进 20 Hz，每次执行 5 步后等待新动作块。

<a id="shared-open-replay"></a>

## Fetch 与 G1 的物理重放

| 本体与命令 | 指定门 | 结果 |
| --- | --- | --- |
| Fetch，原生 13 维命令 | 冰箱 | 两条均满足源任务判据。第 29、23 步达到门开启条件。轨迹 1（本地 `outputs/reference/robocasa_prepare/shared-open-fetch-native-gpu-reset-20261204/episode/result.json`） · 轨迹 2（本地 `outputs/reference/robocasa_prepare/shared-open-fetch-native-ep2-20261204/episode/result.json`） |
| Fetch，共同手、夹爪与底盘命令 | 冰箱 | 同两条均满足源任务判据。使用目标末端和实时本体状态解有界 IK。头部和躯干升降使用轨迹原命令。分别录得 7、4 帧夹指与目标门接触力。轨迹 1（本地 `outputs/reference/robocasa_prepare/shared-open-fetch-common-gpu-20261204/episode/result.json`） · 轨迹 2（本地 `outputs/reference/robocasa_prepare/shared-open-fetch-common-ep2-20261204/episode/result.json`） |
| G1 Dex3，原生 SONIC 命令 | 冰箱 | 3/3 末步达到指定门开启条件，其中 1/3 满足原生连续保持判据。各例都有手指与门接触。机身相对初始位置最大平移分别约 17.8、15.5、12.3 cm。轨迹 0（本地 `outputs/reference/robocasa_prepare/shared-open-g1-fridge-stack-20261204/episode/result.json`） · 轨迹 1（本地 `outputs/reference/robocasa_prepare/shared-open-g1-IThorKitchenOpenFridge-1-20261204/episode/result.json`） · 轨迹 2（本地 `outputs/reference/robocasa_prepare/shared-open-g1-IThorKitchenOpenFridge-2-20261204/episode/result.json`） |
| G1 Dex3，原生 SONIC 命令 | 柜门 | 2/3 末步达到指定门开启条件，其中 1/3 满足原生连续保持判据。轨迹 0（本地 `outputs/reference/robocasa_prepare/shared-open-g1-IThorKitchenOpenCabinet-0-20261204/episode/result.json`） · 轨迹 1（本地 `outputs/reference/robocasa_prepare/shared-open-g1-IThorKitchenOpenCabinet-1-20261204/episode/result.json`） · 轨迹 2（本地 `outputs/reference/robocasa_prepare/shared-open-g1-IThorKitchenOpenCabinet-2-20261204/episode/result.json`） |
| G1 Dex3，共同腕和夹持命令 | 冰箱及柜门 | 仅以有界 IK 重建原生控制器的双臂目标，沿用 SONIC 的腿和腰。两条冰箱和一条柜门均未触发开门条件。冰箱轨迹 1 仍有 17 帧手指接触，柜门测试没有检测到手指接触。三次各自的最大腕部 IK 拟合残差为 0.48、0.38、0.80 m，同时机身位移改变。此组合需要不同的控制方式。冰箱 0（本地 `outputs/reference/robocasa_prepare/shared-open-g1-fridge-shared-replay-0-20261204/episode/result.json`） · 冰箱 1（本地 `outputs/reference/robocasa_prepare/shared-open-g1-fridge-wrist-1-pinned-20261204/episode/result.json`） · 柜门 0（本地 `outputs/reference/robocasa_prepare/shared-open-g1-cabinet-wrist-0-pinned-20261204/episode/result.json`） |
| G1 Dex3，按记录腕姿锚定共同命令 | 冰箱及柜门 | 取两条原生回放成功的轨迹，改用每帧记录中的腕姿作为增量基准。两条仍未开启对应门。最大腕部位置拟合残差分别为 0.35、0.33 m。可用 `G1_RECORDED_WRIST_ANCHOR=1` 复跑此诊断。冰箱 1（本地 `outputs/reference/robocasa_prepare/shared-open-g1-fridge-recorded-wrist-1-20261204/episode/result.json`） · 柜门 0（本地 `outputs/reference/robocasa_prepare/shared-open-g1-cabinet-recorded-wrist-0-20261204/episode/result.json`） |

同一模拟器已另行加载 LocoManiLab 的 AMO 公开控制器，固定双臂并输入纵向速度。两次反向命令产生对应方向的运动。$-0.12$ 与 $+0.12$ m/s 各持续 1.6 s，对应局部位移约 $-0.100$ 与 $+0.132$ m。停止阶段仍会发生运动。结果证明已有可调用的显式速度接口，抓持开门要与运动联合测试。[AMO 试验脚本](../tools/reference/probe_g1_amo_velocity.py) · AMO 速度证据（本地 `outputs/reference/robocasa_prepare/g1-amo-velocity-probe-20261204.json`）

这些回放用于验证控制链、数据语义与指定铰链的物理接触。一个任务的连续保持条件由源端评价器定义，门状态接口只需二元结果。这里使用的是源模拟器，项目 Isaac 的传感器和资产需要独立验证。2026-12-12 已确认实机为原厂 Dex3-1。42 条第三方 Dex3 实机冰箱数据已保留，需先澄清命令字段及配准才能进入共同训练。实机字段核对（本地 `outputs/reference/robocasa_prepare/g1-telelab-real-open-schema-audit.json`） · [G1 采集与训练](G1_DEX3_OPEN.md)

## 共享输入与初始化的已核对范围

- 80 维 OpenPI 基座初始化记录约 5,015 万可训练参数；物理 G1 native80 与 packed32 布局都可逐位恢复源监督，native80 在冰箱与柜门有物理正例。两种共享腕姿诊断未达到开门判据。[初始化](evidence/pi05-shared-native80-initialization-20261206.json) · [布局核对](evidence/g1-sonic-layouts-audit-20261206.json) · [冰箱](evidence/g1-dex3-native80-fridge-20261207.json) · [柜门](evidence/g1-dex3-native80-cabinet-20261207.json)
- Fetch 新入口的原生回放在第 29 步打开指定冰箱。32 维未微调基座已完成双视 Fetch 与单视 G1 合批前向，改动无效图像槽的动作输出最大差均为 0.0。[Fetch 复验](evidence/fetch-native-fridge-20261207.json) · [混合观察](evidence/pi05-open-observations-20261207.json)
- 视频、Parquet、动作时钟和尾窗用 Panda 与 G1 源记录做过文件回环。目标 Isaac 的相机、物理示范、混合训练梯度和共同权重闭环仍待项目验收。G1 的实机控制与模型表现按实际 Dex3 设备配置另验。[文件链路](evidence/isaac-open-dataflow-file-probe-20261206.json) · [操作数据与测试](DATA_AND_EVALUATION.md)
