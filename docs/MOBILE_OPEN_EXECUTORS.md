# 移动操作 OPEN 执行者选型与 ManiBridge 对照

2026-12-12。目标是给交互式物体搜索提供可重复打开指定柜门或冰箱门的技能。Co-NaMa 绑定门实例并选择交接构型，机器人实际到位后调用 `OPEN`。技能可以以本体原生方式协调手、臂、躯干、升降、底盘或支撑；搜索接收门的实际结果、退出构型、端点观测和耗时。打开后如果仍看不清内部，由 `post_open` 处理。正式执行方案已确定为共享 π₀.₅。下表记录选型依据，训练交付由[策略设计](POLICY_CORE.md)维护。

## 代表性路线及其可比证据

| 路线 | 已有工作实际做到了什么 | 我们能借什么 |
| --- | --- | --- |
| 任务空间开门与局部控制 | PR2 的厨房框架在五个真实厨房的 29 个铰接对象上评估。Open Sesame 用切向运动和径向力调节应对未知门轴。MOSART 在 Stretch RE2 上打开未见柜门和抽屉，后续 SVM 用腕视闭环接近小把手，抓住后的全身拉动沿用 MOSART。 | 对应真实移动机器人常用的“找把手、建立接触、沿约束跟随”。以可复用的任务空间几何和本体控制作物理教师。低层有柔顺接口时可以用来提高跟踪容错。 [PR2](https://jsturm.de/publications/data/ruehr12icra.pdf) · [Open Sesame](https://www.csc.kth.se/~ccs/Publications/iros12.pdf) · [MOSART](https://mosart-system.github.io/webpage/) · [SVM](https://arxiv.org/html/2502.13964) |
| 末端目标与身体跟踪解耦 | N²M² 接收来自外部的末端轨迹，分别兑现底盘、躯干升降和末端速度，并用 IK 求手臂配置。公开栈列有 PR2、HSR、TIAGo 模型，MoMa-LLM 的 HSR 实机 OPEN 用它跟踪腕部轨迹。DoorBot 用电流和夹爪反馈支撑短程移动与失败分支。Spot 的商业 SDK 有 `AutoGrasp`、`Warmstart`、`AutoPush` 门服务，自动流程可开通道门并通过。 | 把局部身体协调交给本体层有明确先例。Spot 佐证的是任务接口和工业产品能力，测试对象、完整行为和适用硬件与本项目不同。可复用的是接口边界和控制分工。 [N²M²](https://mobile-rl.cs.uni-freiburg.de/) · [MoMa-LLM 附录](https://arxiv.org/html/2403.08605) · [DoorBot](https://arxiv.org/html/2504.09358) · [Spot SDK](https://dev.bostondynamics.com/docs/concepts/arm/arm_services#door-service) |
| 联合学习手臂与底盘 | Mobile ALOHA 用全身遥操作数据训练双臂移动策略。Adaptive Mobile Manipulation 将末端和底盘速度限制在少数参数化动作中，先 BC 再在线适应，8 个未见对象上报告适应前后 50% 和 95%。MolmoB0T 提供 RB-Y1 仿真教师、可下载的多任务与铰接策略，以及分开的容器 `Open` 和通道门 `Open-door`。其通道门专项模型的实机结果为 2/9 开门，论文记录了硬件故障。 | 采集可允许本体在拉门时配合后撤或调整高度。需要借用 RB-Y1 资源时，先选容器任务的教师与权重。移动策略有前例，真实成功能力随本体、目标和部署明显变化。按现阶段的仿真采集范围，优先准备接触教师与联合微调。 [Mobile ALOHA](https://mobile-aloha.github.io/) · [Adaptive Mobile Manipulation](https://arxiv.org/html/2401.14403) · [MolmoB0T](https://arxiv.org/html/2603.16861) · [生成代码](https://github.com/allenai/molmospaces/blob/main/scripts/datagen/README.md) · [模型](https://huggingface.co/collections/allenai/molmobot-models) |
| 通用操作模型作为可调用技能 | RoboCasa365 以移动机械臂评测 π₀.₅、GR00T N1.5、π₀ 和 Diffusion Policy，并发布权重。SSF 在 RB-Y1 实机交互搜索中用 Diffusion Policy 作为柜门、抽屉技能。REAL 在 ARX LIFT2 上将工具调用分派给独立导航与微调 π₀.₅，附录 `Open` 为 63.3%/120 次，85.3% 对应全部原子技能；其微调使用 980 条实机遥操数据。 | π₀.₅ 有可直接对齐的学术先例，代表性来自同类任务上的公开评测和真实接入。示范预算、单本体成绩和观察配置各有条件。RoboCasa 的公开评测和 REAL 的实机结果为选用这类通用模型提供参照。 [RoboCasa365 §4、附录 G](https://arxiv.org/html/2603.04356) · [官方权重](https://huggingface.co/robocasa/robocasa365_checkpoints/tree/main) · [SSF §IV-B](https://arxiv.org/html/2611.00499) · [REAL 附录 G](https://arxiv.org/html/2607.13653) |

ArticuBot 与 DoorBot 定位进一步落实为生成层和反馈层的参考。ArticuBot 的移动 X-Arm 由人先到位，执行阶段固定底座。DoorBot 的真实回路中，底盘可直接参与拉门。这两种执行都能满足以实际到位构型开始的调用接口。 [源码与论文核对](ARTICUBOT_DOORBOT.md)

## 已定执行与采集方案

1. **正式执行者为一份 π₀.₅。** 从官方 `pi05_base` 出发，用 OpenPI JAX 共享 LoRA 和 80 维动作投影，在同一次训练中学习五款目标本体的两类 OPEN。每款本体绑定自己的相机、可测状态、工作手、原生命令和时钟。通过目标域闭环后冻结同一份权重、归一化与部署协议。 [训练配方](POLICY_CORE.md)
2. **仿真教师服务于这份模型的数据。** 在 Isaac 用已有专家或把手／铰链几何与接触反馈，在本体已有控制端产生物理轨迹，验证原生命令整段回放。公开同任务轨迹通过协议和质量检查后并入训练。教师真值保留在采集与诊断侧。 [采集接口](ISAAC_OPEN.md) · [采集设计](OPEN_DATA_COLLECTION.md)
3. **公开模型和源端控制栈留作已有证据。** RoboCasa、Fetch 与 G1 的原生试验分别用来定位源模型行为、数据时序或控制回放。项目本期工作量集中在目标域示范和同一份 π₀.₅ 的交付。 [本地证据](REFERENCE_RESULTS.md)

底盘停稳表示导航和技能的控制权完成交接。技能开始后可以有局部身体动作。为保持同一 `q_arr` 的比较含义，同一执行者各组选位共享局部移动权限、控制周期、回退与时间预算。对开门过程记录实际身体位移、是否在首次接触前调整、首次接触位置和 `q_after`。如果大量试验在接触前都移动到同一个位置，结果反映的是当地重定位能力；报告它的成功率和重定位成本，单凭终局差值很难判断最初的交接帮助了多少。本体控制端继续负责已有避障和承力能力，论文的起点变量也不需要展开成全身控制轨迹。

## 固定策略怎样比较选位

**把执行能力资格与选位效果分开取数据。** 共同模型先在各部署的独立门实例的多个常规有利位置运行，报告绝对成功、有效尝试分母、错门、退回与超时。最低可用水平由允许的搜索开门成本与重试预算确定，再在验证集确认可行后锁定；对于偏差、遮挡、门扇扫掠等留出情形，保留自然失败。各处普遍打不开说明该部署的 OPEN 能力不足；各处都能开是局部控制策略覆盖广的一项结果，也限制了该条件下交接选位的边际收益。

**正式比较围绕同一份冻结 π₀.₅。** 在同一预交接证据、门、初态族和候选池比较几何站位与 ManiBridge 站位。每个本体内共用其输入输出适配、控制权限、预算和成功判据。报告开门率、按门或布局分组的配对区间、时间、局部位移及实际导航后的有效交接率。五款本体和不同门、布局支持对该固定执行方案的覆盖判断。N2M 与 M4M 的跨模型实验继续作为文献参照。 [N2M](https://arxiv.org/html/2509.18671v2) · [M4M](https://arxiv.org/html/2611.25366v1)

**系统结果继续比较实际搜索收益。** 即使某个部署的打开率接近饱和，不同交接位仍可能带来不同 `q_after`、端点视野、耗时和后续找物选择。用同一执行者作长程对照，同时报告实际门态与柜内证据，区分提高物理成功与更有用的端点观察。面向论文的说法以达到的本体、门实例、环境、执行者和信息权限为准。 [ManiBridge 评价](MANI_BRIDGE.md) · [Co-NaMa 接口](CONAMA_INTEGRATION.md)

文献审查已完成。目标 Isaac 的示范采集、共同微调和目标本体的自主开门验收持续按最新实测登记。
