//! Zero-allocation `no_std` UART parser, 2D bed-zone filter, and phase-domain
//! breathing-movement hint DSP for the Seeed Studio MR60BHA2 60 GHz mmWave radar.
//!
//! Designed as a parallel Rust counterpart to `esphome/components/checkbaby_mr60bha2/mr60bha2_dsp.h`,
//! targeting Seeed XIAO ESP32-C6 (`riscv32imac-unknown-none-elf`) as well as host replay tools.
//!
//! NOT A MEDICAL DEVICE. Output is a breathing-movement hint only.

#![cfg_attr(not(feature = "std"), no_std)]
#![deny(unsafe_code)]

pub mod dsp;
#[cfg(feature = "ffi")]
pub mod ffi;
pub mod protocol;

pub use dsp::{Config, MonotonicMillis, Mr60bha2Processor, Output, Profile, VitalStatus};
pub use protocol::{
    calc_checksum, encode_frame, normalize_range_cm, wrap_pi, FRAME_ALT_POSITION,
    FRAME_BREATH_RATE, FRAME_DISTANCE, FRAME_FIRMWARE, FRAME_HEART_RATE, FRAME_HUMAN_EXIST,
    FRAME_PHASE, FRAME_POINT_CLOUD, FRAME_SOF, FRAME_STATUS_CODE, FRAME_TARGET_INFO, MAX_FRAME_LEN,
    MAX_PAYLOAD_LEN,
};

#[cfg(test)]
mod tests {
    #[cfg(not(feature = "std"))]
    extern crate std;
    use std::vec::Vec;

    use super::*;
    use crate::protocol::TWO_PI;

    fn make_frame(frame_type: u16, payload: &[u8]) -> Vec<u8> {
        let mut buf = [0u8; MAX_FRAME_LEN];
        let len = encode_frame(0x0001, frame_type, payload, &mut buf).expect("frame fits");
        buf[..len].to_vec()
    }

    fn feed_frame(proc: &mut Mr60bha2Processor, frame: &[u8], t_s: f64) -> usize {
        let mut count = 0;
        for &b in frame {
            if proc.feed(b, t_s).is_some() {
                count += 1;
            }
        }
        count
    }

    fn phase_frame(total: f32, breath: f32, heart: f32) -> Vec<u8> {
        let mut p = Vec::with_capacity(12);
        p.extend_from_slice(&total.to_le_bytes());
        p.extend_from_slice(&breath.to_le_bytes());
        p.extend_from_slice(&heart.to_le_bytes());
        make_frame(FRAME_PHASE, &p)
    }

    fn breath_frame(rate: f32) -> Vec<u8> {
        make_frame(FRAME_BREATH_RATE, &rate.to_le_bytes())
    }

    fn distance_frame(flag: u32, range: f32) -> Vec<u8> {
        let mut p = Vec::with_capacity(8);
        p.extend_from_slice(&flag.to_le_bytes());
        p.extend_from_slice(&range.to_le_bytes());
        make_frame(FRAME_DISTANCE, &p)
    }

    fn targets_frame(targets: &[(f32, f32, i32, i32)], frame_type: u16) -> Vec<u8> {
        let mut p = Vec::with_capacity(4 + targets.len() * 16);
        p.extend_from_slice(&(targets.len() as u32).to_le_bytes());
        for &(x, y, dop, cid) in targets {
            p.extend_from_slice(&x.to_le_bytes());
            p.extend_from_slice(&y.to_le_bytes());
            p.extend_from_slice(&dop.to_le_bytes());
            p.extend_from_slice(&cid.to_le_bytes());
        }
        make_frame(frame_type, &p)
    }

    #[test]
    fn checksum_resync_recovers_after_boot_garbage_with_embedded_sof() {
        let mut proc = Mr60bha2Processor::default();
        // Garbage containing 0x01 followed by bad header bytes, then a valid firmware frame.
        let mut stream = std::vec![0xAA, 0x01, 0x00, 0x01, 0x00, 0x04, 0x0A, 0x14, 0x00];
        stream.extend(make_frame(FRAME_FIRMWARE, &[0x01, 0x01, 0x06, 0x0C]));
        assert_eq!(feed_frame(&mut proc, &stream, 1.0), 1);
        let out = proc.evaluate(1.0);
        assert!(out.has_firmware);
        assert_eq!((out.fw_major, out.fw_sub, out.fw_modified), (1, 6, 12));
        assert!(out.checksum_errors >= 1);
    }

    #[test]
    fn infant_phase_dsp_detects_breathing_and_heart_rate() {
        let mut proc = Mr60bha2Processor::default();
        let f_breath = 36.0f32 / 60.0;
        let f_heart = 126.0f32 / 60.0;
        for i in 0..=140 {
            let t = (i as f64) * 0.1;
            if i % 5 == 0 {
                feed_frame(
                    &mut proc,
                    &targets_frame(&[(0.0, 0.65, 0, 1)], FRAME_TARGET_INFO),
                    t,
                );
            }
            let total = 0.6 * libm::sinf(TWO_PI * f_breath * (t as f32))
                + 0.08 * libm::sinf(TWO_PI * f_heart * (t as f32));
            feed_frame(&mut proc, &phase_frame(total, 0.0, 0.0), t);
        }
        let out = proc.evaluate(14.0);
        assert_eq!(out.status, VitalStatus::Periodic);
        assert!(out.in_bed_valid && out.in_bed);
        assert!((out.breath_rate - 36.0).abs() < 2.5);
        assert!((out.heart_rate - 126.0).abs() < 5.0);
        assert!((out.phase_rate_hz - 10.0).abs() < 0.3);
    }

    #[test]
    fn weak_motion_on_either_channel_invalidates_quiet_evidence() {
        for (total_amp, breath_amp) in [(0.04, 0.04), (0.06, 0.06), (0.0007, 0.0), (0.0, 0.0007)] {
            let mut p = Mr60bha2Processor::default();
            for i in 0..=320 {
                let t = f64::from(i) / 10.0;
                let signal = libm::sin(core::f64::consts::PI * t) as f32;
                let (total, breath) = match i {
                    0..=140 => (0.60 * signal, 0.0),
                    141..=260 => (total_amp * signal, breath_amp * signal),
                    // Dropping to flat input cannot restore old evidence.
                    _ => (0.0, 0.0),
                };
                feed_frame(&mut p, &distance_frame(1, 70.0), t);
                feed_frame(&mut p, &phase_frame(total, breath, 0.0), t);
                if i == 140 {
                    assert_eq!(p.evaluate(t).status, VitalStatus::Periodic);
                } else if i >= 180 && i % 20 == 0 {
                    let out = p.evaluate(t);
                    assert_eq!(out.status, VitalStatus::Unusable);
                    assert_eq!(out.quality, "low_confidence");
                    assert!(out.breath_rate.is_nan() && out.heart_rate.is_nan());
                }
            }
        }
    }

    #[test]
    fn check_native_support_on_the_selected_channel() {
        // A 255-sample window is decimated exactly 2:1 on the 128-point grid.
        // The high tones are indistinguishable from the low ones on that grid.
        let grid_hz = 127.0 / 12.0;
        for (b_hz, h_hz, expect_breath, expect_heart) in [
            (0.70, 2.10, true, true),
            (grid_hz - 0.70, 2.10, false, false),
            (0.70, grid_hz - 2.10, true, false),
        ] {
            let mut p = Mr60bha2Processor::default();
            // Pre-roll wraps the ring and leaves a sample outside the window.
            for i in 0..=381 {
                let t = 6.0 * f64::from(i) / 127.0;
                let angle = core::f64::consts::TAU * t;
                let b = (0.2 * libm::sin(b_hz * angle)) as f32;
                let h = (0.12 * libm::sin(h_hz * angle)) as f32;
                feed_frame(&mut p, &distance_frame(1, 70.0), t);
                feed_frame(&mut p, &phase_frame(0.0, b, h), t);
            }
            let out = p.evaluate(18.0);
            if expect_breath {
                assert_eq!(out.status, VitalStatus::Periodic);
                assert!((out.breath_rate - 42.0).abs() < 1.0);
            } else {
                assert_eq!(out.status, VitalStatus::Unusable);
                assert!(out.breath_rate.is_nan());
            }
            if expect_heart {
                // A dedicated channel may coincide with a harmonic.
                assert!((out.heart_rate - 126.0).abs() < 1.0);
            } else {
                assert!(out.heart_rate.is_nan());
            }
        }
    }

    #[test]
    fn position_expiry_between_evaluations_breaks_phase_history() {
        let mut p = Mr60bha2Processor::default();
        for i in 0..=320 {
            let t = f64::from(i) / 10.0;
            if !(143..247).contains(&i) {
                feed_frame(&mut p, &distance_frame(1, 70.0), t);
            }
            let phase = if i < 247 {
                0.6 * libm::sinf(TWO_PI * 0.70 * t as f32)
            } else {
                0.0
            };
            feed_frame(&mut p, &phase_frame(phase, 0.0, 0.0), t);
            if i == 142 {
                assert_eq!(p.evaluate(t).status, VitalStatus::Periodic);
            } else if i >= 260 && i % 20 == 0 {
                let out = p.evaluate(t);
                assert_eq!(out.status, VitalStatus::Unusable);
                assert!(out.breath_rate.is_nan() && out.heart_rate.is_nan());
            }
        }
    }

    #[test]
    fn pending_empty_bed_and_post_motion_never_emit_false_no_motion() {
        let cfg = Config {
            leave_delay_s: 60.0,
            ..Default::default()
        };
        let mut proc = Mr60bha2Processor::new(cfg);
        feed_frame(
            &mut proc,
            &targets_frame(&[(0.0, 0.60, 0, 1)], FRAME_TARGET_INFO),
            1.0,
        );
        feed_frame(&mut proc, &breath_frame(32.0), 1.0);
        assert_eq!(proc.evaluate(1.5).status, VitalStatus::Periodic);

        // Doppler gross motion clears cached pre-movement breathing evidence.
        feed_frame(
            &mut proc,
            &targets_frame(&[(0.0, 0.60, 3, 1)], FRAME_TARGET_INFO),
            2.0,
        );
        assert_eq!(proc.evaluate(2.5).status, VitalStatus::GrossMotion);

        // Lingering raw rate during motion hold must not re-arm breathing.
        feed_frame(
            &mut proc,
            &targets_frame(&[(0.0, 0.60, 0, 1)], FRAME_TARGET_INFO),
            3.0,
        );
        feed_frame(&mut proc, &breath_frame(32.0), 3.0);
        for s in 7..=36 {
            feed_frame(
                &mut proc,
                &targets_frame(&[(0.0, 0.60, 0, 1)], FRAME_TARGET_INFO),
                f64::from(s),
            );
            if s >= 18 {
                feed_frame(&mut proc, &breath_frame(0.0), f64::from(s));
            }
            assert_eq!(proc.evaluate(f64::from(s)).status, VitalStatus::Unusable);
        }

        // Re-establish breathing, then start empty-bed transition -> must be Unusable during debounce.
        feed_frame(
            &mut proc,
            &targets_frame(&[(0.0, 0.60, 0, 1)], FRAME_TARGET_INFO),
            38.0,
        );
        feed_frame(&mut proc, &breath_frame(34.0), 38.0);
        assert_eq!(proc.evaluate(38.5).status, VitalStatus::Periodic);

        for s in 40..=65 {
            feed_frame(
                &mut proc,
                &targets_frame(&[], FRAME_TARGET_INFO),
                f64::from(s),
            );
            feed_frame(&mut proc, &distance_frame(0, 0.0), f64::from(s));
            feed_frame(&mut proc, &breath_frame(0.0), f64::from(s));
            assert_eq!(proc.evaluate(f64::from(s)).status, VitalStatus::Unusable);
        }
    }

    #[test]
    fn distance_meters_legacy_4byte_and_alt_position_work() {
        let mut proc = Mr60bha2Processor::default();
        feed_frame(&mut proc, &distance_frame(1, 0.72), 1.0);
        feed_frame(&mut proc, &breath_frame(34.0), 1.0);
        let out = proc.evaluate(1.5);
        assert_eq!(out.status, VitalStatus::Periodic);
        assert!((out.distance_cm - 72.0).abs() < 0.1);

        // Legacy 4-byte float (0.68 m)
        feed_frame(
            &mut proc,
            &make_frame(FRAME_DISTANCE, &0.68f32.to_le_bytes()),
            2.0,
        );
        assert!((proc.evaluate(2.5).distance_cm - 68.0).abs() < 0.1);

        // 0x0A04 empty (0,0) slot skipped; 0x0A17 fallback respects 2D zone
        let mut proc2 = Mr60bha2Processor::default();
        feed_frame(
            &mut proc2,
            &targets_frame(&[(0.0, 0.0, 0, 0)], FRAME_TARGET_INFO),
            1.0,
        );
        assert_eq!(proc2.evaluate(1.5).target_count, 0);
        let mut alt = Vec::with_capacity(8);
        alt.extend_from_slice(&0.10f32.to_le_bytes());
        alt.extend_from_slice(&0.65f32.to_le_bytes());
        feed_frame(&mut proc2, &make_frame(FRAME_ALT_POSITION, &alt), 2.0);
        feed_frame(&mut proc2, &breath_frame(36.0), 2.0);
        let out2 = proc2.evaluate(2.5);
        assert!(out2.in_bed_valid && out2.in_bed && out2.status == VitalStatus::Periodic);
    }

    #[test]
    fn monotonic_millis_wraps_cleanly() {
        let mut clk = MonotonicMillis::new();
        let t0 = clk.update(u32::MAX - 500);
        let t1 = clk.update(500);
        assert!(((t1 - t0) - 1.001).abs() < 1e-6);
    }

    #[test]
    fn false_positive_header_recovers_embedded_and_trailing_frames_and_edge_guards() {
        let mut proc = Mr60bha2Processor::default();
        let mut fake_hdr = std::vec![FRAME_SOF, 0x00, 0x01, 0x00, 0x17, 0x0A, 0x14];
        fake_hdr.push(calc_checksum(&fake_hdr));
        let fw = make_frame(FRAME_FIRMWARE, &[0x01, 0x01, 0x06, 0x0C]);
        let br = breath_frame(34.0);

        let mut stream = fake_hdr;
        stream.extend(&fw);
        stream.extend(&br);
        for &b in &stream {
            proc.feed(b, 1.0);
        }
        feed_frame(&mut proc, &distance_frame(1, 0.70), 1.0);
        let out = proc.evaluate(1.5);
        assert!(out.checksum_errors >= 1);
        assert!(out.has_firmware && (out.fw_major, out.fw_sub, out.fw_modified) == (1, 6, 12));
        assert_eq!(out.status, VitalStatus::Periodic);
        assert!((out.breath_rate - 34.0).abs() < 0.1);

        // Huge ghost coordinate filtered, i32::MIN Doppler triggers gross motion, NaN fails closed.
        let mut proc2 = Mr60bha2Processor::default();
        feed_frame(
            &mut proc2,
            &targets_frame(
                &[(1e30, 0.0, 0, 1), (0.0, 0.65, i32::MIN, 2)],
                FRAME_TARGET_INFO,
            ),
            1.0,
        );
        assert_eq!(proc2.evaluate(1.5).invalid_frames, 1);
        feed_frame(
            &mut proc2,
            &targets_frame(&[(0.0, 0.65, i32::MIN, 2)], FRAME_TARGET_INFO),
            2.0,
        );
        let out2 = proc2.evaluate(2.5);
        assert_eq!(out2.target_count, 1);
        assert_eq!(out2.targets_in_bed, 1);
        assert!(out2.distance_cm.is_finite());
        assert_eq!(out2.status, VitalStatus::GrossMotion);

        let out_nan = proc2.evaluate(f64::NAN);
        assert_eq!(out_nan.status, VitalStatus::Unusable);
        assert!(!out_nan.in_bed_valid);

        // Large 0x0A17 jump (>12 cm) triggers gross_motion and clears breathing evidence.
        let mut proc3 = Mr60bha2Processor::default();
        let mut alt1 = Vec::with_capacity(8);
        alt1.extend_from_slice(&0.0f32.to_le_bytes());
        alt1.extend_from_slice(&0.65f32.to_le_bytes());
        feed_frame(&mut proc3, &make_frame(FRAME_ALT_POSITION, &alt1), 1.0);
        feed_frame(&mut proc3, &breath_frame(34.0), 1.0);
        assert_eq!(proc3.evaluate(1.5).status, VitalStatus::Periodic);

        let mut alt2 = Vec::with_capacity(8);
        alt2.extend_from_slice(&0.0f32.to_le_bytes());
        alt2.extend_from_slice(&0.95f32.to_le_bytes());
        feed_frame(&mut proc3, &make_frame(FRAME_ALT_POSITION, &alt2), 2.0);
        feed_frame(&mut proc3, &breath_frame(0.0), 2.0);
        assert_eq!(proc3.evaluate(2.5).status, VitalStatus::GrossMotion);

        feed_frame(&mut proc3, &make_frame(FRAME_ALT_POSITION, &alt2), 7.0);
        feed_frame(&mut proc3, &breath_frame(0.0), 7.0);
        assert_eq!(proc3.evaluate(7.5).status, VitalStatus::Unusable);

        // feed_with reports EVERY recovered frame when resync recovers 2 frames in a single call.
        let mut proc4 = Mr60bha2Processor::default();
        let mut fake25 = std::vec![FRAME_SOF, 0x00, 0x01, 0x00, 25, 0x0A, 0x14];
        fake25.push(calc_checksum(&fake25));
        let mut multi = fake25;
        multi.extend(&fw);
        multi.extend(&br);
        let mut seen = Vec::new();
        for &b in &multi {
            proc4.feed_with(b, 1.0, |ft| seen.push(ft));
        }
        assert_eq!(seen, std::vec![FRAME_FIRMWARE, FRAME_BREATH_RATE]);
    }

    #[test]
    fn corner_mount_rotated_crib_zone_rejects_parent_on_both_sides() {
        // Left-corner mount (+35 deg): X=[0, 75], Y=[20, 135].
        let mut proc = Mr60bha2Processor::default();
        proc.config_mut().leave_delay_s = 10.0;
        proc.set_bed_zone(0.0, 75.0, 20.0, 135.0);
        proc.set_bed_yaw_deg(35.0);

        feed_frame(
            &mut proc,
            &targets_frame(
                &[(-0.467, 0.406, 0, 1), (0.00, 0.90, 0, 2)],
                FRAME_TARGET_INFO,
            ),
            1.0,
        );
        feed_frame(&mut proc, &breath_frame(38.0), 1.0);
        let out = proc.evaluate(1.5);
        assert_eq!(out.target_count, 2);
        assert_eq!(out.targets_in_bed, 1);
        assert!(out.in_bed_valid && out.in_bed);
        assert_eq!(out.status, VitalStatus::Unusable);

        // Parent alone outside left crib rail -> targets_in_bed = 0 -> Unusable then BedEmpty.
        feed_frame(
            &mut proc,
            &targets_frame(&[(-0.467, 0.406, 0, 1)], FRAME_TARGET_INFO),
            3.0,
        );
        assert_eq!(proc.evaluate(3.5).status, VitalStatus::Unusable);
        feed_frame(
            &mut proc,
            &targets_frame(&[(-0.467, 0.406, 0, 1)], FRAME_TARGET_INFO),
            9.0,
        );
        feed_frame(
            &mut proc,
            &targets_frame(&[(-0.467, 0.406, 0, 1)], FRAME_TARGET_INFO),
            14.0,
        );
        assert_eq!(proc.evaluate(14.5).status, VitalStatus::BedEmpty);

        // Symmetric right-corner mount (-35 deg): X=[-75, 0], Y=[20, 135].
        let mut proc_r = Mr60bha2Processor::default();
        proc_r.set_bed_zone(-75.0, 0.0, 20.0, 135.0);
        proc_r.set_bed_yaw_deg(-35.0);
        feed_frame(
            &mut proc_r,
            &targets_frame(
                &[(0.467, 0.406, 0, 1), (0.00, 0.90, 0, 2)],
                FRAME_TARGET_INFO,
            ),
            1.0,
        );
        feed_frame(&mut proc_r, &breath_frame(36.0), 1.0);
        let out_r = proc_r.evaluate(1.5);
        assert_eq!(out_r.target_count, 2);
        assert_eq!(out_r.targets_in_bed, 1);
        assert!(out_r.in_bed_valid && out_r.in_bed);

        // Non-finite yaw fails closed.
        proc_r.set_bed_yaw_deg(f32::NAN);
        feed_frame(
            &mut proc_r,
            &targets_frame(&[(0.00, 0.90, 0, 2)], FRAME_TARGET_INFO),
            2.0,
        );
        assert_eq!(proc_r.evaluate(2.5).targets_in_bed, 0);
    }

    #[cfg(feature = "ffi")]
    #[test]
    fn ffi_config_validates_bed_yaw_deg_bounds() {
        let mut raw = ffi::FfiConfig::from(Config::default());
        raw.bed_yaw_deg = 90.0;
        assert!(Config::try_from(raw).is_ok());
        raw.bed_yaw_deg = -90.0;
        assert!(Config::try_from(raw).is_ok());
        raw.bed_yaw_deg = 90.5;
        assert!(Config::try_from(raw).is_err());
        raw.bed_yaw_deg = -90.5;
        assert!(Config::try_from(raw).is_err());
        raw.bed_yaw_deg = f32::NAN;
        assert!(Config::try_from(raw).is_err());
    }

    #[test]
    fn rejects_bursts_undersampling_and_heart_leakage() {
        for hz in [3, 5, 10, 25] {
            for burst in [0.0, 0.3, 0.5] {
                let mut p = Mr60bha2Processor::default();
                for i in 0..=12 * hz {
                    let t = f64::from(i) / f64::from(hz);
                    let stamp = if burst > 0.0 {
                        libm::ceil(t / burst) * burst
                    } else {
                        t
                    };
                    feed_frame(&mut p, &distance_frame(1, 70.0), stamp);
                    feed_frame(
                        &mut p,
                        &phase_frame(0.6 * libm::sinf(TWO_PI * 1.3 * t as f32), 0.0, 0.0),
                        stamp,
                    );
                }
                let o = p.evaluate(12.0);
                if hz >= 10 && burst == 0.0 {
                    assert_eq!(o.status, VitalStatus::Periodic);
                    assert!((o.breath_rate - 78.0).abs() < 1.0);
                } else {
                    assert_eq!(o.status, VitalStatus::Unusable);
                }
                assert!(o.heart_rate.is_nan());
            }
        }
        for rate in [85.0, 90.0, 92.0, 94.0, 96.0, 144.0] {
            let mut p = Mr60bha2Processor::default();
            for i in 0..=300 {
                let t = f64::from(i) / 10.0;
                let b = if i < 140 {
                    0.6 * libm::sinf(TWO_PI * 0.7 * t as f32)
                } else {
                    0.0
                };
                let h = 0.15 * libm::sinf(TWO_PI * rate / 60.0 * t as f32);
                feed_frame(&mut p, &distance_frame(1, 70.0), t);
                feed_frame(&mut p, &phase_frame(b + h, b, h), t);
                if i == 120 {
                    assert_eq!(p.evaluate(t).status, VitalStatus::Periodic);
                }
            }
            // A tone inside or at the edge of the breathing band stays undecided.
            // One clearly above it is a heartbeat and no sign of breathing.
            let expected = if rate == 144.0 {
                VitalStatus::NoMotion
            } else {
                VitalStatus::Unusable
            };
            let o = p.evaluate(30.0);
            assert_eq!(o.status, expected);
            assert!(o.heart_rate.is_nan());
        }
    }

    #[test]
    fn fixed_noise_controls() {
        for colored in [false, true] {
            let mut seed = 17u32;
            for _ in 0..1000 {
                let mut p = Mr60bha2Processor::default();
                let mut last = 0.0;
                for i in 0..=120 {
                    let t = f64::from(i) / 10.0;
                    seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
                    let noise = (0.4 * (f64::from(seed) / 2147483648.0 - 1.0)) as f32;
                    last = if colored {
                        0.65 * last + 0.35 * noise
                    } else {
                        noise
                    };
                    feed_frame(&mut p, &phase_frame(last, 0.0, 0.0), t);
                }
                feed_frame(&mut p, &distance_frame(1, 70.0), 12.0);
                assert_eq!(p.evaluate(12.0).status, VitalStatus::Unusable);
            }
        }
    }

    #[test]
    fn evidence_epochs() {
        for mode in 0..4 {
            let mut p = Mr60bha2Processor::default();
            if mode == 3 {
                feed_frame(
                    &mut p,
                    &targets_frame(&[(0.0, 0.7, 4, 1)], FRAME_TARGET_INFO),
                    0.0,
                );
            }
            for i in 0..=300 {
                let t = f64::from(i) / 10.0;
                let wave = libm::sinf(TWO_PI * 0.7 * t as f32);
                let total = match mode {
                    0 if i > 120 => 0.0,
                    1 if i > 120 => 0.07 * wave,
                    2 if i > 120 => 0.1 * wave + 0.4 * libm::sinf(TWO_PI * 0.15 * t as f32),
                    3 if i >= 40 => 0.0,
                    _ => 0.6 * wave,
                };
                feed_frame(&mut p, &distance_frame(1, 70.0), t);
                if mode != 0 || i <= 200 {
                    feed_frame(&mut p, &phase_frame(total, 0.0, 0.0), t);
                }
                if mode == 0 && i == 160 {
                    feed_frame(&mut p, &breath_frame(37.0), t);
                }
                if i % 20 == 0 {
                    let o = p.evaluate(t);
                    if mode != 3 && i == 120 {
                        assert_eq!(o.status, VitalStatus::Periodic);
                    }
                    if mode == 0 && i == 200 {
                        assert_eq!(o.status, VitalStatus::NoMotion);
                    }
                    if (mode == 3 && i > 40) || i >= 260 {
                        assert_eq!(o.status, VitalStatus::Unusable);
                    }
                }
            }
        }
    }

    /// Breathing that drops to `after` rad at `stop`, seen every 2 s from
    /// `offset` on. Returns the delay of the first and the number of NoMotion.
    fn run_stop(
        profile: Profile,
        hz: f32,
        after: f32,
        (stop, offset): (f64, u32),
        (noise, heart): (f32, f32),
        breath_channel: bool,
        seed: &mut u32,
    ) -> (f64, u32) {
        let mut p = Mr60bha2Processor::new(Config {
            profile,
            ..Config::default()
        });
        let heart_hz = if profile == Profile::Infant { 2.2 } else { 1.2 };
        let held = 0.6 * libm::sinf(TWO_PI * hz * stop as f32);
        let (mut warmed, mut first, mut count) = (false, f64::NAN, 0);
        for i in 0..=500u32 {
            let t = f64::from(i) / 10.0;
            let wave = libm::sinf(TWO_PI * hz * t as f32);
            let b = if t < stop {
                0.6 * wave
            } else {
                held + after * wave
            };
            let h = heart * libm::sinf(TWO_PI * heart_hz * t as f32);
            let mut sum = 0.0;
            for _ in 0..12 {
                *seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                sum += (f64::from(*seed) / 2_147_483_648.0 - 1.0) as f32;
            }
            if i % 5 == 0 {
                feed_frame(&mut p, &distance_frame(1, 70.0), t);
            }
            let channels = if breath_channel { (b, h) } else { (0.0, 0.0) };
            let total = b + h + noise * sum / 2.0;
            feed_frame(&mut p, &phase_frame(total, channels.0, channels.1), t);
            if i % 20 != offset {
                continue;
            }
            let status = p.evaluate(t).status;
            if t < stop {
                warmed |= status == VitalStatus::Periodic;
                assert_ne!(status, VitalStatus::NoMotion);
            } else if status == VitalStatus::NoMotion {
                if count == 0 {
                    first = t - stop;
                }
                count += 1;
            }
        }
        assert!(warmed);
        (first, count)
    }

    #[test]
    fn stop_is_reported_at_every_phase() {
        // The end of breathing, the evaluation and the breathing phase never
        // line up. Noise and a heartbeat remain after a real stop.
        let mut seed = 17;
        for (profile, hz, limit) in [(Profile::Infant, 0.7, 9.0), (Profile::Adult, 0.3, 13.0)] {
            for rest in [
                (0.0, 0.0),
                (0.004, 0.0),
                (0.01, 0.0),
                (0.02, 0.0),
                (0.0, 0.01),
                (0.0, 0.03),
                (0.01, 0.03),
            ] {
                for trial in 0..40u32 {
                    let timing = (20.0 + f64::from(trial) * 0.137, trial % 20);
                    let (first, _) =
                        run_stop(profile, hz, 0.0, timing, rest, trial % 3 == 0, &mut seed);
                    assert!(first <= limit, "{profile:?} {rest:?} {timing:?}: {first}");
                }
            }
        }
    }

    #[test]
    fn shallow_breathing_is_never_a_stop() {
        let mut seed = 17;
        for (profile, slowest, step) in
            [(Profile::Infant, 0.4, 0.08), (Profile::Adult, 0.25, 0.025)]
        {
            for after in [0.03, 0.05, 0.07, 0.1] {
                for noise in [0.0, 0.01, 0.02] {
                    for trial in 0..12u32 {
                        let hz = slowest + step * trial as f32;
                        let timing = (20.0 + f64::from(trial) * 0.37, trial % 20);
                        let rest = (noise, if trial % 2 == 1 { 0.03 } else { 0.0 });
                        let (_, count) =
                            run_stop(profile, hz, after, timing, rest, trial % 3 == 0, &mut seed);
                        assert_eq!(count, 0, "{profile:?} {hz} {after} {rest:?}");
                    }
                }
            }
        }
    }

    #[test]
    fn range_confirms_every_corner_of_the_zone() {
        let run = |max_cm: f32, x: f32, range: f32, alt: bool| {
            let mut p = Mr60bha2Processor::new(Config {
                bed_distance_max_cm: max_cm,
                ..Config::default()
            });
            for i in 0..=200 {
                let t = f64::from(i) / 10.0;
                if i % 5 == 0 {
                    if alt {
                        let mut xy = Vec::from(x.to_le_bytes());
                        xy.extend_from_slice(&1.19f32.to_le_bytes());
                        feed_frame(&mut p, &make_frame(FRAME_ALT_POSITION, &xy), t);
                    } else {
                        feed_frame(&mut p, &targets_frame(&[(x, 1.19, 0, 1)], FRAME_TARGET_INFO), t);
                    }
                    feed_frame(&mut p, &distance_frame(1, range), t);
                }
                let phase = 0.6 * libm::sinf(TWO_PI * 0.7 * t as f32);
                feed_frame(&mut p, &phase_frame(phase, 0.0, 0.0), t);
            }
            p.evaluate(20.0)
        };
        for max_cm in [Config::default().bed_distance_max_cm, 110.0] {
            for alt in [false, true] {
                for x in [-0.44f32, 0.44] {
                    let out = run(max_cm, x, 100.0 * libm::hypotf(x, 1.19), alt);
                    assert!(out.in_bed_valid && out.in_bed);
                    assert_eq!(out.status, VitalStatus::Periodic);
                }
                // A range that belongs to something else still contradicts the point.
                let out = run(max_cm, 0.44, 145.0, alt);
                assert!(!out.in_bed_valid);
                assert_eq!(out.quality, "position_conflict");
            }
        }
    }

    #[test]
    fn malformed_position_expires_with_its_stream() {
        let mut p = Mr60bha2Processor::default();
        let mut bad = Vec::from(f32::NAN.to_le_bytes());
        bad.extend_from_slice(&0.7f32.to_le_bytes());
        for i in 0..=600 {
            let t = f64::from(i) / 10.0;
            if i % 5 == 0 {
                feed_frame(&mut p, &distance_frame(1, 70.0), t);
            }
            // This stream never speaks again, so no valid packet can clear the fault.
            if i == 200 {
                feed_frame(&mut p, &make_frame(FRAME_ALT_POSITION, &bad), t);
            }
            let phase = if i < 200 {
                0.6 * libm::sinf(TWO_PI * 0.7 * t as f32)
            } else {
                0.0
            };
            feed_frame(&mut p, &phase_frame(phase, 0.0, 0.0), t);
            if i % 20 != 0 {
                continue;
            }
            let out = p.evaluate(t);
            match i {
                180 => assert_eq!(out.status, VitalStatus::Periodic),
                // The breathing seen before the fault is no evidence afterwards.
                200.. => assert_eq!(out.status, VitalStatus::Unusable),
                _ => {}
            }
            if (200..=300).contains(&i) {
                assert!(!out.in_bed_valid);
                assert_eq!(out.quality, "invalid_frame");
            } else if i >= 440 {
                assert!(out.in_bed_valid && out.in_bed);
                assert_ne!(out.quality, "invalid_frame");
            }
        }
    }

    #[test]
    fn position_integrity_profile_and_raw_marker() {
        let mut p = Mr60bha2Processor::default();
        for (t, rate, status) in [
            (0.0, 34.0, VitalStatus::Periodic),
            (1.0, 1.0, VitalStatus::RawLow),
            (2.0, 0.0, VitalStatus::NoMotion),
        ] {
            feed_frame(&mut p, &distance_frame(1, 70.0), t);
            feed_frame(&mut p, &breath_frame(rate), t);
            let o = p.evaluate(t);
            assert_eq!(o.status, status);
            assert_eq!(o.breath_rate, rate);
        }
        for i in 3..=72 {
            let t = f64::from(i);
            feed_frame(&mut p, &make_frame(FRAME_TARGET_INFO, &[1, 0, 0, 0]), t);
            feed_frame(&mut p, &distance_frame(0, 0.0), t);
            assert!(!p.evaluate(t).in_bed_valid);
        }
        feed_frame(&mut p, &distance_frame(1, f32::NAN), 73.0);
        assert_eq!(p.evaluate(73.0).invalid_frames, 71);
        feed_frame(
            &mut p,
            &targets_frame(&[(0.70, 0.50, 0, 1)], FRAME_TARGET_INFO),
            74.0,
        );
        feed_frame(&mut p, &distance_frame(1, 70.0), 74.0);
        assert!(!p.evaluate(74.0).in_bed_valid);
        p.set_bed_zone(50.0, 45.0, 25.0, 120.0);
        assert_eq!(p.evaluate(75.0).quality, "invalid_config");
        p.set_bed_zone(-45.0, 45.0, 25.0, 120.0);
        assert!(!p.evaluate(76.0).in_bed_valid);
    }
}
