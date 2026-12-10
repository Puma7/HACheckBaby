// CheckBaby 03 — Rigid Rod-Top Dual/Single Head (pairs with 01_crib_corner_clamp.scad)
//
// Slides onto the top of a standard round rod (20 mm / 16 mm / 19.05 mm) at 55-80 cm above
// the mattress, allowing continuous 360-deg horizontal yaw alignment (e.g. +35 deg or -35 deg)
// before locking dead-solid with a captive M5 pinch bolt (zero 60 GHz vibration drift).
//
// Optional upper camera knuckle sits 64 mm ABOVE and slightly behind the radar knuckle so both
// radar and camera tilt freely to 45 deg with zero collision and zero 60 GHz beam obstruction.
//
// Print orientation: collar bottom sits flat on Z = 0, <= 45-deg gussets -> ZERO supports!

include <lib_joints.scad>;

/* [Rod Collar] */
// Outer diameter of your round rod/tube (mm): 20.0 EU, 16.0 EU, or 19.05 (3/4" US)
rod_diameter_mm = 20.0;      // [14:0.5:26]
rod_clearance_mm = 0.4;      // [0.2:0.1:0.8]
collar_height_mm = 34.0;     // [32:2:46]
collar_wall_mm = 5.0;        // [4:0.5:7]

/* [Camera Extension] */
// Add an elevated top M5 knuckle for a camera cleanly above the radar
enable_camera_arm = true;

/* [Hidden] */
rod_id = rod_diameter_mm + rod_clearance_mm;
rod_od = rod_id + 2 * collar_wall_mm;
radar_arm_y = rod_od / 2 + 12.0;
cam_arm_y = radar_arm_y;     // Same forward stand-off as radar -> 0-60 deg camera tilt clears tower completely!
nut_center_x = 2.4;          // Midpoint of 3-prong knuckle [-7.8 .. +12.6] mm
nut_span_x = 20.6;

module rod_top_head() {
    pinch_slot = 2.6;
    pinch_ear_len = 15.0;
    pinch_ear_w = 18.0;      // Leaves 3.7 mm solid bearing wall behind the recessed M5 nut
    radar_z = 22.0;
    cam_z = radar_z + 64.0;  // 64 mm vertical separation avoids collision even at 45-deg tilt

    difference() {
        union() {
            // Main cylindrical collar (closed top cap at Z = collar_height_mm - 5 .. collar_height_mm)
            cylinder(d = rod_od, h = collar_height_mm);

            // Rear split pinch-clamp boss (-Y side) for M5 clamping bolt + captive nyloc nut
            translate([-pinch_ear_w / 2, -(rod_od / 2 + pinch_ear_len - 2.0), 0])
                cube([pinch_ear_w, pinch_ear_len + 2.0, collar_height_mm - 6.0]);

            // Front support-free gusset ending cleanly at Y = radar_arm_y (1.5 mm clear of mating 8 mm ears)
            hull() {
                translate([nut_center_x, rod_od / 2 - 4.0, 2.0])
                    cube([nut_span_x, 6.0, 4.0], center = true);
                translate([nut_center_x, radar_arm_y - 2.0, radar_z])
                    cube([nut_span_x, 4.0, KNUCKLE_EAR_H], center = true);
            }
            translate([0, radar_arm_y - 0.5, radar_z])
                knuckle_3prong(length = 18.0, add_nut_boss = true);

            // Optional elevated camera tower + 3-prong M5 camera knuckle cleanly above the radar
            if (enable_camera_arm) {
                // Step 1: Taper inward from collar top to a recessed rear shaft (clears tilted camera bottom!)
                hull() {
                    translate([0, 0, collar_height_mm - 1.0])
                        cylinder(d = rod_od - 1.0, h = 2.0);
                    translate([nut_center_x, -4.0, cam_z - 36.0])
                        cylinder(d = 18.0, h = 2.0);
                }
                // Step 2: Support-free <=39-deg forward neck into the camera knuckle shoulder (ends cleanly at cam_arm_y)
                hull() {
                    translate([nut_center_x, -4.0, cam_z - 36.0])
                        cylinder(d = 18.0, h = 2.0);
                    translate([nut_center_x, cam_arm_y - 3.0, cam_z])
                        cube([nut_span_x, 6.0, KNUCKLE_EAR_H], center = true);
                }
                translate([0, cam_arm_y - 0.5, cam_z])
                    knuckle_3prong(length = 18.0, add_nut_boss = true);
            }
        }

        // Internal rod bore (stops 5 mm below collar top so rod seats positively)
        translate([0, 0, -0.5])
            cylinder(d = rod_id, h = collar_height_mm - 4.5);

        // Rear pinch split slot (stops below solid top cap so collar flexes cleanly)
        translate([-pinch_slot / 2, -(rod_od / 2 + pinch_ear_len + 1.0), -0.5])
            cube([pinch_slot, rod_od / 2 + pinch_ear_len + 1.5, collar_height_mm - 6.5]);

        // Horizontal M5 pinch bolt + captive M5 hex nut pocket across rear pinch ears
        pinch_y = -(rod_od / 2 + pinch_ear_len / 2);
        pinch_z = (collar_height_mm - 6.0) / 2;
        translate([0, pinch_y, pinch_z])
            rotate([0, 90, 0])
                cylinder(d = M5_HOLE_D, h = pinch_ear_w + 4.0, center = true);
        translate([pinch_ear_w / 2 - 4.0, pinch_y, pinch_z])
            rotate([0, 90, 0])
                rotate([0, 0, 30])
                    hex_nut_pocket(M5_NUT_AF, 4.5);

        // Through-tunnel zip-tie loop in solid top cap (-Y side) for external USB cable strain relief
        translate([0, -(rod_od / 2 - 3.2), collar_height_mm - 2.8])
            cube([28.0, 3.0, 3.0], center = true);
    }
}

rod_top_head();
