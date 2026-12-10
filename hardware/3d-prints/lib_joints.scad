// Shared mechanical primitives and M5 GoPro-style knuckle joints for CheckBaby 3D-printed mounts.
// Units: millimetres. Designed for support-free FDM printing (PLA / PETG, 0.2 mm layer height).
//
// NOT A MEDICAL DEVICE. Always follow safe-sleep & cable-routing safety rules in hardware/3d-prints/README.md.

/* [Hidden] */
$fn = 48;

// Standard metric hardware clearances tuned for 0.4 mm FDM nozzles.
M3_HOLE_D = 3.4;
M3_NUT_AF = 5.8;       // M3 hex nut across flats (nominal 5.5 mm + clearance)
M3_NUT_H = 2.8;

M5_HOLE_D = 5.3;
M5_NUT_AF = 8.4;       // M5 hex / nyloc nut across flats (nominal 8.0 mm + clearance)
M5_NUT_H = 5.2;        // Deep enough for M5 nyloc nut

WALL_SCREW_D = 4.6;    // 4.0-4.5 mm wood/wall screw shank
WALL_SCREW_HEAD_D = 8.8;
WALL_SCREW_HEAD_H = 3.2;

// M5 knuckle joint dimensions (compatible across all CheckBaby heads & anchors).
KNUCKLE_EAR_H = 16.0;
KNUCKLE_EAR_T = 3.0;
KNUCKLE_GAP = 3.3;     // 0.15 mm clearance on each side of a 3.0 mm mating ear
KNUCKLE_R = KNUCKLE_EAR_H / 2;

// Rounded rectangular prism centered in X and Y, sitting on Z = 0..h.
module rounded_box(size, r = 2.0) {
    sx = size[0];
    sy = size[1];
    sz = size[2];
    rr = min(r, min(sx, sy) / 2 - 0.05);
    linear_extrude(height = sz)
        offset(r = rr)
            square([sx - 2 * rr, sy - 2 * rr], center = true);
}

// Regular hex prism for captive nut traps (axis along Z, Z = 0..h).
module hex_nut_pocket(across_flats, h) {
    r = across_flats / (2 * cos(30));
    cylinder(r = r, h = h, $fn = 6);
}

// Countersunk screw hole oriented along Z (from Z = 0 to Z = h_total, head at Z = h_total).
module countersunk_hole(d_shank = WALL_SCREW_D, d_head = WALL_SCREW_HEAD_D, h_total = 10.0, h_head = WALL_SCREW_HEAD_H) {
    union() {
        translate([0, 0, -0.2])
            cylinder(d = d_shank, h = h_total + 0.4);
        translate([0, 0, h_total - h_head])
            cylinder(d1 = d_shank, d2 = d_head, h = h_head + 0.2);
    }
}

// Single rounded knuckle ear lying in Y-Z plane, thickness along X (centered at X = 0),
// extending from Y = 0 to Y = length, centered in Z (-KNUCKLE_R .. +KNUCKLE_R),
// with M5 bolt hole along X at Y = length - KNUCKLE_R, Z = 0.
module knuckle_ear(length = 16.0, thickness = KNUCKLE_EAR_T) {
    hole_y = length - KNUCKLE_R;
    difference() {
        hull() {
            translate([-thickness / 2, 0, -KNUCKLE_R])
                cube([thickness, 1.0, KNUCKLE_EAR_H]);
            translate([0, hole_y, 0])
                rotate([0, 90, 0])
                    cylinder(r = KNUCKLE_R, h = thickness, center = true);
        }
        translate([0, hole_y, 0])
            rotate([0, 90, 0])
                cylinder(d = M5_HOLE_D, h = thickness + 1.0, center = true);
    }
}

// 3-prong M5 knuckle (mount side). Extends along +Y (base at Y = 0, bolt axis along X at Y = length - 8, Z = 0).
// Includes a captive M5 nyloc nut boss on the +X outer ear so assembly needs only one driver.
module knuckle_3prong(length = 16.0, add_nut_boss = true) {
    pitch = KNUCKLE_EAR_T + KNUCKLE_GAP; // 6.3 mm center-to-center
    hole_y = length - KNUCKLE_R;
    boss_x = pitch + KNUCKLE_EAR_T / 2;  // +7.8 mm outer face of +X ear

    union() {
        for (i = [-1, 0, 1]) {
            translate([i * pitch, 0, 0])
                knuckle_ear(length = length, thickness = KNUCKLE_EAR_T);
        }
        if (add_nut_boss) {
            difference() {
                hull() {
                    translate([boss_x - 0.4, 0, -KNUCKLE_R])
                        cube([M5_NUT_H + 0.4, 1.0, KNUCKLE_EAR_H]);
                    translate([boss_x + M5_NUT_H / 2 - 0.2, hole_y, 0])
                        rotate([0, 90, 0])
                            cylinder(r = KNUCKLE_R, h = M5_NUT_H + 0.4, center = true);
                }
                translate([boss_x - 0.5, hole_y, 0])
                    rotate([0, 90, 0])
                        cylinder(d = M5_HOLE_D, h = M5_NUT_H + 2.0);
                translate([boss_x + 0.8, hole_y, 0])
                    rotate([0, 90, 0])
                        rotate([0, 0, 30])
                            hex_nut_pocket(M5_NUT_AF, M5_NUT_H + 1.0);
            }
        }
    }
}

// 2-prong M5 mating knuckle (sensor/camera head side).
// Extends along +Y (base at Y = 0, bolt axis along X at Y = length - 8, Z = 0).
// Fits cleanly inside knuckle_3prong() with 0.15 mm clearance per face.
module knuckle_2prong(length = 16.0) {
    offset_x = (KNUCKLE_EAR_T + KNUCKLE_GAP) / 2; // 3.15 mm
    for (s = [-1, 1]) {
        translate([s * offset_x, 0, 0])
            knuckle_ear(length = length, thickness = KNUCKLE_EAR_T);
    }
}
