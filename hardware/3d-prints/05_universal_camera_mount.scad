// CheckBaby 05 — Universal Camera Adapter Plate (UniFi G3/G4/G6 Instant, Tapo, Reolink & 1/4"-20)
//
// Mates with the exact same M5 3-prong knuckle on 02_wall_corner_bracket.scad or 03_rod_top_head.scad.
// Supports nearly every compact nursery camera with zero proprietary lock-in:
// - Ubiquiti UniFi Protect G4 Instant / G6 Instant: bolt the included 2-screw OEM wall mount plate
//   onto the M3 slots using 2x M3x10 bolts + M3 nyloc nuts, then snap the camera in.
// - Ubiquiti UniFi Protect G3 Instant / tripod cameras: use a standard 1/4"-20 bolt through the center hole.
// - TP-Link Tapo C110 / C120 / C225 & Reolink E1 / E1 Pro: bolt the included OEM mounting plate onto the M3 slots.
//
// Print orientation: flat on camera-mounting face Z = 0, integral 2-prong M5 knuckle rises along +Z -> ZERO supports!

include <lib_joints.scad>;

/* [Plate Dimensions] */
plate_w = 58.0;            // [54:2:72]
plate_h = 58.0;            // [54:2:72]
plate_t = 6.0;             // [5:0.5:8]

// Horizontal/vertical M3 slot span (fits OEM plates with 16 mm to 44 mm hole spacing)
slot_min_r = 8.0;          // Half of 16 mm min spacing
slot_max_r = 22.0;         // Half of 44 mm max spacing

/* [Hidden] */
eff_slot_max_r = min(slot_max_r, plate_w / 2 - 5.5);

module m3_slot_with_nut_channel(angle_deg) {
    rotate([0, 0, angle_deg]) {
        // M3 shank through-slot
        hull() {
            translate([slot_min_r, 0, -0.5]) cylinder(d = M3_HOLE_D, h = plate_t + 1.0);
            translate([eff_slot_max_r, 0, -0.5]) cylinder(d = M3_HOLE_D, h = plate_t + 1.0);
        }
        // Rear nut-channel recess (sits on +Z back face so M3 nuts/washers stay flush)
        hull() {
            translate([slot_min_r, 0, plate_t - M3_NUT_H]) cylinder(d = M3_NUT_AF + 0.6, h = M3_NUT_H + 0.5);
            translate([eff_slot_max_r, 0, plate_t - M3_NUT_H]) cylinder(d = M3_NUT_AF + 0.6, h = M3_NUT_H + 0.5);
        }
    }
}

module universal_camera_mount() {
    difference() {
        union() {
            // Flat universal adapter plate on Z = 0..plate_t
            rounded_box([plate_w, plate_h, plate_t], r = 5.0);

            // Rear 2-prong M5 knuckle offset slightly above center (length=22 clears pad & 0-60 deg tilt!)
            translate([0, 12.0, plate_t - 0.5])
                rotate([90, 0, 0])
                    knuckle_2prong(length = 22.0);
            // Smooth base reinforcement around knuckle (stays 3.5 mm below mating 8 mm ear sweep)
            translate([0, 12.0, plate_t - 0.5])
                rounded_box([14.0, 20.0, 2.5], r = 2.0);
        }

        // Central 1/4"-20 camera tripod bolt hole (6.6 mm clearance) with rear thumbscrew recess
        translate([0, -6.0, -0.5])
            cylinder(d = 6.7, h = plate_t + 1.0);
        translate([0, -6.0, plate_t - 2.6])
            cylinder(d = 14.0, h = 3.0);

        // Two horizontal + two lower-diagonal M3 slots for OEM wall plates (UniFi G4/G6 Instant, Tapo, Reolink)
        // Clear of the rear M5 knuckle boss at Y = +12 mm!
        translate([0, -6.0, 0]) {
            m3_slot_with_nut_channel(0);
            m3_slot_with_nut_channel(180);
        }
        // Additional upper-left / upper-right M3 vertical-plate slots (clear of central knuckle)
        for (sx = [-18.0, 18.0]) {
            hull() {
                translate([sx, 8.0, -0.5]) cylinder(d = M3_HOLE_D, h = plate_t + 1.0);
                translate([sx, 20.0, -0.5]) cylinder(d = M3_HOLE_D, h = plate_t + 1.0);
            }
            hull() {
                translate([sx, 8.0, plate_t - M3_NUT_H]) cylinder(d = M3_NUT_AF + 0.6, h = M3_NUT_H + 0.5);
                translate([sx, 20.0, plate_t - M3_NUT_H]) cylinder(d = M3_NUT_AF + 0.6, h = M3_NUT_H + 0.5);
            }
        }

        // Bottom U-notch for clean rear USB-C / 5 V camera power cable routing
        translate([0, -plate_h / 2 + 3.0, -0.5])
            rounded_box([14.0, 12.0, plate_t + 1.0], r = 3.0);
    }
}

universal_camera_mount();
