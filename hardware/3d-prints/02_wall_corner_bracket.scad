// CheckBaby 02 — Wall-Corner Mounting Bracket (RECOMMENDED SAFEST OPTION — All Ages 0-24+ Months)
//
// Mounts rigidly to the nursery wall 60-80 cm above the crib corner, completely out of baby's grasp.
// Angles the MR60BHA2 radar horizontally into the crib by `corner_yaw_deg` (default 35 deg — match
// this angle in CheckBaby's `Bed Zone Yaw` control!) and optionally provides a second elevated
// camera knuckle 76 mm ABOVE the radar so the camera & radar tilt freely to 45 deg with zero collision
// and the camera never enters the 60 GHz antenna beam.
//
// Print orientation: wall plate sits flat on Z = 0, angled arms rise at <= 35 deg -> ZERO supports!

include <lib_joints.scad>;

/* [Geometry] */
// Horizontal yaw angle turning the sensor boresight into the crib (degrees, 0-40 deg for support-free print)
corner_yaw_deg = 35.0;       // [0:5:40]
// Mirror for the opposite crib corner (false = left corner aimed right, true = right corner aimed left)
mirror_right = false;
// Include a second elevated M5 knuckle above the radar for a camera (UniFi Instant / Tapo / Reolink)
enable_camera_arm = true;

/* [Wall Plate Dimensions] */
plate_w = 46.0;
plate_t = 7.5;
arm_reach_z = 34.0;          // Stand-off distance from wall to knuckle shoulder (mm)
camera_offset_y = 76.0;      // Vertical clearance between radar & camera knuckles (>= 70 mm avoids tilt collision)

// Single angled arm growing from wall plate (+Z) tilted horizontally in X-Z by `yaw_deg`,
// terminating in a 3-prong M5 knuckle whose pitch bolt axis is horizontal (in the X-Z plane).
// Stem width covers all 3 knuckle ears plus the +X captive M5 nut boss seamlessly.
module angled_wall_arm(yaw_deg, y_pos) {
    nut_center_x = 2.4;      // Midpoint of knuckle [-7.8 .. +12.6] mm
    nut_span_x = 20.6;
    translate([0, y_pos, plate_t - 0.5]) {
        hull() {
            translate([0, 0, 0])
                cube([24.0, 22.0, 1.0], center = true);
            translate([arm_reach_z * sin(yaw_deg), 0, arm_reach_z * cos(yaw_deg)])
                rotate([0, yaw_deg, 0])
                    translate([nut_center_x, 0, -0.5])
                        cube([nut_span_x, KNUCKLE_EAR_H, 1.0], center = true);
        }
        // Coaxial 3-prong knuckle (length=18 -> bolt at +9.5, mating 8 mm ear clears shoulder at 0.0 by 1.5 mm)
        translate([arm_reach_z * sin(yaw_deg), 0, arm_reach_z * cos(yaw_deg)])
            rotate([0, yaw_deg, 0])
                translate([0, 0, -0.5])
                    rotate([90, 0, 0])
                        knuckle_3prong(length = 18.0, add_nut_boss = true);
    }
}

module wall_corner_bracket() {
    radar_y = enable_camera_arm ? -camera_offset_y / 2 : 0.0;
    cam_y = radar_y + camera_offset_y;
    actual_plate_h = enable_camera_arm ? (camera_offset_y + 58.0) : 64.0;
    // Place wall screws clear of the angled arms for straight screwdriver access
    screw_y = actual_plate_h / 2 - 9.5;

    difference() {
        union() {
            // Flat wall-mounting plate on Z = 0..plate_t
            rounded_box([plate_w, actual_plate_h, plate_t], r = 4.5);
            // Lower arm: MR60BHA2 radar
            angled_wall_arm(corner_yaw_deg, radar_y);
            // Optional upper arm: Universal camera mount (elevated 76 mm above radar)
            if (enable_camera_arm) {
                angled_wall_arm(corner_yaw_deg, cam_y);
            }
        }

        // Top & bottom countersunk wall-screw holes (4.5 mm screws + wall anchors)
        for (sy = [-screw_y, screw_y]) {
            translate([0, sy, 0])
                countersunk_hole(WALL_SCREW_D, WALL_SCREW_HEAD_D, plate_t, WALL_SCREW_HEAD_H);
        }
        // Optional center wall-screw hole in dual-arm mode for extra wall rigidity
        if (enable_camera_arm) {
            countersunk_hole(WALL_SCREW_D, WALL_SCREW_HEAD_D, plate_t, WALL_SCREW_HEAD_H);
        }

        // Rear side-offset USB cable channel (runs along -X edge, clear of center wall screws)
        translate([-(plate_w / 2 - 8.5), 0, 1.8])
            cube([7.5, actual_plate_h + 2.0, 4.0], center = true);
    }
}

if (mirror_right) {
    mirror([1, 0, 0])
        wall_corner_bracket();
} else {
    wall_corner_bracket();
}
