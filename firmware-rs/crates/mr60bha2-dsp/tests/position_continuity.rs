//! Position continuity at the public UART boundary, with no synthetic target IDs.
use mr60bha2_dsp::{
    Config, FRAME_ALT_POSITION, FRAME_BREATH_RATE, FRAME_DISTANCE, FRAME_PHASE, FRAME_TARGET_INFO,
    MAX_FRAME_LEN, Mr60bha2Processor, VitalStatus, encode_frame,
};

fn send(p: &mut Mr60bha2Processor, t: f64, kind: u16, data: &[u8]) {
    let mut frame = [0; MAX_FRAME_LEN];
    let len = encode_frame(1, kind, data, &mut frame).unwrap();
    let mut complete = 0;
    for &byte in &frame[..len] {
        complete += usize::from(p.feed(byte, t).is_some());
    }
    assert_eq!(complete, 1);
}

fn target(p: &mut Mr60bha2Processor, t: f64, x: f32, y: f32) {
    let mut data = [0; 20];
    data[0] = 1;
    data[4..8].copy_from_slice(&x.to_le_bytes());
    data[8..12].copy_from_slice(&y.to_le_bytes());
    send(p, t, FRAME_TARGET_INFO, &data);
}

fn alt(p: &mut Mr60bha2Processor, t: f64, x: f32, y: f32) {
    let mut data = [0; 8];
    data[..4].copy_from_slice(&x.to_le_bytes());
    data[4..].copy_from_slice(&y.to_le_bytes());
    send(p, t, FRAME_ALT_POSITION, &data);
}

fn distance(p: &mut Mr60bha2Processor, t: f64) {
    let mut data = [0; 8];
    data[0] = 1;
    data[4..].copy_from_slice(&72.11_f32.to_le_bytes());
    send(p, t, FRAME_DISTANCE, &data);
}

fn raw(p: &mut Mr60bha2Processor, t: f64, rate: f32) {
    send(p, t, FRAME_BREATH_RATE, &rate.to_le_bytes());
}

#[test]
fn displacement_after_empty_track_invalidates_raw_evidence() {
    for gap in [false, true] {
        let mut p = Mr60bha2Processor::default();
        target(&mut p, 0.0, -0.4, 0.6);
        distance(&mut p, 0.0);
        raw(&mut p, 0.0, 37.0);
        assert_eq!(p.evaluate(0.0).status, VitalStatus::Periodic);
        if gap {
            send(&mut p, 0.1, FRAME_TARGET_INFO, &[0; 4]);
        }
        target(&mut p, 0.2, 0.4, 0.6);
        raw(&mut p, 0.2, 0.0);
        let changed = p.evaluate(0.2);
        assert_eq!(changed.status, VitalStatus::Unusable, "gap={gap}");
        assert!(changed.breath_rate.is_nan());
        // A newly established rate can start its own evidence history.
        raw(&mut p, 0.3, 37.0);
        assert_eq!(p.evaluate(0.3).status, VitalStatus::Periodic);
        raw(&mut p, 0.4, 0.0);
        assert_eq!(p.evaluate(0.4).status, VitalStatus::NoMotion);
    }
}

#[test]
fn nearby_reacquisition_after_empty_slots_keeps_range_fallback() {
    let mut p = Mr60bha2Processor::default();
    target(&mut p, 0.0, -0.4, 0.6);
    distance(&mut p, 0.0);
    raw(&mut p, 0.0, 37.0);
    assert_eq!(p.evaluate(0.0).status, VitalStatus::Periodic);
    target(&mut p, 0.1, 0.0, 0.0);
    send(&mut p, 0.2, FRAME_TARGET_INFO, &[0; 4]);
    assert_eq!(p.evaluate(0.2).position_source, "range");
    target(&mut p, 0.3, -0.37, 0.6);
    assert_eq!(p.evaluate(0.3).status, VitalStatus::Periodic);
}

#[test]
fn reacquisition_cannot_reuse_a_different_tracks_phase_window() {
    let mut p = Mr60bha2Processor::default();
    for i in 0..=120 {
        let t = f64::from(i) / 10.0;
        target(&mut p, t, -0.4, 0.6);
        distance(&mut p, t);
        let total = (0.6 * (std::f64::consts::TAU * 0.7 * t).sin()) as f32;
        let mut data = [0; 12];
        data[..4].copy_from_slice(&total.to_le_bytes());
        send(&mut p, t, FRAME_PHASE, &data);
    }
    assert_eq!(p.evaluate(12.0).status, VitalStatus::Periodic);
    target(&mut p, 12.01, 0.0, 0.0);
    target(&mut p, 12.02, 0.4, 0.6);
    let out = p.evaluate(12.02);
    assert_eq!(out.status, VitalStatus::Unusable);
    assert!(out.breath_rate.is_nan() && out.heart_rate.is_nan());
}

#[test]
fn simultaneous_equal_radius_opposite_positions_conflict() {
    for range in [false, true] {
        for reverse in [false, true] {
            let mut p = Mr60bha2Processor::default();
            if reverse {
                alt(&mut p, 0.0, 0.4, 0.6);
            }
            if range {
                distance(&mut p, 0.0);
            }
            target(&mut p, 0.0, -0.4, 0.6);
            if !reverse {
                alt(&mut p, 0.0, 0.4, 0.6);
            }
            raw(&mut p, 0.0, 37.0);
            let out = p.evaluate(0.0);
            assert_eq!(out.quality, "position_conflict");
            assert_eq!(out.status, VitalStatus::Unusable);
            assert!(!out.in_bed_valid && out.distance_cm.is_nan());
            assert!(out.breath_rate.is_nan() && out.heart_rate.is_nan());
            alt(&mut p, 0.1, -0.4, 0.6);
            assert_eq!(p.evaluate(0.1).status, VitalStatus::Unusable);
            raw(&mut p, 0.2, 37.0);
            assert_eq!(p.evaluate(0.2).status, VitalStatus::Periodic);
        }
    }
}

#[test]
fn two_dimensional_tolerance_is_euclidean_and_independent_of_bed_yaw() {
    for (x, y, accepted) in [(0.12, 0.6, true), (0.1201, 0.6, false), (0.09, 0.69, false)] {
        let mut p = Mr60bha2Processor::new(Config {
            bed_yaw_deg: 20.0,
            ..Config::default()
        });
        target(&mut p, 0.0, 0.0, 0.6);
        alt(&mut p, 0.0, x, y);
        raw(&mut p, 0.0, 37.0);
        let out = p.evaluate(0.0);
        assert_eq!(out.status == VitalStatus::Periodic, accepted, "{x}, {y}");
        assert_eq!(out.quality == "position_conflict", !accepted);
    }
}

#[test]
fn matching_range_cannot_hide_a_jump_on_alternate_or_replaced_stream() {
    for first_uses_alt in [false, true] {
        let mut p = Mr60bha2Processor::default();
        distance(&mut p, 0.0);
        if first_uses_alt {
            alt(&mut p, 0.0, -0.4, 0.6);
        } else {
            target(&mut p, 0.0, -0.4, 0.6);
        }
        raw(&mut p, 0.0, 37.0);
        assert_eq!(p.evaluate(0.0).status, VitalStatus::Periodic);
        send(&mut p, 0.1, FRAME_TARGET_INFO, &[0; 4]);
        alt(&mut p, 0.2, 0.4, 0.6);
        raw(&mut p, 0.2, 0.0);
        assert_eq!(p.evaluate(0.2).status, VitalStatus::Unusable);
    }
}

#[test]
fn all_three_reports_must_agree_pairwise() {
    let mut p = Mr60bha2Processor::default();
    target(&mut p, 0.0, 0.0, 0.62);
    // Both 72.11 and 52 cm agree with the track within 12 cm, but differ
    // by more than 20 cm from one another.
    distance(&mut p, 0.0);
    alt(&mut p, 0.0, 0.0, 0.52);
    raw(&mut p, 0.0, 37.0);
    let out = p.evaluate(0.0);
    assert_eq!(out.quality, "position_conflict");
    assert_eq!(out.status, VitalStatus::Unusable);
}

#[test]
fn multiple_targets_remain_ambiguous_regardless_of_last_slot() {
    let mut p = Mr60bha2Processor::default();
    let mut slots = [0; 36];
    slots[0] = 2;
    for (offset, x) in [(4, -0.4_f32), (20, 0.4_f32)] {
        slots[offset..offset + 4].copy_from_slice(&x.to_le_bytes());
        slots[offset + 4..offset + 8].copy_from_slice(&0.6_f32.to_le_bytes());
    }
    send(&mut p, 0.0, FRAME_TARGET_INFO, &slots);
    alt(&mut p, 0.0, -0.4, 0.6);
    raw(&mut p, 0.0, 37.0);
    let out = p.evaluate(0.0);
    assert_eq!(out.quality, "ambiguous_target");
    assert_eq!(out.status, VitalStatus::Unusable);
}

#[test]
fn disabled_or_stale_2d_stream_does_not_veto_range_and_alternate() {
    for enabled in [false, true] {
        let mut p = Mr60bha2Processor::new(Config {
            use_2d_zone: enabled,
            ..Config::default()
        });
        target(&mut p, 0.0, -0.4, 0.6);
        let t = if enabled {
            distance(&mut p, 9.0);
            10.1
        } else {
            0.0
        };
        distance(&mut p, t);
        alt(&mut p, t, 0.4, 0.6);
        raw(&mut p, t, 37.0);
        assert_eq!(p.evaluate(t).status, VitalStatus::Periodic);
    }
}
