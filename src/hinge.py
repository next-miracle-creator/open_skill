"""Hinge geometry for simulation teachers and demonstration generation."""

import math

import numpy as np

from .isaac_robot import pose, vector


def hinged_tool_target(tool_pose, hinge_origin, hinge_axis, delta_rad):
    """Return the next tool pose [x, y, z, qw, qx, qy, qz] in world coordinates.

    The tool is assumed to stay fixed relative to the door. Use the measured
    tool pose after establishing contact and a small signed angular increment
    about the world-space hinge axis. The caller tracks this target with its
    native controller and uses physical feedback to decide whether to advance.
    """
    tool_pose = np.asarray(vector(tool_pose, 7), dtype=float)
    position, orientation = tool_pose[:3], tool_pose[3:]
    pose(position, orientation)
    origin = np.asarray(vector(hinge_origin, 3), dtype=float)
    axis = np.asarray(vector(hinge_axis, 3), dtype=float)
    axis_length = math.hypot(*axis)
    if not axis_length or not math.isfinite(axis_length) or not math.isfinite(delta_rad):
        raise ValueError("hinge requires a nonzero axis and a finite angular increment")
    axis = axis / axis_length

    offset = position - origin
    cos_angle, sin_angle = math.cos(delta_rad), math.sin(delta_rad)
    rotated = (cos_angle * offset + sin_angle * np.cross(axis, offset)
               + (1 - cos_angle) * np.dot(axis, offset) * axis)

    # World rotation left-multiplies the measured world tool orientation.
    turn_w = math.cos(delta_rad / 2)
    turn_xyz = axis * math.sin(delta_rad / 2)
    tool_w, tool_xyz = orientation[0], orientation[1:]
    target_orientation = np.r_[turn_w * tool_w - np.dot(turn_xyz, tool_xyz),
                               turn_w * tool_xyz + tool_w * turn_xyz + np.cross(turn_xyz, tool_xyz)]
    return np.r_[origin + rotated, target_orientation / np.linalg.norm(target_orientation)]
