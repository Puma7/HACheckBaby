// CheckBaby 06 — Snap-On External USB Cable Routing Clip
//
// Snaps around the vertical corner rod (20 mm / 16 mm / 19.05 mm) and locks 1-2 USB-C power
// cables tightly along the OUTER back of the rod so ZERO loose cable loops hang near the crib.
// Print 4-6 clips in PETG (preferred for spring clip flex) or PLA, flat on Z = 0, ZERO supports.

include <lib_joints.scad>;

/* [Rod & Cable Dimensions] */
// Match rod_diameter_mm used in 01_crib_corner_clamp.scad and 03_rod_top_head.scad
rod_diameter_mm = 20.0;    // [14:0.5:26]
clip_height_mm = 14.0;     // [10:2:20]
clip_wall_mm = 2.8;        // [2.2:0.2:3.6]
cable_channel_d = 6.2;     // Fits one thick braided USB-C cable or two standard 3.5 mm USB cables

rod_id = rod_diameter_mm + 0.2;
rod_od = rod_id + 2 * clip_wall_mm;

module cable_clip() {
    cable_cy = -(rod_od / 2 + cable_channel_d / 2 + 1.2);
    cable_od = cable_channel_d + 4.4;

    difference() {
        union() {
            // C-clamp collar around rod
            cylinder(d = rod_od, h = clip_height_mm);
            // Smooth lead-in flares on snap opening (+Y side)
            for (sx = [-1, 1]) {
                translate([sx * (rod_id * 0.36), rod_od / 2 - 1.5, 0])
                    cylinder(d = clip_wall_mm + 1.2, h = clip_height_mm);
            }
            // Rear cable keeper housing (-Y outer side)
            hull() {
                translate([0, -(rod_od / 2 - 1.5), 0])
                    cylinder(d = cable_od, h = clip_height_mm);
                translate([0, cable_cy, 0])
                    cylinder(d = cable_od, h = clip_height_mm);
            }
        }

        // Rod bore
        translate([0, 0, -0.5])
            cylinder(d = rod_id, h = clip_height_mm + 1.0);

        // Front snap opening (~68% of rod diameter) cutting cleanly through full clip height
        hull() {
            translate([0, rod_id * 0.28, clip_height_mm / 2])
                cube([rod_id * 0.68, 1.0, clip_height_mm + 2.0], center = true);
            translate([0, rod_od / 2 + 4.0, clip_height_mm / 2])
                cube([rod_id * 0.85, 1.0, clip_height_mm + 2.0], center = true);
        }

        // Rear cable pocket + narrow snap-in entry slot (holds USB cables securely without falling out)
        translate([0, cable_cy, -0.5])
            cylinder(d = cable_channel_d, h = clip_height_mm + 1.0);
        translate([-1.6, cable_cy - cable_od / 2 - 1.0, -0.5])
            cube([3.2, cable_od / 2 + 1.0, clip_height_mm + 1.0]);
    }
}

cable_clip();
