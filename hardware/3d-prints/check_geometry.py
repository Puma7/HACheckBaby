"""Regression checks for nominal bench parts. These do not certify a mount."""

import math
import re
from itertools import product
from pathlib import Path

ROOT = Path(__file__).parent


def read_part(pattern):
    return next(ROOT.glob(pattern)).read_text(encoding="utf-8")


def number(scad, key):
    match = re.search(rf"^\s*{key}\s*=\s*([0-9.]+);", scad, flags=re.MULTILINE)
    if not match:
        raise ValueError(f"Cannot read {key}")
    return float(match[1])


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def check():
    clamp = read_part("01_*.scad")
    wall = read_part("02_*.scad")
    rod = read_part("03_*.scad")
    radar = read_part("04_*.scad")
    camera = read_part("05_*.scad")
    clip = read_part("06_*.scad")
    joints = read_part("lib_joints.scad")
    for part in (clamp, wall, rod, radar, camera, clip):
        require("bench prototype only" in part, "Missing restriction")
    require("ear_offset = wall_mm + 6.5;" in clamp and "ear_len = ear_offset + 6.5;" in clamp,
            "Update fastener envelope for new ear dimensions")
    require(clamp.count(" + ear_offset;") == 4, "Both halves must share the same bolt axes")
    nut_r = number(joints, "M5_NUT_AF") / math.sqrt(3)
    bolt_r = number(joints, "M5_HOLE_D") / 2
    for post, pad, rod_d, clearance, wall_t in product((18, 32, 55), (0, 1.5, 3), (14, 20, 26),
                                                     (0.2, 0.4, 0.8), (5, 6, 8)):
        inside = post + 2 * pad
        axis = inside + wall_t + 6.5
        ear_end = inside + wall_t + 13
        # Both mirrored axes. Beyond the bore the jaw is continuous.
        require(axis - max(nut_r, bolt_r) > inside + wall_t, "Jaw blocks bolt or nut")
        require(axis + nut_r < ear_end, "Nut breaks through ear edge")
        boss_extension = rod_d + clearance + 12 + 7.5
        require(ear_end + boss_extension <= 180 and ear_end <= 180, "Split layout too large")
    require("layout_w <= 180" in clamp, "Oversize layout must prompt split export")
    require("cam_z = radar_z + 86.0;" in rod and number(wall, "camera_offset_y") == 86,
            "Recheck both pivot offsets")
    require("enable_camera_arm = false;" in rod and "enable_camera_arm = false;" in wall,
            "Dual assembly should require explicit bench opt-in")
    require("translate([0, 12.0, plate_t - 0.5])" in camera and "length = 22.0" in camera,
            "Recheck camera offset and projection")
    require("54.0 : 48.0" in radar, "Recheck case height presets")
    # Conservative bounds over every downward tilt from 0 to 60 degrees.
    # Camera can sweep down by its corner radius. Radar top is highest at neutral.
    # 8 mm is the max plate thickness, 72 mm the max camera plate height.
    camera_reach = math.hypot(72 / 2 + 12, 22 - number(joints, "KNUCKLE_EAR_H") / 2 + 8 - 0.5)
    radar_reach = (54 + 1 + 2 * 4.5) / 2
    require(camera_reach + radar_reach < 86, "Empty plate envelopes overlap")
    require(number(clip, "cable_channel_d") < 2 * 3.5 and "One cable only" in clip,
            "Verify cable fit whenever changing clip dimensions")
    print("Nominal fastener axes, split layout, empty plate envelopes and bench restrictions checked.")


if __name__ == "__main__":
    check()

