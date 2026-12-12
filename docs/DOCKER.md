# Docker 环境

仓库提供两份独立的环境安装配方。Isaac 环境用于物理采集与闭环，OpenPI 环境用于训练和策略服务。两份配方均从 `open_skill` 工作树构建。运行时按任务显式挂载源码、数据、权重与输出，容器内保留宿主绝对路径。进入容器后再切到实际工作的仓库。源端参考回放也可以继续用宿主的 `.venv/`。 [跨服务器运行](MULTISERVER.md) · [本机参考回放](REPRODUCIBILITY.md)

只准备当前角色的环境。宿主先完成 [README](../README.md#新服务器快速开始) 的轻量环境和资源检查。下面的 GPU 命令假设 Linux 宿主已配置 NVIDIA 驱动、Docker 与 NVIDIA Container Toolkit，可运行 `nvidia-smi` 和 `docker info`。有现成镜像或已导入离线镜像可跳过 build。执行示例前进入仓库根并导出 `DATASET_DIR`，符号链接指向外部目录时使用实际路径。容器默认从 `/` 进入，挂载只出现在启动示例中。

## OpenPI 训练与推理

根目录的 `Dockerfile` 固定 Python 3.11、RoboCasa OpenPI 的 revision 和上游 `uv.lock`。依赖从临时的上游检出安装为非 editable 软件包，默认入口是在 `/` 打开的 Bash。`tools/docker.sh` 只是可选的构建入口，可通过 `OPEN_SKILL_IMAGE` 指定标签。

```bash
tools/docker.sh build
```

已有容器可用 `docker exec -it open-skill-openpi bash` 进入。新建容器时按需要选择挂载。示例中的目录由各服务器指定，均使用已存在的宿主绝对路径。下例以 `WORKSPACE` 表示当前仓库根。

```bash
# 在仓库根填写好 DATASET_DIR 后，可从两个本机根推导其他目录。
WORKSPACE="$(pwd -P)"
CHECKPOINT_DIR="$WORKSPACE/checkpoints"
OUTPUT_DIR="$WORKSPACE/outputs"
OPENPI_DATA_HOME="${OPENPI_DATA_HOME:-$WORKSPACE/.venv/openpi-cache}"
mkdir -p "$CHECKPOINT_DIR" "$OUTPUT_DIR" "$OPENPI_DATA_HOME"
docker run -it --init --name open-skill-openpi --network host \
  --gpus 'device=0' --shm-size 8g --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$WORKSPACE,dst=$WORKSPACE" \
  --mount "type=bind,src=$DATASET_DIR,dst=$DATASET_DIR,readonly" \
  --mount "type=bind,src=$CHECKPOINT_DIR,dst=$CHECKPOINT_DIR,readonly" \
  --mount "type=bind,src=$OUTPUT_DIR,dst=$OUTPUT_DIR" \
  --mount "type=bind,src=$OPENPI_DATA_HOME,dst=$OPENPI_DATA_HOME" \
  -e "WORKSPACE=$WORKSPACE" -e "DATASET_DIR=$DATASET_DIR" -e "CHECKPOINT_DIR=$CHECKPOINT_DIR" \
  -e "OUTPUT_DIR=$OUTPUT_DIR" -e "OPENPI_DATA_HOME=$OPENPI_DATA_HOME" -e "HOME=$OPENPI_DATA_HOME" \
  open-skill:openpi
```

`OPENPI_DATA_HOME` 指向可写的 OpenPI 资产缓存，已准备的 tokenizer 可以复用。若权重路径通过符号链接指向工作区以外，挂载实际目标目录并在命令里使用实际路径。运行只需要推理时可按实际输入减少挂载。

```bash
# 容器内，确认使用镜像解释器。无需激活宿主 .venv。
cd "$WORKSPACE"
python -m src.pi05 --help
python -c 'import jax; print(jax.devices())'
test -f "$OPENPI_DATA_HOME/big_vision/paligemma_tokenizer.model"
test -d "$CHECKPOINT_DIR/pi05_base/params"
```

`--help` 用于确认 OpenPI 与仓库模块能导入，设备列表用于判断 GPU 是否可见。要做真实基座加载时再运行下面的命令。它会读取完整权重，输出初始化统计，不做训练。只做轻量联调可以跳过。

```bash
run="$OUTPUT_DIR/pi05/base-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$run"
python -m src.pi05 --params "$CHECKPOINT_DIR/pi05_base/params" --output "$run/initialization.json"
```

示例中的数据与权重目录只读。请在宿主做下载、发布、候选模型打包和冻结，或显式为发布进程提供可写输出目录。复跑 Atomic65 等上游模型另外准备对应 checkpoint 和[参考客户端](REPRODUCIBILITY.md#robocasa--pandaomron)。

## Isaac Sim 5.1

`Dockerfile.isaac` 使用 NVIDIA 官方 `nvcr.io/nvidia/isaac-sim:5.1.0`，安装录像编码所用的 FFmpeg，保留 SDK 自带的 Python、Isaac 与 PhysX。默认使用 `isaac-sim` 用户从 `/` 进入 Bash。`tools/docker_isaacsim.sh` 只构建这份环境配方，可用 `OPEN_SKILL_ISAAC_IMAGE` 指定镜像标签。已有同版本官方镜像也可直接替换下例的镜像标签。 [Isaac Sim 5.1 容器](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)

```bash
tools/docker_isaacsim.sh build
```

启动时选择实际要用的宿主路径。输出目录由运行者准备，允许指定共享组写入。在容器内进入 `open_skill` 工作树，用 `/isaac-sim/python.sh` 运行本仓的 Isaac 入口。场景与机器人由任务作业指定，所需 USD 及其外部引用从数据或资产目录读取。

```bash
# 在仓库根填写好 DATASET_DIR，接受 NVIDIA 许可后启动。
WORKSPACE="$(pwd -P)"
OUTPUT_DIR="$WORKSPACE/outputs"
mkdir -p "$OUTPUT_DIR"
# 默认 socket 在此生成。确认目录属组为容器使用的宿主共享组。
test "$(stat -c %g "$OUTPUT_DIR")" = "$(id -g)" && chmod g+rwx "$OUTPUT_DIR"
docker run -it --init --name open-skill-isaacsim --network host \
  --runtime=nvidia --gpus all --shm-size 8g \
  --user "isaac-sim:$(id -g)" --entrypoint /bin/bash \
  -e ACCEPT_EULA=Y -e NVIDIA_DRIVER_CAPABILITIES=all \
  --mount "type=bind,src=$WORKSPACE,dst=$WORKSPACE" \
  --mount "type=bind,src=$DATASET_DIR,dst=$DATASET_DIR,readonly" \
  --mount "type=bind,src=$OUTPUT_DIR,dst=$OUTPUT_DIR" \
  -e "WORKSPACE=$WORKSPACE" -e "DATASET_DIR=$DATASET_DIR" -e "OUTPUT_DIR=$OUTPUT_DIR" \
  open-skill:isaac-5.1
```

进入容器后先检查路径和权限。确认资源和作业已就绪时才启动 worker。

```bash
cd "$WORKSPACE"
test -r "$DATASET_DIR" && test -w "$OUTPUT_DIR"
/isaac-sim/python.sh -m src.isaac_worker --help
# 开始物理检查时执行
/isaac-sim/python.sh -m src.isaac_worker --gpu 0
```

宿主另开终端，从同一工作树重新激活 `.venv/client` 并导出相同的 `DATASET_DIR`。看到 worker ready 后运行 `python -m tools.isaac_open --job config/fetch-cabinet.toml inspect`。如果容器用户无法创建 socket，核对项目父目录的遍历权限、`outputs/` 的属组及组写权限。若宿主和容器使用其他共享组，将示例的 GID 改为双方可用的值。单条命令退出会结束该次 worker 会话。

若采集机的旧版 NVIDIA Container Toolkit 没有挂载 OptiX 降噪资源，且宿主存在 `/usr/share/nvidia/nvoptix.bin`，可以为该机器加同路径只读挂载。在容器内运行 `src.isaac_worker`，客户端通过 Unix socket 接入物理执行。 [worker 启动、资源和回放](ISAAC_OPEN.md) · [系统接入](CONAMA_INTEGRATION.md)
