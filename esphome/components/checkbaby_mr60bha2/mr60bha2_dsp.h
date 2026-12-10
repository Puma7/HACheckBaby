// Pure C++17 UART protocol parser, 2D bed-zone filter, and phase-domain
// breathing/heart-rate DSP for the Seeed Studio MR60BHA2 60 GHz mmWave radar.
//
// Zero ESPHome/Arduino dependencies so this header can be compiled and verified
// directly on a host with g++ (see esphome/tests/test_mr60bha2_dsp.cpp).
//
// Optimized for single-core ESP32-C6 (RV32IMAC, software floating point):
// resamples the phase window onto a <=128-point uniform grid and runs a
// single-pass Goertzel spectrum scan (~160 trig calls instead of >130,000).
//
// NOT A MEDICAL DEVICE. Output is a breathing-movement hint only.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace checkbaby_mr60bha2_dsp {

constexpr uint8_t FRAME_SOF = 0x01;
constexpr uint16_t FRAME_TARGET_INFO = 0x0A04;
constexpr uint16_t FRAME_POINT_CLOUD = 0x0A08;
constexpr uint16_t FRAME_PHASE = 0x0A13;
constexpr uint16_t FRAME_BREATH_RATE = 0x0A14;
constexpr uint16_t FRAME_HEART_RATE = 0x0A15;
constexpr uint16_t FRAME_DISTANCE = 0x0A16;
constexpr uint16_t FRAME_ALT_POSITION = 0x0A17;
constexpr uint16_t FRAME_STATUS_CODE = 0x0A29;
constexpr uint16_t FRAME_HUMAN_EXIST = 0x0F09;
constexpr uint16_t FRAME_FIRMWARE = 0xFFFF;

constexpr size_t MAX_PAYLOAD_LEN = 256;
constexpr size_t MAX_FRAME_LEN = 8 + MAX_PAYLOAD_LEN + 1;
constexpr size_t MAX_TARGETS = 6;
constexpr size_t PHASE_RING_CAP = 256;
constexpr size_t PHASE_TS_CAP = 32;
constexpr size_t DSP_GRID_CAP = 128;
constexpr size_t SPECTRUM_BIN_CAP = 128;
constexpr float kPi = 3.14159265358979323846f;
constexpr float kTwoPi = 6.28318530717958647692f;

enum class Profile : uint8_t {
  INFANT = 0,  // Breathing 20-90/min (0.33-1.50 Hz), Heart 90-200 bpm (1.50-3.33 Hz)
  ADULT = 1,   // Breathing 9-36/min  (0.15-0.60 Hz), Heart 48-120 bpm (0.80-2.00 Hz)
};

enum class VitalStatus : uint8_t {
  UNUSABLE = 0,
  BED_EMPTY = 1,
  GROSS_MOTION = 2,
  PERIODIC = 3,
  NO_MOTION = 4,
};

inline const char *vital_status_str(VitalStatus s) {
  switch (s) {
    case VitalStatus::PERIODIC:
      return "periodic";
    case VitalStatus::GROSS_MOTION:
      return "gross_motion";
    case VitalStatus::NO_MOTION:
      return "no_motion";
    case VitalStatus::BED_EMPTY:
      return "bed_empty";
    case VitalStatus::UNUSABLE:
    default:
      return "unusable";
  }
}

struct Config {
  Profile profile = Profile::INFANT;
  bool use_2d_zone = true;
  // 2D crib zone in crib-aligned coordinates (centimetres): x = left/right, y = forward.
  // When bed_yaw_deg == 0, crib coordinates match sensor coordinates.
  // When mounted in a crib corner and angled diagonally toward the mattress center, set
  // bed_yaw_deg to the horizontal angle the sensor boresight is turned clockwise from crib +Y
  // (e.g. +35 deg for a left-corner mount aimed right, -35 deg for a right-corner mount aimed left).
  float bed_x_min_cm = -45.0f;
  float bed_x_max_cm = 45.0f;
  float bed_y_min_cm = 25.0f;
  float bed_y_max_cm = 120.0f;
  float bed_yaw_deg = 0.0f;
  // 1D distance fallback window (0x0A16) when 0x0A04 is absent or loses a still target <1.5 m.
  float bed_distance_min_cm = 25.0f;
  float bed_distance_max_cm = 120.0f;
  // Asymmetric occupancy debounce: slow to declare empty so child alerts never pause wrongly.
  float enter_delay_s = 10.0f;
  float leave_delay_s = 60.0f;
  // Spectral DSP parameters.
  float phase_window_s = 12.0f;
  float recent_quiet_s = 4.0f;
  float gross_motion_rad_s = 18.0f;
  float gross_motion_hold_s = 4.0f;
  float uart_timeout_s = 10.0f;
  float min_breath_amp_rad = 0.08f;
  float min_breath_snr = 2.8f;
  float min_heart_amp_rad = 0.015f;
  float min_heart_snr = 2.4f;
  int32_t gross_motion_doppler = 2;
};

struct PhaseSample {
  double t_s = 0.0;
  float unwrapped_total = 0.0f;
  float breath_phase = 0.0f;
  float heart_phase = 0.0f;
};

struct Output {
  VitalStatus status = VitalStatus::UNUSABLE;
  bool in_bed_valid = false;
  bool in_bed = false;
  bool motion = false;
  bool phase_dsp_active = false;
  float breath_rate = NAN;
  float heart_rate = NAN;
  float distance_cm = NAN;
  float phase_amplitude = 0.0f;
  float phase_snr = 0.0f;
  float phase_rate_hz = 0.0f;
  uint32_t target_count = 0;
  uint32_t targets_in_bed = 0;
  uint32_t frames_ok = 0;
  uint32_t phase_frames_ok = 0;
  uint32_t checksum_errors = 0;
  uint16_t status_code = 0;
  bool has_status_code = false;
  uint8_t fw_major = 0;
  uint8_t fw_sub = 0;
  uint8_t fw_modified = 0;
  bool has_firmware = false;
};

/// Wrap-safe 64-bit monotonic clock helper for 32-bit `millis()` counters (~49.7 day wrap).
class MonotonicMillis {
 public:
  double update(uint32_t now_ms) {
    if (!initialized_) {
      initialized_ = true;
      last_ms_ = now_ms;
      total_ms_ = now_ms;
    } else {
      const uint32_t delta = now_ms - last_ms_;
      total_ms_ += static_cast<uint64_t>(delta);
      last_ms_ = now_ms;
    }
    return static_cast<double>(total_ms_) * 0.001;
  }

  uint64_t total_ms() const { return total_ms_; }

 private:
  bool initialized_ = false;
  uint32_t last_ms_ = 0;
  uint64_t total_ms_ = 0;
};

inline uint8_t calc_checksum(const uint8_t *data, size_t len) {
  uint8_t acc = 0;
  for (size_t i = 0; i < len; ++i) {
    acc ^= data[i];
  }
  return static_cast<uint8_t>(~acc);
}

inline uint16_t read_u16_be(const uint8_t *p) {
  return static_cast<uint16_t>((static_cast<uint16_t>(p[0]) << 8) | p[1]);
}

inline uint16_t read_u16_le(const uint8_t *p) {
  return static_cast<uint16_t>(static_cast<uint16_t>(p[0]) | (static_cast<uint16_t>(p[1]) << 8));
}

inline uint32_t read_u32_le(const uint8_t *p) {
  return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) |
         (static_cast<uint32_t>(p[2]) << 16) | (static_cast<uint32_t>(p[3]) << 24);
}

inline int32_t read_i32_le(const uint8_t *p) {
  uint32_t u = read_u32_le(p);
  int32_t s = 0;
  std::memcpy(&s, &u, sizeof(s));
  return s;
}

inline float read_f32_le(const uint8_t *p) {
  uint32_t u = read_u32_le(p);
  float f = 0.0f;
  std::memcpy(&f, &u, sizeof(f));
  return f;
}

inline float wrap_pi(float d) {
  return std::remainder(d, kTwoPi);
}

/// Normalize 0x0A16 distance readings: some MR60BHA2 firmwares report metres (< 10.0)
/// while others report centimetres (>= 10.0).
inline float normalize_range_cm(float value) {
  if (std::isfinite(value) && value > 0.0f && value < 10.0f) {
    return value * 100.0f;
  }
  return value;
}

class Mr60bha2Processor {
 public:
  explicit Mr60bha2Processor(const Config &cfg = Config{}) : cfg_(cfg) {}

  Config &config() { return cfg_; }
  const Config &config() const { return cfg_; }

  void set_profile(Profile profile) { cfg_.profile = profile; }

  void set_bed_zone(float x_min_cm, float x_max_cm, float y_min_cm, float y_max_cm) {
    cfg_.bed_x_min_cm = x_min_cm;
    cfg_.bed_x_max_cm = x_max_cm;
    cfg_.bed_y_min_cm = y_min_cm;
    cfg_.bed_y_max_cm = y_max_cm;
  }

  void set_bed_yaw_deg(float yaw_deg) { cfg_.bed_yaw_deg = yaw_deg; }

  void set_distance_window(float min_cm, float max_cm) {
    cfg_.bed_distance_min_cm = min_cm;
    cfg_.bed_distance_max_cm = max_cm;
  }

  /// Feed one UART byte at monotonic timestamp `now_s` (seconds).
  /// Returns true whenever at least one valid complete frame was parsed.
  bool feed(uint8_t byte, double now_s) {
    if (!std::isfinite(now_s)) {
      return false;
    }
    if (rx_len_ == 0) {
      if (byte != FRAME_SOF) {
        return false;
      }
      rx_buf_[0] = byte;
      rx_len_ = 1;
      header_valid_ = false;
      expected_payload_len_ = 0;
      return false;
    }

    if (rx_len_ >= MAX_FRAME_LEN) {
      header_valid_ = false;
      expected_payload_len_ = 0;
      shift_to_next_sof_(1);
      if (rx_len_ == 0) {
        if (byte != FRAME_SOF) {
          return false;
        }
        rx_buf_[0] = byte;
        rx_len_ = 1;
        return false;
      }
    }
    rx_buf_[rx_len_++] = byte;

    bool parsed_any = false;
    while (rx_len_ >= 8) {
      if (!header_valid_) {
        const uint16_t payload_len = read_u16_be(&rx_buf_[3]);
        if (payload_len > MAX_PAYLOAD_LEN || calc_checksum(rx_buf_, 7) != rx_buf_[7]) {
          ++checksum_errors_;
          shift_to_next_sof_(1);
          continue;
        }
        expected_payload_len_ = payload_len;
        header_valid_ = true;
      }

      const size_t total_len = 8 + static_cast<size_t>(expected_payload_len_) + 1;
      if (rx_len_ < total_len) {
        break;
      }

      const uint8_t expected_ck = rx_buf_[8 + expected_payload_len_];
      if (calc_checksum(&rx_buf_[8], expected_payload_len_) != expected_ck) {
        ++checksum_errors_;
        header_valid_ = false;
        expected_payload_len_ = 0;
        shift_to_next_sof_(1);
        continue;
      }

      const uint16_t frame_type = read_u16_be(&rx_buf_[5]);
      const size_t payload_len = expected_payload_len_;
      process_frame_(frame_type, &rx_buf_[8], payload_len, now_s);
      parsed_any = true;
      header_valid_ = false;
      expected_payload_len_ = 0;
      if (rx_len_ > total_len) {
        const size_t remaining = rx_len_ - total_len;
        std::memmove(rx_buf_, &rx_buf_[total_len], remaining);
        rx_len_ = remaining;
        shift_to_next_sof_(0);
      } else {
        rx_len_ = 0;
        break;
      }
    }
    return parsed_any;
  }

  /// Evaluate current vital status, presence, and rates at `now_s`.
  Output evaluate(double now_s) {
    Output out{};
    out.frames_ok = frames_ok_;
    out.phase_frames_ok = phase_frames_ok_;
    out.checksum_errors = checksum_errors_;
    out.status_code = status_code_;
    out.has_status_code = has_status_code_;
    out.fw_major = fw_major_;
    out.fw_sub = fw_sub_;
    out.fw_modified = fw_modified_;
    out.has_firmware = has_firmware_;

    if (!std::isfinite(now_s) || !has_any_frame_ || !((now_s - last_frame_s_) <= cfg_.uart_timeout_s)) {
      presence_valid_ = false;
      presence_in_bed_ = false;
      cand_valid_ = false;
      phase_ts_count_ = 0;
      phase_ts_head_ = 0;
      clear_breathing_evidence_();
      out.status = VitalStatus::UNUSABLE;
      out.in_bed_valid = false;
      out.in_bed = false;
      out.motion = false;
      return out;
    }

    out.phase_rate_hz = phase_rate_hz_(now_s);

    const bool fresh_2d = has_2d_ && (now_s - last_2d_s_) <= cfg_.uart_timeout_s;
    out.target_count = fresh_2d ? target_count_ : 0;
    out.targets_in_bed = fresh_2d ? targets_in_bed_ : 0;
    const bool fresh_dist = has_distance_ && (now_s - last_distance_s_) <= cfg_.uart_timeout_s;
    const bool dist_valid_target = fresh_dist && last_range_flag_ != 0 && std::isfinite(last_distance_cm_);
    const bool dist_in_bed = dist_valid_target && last_distance_cm_ >= cfg_.bed_distance_min_cm &&
                             last_distance_cm_ <= cfg_.bed_distance_max_cm;
    const bool fresh_alt = has_alt_pos_ && (now_s - last_alt_pos_s_) <= cfg_.uart_timeout_s;

    // Distance output (best available fresh estimate).
    if (fresh_2d && targets_in_bed_ > 0) {
      out.distance_cm = best_2d_distance_cm_;
    } else if (dist_valid_target) {
      out.distance_cm = last_distance_cm_;
    } else if (fresh_2d && target_count_ > 0) {
      out.distance_cm = closest_any_2d_cm_;
    } else if (fresh_alt && alt_pos_valid_target_) {
      out.distance_cm = alt_pos_dist_cm_;
    } else if (fresh_2d || fresh_dist || fresh_alt) {
      out.distance_cm = 0.0f;
    }

    // Determine raw bed presence:
    // - When 0x0A04 reports >=1 tracked target, the 2D crib zone decides (rejects parents beside crib).
    // - When 0x0A04 reports 0 targets, check 0x0A16 distance window too (or 0x0A17 if 0x0A16 is absent):
    //   Seeed documents reduced human-tracking sensitivity inside <1.5 m vital mode, so a still sleeping
    //   child may drop out of 0x0A04 while 0x0A16/0x0A17 still reports a valid in-crib target.
    // - Fall back to 0x0A16 alone, then 0x0A17, then 0x0F09 if higher-fidelity frames are absent.
    bool raw_valid = false;
    bool raw_in_bed = false;
    if (cfg_.use_2d_zone && fresh_2d) {
      raw_valid = true;
      if (target_count_ > 0) {
        raw_in_bed = (targets_in_bed_ > 0);
      } else {
        raw_in_bed = dist_in_bed || (!fresh_dist && fresh_alt && alt_pos_in_bed_);
      }
    } else if (fresh_dist) {
      raw_valid = true;
      raw_in_bed = dist_in_bed;
    } else if (fresh_alt) {
      raw_valid = true;
      raw_in_bed = alt_pos_in_bed_;
    } else if (has_human_exist_ && (now_s - last_human_exist_s_) <= cfg_.uart_timeout_s) {
      raw_valid = true;
      raw_in_bed = raw_human_exist_;
    }

    update_presence_(raw_valid, raw_in_bed, now_s);
    out.in_bed_valid = presence_valid_;
    out.in_bed = presence_in_bed_;

    if (!presence_valid_) {
      out.status = VitalStatus::UNUSABLE;
      return out;
    }

    if (!presence_in_bed_) {
      if (!(cand_valid_ && cand_in_bed_)) {
        clear_breathing_evidence_();
      }
      out.status = VitalStatus::BED_EMPTY;
      out.motion = false;
      out.breath_rate = NAN;
      out.heart_rate = NAN;
      return out;
    }

    // Pending empty-bed transition: radar already sees no target in the crib while
    // leave_delay_s is debouncing. Never infer NO_MOTION from an empty bed.
    if (cand_valid_ && !cand_in_bed_) {
      out.status = VitalStatus::UNUSABLE;
      out.motion = false;
      out.breath_rate = NAN;
      out.heart_rate = NAN;
      return out;
    }

    // Occupied bed: check gross motion first so movement never triggers false no_motion.
    if (has_gross_motion_ && (now_s - last_gross_motion_s_) <= cfg_.gross_motion_hold_s) {
      out.status = VitalStatus::GROSS_MOTION;
      out.motion = true;
      out.breath_rate = NAN;
      out.heart_rate = NAN;
      return out;
    }

    // Prefer 0x0A13 phase-domain DSP when fresh phase frames are arriving.
    if (has_phase_ && (now_s - last_phase_s_) <= 3.0) {
      out.phase_dsp_active = true;
      evaluate_phase_dsp_(now_s, out);
      return out;
    }

    // Fallback when firmware does not emit 0x0A13: use raw 0x0A14 / 0x0A15 safely.
    evaluate_raw_fallback_(now_s, out);
    return out;
  }

 private:
  void shift_to_next_sof_(size_t start_idx) {
    for (size_t i = start_idx; i < rx_len_; ++i) {
      if (rx_buf_[i] == FRAME_SOF) {
        if (i > 0) {
          const size_t remaining = rx_len_ - i;
          std::memmove(rx_buf_, &rx_buf_[i], remaining);
          rx_len_ = remaining;
        }
        return;
      }
    }
    rx_len_ = 0;
  }

  void record_distance_cm_(float range_cm, uint32_t range_flag, double now_s) {
    if (std::isfinite(range_cm) && range_cm > 0.0f) {
      if (has_distance_ && last_range_flag_ != 0 && (now_s - last_distance_s_) <= 2.0 &&
          std::fabs(range_cm - last_distance_cm_) > 12.0f && range_cm >= cfg_.bed_distance_min_cm &&
          range_cm <= cfg_.bed_distance_max_cm) {
        mark_gross_motion_(now_s);
      }
      last_range_flag_ = range_flag;
      last_distance_cm_ = range_cm;
    } else {
      last_range_flag_ = 0;
      last_distance_cm_ = 0.0f;
    }
  }

  /// Transform sensor-frame (x_cm, y_cm) into crib-aligned coordinates via `bed_yaw_deg`
  /// and test whether the point falls inside the configured 2D crib rectangle.
  bool in_2d_bed_zone_(float x_cm, float y_cm) const {
    float cx = x_cm;
    float cy = y_cm;
    if (cfg_.bed_yaw_deg != 0.0f) {
      const float rad = cfg_.bed_yaw_deg * (kPi / 180.0f);
      const float c = std::cos(rad);
      const float s = std::sin(rad);
      cx = x_cm * c + y_cm * s;
      cy = -x_cm * s + y_cm * c;
    }
    return cx >= cfg_.bed_x_min_cm && cx <= cfg_.bed_x_max_cm &&
           cy >= cfg_.bed_y_min_cm && cy <= cfg_.bed_y_max_cm;
  }

  float phase_rate_hz_(double now_s) const {
    const double cutoff = now_s - 5.0;
    const size_t oldest = (phase_ts_head_ + PHASE_TS_CAP - phase_ts_count_) % PHASE_TS_CAP;
    double first = 0.0;
    double last = 0.0;
    size_t cnt = 0;
    for (size_t i = 0; i < phase_ts_count_; ++i) {
      const double ts = phase_ts_ring_[(oldest + i) % PHASE_TS_CAP];
      if (ts >= cutoff && ts <= now_s) {
        if (cnt == 0) {
          first = ts;
        }
        last = ts;
        ++cnt;
      }
    }
    const double span = last - first;
    if (cnt < 2 || span < 0.25) {
      return 0.0f;
    }
    return static_cast<float>(static_cast<double>(cnt - 1) / span);
  }

  void process_frame_(uint16_t frame_type, const uint8_t *data, size_t len, double now_s) {
    has_any_frame_ = true;
    last_frame_s_ = now_s;
    ++frames_ok_;

    switch (frame_type) {
      case FRAME_PHASE: {
        if (len < 12) return;
        const float total = read_f32_le(data);
        const float breath = read_f32_le(data + 4);
        const float heart = read_f32_le(data + 8);
        if (!std::isfinite(total) || !std::isfinite(breath) || !std::isfinite(heart)) return;
        ++phase_frames_ok_;
        phase_ts_ring_[phase_ts_head_] = now_s;
        phase_ts_head_ = (phase_ts_head_ + 1) % PHASE_TS_CAP;
        if (phase_ts_count_ < PHASE_TS_CAP) {
          ++phase_ts_count_;
        }
        push_phase_(total, breath, heart, now_s);
        break;
      }
      case FRAME_BREATH_RATE: {
        if (len < 4) return;
        const float rate = read_f32_le(data);
        if (!std::isfinite(rate) || rate < 0.0f) return;
        raw_breath_rate_ = rate;
        has_raw_breath_ = true;
        last_raw_breath_s_ = now_s;
        break;
      }
      case FRAME_HEART_RATE: {
        if (len < 4) return;
        const float rate = read_f32_le(data);
        if (!std::isfinite(rate) || rate < 0.0f) return;
        raw_heart_rate_ = rate;
        has_raw_heart_ = true;
        last_raw_heart_s_ = now_s;
        break;
      }
      case FRAME_DISTANCE: {
        if (len < 1) return;
        if (len >= 8) {
          const uint32_t range_flag = read_u32_le(data);
          if (range_flag != 0) {
            record_distance_cm_(normalize_range_cm(read_f32_le(data + 4)), range_flag, now_s);
          } else {
            last_range_flag_ = 0;
            last_distance_cm_ = 0.0f;
          }
        } else if (len >= 4) {
          const uint32_t raw_u32 = read_u32_le(data);
          if (raw_u32 == 0) {
            last_range_flag_ = 0;
            last_distance_cm_ = 0.0f;
          } else {
            // Some v1.6.4 frames send a bare 4-byte float distance (metres or cm).
            // Guard against small integer flags (e.g. raw_u32 == 1 -> subnormal float).
            const float raw_f = read_f32_le(data);
            if (!std::isfinite(raw_f) || raw_f < 0.05f || raw_f > 1000.0f) {
              return;
            }
            record_distance_cm_(normalize_range_cm(raw_f), 1U, now_s);
          }
        } else if (data[0] == 0) {
          last_range_flag_ = 0;
          last_distance_cm_ = 0.0f;
        } else {
          return;
        }
        has_distance_ = true;
        last_distance_s_ = now_s;
        break;
      }
      case FRAME_ALT_POSITION: {
        if (len < 8) return;
        const float x_m = read_f32_le(data);
        const float y_m = read_f32_le(data + 4);
        if (!std::isfinite(x_m) || !std::isfinite(y_m)) return;
        const bool prev_has_alt = has_alt_pos_;
        const bool prev_valid = alt_pos_valid_target_;
        const bool prev_in_bed = alt_pos_in_bed_;
        const double prev_s = last_alt_pos_s_;
        const float prev_x_cm = alt_pos_x_cm_;
        const float prev_y_cm = alt_pos_y_cm_;
        has_alt_pos_ = true;
        last_alt_pos_s_ = now_s;
        if (x_m == 0.0f && y_m == 0.0f) {
          alt_pos_valid_target_ = false;
          alt_pos_in_bed_ = false;
          alt_pos_dist_cm_ = 0.0f;
          alt_pos_x_cm_ = 0.0f;
          alt_pos_y_cm_ = 0.0f;
        } else {
          const float x_cm = x_m * 100.0f;
          const float y_cm = y_m * 100.0f;
          const float dist_cm = std::sqrt(x_cm * x_cm + y_cm * y_cm);
          alt_pos_valid_target_ = std::isfinite(dist_cm) && (dist_cm >= 5.0f && dist_cm <= 650.0f);
          alt_pos_dist_cm_ = alt_pos_valid_target_ ? dist_cm : 0.0f;
          alt_pos_in_bed_ = alt_pos_valid_target_ &&
                            (cfg_.use_2d_zone
                                 ? in_2d_bed_zone_(x_cm, y_cm)
                                 : (dist_cm >= cfg_.bed_distance_min_cm && dist_cm <= cfg_.bed_distance_max_cm));
          if (alt_pos_valid_target_) {
            const double dt = now_s - prev_s;
            if (prev_has_alt && prev_valid && dt >= 0.0 && dt <= 2.0 && (alt_pos_in_bed_ || prev_in_bed)) {
              const float dx = x_cm - prev_x_cm;
              const float dy = y_cm - prev_y_cm;
              if (std::sqrt(dx * dx + dy * dy) > 12.0f) {
                mark_gross_motion_(now_s);
              }
            }
            alt_pos_x_cm_ = x_cm;
            alt_pos_y_cm_ = y_cm;
          } else {
            alt_pos_x_cm_ = 0.0f;
            alt_pos_y_cm_ = 0.0f;
          }
        }
        break;
      }
      case FRAME_STATUS_CODE: {
        if (len < 2) return;
        status_code_ = read_u16_le(data);
        has_status_code_ = true;
        break;
      }
      case FRAME_TARGET_INFO: {
        // Tracked targets only (0x0A04). Do NOT merge 0x0A08 raw point-cloud frames here:
        // Seeed documents that 0x0A08 is frequently empty and would zero out tracked targets.
        if (len < 4) return;
        const uint32_t n = read_u32_le(data);
        const size_t max_possible = (len - 4) / 16;
        const size_t count = std::min<size_t>(std::min<size_t>(n, max_possible), MAX_TARGETS);
        uint32_t active_targets = 0;
        targets_in_bed_ = 0;
        best_2d_distance_cm_ = 0.0f;
        closest_any_2d_cm_ = 0.0f;
        bool have_any = false;
        bool have_in_bed = false;
        for (size_t i = 0; i < count; ++i) {
          const uint8_t *tp = data + 4 + i * 16;
          const float x_m = read_f32_le(tp);
          const float y_m = read_f32_le(tp + 4);
          const int32_t dop = read_i32_le(tp + 8);
          if (!std::isfinite(x_m) || !std::isfinite(y_m) || (x_m == 0.0f && y_m == 0.0f)) continue;
          const float x_cm = x_m * 100.0f;
          const float y_cm = y_m * 100.0f;
          const float dist_cm = std::sqrt(x_cm * x_cm + y_cm * y_cm);
          if (!std::isfinite(dist_cm) || dist_cm > 1000.0f) continue;
          ++active_targets;
          if (!have_any || dist_cm < closest_any_2d_cm_) {
            closest_any_2d_cm_ = dist_cm;
            have_any = true;
          }
          const bool inside = in_2d_bed_zone_(x_cm, y_cm);
          if (inside) {
            ++targets_in_bed_;
            if (!have_in_bed || dist_cm < best_2d_distance_cm_) {
              best_2d_distance_cm_ = dist_cm;
              have_in_bed = true;
            }
            const int64_t abs_dop = dop < 0 ? -static_cast<int64_t>(dop) : static_cast<int64_t>(dop);
            if (abs_dop >= static_cast<int64_t>(cfg_.gross_motion_doppler)) {
              mark_gross_motion_(now_s);
            }
          }
        }
        target_count_ = active_targets;
        has_2d_ = true;
        last_2d_s_ = now_s;
        break;
      }
      case FRAME_HUMAN_EXIST: {
        if (len < 1) return;
        raw_human_exist_ = (len >= 2) ? (read_u16_le(data) != 0) : (data[0] != 0);
        has_human_exist_ = true;
        last_human_exist_s_ = now_s;
        break;
      }
      case FRAME_FIRMWARE: {
        if (len < 4) return;
        fw_major_ = data[1];
        fw_sub_ = data[2];
        fw_modified_ = data[3];
        has_firmware_ = true;
        break;
      }
      default:
        break;
    }
  }

  void mark_gross_motion_(double now_s) {
    has_gross_motion_ = true;
    last_gross_motion_s_ = now_s;
    saw_valid_raw_breath_ = false;
    saw_valid_phase_breath_ = false;
    has_raw_breath_ = false;
    has_raw_heart_ = false;
  }

  void push_phase_(float total, float breath, float heart, double now_s) {
    if (!has_phase_ || (now_s - last_phase_s_) > 2.0) {
      phase_count_ = 0;
      phase_head_ = 0;
      unwrapped_phase_ = total;
      prev_raw_phase_ = total;
    } else {
      const double dt = now_s - last_phase_s_;
      const float raw_diff = total - prev_raw_phase_;
      const float delta = wrap_pi(raw_diff);
      unwrapped_phase_ += delta;
      prev_raw_phase_ = total;
      if (dt >= 0.01 && dt <= 1.0) {
        const float vel = std::fabs(delta) / static_cast<float>(dt);
        if (vel >= cfg_.gross_motion_rad_s) {
          mark_gross_motion_(now_s);
        }
      }
    }

    phase_ring_[phase_head_] = PhaseSample{now_s, unwrapped_phase_, breath, heart};
    phase_head_ = (phase_head_ + 1) % PHASE_RING_CAP;
    if (phase_count_ < PHASE_RING_CAP) {
      ++phase_count_;
    }
    has_phase_ = true;
    last_phase_s_ = now_s;
  }

  void clear_breathing_evidence_() {
    phase_count_ = 0;
    phase_head_ = 0;
    saw_valid_raw_breath_ = false;
    saw_valid_phase_breath_ = false;
    has_raw_breath_ = false;
    has_raw_heart_ = false;
  }

  void update_presence_(bool raw_valid, bool raw_in_bed, double now_s) {
    if (!raw_valid) {
      presence_valid_ = false;
      presence_in_bed_ = false;
      cand_valid_ = false;
      clear_breathing_evidence_();
      return;
    }
    if (!presence_valid_) {
      if (raw_in_bed) {
        // Someone in bed right after boot counts immediately; empty bed waits leave_delay_s.
        presence_valid_ = true;
        presence_in_bed_ = true;
        cand_valid_ = false;
        return;
      }
      if (!cand_valid_ || cand_in_bed_ != false) {
        cand_valid_ = true;
        cand_in_bed_ = false;
        cand_since_s_ = now_s;
      }
      if ((now_s - cand_since_s_) >= cfg_.leave_delay_s) {
        presence_valid_ = true;
        presence_in_bed_ = false;
        cand_valid_ = false;
      }
      return;
    }

    if (raw_in_bed == presence_in_bed_) {
      cand_valid_ = false;
      return;
    }

    if (!raw_in_bed) {
      // As soon as the radar reports no target in the crib, discard prior breathing evidence
      // so the pending leave_delay_s debounce never infers NO_MOTION and returning occupancy
      // must establish breathing anew.
      clear_breathing_evidence_();
    }

    if (!cand_valid_ || cand_in_bed_ != raw_in_bed) {
      cand_valid_ = true;
      cand_in_bed_ = raw_in_bed;
      cand_since_s_ = now_s;
    }

    const float needed = raw_in_bed ? cfg_.enter_delay_s : cfg_.leave_delay_s;
    if ((now_s - cand_since_s_) >= needed) {
      presence_in_bed_ = raw_in_bed;
      cand_valid_ = false;
      if (!presence_in_bed_) {
        clear_breathing_evidence_();
      }
    }
  }

  struct SpectrumPeak {
    float freq_hz = 0.0f;
    float amp = 0.0f;
    float snr = 0.0f;
  };

  /// Linearly resample unevenly-spaced `(t, x)` onto `m` uniform samples over `[t[0], t[n-1]]`.
  static void resample_uniform_(const float *t, const float *x, size_t n, float *out, size_t m) {
    const float t0 = t[0];
    const float span = t[n - 1] - t0;
    const float dt = span / static_cast<float>(m - 1);
    size_t idx = 0;
    for (size_t k = 0; k < m; ++k) {
      const float tk = t0 + dt * static_cast<float>(k);
      while (idx + 2 < n && t[idx + 1] < tk) {
        ++idx;
      }
      const float seg = t[idx + 1] - t[idx];
      if (seg <= 1e-6f) {
        out[k] = x[idx];
      } else {
        float frac = (tk - t[idx]) / seg;
        if (frac < 0.0f) frac = 0.0f;
        if (frac > 1.0f) frac = 1.0f;
        out[k] = x[idx] + frac * (x[idx + 1] - x[idx]);
      }
    }
  }

  /// Single-pass Hann-windowed Goertzel spectrum scan on a uniform grid of `m` samples at `fs` Hz.
  static SpectrumPeak scan_uniform_goertzel_(const float *x, size_t m, float fs, float f_min, float f_max,
                                             float f_step, float ref_min, float ref_max) {
    SpectrumPeak best{};
    if (m < 16 || fs <= 0.0f) return best;

    // Linear detrend on uniform grid k = 0..m-1.
    const float mean_k = 0.5f * static_cast<float>(m - 1);
    float mean_x = 0.0f;
    for (size_t k = 0; k < m; ++k) mean_x += x[k];
    mean_x /= static_cast<float>(m);

    float s_kk = 0.0f;
    float s_kx = 0.0f;
    for (size_t k = 0; k < m; ++k) {
      const float dk = static_cast<float>(k) - mean_k;
      s_kk += dk * dk;
      s_kx += dk * (x[k] - mean_x);
    }
    const float slope = s_kk > 1e-6f ? (s_kx / s_kk) : 0.0f;

    // Apply Hann window using 2-trig complex rotation instead of m cos() calls.
    float xw[DSP_GRID_CAP];
    const float d_phi = kTwoPi / static_cast<float>(m - 1);
    const float cd = std::cos(d_phi);
    const float sd = std::sin(d_phi);
    float c = 1.0f;
    float s = 0.0f;
    float w_sum = 0.0f;
    for (size_t k = 0; k < m; ++k) {
      const float w = 0.5f * (1.0f - c);
      w_sum += w;
      const float detrended = (x[k] - mean_x) - slope * (static_cast<float>(k) - mean_k);
      xw[k] = w * detrended;
      const float next_c = c * cd - s * sd;
      s = s * cd + c * sd;
      c = next_c;
    }
    if (w_sum <= 1e-6f) return best;
    const float scale = 2.0f / w_sum;

    // Evaluate every frequency bin ONCE across the union of target and reference bands.
    const float scan_min = std::min(f_min, ref_min);
    const float scan_max = std::min(std::max(f_max, ref_max), 0.49f * fs);
    float freqs[SPECTRUM_BIN_CAP];
    float amps[SPECTRUM_BIN_CAP];
    size_t num_bins = 0;

    for (float f = scan_min; f <= scan_max + 1e-5f && num_bins < SPECTRUM_BIN_CAP; f += f_step) {
      const float omega = kTwoPi * f / fs;
      const float coeff = 2.0f * std::cos(omega);
      float s1 = 0.0f;
      float s2 = 0.0f;
      for (size_t k = 0; k < m; ++k) {
        const float s0 = xw[k] + coeff * s1 - s2;
        s2 = s1;
        s1 = s0;
      }
      const float power = s1 * s1 + s2 * s2 - coeff * s1 * s2;
      const float amp = scale * std::sqrt(power > 0.0f ? power : 0.0f);
      freqs[num_bins] = f;
      amps[num_bins] = amp;
      if (f >= f_min - 1e-5f && f <= f_max + 1e-5f && amp > best.amp) {
        best.amp = amp;
        best.freq_hz = f;
      }
      ++num_bins;
    }

    float bg_power_sum = 0.0f;
    size_t bg_bins = 0;
    for (size_t b = 0; b < num_bins; ++b) {
      if (freqs[b] < ref_min - 1e-5f || freqs[b] > ref_max + 1e-5f) continue;
      if (std::fabs(freqs[b] - best.freq_hz) < 0.12f) continue;
      bg_power_sum += amps[b] * amps[b];
      ++bg_bins;
    }
    const float bg_mean = bg_bins > 0 ? (bg_power_sum / static_cast<float>(bg_bins)) : 1e-6f;
    const float peak_power = best.amp * best.amp;
    best.snr = peak_power / std::max(bg_mean, 1e-6f);
    return best;
  }

  /// Subtract fitted sinusoid at frequency `f` from uniform-grid `x[0..m-1]` (2 trig calls total).
  static void notch_uniform_(float *x, size_t m, float fs, float f) {
    if (m < 8 || fs <= 0.0f || f <= 0.0f || f >= 0.49f * fs) return;
    float mean = 0.0f;
    for (size_t k = 0; k < m; ++k) mean += x[k];
    mean /= static_cast<float>(m);

    const float d_omega = kTwoPi * f / fs;
    const float cd = std::cos(d_omega);
    const float sd = std::sin(d_omega);
    float c = 1.0f;
    float s = 0.0f;
    float cc = 0.0f, ss = 0.0f, xc = 0.0f, xs = 0.0f;
    for (size_t k = 0; k < m; ++k) {
      const float val = x[k] - mean;
      cc += c * c;
      ss += s * s;
      xc += val * c;
      xs += val * s;
      const float next_c = c * cd - s * sd;
      s = s * cd + c * sd;
      c = next_c;
    }
    const float a = cc > 1e-6f ? (xc / cc) : 0.0f;
    const float b = ss > 1e-6f ? (xs / ss) : 0.0f;
    c = 1.0f;
    s = 0.0f;
    for (size_t k = 0; k < m; ++k) {
      x[k] -= (a * c + b * s);
      const float next_c = c * cd - s * sd;
      s = s * cd + c * sd;
      c = next_c;
    }
  }

  static float array_variance_(const float *x, size_t n) {
    if (n < 2) return 0.0f;
    float mean = 0.0f;
    for (size_t i = 0; i < n; ++i) mean += x[i];
    mean /= static_cast<float>(n);
    float var = 0.0f;
    for (size_t i = 0; i < n; ++i) {
      const float d = x[i] - mean;
      var += d * d;
    }
    return var / static_cast<float>(n);
  }

  static float recent_rms_(const float *t, const float *x, size_t n, float recent_start, size_t &count_out) {
    float mean = 0.0f;
    size_t cnt = 0;
    for (size_t i = 0; i < n; ++i) {
      if (t[i] >= recent_start) {
        mean += x[i];
        ++cnt;
      }
    }
    count_out = cnt;
    if (cnt < 6) return 0.0f;
    mean /= static_cast<float>(cnt);
    float var_sum = 0.0f;
    for (size_t i = 0; i < n; ++i) {
      if (t[i] >= recent_start) {
        const float d = x[i] - mean;
        var_sum += d * d;
      }
    }
    return std::sqrt(var_sum / static_cast<float>(cnt));
  }

  void evaluate_phase_dsp_(double now_s, Output &out) {
    float t_arr[PHASE_RING_CAP];
    float x_arr[PHASE_RING_CAP];
    float b_arr[PHASE_RING_CAP];
    float h_arr[PHASE_RING_CAP];
    size_t n = 0;

    // Extract chronologically ordered samples inside [now_s - phase_window_s, now_s].
    const size_t oldest = (phase_head_ + PHASE_RING_CAP - phase_count_) % PHASE_RING_CAP;
    const double cutoff = now_s - static_cast<double>(cfg_.phase_window_s);
    for (size_t i = 0; i < phase_count_; ++i) {
      const PhaseSample &s = phase_ring_[(oldest + i) % PHASE_RING_CAP];
      if (s.t_s >= cutoff && (!has_gross_motion_ || s.t_s > last_gross_motion_s_)) {
        t_arr[n] = static_cast<float>(s.t_s - cutoff);
        x_arr[n] = s.unwrapped_total;
        b_arr[n] = s.breath_phase;
        h_arr[n] = s.heart_phase;
        ++n;
      }
    }

    const float span = (n >= 2) ? (t_arr[n - 1] - t_arr[0]) : 0.0f;
    if (n < 16 || span < 5.0f) {
      out.status = VitalStatus::UNUSABLE;
      return;
    }

    const bool has_breath_channel = array_variance_(b_arr, n) > 1e-5f;

    // Short-window quietness check (last `recent_quiet_s` seconds): catches breath-hold quickly
    // before older breathing cycles age out of the full 12 s window.
    const float recent_start = t_arr[n - 1] - cfg_.recent_quiet_s;
    size_t recent_n = 0;
    const float total_recent = recent_rms_(t_arr, x_arr, n, recent_start, recent_n);
    if (recent_n >= 6) {
      size_t b_recent_n = 0;
      const float breath_recent = has_breath_channel ? recent_rms_(t_arr, b_arr, n, recent_start, b_recent_n) : 0.0f;
      const float best_recent = std::max(total_recent, breath_recent);
      if (best_recent < 0.45f * cfg_.min_breath_amp_rad) {
        out.phase_amplitude = best_recent;
        out.phase_snr = 0.0f;
        if (saw_valid_phase_breath_) {
          out.status = VitalStatus::NO_MOTION;
          out.breath_rate = 0.0f;
          out.heart_rate = NAN;
        } else {
          out.status = VitalStatus::UNUSABLE;
        }
        return;
      }
    }

    const size_t m = std::min<size_t>(n, DSP_GRID_CAP);
    const float fs = static_cast<float>(m - 1) / span;
    float x_grid[DSP_GRID_CAP];
    resample_uniform_(t_arr, x_arr, n, x_grid, m);

    const float b_min = (cfg_.profile == Profile::INFANT) ? 0.33f : 0.15f;
    const float b_max = (cfg_.profile == Profile::INFANT) ? 1.50f : 0.60f;
    const float h_min = (cfg_.profile == Profile::INFANT) ? 1.50f : 0.80f;
    const float h_max = (cfg_.profile == Profile::INFANT) ? 3.33f : 2.00f;

    SpectrumPeak b_peak = scan_uniform_goertzel_(x_grid, m, fs, b_min, b_max, 0.02f, 0.10f, 2.00f);
    if (has_breath_channel) {
      float b_grid[DSP_GRID_CAP];
      resample_uniform_(t_arr, b_arr, n, b_grid, m);
      const SpectrumPeak bp_peak = scan_uniform_goertzel_(b_grid, m, fs, b_min, b_max, 0.02f, 0.10f, 2.00f);
      const bool total_ok = (b_peak.amp >= cfg_.min_breath_amp_rad && b_peak.snr >= cfg_.min_breath_snr);
      const bool bp_ok = (bp_peak.amp >= cfg_.min_breath_amp_rad && bp_peak.snr >= cfg_.min_breath_snr);
      if (bp_ok && (!total_ok || bp_peak.snr > b_peak.snr)) {
        b_peak = bp_peak;
      }
    }
    out.phase_amplitude = b_peak.amp;
    out.phase_snr = b_peak.snr;

    if (b_peak.amp < cfg_.min_breath_amp_rad || b_peak.snr < cfg_.min_breath_snr) {
      if (saw_valid_phase_breath_) {
        out.status = VitalStatus::NO_MOTION;
        out.breath_rate = 0.0f;
        out.heart_rate = NAN;
      } else {
        out.status = VitalStatus::UNUSABLE;
      }
      return;
    }

    saw_valid_phase_breath_ = true;
    out.status = VitalStatus::PERIODIC;
    out.breath_rate = b_peak.freq_hz * 60.0f;

    // Heart rate: prefer dedicated heart_phase if active, else notch breathing fundamental + 2nd harmonic.
    SpectrumPeak h_peak{};
    if (array_variance_(h_arr, n) > 1e-5f) {
      float h_grid[DSP_GRID_CAP];
      resample_uniform_(t_arr, h_arr, n, h_grid, m);
      h_peak = scan_uniform_goertzel_(h_grid, m, fs, h_min, h_max, 0.03f, h_min, h_max);
    } else {
      float residual[DSP_GRID_CAP];
      std::memcpy(residual, x_grid, m * sizeof(float));
      notch_uniform_(residual, m, fs, b_peak.freq_hz);
      notch_uniform_(residual, m, fs, 2.0f * b_peak.freq_hz);
      h_peak = scan_uniform_goertzel_(residual, m, fs, h_min, h_max, 0.03f, h_min, h_max);
    }

    if (h_peak.amp >= cfg_.min_heart_amp_rad && h_peak.snr >= cfg_.min_heart_snr) {
      out.heart_rate = h_peak.freq_hz * 60.0f;
    } else if (has_raw_heart_ &&
               (!has_gross_motion_ || last_raw_heart_s_ > last_gross_motion_s_ + cfg_.gross_motion_hold_s) &&
               (now_s - last_raw_heart_s_) <= 10.0 && raw_heart_rate_ >= h_min * 60.0f &&
               raw_heart_rate_ <= h_max * 60.0f) {
      out.heart_rate = raw_heart_rate_;
    } else {
      out.heart_rate = NAN;
    }
  }

  void evaluate_raw_fallback_(double now_s, Output &out) {
    const double motion_clear_s = last_gross_motion_s_ + static_cast<double>(cfg_.gross_motion_hold_s);
    const bool post_motion_breath = !has_gross_motion_ || last_raw_breath_s_ > motion_clear_s;
    if (has_raw_breath_ && post_motion_breath && (now_s - last_raw_breath_s_) <= 15.0) {
      if (raw_breath_rate_ >= 5.0f && raw_breath_rate_ <= 95.0f) {
        saw_valid_raw_breath_ = true;
        out.status = VitalStatus::PERIODIC;
        out.breath_rate = raw_breath_rate_;
        const bool post_motion_heart = !has_gross_motion_ || last_raw_heart_s_ > motion_clear_s;
        if (has_raw_heart_ && post_motion_heart && (now_s - last_raw_heart_s_) <= 15.0 &&
            raw_heart_rate_ >= 30.0f && raw_heart_rate_ <= 220.0f) {
          out.heart_rate = raw_heart_rate_;
        }
        return;
      }
      // Fresh raw 0.0 or 1.0 artefact while occupied after valid breathing was seen.
      if (raw_breath_rate_ < 5.0f && saw_valid_raw_breath_) {
        out.status = VitalStatus::NO_MOTION;
        out.breath_rate = 0.0f;
        out.heart_rate = NAN;
        return;
      }
    }
    // Missing/expired breathing frames or implausible rates (> 95/min) must report
    // UNUSABLE so CheckBaby flags the vital source instead of raising a false alert.
    out.status = VitalStatus::UNUSABLE;
  }

  Config cfg_;

  // RX state
  uint8_t rx_buf_[MAX_FRAME_LEN]{};
  size_t rx_len_ = 0;
  bool header_valid_ = false;
  uint16_t expected_payload_len_ = 0;
  uint32_t frames_ok_ = 0;
  uint32_t phase_frames_ok_ = 0;
  uint32_t checksum_errors_ = 0;
  bool has_any_frame_ = false;
  double last_frame_s_ = 0.0;

  // Firmware version (0xFFFF) & status code (0x0A29)
  bool has_firmware_ = false;
  uint8_t fw_major_ = 0;
  uint8_t fw_sub_ = 0;
  uint8_t fw_modified_ = 0;
  bool has_status_code_ = false;
  uint16_t status_code_ = 0;

  // 2D targets (0x0A04)
  bool has_2d_ = false;
  double last_2d_s_ = 0.0;
  uint32_t target_count_ = 0;
  uint32_t targets_in_bed_ = 0;
  float best_2d_distance_cm_ = 0.0f;
  float closest_any_2d_cm_ = 0.0f;

  // 1D distance (0x0A16)
  bool has_distance_ = false;
  double last_distance_s_ = 0.0;
  uint32_t last_range_flag_ = 0;
  float last_distance_cm_ = 0.0f;

  // Unfiltered alternate position fallback (0x0A17)
  bool has_alt_pos_ = false;
  double last_alt_pos_s_ = 0.0;
  bool alt_pos_valid_target_ = false;
  bool alt_pos_in_bed_ = false;
  float alt_pos_dist_cm_ = 0.0f;
  float alt_pos_x_cm_ = 0.0f;
  float alt_pos_y_cm_ = 0.0f;

  // Binary human presence (0x0F09)
  bool has_human_exist_ = false;
  double last_human_exist_s_ = 0.0;
  bool raw_human_exist_ = false;

  // Debounced presence
  bool presence_valid_ = false;
  bool presence_in_bed_ = false;
  bool cand_valid_ = false;
  bool cand_in_bed_ = false;
  double cand_since_s_ = 0.0;

  // Gross motion hold
  bool has_gross_motion_ = false;
  double last_gross_motion_s_ = 0.0;

  // Raw breath/heart fallback (0x0A14 / 0x0A15)
  bool has_raw_breath_ = false;
  double last_raw_breath_s_ = 0.0;
  float raw_breath_rate_ = 0.0f;
  bool saw_valid_raw_breath_ = false;

  bool has_raw_heart_ = false;
  double last_raw_heart_s_ = 0.0;
  float raw_heart_rate_ = 0.0f;

  // Phase ring buffer (0x0A13) + independent arrival-rate window
  PhaseSample phase_ring_[PHASE_RING_CAP]{};
  size_t phase_head_ = 0;
  size_t phase_count_ = 0;
  double phase_ts_ring_[PHASE_TS_CAP]{};
  size_t phase_ts_head_ = 0;
  size_t phase_ts_count_ = 0;
  bool has_phase_ = false;
  double last_phase_s_ = 0.0;
  float unwrapped_phase_ = 0.0f;
  float prev_raw_phase_ = 0.0f;
  bool saw_valid_phase_breath_ = false;
};

}  // namespace checkbaby_mr60bha2_dsp
