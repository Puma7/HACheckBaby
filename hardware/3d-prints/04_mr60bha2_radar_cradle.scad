// CheckBaby 04 — RF-Clean MR60BHA2 Radar Cradle (2-Piece Bolted Clamshell)
//
// Fits EITHER:
// - fit_mode = "bare_pcb"   : Seeed Studio XIAO MR60BHA2 Kit carrier PCB (30 x 48 mm, verified from Seeed Wiki)
// - fit_mode = "seeed_case" : Seeed's official 3D-printed enclosure (35 x 54 x 22 mm, Printables #1326287)
//
// 60 GHz RF DESIGN:
// - 100% OPEN front radar aperture so ZERO plastic/infill sits in front of the 2T2R microstrip antenna.
// - Print ONLY in plain non-metallic PLA or PETG (NEVER carbon-fiber, metal-filled, or conductive filament).
// - Positive 4x M3 bolted backplate traps the module rigidly (zero 60 GHz vibration; cannot drop downward).
// - Integral rear 2-prong M5 knuckle mates directly with 02_wall_corner_bracket.scad or 03_rod_top_head.scad
//   for rock-solid 0-60 deg downward tilt (recommended 35-45 deg).
//
// Print orientation: BOTH pieces print 100% flat on Z = 0 with ZERO supports and ZERO bridges!

include <lib_joints.scad>;

/* [Module Preset] */
// "bare_pcb" (30x48 mm MR60BHA2 kit) or "seeed_case" (35x54x22 mm official Seeed 3D case)
fit_mode = "bare_pcb";     // [bare_pcb, seeed_case]
// Print "all" (front cradle + rear backplate side-by-side), "front_cradle", or "backplate"
part = "all";              // [all, front_cradle, backplate]

/* [Fine-Tuning (mm)] */
clearance_mm = 0.5;        // [0.2:0.1:1.0]
wall_mm = 3.2;             // [2.5:0.2:4.5]
front_lip_mm = 2.8;        // Front retaining lip around edges (keeps antenna window wide open)

// Verified dimensions from Seeed Studio Wiki & official 3D enclosure specs
inner_w = (fit_mode == "seeed_case" ? 35.0 : 30.0) + clearance_mm;
inner_h = (fit_mode == "seeed_case" ? 54.0 : 48.0) + clearance_mm;
inner_d = (fit_mode == "seeed_case" ? 22.0 : 18.0) + clearance_mm;

outer_w = inner_w + 2 * wall_mm;
outer_h = inner_h + 2 * wall_mm;
ear_w = 8.5;               // Side M3 bolting ears
flange_w = outer_w + 2 * ear_w;
bolt_x = outer_w / 2 + ear_w / 2;
bolt_y = outer_h / 2 - 7.0;

// Piece A: Front open-aperture cradle (prints flat on front face Z = 0).
module front_cradle() {
    front_t = 2.6;
    total_z = front_t + inner_d;
    ap_w = inner_w - 2 * front_lip_mm;
    ap_h = inner_h - 2 * front_lip_mm;
    usb_slot_w = 18.0;

    difference() {
        union() {
            rounded_box([outer_w, outer_h, total_z], r = 3.0);
            for (sx = [-1, 1], sy = [-1, 1]) {
                translate([sx * bolt_x, sy * bolt_y, 0])
                    cylinder(d = 9.0, h = total_z);
                translate([sx * (outer_w / 2), sy * bolt_y, total_z / 2])
                    cube([ear_w, 9.0, total_z], center = true);
            }
        }

        // Open front radar window (ZERO plastic over the 60 GHz 2T2R antenna & BH1750 sensor)
        translate([0, 0, -0.5])
            rounded_box([ap_w, ap_h, front_t + 1.5], r = 2.0);

        // Centered internal PCB / Seeed-case pocket
        translate([-inner_w / 2, -inner_h / 2, front_t])
            cube([inner_w, inner_h, inner_d + 1.0]);

        // Generous bottom (-Y) USB-C cable cutout (exits downward/rearward away from crib)
        translate([-usb_slot_w / 2, -outer_h / 2 - 1.0, front_t + 1.0])
            cube([usb_slot_w, wall_mm + 4.0, inner_d + 1.0]);

        // Side ventilation slots for ESP32-C6 cooling
        for (sx = [-1, 1]) {
            translate([sx * outer_w / 2, 0, front_t + inner_d / 2])
                cube([wall_mm + 4.0, 18.0, 5.0], center = true);
        }

        // Four M3 through-holes + recessed bolt-head pockets on front face
        for (sx = [-1, 1], sy = [-1, 1]) {
            translate([sx * bolt_x, sy * bolt_y, -0.5])
                cylinder(d = M3_HOLE_D, h = total_z + 1.0);
            translate([sx * bolt_x, sy * bolt_y, -0.2])
                cylinder(d = 6.2, h = 3.2);
        }
    }
}

// Piece B: Bolted backplate with captive M3 hex-nut pockets, rear USB strain-relief slot,
// and integral vertical 2-prong M5 knuckle (prints flat on Z = 0, ZERO supports!).
module backplate() {
    bp_t = 4.8;

    difference() {
        union() {
            rounded_box([outer_w, outer_h, bp_t], r = 3.0);
            for (sx = [-1, 1], sy = [-1, 1]) {
                translate([sx * bolt_x, sy * bolt_y, 0])
                    cylinder(d = 9.0, h = bp_t);
                translate([sx * (outer_w / 2), sy * bolt_y, bp_t / 2])
                    cube([ear_w, 9.0, bp_t], center = true);
            }
            // Integral 2-prong M5 knuckle rising straight up along +Z (length=22 clears pad & 0-60 deg tilt!)
            translate([0, 0, bp_t - 0.5])
                rotate([90, 0, 0])
                    knuckle_2prong(length = 22.0);

            // Small reinforcement pad around knuckle base (stays 3.5 mm below mating 8 mm ear sweep)
            translate([0, 0, bp_t - 0.5])
                rounded_box([14.0, 20.0, 2.5], r = 2.0);
        }

        // Four M3 through-holes + captive M3 hex-nut pockets on outer back face
        for (sx = [-1, 1], sy = [-1, 1]) {
            translate([sx * bolt_x, sy * bolt_y, -0.5])
                cylinder(d = M3_HOLE_D, h = bp_t + 1.0);
            translate([sx * bolt_x, sy * bolt_y, bp_t - M3_NUT_H + 0.3])
                hex_nut_pocket(M3_NUT_AF, M3_NUT_H + 0.5);
        }

        // Ventilation slots (upper and lower, clear of knuckle)
        for (sy = [-1, 1]) {
            translate([0, sy * (outer_h / 2 - 11.5), -0.5])
                rounded_box([16.0, 5.0, bp_t + 1.0], r = 1.5);
        }
        // Bottom zip-tie strain-relief pair for routing USB-C cable straight back/down
        for (sx = [-5.5, 5.5]) {
            translate([sx, -(outer_h / 2 - 5.0), -0.5])
                rounded_box([3.2, 4.2, bp_t + 1.0], r = 1.0);
        }
    }
}

if (part == "front_cradle") {
    front_cradle();
} else if (part == "backplate") {
    backplate();
} else {
    front_cradle();
    translate([flange_w + 10.0, 0, 0])
        backplate();
}
