"""Robot deployment and physical OPEN job descriptions for the native SDK."""

from dataclasses import asdict, dataclass, field
import json
import math
import os
from pathlib import Path
import tomllib

from .deployment import check_profile, load_profile


def dataset_root():
    return Path(os.environ.get("DATASET_DIR", "/data0/dataset")).expanduser().resolve()


@dataclass(frozen=True)
class Camera:
    prim: str
    size: tuple[int, int]
    depth: bool = False
    # A calibrated ROS optical pose relative to the camera prim's parent.
    # Omit this and intrinsics to use an existing, calibrated USD camera.
    position: tuple[float, float, float] | None = None
    orientation_wxyz: tuple[float, float, float, float] | None = None
    intrinsics: tuple[float, float, float, float] | None = None

    def __post_init__(self):
        if len(self.size) != 2 or any(type(v) is not int or v <= 0 for v in self.size):
            raise ValueError("camera size must be [width, height] in positive pixels")
        if (self.position is None) != (self.orientation_wxyz is None):
            raise ValueError("camera position and orientation must be supplied together")
        if self.position is not None:
            pose(self.position, self.orientation_wxyz)
        if self.intrinsics is not None:
            fx, fy, _, _ = vector(self.intrinsics, 4)
            if min(fx, fy) <= 0:
                raise ValueError("focal lengths must be positive")


def vector(values, size):
    if len(values) != size or not all(math.isfinite(v) for v in values):
        raise ValueError(f"expected {size} finite values")
    return values


def pose(position, orientation):
    vector(position, 3)
    if not math.isclose(math.hypot(*vector(orientation, 4)), 1.0, abs_tol=1e-5):
        raise ValueError("orientation_wxyz must be a unit quaternion")


@dataclass(frozen=True)
class RobotDeployment:
    model: str
    articulation: str
    initial_joints: dict[str, float] = field(default_factory=dict)
    position_joints: tuple[str, ...] = ()
    velocity_joints: tuple[str, ...] = ()
    effort_joints: tuple[str, ...] = ()
    position: tuple[float, float, float] | None = None
    orientation_wxyz: tuple[float, float, float, float] | None = None
    tool_prim: str | None = None
    observed_links: dict[str, str] = field(default_factory=dict)

    @property
    def channels(self):
        return {name: tuple(getattr(self, f"{name}_joints"))
                for name in ("position", "velocity", "effort")}

    def __post_init__(self):
        names = [joint for group in self.channels.values() for joint in group]
        if not self.model or not names or any(not isinstance(name, str) or not name for name in names):
            raise ValueError("robot deployment needs a model and named command joints")
        if len(names) != len(set(names)):
            raise ValueError("each native joint must use only one command mode")
        if self.position is not None or self.orientation_wxyz is not None:
            if self.position is None or self.orientation_wxyz is None:
                raise ValueError("robot position and orientation must be supplied together")
            pose(self.position, self.orientation_wxyz)
        if any(not math.isfinite(value) for value in self.initial_joints.values()):
            raise ValueError("initial joint positions must be finite")
        if any(not name.isidentifier() for name in self.observed_links):
            raise ValueError("observed link names must be identifiers")


@dataclass(frozen=True)
class Door:
    articulation: str
    joint: str
    closed_rad: float
    open_delta_rad: float
    direction: int = 1
    closed_tolerance_rad: float = 0.05
    observed_links: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        vector((self.closed_rad, self.open_delta_rad, self.closed_tolerance_rad), 3)
        if self.direction not in (-1, 1) or not 0 <= self.closed_tolerance_rad < self.open_delta_rad:
            raise ValueError("door requires an opening direction and a threshold above closed tolerance")
        if any(not name.isidentifier() for name in self.observed_links):
            raise ValueError("observed door link names must be identifiers")

    def is_open(self, angle):
        return self.direction * (angle - self.closed_rad) >= self.open_delta_rad


@dataclass(frozen=True)
class Asset:
    usd: str
    prim: str


@dataclass(frozen=True)
class OpenJob:
    scene: str
    task: str
    instruction: str
    robot: RobotDeployment
    door: Door
    cameras: dict[str, Camera]
    assets: tuple[Asset, ...] = ()
    physics_hz: int = 100
    step_ticks: int = 5
    reset_ticks: int = 10
    open_hold_steps: int = 3
    profile: dict = field(default_factory=dict)

    def __post_init__(self):
        check_profile(self)
        if self.task not in {"OpenCabinet", "OpenFridge"} or not self.instruction.strip():
            raise ValueError("job must specify OpenCabinet or OpenFridge and a target instruction")
        if self.robot.articulation == self.door.articulation:
            raise ValueError("robot and door must be separate articulations")
        if "main" not in self.cameras or any(not name.isidentifier() for name in self.cameras):
            raise ValueError("job cameras must include main and use identifier names")
        if len({cam.prim for cam in self.cameras.values()}) != len(self.cameras):
            raise ValueError("camera prims must be distinct")
        if len({asset.prim for asset in self.assets}) != len(self.assets):
            raise ValueError("asset mount prims must be distinct")
        for key in ("physics_hz", "step_ticks", "reset_ticks", "open_hold_steps"):
            value = getattr(self, key)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{key} must be a positive integer")

    @classmethod
    def from_dict(cls, spec):
        spec = dict(spec)
        spec["robot"] = RobotDeployment(**spec["robot"])
        spec["door"] = Door(**spec["door"])
        spec["cameras"] = {name: Camera(**camera) for name, camera in spec["cameras"].items()}
        spec["assets"] = tuple(Asset(**asset) for asset in spec.get("assets", []))
        return cls(**spec)

    @classmethod
    def load(cls, path):
        path = Path(path).resolve()
        with path.open("rb") as file:
            spec = json.load(file) if path.suffix == ".json" else tomllib.load(file)

        def resolve(value):
            if value.startswith("$REPO_DIR/"):
                return str(Path(__file__).resolve().parents[1] / value.removeprefix("$REPO_DIR/"))
            if value.startswith("$DATASET_DIR/"):
                return str(dataset_root() / value.removeprefix("$DATASET_DIR/"))
            if value.startswith("${DATASET_DIR}/"):
                return str(dataset_root() / value.removeprefix("${DATASET_DIR}/"))
            expanded = os.path.expandvars(value)
            return expanded if "://" in expanded else str((path.parent / Path(expanded).expanduser()).resolve())

        if isinstance(spec.get("profile"), str):
            profile = load_profile(path.parent / spec["profile"])
            spec["profile"] = profile
            robot = spec["robot"]
            robot.setdefault("model", profile["model"])
            if "positions" in profile:
                robot.setdefault("position_joints", profile["positions"])
            for asset in spec.get("assets", []):
                if asset["usd"] == "@robot":
                    asset["usd"] = "$REPO_DIR/" + profile["asset"]
        spec["scene"] = resolve(spec["scene"])
        for asset in spec.get("assets", []):
            asset["usd"] = resolve(asset["usd"])
        return cls.from_dict(spec)

    def recorded(self):
        root = dataset_root()

        def portable(value):
            path = Path(value)
            repo = Path(__file__).resolve().parents[1]
            if path.is_absolute() and path.is_relative_to(repo / "robots"):
                return "$REPO_DIR/" + path.relative_to(repo).as_posix()
            if path.is_absolute() and path.is_relative_to(root):
                return "$DATASET_DIR/" + path.relative_to(root).as_posix()
            return value

        spec = asdict(self)
        spec["scene"] = portable(spec["scene"])
        for asset in spec["assets"]:
            asset["usd"] = portable(asset["usd"])
        return spec
