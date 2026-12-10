// CheckBaby 01 — Parametric Crib-Corner Post Clamp with Vertical Rod Socket
//
// Clamps rigidly around the OUTSIDE of a wooden crib / co-sleeper corner post
// and holds a standard hardware-store round rod (20 mm EU dowel/tube, 16 mm tube,
// or 19.05 mm = 3/4" US dowel) to elevate the radar & camera 50-80 cm above the mattress.
//
// SAFETY NOTES:
// - Recommended only for newborns who cannot grab/pull (~0-5 months); for older babies
//   or permanent setups use 02_wall_corner_bracket.scad mounted on the wall instead.
// - Both M5 clamping bolts and nyloc nuts sit on the OUTER clamping ears; the crib-facing
//   inner jaw is smooth and rounded with zero loose parts facing inward.
// - Route all USB cables strictly down the OUTSIDE of the rod/post via 06_cable_clip.scad.
//
// Print orientation: both halves print flat on Z = 0 with ZERO supports.

include <lib_joints.scad>;

/* [Crib Corner Post Dimensions] */
// Wooden corner post width along X (mm) — measure your crib post!
post_x_mm = 32.0;          // [18:1:55]
// Wooden corner post depth along Y (mm)
post_y_mm = 32.0;          // [18:1:55]
// Anti-slip EVA/silicone foam pad thickness per face (mm)
pad_mm = 1.5;              // [0:0.5:3.0]
// Vertical height of the clamp collar (mm)
clamp_height_mm = 44.0;    // [36:2:60]
// Structural wall thickness (mm)
wall_mm = 6.0;             // [5:0.5:8]

/* [Vertical Support Rod Socket] */
// Outer diameter of your wooden dowel / aluminum tube / PVC conduit (mm)
// EU standard: 20.0 mm or 16.0 mm | US standard 3/4" dowel: 19.05 mm
rod_diameter_mm = 20.0;    // [14:0.5:26]
// Radial clearance for rod slip fit (mm)
rod_clearance_mm = 0.4;    // [0.2:0.1:0.8]
// Height of the rod socket (mm)
socket_height_mm = 52.0;   // [40:2:70]

/* [Print Layout] */
// "all" prints both halves side-by-side; or export "outer_body" / "inner_jaw" separately.
part = "all";              // [all, outer_body, inner_jaw]

/* [Hidden] */
inner_x = post_x_mm + 2 * pad_mm;
inner_y = post_y_mm + 2 * pad_mm;
ear_len = 16.0;
clamp_gap = 2.0;           // Pinch gap between halves so M5 bolts tighten solidly onto the post
bolt_margin = 9.5;         // Keeps >= 4.6 mm edge wall & >= 7.3 mm between M5 nuts even at 36 mm height
bolt_z1 = bolt_margin;
bolt_z2 = clamp_height_mm - bolt_margin;

rod_id = rod_diameter_mm + rod_clearance_mm;
rod_od = rod_id + 12.0;
eff_socket_h = max(socket_height_mm, clamp_height_mm);
socket_cx = -(rod_od / 2 - 1.5);
socket_cy = -(rod_od / 2 - 1.5);

// Half A: Outer L-body wrapping the two outer faces of the corner post (X<=0 and Y<=0),
// carrying the vertical rod socket + M5 rod set-screw + external cable groove.
module outer_body() {
    ear_x_pos = inner_x + ear_len / 2;
    ear_y_pos = inner_y + ear_len / 2;

    difference() {
        union() {
            // 2D-extruded outer L-body + socket gusset (guaranteed manifold!)
            linear_extrude(height = clamp_height_mm) {
                difference() {
                    union() {
                        // Outer L-arm along +X (in Y = -wall_mm .. 0)
                        translate([-wall_mm, -wall_mm])
                            square([inner_x + wall_mm + ear_len, wall_mm]);
                        // Outer L-arm along +Y (in X = -wall_mm .. 0)
                        translate([-wall_mm, -wall_mm])
                            square([wall_mm, inner_y + wall_mm + ear_len]);
                        // Gusset joining corner smoothly into the rod socket
                        hull() {
                            translate([socket_cx, socket_cy])
                                circle(d = rod_od);
                            translate([-wall_mm, -wall_mm])
                                square([10.0, 10.0]);
                        }
                    }
                    // Clean post cutout + corner wood-edge relief
                    square([inner_x + 40, inner_y + 40]);
                    circle(r = 1.6);
                }
            }
            // Full-height rod socket cylinder extending above clamp_height_mm
            translate([socket_cx, socket_cy, 0])
                cylinder(d = rod_od, h = eff_socket_h);
            // Outer boss on rod socket for top-loading captive M5 rod-locking nut & screw (sits flat on Z=0 -> zero overhang!)
            translate([socket_cx - rod_od / 2 - 9.0, socket_cy - 8.5, 0])
                cube([rod_od / 2 + 9.0, 17.0, clamp_height_mm / 2 + 9.0]);
        }

        // Rod socket bore (4 mm solid floor at Z = 0..4 so rod seats positively)
        translate([socket_cx, socket_cy, 4.0])
            cylinder(d = rod_id, h = eff_socket_h);

        // Horizontal M5 set-screw hole + top-loading captive M5 nut slot in rod socket outer boss.
        // Nut slot sits completely outside rod_od (100% unobstructed from above) with 3.5 mm solid
        // outer (-X) bearing wall so tightening an M5x20 bolt pulls the nut firmly against the boss.
        translate([socket_cx - rod_od / 2 - 10.0, socket_cy, clamp_height_mm / 2])
            rotate([0, 90, 0])
                cylinder(d = M5_HOLE_D, h = rod_od / 2 + 12.0);
        // Hex seat (vertical flat walls along Y) + open vertical drop-in slot through boss top
        translate([socket_cx - rod_od / 2 - 5.5, socket_cy, clamp_height_mm / 2])
            rotate([0, 90, 0])
                hex_nut_pocket(M5_NUT_AF, M5_NUT_H);
        translate([socket_cx - rod_od / 2 - 5.5, socket_cy - M5_NUT_AF / 2, clamp_height_mm / 2])
            cube([M5_NUT_H, M5_NUT_AF, 11.0]);

        // Two M5 through-bolt holes on +X and +Y clamping ears
        for (bz = [bolt_z1, bolt_z2]) {
            translate([ear_x_pos, -wall_mm - 1.0, bz])
                rotate([-90, 0, 0])
                    cylinder(d = M5_HOLE_D, h = wall_mm + 2.0);
            translate([-wall_mm - 1.0, ear_y_pos, bz])
                rotate([0, 90, 0])
                    cylinder(d = M5_HOLE_D, h = wall_mm + 2.0);
        }

        // External USB cable routing groove along outer back face of rod socket
        translate([socket_cx, socket_cy - rod_od / 2 + 0.4, -0.5])
            cylinder(d = 6.2, h = eff_socket_h + 1.0);
    }
}

// Half B: Smooth inner L-jaw wrapping the crib-facing corner of the post,
// with recessed M5 nyloc nut traps on the outer clamping ears.
module inner_jaw() {
    ear_x_pos = inner_x + ear_len / 2;
    ear_y_pos = inner_y + ear_len / 2;
    nut_wall = wall_mm + 2.5;

    difference() {
        // Pure 2D-extruded rounded L-jaw + clamping ears (guaranteed manifold!)
        linear_extrude(height = clamp_height_mm) {
            difference() {
                union() {
                    // Smooth rounded crib-facing L-walls
                    hull() {
                        translate([inner_x + wall_mm / 2, clamp_gap + wall_mm / 2])
                            circle(d = wall_mm);
                        translate([inner_x + wall_mm / 2, inner_y + wall_mm / 2])
                            circle(d = wall_mm);
                    }
                    hull() {
                        translate([clamp_gap + wall_mm / 2, inner_y + wall_mm / 2])
                            circle(d = wall_mm);
                        translate([inner_x + wall_mm / 2, inner_y + wall_mm / 2])
                            circle(d = wall_mm);
                    }
                    // +X clamping ear
                    translate([inner_x, clamp_gap])
                        square([ear_len, nut_wall]);
                    // +Y clamping ear
                    translate([clamp_gap, inner_y])
                        square([nut_wall, ear_len]);
                }
                // Crisp inner wood-post cutout + corner relief
                translate([-2.0, -2.0])
                    square([inner_x + 2.0, inner_y + 2.0]);
                translate([inner_x, inner_y])
                    circle(r = 1.6);
            }
        }

        // M5 bolt holes & captive hex-nut traps on +X and +Y outer ears
        for (bz = [bolt_z1, bolt_z2]) {
            // +X ear (nut recessed from +Y)
            translate([ear_x_pos, clamp_gap - 1.0, bz])
                rotate([-90, 0, 0])
                    cylinder(d = M5_HOLE_D, h = nut_wall + 2.0);
            translate([ear_x_pos, clamp_gap + nut_wall - M5_NUT_H + 0.5, bz])
                rotate([-90, 0, 0])
                    rotate([0, 0, 30])
                        hex_nut_pocket(M5_NUT_AF, M5_NUT_H + 1.0);

            // +Y ear (nut recessed from +X)
            translate([clamp_gap - 1.0, ear_y_pos, bz])
                rotate([0, 90, 0])
                    cylinder(d = M5_HOLE_D, h = nut_wall + 2.0);
            translate([clamp_gap + nut_wall - M5_NUT_H + 0.5, ear_y_pos, bz])
                rotate([0, 90, 0])
                    rotate([0, 0, 30])
                        hex_nut_pocket(M5_NUT_AF, M5_NUT_H + 1.0);
        }
    }
}

if (part == "outer_body") {
    outer_body();
} else if (part == "inner_jaw") {
    inner_jaw();
} else {
    outer_body();
    translate([inner_x + 28.0, 0, 0])
        inner_jaw();
}
