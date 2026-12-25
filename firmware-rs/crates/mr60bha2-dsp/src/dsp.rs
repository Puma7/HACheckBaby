//! Pure `no_std`, zero-allocation MR60BHA2 UART stream processor, 2D bed-zone
//! occupancy filter, and phase-domain breathing-movement hint DSP.
//!
//! NOT A MEDICAL DEVICE. Output is a breathing-movement hint only.

use crate::protocol::{
    calc_checksum, normalize_range_cm, range_cm, usable_phase, read_f32_le, read_i32_le, read_u16_be, read_u16_le,
    read_u32_le, wrap_pi, DSP_GRID_CAP, FRAME_ALT_POSITION, FRAME_BREATH_RATE, FRAME_DISTANCE,
    FRAME_FIRMWARE, FRAME_HEART_RATE, FRAME_HUMAN_EXIST, FRAME_PHASE, FRAME_SOF, FRAME_STATUS_CODE,
    FRAME_TARGET_INFO, MAX_FRAME_LEN, MAX_PAYLOAD_LEN, MAX_TARGETS, PHASE_RING_CAP, PHASE_TS_CAP,
    SPECTRUM_BIN_CAP, TWO_PI,
};

#[repr(u8)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Profile {
    /// Breathing 20 to 90/min (0.33 to 1.50 Hz), heart 90 to 200 bpm (1.50 to 3.33 Hz).
    Infant = 0,
    /// Breathing 9 to 36/min (0.15 to 0.60 Hz), heart 48 to 120 bpm (0.80 to 2.00 Hz).
    Adult = 1,
}

#[repr(u8)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VitalStatus {
    Unusable = 0,
    BedEmpty = 1,
    GrossMotion = 2,
    Periodic = 3,
    NoMotion = 4,
    RawLow = 5,
}

impl VitalStatus {
    #[inline]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Periodic => "periodic",
            Self::GrossMotion => "gross_motion",
            Self::NoMotion => "no_motion",
            Self::RawLow => "raw_low",
            Self::BedEmpty => "bed_empty",
            Self::Unusable => "unusable",
        }
    }
}

#[repr(C)]
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Config {
    pub profile: Profile,
    pub use_2d_zone: bool,
    /// 2D crib zone in crib-aligned coordinates (centimetres): x = left/right, y = forward.
    /// When `bed_yaw_deg == 0.0`, crib coordinates match sensor coordinates.
    /// When mounted in a crib corner and angled diagonally toward the mattress center, set
    /// `bed_yaw_deg` to the horizontal angle the sensor boresight is turned clockwise from crib +Y
    /// (e.g. +35 deg for a left-corner mount aimed right, -35 deg for a right-corner mount aimed left).
    pub bed_x_min_cm: f32,
    pub bed_x_max_cm: f32,
    pub bed_y_min_cm: f32,
    pub bed_y_max_cm: f32,
    pub bed_yaw_deg: f32,
    /// 1D distance fallback window (`0x0A16`) when `0x0A04` is absent or loses a still target <1.5 m.
    pub bed_distance_min_cm: f32,
    pub bed_distance_max_cm: f32,
    /// Asymmetric occupancy debounce: slow to declare empty so child alerts never pause wrongly.
    pub enter_delay_s: f32,
    pub leave_delay_s: f32,
    /// Spectral DSP parameters.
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

impl Config {
    pub fn valid(&self) -> bool {
        let c = self;
        c.bed_x_min_cm.is_finite()
            && c.bed_x_max_cm.is_finite()
            && c.bed_y_min_cm.is_finite()
            && c.bed_y_max_cm.is_finite()
            && c.bed_yaw_deg.is_finite()
            && c.bed_distance_min_cm.is_finite()
            && c.bed_distance_max_cm.is_finite()
            && c.enter_delay_s.is_finite()
            && c.leave_delay_s.is_finite()
            && c.phase_window_s.is_finite()
            && c.recent_quiet_s.is_finite()
            && c.gross_motion_rad_s.is_finite()
            && c.gross_motion_hold_s.is_finite()
            && c.uart_timeout_s.is_finite()
            && c.min_breath_amp_rad.is_finite()
            && c.min_breath_snr.is_finite()
            && c.min_heart_amp_rad.is_finite()
            && c.min_heart_snr.is_finite()
            && c.bed_x_min_cm < c.bed_x_max_cm
            && c.bed_y_min_cm < c.bed_y_max_cm
            && c.bed_distance_min_cm >= 0.0
            && c.bed_distance_min_cm < c.bed_distance_max_cm
            && libm::fabsf(c.bed_yaw_deg) <= 90.0
            && c.enter_delay_s >= 0.0
            && c.leave_delay_s >= 0.0
            && c.phase_window_s >= 5.0
            && c.recent_quiet_s > 0.0
            && c.recent_quiet_s <= c.phase_window_s
            && c.gross_motion_rad_s > 0.0
            && c.gross_motion_hold_s >= 0.0
            && c.uart_timeout_s > 0.0
            && c.min_breath_amp_rad > 0.0
            && c.min_breath_snr > 0.0
            && c.min_heart_amp_rad > 0.0
            && c.min_heart_snr > 0.0
            && c.gross_motion_doppler > 0i32
    }
}

impl Default for Config {
    fn default() -> Self {
        Self {
            profile: Profile::Infant,
            use_2d_zone: true,
            bed_x_min_cm: -45.0,
            bed_x_max_cm: 45.0,
            bed_y_min_cm: 25.0,
            bed_y_max_cm: 120.0,
            bed_yaw_deg: 0.0,
            bed_distance_min_cm: 25.0,
            // Radial: the far corners of the default zone are 128 cm away.
            bed_distance_max_cm: 130.0,
            enter_delay_s: 10.0,
            leave_delay_s: 60.0,
            phase_window_s: 12.0,
            recent_quiet_s: 4.0,
            gross_motion_rad_s: 18.0,
            gross_motion_hold_s: 4.0,
            uart_timeout_s: 10.0,
            min_breath_amp_rad: 0.08,
            min_breath_snr: 2.8,
            min_heart_amp_rad: 0.015,
            min_heart_snr: 2.4,
            gross_motion_doppler: 2,
        }
    }
}

#[derive(Debug, Clone, Copy)]
struct PhaseSample {
    t_s: f64,
    unwrapped_total: f32,
    breath_phase: f32,
    heart_phase: f32,
}

#[repr(C)]
#[derive(Debug, Clone, Copy)]
pub struct Output {
    pub source: &'static str,
    pub quality: &'static str,
    pub position_source: &'static str,
    pub invalid_frames: u32,
    pub status: VitalStatus,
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

impl Default for Output {
    fn default() -> Self {
        Self {
            source: "none",
            quality: "unavailable",
            position_source: "none",
            invalid_frames: 0,
            status: VitalStatus::Unusable,
            in_bed_valid: false,
            in_bed: false,
            motion: false,
            phase_dsp_active: false,
            breath_rate: f32::NAN,
            heart_rate: f32::NAN,
            distance_cm: f32::NAN,
            phase_amplitude: 0.0,
            phase_snr: 0.0,
            phase_rate_hz: 0.0,
            target_count: 0,
            targets_in_bed: 0,
            frames_ok: 0,
            phase_frames_ok: 0,
            checksum_errors: 0,
            status_code: 0,
            has_status_code: false,
            fw_major: 0,
            fw_sub: 0,
            fw_modified: 0,
            has_firmware: false,
        }
    }
}

/// Wrap-safe 64-bit monotonic clock helper for 32-bit `millis()` counters (~49.7-day wrap).
#[derive(Debug, Clone, Copy, Default)]
pub struct MonotonicMillis {
    initialized: bool,
    last_ms: u32,
    total_ms: u64,
}

impl MonotonicMillis {
    pub const fn new() -> Self {
        Self {
            initialized: false,
            last_ms: 0,
            total_ms: 0,
        }
    }

    pub fn update(&mut self, now_ms: u32) -> f64 {
        if !self.initialized {
            self.initialized = true;
            self.last_ms = now_ms;
            self.total_ms = u64::from(now_ms);
        } else {
            let delta = now_ms.wrapping_sub(self.last_ms);
            self.total_ms += u64::from(delta);
            self.last_ms = now_ms;
        }
        (self.total_ms as f64) * 0.001
    }

    pub const fn total_ms(&self) -> u64 {
        self.total_ms
    }
}

#[derive(Debug, Clone, Copy, Default)]
struct SpectrumPeak {
    freq_hz: f32,
    amp: f32,
    snr: f32,
    stable: bool,
    notch_hz: f32,
}

struct Position {
    valid: bool,
    occupied: bool,
    conflict: bool,
    ambiguous: bool,
    room: bool,
}

// Fit offset + a*cos(wt) + b*sin(wt) to the recent native samples only.
// Older, stronger cycles in the Hann window can otherwise sustain a stale rate.
#[derive(Default)]
struct RecentFit {
    x: f32,
    c: f32,
    s: f32,
    cc: f32,
    cs: f32,
    ss: f32,
    xc: f32,
    xs: f32,
}

impl RecentFit {
    fn add(&mut self, value: f32, cosine: f32, sine: f32) {
        self.x += value;
        self.c += cosine;
        self.s += sine;
        self.cc += cosine * cosine;
        self.cs += cosine * sine;
        self.ss += sine * sine;
        self.xc += value * cosine;
        self.xs += value * sine;
    }

    fn supports(&self, count: usize, min_amp: f32) -> bool {
        if count < 6 {
            return false;
        }
        // Center all columns before solving, including for partial cycles.
        let n = count as f32;
        let u = self.cc - self.c * self.c / n;
        let v = self.ss - self.s * self.s / n;
        let w = self.cs - self.c * self.s / n;
        let p = self.xc - self.x * self.c / n;
        let q = self.xs - self.x * self.s / n;
        let det = u * v - w * w;
        if !det.is_finite() || det <= 1e-4 * n * n {
            return false;
        }
        let a = (v * p - w * q) / det;
        let b = (u * q - w * p) / det;
        let power = a * a + b * b;
        power.is_finite() && power >= min_amp * min_amp
    }
}

pub struct Mr60bha2Processor {
    cfg: Config,
    applied: Config,
    invalid_frames: u32,
    invalid_position: u8,
    invalid_position_s: [f64; 3],
    consecutive_raw: bool,
    tracked_x_cm: f32,
    tracked_y_cm: f32,
    accepted_xy_cm: Option<(f32, f32)>,
    timing_fault: bool,

    // RX state
    rx_buf: [u8; MAX_FRAME_LEN],
    rx_len: usize,
    header_valid: bool,
    expected_payload_len: u16,
    frames_ok: u32,
    phase_frames_ok: u32,
    checksum_errors: u32,
    has_any_frame: bool,
    last_frame_s: f64,

    // Firmware version (0xFFFF) & status code (0x0A29)
    has_firmware: bool,
    fw_major: u8,
    fw_sub: u8,
    fw_modified: u8,
    has_status_code: bool,
    status_code: u16,

    // 2D targets (0x0A04)
    has_2d: bool,
    last_2d_s: f64,
    target_count: u32,
    targets_in_bed: u32,
    best_2d_distance_cm: f32,
    closest_any_2d_cm: f32,

    // 1D distance (0x0A16)
    has_distance: bool,
    last_distance_s: f64,
    last_range_flag: u32,
    last_distance_cm: f32,

    // Unfiltered alternate position fallback (0x0A17)
    has_alt_pos: bool,
    last_alt_pos_s: f64,
    alt_pos_valid_target: bool,
    alt_pos_in_bed: bool,
    alt_pos_dist_cm: f32,
    alt_pos_x_cm: f32,
    alt_pos_y_cm: f32,

    // Binary human presence (0x0F09)
    has_human_exist: bool,
    last_human_exist_s: f64,
    raw_human_exist: bool,

    // Debounced presence
    presence_valid: bool,
    presence_in_bed: bool,
    cand_valid: bool,
    cand_in_bed: bool,
    cand_since_s: f64,

    // Gross motion hold
    has_gross_motion: bool,
    last_gross_motion_s: f64,

    // Raw breath/heart fallback (0x0A14 / 0x0A15)
    has_raw_breath: bool,
    last_raw_breath_s: f64,
    raw_breath_rate: f32,
    saw_valid_raw_breath: bool,

    has_raw_heart: bool,
    last_raw_heart_s: f64,
    raw_heart_rate: f32,

    // Phase ring buffer (0x0A13) + independent arrival-rate window
    phase_ring: [PhaseSample; PHASE_RING_CAP],
    phase_head: usize,
    phase_count: usize,
    phase_ts_ring: [f64; PHASE_TS_CAP],
    phase_ts_head: usize,
    phase_ts_count: usize,
    has_phase: bool,
    last_phase_s: f64,
    unwrapped_phase: f32,
    prev_raw_phase: f32,
    saw_valid_phase_breath: bool,
    /// Last evaluation that found breathing or, after it, quiet.
    phase_evidence_s: f64,
}

impl Default for Mr60bha2Processor {
    fn default() -> Self {
        Self::new(Config::default())
    }
}

impl Mr60bha2Processor {
    pub fn new(cfg: Config) -> Self {
        // A constant array avoids a full ring-sized stack temporary during
        // initialization in the size-optimized RV32 build.
        const EMPTY_RING: [PhaseSample; PHASE_RING_CAP] = [PhaseSample {
            t_s: 0.0,
            unwrapped_total: 0.0,
            breath_phase: 0.0,
            heart_phase: 0.0,
        }; PHASE_RING_CAP];
        Self {
            cfg,
            applied: cfg,
            invalid_frames: 0,
            invalid_position: 0,
            invalid_position_s: [0.0; 3],
            consecutive_raw: false,
            tracked_x_cm: 0.0,
            tracked_y_cm: 0.0,
            accepted_xy_cm: None,
            timing_fault: false,
            rx_buf: [0u8; MAX_FRAME_LEN],
            rx_len: 0,
            header_valid: false,
            expected_payload_len: 0,
            frames_ok: 0,
            phase_frames_ok: 0,
            checksum_errors: 0,
            has_any_frame: false,
            last_frame_s: 0.0,
            has_firmware: false,
            fw_major: 0,
            fw_sub: 0,
            fw_modified: 0,
            has_status_code: false,
            status_code: 0,
            has_2d: false,
            last_2d_s: 0.0,
            target_count: 0,
            targets_in_bed: 0,
            best_2d_distance_cm: 0.0,
            closest_any_2d_cm: 0.0,
            has_distance: false,
            last_distance_s: 0.0,
            last_range_flag: 0,
            last_distance_cm: 0.0,
            has_alt_pos: false,
            last_alt_pos_s: 0.0,
            alt_pos_valid_target: false,
            alt_pos_in_bed: false,
            alt_pos_dist_cm: 0.0,
            alt_pos_x_cm: 0.0,
            alt_pos_y_cm: 0.0,
            has_human_exist: false,
            last_human_exist_s: 0.0,
            raw_human_exist: false,
            presence_valid: false,
            presence_in_bed: false,
            cand_valid: false,
            cand_in_bed: false,
            cand_since_s: 0.0,
            has_gross_motion: false,
            last_gross_motion_s: 0.0,
            has_raw_breath: false,
            last_raw_breath_s: 0.0,
            raw_breath_rate: 0.0,
            saw_valid_raw_breath: false,
            has_raw_heart: false,
            last_raw_heart_s: 0.0,
            raw_heart_rate: 0.0,
            phase_ring: EMPTY_RING,
            phase_head: 0,
            phase_count: 0,
            phase_ts_ring: [0.0; PHASE_TS_CAP],
            phase_ts_head: 0,
            phase_ts_count: 0,
            has_phase: false,
            last_phase_s: 0.0,
            unwrapped_phase: 0.0,
            prev_raw_phase: 0.0,
            saw_valid_phase_breath: false,
            phase_evidence_s: 0.0,
        }
    }

    pub fn config(&self) -> &Config {
        &self.cfg
    }

    pub fn config_mut(&mut self) -> &mut Config {
        &mut self.cfg
    }

    pub fn set_profile(&mut self, profile: Profile) {
        self.cfg.profile = profile;
    }

    pub fn set_bed_zone(&mut self, x_min_cm: f32, x_max_cm: f32, y_min_cm: f32, y_max_cm: f32) {
        self.cfg.bed_x_min_cm = x_min_cm;
        self.cfg.bed_x_max_cm = x_max_cm;
        self.cfg.bed_y_min_cm = y_min_cm;
        self.cfg.bed_y_max_cm = y_max_cm;
    }

    pub fn set_bed_yaw_deg(&mut self, yaw_deg: f32) {
        self.cfg.bed_yaw_deg = yaw_deg;
    }

    pub fn set_distance_window(&mut self, min_cm: f32, max_cm: f32) {
        self.cfg.bed_distance_min_cm = min_cm;
        self.cfg.bed_distance_max_cm = max_cm;
    }

    /// Feed one UART byte at monotonic timestamp `now_s` (seconds), invoking `on_frame`
    /// for EVERY complete checksum-valid frame parsed (including multiple frames recovered
    /// during resynchronization). Returns the number of frames parsed.
    pub fn feed_with<F: FnMut(u16)>(&mut self, byte: u8, now_s: f64, mut on_frame: F) -> usize {
        if !now_s.is_finite() {
            return 0;
        }
        if self.rx_len == 0 {
            if byte != FRAME_SOF {
                return 0;
            }
            self.rx_buf[0] = byte;
            self.rx_len = 1;
            self.header_valid = false;
            self.expected_payload_len = 0;
            return 0;
        }

        if self.rx_len >= MAX_FRAME_LEN {
            self.header_valid = false;
            self.expected_payload_len = 0;
            self.shift_to_next_sof(1);
            if self.rx_len == 0 {
                if byte != FRAME_SOF {
                    return 0;
                }
                self.rx_buf[0] = byte;
                self.rx_len = 1;
                return 0;
            }
        }
        self.rx_buf[self.rx_len] = byte;
        self.rx_len += 1;

        let mut parsed = 0usize;
        while self.rx_len >= 8 {
            if !self.header_valid {
                let payload_len = read_u16_be(&self.rx_buf[3..5]);
                if usize::from(payload_len) > MAX_PAYLOAD_LEN
                    || calc_checksum(&self.rx_buf[0..7]) != self.rx_buf[7]
                {
                    self.checksum_errors = self.checksum_errors.wrapping_add(1);
                    self.shift_to_next_sof(1);
                    continue;
                }
                self.expected_payload_len = payload_len;
                self.header_valid = true;
            }

            let payload_len = usize::from(self.expected_payload_len);
            let total_len = 8 + payload_len + 1;
            if self.rx_len < total_len {
                break;
            }

            let expected_ck = self.rx_buf[8 + payload_len];
            if calc_checksum(&self.rx_buf[8..8 + payload_len]) != expected_ck {
                self.checksum_errors = self.checksum_errors.wrapping_add(1);
                self.header_valid = false;
                self.expected_payload_len = 0;
                self.shift_to_next_sof(1);
                continue;
            }

            let frame_type = read_u16_be(&self.rx_buf[5..7]);
            let mut payload = [0u8; MAX_PAYLOAD_LEN];
            payload[..payload_len].copy_from_slice(&self.rx_buf[8..8 + payload_len]);
            self.header_valid = false;
            self.expected_payload_len = 0;
            if self.rx_len > total_len {
                let remaining = self.rx_len - total_len;
                self.rx_buf.copy_within(total_len..self.rx_len, 0);
                self.rx_len = remaining;
                self.shift_to_next_sof(0);
            } else {
                self.rx_len = 0;
            }
            self.process_frame(frame_type, &payload[..payload_len], now_s);
            on_frame(frame_type);
            parsed += 1;
        }
        parsed
    }

    /// Feed one UART byte at monotonic timestamp `now_s` (seconds).
    /// Returns `Some(frame_type)` of the last valid complete frame parsed during this byte.
    pub fn feed(&mut self, byte: u8, now_s: f64) -> Option<u16> {
        let mut last = None;
        self.feed_with(byte, now_s, |ft| last = Some(ft));
        last
    }

    /// Evaluate current vital status, presence, and rates at `now_s`.
    pub fn evaluate(&mut self, now_s: f64) -> Output {
        self.sync_config();
        let mut out = Output {
            invalid_frames: self.invalid_frames,
            frames_ok: self.frames_ok,
            phase_frames_ok: self.phase_frames_ok,
            checksum_errors: self.checksum_errors,
            status_code: self.status_code,
            has_status_code: self.has_status_code,
            fw_major: self.fw_major,
            fw_sub: self.fw_sub,
            fw_modified: self.fw_modified,
            has_firmware: self.has_firmware,
            ..Output::default()
        };

        if !self.cfg.valid() {
            out.quality = "invalid_config";
            return out;
        }
        let fault = self.position_fault(now_s);
        if fault {
            out.quality = "invalid_frame";
        }
        let timeout = f64::from(self.cfg.uart_timeout_s);
        if !now_s.is_finite()
            || !timeout.is_finite()
            || now_s < self.last_frame_s
            || !self.has_any_frame
            || (now_s - self.last_frame_s) > timeout
        {
            self.presence_valid = false;
            self.presence_in_bed = false;
            self.cand_valid = false;
            self.phase_ts_count = 0;
            self.phase_ts_head = 0;
            self.clear_breathing_evidence();
            out.status = VitalStatus::Unusable;
            out.in_bed_valid = false;
            out.in_bed = false;
            out.motion = false;
            return out;
        }

        out.phase_rate_hz = self.phase_rate_hz(now_s);

        let pos = self.position(now_s, &mut out);
        if pos.conflict || fault {
            self.update_presence(false, false, now_s);
            out.distance_cm = f32::NAN;
            out.quality = if fault {
                "invalid_frame"
            } else {
                "position_conflict"
            };
            return out;
        }
        if !pos.valid && pos.room {
            out.quality = "room_only";
        }
        self.update_presence(pos.valid, pos.occupied, now_s);
        out.in_bed_valid = self.presence_valid;
        out.in_bed = self.presence_in_bed;

        // Several people beside an empty bed do not make it less empty. With a target in it, it
        // may not be empty any more, also before enter_delay_s has passed.
        if pos.ambiguous && (pos.occupied || !self.presence_valid || self.presence_in_bed) {
            self.clear_breathing_evidence();
            out.quality = "ambiguous_target";
            return out;
        }
        if !self.presence_valid {
            out.status = VitalStatus::Unusable;
            return out;
        }

        if !self.presence_in_bed {
            if !(self.cand_valid && self.cand_in_bed) {
                self.clear_breathing_evidence();
            }
            out.quality = "bed_empty";
            out.status = VitalStatus::BedEmpty;
            out.motion = false;
            out.breath_rate = f32::NAN;
            out.heart_rate = f32::NAN;
            return out;
        }

        // Pending empty-bed transition: never infer NO_MOTION from an empty bed.
        if self.cand_valid && !self.cand_in_bed {
            out.status = VitalStatus::Unusable;
            out.motion = false;
            out.breath_rate = f32::NAN;
            out.heart_rate = f32::NAN;
            return out;
        }

        // Occupied bed: check gross motion first so movement never triggers false no_motion.
        if self.has_gross_motion
            && (now_s - self.last_gross_motion_s) <= f64::from(self.cfg.gross_motion_hold_s)
        {
            out.quality = "gross_motion";
            out.status = VitalStatus::GrossMotion;
            out.motion = true;
            out.breath_rate = f32::NAN;
            out.heart_rate = f32::NAN;
            return out;
        }

        // Prefer 0x0A13 phase-domain DSP when fresh phase frames are arriving.
        if self.has_phase && (now_s - self.last_phase_s) <= 3.0 {
            out.source = "phase";
            out.phase_dsp_active = true;
            self.has_raw_breath = false;
            self.has_raw_heart = false;
            self.saw_valid_raw_breath = false;
            if now_s - self.last_phase_s > 0.3 {
                out.quality = "timing";
                return out;
            }
            self.evaluate_phase_dsp(now_s, &mut out);
            return out;
        }

        // Fallback when firmware does not emit 0x0A13: use raw 0x0A14 / 0x0A15 safely.
        out.source = "raw";
        self.saw_valid_phase_breath = false;
        self.evaluate_raw_fallback(now_s, &mut out);
        out
    }

    // Both decoders use the same sensor frame. Bed yaw rotates both points
    // alike and does not change their separation. Agreement cannot prove
    // identity or validate the assumed ALT coordinate convention.
    fn separated(a: (f32, f32), b: (f32, f32)) -> bool {
        let dx = a.0 - b.0;
        let dy = a.1 - b.1;
        dx * dx + dy * dy > 12.0 * 12.0
    }

    fn position(&self, now_s: f64, out: &mut Output) -> Position {
        let timeout = f64::from(self.cfg.uart_timeout_s);
        let fresh_2d = self.has_2d && (now_s - self.last_2d_s) <= timeout;
        out.target_count = if fresh_2d { self.target_count } else { 0 };
        out.targets_in_bed = if fresh_2d { self.targets_in_bed } else { 0 };
        let fresh_dist = self.has_distance && (now_s - self.last_distance_s) <= timeout;
        let dist_valid_target =
            fresh_dist && self.last_range_flag != 0 && self.last_distance_cm.is_finite();
        let fresh_alt = self.has_alt_pos && (now_s - self.last_alt_pos_s) <= timeout;
        // The zone is a rectangle, the window a ring: a corner of the zone can
        // lie outside the ring. A range that matches a point inside the zone
        // confirms that point, so the zone decides and the window does not
        // contradict it.
        let confirms_zone = self.cfg.use_2d_zone
            && ((fresh_2d
                && self.targets_in_bed > 0
                && libm::fabsf(self.best_2d_distance_cm - self.last_distance_cm) <= 12.0)
                || (fresh_alt
                    && self.alt_pos_in_bed
                    && libm::fabsf(self.alt_pos_dist_cm - self.last_distance_cm) <= 12.0));
        let dist_in_bed = dist_valid_target
            && ((self.last_distance_cm >= self.cfg.bed_distance_min_cm
                && self.last_distance_cm <= self.cfg.bed_distance_max_cm)
                || confirms_zone);

        // Distance output (best available fresh estimate).
        if self.cfg.use_2d_zone && fresh_2d && self.targets_in_bed > 0 {
            out.distance_cm = self.best_2d_distance_cm;
        } else if dist_valid_target {
            out.distance_cm = self.last_distance_cm;
        } else if self.cfg.use_2d_zone && fresh_2d && self.target_count > 0 {
            out.distance_cm = self.closest_any_2d_cm;
        } else if fresh_alt && self.alt_pos_valid_target {
            out.distance_cm = self.alt_pos_dist_cm;
        } else if (self.cfg.use_2d_zone && fresh_2d) || fresh_dist || fresh_alt {
            out.distance_cm = 0.0;
        }

        // Global vital packets cannot be attributed to an individual track.
        let tracked = self.cfg.use_2d_zone && fresh_2d && self.target_count > 0;
        let room = self.has_human_exist && now_s - self.last_human_exist_s <= timeout;
        out.position_source = if tracked {
            "2d"
        } else if fresh_dist {
            "range"
        } else if fresh_alt {
            "alt"
        } else if self.cfg.use_2d_zone && fresh_2d {
            "2d"
        } else if room {
            "room"
        } else {
            "none"
        };
        let raw_valid = fresh_dist || fresh_alt || (self.cfg.use_2d_zone && fresh_2d);
        let raw_in_bed = if tracked {
            self.targets_in_bed > 0
        } else if fresh_dist {
            dist_in_bed
        } else {
            fresh_alt && self.alt_pos_in_bed
        };
        // Check each available pair. A matching radius can hide points on
        // opposite sides of the bed, or two ranges that disagree with each
        // other even though each lies within 12 cm of the tracked radius.
        let track_range_conflict = tracked
            && fresh_dist
            && (raw_in_bed != dist_in_bed
                || (raw_in_bed
                    && libm::fabsf(self.best_2d_distance_cm - self.last_distance_cm) > 12.0));
        let alt_range_conflict = fresh_alt
            && fresh_dist
            && (dist_in_bed != self.alt_pos_in_bed
                || (dist_in_bed
                    && libm::fabsf(self.last_distance_cm - self.alt_pos_dist_cm) > 12.0));
        let xy_disagree = tracked
            && self.target_count == 1
            && fresh_alt
            && raw_in_bed
            && self.alt_pos_in_bed
            && Self::separated(
                (self.tracked_x_cm, self.tracked_y_cm),
                (self.alt_pos_x_cm, self.alt_pos_y_cm),
            );
        let track_alt_conflict = tracked
            && fresh_alt
            && (raw_in_bed != self.alt_pos_in_bed
                || (raw_in_bed
                    && libm::fabsf(self.best_2d_distance_cm - self.alt_pos_dist_cm) > 12.0));
        Position {
            valid: raw_valid,
            occupied: raw_in_bed,
            conflict: track_range_conflict
                || alt_range_conflict
                || track_alt_conflict
                || xy_disagree,
            ambiguous: fresh_2d && self.target_count > 1,
            room,
        }
    }

    fn position_interrupted(&self, now_s: f64) -> bool {
        if !(self.has_2d || self.has_distance || self.has_alt_pos || self.invalid_position != 0) {
            return false;
        }
        let pos = self.position(now_s, &mut Output::default());
        !pos.valid || !pos.occupied || pos.conflict || pos.ambiguous || self.position_fault(now_s)
    }

    // A malformed packet makes its stream untrustworthy, but not for longer
    // than a valid packet of that stream would have counted.
    fn position_fault(&self, now_s: f64) -> bool {
        self.invalid_position_s
            .iter()
            .enumerate()
            .any(|(i, since)| {
                self.invalid_position & (1 << i) != 0
                    && now_s - since <= f64::from(self.cfg.uart_timeout_s)
            })
    }

    // During a brief loss of a still track, range-only occupancy can stay
    // valid. Keep the last accepted point across those frames. Neither range
    // nor an empty slot establishes a new identity for existing evidence.
    fn record_accepted_position(&mut self, kind: u16) {
        let point = match kind {
            FRAME_TARGET_INFO
                if self.cfg.use_2d_zone && self.target_count == 1 && self.targets_in_bed == 1 =>
            {
                (self.tracked_x_cm, self.tracked_y_cm)
            }
            FRAME_ALT_POSITION if self.alt_pos_valid_target && self.alt_pos_in_bed => {
                (self.alt_pos_x_cm, self.alt_pos_y_cm)
            }
            _ => return,
        };
        if self
            .accepted_xy_cm
            .is_some_and(|prev| Self::separated(prev, point))
        {
            self.clear_breathing_evidence();
        }
        self.accepted_xy_cm = Some(point);
    }

    fn invalidate_tracking(&mut self) {
        self.has_any_frame = false;
        self.has_2d = false;
        self.has_distance = false;
        self.has_alt_pos = false;
        self.has_human_exist = false;
        self.presence_valid = false;
        self.presence_in_bed = false;
        self.cand_valid = false;
        self.invalid_position = 0;
        self.has_gross_motion = false;
        self.phase_ts_count = 0;
        self.phase_ts_head = 0;
        self.clear_breathing_evidence();
    }

    fn sync_config(&mut self) {
        if self.applied != self.cfg {
            self.applied = self.cfg;
            self.invalidate_tracking();
        }
    }

    fn position_valid(kind: u16, data: &[u8]) -> bool {
        if kind == FRAME_DISTANCE {
            if data.len() == 1 {
                return data[0] == 0;
            }
            if !matches!(data.len(), 4 | 8) {
                return false;
            }
            let flag = read_u32_le(data);
            if flag == 0 {
                return true;
            }
            if data.len() == 8 && flag != 1 {
                return false;
            }
            let cm = normalize_range_cm(read_f32_le(&data[data.len() - 4..]));
            return (5.0..=1000.0).contains(&cm);
        }
        if kind == FRAME_ALT_POSITION {
            if data.len() != 8 {
                return false;
            }
            let x = read_f32_le(data);
            let y = read_f32_le(&data[4..]);
            return (x == 0.0 && y == 0.0)
                || (5.0..=650.0).contains(&range_cm(x * 100.0, y * 100.0));
        }
        if data.len() < 4 {
            return false;
        }
        let n = read_u32_le(data) as usize;
        if n > MAX_TARGETS || data.len() != 4 + 16 * n {
            return false;
        }
        data[4..].chunks_exact(16).all(|p| {
            let x = read_f32_le(p);
            let y = read_f32_le(&p[4..]);
            range_cm(x * 100.0, y * 100.0) <= 1000.0
                && (x != 0.0 || y != 0.0 || p[8..].iter().all(|&b| b == 0))
        })
    }

    fn shift_to_next_sof(&mut self, start_idx: usize) {
        let found = self.rx_buf[start_idx..self.rx_len]
            .iter()
            .position(|&b| b == FRAME_SOF)
            .map(|rel| start_idx + rel);
        let Some(pos) = found else {
            self.rx_len = 0;
            return;
        };
        if pos > 0 {
            let remaining = self.rx_len - pos;
            self.rx_buf.copy_within(pos..self.rx_len, 0);
            self.rx_len = remaining;
        }
    }

    fn record_distance_cm(&mut self, range_cm: f32, range_flag: u32, now_s: f64) {
        if range_cm.is_finite() && range_cm > 0.0 {
            if !(self.cfg.use_2d_zone
                && self.has_2d
                && self.target_count > 0
                && now_s - self.last_2d_s <= f64::from(self.cfg.uart_timeout_s))
                && self.has_distance
                && self.last_range_flag != 0
                && (now_s - self.last_distance_s) <= 2.0
                && libm::fabsf(range_cm - self.last_distance_cm) > 12.0
                && range_cm >= self.cfg.bed_distance_min_cm
                && range_cm <= self.cfg.bed_distance_max_cm
            {
                self.mark_gross_motion(now_s);
            }
            self.last_range_flag = range_flag;
            self.last_distance_cm = range_cm;
        } else {
            self.last_range_flag = 0;
            self.last_distance_cm = 0.0;
        }
    }

    fn in_2d_bed_zone(&self, x_cm: f32, y_cm: f32) -> bool {
        let (cx, cy) = if self.cfg.bed_yaw_deg != 0.0 {
            let rad = self.cfg.bed_yaw_deg * (core::f32::consts::PI / 180.0);
            let c = libm::cosf(rad);
            let s = libm::sinf(rad);
            (x_cm * c + y_cm * s, -x_cm * s + y_cm * c)
        } else {
            (x_cm, y_cm)
        };
        cx >= self.cfg.bed_x_min_cm
            && cx <= self.cfg.bed_x_max_cm
            && cy >= self.cfg.bed_y_min_cm
            && cy <= self.cfg.bed_y_max_cm
    }

    /// The configured bed: the rectangle, or the distance window while the rectangle is switched off.
    fn in_bed_zone(&self, x_cm: f32, y_cm: f32, dist_cm: f32) -> bool {
        if self.cfg.use_2d_zone {
            return self.in_2d_bed_zone(x_cm, y_cm);
        }
        dist_cm >= self.cfg.bed_distance_min_cm && dist_cm <= self.cfg.bed_distance_max_cm
    }

    fn phase_rate_hz(&self, now_s: f64) -> f32 {
        let cutoff = now_s - 5.0;
        let oldest = (self.phase_ts_head + PHASE_TS_CAP - self.phase_ts_count) % PHASE_TS_CAP;
        let mut first = 0.0f64;
        let mut last = 0.0f64;
        let mut cnt = 0usize;
        for i in 0..self.phase_ts_count {
            let ts = self.phase_ts_ring[(oldest + i) % PHASE_TS_CAP];
            if ts >= cutoff && ts <= now_s {
                if cnt == 0 {
                    first = ts;
                }
                last = ts;
                cnt += 1;
            }
        }
        let span = last - first;
        if cnt < 2 || span < 0.25 {
            return 0.0;
        }
        (((cnt - 1) as f64) / span) as f32
    }

    fn process_frame(&mut self, frame_type: u16, data: &[u8], now_s: f64) {
        self.sync_config();
        if self.has_any_frame
            && (now_s < self.last_frame_s
                || now_s - self.last_frame_s > f64::from(self.cfg.uart_timeout_s))
        {
            self.invalidate_tracking();
        }
        let position_frame = matches!(
            frame_type,
            FRAME_TARGET_INFO | FRAME_DISTANCE | FRAME_ALT_POSITION
        );
        if position_frame {
            // Check expiry before the replacement can hide a gap. Other
            // packet types can keep the UART alive through a position timeout.
            if self.position_interrupted(now_s) {
                self.clear_breathing_evidence();
            }
            // A valid packet from the same stream clears its fault, or its timeout.
            let stream = match frame_type {
                FRAME_TARGET_INFO => 0,
                FRAME_DISTANCE => 1,
                _ => 2,
            };
            let bit = 1u8 << stream;
            if !Self::position_valid(frame_type, data) {
                self.invalid_frames = self.invalid_frames.wrapping_add(1);
                self.invalid_position |= bit;
                self.invalid_position_s[stream] = now_s;
                self.update_presence(false, false, now_s);
                return;
            }
            self.invalid_position &= !bit;
        }
        self.has_any_frame = true;
        self.last_frame_s = now_s;
        self.frames_ok = self.frames_ok.wrapping_add(1);

        match frame_type {
            FRAME_PHASE => {
                if data.len() < 12 {
                    return;
                }
                let total = read_f32_le(&data[0..4]);
                let breath = read_f32_le(&data[4..8]);
                let heart = read_f32_le(&data[8..12]);
                if ![total, breath, heart].into_iter().all(usable_phase) {
                    return;
                }
                self.phase_frames_ok = self.phase_frames_ok.wrapping_add(1);
                self.phase_ts_ring[self.phase_ts_head] = now_s;
                self.phase_ts_head = (self.phase_ts_head + 1) % PHASE_TS_CAP;
                if self.phase_ts_count < PHASE_TS_CAP {
                    self.phase_ts_count += 1;
                }
                self.push_phase(total, breath, heart, now_s);
            }
            FRAME_BREATH_RATE => {
                if data.len() < 4 {
                    return;
                }
                let rate = read_f32_le(&data[0..4]);
                if !rate.is_finite() || rate < 0.0 {
                    return;
                }
                if !self.has_raw_breath || now_s - self.last_raw_breath_s > 15.0 {
                    self.saw_valid_raw_breath = false;
                }
                let band = match self.cfg.profile {
                    Profile::Infant => 20.0..=90.0,
                    Profile::Adult => 9.0..=36.0,
                };
                self.consecutive_raw = self.has_raw_breath
                    && now_s > self.last_raw_breath_s
                    && now_s - self.last_raw_breath_s <= 15.0
                    && self.last_raw_breath_s > self.last_phase_s + 3.0
                    && (!self.has_gross_motion
                        || self.last_raw_breath_s
                            > self.last_gross_motion_s + f64::from(self.cfg.gross_motion_hold_s))
                    && band.contains(&self.raw_breath_rate);
                self.raw_breath_rate = rate;
                self.has_raw_breath = true;
                self.last_raw_breath_s = now_s;
            }
            FRAME_HEART_RATE => {
                if data.len() < 4 {
                    return;
                }
                let rate = read_f32_le(&data[0..4]);
                if !rate.is_finite() || rate < 0.0 {
                    return;
                }
                self.raw_heart_rate = rate;
                self.has_raw_heart = true;
                self.last_raw_heart_s = now_s;
            }
            FRAME_DISTANCE => {
                if data.is_empty() {
                    return;
                }
                if data.len() >= 8 {
                    let range_flag = read_u32_le(&data[0..4]);
                    if range_flag != 0 {
                        let range_cm = normalize_range_cm(read_f32_le(&data[4..8]));
                        self.record_distance_cm(range_cm, range_flag, now_s);
                    } else {
                        self.last_range_flag = 0;
                        self.last_distance_cm = 0.0;
                    }
                } else if data.len() >= 4 {
                    let raw_u32 = read_u32_le(&data[0..4]);
                    if raw_u32 == 0 {
                        self.last_range_flag = 0;
                        self.last_distance_cm = 0.0;
                    } else {
                        let raw_f = read_f32_le(&data[0..4]);
                        if !raw_f.is_finite() || !(0.05..=1000.0).contains(&raw_f) {
                            return;
                        }
                        self.record_distance_cm(normalize_range_cm(raw_f), 1, now_s);
                    }
                } else if data[0] == 0 {
                    self.last_range_flag = 0;
                    self.last_distance_cm = 0.0;
                } else {
                    return;
                }
                self.has_distance = true;
                self.last_distance_s = now_s;
            }
            FRAME_ALT_POSITION => {
                if data.len() < 8 {
                    return;
                }
                let x_m = read_f32_le(&data[0..4]);
                let y_m = read_f32_le(&data[4..8]);
                if !x_m.is_finite() || !y_m.is_finite() {
                    return;
                }
                let prev_has_alt = self.has_alt_pos;
                let prev_valid = self.alt_pos_valid_target;
                let prev_in_bed = self.alt_pos_in_bed;
                let prev_s = self.last_alt_pos_s;
                let prev_x_cm = self.alt_pos_x_cm;
                let prev_y_cm = self.alt_pos_y_cm;
                self.has_alt_pos = true;
                self.last_alt_pos_s = now_s;
                if x_m == 0.0 && y_m == 0.0 {
                    self.alt_pos_valid_target = false;
                    self.alt_pos_in_bed = false;
                    self.alt_pos_dist_cm = 0.0;
                    self.alt_pos_x_cm = 0.0;
                    self.alt_pos_y_cm = 0.0;
                } else {
                    let x_cm = x_m * 100.0;
                    let y_cm = y_m * 100.0;
                    let dist_cm = range_cm(x_cm, y_cm);
                    self.alt_pos_valid_target =
                        dist_cm.is_finite() && (5.0..=650.0).contains(&dist_cm);
                    self.alt_pos_dist_cm = if self.alt_pos_valid_target {
                        dist_cm
                    } else {
                        0.0
                    };
                    self.alt_pos_in_bed = self.alt_pos_valid_target
                        && self.in_bed_zone(x_cm, y_cm, dist_cm);
                    if self.alt_pos_valid_target {
                        let dt = now_s - prev_s;
                        if !(self.has_distance
                            && now_s - self.last_distance_s <= f64::from(self.cfg.uart_timeout_s))
                            && !(self.cfg.use_2d_zone
                                && self.has_2d
                                && self.target_count > 0
                                && now_s - self.last_2d_s <= f64::from(self.cfg.uart_timeout_s))
                            && prev_has_alt
                            && prev_valid
                            && (0.0..=2.0).contains(&dt)
                            && (self.alt_pos_in_bed || prev_in_bed)
                        {
                            let dx = x_cm - prev_x_cm;
                            let dy = y_cm - prev_y_cm;
                            if libm::sqrtf(dx * dx + dy * dy) > 12.0 {
                                self.mark_gross_motion(now_s);
                            }
                        }
                        self.alt_pos_x_cm = x_cm;
                        self.alt_pos_y_cm = y_cm;
                    } else {
                        self.alt_pos_x_cm = 0.0;
                        self.alt_pos_y_cm = 0.0;
                    }
                }
            }
            FRAME_STATUS_CODE => {
                if data.len() < 2 {
                    return;
                }
                self.status_code = read_u16_le(&data[0..2]);
                self.has_status_code = true;
            }
            FRAME_TARGET_INFO => {
                // Tracked targets only (0x0A04). Do NOT merge 0x0A08 raw point-cloud frames.
                if data.len() < 4 {
                    return;
                }
                let n = read_u32_le(&data[0..4]) as usize;
                let max_possible = (data.len() - 4) / 16;
                let count = n.min(max_possible).min(MAX_TARGETS);
                let had_single = self.has_2d && self.target_count == 1 && self.targets_in_bed == 1;
                let mut active_targets = 0u32;
                self.targets_in_bed = 0;
                self.best_2d_distance_cm = 0.0;
                self.closest_any_2d_cm = 0.0;
                let mut have_any = false;
                let mut have_in_bed = false;
                for i in 0..count {
                    let base = 4 + i * 16;
                    let x_m = read_f32_le(&data[base..base + 4]);
                    let y_m = read_f32_le(&data[base + 4..base + 8]);
                    let dop = read_i32_le(&data[base + 8..base + 12]);
                    if !x_m.is_finite() || !y_m.is_finite() || (x_m == 0.0 && y_m == 0.0) {
                        continue;
                    }
                    let x_cm = x_m * 100.0;
                    let y_cm = y_m * 100.0;
                    let dist_cm = range_cm(x_cm, y_cm);
                    if !dist_cm.is_finite() || dist_cm > 1000.0 {
                        continue;
                    }
                    active_targets += 1;
                    if !have_any || dist_cm < self.closest_any_2d_cm {
                        self.closest_any_2d_cm = dist_cm;
                        have_any = true;
                    }
                    let inside = self.in_bed_zone(x_cm, y_cm, dist_cm);
                    if inside {
                        if had_single
                            && Self::separated((x_cm, y_cm), (self.tracked_x_cm, self.tracked_y_cm))
                        {
                            self.clear_breathing_evidence();
                        }
                        self.tracked_x_cm = x_cm;
                        self.tracked_y_cm = y_cm;
                        self.targets_in_bed += 1;
                        if !have_in_bed || dist_cm < self.best_2d_distance_cm {
                            self.best_2d_distance_cm = dist_cm;
                            have_in_bed = true;
                        }
                        if i64::from(dop).abs() >= i64::from(self.cfg.gross_motion_doppler) {
                            self.mark_gross_motion(now_s);
                        }
                    }
                }
                if active_targets > 1 || (self.has_2d && self.target_count > 1) {
                    self.clear_breathing_evidence();
                }
                self.target_count = active_targets;
                self.has_2d = true;
                self.last_2d_s = now_s;
            }
            FRAME_HUMAN_EXIST => {
                if data.is_empty() {
                    return;
                }
                self.raw_human_exist = if data.len() >= 2 {
                    read_u16_le(&data[0..2]) != 0
                } else {
                    data[0] != 0
                };
                self.has_human_exist = true;
                self.last_human_exist_s = now_s;
            }
            FRAME_FIRMWARE => {
                if data.len() < 4 {
                    return;
                }
                self.fw_major = data[1];
                self.fw_sub = data[2];
                self.fw_modified = data[3];
                self.has_firmware = true;
            }
            _ => {}
        }
        // A brief loss and reacquisition can both occur between evaluations.
        // Discard vitals collected during conflicts even if the conflicting
        // position will expire before the next scheduled evaluation.
        let vital_frame = matches!(
            frame_type,
            FRAME_PHASE | FRAME_BREATH_RATE | FRAME_HEART_RATE
        );
        if position_frame || vital_frame {
            if self.position_interrupted(now_s) {
                self.clear_breathing_evidence();
            } else if position_frame {
                self.record_accepted_position(frame_type);
            }
        }
    }

    fn mark_gross_motion(&mut self, now_s: f64) {
        self.has_gross_motion = true;
        self.last_gross_motion_s = now_s;
        self.saw_valid_raw_breath = false;
        self.saw_valid_phase_breath = false;
        self.has_raw_breath = false;
        self.has_raw_heart = false;
    }

    fn push_phase(&mut self, total: f32, breath: f32, heart: f32, now_s: f64) {
        // Preserve only a contiguous, independently timed sample window.
        if !self.has_phase || !(0.01..=0.15).contains(&(now_s - self.last_phase_s)) {
            self.timing_fault = self.has_phase;
            self.saw_valid_phase_breath = false;
            self.phase_count = 0;
            self.phase_head = 0;
            self.unwrapped_phase = total;
            self.prev_raw_phase = total;
        } else {
            let dt = now_s - self.last_phase_s;
            let raw_diff = total - self.prev_raw_phase;
            let delta = wrap_pi(raw_diff);
            self.unwrapped_phase += delta;
            self.prev_raw_phase = total;
            if (0.01..=1.0).contains(&dt) {
                let vel = libm::fabsf(delta) / (dt as f32);
                if vel >= self.cfg.gross_motion_rad_s {
                    self.mark_gross_motion(now_s);
                }
            }
        }

        self.has_raw_breath = false;
        self.has_raw_heart = false;
        self.saw_valid_raw_breath = false;
        self.phase_ring[self.phase_head] = PhaseSample {
            t_s: now_s,
            unwrapped_total: self.unwrapped_phase,
            breath_phase: breath,
            heart_phase: heart,
        };
        self.phase_head = (self.phase_head + 1) % PHASE_RING_CAP;
        if self.phase_count < PHASE_RING_CAP {
            self.phase_count += 1;
        }
        self.has_phase = true;
        self.last_phase_s = now_s;
    }

    fn clear_breathing_evidence(&mut self) {
        self.accepted_xy_cm = None;
        self.phase_count = 0;
        self.phase_head = 0;
        self.has_phase = false;
        self.saw_valid_raw_breath = false;
        self.saw_valid_phase_breath = false;
        self.has_raw_breath = false;
        self.has_raw_heart = false;
    }

    fn update_presence(&mut self, raw_valid: bool, raw_in_bed: bool, now_s: f64) {
        if !raw_valid {
            self.presence_valid = false;
            self.presence_in_bed = false;
            self.cand_valid = false;
            self.clear_breathing_evidence();
            return;
        }
        if !self.presence_valid {
            if raw_in_bed {
                self.presence_valid = true;
                self.presence_in_bed = true;
                self.cand_valid = false;
                return;
            }
            if !self.cand_valid || self.cand_in_bed {
                self.cand_valid = true;
                self.cand_in_bed = false;
                self.cand_since_s = now_s;
            }
            if (now_s - self.cand_since_s) >= f64::from(self.cfg.leave_delay_s) {
                self.presence_valid = true;
                self.presence_in_bed = false;
                self.cand_valid = false;
            }
            return;
        }

        if raw_in_bed == self.presence_in_bed {
            self.cand_valid = false;
            return;
        }

        if !raw_in_bed {
            self.clear_breathing_evidence();
        }

        if !self.cand_valid || self.cand_in_bed != raw_in_bed {
            self.cand_valid = true;
            self.cand_in_bed = raw_in_bed;
            self.cand_since_s = now_s;
        }

        let needed = if raw_in_bed {
            f64::from(self.cfg.enter_delay_s)
        } else {
            f64::from(self.cfg.leave_delay_s)
        };
        if (now_s - self.cand_since_s) >= needed {
            self.presence_in_bed = raw_in_bed;
            self.cand_valid = false;
            if !self.presence_in_bed {
                self.clear_breathing_evidence();
            }
        }
    }

    fn resample_uniform(t: &[f32], x: &[f32], out: &mut [f32]) {
        let n = t.len();
        let m = out.len();
        let t0 = t[0];
        let span = t[n - 1] - t0;
        let dt = span / ((m - 1) as f32);
        let mut idx = 0usize;
        for (k, slot) in out.iter_mut().enumerate() {
            let tk = t0 + dt * (k as f32);
            while idx + 2 < n && t[idx + 1] < tk {
                idx += 1;
            }
            let seg = t[idx + 1] - t[idx];
            if seg <= 1e-6 {
                *slot = x[idx];
            } else {
                let frac = ((tk - t[idx]) / seg).clamp(0.0, 1.0);
                *slot = x[idx] + frac * (x[idx + 1] - x[idx]);
            }
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn scan_uniform_goertzel(
        x: &[f32],
        fs: f32,
        f_min: f32,
        f_max: f32,
        f_step: f32,
        ref_min: f32,
        ref_max: f32,
    ) -> SpectrumPeak {
        let mut best = SpectrumPeak::default();
        let m = x.len();
        if m < 16 || fs <= 0.0 {
            return best;
        }

        let mean_k = 0.5 * ((m - 1) as f32);
        let mut mean_x = 0.0f32;
        for &v in x {
            mean_x += v;
        }
        mean_x /= m as f32;

        let mut s_kk = 0.0f32;
        let mut s_kx = 0.0f32;
        for (k, &v) in x.iter().enumerate() {
            let dk = (k as f32) - mean_k;
            s_kk += dk * dk;
            s_kx += dk * (v - mean_x);
        }
        let slope = if s_kk > 1e-6 { s_kx / s_kk } else { 0.0 };

        let mut xw = [0.0f32; DSP_GRID_CAP];
        let d_phi = TWO_PI / ((m - 1) as f32);
        let cd = libm::cosf(d_phi);
        let sd = libm::sinf(d_phi);
        let mut c = 1.0f32;
        let mut s = 0.0f32;
        let mut w_sum = 0.0f32;
        for (k, &v) in x.iter().enumerate() {
            let w = 0.5 * (1.0 - c);
            w_sum += w;
            let detrended = (v - mean_x) - slope * ((k as f32) - mean_k);
            xw[k] = w * detrended;
            let next_c = c * cd - s * sd;
            s = s * cd + c * sd;
            c = next_c;
        }
        if w_sum <= 1e-6 {
            return best;
        }
        let scale = 2.0 / w_sum;

        let scan_min = f_min.min(ref_min);
        let scan_max = f_max.max(ref_max).min(0.49 * fs);
        let mut freqs = [0.0f32; SPECTRUM_BIN_CAP];
        let mut amps = [0.0f32; SPECTRUM_BIN_CAP];
        let mut num_bins = 0usize;

        let mut f = scan_min;
        while f <= scan_max + 1e-5 && num_bins < SPECTRUM_BIN_CAP {
            let omega = TWO_PI * f / fs;
            let coeff = 2.0 * libm::cosf(omega);
            let mut s1 = 0.0f32;
            let mut s2 = 0.0f32;
            for &sample in &xw[..m] {
                let s0 = sample + coeff * s1 - s2;
                s2 = s1;
                s1 = s0;
            }
            let power = s1 * s1 + s2 * s2 - coeff * s1 * s2;
            let amp = scale * libm::sqrtf(if power > 0.0 { power } else { 0.0 });
            freqs[num_bins] = f;
            amps[num_bins] = amp;
            if f >= f_min - 1e-5 && f <= f_max + 1e-5 && amp > best.amp {
                best.amp = amp;
                best.freq_hz = f;
            }
            num_bins += 1;
            f += f_step;
        }

        let mut bg_power_sum = 0.0f32;
        let mut bg_bins = 0usize;
        for b in 0..num_bins {
            if freqs[b] < ref_min - 1e-5 || freqs[b] > ref_max + 1e-5 {
                continue;
            }
            if libm::fabsf(freqs[b] - best.freq_hz) < 0.12 {
                continue;
            }
            bg_power_sum += amps[b] * amps[b];
            bg_bins += 1;
        }
        let bg_mean = if bg_bins > 0 {
            bg_power_sum / (bg_bins as f32)
        } else {
            1e-6
        };
        let peak_power = best.amp * best.amp;
        best.snr = peak_power / bg_mean.max(1e-6);
        for j in 0..num_bins {
            if libm::fabsf(freqs[j] - best.freq_hz) < 0.18 && amps[j] > best.amp {
                return best;
            }
        }
        // Synthetic confidence checks: reject noise and transients even when
        // their largest bin exceeds the local background threshold.
        if best.freq_hz <= 0.0
            || best.freq_hz * (m - 1) as f32 / fs < 2.5
            || peak_power < Self::array_variance(x)
        {
            return best;
        }
        let lag = (fs / best.freq_hz + 0.5) as usize;
        if lag == 0 || lag >= m / 2 {
            return best;
        }
        for half in 0..2 {
            let (mut product, mut power) = (0.0, 0.0);
            for j in (half * m / 2 + lag)..((half + 1) * m / 2) {
                let a = x[j] - mean_x;
                let b = x[j - lag] - mean_x;
                product += a * b;
                power += a * a + b * b;
            }
            if !(power > 0.0 && 2.0 * product > 0.55 * power) {
                return best;
            }
        }
        // Interpolate for cancellation only, avoiding off-grid residuals.
        best.notch_hz = best.freq_hz;
        for j in 1..num_bins.saturating_sub(1) {
            if freqs[j] != best.freq_hz {
                continue;
            }
            let curve = 2.0 * amps[j] - amps[j - 1] - amps[j + 1];
            if curve > 1e-6 {
                best.notch_hz += 0.5 * f_step * (amps[j + 1] - amps[j - 1]) / curve;
            }
        }
        best.stable = true;
        best
    }

    fn notch_uniform(x: &mut [f32], fs: f32, f: f32) {
        let m = x.len();
        if m < 8 || fs <= 0.0 || f <= 0.0 || f >= 0.49 * fs {
            return;
        }
        let mut mean = 0.0f32;
        for &v in x.iter() {
            mean += v;
        }
        mean /= m as f32;

        let d_omega = TWO_PI * f / fs;
        let cd = libm::cosf(d_omega);
        let sd = libm::sinf(d_omega);
        let mut c = 1.0f32;
        let mut s = 0.0f32;
        let (mut cc, mut ss, mut xc, mut xs) = (0.0f32, 0.0f32, 0.0f32, 0.0f32);
        for &v in x.iter() {
            let val = v - mean;
            cc += c * c;
            ss += s * s;
            xc += val * c;
            xs += val * s;
            let next_c = c * cd - s * sd;
            s = s * cd + c * sd;
            c = next_c;
        }
        let a = if cc > 1e-6 { xc / cc } else { 0.0 };
        let b = if ss > 1e-6 { xs / ss } else { 0.0 };
        c = 1.0;
        s = 0.0;
        for slot in x.iter_mut() {
            *slot -= a * c + b * s;
            let next_c = c * cd - s * sd;
            s = s * cd + c * sd;
            c = next_c;
        }
    }

    fn array_variance(x: &[f32]) -> f32 {
        if x.len() < 2 {
            return 0.0;
        }
        let mut mean = 0.0f32;
        for &v in x {
            mean += v;
        }
        mean /= x.len() as f32;
        let mut var = 0.0f32;
        for &v in x {
            let d = v - mean;
            var += d * d;
        }
        var / (x.len() as f32)
    }

    // Test a grid winner at the original reception times. Resampling can fold
    // higher frequencies into our bands. This cannot detect aliasing upstream.
    fn supported_on_input(
        t: &[f32],
        x: &[f32],
        peak: &SpectrumPeak,
        recent_n: usize,
        min_recent_amp: f32,
    ) -> bool {
        let reference = x[x.len() - 1];
        let mean = x.iter().map(|&v| v - reference).sum::<f32>() / x.len() as f32;
        let mut recent = RecentFit::default();
        let omega = TWO_PI * peak.notch_hz;
        let (mut c, mut s) = (0.0, 0.0);
        for (i, (&ti, &xi)) in t.iter().zip(x).enumerate() {
            let d = (xi - reference) - mean;
            let angle = omega * ti;
            let cosine = libm::cosf(angle);
            let sine = libm::sinf(angle);
            c += d * cosine;
            s += d * sine;
            if i >= x.len() - recent_n {
                recent.add(xi - reference, cosine, sine);
            }
        }
        // Require 2 * |C| / n >= peak.amp / 2.
        let target = x.len() as f32 * peak.amp;
        let power = c * c + s * s;
        power.is_finite()
            && 16.0 * power >= target * target
            && (min_recent_amp == 0.0 || recent.supports(recent_n, min_recent_amp))
    }

    fn recent_rms(t: &[f32], x: &[f32], recent_start: f32) -> (f32, usize, bool) {
        let reference = x[x.len() - 1];
        let mut mean = 0.0f32;
        let mut cnt = 0usize;
        for (&ti, &xi) in t.iter().zip(x.iter()) {
            if ti >= recent_start {
                mean += xi - reference;
                cnt += 1;
            }
        }
        if cnt < 6 {
            return (0.0, cnt, false);
        }
        mean /= cnt as f32;
        let (mut var_sum, mut last, mut product, mut power) = (0.0, 0.0, 0.0, 0.0);
        for (i, &xi) in x[x.len() - cnt..].iter().enumerate() {
            let d = (xi - reference) - mean;
            var_sum += d * d;
            if i != 0 {
                product += d * last;
                power += d * d + last * last;
            }
            last = d;
        }
        // Positive short-lag structure vetoes silence, even at very low RMS.
        let coherent = power > cnt as f32 * 1e-10 && 2.0 * product > 0.20 * power;
        (libm::sqrtf(var_sum / cnt as f32), cnt, coherent)
    }

    // No regular breathing was found. Silence is a statement about the child
    // only after breathing was seen. While breathing fades out of the window,
    // the window is neither periodic nor quiet: that must not erase the
    // evidence at once, or a real stop is never reported. A state that stays
    // undecided does erase it.
    fn decide_quiet(&mut self, now_s: f64, quiet: bool, out: &mut Output) {
        if !self.saw_valid_phase_breath {
            return;
        }
        if !quiet {
            if now_s - self.phase_evidence_s > f64::from(self.cfg.phase_window_s) {
                self.saw_valid_phase_breath = false;
            }
            return;
        }
        self.phase_evidence_s = now_s;
        out.quality = "quiet";
        out.status = VitalStatus::NoMotion;
        out.breath_rate = 0.0;
        out.heart_rate = f32::NAN;
    }

    /// True if neither channel holds a component in the breathing band over its
    /// last cycles, whatever broadband noise or faster tone (e.g. a heartbeat)
    /// remains. A weak but regular breath stays undecided: it dominates the
    /// band however small it is.
    fn band_quiet(&self, t: &[f32], x: &[f32], b: &[f32], span: f32) -> bool {
        if !self.saw_valid_phase_breath {
            return false;
        }
        let m = t.len().min(DSP_GRID_CAP);
        let fs = ((m - 1) as f32) / span;
        let mut grid = [0.0f32; DSP_GRID_CAP];
        [x, b].into_iter().all(|channel| {
            Self::resample_uniform(t, channel, &mut grid[..m]);
            self.tail_quiet(&grid[..m], fs)
        })
    }

    fn tail_quiet(&self, grid: &[f32], fs: f32) -> bool {
        let (b_min, b_max, h_max) = match self.cfg.profile {
            Profile::Infant => (0.33f32, 1.50f32, 3.33f32),
            Profile::Adult => (0.15f32, 0.60f32, 2.00f32),
        };
        let f_max = h_max.min(0.45 * fs);
        // One and a half cycles of the slowest rate, so that it cannot pass for drift.
        let window = self.cfg.recent_quiet_s.max(1.5 / b_min);
        let m = grid.len();
        let count = (window * fs) as usize + 2;
        if count > m {
            return false;
        }

        let mut buffer = [0.0f32; DSP_GRID_CAP];
        let y = &mut buffer[..count];
        let nn = count as f32;
        let mut mean = 0.0f32;
        for (value, sample) in y.iter_mut().zip(&grid[m - count..]) {
            *value = sample - grid[m - 1];
            mean += *value;
        }
        mean /= nn;
        for value in y.iter_mut() {
            *value -= mean;
        }

        let half = 0.5 * ((count - 1) as f32);
        let step = 1.0 / (3.0 * window);
        let mut pass = 0;
        loop {
            let mut power = 0.0f32;
            for value in y.iter() {
                power += value * value;
            }
            if !power.is_finite() {
                return false;
            }
            if power <= nn * 1e-10 {
                return true;
            }
            // Least-squares energy of offset + sinusoid at each frequency: Goertzel, with
            // the sums over the uniform grid in closed form about its centre.
            let (mut in_energy, mut in_amp2, mut out_energy) = (0.0f32, 0.0f32, 0.0f32);
            let (mut out_w, mut out_a, mut out_b, mut out_offset) =
                (0.0f32, 0.0f32, 0.0f32, 0.0f32);
            let mut f = b_min;
            while f <= f_max + 1e-5 {
                let w = TWO_PI * f / fs;
                let (cw, sw) = (libm::cosf(w), libm::sinf(w));
                let coeff = 2.0 * cw;
                let (mut s1, mut s2) = (0.0f32, 0.0f32);
                for value in y.iter() {
                    let s0 = value + coeff * s1 - s2;
                    s2 = s1;
                    s1 = s0;
                }
                let (re, im) = (s1 - s2 * cw, s2 * sw);
                let (ch, sh) = (libm::cosf(w * half), libm::sinf(w * half));
                let (p, q) = (re * ch + im * sh, re * sh - im * ch);
                let edge = libm::sinf(0.5 * nn * w);
                let sum_c = edge / libm::sinf(0.5 * w);
                let wobble = edge * libm::cosf(0.5 * nn * w) / sw;
                let a = p / (0.5 * nn + wobble - sum_c * sum_c / nn);
                let b = q / (0.5 * nn - wobble);
                let energy = p * a + q * b;
                if f <= b_max + 1e-5 {
                    if energy > in_energy {
                        in_energy = energy;
                        in_amp2 = a * a + b * b;
                    }
                } else if energy > out_energy {
                    out_energy = energy;
                    out_w = w;
                    out_a = a;
                    out_b = b;
                    out_offset = a * sum_c / nn;
                }
                f += step;
            }
            // Remove a faster tone that leaks into the band before judging the band.
            if pass < 2 && out_energy > in_energy {
                for (k, value) in y.iter_mut().enumerate() {
                    let angle = out_w * (k as f32 - half);
                    *value -= out_a * libm::cosf(angle) + out_b * libm::sinf(angle) - out_offset;
                }
                pass += 1;
                continue;
            }
            let limit = 0.2 * self.cfg.min_breath_amp_rad;
            return in_amp2 < limit * limit && in_energy < 0.35 * power;
        }
    }

    fn evaluate_phase_dsp(&mut self, now_s: f64, out: &mut Output) {
        out.quality = if self.timing_fault {
            "timing"
        } else {
            "warmup"
        };
        let mut t_arr = [0.0f32; PHASE_RING_CAP];
        let mut x_arr = [0.0f32; PHASE_RING_CAP];
        let mut channel = [0.0f32; PHASE_RING_CAP];
        let mut n = 0usize;

        let oldest = (self.phase_head + PHASE_RING_CAP - self.phase_count) % PHASE_RING_CAP;
        let cutoff = now_s - f64::from(self.cfg.phase_window_s);
        let samples = (0..self.phase_count)
            .map(|i| &self.phase_ring[(oldest + i) % PHASE_RING_CAP])
            .filter(|s| {
                s.t_s >= cutoff
                    && (!self.has_gross_motion
                        || s.t_s
                            > self.last_gross_motion_s + f64::from(self.cfg.gross_motion_hold_s))
            });
        for s in samples.clone() {
            t_arr[n] = (s.t_s - cutoff) as f32;
            x_arr[n] = s.unwrapped_total;
            channel[n] = s.breath_phase;
            n += 1;
        }

        let span = if n >= 2 { t_arr[n - 1] - t_arr[0] } else { 0.0 };
        if n < 16 || span < 5.0 {
            out.status = VitalStatus::Unusable;
            return;
        }

        if ((n - 1) as f32) < 8.0 * span {
            out.quality = "timing";
            self.decide_quiet(now_s, false, out);
            return;
        }
        self.timing_fault = false;
        out.quality = "low_confidence";
        let t_slice = &t_arr[..n];
        let x_slice = &x_arr[..n];
        let b_slice = &channel[..n];

        let has_breath_channel = Self::array_variance(b_slice) > 1e-5;

        let recent_start = t_slice[n - 1] - self.cfg.recent_quiet_s;
        let (total_recent, recent_n, total_coherent) =
            Self::recent_rms(t_slice, x_slice, recent_start);
        if recent_n >= 6 {
            // A channel too weak to produce a rate can still disprove silence.
            let (breath_recent, _, breath_coherent) =
                Self::recent_rms(t_slice, b_slice, recent_start);
            let best_recent = total_recent.max(breath_recent);
            if best_recent < 0.45 * self.cfg.min_breath_amp_rad {
                out.phase_amplitude = best_recent;
                out.phase_snr = 0.0;
                let flat = !total_coherent && !breath_coherent && best_recent < 0.005;
                let quiet = flat || self.band_quiet(t_slice, x_slice, b_slice, span);
                self.decide_quiet(now_s, quiet, out);
                return;
            }
        }

        let m = n.min(DSP_GRID_CAP);
        let fs = ((m - 1) as f32) / span;
        let mut x_grid = [0.0f32; DSP_GRID_CAP];
        Self::resample_uniform(t_slice, x_slice, &mut x_grid[..m]);

        let (b_min, b_max, h_min, h_max) = match self.cfg.profile {
            Profile::Infant => (0.33f32, 1.50f32, 1.50f32, 3.33f32),
            Profile::Adult => (0.15f32, 0.60f32, 0.80f32, 2.00f32),
        };

        let mut b_peak =
            Self::scan_uniform_goertzel(&x_grid[..m], fs, b_min, b_max, 0.02, 0.10, 2.00);
        let mut b_input = x_slice;
        if has_breath_channel {
            let mut b_grid = [0.0f32; DSP_GRID_CAP];
            Self::resample_uniform(t_slice, b_slice, &mut b_grid[..m]);
            let bp_peak =
                Self::scan_uniform_goertzel(&b_grid[..m], fs, b_min, b_max, 0.02, 0.10, 2.00);
            let total_ok = b_peak.stable
                && b_peak.amp >= self.cfg.min_breath_amp_rad
                && b_peak.snr >= self.cfg.min_breath_snr;
            let bp_ok = bp_peak.stable
                && bp_peak.amp >= self.cfg.min_breath_amp_rad
                && bp_peak.snr >= self.cfg.min_breath_snr;
            if bp_ok && total_ok && libm::fabsf(bp_peak.freq_hz - b_peak.freq_hz) > 1.0 / span {
                self.decide_quiet(now_s, false, out);
                return;
            }
            if bp_ok && (!total_ok || bp_peak.snr > b_peak.snr) {
                b_peak = bp_peak;
                b_input = b_slice;
            }
        }
        out.phase_amplitude = b_peak.amp;
        out.phase_snr = b_peak.snr;

        if !b_peak.stable
            || b_peak.amp < self.cfg.min_breath_amp_rad
            || b_peak.snr < self.cfg.min_breath_snr
            || h_min - b_peak.freq_hz < 1.0 / span
        {
            let quiet = self.band_quiet(t_slice, x_slice, b_slice, span);
            self.decide_quiet(now_s, quiet, out);
            return;
        }

        if !Self::supported_on_input(
            t_slice,
            b_input,
            &b_peak,
            recent_n,
            self.cfg.min_breath_amp_rad,
        ) {
            let quiet = self.band_quiet(t_slice, x_slice, b_slice, span);
            self.decide_quiet(now_s, quiet, out);
            return;
        }

        // The breathing channel is no longer needed. Reuse its buffer with
        // exactly the same filtered ring indices, including across wraparound.
        let h_slice = &mut channel[..n];
        for (value, sample) in h_slice.iter_mut().zip(samples) {
            *value = sample.heart_phase;
        }
        let dedicated_heart = Self::array_variance(h_slice) > 1e-5;
        // A shared peak can originate entirely in the secondary channel,
        // including below that channel's reporting band.
        if dedicated_heart
            && Self::supported_on_input(
                t_slice,
                h_slice,
                &b_peak,
                recent_n,
                self.cfg.min_heart_amp_rad,
            )
        {
            self.saw_valid_phase_breath = false;
            return;
        }
        self.saw_valid_phase_breath = true;
        self.phase_evidence_s = now_s;
        out.quality = "periodic";
        out.status = VitalStatus::Periodic;
        out.breath_rate = b_peak.freq_hz * 60.0;

        let h_peak = if dedicated_heart {
            let mut h_grid = [0.0f32; DSP_GRID_CAP];
            Self::resample_uniform(t_slice, h_slice, &mut h_grid[..m]);
            Self::scan_uniform_goertzel(
                &h_grid[..m],
                fs,
                h_min,
                h_max,
                0.03,
                h_min - 0.18,
                h_max + 0.18,
            )
        } else {
            let mut residual = [0.0f32; DSP_GRID_CAP];
            residual[..m].copy_from_slice(&x_grid[..m]);
            Self::notch_uniform(&mut residual[..m], fs, b_peak.notch_hz);
            Self::notch_uniform(&mut residual[..m], fs, 2.0 * b_peak.notch_hz);
            Self::scan_uniform_goertzel(
                &residual[..m],
                fs,
                h_min,
                h_max,
                0.03,
                h_min - 0.18,
                h_max + 0.18,
            )
        };

        if !h_peak.stable
            || h_peak.freq_hz - b_peak.freq_hz < 1.0 / span
            || h_peak.amp < self.cfg.min_heart_amp_rad
            || h_peak.snr < self.cfg.min_heart_snr
        {
            return;
        }
        if !dedicated_heart {
            // A harmonic in the mixed signal cannot establish a second source.
            let multiple = libm::roundf(h_peak.notch_hz / b_peak.notch_hz);
            if multiple >= 2.0
                && libm::fabsf(h_peak.notch_hz - multiple * b_peak.notch_hz) <= 1.0 / span
            {
                return;
            }
        }
        let h_input = if dedicated_heart { h_slice } else { x_slice };
        let min_recent = if dedicated_heart { self.cfg.min_heart_amp_rad } else { 0.0 };
        if Self::supported_on_input(t_slice, h_input, &h_peak, recent_n, min_recent) {
            out.heart_rate = h_peak.freq_hz * 60.0;
        }
    }

    fn evaluate_raw_fallback(&mut self, now_s: f64, out: &mut Output) {
        let motion_clear_s = self.last_gross_motion_s + f64::from(self.cfg.gross_motion_hold_s);
        let post_motion_breath = !self.has_gross_motion || self.last_raw_breath_s > motion_clear_s;
        let (breaths, hearts) = match self.cfg.profile {
            Profile::Infant => (20.0..=90.0, 90.0..=200.0),
            Profile::Adult => (9.0..=36.0, 48.0..=120.0),
        };
        if self.has_phase
            && (!self.has_raw_breath || self.last_raw_breath_s <= self.last_phase_s + 3.0)
        {
            out.quality = "phase_lost";
            return;
        }
        if self.has_raw_breath && post_motion_breath && (now_s - self.last_raw_breath_s) <= 15.0 {
            if breaths.contains(&self.raw_breath_rate) {
                if self.has_phase && !self.saw_valid_raw_breath && !self.consecutive_raw {
                    out.quality = "warmup";
                    return;
                }
                out.quality = "periodic";
                self.saw_valid_raw_breath = true;
                out.status = VitalStatus::Periodic;
                out.breath_rate = self.raw_breath_rate;
                let post_motion_heart =
                    !self.has_gross_motion || self.last_raw_heart_s > motion_clear_s;
                if self.has_raw_heart
                    && post_motion_heart
                    && (now_s - self.last_raw_heart_s) <= 15.0
                    && (!self.has_phase || self.last_raw_heart_s > self.last_phase_s + 3.0)
                    && hearts.contains(&self.raw_heart_rate)
                {
                    out.heart_rate = self.raw_heart_rate;
                }
                return;
            }
            if self.raw_breath_rate < 5.0 && self.saw_valid_raw_breath {
                if self.raw_breath_rate == 0.0 {
                    out.status = VitalStatus::NoMotion;
                    out.quality = "quiet";
                } else {
                    out.status = VitalStatus::RawLow;
                    out.quality = "raw_low";
                }
                out.breath_rate = self.raw_breath_rate;
                return;
            }
            self.saw_valid_raw_breath = false;
            out.quality = "out_of_profile";
        }
        out.status = VitalStatus::Unusable;
    }
}
