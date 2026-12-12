# Docker 开发环境

服务器已有 Docker、NVIDIA 驱动和 NVIDIA Container Toolkit 时，按任务选用 Isaac Sim 5.1 或 OpenPI。两份 Dockerfile 只安装环境依赖。源码和数据在启动时按宿主绝对路径挂载，宿主修改代码后重新运行对应命令即可。无需安装宿主 Python 或检出 Co-NaMa。

在宿主仓库根设置两个路径。已有同名镜像时跳过 build，已有容器时用文末的重新进入命令。

```bash
export REPO_DIR="$(pwd -P)"
export DATASET_DIR=/data0/dataset  # 换成已有数据根
mkdir -p -m 2775 outputs
```

## Isaac Sim 5.1

RTX 采集机使用 [Dockerfile.isaac](../Dockerfile.isaac)。镜像保留 SDK 自带的 Python，另装 FFmpeg 和 curl。确认接受 [NVIDIA Isaac Sim 许可](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html) 后启动。

```bash
# 宿主
tools/docker_isaacsim.sh build
ACCEPT_EULA=Y tools/docker_isaacsim.sh run
```

```bash
# 容器，先查本体及配置
cd "$REPO_DIR"
/isaac-sim/python.sh -m tools.preflight
```

按[采集机资源准备](ISAAC_OPEN.md#从空数据根准备采集机)配置资产并创建 `config/fetch-cabinet.toml`。在 Isaac 容器中检查作业，通过后启动 worker。

```bash
/isaac-sim/python.sh -m tools.preflight --job config/fetch-cabinet.toml
/isaac-sim/python.sh -m src.isaac_worker --gpu 0
```

等到 worker ready，另开宿主终端，在同一容器内执行客户端。

```bash
docker exec -it open-skill-isaacsim bash
cd "$REPO_DIR"
/isaac-sim/python.sh -m tools.isaac_open --job config/fetch-cabinet.toml inspect
```

一次客户端连接结束后，worker 也退出。下一次重新运行 worker 命令，批次内可连续 reset。容器使用 `isaac-sim` 用户和宿主主组，需能读取资产、写入 `outputs/`。已有目录请检查属组和组写权限。发布示范时另需 `$DATASET_DIR/open_skill/` 的写权限。

## OpenPI 训练与推理

A100 训练、策略推理和 ManiBridge 离线开发使用 [Dockerfile](../Dockerfile)。镜像安装固定版本的 OpenPI 及依赖。默认使用 GPU 0，需要换卡时在 run 前设置 `OPEN_SKILL_GPUS=device=1`。

```bash
# 宿主
tools/docker.sh build
tools/docker.sh run
```

```bash
# 容器
cd "$REPO_DIR"
python -m unittest discover -s test
python -m tools.open_data sources --plan pi05_base tokenizer
python -m src.pi05 --help
```

需要共同微调时才[准备基座、分词器和示范](MULTISERVER.md#公开来源)。仅调试交接记录无需下载基座。运行真实闭环时，Isaac 容器运行 worker，OpenPI 容器运行带策略回调的客户端。两者应在同一台机器上挂载同一工作树，通过 `outputs/isaac-open.sock` 连接。

## 重新进入

```bash
# 容器已停止时，按需选一条
docker start -ai open-skill-isaacsim
docker start -ai open-skill-openpi

# 容器运行中，按需选一条
docker exec -it open-skill-isaacsim bash
docker exec -it open-skill-openpi bash
```

进入后执行 `cd "$REPO_DIR"`。启动脚本对两个根目录使用可写挂载。若服务器已有自己的挂载安排，可直接复用相应环境。镜像名可用 `OPEN_SKILL_ISAAC_IMAGE`、`OPEN_SKILL_IMAGE` 指定。
