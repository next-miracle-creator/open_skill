# OPEN 仿真示范生成与开源资源

2026-12-07。本文记录在项目 Isaac Sim 上生成第一条及批量物理开门示范的路线，以及可继承的开源代码、专家、数据和资产。目标是用本期五款 Isaac 本体的 `OpenCabinet`、`OpenFridge` 数据共同微调一份 π₀.₅，随后冻结策略研究 ManiBridge。当前只采仿真。Fetch、Galaxea R1 Pro、Stretch SE3、Panther MH3 Pro 和 Unitree G1 纳入本期，Galbot G1（One Golf）延期。已有源端物理回放和训练准备见[参考实验](REFERENCE_RESULTS.md)。

交给搜索和 ManiBridge 的可用技能、MoMa-LLM 等方法的实现差异、目标绑定与自主能力验收见[物理 OPEN 技能](OPEN_SKILL.md)。本页维护示范生成、扩量和公开资源的细节。

2026-12-12 已确认 Unitree G1 实机使用原厂 Dex3-1。动态 Isaac 资产、同手型两类门、按覆盖增广和联合试训见 [G1 专项设计](G1_DEX3_OPEN.md)。

## 五款本体的共同采集设计

**这是一套共享任务、配对场景与数据管线，覆盖五款本体 × 两类门的十个实验单元。** 计划从同一份 `pi05_base` 训练并选出一份共同权重。所有本体都要贡献目标 Isaac 中的真实动作与部署观测。Fetch 和 G1 各有源端证据，可用来尽早排除两种很不同的控制接口故障。R1 Pro、Stretch 和 Panther 的物理资产准备应同时推进。

### 哪些条件共享，哪些由本体决定

| 时点 | 五款本体共同使用 | 各本体部署单独配置 |
| --- | --- | --- |
| 任务与场景 | 指定柜门或冰箱门扇、闭门初态、门局部坐标、把手的可抓区域、布局和目标指令、同门实例标准化的稳定开态。 | 进场参考、站位、偏航、身体和工作手预置、可执行的局部移动范围。 |
| 近身操作 | 接近、建立抓持、试拉验证、沿目标铰链拉动、释放退出。各本体的已有控制端可维持支撑与承力，并执行许可范围内的局部调整。 | 候选抓持筛选、实际 TCP、低层控制和关节许可。本体按现有能力使用站姿、手臂、升降、伸缩、底盘位姿保持或局部退让，沿轨迹记录。 |
| 观察 | 按主视和工具视辨认槽位、同一任务指令模板、同一事件时间线。 | Fetch、Stretch 按主视加工具视策划。R1 Pro、Panther、G1 按单主视策划。双臂机工作侧及镜头由部署绑定，无对应槽时显式掩码。 |
| 监督与裁判 | 动作同时关联提交前的观察、实际生效时点和结果。共享目标门、开闭裁判、终局、错门、回弹等事件词汇。 | 原生命令顺序、坐标系、单位、速率、工作手与状态格式。连续关节角、接触和目标几何可供教师与诊断，技能 API 交还开／闭证据。 |

在共享门上，同一资产的尺寸、轴、转向、碰撞与判据冻结。判据和保持时间按门资产可用于调查的开态制定，由该门上的五款本体共用。这里的角度是离线裁判，不要求策略预测它，也不增加主系统门态维数。配对到相同的目标、初态和动作阶段即可。同一 `q`、TCP 轨迹或手指都要碰到同一个点，会系统性压低某些本体的合理能力。

### 逐本体的可执行入口

| 本体 | 已有依据 | 在目标 Isaac 中怎样取得两类门示范 | 先排查的瓶颈 |
| --- | --- | --- | --- |
| **Fetch** | ManiSkill-HAB 冰箱有源端控制及本地物理正例。`fetch_physics/control_v2.usda` 的夹指有行程。 | 以活动双指、升降和单臂控制建立基准。先跑与源任务接近的冰箱，再用同一几何教师生成普通铰链柜门。主要检验原位拉门，必要时现成轮控提供小范围撤离。以主视和工作腕视记录。 | 冰箱能抓到但在开到一半时用尽臂余量。HAB 的另一个相关任务是滑动抽屉，可参考骨架与控制，普通柜门仍需真实接触示范。 [ManiSkill-HAB](https://arxiv.org/html/2412.13211) · [源回放](REFERENCE_RESULTS.md#shared-open-replay) |
| **Galaxea R1 Pro 2026** | BEHAVIOR 的 R1 Pro 数据、控制和活动夹爪可参考，可从仿真复合任务切 `open door`。本项目搜索 USD 的夹指为零行程。 | 先准备匹配本体版本的可动末端与 TCP，验明开、合和受力方向。躯干选能覆盖两类门的常用姿态，固定一只工作手，另一只手保持已定义的停放位，主视用实际标定。确需启用另一手时，把该模式与工作侧一起记录，并用统一的绑定规则在训练和部署选取。 | 确认数据与控制来自兼容的 R1 Pro 版本。OmniGibson 物理 `OPEN` 的 starter 入口当前不能供现成专家，适合复用数据、关节接口和几何工具。 [BEHAVIOR 数据](https://behavior.stanford.edu/challenge/dataset.html) · [本体文档](https://behavior.stanford.edu/omnigibson/robots.html) |
| **Stretch SE3** | MOSART 在 RE2 上验证过侧向开铰链柜。SE3 的工作腕、伸缩、升降和工具相机有厂商接口，已核对的本地夹指仍为零行程。 | 用真实可动的 SE3 SG3 或与实验硬件确认匹配的末端。以侧向站位、升降、伸缩和腕姿生成参考，优先选拉动全过程落在自然运动区域的柜门和冰箱。主视和工具视按实际光学位姿记录。 | 侧向可达是它正常的执行方式。宽门或某一段圆弧可能超出伸缩与腕部覆盖。先移至更合适的交接位，必要时才用已有的短程轮控。 [MOSART](https://mosart-system.github.io/webpage/) · [Stretch 3 硬件](https://docs-arch.hello-robot.com/latest/hardware/hardware_guide_stretch_3/) |
| **Panther MH3 Pro** | 厂商交付可用于建立移动底盘、升降、双臂和头部的命令接口。搜索版 `gripper3` 手指链为固定关节。 | 优先取得与实机相符的活动末端描述、驱动方式与开闭反馈，标定实际 TCP。用单工作臂、常用升降和头部预置尝试两类门。对低柜先检查相机实际可见性。可借预抓取筛选、沿 TCP 接近、回读夹指，以及执行后检查的已有抓取流程。 | 低柜在名义主视下可能看不见，且目前的末端模型无法给出真实夹持。补齐末端和光学能力后，以交接位和实际轨迹实测。下一台相机或下一侧手仅在闭环证明必要时单独对照。 厂商资产与接口核对（可选参阅 `Co-NaMa/docs/ISAAC_PREPARATION_AND_ASSETS.md#5-panther-交付与真机确认`） |
| **Unitree G1＋Dex3-1** | 两类门各 51 条同手型源仿真数据，已有原生 SONIC 物理回放正例，项目也有动态 Dex3 USD 候选。 | 通过已有站姿控制，由名义到位姿态交接，闭环拉门并验收到退出。先核对 SONIC `v1_1` 的 64 维 token 和双手各 7 维命令，再在目标 Isaac 重算和执行新参考。采用单头视。 | 分开查站稳、手夹持、身体跟踪和源图像差异。搜索导航可沿用下肢简化，物理开门时用有明确权限的现成控制器。 [G1 专项设计](G1_DEX3_OPEN.md) |

### 用两类场景覆盖，保持成对比较可解释

1. **共享门资产的成对场景。** 从实际住宅、厨房或其他可独立加载的物理资产挑取同一能被多本体使用的柜门和冷藏门。优先选择多人可接近的路径和可用把手。作为建库预算，建议每类先找若干候选，争取至少两扇不同资产都能被多台执行，多实测门和本体之间的覆盖。为同一门规定普通环境，以及带一个可说明的干预的布局，如工作侧遮挡、门扇扫掠受限或侧向站位被占。每款本体从各自正常手、观察和基座策略定义 `q_arr`。能够正常工作的一族起点与偏移方向按门局部坐标描述，可比较站位前后变化。共享资产由几何和物理调试选择，不使用待训练 VLA 的结果筛站位或筛掉难例。
2. **本体自然适用的门与布局。** Stretch 的侧向进入、可能需要抬升的轮式双臂，以及 G1 可稳定承力的门高可有独立样本。专有布局和配对组都覆盖两类门。若某个门扇只有部分本体能开，记录哪些本体进行了合法可交接的尝试，以及哪里证实不可达或尚待验证。按 `门实例 × 本体` 留覆盖信息。报告共享子集和本体自然子集各自的结果与分母。允许共同可行域为空的子场景出现在全量结果。
3. **在全语料上统一留出。** 同一门资产族、住宅/布局实例和父示范增强按组入训练或测试。某个柜体给 Fetch 作测试时，也避免出现在 G1、R1 Pro 的训练或源增强中。另设已见门的新站位切片，用每台实测进场偏差确定扰动范围。对完全未见本体的迁移可另做实验。最终交付的主指标仍是一份权重在五款已参加联合训练的本体上，面对留出的门、布局与站位的实际表现。

本机可直接用 `$DATASET_DIR/search_homes_v2/scenes/<house>/scene.json` 的关节绑定选候选。读取三套住宅的清单得到 **6 个门布置，但只见 3 种资产标识**。三个冰箱绑定都用 `refrigerator_5ab34dac351f0bd42073c9b554da6317` 与 `Fridge_25_joint`。柜门在 `house_001` 和 `house_003` 用同一 `shelf_9400b588b59ec7da970b822f9ea81652`，`house_002` 则用 `chestofdrawers_1cd6d294aeca0b72a858eb7b093b1779` 的一扇转动门。`search_homes_soda_v3` 冰箱用例也沿用该冰箱标识。这批很适合做共享物体、多住宅布局的配对。做未见冰箱评测还须额外准备独立冰箱资产，柜门也建议从同源或其他库补物理不同的独立门族。现有清单有实际目标关节和把手路径，要另验把手和门扇的物理接触、驱动和摆动空间。搜索用 `inspection_position` 服务观察，可作为参考，物理执行的成功判据由本项目另验。 现有住宅交付（可选参阅 `Co-NaMa/docs/ISAAC_PREPARATION_AND_ASSETS.md#61-当前-molmospaces-交付2026-12-04`） · [可补充的 MolmoSpaces 资产](https://github.com/allenai/molmospaces) · [UniDoorManip](https://github.com/sectionZ6/UniDoorManip)

配对思想有直接文献支持。Data Analogies 在改变机器人结构时发现匹配目标和执行意图的示范比无结构地扩量更有效。ReEmbody 从源端抽取接触与时序，再为新本体生成控制并用目标相机重新录制；该工作用各目标控制端与策略，提供的是跨本体数据转换和评价依据。MolmoB0T 的铰接专家用抓持候选、可行接近和实际执行，适合作为自动教师设计来源。我们先配对门和碰触事件，用普通监督学习比较配对采集的收益。 [Data Analogies](https://arxiv.org/html/2603.06450) · [ReEmbody](https://arxiv.org/html/2612.11007) · [MolmoB0T](https://arxiv.org/html/2603.16861)

### 如何批量执行和转运

| 顺序 | 输出和验收 |
| --- | --- |
| 采集 | 工作者按本体的同一部署配置获取多扇门和站位，先按兼容的本体、资产、观测和时钟分批。作业有门、实际起点、控制模式、父示范和尝试 ID。物理和图像同一时钟，命令使用执行前观测。所有失败保留轻量记录，可为难复现案例保留视频。 |
| 检查 | 先检时钟、动作顺序、有效关节、相机命名、尺寸与同步。抽查交接看得清目标、合指与起拉的画面。确认只在复位设置门态，技能结束时目标门经实际接触打开并稳定。 |
| 回放 | 首次本体部署、控制或资产版本改变时复跑原生命令，比较实际初态、连续开态、释放与退出。扩大批次后优先回放新门族、边界起点和接触不确定的轨迹，并按分组抽样。原轨迹及其命令重放共用父示范。 |
| 转换、发布 | 复用现有 `tools.open_data`。版本里登记机器人／控制配置、任务与指定门、门族、场景和父示范、视角、控制时钟和数据划分。发布训练数据只用成功且动作/视觉核验通过的片段。原始命令、派生关系与失败分布保留用于复盘。[批次审核发布](ISAAC_OPEN.md#批次与审核)保留分组。格式 2 支持跨分片留出校验。 |

RTX 8000 一批可只处理一种本体和若干门，以合格轨迹／GPU 小时估计吞吐量。整批按同一作业配置在不同服务器重现，作业和快照版本引用 `$DATASET_DIR` 与实际项目路径。五台无须同时在同一进程加载。建议对十个单元各先有独立的可回放种子，然后以 25、50、100 条有效轨迹／单元作为拟议的嵌套试训预算，即约 250、500、1,000 条目标 Isaac 轨迹，并随每格闭环和边际覆盖调整。多个增强来自同一母轨迹时，单列有效多样性。Fetch 或 G1 的源域条目不能填补其他三台的 Isaac 正例。 [现场命令](ISAAC_OPEN.md) · [跨机发布](MULTISERVER.md) · [共同训练与验收](DATA_AND_EVALUATION.md)

## 采集主线

**用本仓的独立 Isaac Sim 5.1 环境加载局部物理场景，在实际目标本体上批量执行并验收。** 常规柜门、冰箱门由读取门几何和接触反馈的程序教师直接生成。G1 优先复用已验证的原生身体与手部执行链，采用相同的目标门、观测录制与验收。已有专家和少量仿真示教可为任一组合建立正例。Isaac Lab Mimic 2.3 用于把可重放的正例扩到相近布局，是否接入由目标域覆盖和吞吐量决定。所有数据进入同一采集与发布流程，本期五款本体都要在同样的三项标准下完成两类门。**指定门由物理接触打开，记录的命令能在对应本体使用，部署观测能支持相应动作。**

| 路线 | 开源依据与可直接继承的部分 | 在项目中的定位 |
| --- | --- | --- |
| **程序教师直接生成** | RoboTwin 开微波炉有资产接触点、铰链反馈和重抓源码；MolmoB0T 为轮式 RB-Y1 公开抓持到铰接运动的生成器；ArticuBot 给出把手区域采样与接近筛选。 | 默认生产方式。共用目标门和阶段逻辑，用各本体已有控制器在项目门上执行。标注一次门资产，可直接覆盖不同停靠 q、门布局和障碍条件。首轮用 Isaac Sim 自带运动接口及本体已有控制器，软硬件适配以实际目标配置为准。 [RoboTwin](https://github.com/RoboTwin-Platform/RoboTwin/blob/main/envs/open_microwave.py) · [MolmoSpaces](https://github.com/allenai/molmospaces#data-generation) · [ArticuBot](https://arxiv.org/html/2503.03045) · [Isaac Sim 5.1 运动生成](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/manipulators/motion_generation_overview.html) |
| **可回放种子 + 物理增广** | Isaac Lab 2.3 官方匹配 Sim 5.1。Mimic 提供录制、回放、按物体对齐和批量执行；SkillGen 还可对自由空间运动重新规划。Lab 有 Galbot 左臂夹爪堆叠和 G1 结合身体控制取放的示例。 | 已有种子且新增需求主要是起点或布局变化时，优先试 Mimic。复用工作手与相近门机构；换门轴、把手轨迹或控制模式时，用目标几何重算拉动，或补同类种子。Galbot 示例保留作框架参考。Unitree G1 示例的 AGILE 接口须与实际采用的身体控制区分。 [Lab 2.3 版本](https://docs.nvidia.com/isaaclab/2.3/references/release-notes) · [Galbot 示例](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html) · [G1 示例](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html#demo-2-data-generation-and-policy-training-for-humanoid-robot-locomanipulation-with-unitree-g1) |
| **复用开源专家和现成仿真数据** | ManiSkill-HAB 有 Fetch 冰箱轨迹和 PPO 专家，LocoManiLab 有 G1/Dex3 两类门的原生命令。RoboCasa365 有两任务，适合继承开门经验。 | Fetch 和 G1 先核对同本体回放；数据源有可复用的执行接口时，在匹配环境重放或继续 rollout。RoboCasa 单列源域，不能填上目标本体的空格。任何跨场景或控制器迁移最终按目标配置物理验收。 [Fetch 专家](https://huggingface.co/arth-shukla/mshab_checkpoints) · [G1 数据](https://huggingface.co/datasets/GammaRobotics/LocoManiLab) · [RoboCasa365](https://arxiv.org/html/2603.04356) |
| **局部状态教师或仿真示教** | ManiSkill-HAB 已展示 PPO 开冰箱，Isaac Lab 提供仿真示教工具。 | 某种抓法或本体很难自动取得首例，可以先用键鼠、SpaceMouse 或在原生栈中生成运动参考。若失败集中在已抓稳以后的接触跟踪，可从近抓持开始训练短程教师，再录制它在目标控制端的执行。由实测失败选择，避免投入六套完整技能训练。 [ManiSkill-HAB §A.4](https://arxiv.org/html/2412.13211) · [Isaac Lab 示教](https://isaac-sim.github.io/IsaacLab/v2.3.0/source/overview/imitation-learning/teleop_imitation.html) |

2026-12-07 核对的 GitHub 公开规模约为 Isaac Lab 8.8k stars、ManiSkill 3.6k、RoboTwin 3.1k、cuRobo 2.1k、RoboCasa 1.9k、独立 MimicGen 0.7k。采用判断以版本兼容、任务源码、原生执行与回放证据为依据。Genie Sim 也发布过 Isaac Sim 5.1 采集和回放，主线发行已转向 6.2，本项目的小规模生成在独立的 5.1 环境开展。AutoData v0.2.0 对应 Sim 6.1 与 Lab 3.0。两者的采集设计可供参考。 [Isaac Lab](https://github.com/isaac-sim/IsaacLab) · [ManiSkill](https://github.com/mani-skill/ManiSkill) · [RoboTwin](https://github.com/RoboTwin-Platform/RoboTwin) · [cuRobo](https://github.com/NVlabs/curobo) · [RoboCasa](https://github.com/robocasa/robocasa) · [MimicGen](https://github.com/NVlabs/mimicgen) · [Genie Sim 发布历史](https://github.com/AgibotTech/genie_sim#readme) · [AutoData 支持矩阵](https://isaac-sim.github.io/AutoData/main/pages/quickstart/support_matrix.html)

RoboCasa365 在使用 10% 目标数据的预训练组成实验中，`Human300` 与 `Human300 + MG60` 的目标厨房跨任务平均成功率分别为 40.0% 和 35.9%，atomic 子组分别为 57.0% 和 56.9%。这个结果限于论文的任务与训练设定。项目用同一批目标 Isaac 站位和门比较程序直接生成、种子整段迁移及分段增广。优先测**新增可用站位和门型、合格轨迹／GPU 小时、首个有效覆盖的工程时间**，训练后再用独立门和站位检测 π₀.₅ 自主执行的收益。 [RoboCasa365 表 4](https://arxiv.org/html/2603.04356#S4.T4)

**工具的接点定在轨迹生成和执行之间。** 独立采集入口负责场景、门、相机、步进和原生控制。教师给出下一步目标，执行端应用本体命令并同步记录。若进行 Isaac Lab Mimic 对照，可在 2.3 兼容环境先用官方流程验证录制、标注、回放和生成。官方 `generate_dataset.py` 要求 `ManagerBasedRLMimicEnv`。项目配置没有该接口时，先复用其参考系变换与片段选择，在本仓 Isaac 采集入口执行并验收。只有批量对照确实需要完整环境接口时，再接入官方生成入口。 [Lab 2.3 官方生成脚本](https://github.com/isaac-sim/IsaacLab/blob/v2.3.0/scripts/imitation_learning/isaaclab_mimic/generate_dataset.py)

## 第一条示范从哪里来

[ArticuBot 与 DoorBot 专题记录](ARTICUBOT_DOORBOT.md)说明如何组合抓持候选、铰链路点和接触反馈，以及为何要单独验收整段原生命令回放。

仿真可以为指定门和机器人提供精确的铰链、把手、身体、接触和门态。程序教师据此给出操作意图，已有控制端将其变成该本体能执行的命令，PhysX 推进接触，独立裁判检查指定门。π₀.₅ 的监督由执行前的部署观测与实际命令配对产生。人工工作主要在门资产、控制接口和成功判据，第一条轨迹可以由程序生成。

RoboTwin 的微波炉任务使用资产接触点、铰链圆弧和有限次重抓。源码还设置了该资产的质量及物理属性，限制夹爪开度。任务页报告的 Aloha-AgileX、Franka-Panda、Piper 生成成功率分别是 96%、59%、2%。其差异体现了本体与控制的适配成本。项目主要借鉴接触反馈、条件化复位和自动验收；生成率的适用范围由源本体与资产决定。[RoboTwin 任务源码](https://github.com/RoboTwin-Platform/RoboTwin/blob/main/envs/open_microwave.py) · [官方任务页](https://robotwin-platform.github.io/doc/tasks/open_microwave.html)

MolmoB0T 的 RB-Y1 更接近我们的移动本体。它筛选抓取，规划接近，针对转动关节计算圆弧，逐个求解路点并物理推进，在失手时尝试恢复。ArticuBot 用把手标注生成多种夹持姿态和可行接近，为跨门族扩量提供参照。本仓可用门局部描述和任务阶段，让多个本体各自通过已有控制器执行。起步从停稳、有利且可交付的站位开单扇门。局部撤步和升降在有需求且实际控制已接好的配置中启用。它们的命令、接触和退出构型一并记录。[MolmoB0T §3.3 与附录 A.4](https://arxiv.org/html/2603.16861) · [ArticuBot §IV-A](https://arxiv.org/html/2503.03045)

## 使用 Mimic 时怎样扩增成功种子

**用同一部署配置下已成功、可重放的完整回合作为种子，再迁移接触前后片段并重新执行。** 种子可由程序教师、匹配的公开专家或少量必要的仿真示教获得。程序的抓持候选覆盖不到某种握法时，可用摇杆、SpaceMouse、键鼠加末端控制，或人选把手后交给脚本拉动。若试用大模型，其输出可作为候选路点和任务提示，经本体控制器执行并由裁判确认后才能入库。对能够连续产出不同起点的程序教师，可以直接批量执行并记录。 [Isaac Lab 2.3 示教与生成手册](https://isaac-sim.github.io/IsaacLab/v2.3.0/source/overview/imitation-learning/teleop_imitation.html)

### OPEN 仍是一个技能，增广时分为抓持和拉开

MimicGen 的 `object_ref` 指每个子段用于对齐动作的**参考坐标系**。一个容器可以有随门运动的把手坐标和固定在柜体上的铰链坐标；同一资产的两个坐标即可表达本项目的两段。候选只换位置和朝向、门和夹持保持一致时，也可以用同一个柜体参考做整段刚性搬运，作为最便宜的基线。两段划分的价值是分别控制抓持对齐和接触延续，外部依然调用一次 `OPEN(O8)`。[MimicGen Task Spec](https://mimicgen.github.io/docs/modules/task_spec.html)

| 增广子段 | 参考和迁移 | 阶段边界 |
| --- | --- | --- |
| 接近并抓住 | 用实际目标门的把手／affordance 局部坐标对齐预抓取、接近方向、闭合位置。腕视和命令在目标配置生成。资产有两个门扇时由同一目标绑定分别得到实际把手。 | 以确认形成有效抓持为切点。可用夹爪实际反馈、手与把手的相对运动及短试拉确认；将试拉放在哪段要统一记录。时间点应与闭合命令生效和第一步有效拉动对得上。 |
| 保持抓持、拉开并退出 | 用固定柜体／关节轴描述门角进度，用实际门扇／把手坐标更新夹持关系。从前一段真实留下的末端、门角、抓持和身体状态开始。开到判据后释放或退出，作为本段末尾。 | 退出时实际指定门满足开启谓词并保持。若已滑脱、门与机身干涉或门回弹，保存原因，按有限重抓或失败结束。 |

普通 Mimic 的子段变换通常取**源子段起点和目标子段起点**的参考物姿态，计算一次变换，将整段末端路点搬过去。Isaac Lab v2.3.0 的源码也按这个方式取源参考帧。把手挂在门上会随门转动；指定 `object_ref` 不会自动让每步沿实测铰链跟踪。只换同一扇门的初始位置或朝向，且接手门角、抓持和本体运动裕量相近时，整段刚性搬运可以先试。铰链侧、把手半径、接手门角、工作手或身体运动变了时，根据目标轴和实测门角生成后续路点，或切到同几何族的种子。活动把手描述的是接触关系，固定铰链坐标描述的是开门弧线。遇到超出种子支持的抓法、硬件限制和接触情况，补种子或重跑程序教师。[Isaac Lab 2.3 变换实现](https://github.com/isaac-sim/IsaacLab/blob/v2.3.0/source/isaaclab_mimic/isaaclab_mimic/datagen/data_generator.py#L432)

### 拼接以真实接触状态为准

1. **首轮从同一条完整种子取两段。** 从其他种子借片段前，先验证工作手、抓持方向和开向一致，以及实际夹持点、相对姿态、门角与身体状态落在第二段可接手的范围。普通 Mimic 的随机分段偏移先设为零或限制在已确认的稳定区间，避免把合指之后的第一步拉动切丢。
2. **夹住之前可补自由空间连接。** 从实测末端到预抓取点的短连接可插值并检查碰撞。遇桌沿或杂物时由局部运动规划补路，例如 SkillGen 用 cuRobo 连接自由空间阶段。已经抓住时保持夹持命令，从实测门角与手位姿沿铰链继续，必要时限制速度和重抓；直接把两段末端做自由空间插值可能横穿抓持约束。不同片段拼接后还原到每个本体控制器并在 PhysX 重跑，重新录图像。
3. **术语按用途确认。** 同事说的 RTC 具体指哪个实现仍待确认。若是 OpenPI 论文中的 Real-Time Chunking，它解决的是部署推理期间旧动作块与新动作块的异步衔接，适合以后测实时控制；离线种子增广这里先使用 Mimic 插值、自由空间规划以及接触段的铰链约束。[Isaac Lab 2.3 连接实现](https://github.com/isaac-sim/IsaacLab/blob/v2.3.0/source/isaaclab_mimic/isaaclab_mimic/datagen/data_generator.py#L489) · [SkillGen 文档](https://isaac-sim.github.io/IsaacLab/v2.3.0/source/overview/imitation-learning/skillgen.html) · [OpenPI RTC 论文](https://arxiv.org/abs/2506.07339)

种子从执行开始前的可交付构型一直录到结束。除了现有视频、状态、动作和运行清单，还要能还原参考帧、末端实测和目标、抓持状态、门角以及阶段边界。普通 Mimic 可从仿真事件生成子段结束信号，并抽样视频确认；最后一段以轨迹结束为边界。需要 SkillGen 时按所选版本另标开始与结束。建议从每个组合少量独立且可重复的正例开始，数量按握法和起点覆盖增加。源轨迹、初态回放和新组合增广各自保留成功与失败次数。HDF5 是对接 Mimic 的导入格式，真实小批量数据仍用项目的输出与发布协议。 [MimicGen 终止信号](https://mimicgen.github.io/docs/tutorials/subtask_termination_signals.html) · [Isaac Lab DatagenInfo](https://isaac-sim.github.io/IsaacLab/v2.3.0/source/api/lab_mimic/isaaclab_mimic.datagen.html) · [项目数据格式](DATA_AND_EVALUATION.md)

## 把教师接到独立 Isaac 场景

### 物理资产与复位

采集作业显式登记机器人和门的 USD、外部资源引用、机器人控制配置与初始构型。可以使用共享资产目录中的 USD，也可以从上游准备独立局部场景。采集器在 Isaac SDK 中加载资产，驱动可见的本体和手，让碰撞与动态铰链产生开门接触。直接置位用于复位，等待根、关节、指爪和控制器状态稳定后才取第一帧。模拟直接交接时按本作业定义的可交付域采样。完整搜索进场及其落点误差在系统接入时另作试验。 [独立环境](DOCKER.md#isaac-sim-51) · [系统接入](CONAMA_INTEGRATION.md)

每个门资产登记门扇与关节绑定、铰链轴和开向、闭门参考、实际限制、门局部的把手区域、可夹方向与离线验收谓词。先为少量资产标好把手区域和几个可试抓法。核对视觉网格与碰撞面、夹指是否有空间包住把手、门在实际控制下能否转动。摩擦、阻尼和回弹按目标资产设置。直接赋门角或使用未部署的吸附约束得到的快照可用于排错，物理监督以目标控制端产生的结果为准。

每个作业绑定一扇有把手的铰链门，柜门和冰箱冷藏室门使用同一套采集接口。采集覆盖把手可辨、有可到位构型、拉门弧线有余量的局部场景，以及加入家具和杂物干预的场景。已有住宅的门资产可从共享数据目录单独引用，使用不同住宅中的同款家具可检验场景变化，未见门族使用独立资产。平移抽屉适合作为单独的管线检查。 [独立 Isaac 采集接口](ISAAC_OPEN.md)

### 共享任务逻辑与原生命令

| 阶段 | 仿真教师做什么 | 控制与记录 |
| --- | --- | --- |
| 候选与进场 | 从把手局部取若干抓持姿态，检查接近和开至目标附近的整段是否有连续关节解，检查门扇、机器人和局部障碍的空间干涉。 | 复用有授权的构型、IK 和驱动。规划通过后实际执行，取得物理成败。 |
| 接近并闭合 | 按抓持方向接近，合爪，小幅试拉确认目标门随动。 | 记录夹爪命令、反馈、可用接触及 TCP 误差。区分对准失败、夹空、夹到邻物和已接触但门受阻。 |
| 连续拉动 | 依据实测门角和把手相对位姿生成下一小步，监测门进展和手相对门的误差。 | 执行受限的本体目标或增量。异常时有限次重试或重抓。局部撤步及升降使用已部署的控制端。 |
| 结束与退出 | 确认目标门在结束时仍打开，记录错误门、回弹、干扰物变化。 | 搜索接收开／闭与实际退出状态。连续门态、接触用于仿真裁判、生成器和诊断。 |

生成器记录门相对末端意图和实际控制端采用的命令，监督层随部署配置固定。学生输出可以是原生关节目标、底盘指令或运动 token，具体由部署解码器决定。用命令前的 RGB、状态和短指令配对，以 `episode_id + physics_tick` 对齐取图、提交和生效。世界系手位移须考虑底盘命令已经表达的运动，避免同一次移动重复执行。每个模式记录参考系、单位、频率和状态字段，按[主数据合同](DATA_AND_EVALUATION.md)写盘。

教师可以凭真值区分两扇外观相近的门，也可以知道被遮挡的抓持点。训练轨迹还要验收输入中的目标证据。先用正常交接让目标可辨，保留自然短指令或当前画面能核对的目标参照。检查交接、合指和初始拉动时的实际观测。目标无法从输入辨认的轨迹保留作物理诊断。基本示范采集可以独立完成；研究地图噪声与错门时再回放真实导航前缀。

### 各本体的首个接触正例

| 本体 | 先继承什么 | 项目 Isaac 的关键验证 |
| --- | --- | --- |
| Fetch | ManiSkill-HAB 冰箱的原生命令、复位和源物理回放，已有有界 IK 转换正例。 | 优先冰箱，再加单扇柜。活动夹爪、头／腕工作视角和项目控制端需一起验证，覆盖完整拉动与退出。 |
| Galaxea R1 Pro 2026 | OmniGibson 的 R1 Pro 控制接口和活动末端，GalaxeaManipSim 的关节与末端控制。BEHAVIOR 2026 的 `open door` 注释和原始 HDF5 回放可用于按任务切出源示范。 | 核对手、TCP、主视以及分段前后的实际命令和目标门，再接物理教师。所锁 OmniGibson 的 OPEN 实现边界见下表。 [BEHAVIOR 数据](https://behavior.stanford.edu/challenge/dataset.html) |
| Stretch SE3 | Stretch RE2 开柜代码可参考侧向站位、伸缩、升降和握持顺序。 | 核实 SE3 活动夹爪与光学变换，控制命令与可达域按 SE3 核对。 [Stretch RE2 参考实现](https://github.com/arjung128/stretch-open) |
| Panther MH3 Pro | 项目已有底盘、升降、双臂定义和主视。 | 先取得可驱动实配末端、指端碰撞和 TCP，再验两类门。其他轮式双臂的任务阶段和门几何可作借鉴。 |
| Unitree G1 | LocoManiLab Dex3 两类门的原生 SONIC 回放。Unitree 提供 Isaac Lab 接口，NVIDIA SONIC 有全身跟踪路径。 | 并行验证站姿、承力、Dex3 指令和身体控制。采用现有 SONIC 协议时记录实际生成和执行的 64 维运动 token 与双手各 7 维命令。匹配编码器、解码器、手型和控制节拍后，再试将门相对轨迹转为可执行运动。 [Unitree 仿真](https://github.com/unitreerobotics/unitree_sim_isaaclab) · [SONIC 控制栈](https://github.com/NVlabs/GR00T-WholeBodyControl) |

已有 G1 记录中，原生 SONIC 在源环境有两类门正例，直接从腕姿做 IK 覆写双臂的多次实验未达到终局判据。编码长度相同也不足以验证动作接口。若程序腕轨迹经现有身体栈仍无法兑现，先在源环境验证可以重放的原生命令或补可执行的运动参考，再确定目标 Isaac 的部署接口。这条验证可以与 Fetch 并行。[源回放对照](REFERENCE_RESULTS.md#shared-open-replay)

### 本期五款本体共享流程，逐台验收动作实现

同一套执行、记录与验收覆盖本期五款 Isaac 本体。每个后端需要复位并读实际交接、提供工作工具和对象参考帧、通过原生控制执行轨迹、记录实际生效的动作与部署观测。程序教师和分段增广用相同的门任务定义。接入 stock Isaac Lab Mimic 时，环境须提供观测参考、末端目标与动作双向转换以及子任务信号。由本仓的物理采集入口调用匹配的原生控制器执行迁移后的参考运动，再保存新的动作监督。种子池区分**本体与部署模式 × 门型 × 实际抓法**。生成时优先从同本体、同工作手和相近门机构选取源段。 [Isaac Lab Mimic 环境接口](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html)

| 本体 | 怎样获得种子并增广 | 首个应单列的掉点 |
| --- | --- | --- |
| Fetch | 用源冰箱动作或仿真教师／末端示教建立冰箱种子，再补柜门。停稳后用项目手臂和活动夹爪，先试同门的小范围位置和偏航变化。 | 接近可达但开到一半耗尽关节余量，或源夹爪命令与目标控制器范围对不上。 |
| Galaxea R1 Pro 2026 | 用匹配的活动夹爪与原生关节/末端控制录两门种子。按躯干与工作手配置选片段，在目标资产上重放。 | 搜索版夹爪或手型与实际可动端不匹配，或把已有 OmniGibson 符号效果当作物理执行。 |
| Stretch SE3 | 先录侧向工作站位，按升降、伸缩、腕关节与已有底盘的真实控制能力迁移。底盘由部署控制端保持或按许可局部调整。 | 自由六维末端轨迹超出 Stretch 可兑现的方向和高度；需要换站位或投影到控制许可。 |
| Panther MH3 Pro | 补可驱动的实际夹爪和 TCP 后，以固定工作手和实际升降档录两门，先同门小变换。 | 关节指令能执行但夹指无法保持接触，或低柜把手在部署主视下不可辨。 |
| Unitree G1 | 先用仿真 Dex3 的原生回放与已匹配的身体/手部控制栈取得两门种子。首个扩量对照用同门、小扰动和同一握法。对更大变换，用能落地的全身参考重新执行、记录新原生命令。 | 手臂路点几何上成立，身体却失稳或失去承力。若采用 SONIC，生成的末端路点须经兼容参考、编码和执行链，token 不做线性插值，也不沿用到另一手型或控制器。 |

Isaac Lab 2.3 的公开 G1 Mimic 例子证明了取放任务可把末端与已有身体控制结合。文档使用 AGILE 取放控制，不能据此把项目的 Dex3/SONIC 挂成一个普通末端 IK 版本。若用另一已验证的身体控制栈做参考，它有自己的控制模式、命令标注和回放验收。采用哪个模式由项目 Isaac 中能否兼顾可靠接触与后续部署决定。[Isaac Lab 2.3 G1 示例](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html#demo-2-data-generation-and-policy-training-for-humanoid-robot-locomanipulation-with-unitree-g1) · [本地原生／腕姿对照](REFERENCE_RESULTS.md#shared-open-replay)

**本期仿真覆盖验收以五款本体 × 两类门的十格为单位。** 每格在目标 Isaac 配置取得物理正例和原生命令回放证据，再从多种可交付起点和门实例采有效轨迹。汇报目标域实际尝试数、开门数、可回放数、视觉准入和主要失败，并给出实际覆盖的站位、场景和资产。按同一组初始分布比较适用的生成方法。若使用种子增广，另外报告源种子覆盖和未见起点的增加量。Fetch 和 Unitree G1 优先打通轮式与人形。Galaxea R1 Pro 验证轮式双臂的教师复用，Stretch 和 Panther 同样取得各自两类门的证据。合格示范进入同一次 π₀.₅ 共同微调。之后用策略在留出的门和起点上自主执行，选定冻结权重后再采 ManiBridge 的标签。

### 从零星成功到批量发布

1. **让同一批初态检验主线。** 用 Fetch 的一扇冰箱和一扇柜门，固定工作手、相机、初态、控制器和开门裁判，从有利与有合理偏差的站位尝试。比较程序直接生成和同本体种子迁移。先比较整段迁移，再按失败位置试抓持／拉动分段。各路线保留相同的待测起点和可比的尝试预算，并记取得种子的准备时间。Galaxea R1 Pro 在活动末端与控制接口接通后复跑程序路线，Unitree G1 并行验证原生执行链，取得物理正例后再决定可扩增的范围。
2. **按实际行为变化扩域。** 先变化同门的距离、偏航和授权预置，再变化门高、铰链侧、把手形状与门扇扫过的空间。分别加入影响主视、妨碍接近和挡门扇的杂物，保留互不干扰的对照。纹理与视角增加视觉多样性，独立物理次数按真实执行计数。训练与测试按资产家族、场景与父示范分割。
3. **按失败选择下一批。** 同一组多次夹空，先增加抓持候选或改接近；抓住后受阻，查门与机身、环境干涉以及关节和驱动限制；若目标歧义，核对正常起点、相机和指令。保留标签未知、未交接和基础设施失败，以区分数据缺口与有效执行失败。
4. **测合格轨迹每 GPU 小时。** 单常驻 worker 验证复位、相机和 CPU 写盘后，按本体与场景独立派批。状态教师可先少渲染地找候选，从初态按原命令重放成功后再入库同步录像。若重放易因接触和复位微差失败，在首次有效执行同步录制并抽样复验。状态重放可以补视觉资料；验证动作可执行，应从初态按命令推进物理。测复位、规划、步进、渲染、回读与编码后再设并发。[ManiSkill 重放手册](https://maniskill.readthedocs.io/en/latest/user_guide/datasets/replay.html)
5. **记录来源并检验学习收益。** 程序生成、现成专家 rollout、原生公开示范与派生扩增分别登记，派生数据登记父示范及生成器版本。比较增广的学习收益时，使用同一训练预算、相近的目标 Isaac 样本曝光和相同留出集，记录每款本体和门型的自主开门次数／有效尝试。若新数据只重复已有站位或只改善教师通过率，优先补缺少的初态和门族。现成仿真遥操与派生数据保留来源字段。教师成败用于采集诊断，冻结后由 π₀.₅ 自主执行产生 ManiBridge 的正负标签。 [发布目录](MULTISERVER.md) · [ManiBridge 标签](MANI_BRIDGE.md)

## 开源工作核查和接入选择

以下记录以论文、发布页或源码为依据。除已留证的源回放，建议接入的资源仍需在项目环境验证。代码、数据、资产和模型的许可分别按源版本核对。

### 能产生第一条轨迹或补充可执行动作

| 项目 | 核对到的资源 | 在本项目中的用法 |
| --- | --- | --- |
| **ManiSkill-HAB** | 有 Fetch 的冰箱轨迹、复位与控制器，以及公开的 PPO OPEN／CLOSE checkpoints。本地已核对冰箱包 1,000 条，其中 633 条通过本地终态检查。 | 先用同本体冰箱轨迹和专家在源环境重放或继续 rollout。源数据页与项目终态裁判分别记录。Isaac Fetch 的实际接触和柜门验收另取样。 [代码](https://github.com/arth-shukla/mshab) · [数据](https://huggingface.co/datasets/arth-shukla/MS-HAB-SetTable/tree/main/open) · [专家](https://huggingface.co/arth-shukla/mshab_checkpoints) |
| **ManiSkill OpenCabinetDoor-v1** | 官方任务表给出密集奖励与成败条件，Demos 栏为空。 | 可取柜门任务定义、资产和奖励作局部教师参考；Fetch 冰箱的可下载数据应找上面的 ManiSkill-HAB 单独发布。 [ManiSkill 任务表](https://maniskill.readthedocs.io/en/latest/tasks/mobile_manipulation/index.html) |
| **MolmoB0T / MolmoSpaces** | 开源生成器具有抓持、运动规划、铰链路点和恢复。发布数据含移动 RB-Y1 的 `RBY1OpenDataGenConfig` 与 `DoorOpeningDataGenConfig`。生成器与基准运行支持在 MuJoCo，另有 Isaac 资产支持。 | 首选程序教师参考。取任务定义、抓持采样与恢复逻辑，抽读少量源动作、视角与指令。按数据任务和目标部件筛柜／冰箱。复用资产前核对碰撞与许可。 [代码与后端](https://github.com/allenai/molmospaces#data-generation) · [数据](https://huggingface.co/datasets/allenai/molmobot-data) · [RB-Y1 模型](https://huggingface.co/allenai/MolmoBot-RBY1Multitask) |
| **ArticuBot** | 有公开代码。把手采样、IK 和碰撞规划，论文报告生成 42.3k 条。生成使用 Franka 和并联夹爪，依赖仿真资产的把手标注。 | 借鉴从一个把手区域扩出多个有效抓持，并用关节和碰撞筛选。参数按工作手重算；Dex3 用自己的抓持约束。 [论文](https://arxiv.org/html/2503.03045) · [代码](https://github.com/yufeiwang63/ArticuBot) |
| **RoboTwin 2.0** | SAPIEN 中的脚本专家、多本体生成成绩及微波炉任务源码。 | 借用沿轴闭环、有限重抓和自动验收种子的逻辑。逐类门登记物理与终局判据。 [任务源码](https://github.com/RoboTwin-Platform/RoboTwin/blob/main/envs/open_microwave.py) · [任务文档](https://robotwin-platform.github.io/doc/tasks/open_microwave.html) |
| **UniDoorManip** | 包含柜和冰箱的六类门，门体／把手组合、局部轴／姿态标注、集成资产示例与旧 Isaac Gym 采集代码。 | 优先补未见门族和不同把手。抽取小包检查资源许可、门轴和碰撞。URDF→USD 后复查铰链符号、限制、物理碰撞和门态判据。 [代码与数据入口](https://github.com/sectionZ6/UniDoorManip) · [论文](https://arxiv.org/abs/2403.02604) |
| **RLAfford / RoboVerse** | RLAfford 在 Isaac Gym 提供铰接操作任务与学习代码。RoboVerse 论文报告移植了柜／抽屉的开与关、共约 40k 条，并将 UniDoorManip 资产转为 USD。 | 优先核对可下载的柜门子集、原生命令和复位。跨引擎代码可参考资产转换与回放，目标 Sim 5.1 和本体仍需复验。 [RLAfford](https://github.com/hyperplane-lab/RLAfford) · [RoboVerse](https://github.com/RoboVerseOrg/RoboVerse) · [移植说明](https://roboverseorg.github.io/static/pdfs/roboverse.pdf#page=28) |
| **PartManip / RoboGen** | PartManip 用 GAPartNet 部件在 Isaac Gym 训练铰接操作。RoboGen 组合程序原语、规划与 RL，任务例含冰箱冷冻门。 | 参考需学习的短程接触教师和反馈设计。已有两类任务目标，可直接用项目资产和控制端。 [PartManip](https://pku-epic.github.io/PartManip/) · [RoboGen](https://generativesimulation.github.io/) |
| **RLBench / Isaac Lab 状态机** | RLBench 用关键位姿和运动规划生成示范。Isaac Lab 的 `open_cabinet_sm.py` 打开滑动抽屉，多环境各推进状态机。 | 借用任务编排、自动复位与每个环境单独计状态。两类铰链门用实际门轴与反馈。 [RLBench](https://github.com/stepjam/RLBench) · [Isaac Lab 示例](https://isaac-sim.github.io/IsaacLab/develop/source/how-to/run_state_machines.html) |

若稳定抓住后仍反复滑脱，且完整弧线、物理资产和命令限位已核实，可以用仿真接触、手与把手关系、门进展训练从抓持附近开始的短程教师，也可借与该配置匹配的现成专家。ManiSkill-HAB 对 Open Fridge 的 PPO 训练报告 15M timesteps，体现了探索和计算成本。项目优先使用已有专家与程序，学习投入按实测失败环节决定。[ManiSkill-HAB 专家训练](https://arxiv.org/html/2412.13211)

### 现成示范、运动和本体工具

| 项目 | 核对到的资源 | 在本项目中的用法 |
| --- | --- | --- |
| **RoboCasa365** | 两类门、PandaOmron 仿真人工示范与基于源示范的 MimicGen。项目已存人工包、生成归档和原生读取核对。 | 用于源继承对照或抓持片段参考。先取小批核对目标门、Panda 动作重排和生成来源。 [论文](https://arxiv.org/html/2603.04356) · [仿真人工包](https://huggingface.co/datasets/nvidia/PhysicalAI-Robotics-Manipulation-Kitchen-Demos) · [本地证据](REFERENCE_RESULTS.md#atomic65-reuse) |
| **NVIDIA PhysicalAI-Robotics-Manipulation-Kitchen** | 独立于上行 RoboCasa 数据。双臂 Kinova Gen3 在 Isaac Sim 中自动生成的 `open_cabinet` 有 78 条，`open_fridge` 有 193 条。公开 LeRobot 数据有头／双腕 RGB、34 维动作字段，13 维 `observation.state` 存目标物变换和关节真值。 | 优先作双臂源参考，检查把手接近、开门接触以及源动作的可重放性。13 维门真值只用于诊断和配对，若没有独立、可校验的本体状态来源，按明确缺失模式或单独作为视觉／任务参考使用。 [数据卡、字段和数量](https://huggingface.co/datasets/nvidia/PhysicalAI-Robotics-Manipulation-Kitchen) |
| **LocoManiLab** | G1/Dex3 仿真与实机遥操、原生控制器、录制和源评测。项目也探索 Kimodo 提议运动、冻结 SONIC 执行。 | 已有仿真两门可作动作/控制接口参照和可选训练源。运动生成结果的接触、退出、姿态和命令兼容性在目标部署验证。 [项目](https://locomanilab.github.io/) · [数据](https://huggingface.co/datasets/GammaRobotics/LocoManiLab) · [G1 backend](https://github.com/LocoManiLab/g1_backend) |
| **Unitree Isaac Lab / GEAR-SONIC / Isaac Lab-Arena** | 前两者提供 G1 仿真及全身跟踪路径。Arena 有 G1 取放、Mimic 扩增和闭环示例。 | 借站姿、手部和全身命令、执行回读及录制。Arena 的公开例是取放；门接触要在目标配置取得证据。 [Unitree](https://github.com/unitreerobotics/unitree_sim_isaaclab) · [GEAR-SONIC](https://github.com/NVlabs/GR00T-WholeBodyControl) · [Arena 示例](https://isaac-sim.github.io/IsaacLab-Arena/release/0.1.1/pages/example_workflows/locomanipulation/step_2_data_generation.html) |
| **OmniGibson / BEHAVIOR** | 有 Fetch、Stretch、R1 Pro 原生模型、可配置控制器、关节物体和仿真示范。已核对版本的 starter `_open_or_close` 直接抛出未实现异常，symbolic 版本直接设 `Open` 状态。 | 优先复用模型、控制器、抓持采样和资源。物理教师用真实接触实现；引用其它版本或轨迹时核对抓持模式、目标部件、命令和终局。 [机器人](https://behavior.stanford.edu/omnigibson/robots.html) · [锁定版本 starter](https://github.com/StanfordVL/BEHAVIOR-1K/blob/b1979916ec1549b10a4e65e630bc6504a9af1b00/OmniGibson/omnigibson/action_primitives/starter_semantic_action_primitives.py#L302) · [锁定版本 symbolic](https://github.com/StanfordVL/BEHAVIOR-1K/blob/b1979916ec1549b10a4e65e630bc6504a9af1b00/OmniGibson/omnigibson/action_primitives/symbolic_semantic_action_primitives.py#L123) |
| **GalaxeaManipSim / GalaxeaDP** | R1 系列仿真任务、脚本专家、关节与末端控制、LeRobot 转换。Galaxea Open-World 来自实机 R1 Lite。 | 对 R1 Pro 优先借控制与导出工具。当前发布说明未确认有适配项目 R1 Pro 2026 的两类门教师。实机 R1 Lite 数据独立登记。 [ManipSim](https://github.com/OpenGalaxea/GalaxeaManipSim) · [GalaxeaDP](https://github.com/OpenGalaxea/GalaxeaDP) · [R1 Lite 数据](https://huggingface.co/datasets/OpenGalaxea/Galaxea-Open-World-Dataset) |
| **Ego2Sim2Humanoid** | 论文以人类第一人称录像为源，经模拟重建和物理验证得到 G1/Dex3 与 SONIC 的训练轨迹。 | 可参考参考运动转成本体动作后怎样验证。本期可直接用仿真几何，真人视频及重建可留作后续研究。开源与两门覆盖按具体发布核对。 [论文](https://arxiv.org/abs/2611.19196) |

### 可接到生成链中的组件

| 资源 | 使用时点 | 接入边界 |
| --- | --- | --- |
| **Lula / cuRobo** | Fetch 起步使用 Isaac 5.1 的 Lula IK 或已有 IK。接近柜体和杂物时有局部碰撞问题，再试 cuRobo。 | Lula 要对应 URDF、实际关节和 TCP。cuRobo 增加机器人碰撞表示、环境和版本依赖，只承担运动求解，物理接触照常验收。 [Isaac 5.1 运动生成](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/manipulators/motion_generation_overview.html) · [cuRobo](https://github.com/NVlabs/curobo) |
| **PartNet-Mobility / GAPartNet / MolmoSpaces Grasp / AO-Grasp** | 需要独立铰链资产、语义把手区域或更多抓取候选时。 | PartNet-Mobility 需申请访问。GAPartNet 提供部件数据和操作代码，MolmoSpaces 有关节物体抓持资源，AO-Grasp 提供可操作抓持推理。物理执行仍按手、门与把手检查。 [PartNet-Mobility](https://huggingface.co/datasets/sapien-sim/PartNetMobility) · [GAPartNet](https://github.com/PKU-EPIC/GAPartNet) · [MolmoSpaces 抓持资源](https://allenai.org/blog/MolmoSpaces) · [AO-Grasp](https://github.com/stanford-iprl-lab/ao-grasp) |
| **Isaac Lab Mimic / MimicGen** | 在有可重放的本体序列后，扩物体布局和起点。 | 需要源示范及阶段和物体引用。种子可来自我们自己的程序教师，转成所需字段与标注；接触段重新执行，成功后再写入。 [Isaac Lab Mimic](https://isaac-sim.github.io/IsaacLab/main/source/features/imitation-learning/teleop_imitation.html) · [MimicGen](https://mimicgen.github.io/) |
| **SkillGen / DexMimicGen** | 需要新的碰撞感知接近路径或双臂、手的时序扩增时。 | 依赖通过物理验收的种子／子阶段。Isaac Lab 2.3 对应 Sim 5.1，可在独立兼容环境对照。迁移后逐回合验收接触。 [Lab 2.3 版本](https://docs.nvidia.com/isaaclab/2.3/references/release-notes) · [Lab 2.3 SkillGen](https://isaac-sim.github.io/IsaacLab/v2.3.0/source/overview/imitation-learning/skillgen.html) · [DexMimicGen](https://dexmimicgen.github.io/) |
| **NVIDIA AutoData** | 参考轨迹标注、生成配置和统计验收。 | 核对时官方 v0.2.0 支持矩阵是 Isaac Sim 6.1、Lab 3.0、Python 3.12。项目用 5.1，完整试验放在相应的独立环境。 [支持矩阵](https://isaac-sim.github.io/AutoData/main/pages/quickstart/support_matrix.html) · [兼容表](https://isaac-sim.github.io/AutoData/main/pages/quickstart/compatibility_matrix.html) |
| **DemoGen / EgoDemoGen** | 物理轨迹有效后，用于参考物体相对增强、视点变化和辅助视觉预训练。 | 点云、图像与运动的转换可以扩观察支持；本项目动作监督仍依实际接触执行和部署图像验收。 [DemoGen](https://github.com/TEA-Lab/DemoGen) · [EgoDemoGen](https://egodemogen.github.io/) |

## 实施优先级与待验证项

- **先利用现有资产、数据和接口。** 保留本地 Fetch 冰箱和 G1 两类 Dex3 源回放。基于 RoboTwin 的小步接触逻辑、MolmoB0T 的阶段与抓持设计，以及 Isaac 5.1 的 IK 和控制器，取得 Fetch 两门的物理样例。G1 同时验收站姿、手型和实际命令。
- **按缺口接工具。** 门族不够时优先抽取 UniDoorManip 或 MolmoSpaces 的少量独立柜／冰箱。需要同源数据时先抽读 RB-Y1 的两个任务包或运行 ManiSkill-HAB 源专家。接近在杂物中受阻时再引入局部规划；已有可重放种子、起点和布局扩量受限时，再对照 Mimic 或 SkillGen。
- **下一次采集交付的依据。** Fetch 两类门在项目 Isaac 的真实接触、图像与原生命令、实际初态与回放、按起点的生成成功和失败阶段，以及 G1 当前控制接口可用范围。接触资产、控制和同步都通过后发布训练快照，冻结 π₀.₅ 后另采 ManiBridge 数据。[训练与冻结](DATA_AND_EVALUATION.md) · [Docker 入口](DOCKER.md)

新的目标 Isaac 开门正例、外部数据适配及批量生成率仍待实测。
