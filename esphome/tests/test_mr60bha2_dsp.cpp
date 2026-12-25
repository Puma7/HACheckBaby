// Standalone C++17 unit test suite for CheckBaby's MR60BHA2 UART parser & DSP.
// Build & run:
//   g++ -std=c++17 -Wall -Wextra -Werror -O2 -I esphome/components/checkbaby_mr60bha2 esphome/tests/test_mr60bha2_dsp.cpp -o /tmp/test_mr60bha2_dsp && /tmp/test_mr60bha2_dsp

#include "mr60bha2_dsp.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <utility>
#include <vector>

using namespace checkbaby_mr60bha2_dsp;

namespace {

int g_failures = 0;

void check(bool cond, const char *expr, int line) {
  if (!cond) {
    std::fprintf(stderr, "FAIL line %d: %s\n", line, expr);
    ++g_failures;
  }
}

#define CHECK(expr) check((expr), #expr, __LINE__)

void append_u16_be(std::vector<uint8_t> &v, uint16_t x) {
  v.push_back(static_cast<uint8_t>((x >> 8) & 0xFF));
  v.push_back(static_cast<uint8_t>(x & 0xFF));
}

void append_u32_le(std::vector<uint8_t> &v, uint32_t x) {
  v.push_back(static_cast<uint8_t>(x & 0xFF));
  v.push_back(static_cast<uint8_t>((x >> 8) & 0xFF));
  v.push_back(static_cast<uint8_t>((x >> 16) & 0xFF));
  v.push_back(static_cast<uint8_t>((x >> 24) & 0xFF));
}

void append_i32_le(std::vector<uint8_t> &v, int32_t x) {
  uint32_t u = 0;
  std::memcpy(&u, &x, sizeof(u));
  append_u32_le(v, u);
}

void append_f32_le(std::vector<uint8_t> &v, float f) {
  uint32_t u = 0;
  std::memcpy(&u, &f, sizeof(u));
  append_u32_le(v, u);
}

std::vector<uint8_t> make_frame(uint16_t frame_type, const std::vector<uint8_t> &payload, uint16_t frame_id = 1) {
  std::vector<uint8_t> frame;
  frame.push_back(FRAME_SOF);
  append_u16_be(frame, frame_id);
  append_u16_be(frame, static_cast<uint16_t>(payload.size()));
  append_u16_be(frame, frame_type);
  frame.push_back(calc_checksum(frame.data(), 7));
  frame.insert(frame.end(), payload.begin(), payload.end());
  frame.push_back(calc_checksum(payload.data(), payload.size()));
  return frame;
}

bool feed_frame(Mr60bha2Processor &proc, const std::vector<uint8_t> &frame, double t_s) {
  bool parsed = false;
  for (uint8_t b : frame) {
    if (proc.feed(b, t_s)) parsed = true;
  }
  return parsed;
}

std::vector<uint8_t> phase_frame(float total, float breath, float heart) {
  std::vector<uint8_t> p;
  append_f32_le(p, total);
  append_f32_le(p, breath);
  append_f32_le(p, heart);
  return make_frame(FRAME_PHASE, p);
}

std::vector<uint8_t> breath_frame(float rate) {
  std::vector<uint8_t> p;
  append_f32_le(p, rate);
  return make_frame(FRAME_BREATH_RATE, p);
}

std::vector<uint8_t> heart_frame(float rate) {
  std::vector<uint8_t> p;
  append_f32_le(p, rate);
  return make_frame(FRAME_HEART_RATE, p);
}

std::vector<uint8_t> distance_frame(uint32_t range_flag, float range_cm) {
  std::vector<uint8_t> p;
  append_u32_le(p, range_flag);
  append_f32_le(p, range_cm);
  return make_frame(FRAME_DISTANCE, p);
}

struct TargetSpec {
  float x_m;
  float y_m;
  int32_t dop;
  int32_t cluster;
};

std::vector<uint8_t> targets_frame(const std::vector<TargetSpec> &targets, uint16_t type = FRAME_TARGET_INFO) {
  std::vector<uint8_t> p;
  append_u32_le(p, static_cast<uint32_t>(targets.size()));
  for (const auto &t : targets) {
    append_f32_le(p, t.x_m);
    append_f32_le(p, t.y_m);
    append_i32_le(p, t.dop);
    append_i32_le(p, t.cluster);
  }
  return make_frame(type, p);
}

void test_protocol_and_checksum_resync() {
  Mr60bha2Processor proc;
  proc.feed(0xAA, 0.0);
  proc.feed(0x55, 0.0);
  auto bad = make_frame(FRAME_FIRMWARE, {1, 2, 0, 5});
  bad.back() ^= 0xFF;
  CHECK(!feed_frame(proc, bad, 0.1));

  auto good_fw = make_frame(FRAME_FIRMWARE, {1, 2, 0, 5});
  CHECK(feed_frame(proc, good_fw, 0.2));
  auto out = proc.evaluate(0.2);
  CHECK(out.frames_ok == 1);
  CHECK(out.checksum_errors >= 1);
  CHECK(out.has_firmware);
  CHECK(out.fw_major == 2 && out.fw_sub == 0 && out.fw_modified == 5);
}

void test_infant_phase_breathing_and_heart_rate() {
  Mr60bha2Processor proc;
  proc.set_profile(Profile::INFANT);

  // Target in crib at (x=10 cm, y=65 cm), breathing at 42/min (0.70 Hz) and heart at 138 bpm (2.30 Hz).
  const float f_breath = 42.0f / 60.0f;
  const float f_heart = 138.0f / 60.0f;
  for (int i = 0; i <= 140; ++i) {
    const double t = i * 0.1;  // 10 Hz frames over 14 s
    if (i % 5 == 0) {
      feed_frame(proc, targets_frame({{0.10f, 0.65f, 0, 1}}), t);
    }
    const float raw_total = 0.60f * std::sin(kTwoPi * f_breath * static_cast<float>(t)) +
                            0.08f * std::sin(kTwoPi * f_heart * static_cast<float>(t));
    // Simulate wrapped phase modulo 2*pi to verify phase unwrapping.
    const float wrapped = std::atan2(std::sin(raw_total), std::cos(raw_total));
    feed_frame(proc, phase_frame(wrapped, 0.0f, 0.0f), t);
  }

  auto out = proc.evaluate(14.0);
  CHECK(out.in_bed_valid && out.in_bed);
  CHECK(out.phase_dsp_active);
  CHECK(out.status == VitalStatus::PERIODIC);
  CHECK(std::fabs(out.breath_rate - 42.0f) < 3.0f);
  CHECK(std::fabs(out.heart_rate - 138.0f) < 5.0f);
  CHECK(out.phase_snr > 5.0f);
}

void test_adult_desk_mode_and_breath_hold() {
  Mr60bha2Processor proc;
  proc.set_profile(Profile::ADULT);

  // Adult breathing at 16/min (0.2667 Hz) and heart at 72 bpm (1.20 Hz) for 14 s.
  const float f_breath = 16.0f / 60.0f;
  const float f_heart = 72.0f / 60.0f;
  for (int i = 0; i <= 140; ++i) {
    const double t = i * 0.1;
    if (i % 5 == 0) {
      feed_frame(proc, targets_frame({{0.0f, 0.70f, 0, 1}}), t);
    }
    const float total = 1.20f * std::sin(kTwoPi * f_breath * static_cast<float>(t)) +
                        0.10f * std::sin(kTwoPi * f_heart * static_cast<float>(t));
    feed_frame(proc, phase_frame(total, 0.0f, 0.0f), t);
  }
  auto out = proc.evaluate(14.0);
  CHECK(out.status == VitalStatus::PERIODIC);
  CHECK(std::fabs(out.breath_rate - 16.0f) < 2.5f);
  CHECK(std::fabs(out.heart_rate - 72.0f) < 4.0f);

  // User now holds their breath (flat phase + tiny thermal noise) for 6 s -> must detect no_motion!
  for (int i = 141; i <= 200; ++i) {
    const double t = i * 0.1;
    if (i % 5 == 0) {
      feed_frame(proc, targets_frame({{0.0f, 0.70f, 0, 1}}), t);
    }
    const float noise = 0.005f * std::sin(static_cast<float>(i) * 1.7f);
    feed_frame(proc, phase_frame(0.5f + noise, 0.0f, 0.0f), t);
  }
  out = proc.evaluate(20.0);
  CHECK(out.in_bed_valid && out.in_bed);
  CHECK(out.status == VitalStatus::NO_MOTION);
  CHECK(out.breath_rate == 0.0f);
  CHECK(std::isnan(out.heart_rate));
}

void test_breath_phase_channel_fallback_and_heart_phase() {
  Mr60bha2Processor proc;
  proc.set_profile(Profile::ADULT);

  // Simulate firmware where total_phase is noisy/drifting while breath_phase & heart_phase carry clean signals.
  const float f_breath = 18.0f / 60.0f;
  const float f_heart = 66.0f / 60.0f;
  for (int i = 0; i <= 140; ++i) {
    const double t = i * 0.1;
    if (i % 5 == 0) {
      feed_frame(proc, targets_frame({{0.0f, 0.65f, 0, 1}}), t);
    }
    const float total_noise = 0.01f * std::sin(static_cast<float>(i) * 2.3f);
    const float breath_sig = 0.45f * std::sin(kTwoPi * f_breath * static_cast<float>(t));
    const float heart_sig = 0.06f * std::sin(kTwoPi * f_heart * static_cast<float>(t));
    feed_frame(proc, phase_frame(total_noise, breath_sig, heart_sig), t);
  }
  auto out = proc.evaluate(14.0);
  CHECK(out.status == VitalStatus::PERIODIC);
  CHECK(std::fabs(out.breath_rate - 18.0f) < 2.5f);
  CHECK(out.from_breath_channel && std::fabs(out.breath_fine_hz - 0.3f) < 0.01f);
  CHECK(std::fabs(out.heart_rate - 66.0f) < 4.0f);
}

void test_gross_motion_from_phase_and_doppler() {
  Mr60bha2Processor proc;
  proc.set_profile(Profile::INFANT);
  feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), 0.0);
  feed_frame(proc, phase_frame(0.0f, 0.0f, 0.0f), 0.0);
  feed_frame(proc, phase_frame(2.5f, 0.0f, 0.0f), 0.1);
  auto out = proc.evaluate(0.2);
  CHECK(out.status == VitalStatus::GROSS_MOTION);
  CHECK(out.motion);
  CHECK(std::isnan(out.breath_rate));

  feed_frame(proc, targets_frame({{0.0f, 0.60f, 3, 1}}), 6.0);
  out = proc.evaluate(6.5);
  CHECK(out.status == VitalStatus::GROSS_MOTION);
  CHECK(out.motion);
}

void test_2d_bed_zone_ignores_parent_outside_crib_and_clears_frozen_hr() {
  Config cfg;
  cfg.leave_delay_s = 60.0f;
  cfg.enter_delay_s = 10.0f;
  Mr60bha2Processor proc(cfg);

  for (int i = 0; i <= 120; ++i) {
    const double t = i * 0.1;
    feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), t);
    feed_frame(proc, phase_frame(0.6f * std::sin(kTwoPi * 0.6f * static_cast<float>(t)), 0.0f, 0.0f), t);
    if (i % 10 == 0) {
      feed_frame(proc, heart_frame(125.0f), t);
    }
  }
  auto out = proc.evaluate(12.0);
  CHECK(out.in_bed && out.status == VitalStatus::PERIODIC);

  // Empty 0x0A08 point-cloud frame must NEVER overwrite tracked 0x0A04 targets!
  feed_frame(proc, targets_frame({}, FRAME_POINT_CLOUD), 12.1);
  out = proc.evaluate(12.2);
  CHECK(out.target_count == 1 && out.targets_in_bed == 1 && out.in_bed);

  // Baby leaves crib; parent is still standing beside crib at x=+110 cm, y=80 cm (outside [-45, +45] cm)!
  // Meanwhile radar stock HR keeps sending 78 bpm.
  for (int sec = 13; sec <= 75; ++sec) {
    feed_frame(proc, targets_frame({{1.10f, 0.80f, 0, 1}}), static_cast<double>(sec));
    feed_frame(proc, heart_frame(78.0f), static_cast<double>(sec));
    proc.evaluate(static_cast<double>(sec));
  }
  out = proc.evaluate(75.0);
  CHECK(out.in_bed_valid && !out.in_bed);
  CHECK(out.status == VitalStatus::BED_EMPTY);
  CHECK(std::isnan(out.heart_rate));
  CHECK(std::isnan(out.breath_rate));
  CHECK(out.target_count == 1 && out.targets_in_bed == 0);
}

void test_vital_mode_zero_2d_targets_falls_back_to_0x0a16_distance() {
  // Seeed documents reduced 0x0A04 human-tracking sensitivity inside <1.5 m vital mode.
  // If 0x0A04 drops to 0 targets while 0x0A16 still reports a valid target inside the crib
  // distance window, the child must stay marked in_bed (never falsely BED_EMPTY!).
  Config cfg;
  cfg.leave_delay_s = 60.0f;
  Mr60bha2Processor proc(cfg);

  for (int sec = 0; sec <= 75; ++sec) {
    const double t = static_cast<double>(sec);
    feed_frame(proc, targets_frame({}), t);        // 0x0A04 dropped target in <1.5 m vital mode
    feed_frame(proc, distance_frame(1, 65.0f), t); // 0x0A16 still sees baby at 65 cm
    feed_frame(proc, breath_frame(36.0f), t);
    proc.evaluate(t);
  }
  auto out = proc.evaluate(75.0);
  CHECK(out.in_bed_valid && out.in_bed);
  CHECK(out.status == VitalStatus::PERIODIC);
  CHECK(std::fabs(out.distance_cm - 65.0f) < 0.1f);

  // Once 0x0A16 also reports range_flag == 0 (even as a short 4-byte payload), bed becomes empty after leave_delay_s.
  for (int sec = 76; sec <= 140; ++sec) {
    const double t = static_cast<double>(sec);
    feed_frame(proc, targets_frame({}), t);
    feed_frame(proc, make_frame(FRAME_DISTANCE, {0, 0, 0, 0}), t);
    proc.evaluate(t);
  }
  out = proc.evaluate(140.0);
  CHECK(out.in_bed_valid && !out.in_bed);
  CHECK(out.status == VitalStatus::BED_EMPTY);
}

void test_1d_distance_fallback_and_raw_0x0a14_fallback() {
  Mr60bha2Processor proc;
  feed_frame(proc, distance_frame(1, 70.0f), 1.0);
  feed_frame(proc, breath_frame(32.0f), 1.0);
  feed_frame(proc, heart_frame(130.0f), 1.0);
  auto out = proc.evaluate(2.0);
  CHECK(!out.phase_dsp_active);
  CHECK(out.in_bed_valid && out.in_bed);
  CHECK(out.status == VitalStatus::PERIODIC);
  CHECK(out.breath_rate == 32.0f);
  CHECK(out.heart_rate == 130.0f);

  // Preserve the low marker for HA opt-in, separate from a genuine zero.
  feed_frame(proc, distance_frame(1, 70.0f), 5.0);
  feed_frame(proc, breath_frame(1.0f), 5.0);
  out = proc.evaluate(6.0);
  CHECK(out.status == VitalStatus::RAW_LOW);
  CHECK(out.breath_rate == 1.0f);
  CHECK(std::isnan(out.heart_rate));

  for (int s = 10; s <= 75; ++s) {
    feed_frame(proc, distance_frame(0, 70.0f), static_cast<double>(s));
    proc.evaluate(static_cast<double>(s));
  }
  out = proc.evaluate(75.0);
  CHECK(out.in_bed_valid && !out.in_bed);
  CHECK(out.status == VitalStatus::BED_EMPTY);

  // UART silence > 10 s -> unusable (never "all fine" or "bed_empty").
  out = proc.evaluate(90.0);
  CHECK(out.status == VitalStatus::UNUSABLE);
  CHECK(!out.in_bed_valid);
}

void test_human_exist_2byte_and_monotonic_millis_wrap() {
  // 0x0F09 2-byte little-endian uint16_t.
  Mr60bha2Processor proc;
  feed_frame(proc, make_frame(FRAME_HUMAN_EXIST, {1, 0}), 1.0);
  feed_frame(proc, breath_frame(28.0f), 1.0);
  auto out = proc.evaluate(1.5);
  CHECK(!out.in_bed_valid && out.status == VitalStatus::UNUSABLE);

  // 32-bit millis() wrap-around across 2^32 ms (~49.7 days) must stay strictly monotonic!
  MonotonicMillis clk;
  const double t1 = clk.update(0xFFFFFF00u);
  const double t2 = clk.update(0x00000100u);  // wrapped by +512 ms
  CHECK(t2 > t1);
  CHECK(std::fabs((t2 - t1) - 0.512) < 1e-6);
}

void test_stale_occupancy_invalidates_presence() {
  // 1) Last occupancy was occupied, then occupancy frames stop while breathing frames continue.
  {
    Mr60bha2Processor proc;
    feed_frame(proc, distance_frame(1, 70.0f), 1.0);
    feed_frame(proc, breath_frame(32.0f), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);

    // 39 seconds of breathing-only frames (no distance/2D/human_exist frames).
    for (int s = 2; s <= 40; ++s) {
      feed_frame(proc, breath_frame(32.0f), static_cast<double>(s));
      out = proc.evaluate(static_cast<double>(s));
    }
    CHECK(!out.in_bed_valid);
    CHECK(!out.in_bed);
    CHECK(out.status == VitalStatus::UNUSABLE);

    // Once occupancy resumes inside the crib, presence becomes valid again.
    feed_frame(proc, distance_frame(1, 70.0f), 41.0);
    feed_frame(proc, breath_frame(32.0f), 41.0);
    out = proc.evaluate(41.5);
    CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);
  }

  // 2) Last occupancy was bed_empty, then occupancy frames stop while breathing/phase frames continue.
  {
    Config cfg;
    cfg.leave_delay_s = 10.0f;
    Mr60bha2Processor proc(cfg);
    for (int s = 0; s <= 12; ++s) {
      feed_frame(proc, distance_frame(0, 0.0f), static_cast<double>(s));
      proc.evaluate(static_cast<double>(s));
    }
    auto out = proc.evaluate(12.0);
    CHECK(out.in_bed_valid && !out.in_bed && out.status == VitalStatus::BED_EMPTY);

    // Occupancy frames stop while phase frames continue for 20 s -> must invalidate BED_EMPTY.
    for (int s = 13; s <= 33; ++s) {
      feed_frame(proc, phase_frame(0.1f, 0.0f, 0.0f), static_cast<double>(s));
      out = proc.evaluate(static_cast<double>(s));
    }
    CHECK(!out.in_bed_valid);
    CHECK(out.status == VitalStatus::UNUSABLE);
  }

  // 3) Full UART timeout must also invalidate cached occupancy if only breath frames return later.
  {
    Mr60bha2Processor proc;
    feed_frame(proc, distance_frame(1, 70.0f), 1.0);
    feed_frame(proc, breath_frame(32.0f), 1.0);
    auto out = proc.evaluate(2.0);
    CHECK(out.in_bed_valid && out.in_bed);
    out = proc.evaluate(20.0);
    CHECK(!out.in_bed_valid && out.status == VitalStatus::UNUSABLE);
    feed_frame(proc, breath_frame(32.0f), 21.0);
    out = proc.evaluate(21.5);
    CHECK(!out.in_bed_valid && out.status == VitalStatus::UNUSABLE);
  }
}

void test_missing_breathing_frames_report_unusable() {
  Mr60bha2Processor proc;
  feed_frame(proc, distance_frame(1, 70.0f), 1.0);
  feed_frame(proc, breath_frame(32.0f), 1.0);
  auto out = proc.evaluate(1.5);
  CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);

  // 39 seconds of distance-only frames (no breathing frames): must report UNUSABLE, never NO_MOTION!
  for (int s = 2; s <= 40; ++s) {
    feed_frame(proc, distance_frame(1, 70.0f), static_cast<double>(s));
    out = proc.evaluate(static_cast<double>(s));
  }
  CHECK(out.in_bed_valid && out.in_bed);
  CHECK(out.status == VitalStatus::UNUSABLE);
  CHECK(std::isnan(out.breath_rate));
  CHECK(std::isnan(out.heart_rate));

  // Implausibly high raw breathing rate (> 95/min) must also report UNUSABLE, never NO_MOTION.
  feed_frame(proc, distance_frame(1, 70.0f), 42.0);
  feed_frame(proc, breath_frame(120.0f), 42.0);
  out = proc.evaluate(42.5);
  CHECK(out.status == VitalStatus::UNUSABLE);

  // Following a gap, low readings cannot requalify the raw stream.
  feed_frame(proc, distance_frame(1, 70.0f), 44.0);
  feed_frame(proc, breath_frame(1.0f), 44.0);
  out = proc.evaluate(44.5);
  CHECK(out.status == VitalStatus::UNUSABLE);
  CHECK(std::isnan(out.breath_rate));

  // wrap_pi must terminate in O(1) even on extreme finite floats.
  const float wrapped = wrap_pi(1e30f);
  CHECK(std::isfinite(wrapped) && std::fabs(wrapped) <= kPi + 1e-4f);
}

void test_pending_empty_bed_suppresses_no_motion_and_clears_breathing_evidence() {
  // 1) Raw fallback: child lifted out without motion -> fresh no-target distance + 0.0 rate
  //    must NEVER produce NO_MOTION during the 60 s leave_delay_s debounce.
  {
    Config cfg;
    cfg.leave_delay_s = 60.0f;
    Mr60bha2Processor proc(cfg);
    feed_frame(proc, distance_frame(1, 70.0f), 1.0);
    feed_frame(proc, breath_frame(32.0f), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);

    // 30 s of no-target + zero rate during the 60 s debounce -> must stay UNUSABLE (never NO_MOTION).
    for (int s = 2; s <= 32; ++s) {
      feed_frame(proc, distance_frame(0, 0.0f), static_cast<double>(s));
      feed_frame(proc, breath_frame(0.0f), static_cast<double>(s));
      out = proc.evaluate(static_cast<double>(s));
      CHECK(out.status != VitalStatus::NO_MOTION);
      CHECK(out.status == VitalStatus::UNUSABLE);
    }

    // Occupancy returns with 0.0 rate (no fresh breathing yet) -> must remain UNUSABLE until breathing returns!
    feed_frame(proc, distance_frame(1, 70.0f), 33.0);
    feed_frame(proc, breath_frame(0.0f), 33.0);
    out = proc.evaluate(33.5);
    CHECK(out.in_bed_valid && out.in_bed);
    CHECK(out.status == VitalStatus::UNUSABLE);

    // Once real breathing is re-established, a genuine subsequent pause while steadily occupied reports NO_MOTION.
    feed_frame(proc, distance_frame(1, 70.0f), 35.0);
    feed_frame(proc, breath_frame(32.0f), 35.0);
    out = proc.evaluate(35.5);
    CHECK(out.status == VitalStatus::PERIODIC);
    feed_frame(proc, distance_frame(1, 70.0f), 37.0);
    feed_frame(proc, breath_frame(0.0f), 37.0);
    out = proc.evaluate(37.5);
    CHECK(out.status == VitalStatus::NO_MOTION);
  }

  // 2) Phase DSP: periodic breathing -> pending leave with flat phase -> return with flat phase stays UNUSABLE.
  {
    Config cfg;
    cfg.profile = Profile::ADULT;
    cfg.leave_delay_s = 60.0f;
    Mr60bha2Processor proc(cfg);
    const float f_breath = 16.0f / 60.0f;
    for (int i = 0; i <= 120; ++i) {
      const double t = i * 0.1;
      if (i % 5 == 0) feed_frame(proc, distance_frame(1, 70.0f), t);
      feed_frame(proc, phase_frame(1.0f * std::sin(kTwoPi * f_breath * static_cast<float>(t)), 0.0f, 0.0f), t);
    }
    auto out = proc.evaluate(12.0);
    CHECK(out.status == VitalStatus::PERIODIC);

    // Child leaves crib: no-target + flat phase for 10 s -> must be UNUSABLE (never NO_MOTION).
    for (int i = 121; i <= 220; ++i) {
      const double t = i * 0.1;
      if (i % 5 == 0) feed_frame(proc, distance_frame(0, 0.0f), t);
      feed_frame(proc, phase_frame(0.2f, 0.0f, 0.0f), t);
      if (i % 10 == 0) {
        out = proc.evaluate(t);
        CHECK(out.status == VitalStatus::UNUSABLE);
      }
    }

    // Target returns with flat phase (no breathing established yet) -> must stay UNUSABLE!
    for (int i = 221; i <= 290; ++i) {
      const double t = i * 0.1;
      if (i % 5 == 0) feed_frame(proc, distance_frame(1, 70.0f), t);
      feed_frame(proc, phase_frame(0.2f, 0.0f, 0.0f), t);
    }
    out = proc.evaluate(29.0);
    CHECK(out.in_bed_valid && out.in_bed);
    CHECK(out.status == VitalStatus::UNUSABLE);
  }
}

void test_raw_fallback_requires_new_breathing_after_gross_motion() {
  Mr60bha2Processor proc;
  // Pre-movement breathing at 1.9 s establishes PERIODIC.
  feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), 1.9);
  feed_frame(proc, breath_frame(32.0f), 1.9);
  auto out = proc.evaluate(1.9);
  CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);

  // Doppler movement at 2.0 s clears breathing evidence and cached raw rate.
  feed_frame(proc, targets_frame({{0.0f, 0.60f, 3, 1}}), 2.0);
  out = proc.evaluate(2.5);
  CHECK(out.status == VitalStatus::GROSS_MOTION);

  // Even a lingering raw rate arriving during the 4 s motion hold (t=3.0 s) must NOT re-arm breathing.
  feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), 3.0);
  feed_frame(proc, breath_frame(32.0f), 3.0);

  // After the 4 s hold expires (t=7..17 s) with no post-motion breathing frames, status must stay UNUSABLE.
  for (int s = 7; s <= 17; ++s) {
    feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), static_cast<double>(s));
    out = proc.evaluate(static_cast<double>(s));
    CHECK(out.status == VitalStatus::UNUSABLE);
  }

  // Fresh zero-rate frames from 18 s onward must NEVER report NO_MOTION without new post-motion breathing.
  for (int s = 18; s <= 36; ++s) {
    feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), static_cast<double>(s));
    feed_frame(proc, breath_frame(0.0f), static_cast<double>(s));
    out = proc.evaluate(static_cast<double>(s));
    CHECK(out.status == VitalStatus::UNUSABLE);
  }

  // Once a genuinely new post-motion breathing frame arrives, PERIODIC and later NO_MOTION work again.
  feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), 38.0);
  feed_frame(proc, breath_frame(34.0f), 38.0);
  out = proc.evaluate(38.5);
  CHECK(out.status == VitalStatus::PERIODIC);

  feed_frame(proc, targets_frame({{0.0f, 0.60f, 0, 1}}), 40.0);
  feed_frame(proc, breath_frame(0.0f), 40.0);
  out = proc.evaluate(40.5);
  CHECK(out.status == VitalStatus::NO_MOTION);
}

void test_distance_meters_legacy_4byte_alt_position_and_diagnostics() {
  // 1) 0x0A16 in metres (< 10.0) and legacy 4-byte float payload (v1.6.4).
  {
    Mr60bha2Processor proc;
    feed_frame(proc, distance_frame(1, 0.72f), 1.0);  // 0.72 m -> 72.0 cm
    feed_frame(proc, breath_frame(34.0f), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);
    CHECK(std::fabs(out.distance_cm - 72.0f) < 0.1f);

    // Legacy 4-byte float in metres (0.68 m -> 68.0 cm).
    std::vector<uint8_t> legacy_m;
    append_f32_le(legacy_m, 0.68f);
    feed_frame(proc, make_frame(FRAME_DISTANCE, legacy_m), 2.0);
    out = proc.evaluate(2.5);
    CHECK(out.in_bed_valid && out.in_bed);
    CHECK(std::fabs(out.distance_cm - 68.0f) < 0.1f);

    // Legacy 4-byte float in cm (75.0 cm).
    std::vector<uint8_t> legacy_cm;
    append_f32_le(legacy_cm, 75.0f);
    feed_frame(proc, make_frame(FRAME_DISTANCE, legacy_cm), 3.0);
    out = proc.evaluate(3.5);
    CHECK(std::fabs(out.distance_cm - 75.0f) < 0.1f);

    // 4-byte integer flag {1,0,0,0} must NOT be misparsed as a subnormal float distance.
    std::vector<uint8_t> bad_flag;
    append_u32_le(bad_flag, 1U);
    feed_frame(proc, make_frame(FRAME_DISTANCE, bad_flag), 4.0);
    out = proc.evaluate(4.5);
    CHECK(!out.in_bed_valid && out.invalid_frames == 1);
    CHECK(std::isnan(out.distance_cm));
  }

  // 2) 0x0A04 all-zero empty slots are skipped; 0x0A17 fallback respects 2D crib zone.
  {
    Config cfg;
    cfg.leave_delay_s = 10.0f;
    Mr60bha2Processor proc(cfg);
    // 0x0A04 with 1 empty (0,0) slot should count 0 active targets.
    feed_frame(proc, targets_frame({{0.0f, 0.0f, 0, 0}}), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.target_count == 0 && out.targets_in_bed == 0);

    // 0x0A17 inside crib (x=0.10 m, y=0.65 m) -> occupied fallback when 0x0A04 has 0 targets & 0x0A16 absent.
    std::vector<uint8_t> alt_in;
    append_f32_le(alt_in, 0.10f);
    append_f32_le(alt_in, 0.65f);
    feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt_in), 2.0);
    feed_frame(proc, breath_frame(36.0f), 2.0);
    out = proc.evaluate(2.5);
    CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);
    CHECK(std::fabs(out.distance_cm - std::sqrt(10.0f * 10.0f + 65.0f * 65.0f)) < 0.2f);

    // 0x0A17 outside crib (parent at x=1.20 m, y=0.80 m) -> leaves bed after leave_delay_s.
    std::vector<uint8_t> alt_out;
    append_f32_le(alt_out, 1.20f);
    append_f32_le(alt_out, 0.80f);
    for (int s = 3; s <= 15; ++s) {
      feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt_out), static_cast<double>(s));
      out = proc.evaluate(static_cast<double>(s));
    }
    CHECK(out.in_bed_valid && !out.in_bed && out.status == VitalStatus::BED_EMPTY);
  }

  // 3) Phase arrival rate (Hz), 0x0A29 status code, 0xFFFF firmware version, and >128-byte 0x0A08 drain.
  {
    Mr60bha2Processor proc;
    // 10 Hz phase frames for 3 seconds (31 frames from 0.0 to 3.0 s).
    for (int i = 0; i <= 30; ++i) {
      feed_frame(proc, phase_frame(0.1f * std::sin(static_cast<float>(i)), 0.0f, 0.0f), i * 0.1);
    }
    feed_frame(proc, make_frame(FRAME_STATUS_CODE, {0x02, 0x00}), 3.0);
    feed_frame(proc, make_frame(FRAME_FIRMWARE, {0x01, 0x01, 0x06, 0x0C}), 3.0);  // 1.6.12
    // Large 196-byte 0x0A08 point-cloud payload (12 targets) must parse with 0 checksum errors.
    std::vector<uint8_t> big_pc;
    append_u32_le(big_pc, 12U);
    for (int i = 0; i < 12; ++i) {
      append_f32_le(big_pc, 0.5f);
      append_f32_le(big_pc, 1.0f);
      append_u32_le(big_pc, 0U);
      append_u32_le(big_pc, 1U);
    }
    feed_frame(proc, make_frame(FRAME_POINT_CLOUD, big_pc), 3.0);
    auto out = proc.evaluate(3.0);
    CHECK(std::fabs(out.phase_rate_hz - 10.0f) < 0.2f);
    CHECK(out.phase_frames_ok == 31);
    CHECK(out.checksum_errors == 0);
    CHECK(out.has_status_code && out.status_code == 2);
    CHECK(out.has_firmware && out.fw_major == 1 && out.fw_sub == 6 && out.fw_modified == 12);

    // After UART timeout, phase_rate_hz resets to 0.
    out = proc.evaluate(20.0);
    CHECK(out.phase_rate_hz == 0.0f);
  }
}

void test_false_positive_header_recovers_embedded_and_trailing_frames_and_edge_guards() {
  // 1) A false-positive 8-byte header (valid 8-bit header checksum!) claiming 23-byte payload,
  //    whose payload actually contains a complete 13-byte valid firmware frame (0xFFFF) followed
  //    immediately by the first 10 bytes of a breath-rate frame (0x0A14, 34.0f -> br[10]=0x08),
  //    then the remaining 2 bytes. When the fake header's payload checksum fails (0x00 != 0x08),
  //    BOTH real frames must be recovered losslessly!
  {
    Mr60bha2Processor proc;
    std::vector<uint8_t> fake_hdr = {FRAME_SOF, 0x00, 0x01, 0x00, 0x17, 0x0A, 0x14};
    fake_hdr.push_back(calc_checksum(fake_hdr.data(), 7));

    const auto fw = make_frame(FRAME_FIRMWARE, {0x01, 0x01, 0x06, 0x0C});  // 13 bytes
    const auto br = breath_frame(34.0f);                                    // 13 bytes

    std::vector<uint8_t> stream = fake_hdr;
    stream.insert(stream.end(), fw.begin(), fw.end());
    stream.insert(stream.end(), br.begin(), br.end());

    // Ensure the fake payload checksum byte happens to fail (it's br[7], a valid header checksum
    // of br, which does not match ~XOR(fw + br[0..7])).
    for (uint8_t b : stream) {
      proc.feed(b, 1.0);
    }
    feed_frame(proc, distance_frame(1, 0.70f), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.checksum_errors >= 1);
    CHECK(out.has_firmware && out.fw_major == 1 && out.fw_sub == 6 && out.fw_modified == 12);
    CHECK(out.status == VitalStatus::PERIODIC);
    CHECK(std::fabs(out.breath_rate - 34.0f) < 0.1f);
  }

  // 2) INT32_MIN Doppler (no signed overflow UB), huge 1e30 ghost target filtered, NaN timestamp fail-closed.
  {
    Mr60bha2Processor proc;
    feed_frame(proc, targets_frame({{1e30f, 0.0f, 0, 1}, {0.0f, 0.65f, INT32_MIN, 2}}), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(!out.in_bed_valid && out.invalid_frames == 1);
    feed_frame(proc, targets_frame({{0.0f, 0.65f, INT32_MIN, 2}}), 2.0);
    out = proc.evaluate(2.5);
    CHECK(out.target_count == 1);
    CHECK(out.targets_in_bed == 1);
    CHECK(std::isfinite(out.distance_cm));
    CHECK(out.status == VitalStatus::GROSS_MOTION);

    // Non-finite timestamps must fail closed to UNUSABLE.
    out = proc.evaluate(NAN);
    CHECK(out.status == VitalStatus::UNUSABLE);
    CHECK(!out.in_bed_valid);
  }

  // 3) Large 0x0A17 alternate-position movement (>12 cm in <=2 s) must trigger gross_motion and
  //    clear pre-movement breathing evidence so subsequent 0.0 breath never triggers false no_motion.
  {
    Mr60bha2Processor proc;
    std::vector<uint8_t> alt1;
    append_f32_le(alt1, 0.0f);
    append_f32_le(alt1, 0.65f);
    feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt1), 1.0);
    feed_frame(proc, breath_frame(34.0f), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.status == VitalStatus::PERIODIC);

    std::vector<uint8_t> alt2;
    append_f32_le(alt2, 0.0f);
    append_f32_le(alt2, 0.95f);  // +30 cm jump
    feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt2), 2.0);
    feed_frame(proc, breath_frame(0.0f), 2.0);
    out = proc.evaluate(2.5);
    CHECK(out.status == VitalStatus::GROSS_MOTION);
    CHECK(out.motion);

    // After motion hold expires, 0.0 breath must stay UNUSABLE until fresh breathing is seen.
    feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt2), 7.0);
    feed_frame(proc, breath_frame(0.0f), 7.0);
    out = proc.evaluate(7.5);
    CHECK(out.status == VitalStatus::UNUSABLE);
  }
}

void test_corner_mount_rotated_crib_zone() {
  // 1) Left-corner mount (+35 deg clockwise into a 60x120 cm crib at 60 cm elevation):
  //    Crib zone X=[0, 75] cm, Y=[20, 135] cm.
  {
    Mr60bha2Processor proc;
    proc.config().leave_delay_s = 10.0f;
    proc.set_bed_zone(0.0f, 75.0f, 20.0f, 135.0f);
    proc.set_bed_yaw_deg(35.0f);

    // Parent 15 cm outside the left crib rail at crib (-15, 60) -> sensor (-0.467, +0.406) m.
    // Baby straight ahead along sensor boresight at sensor (0.00, 0.90) m -> crib (+51.6, +73.7) cm.
    feed_frame(proc, targets_frame({{-0.467f, 0.406f, 0, 1}, {0.00f, 0.90f, 0, 2}}), 1.0);
    feed_frame(proc, breath_frame(38.0f), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.target_count == 2);
    CHECK(out.targets_in_bed == 1);
    CHECK(out.in_bed_valid && out.in_bed);
    CHECK(out.status == VitalStatus::UNUSABLE);
    CHECK(std::fabs(out.distance_cm - 90.0f) < 1.0f);

    // Only parent remains beside the crib -> targets_in_bed == 0 -> pending UNUSABLE -> BED_EMPTY.
    feed_frame(proc, targets_frame({{-0.467f, 0.406f, 0, 1}}), 3.0);
    feed_frame(proc, breath_frame(16.0f), 3.0);
    out = proc.evaluate(3.5);
    CHECK(out.target_count == 1);
    CHECK(out.targets_in_bed == 0);
    CHECK(out.status == VitalStatus::UNUSABLE);

    feed_frame(proc, targets_frame({{-0.467f, 0.406f, 0, 1}}), 9.0);
    feed_frame(proc, targets_frame({{-0.467f, 0.406f, 0, 1}}), 14.0);
    out = proc.evaluate(14.5);
    CHECK(out.in_bed_valid && !out.in_bed);
    CHECK(out.status == VitalStatus::BED_EMPTY);

    // 0x0A17 fallback respects rotated crib zone: far crib corner (5, 115) cm -> sensor (-0.619, 0.971) m.
    std::vector<uint8_t> alt_baby;
    append_f32_le(alt_baby, -0.619f);
    append_f32_le(alt_baby, 0.971f);
    feed_frame(proc, targets_frame({}), 15.0);
    feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt_baby), 15.0);
    feed_frame(proc, breath_frame(36.0f), 15.0);
    proc.evaluate(15.5);
    feed_frame(proc, targets_frame({}), 26.0);
    feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt_baby), 26.0);
    feed_frame(proc, breath_frame(36.0f), 26.0);
    out = proc.evaluate(26.5);
    CHECK(out.in_bed_valid && out.in_bed);
    CHECK(out.status == VitalStatus::PERIODIC);
  }

  // 2) Symmetric right-corner mount (-35 deg counter-clockwise into crib, X=[-75, 0], Y=[20, 135]).
  {
    Mr60bha2Processor proc;
    proc.set_bed_zone(-75.0f, 0.0f, 20.0f, 135.0f);
    proc.set_bed_yaw_deg(-35.0f);

    // Parent at crib (+15, 60) -> sensor (+0.467, +0.406) m -> rejected.
    // Baby on boresight at sensor (0.00, 0.90) m -> crib (-51.6, +73.7) cm -> accepted.
    feed_frame(proc, targets_frame({{0.467f, 0.406f, 0, 1}, {0.00f, 0.90f, 0, 2}}), 1.0);
    feed_frame(proc, breath_frame(36.0f), 1.0);
    auto out = proc.evaluate(1.5);
    CHECK(out.target_count == 2);
    CHECK(out.targets_in_bed == 1);
    CHECK(out.in_bed_valid && out.in_bed);

    // Non-finite yaw must fail closed (targets_in_bed == 0).
    proc.set_bed_yaw_deg(NAN);
    feed_frame(proc, targets_frame({{0.00f, 0.90f, 0, 2}}), 2.0);
    out = proc.evaluate(2.5);
    CHECK(out.targets_in_bed == 0);
  }
}


// Fixed signal traces, not estimates of clinical sensitivity or specificity.
void test_phase_rejection_and_recovery() {
  for (int hz : {3, 5, 10, 25}) {
    for (double burst : {0.0, 0.3, 0.5}) {
      Mr60bha2Processor proc;
      for (int i = 0; i <= 12 * hz; ++i) {
        const double t = static_cast<double>(i) / hz;
        const double stamp = burst > 0 ? std::ceil(t / burst) * burst : t;
        feed_frame(proc, distance_frame(1, 70), stamp);
        feed_frame(proc, phase_frame(0.6f * std::sin(kTwoPi * 1.3f * static_cast<float>(t)), 0, 0), stamp);
      }
      const auto o = proc.evaluate(12);
      CHECK(o.in_bed_valid && o.in_bed && o.phase_dsp_active);
      if (hz >= 10 && burst == 0) {
        CHECK(o.status == VitalStatus::PERIODIC && std::fabs(o.breath_rate - 78) < 1);
      } else {
        CHECK(o.status == VitalStatus::UNUSABLE && std::isnan(o.breath_rate));
      }
      CHECK(std::isnan(o.heart_rate));
      // The exact same tone must recover after a clean acquisition window.
      for (int i = 121; i <= 240; ++i) {
        const double t = i / 10.0;
        if (i % 10 == 0) feed_frame(proc, distance_frame(1,70), t);
        feed_frame(proc, phase_frame(0.6f * std::sin(kTwoPi * 1.3f * static_cast<float>(t)), 0, 0), t);
      }
      const auto clean = proc.evaluate(24);
      CHECK(clean.status == VitalStatus::PERIODIC && std::fabs(clean.breath_rate - 78) < 1);
      CHECK(std::isnan(clean.heart_rate));
    }
  }
  for (int rate : {60, 76, 80, 82, 84, 85, 90, 92, 94, 96, 144}) {
    Mr60bha2Processor proc;
    for (int i = 0; i <= 300; ++i) {
      const double t = i / 10.0;
      const float b = i < 140 ? 0.6f * std::sin(kTwoPi * 0.7f * static_cast<float>(t)) : 0;
      const float h = 0.15f * std::sin(kTwoPi * rate / 60 * static_cast<float>(t));
      feed_frame(proc, distance_frame(1, 70), t);
      feed_frame(proc, phase_frame(b+h, b, h), t);
      if (i == 120) CHECK(proc.evaluate(t).status == VitalStatus::PERIODIC);
      else if (i % 20 == 0 && i < 300) proc.evaluate(t);
    }
    const auto o = proc.evaluate(30);
    CHECK(o.in_bed_valid && o.in_bed && o.phase_dsp_active);
    // A tone inside or at the edge of the breathing band stays undecided. One
    // clearly above it is a heartbeat and no sign of breathing.
    CHECK(o.status == (rate == 144 ? VitalStatus::NO_MOTION : VitalStatus::UNUSABLE));
    CHECK(std::isnan(o.heart_rate));
  }
}

void test_noise_with_fresh_position_and_tone_control() {
  const auto present = distance_frame(1, 70);
  const auto run = [&](uint32_t &seed, bool colored, bool with_tone) {
    Mr60bha2Processor proc;
    float last = 0;
    for (int i = 0; i <= 120; ++i) {
      const double t = i / 10.0;
      // A single range at each end of 12 s would expire at 10 s and
      // erase all phase evidence before the spectral test could run.
      if (i % 10 == 0) feed_frame(proc, present, t);
      seed = 1664525u * seed + 1013904223u;
      const float noise = static_cast<float>(0.4 * (seed / 2147483648.0 - 1));
      last = colored ? 0.65f * last + 0.35f * noise : noise;
      const float x = with_tone ? 0.6f * std::sin(kTwoPi * 0.7f * static_cast<float>(t)) + 0.15f * last : last;
      feed_frame(proc, phase_frame(x,0,0), t);
    }
    const auto out = proc.evaluate(12);
    CHECK(proc.phase_sample_count() == 121 && out.phase_frames_ok == 121);
    CHECK(out.in_bed_valid && out.in_bed && out.phase_dsp_active && out.phase_rate_hz == 10);
    return out;
  };
  for (bool colored : {false, true}) {
    uint32_t control_seed = 17;
    const auto tone = run(control_seed, colored, true);
    CHECK(tone.status == VitalStatus::PERIODIC && std::fabs(tone.breath_rate - 42) < 1);
    uint32_t seed = 17;  // Preserve the complete sequence of 1,000 trials per noise type.
    for (int trial = 0; trial < 1000; ++trial) {
      const auto out = run(seed, colored, false);
      CHECK(out.status == VitalStatus::UNUSABLE && std::strcmp(out.quality, "low_confidence") == 0);
      CHECK(std::isnan(out.breath_rate) && std::isnan(out.heart_rate));
    }
  }
}

void test_evidence_epochs() {
  for (int mode : {0, 1, 2, 3}) {
    Mr60bha2Processor proc;
    if (mode == 3) feed_frame(proc, targets_frame({{0,0.70f,4,1}}), 0);
    for (int i = 0; i <= 300; ++i) {
      const double t = i / 10.0;
      const float wave = std::sin(kTwoPi * 0.7f * static_cast<float>(t));
      float total = 0.6f * wave;
      if (mode == 3 && i >= 40) total = 0;
      if (mode == 0 && i > 120) total = 0;
      if (mode == 1 && i > 120) total = 0.07f * wave;
      if (mode == 2 && i > 120) total = 0.1f * wave + 0.4f * std::sin(kTwoPi * 0.15f * static_cast<float>(t));
      feed_frame(proc, distance_frame(1,70), t);
      if (mode != 0 || i <= 200) feed_frame(proc, phase_frame(total,0,0), t);
      if (mode == 0 && i == 160) feed_frame(proc, breath_frame(37), t);
      if (i % 20 == 0) {
        const auto o = proc.evaluate(t);
        if (mode != 3 && i == 120) CHECK(o.status == VitalStatus::PERIODIC);
        if (mode == 0 && i == 200) CHECK(o.status == VitalStatus::NO_MOTION);
        if ((mode == 3 && i > 40) || i >= 260) CHECK(o.status == VitalStatus::UNUSABLE);
      }
    }
  }
}

void test_weak_signal_is_not_quiet() {
  // Earlier versions confused weak signals with flat input at t=18, or
  // briefly restored the old rate at t=20 for a drop to 0.06 rad.
  // With no new qualified cycles, losing a weak signal must not re-arm silence.
  for (int mode : {0, 1, 2, 3, 4, 5, 6}) {
    Mr60bha2Processor proc;
    const float weak[] = {0, 0.04f, 0.001f, 0.001f, 0, 0.06f, 0.06f};
    for (int i = 0; i <= 600; ++i) {
      const double t = i / 10.0;
      const float wave = static_cast<float>(std::sin(kTwoPi * 0.5 * t));
      const float amp = i < 140 ? 0.6f : i >= 540 ? 0.0f : weak[mode];
      const float b = amp * wave;
      float total = (mode == 3 && i >= 140) ? 0.0f : b;
      if (mode == 4 && i >= 140 && i < 540) total = (i % 2 == 0) ? 0.008f : -0.008f;
      if (mode == 6 && i < 540) total += 0.08f * std::sin(kTwoPi * 2.0f * static_cast<float>(t));
      feed_frame(proc, distance_frame(1,70), t);
      feed_frame(proc, phase_frame(total, mode == 4 || mode == 6 ? 0.0f : b, 0), t);
      if (i % 20 != 0) continue;
      const auto out = proc.evaluate(t);
      if (i == 120) {
        CHECK(out.status == VitalStatus::PERIODIC);
        CHECK(std::fabs(out.breath_fine_hz - 0.5f) < 0.01f);
        CHECK(out.phase_start_s == 0 && out.phase_end_s == t);
      }
      if (i < 180) continue;
      // Mode 4 alternates from sample to sample: that is noise, not weak breathing.
      const bool quiet = mode == 0 || (mode == 4 && i >= 200);
      CHECK(out.status == (quiet ? VitalStatus::NO_MOTION : VitalStatus::UNUSABLE));
      CHECK(std::isnan(out.breath_fine_hz) && !out.from_breath_channel);
      CHECK(std::isnan(out.phase_start_s) && std::isnan(out.phase_end_s));
    }
  }
}

// Breathing that drops to `after` rad at `stop`, seen every 2 s from `offset` on.
struct StopResult {
  bool warmed = false;
  double first_no_motion_s = NAN;
  int no_motion = 0;
};

StopResult run_stop(Profile profile, float hz, float after, double stop, int offset, float noise, float heart,
                    bool breath_channel, uint32_t &seed) {
  Config cfg;
  cfg.profile = profile;
  Mr60bha2Processor proc(cfg);
  StopResult result;
  const float heart_hz = profile == Profile::INFANT ? 2.2f : 1.2f;
  const float held = 0.6f * std::sin(kTwoPi * hz * static_cast<float>(stop));
  for (int i = 0; i <= 500; ++i) {
    const double t = i / 10.0;
    const float wave = std::sin(kTwoPi * hz * static_cast<float>(t));
    const float b = t < stop ? 0.6f * wave : held + after * wave;
    const float h = heart * std::sin(kTwoPi * heart_hz * static_cast<float>(t));
    float sum = 0;
    for (int k = 0; k < 12; ++k) {
      seed = 1664525u * seed + 1013904223u;
      sum += static_cast<float>(seed / 2147483648.0 - 1);
    }
    if (i % 5 == 0) feed_frame(proc, distance_frame(1, 70), t);
    feed_frame(proc, phase_frame(b + h + noise * sum / 2, breath_channel ? b : 0, breath_channel ? h : 0), t);
    if (i % 20 != offset) continue;
    const auto out = proc.evaluate(t);
    if (t < stop) {
      result.warmed |= out.status == VitalStatus::PERIODIC;
      CHECK(out.status != VitalStatus::NO_MOTION);
    } else if (out.status == VitalStatus::NO_MOTION) {
      if (!result.no_motion++) result.first_no_motion_s = t - stop;
    }
  }
  return result;
}

void test_stop_is_reported_at_every_phase() {
  // The end of breathing, the evaluation and the breathing phase never line
  // up. Noise and a heartbeat remain after a real stop.
  uint32_t seed = 17;
  for (Profile profile : {Profile::INFANT, Profile::ADULT}) {
    const float hz = profile == Profile::INFANT ? 0.7f : 0.3f;
    for (const auto &rest : {std::pair<float, float>{0, 0}, {0.004f, 0}, {0.01f, 0}, {0.02f, 0},
                             {0, 0.01f}, {0, 0.03f}, {0.01f, 0.03f}}) {
      for (int trial = 0; trial < 40; ++trial) {
        const auto r = run_stop(profile, hz, 0, 20 + trial * 0.137, trial % 20, rest.first, rest.second,
                                trial % 3 == 0, seed);
        CHECK(r.warmed);
        CHECK(r.first_no_motion_s <= (profile == Profile::INFANT ? 9.0 : 13.0));
      }
    }
  }
}

void test_shallow_breathing_is_never_a_stop() {
  uint32_t seed = 17;
  for (Profile profile : {Profile::INFANT, Profile::ADULT}) {
    for (float after : {0.03f, 0.05f, 0.07f, 0.1f}) {
      for (float noise : {0.0f, 0.01f, 0.02f}) {
        for (int trial = 0; trial < 12; ++trial) {
          const float hz = profile == Profile::INFANT ? 0.4f + trial * 0.08f : 0.25f + trial * 0.025f;
          const auto r = run_stop(profile, hz, after, 20 + trial * 0.37, trial % 20, noise,
                                  trial % 2 ? 0.03f : 0.0f, trial % 3 == 0, seed);
          CHECK(r.warmed && r.no_motion == 0);
        }
      }
    }
  }
}

void test_range_confirms_every_corner_of_the_zone() {
  Config narrow;
  narrow.bed_distance_max_cm = 110;
  const auto breathe = [](Mr60bha2Processor &proc, float x, float y, float range, bool alt) {
    for (int i = 0; i <= 200; ++i) {
      const double t = i / 10.0;
      if (i % 5 == 0) {
        if (alt) {
          std::vector<uint8_t> xy;
          append_f32_le(xy, x);
          append_f32_le(xy, y);
          feed_frame(proc, make_frame(FRAME_ALT_POSITION, xy), t);
        } else {
          feed_frame(proc, targets_frame({{x, y, 0, 1}}), t);
        }
        feed_frame(proc, distance_frame(1, range), t);
      }
      feed_frame(proc, phase_frame(0.6f * std::sin(kTwoPi * 0.7f * static_cast<float>(t)), 0, 0), t);
    }
    return proc.evaluate(20);
  };
  for (const auto &cfg : {Config{}, narrow}) {
    for (bool alt : {false, true}) {
      for (float x : {-0.44f, 0.44f}) {
        Mr60bha2Processor proc(cfg);
        const auto out = breathe(proc, x, 1.19f, 100 * std::hypot(x, 1.19f), alt);
        CHECK(out.in_bed_valid && out.in_bed && out.status == VitalStatus::PERIODIC);
      }
      // A range that belongs to something else still contradicts the point.
      Mr60bha2Processor proc(cfg);
      const auto out = breathe(proc, 0.44f, 1.19f, 145, alt);
      CHECK(!out.in_bed_valid && std::strcmp(out.quality, "position_conflict") == 0);
    }
  }
}

void test_malformed_position_expires_with_its_stream() {
  Mr60bha2Processor proc;
  std::vector<uint8_t> bad;
  append_f32_le(bad, NAN);
  append_f32_le(bad, 0.7f);
  for (int i = 0; i <= 600; ++i) {
    const double t = i / 10.0;
    if (i % 5 == 0) feed_frame(proc, distance_frame(1, 70), t);
    // This stream never speaks again, so no valid packet can clear the fault.
    if (i == 200) feed_frame(proc, make_frame(FRAME_ALT_POSITION, bad), t);
    feed_frame(proc, phase_frame(i < 200 ? 0.6f * std::sin(kTwoPi * 0.7f * static_cast<float>(t)) : 0, 0, 0), t);
    if (i % 20 != 0) continue;
    const auto out = proc.evaluate(t);
    if (i == 180) CHECK(out.status == VitalStatus::PERIODIC);
    if (i >= 200 && i <= 300) CHECK(!out.in_bed_valid && std::strcmp(out.quality, "invalid_frame") == 0);
    if (i >= 440) CHECK(out.in_bed_valid && out.in_bed && std::strcmp(out.quality, "invalid_frame") != 0);
    // The breathing seen before the fault is no evidence afterwards.
    if (i >= 200) CHECK(out.status == VitalStatus::UNUSABLE);
  }
}

void test_recent_amplitude_fit() {
  // Partial cycles need an offset fit, including when a channel has a DC bias.
  for (const auto profile : {Profile::INFANT, Profile::ADULT}) {
    Mr60bha2Processor proc;
    proc.set_profile(profile);
    const double hz = profile == Profile::INFANT ? 0.37 : 0.24;
    for (int i = 0; i <= 120; ++i) {
      const double t = i/10.0;
      const float b = static_cast<float>(1.2 + 0.09 * std::sin(kTwoPi * hz * t + 0.7));
      if (i % 10 == 0) feed_frame(proc, distance_frame(1,70), t);
      feed_frame(proc, phase_frame(0, b, 0), t);
    }
    const auto out = proc.evaluate(12);
    CHECK(out.status == VitalStatus::PERIODIC && out.from_breath_channel);
    CHECK(std::fabs(out.breath_fine_hz - hz) < 0.01);
  }
}

void test_diagnostic_snapshot_validity() {
  Mr60bha2Processor ready;
  for (int i = 0; i <= 120; ++i) {
    const double t = i/10.0;
    const float b = static_cast<float>(0.6 * std::sin(kTwoPi * 0.5 * t));
    if (i % 10 == 0) feed_frame(ready, distance_frame(1,70), t);
    feed_frame(ready, phase_frame(b,0,0), t);
  }
  const auto out = ready.evaluate(12);
  const double end = out.phase_end_s;
  CHECK(ready.phase_current(end,12));
  CHECK(!ready.phase_current(end,12.31));
  CHECK(!ready.phase_current(end,11.99));
  CHECK(!ready.phase_current(end,NAN));
  CHECK(!ready.phase_current(NAN,12));
  for (int mode : {0, 1, 2, 3, 4, 5, 6, 7}) {
    auto proc = ready;
    feed_frame(proc, phase_frame(0.18f,0,0), 12.1);
    CHECK(proc.phase_current(end,12.1));
    switch (mode) {
      case 0: proc.reset_tracking(); break;
      case 1: proc.set_profile(Profile::ADULT); break;
      case 2: feed_frame(proc, phase_frame(2.5f,0,0), 12.2); break;  // gross motion
      case 3: feed_frame(proc, phase_frame(0.4f,0,0), 12.3); break;  // timing fault
      case 4:
        feed_frame(proc, distance_frame(0,0), 12.2);
        feed_frame(proc, distance_frame(1,70), 12.3);
        break;
      case 5: feed_frame(proc, targets_frame({{0,1.1f,0,1}}),12.2); break;  // conflict
      case 6: feed_frame(proc, targets_frame({{0,0.7f,0,1},{0.1f,0.7f,0,2}}),12.2); break;
      case 7: CHECK(proc.evaluate(12.1).phase_end_s == 12.1); break;
    }
    CHECK(!proc.phase_current(end,12.3));
  }
  for (int i = 121; i <= 221; ++i) feed_frame(ready, phase_frame(0,0,0), i/10.0);
  CHECK(!ready.phase_current(end,22.1));  // phase is fresh, position is stale
}

void test_position_interruption_between_evaluations() {
  const auto absent = make_frame(FRAME_DISTANCE, {0});
  const auto present = distance_frame(1,70);
  const auto tone = [](double t) {
    return phase_frame(static_cast<float>(0.6 * std::sin(kTwoPi * 0.7 * t)), 0, 0);
  };
  for (int mode : {0, 1, 2, 3}) {
    Mr60bha2Processor proc;
    for (int i = 0; i <= 142; ++i) {
      const double t = i/10.0;
      feed_frame(proc, present, t);
      feed_frame(proc, tone(t), t);
      if (i == 140 && mode != 2) CHECK(proc.evaluate(t).status == VitalStatus::PERIODIC);
    }
    // A one-byte absence or an invalid position frame can be followed by a
    // valid range before evaluate() has a chance to observe the interruption.
    feed_frame(proc, mode == 3 ? distance_frame(1,NAN) : absent, 14.21);
    CHECK(proc.phase_sample_count() == 0);
    for (int i = 143; i <= 270; ++i) {
      const double t = i/10.0;
      feed_frame(proc, present, t);
      feed_frame(proc, mode == 1 ? phase_frame(0,0,0) : tone(t), t);
      if (i != 160 && i != 200 && i != 270) continue;
      const auto out = proc.evaluate(t);
      CHECK(out.in_bed && out.in_bed_valid);
      if (i == 160 || mode == 1) {
        CHECK(out.status == VitalStatus::UNUSABLE && std::isnan(out.breath_rate));
      } else if (i == 270) {
        CHECK(out.status == VitalStatus::PERIODIC && out.phase_start_s > 14.21);
      }
    }
  }

  Mr60bha2Processor raw;
  feed_frame(raw, present, 1);
  feed_frame(raw, breath_frame(38), 1);
  CHECK(raw.evaluate(1).status == VitalStatus::PERIODIC);
  feed_frame(raw, absent, 1.1);
  feed_frame(raw, present, 1.2);
  feed_frame(raw, breath_frame(0), 1.2);
  CHECK(raw.evaluate(1.2).status == VitalStatus::UNUSABLE);
}

void test_position_expiry_between_evaluations() {
  const auto present = distance_frame(1,70);
  const auto tone = [](double t) {
    return phase_frame(static_cast<float>(0.6 * std::sin(kTwoPi * 0.7 * t)), 0, 0);
  };
  // Continuous phase packets keep the UART alive, but cannot renew occupancy.
  // Include a break shorter than one sample, and an uninterrupted control
  // where another independent position stream remains valid.
  for (int mode : {0, 1, 2}) {
    Mr60bha2Processor proc;
    for (int i = 0; i <= 242; ++i) {
      const double t = i/10.0;
      if (i <= 142) feed_frame(proc, present, t);
      if (i == 200 && mode == 2) feed_frame(proc, targets_frame({{0,0.70f,0,1}}), t);
      feed_frame(proc, tone(t), t);
      if (i == 140 || i == 240) CHECK(proc.evaluate(t).status == VitalStatus::PERIODIC);
    }
    if (mode == 0) {
      for (int i = 243; i < 247; ++i) feed_frame(proc, tone(i/10.0), i/10.0);
      CHECK(!proc.phase_current(24,24.6));
    }
    feed_frame(proc, present, mode == 0 ? 24.7 : 24.21);
    if (mode == 2) {
      CHECK(proc.phase_sample_count() > 100 && proc.phase_current(24,24.21));
      continue;
    }
    CHECK(proc.phase_sample_count() == 0);
    for (int i = mode == 0 ? 247 : 243; i <= 380; ++i) {
      const double t = i/10.0;
      feed_frame(proc, present, t);
      feed_frame(proc, phase_frame(0,0,0), t);
      if (i % 20 == 0) {
        const auto out = proc.evaluate(t);
        CHECK(out.in_bed && out.status == VitalStatus::UNUSABLE && std::isnan(out.breath_rate));
      }
    }
  }

  // As an older outside track expires, the previously conflicting range
  // becomes the only remaining source without a new position packet.
  for (bool raw : {false,true}) {
    Mr60bha2Processor proc;
    feed_frame(proc, targets_frame({{1.1f,0.8f,0,1}}), 0);
    feed_frame(proc, present, 1);
    for (int i = 10; i <= 100; ++i) {
      const double t = i/10.0;
      feed_frame(proc, raw ? breath_frame(38) : tone(t), t);
    }
    const auto out = proc.evaluate(10.1);
    CHECK(out.in_bed && out.status == VitalStatus::UNUSABLE && std::isnan(out.breath_rate));
  }
}

void test_decimated_peaks_require_projected_input_energy() {
  // Each out-of-band tone is below the original Nyquist frequency. The
  // 128-sample grid folds it into the motion or heart search band.
  for (int mode : {0, 1, 2, 3}) {
    Mr60bha2Processor proc;
    const bool exact = mode != 0;
    const double sample_rate = exact ? 127.0/6.0 : 20.0;
    const int intervals = exact ? 254 : 240;
    const double f = exact ? 127.0/12.0 - (mode == 3 ? 2.3 : 0.7) : 9.5;
    for (int i = 0; i <= intervals*4; ++i) {
      const double t = i/sample_rate;
      const float x = static_cast<float>((exact ? 0.20 : 0.29) * std::sin(kTwoPi * f * t));
      const float total = mode == 3 ? static_cast<float>(0.6 * std::sin(kTwoPi * 0.7 * t))
                                    : mode == 2 ? 0.0f : x;
      feed_frame(proc, distance_frame(1,70), t);
      feed_frame(proc, phase_frame(total, mode == 2 ? x : 0, mode == 3 ? x : 0), t);
      if (i == 0 || i % intervals != 0) continue;
      const auto out = proc.evaluate(t);
      CHECK(std::isnan(out.heart_rate));
      if (mode == 3) {
        CHECK(out.status == VitalStatus::PERIODIC && std::fabs(out.breath_rate - 42.0f) < 1.0f);
      } else {
        CHECK(out.status == VitalStatus::UNUSABLE && std::isnan(out.breath_rate));
      }
    }
  }
}

void test_harmonic_ambiguity_and_phase_view() {
  for (int harmonic : {3, 4}) {
    Mr60bha2Processor proc;
    for (int i = 0; i <= 1200; ++i) {
      const double t = i/25.0;
      const double angle = kTwoPi * 0.7 * t;
      const float x = static_cast<float>(0.6 * std::sin(angle) + 0.12 * std::sin(harmonic * angle));
      feed_frame(proc, distance_frame(1,70), t);
      feed_frame(proc, phase_frame(x,0,0), t);
      if (i < 300 || i % 50 != 0) continue;
      const auto out = proc.evaluate(t);
      CHECK(out.status == VitalStatus::PERIODIC && std::fabs(out.breath_rate - 42.0f) < 1.0f);
      CHECK(std::isnan(out.heart_rate));
      CHECK(!out.from_breath_channel && std::fabs(out.breath_fine_hz - 0.70f) < 0.01f);
      CHECK(proc.phase_sample_count() == PHASE_RING_CAP);
      CHECK(proc.phase_sample(0).t_s == out.phase_start_s);
      CHECK(proc.phase_sample(proc.phase_sample_count()-1).t_s == out.phase_end_s);
      CHECK(out.phase_start_s == (i-255)/25.0 && out.phase_end_s == t);
    }
  }
}

std::vector<uint8_t> alternate_xy_frame(float x_m, float y_m) {
  std::vector<uint8_t> payload;
  append_f32_le(payload, x_m);
  append_f32_le(payload, y_m);
  return make_frame(FRAME_ALT_POSITION, payload);
}

void test_position_agreement_requires_coordinates() {
  // Both sources place a target inside the zone at the same radius. Their
  // locations are 80 cm apart. Neither arrival order can resolve that.
  const auto left = targets_frame({{-0.40f, 0.60f, 0, 1}});
  const auto right = alternate_xy_frame(0.40f, 0.60f);
  for (bool reverse : {false,true}) {
    for (bool range : {false,true}) {
      Mr60bha2Processor proc;
      for (int t = 0; t <= 64; t += 2) {
        feed_frame(proc, reverse ? right : left, t);
        if (range) feed_frame(proc, distance_frame(1,72.11f), t);
        feed_frame(proc, reverse ? left : right, t);
        feed_frame(proc, breath_frame(37), t);
        const auto out = proc.evaluate(t);
        CHECK(!out.in_bed_valid && out.status == VitalStatus::UNUSABLE);
        CHECK(std::strcmp(out.quality, "position_conflict") == 0);
        CHECK(std::isnan(out.breath_rate) && std::isnan(out.distance_cm));
      }
      feed_frame(proc, alternate_xy_frame(-0.40f, 0.60f), 65);
      feed_frame(proc, breath_frame(0), 65);
      CHECK(proc.evaluate(65).status == VitalStatus::UNUSABLE);
      feed_frame(proc, breath_frame(37), 66);
      CHECK(proc.evaluate(66).status == VitalStatus::PERIODIC);
    }
  }

  // Rotation preserves Euclidean separation. Two individually small axis
  // offsets can exceed 12 cm together, even though the radii agree.
  for (float delta : {0.08f, 0.09f}) {
    Mr60bha2Processor proc;
    proc.set_bed_yaw_deg(25);
    feed_frame(proc, targets_frame({{-0.20f,0.60f,0,1}}), 0);
    feed_frame(proc, alternate_xy_frame(-0.20f + delta, 0.60f + delta), 0);
    feed_frame(proc, breath_frame(37), 0);
    const auto out = proc.evaluate(0);
    CHECK(out.status == (delta == 0.08f ? VitalStatus::PERIODIC : VitalStatus::UNUSABLE));
    CHECK(out.in_bed_valid == (delta == 0.08f));
  }

  // Two secondary sources may disagree despite both being within 12 cm
  // of the primary track. Compare the secondary pair independently.
  Mr60bha2Processor proc;
  feed_frame(proc, targets_frame({{0,0.70f,0,1}}), 0);
  feed_frame(proc, distance_frame(1,80), 0);
  feed_frame(proc, alternate_xy_frame(0,0.60f), 0);
  feed_frame(proc, breath_frame(37), 0);
  CHECK(std::strcmp(proc.evaluate(0).quality, "position_conflict") == 0);
}

void test_position_jump_across_range_fallback() {
  const auto left = targets_frame({{-0.40f, 0.60f, 0, 1}});
  const auto right = targets_frame({{0.40f, 0.60f, 0, 1}});
  const auto occupied = distance_frame(1,72.11f);
  for (int mode : {0, 1, 2, 3, 4}) {
    Mr60bha2Processor proc;
    feed_frame(proc, occupied, 0);
    feed_frame(proc, mode == 3 ? alternate_xy_frame(-0.40f,0.60f) : left, 0);
    feed_frame(proc, breath_frame(37), 0);
    CHECK(proc.evaluate(0).status == VitalStatus::PERIODIC);
    if (mode != 3) feed_frame(proc, targets_frame({}), 0.1);
    if (mode == 0) feed_frame(proc, left, 0.2);  // same track
    if (mode == 1) feed_frame(proc, right, 0.2);
    if (mode == 2 || mode == 3) feed_frame(proc, alternate_xy_frame(0.40f,0.60f), 0.2);
    if (mode == 4) feed_frame(proc, alternate_xy_frame(-0.36f,0.60f), 0.2);
    feed_frame(proc, breath_frame(0), 0.2);
    const auto out = proc.evaluate(0.2);
    CHECK(out.in_bed_valid && out.in_bed);
    const bool nearby = mode == 0 || mode == 4;
    CHECK(out.status == (nearby ? VitalStatus::NO_MOTION : VitalStatus::UNUSABLE));
    if (!nearby) CHECK(std::isnan(out.breath_rate));
  }

  Mr60bha2Processor phase;
  for (int i = 0; i <= 120; ++i) {
    const double t = i / 10.0;
    if (i % 10 == 0) {
      feed_frame(phase, left, t);
      feed_frame(phase, occupied, t);
    }
    feed_frame(phase, phase_frame(0.6f * std::sin(kTwoPi * 0.7f * static_cast<float>(t)),0,0), t);
  }
  CHECK(phase.evaluate(12).status == VitalStatus::PERIODIC);
  feed_frame(phase, targets_frame({}), 12.01);
  feed_frame(phase, right, 12.02);
  CHECK(phase.phase_sample_count() == 0 && !phase.phase_current(12,12.02));
  for (int i = 121; i <= 180; ++i) {
    const double t = i / 10.0;
    feed_frame(phase, phase_frame(0,0,0), t);
    if (i % 20 == 0) CHECK(phase.evaluate(t).status == VitalStatus::UNUSABLE);
  }
}

void test_position_integrity_and_config_epochs() {
  Mr60bha2Processor proc;
  feed_frame(proc, distance_frame(1,70), 0);
  feed_frame(proc, breath_frame(34), 0);
  CHECK(proc.evaluate(0).status == VitalStatus::PERIODIC);
  for (int i=1;i<=70;++i) {
    feed_frame(proc,make_frame(FRAME_TARGET_INFO,{1,0,0,0}),i);
    feed_frame(proc,distance_frame(0,0),i);
    feed_frame(proc,breath_frame(34),i);
    CHECK(!proc.evaluate(i).in_bed_valid);
  }
  feed_frame(proc,distance_frame(1,NAN),71);
  CHECK(proc.evaluate(71).invalid_frames == 71);
  feed_frame(proc, targets_frame({{0.70f,0.50f,0,1}}), 72);
  feed_frame(proc, distance_frame(1,70), 72);
  CHECK(!proc.evaluate(72).in_bed_valid);
  proc.set_bed_zone(50,45,25,120);
  CHECK(!proc.evaluate(73).in_bed_valid);
  proc.set_bed_zone(-45,45,25,120);
  feed_frame(proc, targets_frame({{0,0.70f,0,1}}),74);
  feed_frame(proc, breath_frame(0),74);
  CHECK(proc.evaluate(74).status == VitalStatus::UNUSABLE);
  feed_frame(proc, breath_frame(18),75);
  CHECK(proc.evaluate(75).status == VitalStatus::UNUSABLE);
  feed_frame(proc, breath_frame(36),76);
  CHECK(proc.evaluate(76).status == VitalStatus::PERIODIC);
  feed_frame(proc, targets_frame({{0.25f,0.70f,0,2}}),77);
  feed_frame(proc, breath_frame(0),77);
  CHECK(proc.evaluate(77).status == VitalStatus::UNUSABLE);
  proc.set_profile(Profile::ADULT);
  CHECK(!proc.evaluate(77).in_bed_valid);
}

// Breathing at 42/min, then a minute of `between`, then nothing. Returns the longest time that
// evidence without a clear answer was carried into a "no movement".
template<typename Between> double oldest_evidence(double silence_at, Between between) {
  Mr60bha2Processor proc;
  double evaluated = 0.0, next = 0.0, judged = NAN, oldest = NAN;
  while (next < silence_at + 14.0) {
    const double t = next;
    float total = 0.6f * std::sin(kTwoPi * 0.7f * static_cast<float>(t)), breath = total;
    next += 0.1;
    if (t >= silence_at) {
      total = breath = 0.0f;
    } else if (t > 12.0) {
      next = t + between(t, total, breath);
    }
    feed_frame(proc, distance_frame(1, 70.0f), t);
    feed_frame(proc, phase_frame(total, breath, 0.0f), t);
    if (t - evaluated < 2.0) continue;
    evaluated = t;
    const auto status = proc.evaluate(t).status;
    if (status == VitalStatus::NO_MOTION) oldest = std::fmax(oldest, t - judged);
    if (status == VitalStatus::NO_MOTION || status == VitalStatus::PERIODIC) judged = t;
  }
  return oldest;
}

void test_evidence_expires_while_nothing_can_be_judged() {
  const auto disagree = [](double t, float &total, float &breath) {
    total = 0.6f * std::sin(kTwoPi * 0.5f * static_cast<float>(t));
    breath = 0.6f * std::sin(kTwoPi * 0.9f * static_cast<float>(t));
    return 0.1;
  };
  const auto slow = [](double, float &, float &) { return 0.1333; };
  CHECK(oldest_evidence(12.05, disagree) <= 14.5);  // control: a stop right after breathing is found
  for (double silence_at = 71.0; silence_at < 73.0; silence_at += 0.25) {
    CHECK(!(oldest_evidence(silence_at, disagree) > 14.5));  // one window and one interval
    CHECK(!(oldest_evidence(silence_at, slow) > 14.5));
  }
}

void test_absurd_phase_is_dropped() {
  for (int channel = 0; channel < 3; ++channel) {
    for (float bad : {2.0e38f, -2.0e38f, 1.1e6f, INFINITY, NAN}) {
      Mr60bha2Processor proc;
      feed_frame(proc, distance_frame(1, 70.0f), 0.0);
      feed_frame(proc, phase_frame(0.0f, 0.0f, 0.0f), 0.0);
      float value[3] = {0.0f, 0.0f, 0.0f};
      value[channel] = bad;
      feed_frame(proc, phase_frame(value[0], value[1], value[2]), 0.1);
      CHECK(proc.phase_sample_count() == 1);
      for (int i = 2; i < 200; ++i) {
        const double t = 0.1 * i;
        if (i % 20 == 0) feed_frame(proc, distance_frame(1, 70.0f), t);
        feed_frame(proc, phase_frame(0.6f * std::sin(kTwoPi * 0.7f * static_cast<float>(t)), 0.0f, 0.0f), t);
      }
      CHECK(proc.evaluate(19.95).status == VitalStatus::PERIODIC);
    }
  }
}

void test_several_people_beside_an_empty_bed() {
  Config cfg;
  cfg.leave_delay_s = 5.0f;
  Mr60bha2Processor proc(cfg);
  const std::vector<TargetSpec> outside = {{1.5f, 1.5f, 0, 1}, {-1.5f, 1.5f, 0, 2}};
  feed_frame(proc, targets_frame(outside), 0.0);
  CHECK(proc.evaluate(0.0).status == VitalStatus::UNUSABLE);
  feed_frame(proc, targets_frame(outside), 6.0);
  auto out = proc.evaluate(6.0);
  CHECK(out.status == VitalStatus::BED_EMPTY && out.in_bed_valid && !out.in_bed);
  // With a child in bed nobody can say whose movement the radar sees.
  const std::vector<TargetSpec> beside = {{0.0f, 0.7f, 0, 1}, {-1.5f, 1.5f, 0, 2}};
  // Not empty either, while the child has yet to stay for enter_delay_s.
  for (const double t : {7.0, 12.0, 16.5}) {
    feed_frame(proc, targets_frame(beside), t);
    out = proc.evaluate(t);
    CHECK(!out.in_bed && out.status == VitalStatus::UNUSABLE);
    CHECK(std::strcmp(out.quality, "ambiguous_target") == 0);
  }
  feed_frame(proc, targets_frame(beside), 17.5);
  out = proc.evaluate(17.5);
  CHECK(out.in_bed && out.status == VitalStatus::UNUSABLE);
  CHECK(std::strcmp(out.quality, "ambiguous_target") == 0);
}

void test_targets_follow_the_distance_window() {
  Config cfg;
  cfg.use_2d_zone = false;
  cfg.bed_distance_min_cm = 120.0f;
  cfg.bed_distance_max_cm = 180.0f;
  Mr60bha2Processor inside(cfg), outside(cfg);
  feed_frame(inside, distance_frame(1, 150.0f), 1.0);
  feed_frame(inside, targets_frame({{0.0f, 1.5f, 10, 1}}), 1.0);
  auto out = inside.evaluate(1.0);
  CHECK(out.status == VitalStatus::GROSS_MOTION && out.targets_in_bed == 1);
  feed_frame(outside, distance_frame(1, 150.0f), 1.0);
  feed_frame(outside, targets_frame({{0.0f, 0.6f, 10, 1}}), 1.0);  // inside the rectangle that is off
  out = outside.evaluate(1.0);
  CHECK(out.status != VitalStatus::GROSS_MOTION && out.targets_in_bed == 0);
}

void test_raw_rate_during_the_motion_hold_is_not_the_first_of_two() {
  Mr60bha2Processor proc;
  for (int i = 0; i <= 100; ++i) {
    if (i % 50 == 0) feed_frame(proc, distance_frame(1, 70.0f), 0.1 * i);
    feed_frame(proc, phase_frame(0.0f, 0.0f, 0.0f), 0.1 * i);
  }
  feed_frame(proc, distance_frame(1, 70.0f), 13.0);
  feed_frame(proc, distance_frame(1, 95.0f), 14.0);  // a movement
  feed_frame(proc, breath_frame(34.0f), 15.0);
  feed_frame(proc, breath_frame(34.0f), 19.0);
  CHECK(std::strcmp(proc.evaluate(19.1).quality, "warmup") == 0);
  feed_frame(proc, breath_frame(34.0f), 20.0);
  CHECK(proc.evaluate(20.1).status == VitalStatus::PERIODIC);
}

void test_the_longest_range_is_judged_once() {
  // One bit above 6.5 m and 10 m in centimetres, although x*x + y*y in metres is exactly the square.
  Mr60bha2Processor proc;
  std::vector<uint8_t> alt;
  append_f32_le(alt, 0.01f);
  append_f32_le(alt, 6.4999924f);
  feed_frame(proc, make_frame(FRAME_ALT_POSITION, alt), 1.0);
  CHECK(proc.evaluate(1.0).invalid_frames == 1);
  feed_frame(proc, targets_frame({{0.13f, 9.999155f, 0, 1}}), 2.0);
  CHECK(proc.evaluate(2.0).invalid_frames == 2);
  feed_frame(proc, targets_frame({{0.0f, 10.0f, 0, 1}}), 3.0);
  const auto out = proc.evaluate(3.0);
  CHECK(out.invalid_frames == 2 && out.target_count == 1);
}

}  // namespace

int main() {
  test_evidence_expires_while_nothing_can_be_judged();
  test_absurd_phase_is_dropped();
  test_several_people_beside_an_empty_bed();
  test_targets_follow_the_distance_window();
  test_raw_rate_during_the_motion_hold_is_not_the_first_of_two();
  test_the_longest_range_is_judged_once();
  test_phase_rejection_and_recovery();
  test_noise_with_fresh_position_and_tone_control();
  test_weak_signal_is_not_quiet();
  test_stop_is_reported_at_every_phase();
  test_shallow_breathing_is_never_a_stop();
  test_range_confirms_every_corner_of_the_zone();
  test_malformed_position_expires_with_its_stream();
  test_recent_amplitude_fit();
  test_diagnostic_snapshot_validity();
  test_position_interruption_between_evaluations();
  test_position_expiry_between_evaluations();
  test_decimated_peaks_require_projected_input_energy();
  test_harmonic_ambiguity_and_phase_view();
  test_evidence_epochs();
  test_position_integrity_and_config_epochs();
  test_position_agreement_requires_coordinates();
  test_position_jump_across_range_fallback();
  test_protocol_and_checksum_resync();
  test_infant_phase_breathing_and_heart_rate();
  test_adult_desk_mode_and_breath_hold();
  test_breath_phase_channel_fallback_and_heart_phase();
  test_gross_motion_from_phase_and_doppler();
  test_2d_bed_zone_ignores_parent_outside_crib_and_clears_frozen_hr();
  test_vital_mode_zero_2d_targets_falls_back_to_0x0a16_distance();
  test_1d_distance_fallback_and_raw_0x0a14_fallback();
  test_human_exist_2byte_and_monotonic_millis_wrap();
  test_stale_occupancy_invalidates_presence();
  test_missing_breathing_frames_report_unusable();
  test_pending_empty_bed_suppresses_no_motion_and_clears_breathing_evidence();
  test_raw_fallback_requires_new_breathing_after_gross_motion();
  test_distance_meters_legacy_4byte_alt_position_and_diagnostics();
  test_false_positive_header_recovers_embedded_and_trailing_frames_and_edge_guards();
  test_corner_mount_rotated_crib_zone();

  if (g_failures == 0) {
    std::printf("ALL MR60BHA2 DSP TESTS PASSED\n");
    return 0;
  }
  std::fprintf(stderr, "%d test(s) failed\n", g_failures);
  return 1;
}
