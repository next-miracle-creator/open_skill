"""Isaac Sim 5.1 execution for physical OPEN, loaded after SimulationApp."""

from pathlib import Path
import math

import numpy as np


class IsaacOpen:
    def __init__(self, app):
        from isaacsim.core.api import World
        from isaacsim.core.prims import SingleArticulation
        from isaacsim.core.utils import stage
        from isaacsim.core.utils.types import ArticulationAction
        from isaacsim.core.utils.xforms import get_world_pose
        from isaacsim.sensors.camera import Camera
        import omni.replicator.core as rep
        from omni.physx import get_physx_interface
        from pxr import UsdGeom, UsdPhysics

        self.app = app
        self.World, self.Articulation, self.Camera = World, SingleArticulation, Camera
        self.Action, self.stage, self.get_world_pose = ArticulationAction, stage, get_world_pose
        self.UsdGeom, self.UsdPhysics = UsdGeom, UsdPhysics
        self.physx = get_physx_interface()
        self.orchestrator = rep.orchestrator
        self.orchestrator.set_capture_on_play(False)
        self.world = self.robot = self.door = None
        self.cameras = {}

    @staticmethod
    def _asset(path):
        if "://" not in path:
            with Path(path).open("rb") as file:
                if file.read(64).startswith(b"version https://git-lfs.github.com/spec/v1"):
                    raise ValueError(f"expected USD asset, got a Git LFS pointer: {path}")
        return path

    def _camera(self, name, settings, stage):
        prim = stage.GetPrimAtPath(settings.prim)
        if not prim.IsValid() and (settings.position is None or settings.intrinsics is None):
            raise ValueError(f"camera {settings.prim} needs a USD camera or an explicit pose and intrinsics")
        if prim.IsValid() and not prim.IsA(self.UsdGeom.Camera):
            raise ValueError(f"camera path is not a Camera prim: {settings.prim}")
        camera = self.Camera(prim_path=settings.prim, name=f"open_skill_{name}", resolution=tuple(settings.size))
        self.cameras[name] = camera
        if settings.position is not None:
            camera.set_local_pose(translation=np.asarray(settings.position),
                                  orientation=np.asarray(settings.orientation_wxyz), camera_axes="ros")
        if settings.intrinsics is not None:
            fx, fy, cx, cy = settings.intrinsics
            camera.set_opencv_pinhole_properties(cx=cx, cy=cy, fx=fx, fy=fy)

    def reset(self, job):
        self.close()
        self.job = job
        self.tick = self.open_ticks = 0
        if not self.stage.open_stage(self._asset(job.scene)):
            raise RuntimeError(f"could not open scene: {job.scene}")
        stage = self.stage.get_current_stage()
        stage.SetEditTarget(stage.GetSessionLayer())
        if self.UsdGeom.GetStageUpAxis(stage) != "Z" or not math.isclose(self.UsdGeom.GetStageMetersPerUnit(stage), 1.0):
            raise ValueError("OPEN uses Z-up USD scenes in meters")
        for asset in job.assets:
            self.stage.add_reference_to_stage(self._asset(asset.usd), asset.prim)
        dt = 1.0 / job.physics_hz
        self.world = self.World(physics_dt=dt, rendering_dt=dt, stage_units_in_meters=1.0)
        for path in (job.robot.articulation, job.door.articulation):
            prim = stage.GetPrimAtPath(path)
            if not prim.IsValid() or not prim.HasAPI(self.UsdPhysics.ArticulationRootAPI):
                raise ValueError(f"missing PhysicsArticulationRootAPI: {path}")
        self.robot = self.world.scene.add(self.Articulation(prim_path=job.robot.articulation, name="open_robot"))
        self.door = self.world.scene.add(self.Articulation(prim_path=job.door.articulation, name="open_door"))
        if job.robot.position is not None:
            self.robot.set_default_state(position=np.asarray(job.robot.position),
                                         orientation=np.asarray(job.robot.orientation_wxyz))
        self.observed_links = {f"link_pose.{name}": prim for name, prim in job.robot.observed_links.items()}
        self.observed_links.update({f"door_pose.{name}": prim for name, prim in job.door.observed_links.items()})
        if job.robot.tool_prim:
            self.observed_links["tool_pose"] = job.robot.tool_prim
        for prim in self.observed_links.values():
            if not stage.GetPrimAtPath(prim).IsValid():
                raise ValueError(f"requested observation prim is absent: {prim}")
        for name, settings in job.cameras.items():
            self._camera(name, settings, stage)
        self.app.update()
        while self.stage.is_stage_loading():
            self.app.update()
        self.world.reset()
        self.robot_names = tuple(self.robot.dof_names)
        indices = {name: index for index, name in enumerate(self.robot_names)}
        used = set(job.robot.initial_joints).union(*map(set, job.robot.channels.values()))
        unknown = used - indices.keys()
        if unknown:
            raise ValueError(f"unknown native robot joints: {sorted(unknown)}")
        if job.door.joint not in self.door.dof_names:
            raise ValueError(f"unknown door joint: {job.door.joint}")
        self.door_index = np.asarray([self.door.dof_names.index(job.door.joint)], dtype=np.int32)
        self.control_indices = {kind: np.asarray([indices[name] for name in names], dtype=np.int32)
                                for kind, names in job.robot.channels.items() if names}
        for name, camera in self.cameras.items():
            camera.initialize()
            if job.cameras[name].depth:
                camera.add_distance_to_image_plane_to_frame()
            camera.pause()
            camera._timer_reset_callback = None
        if job.robot.initial_joints:
            initial = np.asarray(list(job.robot.initial_joints.values()), dtype=np.float64)
            slots = np.asarray([indices[name] for name in job.robot.initial_joints], dtype=np.int32)
            self.robot.set_joint_positions(initial, joint_indices=slots)
            positions = job.robot.channels["position"]
            held = [name for name in positions if name in job.robot.initial_joints]
            if held:
                targets = np.asarray([job.robot.initial_joints[name] for name in held], dtype=np.float64)
                self.robot.apply_action(self.Action(joint_positions=targets,
                    joint_indices=np.asarray([indices[name] for name in held], dtype=np.int32)))
        for articulation in (self.robot, self.door):
            zeros = np.zeros(len(articulation.dof_names))
            articulation.set_joint_velocities(zeros)
            articulation.set_linear_velocity(np.zeros(3))
            articulation.set_angular_velocity(np.zeros(3))
        # Door state is assigned only during reset. There is no door command.
        self.door.set_joint_positions(np.asarray([job.door.closed_rad]), joint_indices=self.door_index)
        for _ in range(job.reset_ticks):
            self.world.step(render=False)
        if abs(self.angle() - job.door.closed_rad) > job.door.closed_tolerance_rad:
            raise RuntimeError("door failed to settle in its declared closed state")
        return self.observe(warmup=True)

    def angle(self):
        angle = float(self.door.get_joint_positions(joint_indices=self.door_index)[0])
        if not math.isfinite(angle):
            raise RuntimeError("nonfinite door feedback")
        return angle

    def step(self, commands):
        if set(commands) != set(self.control_indices):
            raise ValueError(f"expected native command groups: {list(self.control_indices)}")
        actions = []
        for kind, indices in self.control_indices.items():
            values = np.asarray(commands[kind], dtype=np.float64)
            if values.shape != indices.shape or not np.isfinite(values).all():
                raise ValueError(f"invalid {kind} command; expected {len(indices)} finite values")
            field = {"position": "joint_positions", "velocity": "joint_velocities", "effort": "joint_efforts"}[kind]
            actions.append(self.Action(**{field: values, "joint_indices": indices}))
        for _ in range(self.job.step_ticks):
            for action in actions:
                self.robot.apply_action(action)
            self.world.step(render=False)
            self.tick += 1
            self.open_ticks = self.open_ticks + 1 if self.job.door.is_open(self.angle()) else 0
        return self.observe()

    def observe(self, *, warmup=False):
        self.world.physics_sim_view.update_articulations_kinematic()
        self.physx.update_transformations(False, True)
        now = float(self.world.current_time)
        for _ in range(5 if warmup else 1):
            self.world.render()
            self.orchestrator.step(delta_time=0., pause_timeline=False, wait_for_render=True)
            if float(self.world.current_time) != now:
                raise RuntimeError("camera capture advanced physics")
            images = {}
            for name, camera in self.cameras.items():
                width, height = self.job.cameras[name].size
                rgba = np.asarray(camera.get_rgba())
                if rgba.shape != (height, width, 4):
                    break
                images[f"rgb.{name}"] = np.asarray(rgba[..., :3], dtype=np.uint8)
                if self.job.cameras[name].depth:
                    depth = np.asarray(camera.get_depth(), dtype=np.float32)
                    if depth.shape != (height, width):
                        break
                    images[f"depth.{name}"] = depth
            else:
                break
        else:
            raise RuntimeError("camera data unavailable at the current physics tick")

        arrays = {**images, "joint_position": np.asarray(self.robot.get_joint_positions(), dtype=np.float64),
                  "joint_velocity": np.asarray(self.robot.get_joint_velocities(), dtype=np.float64),
                  "root_pose": np.concatenate(self.robot.get_world_pose()).astype(np.float64)}
        for name, prim in self.observed_links.items():
            arrays[name] = np.concatenate(self.get_world_pose(prim, fabric=True)).astype(np.float64)
        for name, camera in self.cameras.items():
            arrays[f"camera_pose.{name}"] = np.concatenate(camera.get_world_pose(camera_axes="ros")).astype(np.float64)
            arrays[f"camera_intrinsics.{name}"] = np.asarray(camera.get_intrinsics_matrix(), dtype=np.float64)
        angle = self.angle()
        return {"tick": self.tick, "timestamp": self.tick / self.job.physics_hz, "door_rad": angle,
                "door_open": self.job.door.is_open(angle),
                "success": self.open_ticks >= self.job.open_hold_steps * self.job.step_ticks,
                "joint_names": self.robot_names, "channels": self.job.robot.channels}, arrays

    def close(self):
        if self.world is None:
            return
        try:
            if self.cameras:
                orchestrator = self.orchestrator
                if orchestrator.get_status() not in {orchestrator.Status.STOPPED, orchestrator.Status.STOPPING}:
                    orchestrator.stop()
                orchestrator.wait_until_complete()
                for camera in self.cameras.values():
                    camera.pause()
                    camera._stage_open_callback = camera._timer_reset_callback = None
                    reference = getattr(camera, "_fabric_time_annotator", None)
                    if reference is not None:
                        reference.detach()
                    camera.destroy()
        finally:
            try:
                self.world.stop()
                self.world.clear()
            finally:
                observer = getattr(self.world, "_on_post_physics_ready_callback", None)
                if observer is not None:
                    observer.reset()
                self.World.clear_instance()
                self.cameras.clear()
                self.world = self.robot = self.door = None
