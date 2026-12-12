# Docker 环境

仓库提供两份独立的环境安装配方。Isaac 环境用于物理采集与闭环，OpenPI 环境用于训练和策略服务。两份配方均从 `open_skill` 工作树构建。运行时按任务显式挂载源码、数据、权重与输出，容器内保留宿主绝对路径。进入容器后再切到实际工作的仓库。源端参考回放也可以继续用宿主的 `.venv/`。 [跨服务器运行](MULTISERVER.md) · [本机参考回放](REPRODUCIBILITY.md)

## OpenPI 训练与推理

根目录的 `Dockerfile` 固定 Python 3.11、RoboCasa OpenPI 的 revision 和上游 `uv.lock`。依赖从临时的上游检出安装为非 editable 软件包，默认入口是在 `/` 打开的 Bash。`tools/docker.sh` 只是可选的构建入口，可通过 `OPEN_SKILL_IMAGE` 指定标签。

```bash
tools/docker.sh build
```

已有容器可用 `docker exec -it open-skill-openpi bash` 进入。新建容器时按需要选择挂载。示例中的目录由各服务器指定，均使用已存在的宿主绝对路径。`WORKSPACE` 可以是包含多个仓库的父目录。

```bash
# 在仓库根填写好 DATASET_DIR 后，可从两个本机根推导其他目录。
WORKSPACE="$(pwd -P)"
CHECKPOINT_DIR="$WORKSPACE/checkpoints"
OUTPUT_DIR="$WORKSPACE/outputs"
OPENPI_DATA_HOME="$WORKSPACE/.venv/openpi-cache"
mkdir -p "$CHECKPOINT_DIR" "$OUTPUT_DIR" "$OPENPI_DATA_HOME"
docker run -it --init --name open-skill-openpi --network host \
  --gpus 'device=0' --shm-size 8g --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$WORKSPACE,dst=$WORKSPACE" \
  --mount "type=bind,src=$DATASET_DIR,dst=$DATASET_DIR,readonly" \
  --mount "type=bind,src=$CHECKPOINT_DIR,dst=$CHECKPOINT_DIR,readonly" \
  --mount "type=bind,src=$OUTPUT_DIR,dst=$OUTPUT_DIR" \
  --mount "type=bind,src=$OPENPI_DATA_HOME,dst=$OPENPI_DATA_HOME" \
  -e "DATASET_DIR=$DATASET_DIR" -e "CHECKPOINT_DIR=$CHECKPOINT_DIR" \
  -e "OUTPUT_DIR=$OUTPUT_DIR" -e "OPENPI_DATA_HOME=$OPENPI_DATA_HOME" \
  open-skill:openpi
```

`OPENPI_DATA_HOME` 指向可写的 OpenPI 资产缓存，已准备的 tokenizer 可以复用。若权重路径通过符号链接指向工作区以外，挂载实际目标目录并在命令里使用实际路径。运行只需要推理时可按实际输入减少挂载。

```bash
# 容器内，按工作树的实际路径进入仓库。
cd /absolute/path/to/workspace/open_skill
python -m tools.reference.serve_robocasa --policy atomic65 \
  --checkpoint "$CHECKPOINT_DIR/pi05-atomic65-35000" --port 18765
```

同机参考客户端用 `127.0.0.1` 连接策略服务。若需直接执行上游 OpenPI checkout 里的脚本，可显式挂载 `config/sources.toml` 所登记 revision 的检出目录，并用镜像的 Python 运行脚本。 [RoboCasa 参考客户端](REPRODUCIBILITY.md#robocasa--pandaomron)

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
docker run -it --init --name open-skill-isaacsim --network host \
  --runtime=nvidia --gpus all --shm-size 8g \
  --user "isaac-sim:$(id -g)" --entrypoint /bin/bash \
  -e ACCEPT_EULA=Y -e NVIDIA_DRIVER_CAPABILITIES=all \
  --mount "type=bind,src=$WORKSPACE,dst=$WORKSPACE" \
  --mount "type=bind,src=$DATASET_DIR,dst=$DATASET_DIR,readonly" \
  --mount "type=bind,src=$OUTPUT_DIR,dst=$OUTPUT_DIR" \
  -e "DATASET_DIR=$DATASET_DIR" -e "OUTPUT_DIR=$OUTPUT_DIR" \
  open-skill:isaac-5.1
```

若采集机的旧版 NVIDIA Container Toolkit 没有挂载 OptiX 降噪资源，且宿主存在 `/usr/share/nvidia/nvoptix.bin`，可以为该机器加同路径只读挂载。在容器内运行 `src.isaac_worker`，客户端通过 Unix socket 接入物理执行。 [worker 启动、资源和回放](ISAAC_OPEN.md) · [系统接入](CONAMA_INTEGRATION.md)
