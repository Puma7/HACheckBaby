//! Optional C ABI (`--features ffi`) allowing C/C++ firmware (e.g. ESP-IDF or
//! future Rust-enabled ESPHome builds) to drive [`Mr60bha2Processor`] directly
//! without any dynamic allocation.
//!
//! Callers allocate storage of size `checkbaby_mr60bha2_processor_size()` and
//! alignment `checkbaby_mr60bha2_processor_align()`, initialize it via
//! `checkbaby_mr60bha2_init()`, then call `feed`, `set_config`, and `evaluate`.
//!
//! All enum/boolean inputs cross the FFI boundary as raw `u8` values and are
//! validated before constructing Rust types, avoiding invalid-value UB from C.

#![allow(unsafe_code)]

use crate::{Config, Mr60bha2Processor, Output, Profile};

/// C-ABI configuration struct matching `CheckBabyMr60bha2Config` in `checkbaby_mr60bha2_ffi.h`.
///
/// Uses raw `u8` for `profile` and `use_2d_zone` so untrusted bytes from C cannot trigger
/// invalid enum/bool UB before validation.
#[repr(C)]
#[derive(Debug, Clone, Copy)]
pub struct FfiConfig {
    pub profile: u8,
    pub use_2d_zone: u8,
    pub bed_x_min_cm: f32,
    pub bed_x_max_cm: f32,
    pub bed_y_min_cm: f32,
    pub bed_y_max_cm: f32,
    pub bed_yaw_deg: f32,
    pub bed_distance_min_cm: f32,
    pub bed_distance_max_cm: f32,
    pub enter_delay_s: f32,
    pub leave_delay_s: f32,
    pub phase_window_s: f32,
    pub recent_quiet_s: f32,
    pub gross_motion_rad_s: f32,
    pub gross_motion_hold_s: f32,
    pub uart_timeout_s: f32,
    pub min_breath_amp_rad: f32,
    pub min_breath_snr: f32,
    pub min_heart_amp_rad: f32,
    pub min_heart_snr: f32,
    pub gross_motion_doppler: i32,
}

/// C-ABI output struct matching `CheckBabyMr60bha2Output` in `checkbaby_mr60bha2_ffi.h`.
#[repr(C)]
#[derive(Debug, Clone, Copy)]
pub struct FfiOutput {
    pub status: u8,
    pub in_bed_valid: bool,
    pub in_bed: bool,
    pub motion: bool,
    pub phase_dsp_active: bool,
    pub breath_rate: f32,
    pub heart_rate: f32,
    pub distance_cm: f32,
    pub phase_amplitude: f32,
    pub phase_snr: f32,
    pub phase_rate_hz: f32,
    pub target_count: u32,
    pub targets_in_bed: u32,
    pub frames_ok: u32,
    pub phase_frames_ok: u32,
    pub checksum_errors: u32,
    pub status_code: u16,
    pub has_status_code: bool,
    pub fw_major: u8,
    pub fw_sub: u8,
    pub fw_modified: u8,
    pub has_firmware: bool,
}

impl From<Config> for FfiConfig {
    fn from(c: Config) -> Self {
        Self {
            profile: c.profile as u8,
            use_2d_zone: u8::from(c.use_2d_zone),
            bed_x_min_cm: c.bed_x_min_cm,
            bed_x_max_cm: c.bed_x_max_cm,
            bed_y_min_cm: c.bed_y_min_cm,
            bed_y_max_cm: c.bed_y_max_cm,
            bed_yaw_deg: c.bed_yaw_deg,
            bed_distance_min_cm: c.bed_distance_min_cm,
            bed_distance_max_cm: c.bed_distance_max_cm,
            enter_delay_s: c.enter_delay_s,
            leave_delay_s: c.leave_delay_s,
            phase_window_s: c.phase_window_s,
            recent_quiet_s: c.recent_quiet_s,
            gross_motion_rad_s: c.gross_motion_rad_s,
            gross_motion_hold_s: c.gross_motion_hold_s,
            uart_timeout_s: c.uart_timeout_s,
            min_breath_amp_rad: c.min_breath_amp_rad,
            min_breath_snr: c.min_breath_snr,
            min_heart_amp_rad: c.min_heart_amp_rad,
            min_heart_snr: c.min_heart_snr,
            gross_motion_doppler: c.gross_motion_doppler,
        }
    }
}

impl TryFrom<FfiConfig> for Config {
    type Error = ();

    fn try_from(c: FfiConfig) -> Result<Self, Self::Error> {
        let profile = match c.profile {
            0 => Profile::Infant,
            1 => Profile::Adult,
            _ => return Err(()),
        };
        let floats = [
            c.bed_x_min_cm,
            c.bed_x_max_cm,
            c.bed_y_min_cm,
            c.bed_y_max_cm,
            c.bed_yaw_deg,
            c.bed_distance_min_cm,
            c.bed_distance_max_cm,
            c.enter_delay_s,
            c.leave_delay_s,
            c.phase_window_s,
            c.recent_quiet_s,
            c.gross_motion_rad_s,
            c.gross_motion_hold_s,
            c.uart_timeout_s,
            c.min_breath_amp_rad,
            c.min_breath_snr,
            c.min_heart_amp_rad,
            c.min_heart_snr,
        ];
        if floats.iter().any(|v| !v.is_finite()) {
            return Err(());
        }
        if c.bed_x_min_cm > c.bed_x_max_cm
            || c.bed_y_min_cm > c.bed_y_max_cm
            || !(-90.0..=90.0).contains(&c.bed_yaw_deg)
            || c.bed_distance_min_cm > c.bed_distance_max_cm
            || c.enter_delay_s < 0.0
            || c.leave_delay_s < 0.0
            || c.phase_window_s <= 0.0
            || c.recent_quiet_s < 0.0
            || c.gross_motion_rad_s <= 0.0
            || c.gross_motion_hold_s < 0.0
            || c.uart_timeout_s <= 0.0
            || c.min_breath_amp_rad < 0.0
            || c.min_breath_snr < 0.0
            || c.min_heart_amp_rad < 0.0
            || c.min_heart_snr < 0.0
            || c.gross_motion_doppler <= 0
        {
            return Err(());
        }
        Ok(Self {
            profile,
            use_2d_zone: c.use_2d_zone != 0,
            bed_x_min_cm: c.bed_x_min_cm,
            bed_x_max_cm: c.bed_x_max_cm,
            bed_y_min_cm: c.bed_y_min_cm,
            bed_y_max_cm: c.bed_y_max_cm,
            bed_yaw_deg: c.bed_yaw_deg,
            bed_distance_min_cm: c.bed_distance_min_cm,
            bed_distance_max_cm: c.bed_distance_max_cm,
            enter_delay_s: c.enter_delay_s,
            leave_delay_s: c.leave_delay_s,
            phase_window_s: c.phase_window_s,
            recent_quiet_s: c.recent_quiet_s,
            gross_motion_rad_s: c.gross_motion_rad_s,
            gross_motion_hold_s: c.gross_motion_hold_s,
            uart_timeout_s: c.uart_timeout_s,
            min_breath_amp_rad: c.min_breath_amp_rad,
            min_breath_snr: c.min_breath_snr,
            min_heart_amp_rad: c.min_heart_amp_rad,
            min_heart_snr: c.min_heart_snr,
            gross_motion_doppler: c.gross_motion_doppler,
        })
    }
}

impl From<Output> for FfiOutput {
    fn from(o: Output) -> Self {
        Self {
            status: o.status as u8,
            in_bed_valid: o.in_bed_valid,
            in_bed: o.in_bed,
            motion: o.motion,
            phase_dsp_active: o.phase_dsp_active,
            breath_rate: o.breath_rate,
            heart_rate: o.heart_rate,
            distance_cm: o.distance_cm,
            phase_amplitude: o.phase_amplitude,
            phase_snr: o.phase_snr,
            phase_rate_hz: o.phase_rate_hz,
            target_count: o.target_count,
            targets_in_bed: o.targets_in_bed,
            frames_ok: o.frames_ok,
            phase_frames_ok: o.phase_frames_ok,
            checksum_errors: o.checksum_errors,
            status_code: o.status_code,
            has_status_code: o.has_status_code,
            fw_major: o.fw_major,
            fw_sub: o.fw_sub,
            fw_modified: o.fw_modified,
            has_firmware: o.has_firmware,
        }
    }
}

/// Size in bytes required to hold an in-place [`Mr60bha2Processor`].
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_processor_size() -> usize {
    core::mem::size_of::<Mr60bha2Processor>()
}

/// Alignment in bytes required for an in-place [`Mr60bha2Processor`].
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_processor_align() -> usize {
    core::mem::align_of::<Mr60bha2Processor>()
}

/// ABI size of [`FfiConfig`] for cross-language layout checks.
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_config_size() -> usize {
    core::mem::size_of::<FfiConfig>()
}

/// ABI size of [`FfiOutput`] for cross-language layout checks.
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_output_size() -> usize {
    core::mem::size_of::<FfiOutput>()
}

/// Return a default [`FfiConfig`] struct by value.
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_default_config() -> FfiConfig {
    FfiConfig::from(Config::default())
}

/// Initialize a caller-owned [`Mr60bha2Processor`] buffer in place.
///
/// Returns `false` if `slot` is null or misaligned, or if `cfg` is misaligned or invalid.
///
/// # Safety
/// `slot` must point to writable memory of at least `checkbaby_mr60bha2_processor_size()`
/// bytes aligned to `checkbaby_mr60bha2_processor_align()`. If `cfg` is non-null, it must
/// point to readable memory of size `sizeof(CheckBabyMr60bha2Config)`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn checkbaby_mr60bha2_init(
    slot: *mut Mr60bha2Processor,
    cfg: *const FfiConfig,
) -> bool {
    if slot.is_null() || !slot.is_aligned() {
        return false;
    }
    let config = if cfg.is_null() {
        Config::default()
    } else {
        if !cfg.is_aligned() {
            return false;
        }
        // SAFETY: Caller guarantees `cfg` points to readable `FfiConfig` storage, and all
        // integer/float bit patterns are valid for `FfiConfig`.
        let raw = unsafe { *cfg };
        let Ok(validated) = Config::try_from(raw) else {
            return false;
        };
        validated
    };
    // SAFETY: Caller guarantees `slot` is valid, properly aligned writable storage.
    unsafe {
        slot.write(Mr60bha2Processor::new(config));
    }
    true
}

/// Update the configuration of an initialized processor at runtime (e.g. profile or crib zone).
///
/// # Safety
/// `proc` must point to an initialized [`Mr60bha2Processor`] and `cfg` to readable `FfiConfig`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn checkbaby_mr60bha2_set_config(
    proc: *mut Mr60bha2Processor,
    cfg: *const FfiConfig,
) -> bool {
    if proc.is_null() || !proc.is_aligned() || cfg.is_null() || !cfg.is_aligned() {
        return false;
    }
    // SAFETY: Caller guarantees `cfg` points to readable `FfiConfig` storage.
    let Ok(validated) = Config::try_from(unsafe { *cfg }) else {
        return false;
    };
    // SAFETY: Caller guarantees `proc` is initialized, aligned, and exclusively borrowed.
    let p = unsafe { &mut *proc };
    *p.config_mut() = validated;
    true
}

/// Feed a single UART byte into an initialized processor. Returns `true` when at least one
/// complete checksum-valid frame was parsed.
///
/// # Safety
/// `proc` must point to an initialized [`Mr60bha2Processor`] created by `checkbaby_mr60bha2_init`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn checkbaby_mr60bha2_feed(
    proc: *mut Mr60bha2Processor,
    byte: u8,
    now_s: f64,
) -> bool {
    if proc.is_null() || !proc.is_aligned() || !now_s.is_finite() {
        return false;
    }
    // SAFETY: Caller guarantees `proc` is valid, aligned, and exclusively borrowed during the call.
    let p = unsafe { &mut *proc };
    p.feed(byte, now_s).is_some()
}

/// Evaluate current vital status and rates into `out`.
///
/// # Safety
/// `proc` must point to an initialized [`Mr60bha2Processor`], and `out` must point to writable
/// `FfiOutput` storage.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn checkbaby_mr60bha2_evaluate(
    proc: *mut Mr60bha2Processor,
    now_s: f64,
    out: *mut FfiOutput,
) -> bool {
    if proc.is_null() || !proc.is_aligned() || out.is_null() || !out.is_aligned() || !now_s.is_finite() {
        return false;
    }
    // SAFETY: Caller guarantees both pointers are valid, aligned, and writable/exclusively borrowed.
    let p = unsafe { &mut *proc };
    let evaluated = FfiOutput::from(p.evaluate(now_s));
    unsafe {
        out.write(evaluated);
    }
    true
}
