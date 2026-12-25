//! Pure `no_std` TinyFrame protocol constants, byte helpers, and frame encoder
//! for the Seeed Studio MR60BHA2 60 GHz mmWave radar.
//!
//! Frame layout (Seeed TinyFrame):
//! `[SOF:1=0x01] [ID:2 BE] [LEN:2 BE] [TYPE:2 BE] [HEAD_CKSUM:1] [DATA:LEN] [DATA_CKSUM:1]`
//!
//! Checksum: bitwise invert of XOR over all covered bytes (`~XOR`).
//! Multi-byte header fields are big-endian; data payload fields are little-endian.

pub const FRAME_SOF: u8 = 0x01;
pub const FRAME_TARGET_INFO: u16 = 0x0A04;
pub const FRAME_POINT_CLOUD: u16 = 0x0A08;
pub const FRAME_PHASE: u16 = 0x0A13;
pub const FRAME_BREATH_RATE: u16 = 0x0A14;
pub const FRAME_HEART_RATE: u16 = 0x0A15;
pub const FRAME_DISTANCE: u16 = 0x0A16;
pub const FRAME_ALT_POSITION: u16 = 0x0A17;
pub const FRAME_STATUS_CODE: u16 = 0x0A29;
pub const FRAME_HUMAN_EXIST: u16 = 0x0F09;
pub const FRAME_FIRMWARE: u16 = 0xFFFF;

pub const MAX_PAYLOAD_LEN: usize = 256;
pub const MAX_FRAME_LEN: usize = 8 + MAX_PAYLOAD_LEN + 1;
pub const MAX_TARGETS: usize = 6;
pub const PHASE_RING_CAP: usize = 256;
pub const PHASE_TS_CAP: usize = 32;
pub const DSP_GRID_CAP: usize = 128;
pub const SPECTRUM_BIN_CAP: usize = 128;
/// Beyond this an `f32` cannot resolve breathing any more, and differences could overflow.
pub const MAX_PHASE_RAD: f32 = 1e6;

pub const TWO_PI: f32 = core::f32::consts::TAU;

/// Bitwise-inverted XOR checksum used for both header and payload sections.
#[inline]
pub fn calc_checksum(data: &[u8]) -> u8 {
    let mut acc = 0u8;
    for &b in data {
        acc ^= b;
    }
    !acc
}

#[inline]
pub fn read_u16_be(p: &[u8]) -> u16 {
    u16::from_be_bytes([p[0], p[1]])
}

#[inline]
pub fn read_u16_le(p: &[u8]) -> u16 {
    u16::from_le_bytes([p[0], p[1]])
}

#[inline]
pub fn read_u32_le(p: &[u8]) -> u32 {
    u32::from_le_bytes([p[0], p[1], p[2], p[3]])
}

#[inline]
pub fn read_i32_le(p: &[u8]) -> i32 {
    i32::from_le_bytes([p[0], p[1], p[2], p[3]])
}

#[inline]
pub fn read_f32_le(p: &[u8]) -> f32 {
    f32::from_le_bytes([p[0], p[1], p[2], p[3]])
}

/// Wrap a phase difference into `[-pi, pi]` in O(1) time.
#[inline]
pub fn wrap_pi(d: f32) -> f32 {
    libm::remainderf(d, TWO_PI)
}

/// Whether a phase is finite and small enough to resolve breathing.
#[inline]
pub fn usable_phase(rad: f32) -> bool {
    libm::fabsf(rad) <= MAX_PHASE_RAD
}

/// Distance of a point from the sensor.
#[inline]
pub fn range_cm(x_cm: f32, y_cm: f32) -> f32 {
    libm::sqrtf(x_cm * x_cm + y_cm * y_cm)
}

/// Normalize `0x0A16` distance readings: some MR60BHA2 firmwares report metres (`< 10.0`)
/// while others report centimetres (`>= 10.0`).
#[inline]
pub fn normalize_range_cm(value: f32) -> f32 {
    if value.is_finite() && value > 0.0 && value < 10.0 {
        value * 100.0
    } else {
        value
    }
}

/// Encode a TinyFrame into `out`, returning the encoded byte length or `None` if it does not fit.
pub fn encode_frame(frame_id: u16, frame_type: u16, payload: &[u8], out: &mut [u8]) -> Option<usize> {
    if payload.len() > MAX_PAYLOAD_LEN {
        return None;
    }
    let total = 8 + payload.len() + 1;
    if out.len() < total {
        return None;
    }
    out[0] = FRAME_SOF;
    out[1..3].copy_from_slice(&frame_id.to_be_bytes());
    out[3..5].copy_from_slice(&(payload.len() as u16).to_be_bytes());
    out[5..7].copy_from_slice(&frame_type.to_be_bytes());
    out[7] = calc_checksum(&out[0..7]);
    out[8..8 + payload.len()].copy_from_slice(payload);
    out[8 + payload.len()] = calc_checksum(payload);
    Some(total)
}
