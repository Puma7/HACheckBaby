// C++ smoke test linking directly against the Rust `mr60bha2-dsp` static library (`--features ffi`).
// Verifies C ABI struct sizes, zero-allocation in-place init, UART frame parsing, and DSP output.

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "checkbaby_mr60bha2_ffi.h"
#include "../../../../esphome/components/checkbaby_mr60bha2/mr60bha2_dsp.h"

namespace {

uint8_t ck(const uint8_t *d, size_t n) {
  uint8_t acc = 0;
  for (size_t i = 0; i < n; ++i) acc ^= d[i];
  return static_cast<uint8_t>(~acc);
}

std::vector<uint8_t> frame(uint16_t type, const std::vector<uint8_t> &payload) {
  std::vector<uint8_t> f;
  f.push_back(0x01);
  f.push_back(0x00);
  f.push_back(0x01);
  f.push_back(static_cast<uint8_t>(payload.size() >> 8));
  f.push_back(static_cast<uint8_t>(payload.size() & 0xFF));
  f.push_back(static_cast<uint8_t>(type >> 8));
  f.push_back(static_cast<uint8_t>(type & 0xFF));
  f.push_back(ck(f.data(), 7));
  f.insert(f.end(), payload.begin(), payload.end());
  f.push_back(ck(payload.data(), payload.size()));
  return f;
}

void push_f32(std::vector<uint8_t> &v, float x) {
  uint32_t u = 0;
  std::memcpy(&u, &x, sizeof(u));
  for (int i = 0; i < 4; ++i) v.push_back(static_cast<uint8_t>((u >> (8 * i)) & 0xFF));
}

void push_u32(std::vector<uint8_t> &v, uint32_t u) {
  for (int i = 0; i < 4; ++i) v.push_back(static_cast<uint8_t>((u >> (8 * i)) & 0xFF));
}

namespace dsp = checkbaby_mr60bha2_dsp;
constexpr double tau = 6.283185307179586;

// Both processors receive identical UART bytes and acquisition times.
bool feed_pair(dsp::Mr60bha2Processor &cpp, CheckBabyMr60bha2Processor *rust, double t,
               float total, float breath, float heart) {
  std::vector<uint8_t> range, phase;
  push_u32(range, 1);
  push_f32(range, 70.0f);
  push_f32(phase, total);
  push_f32(phase, breath);
  push_f32(phase, heart);
  for (const auto &packet : {frame(dsp::FRAME_DISTANCE, range), frame(dsp::FRAME_PHASE, phase)}) {
    for (uint8_t b : packet) {
      if (cpp.feed(b, t) != checkbaby_mr60bha2_feed(rust, b, t)) return false;
    }
  }
  return true;
}

bool matches(float rate, double hz) {
  return std::fabs(rate / 60.0 - hz) <= 0.02001;  // 20 mHz plus float grid drift.
}

bool evaluate_pair(dsp::Mr60bha2Processor &cpp, CheckBabyMr60bha2Processor *rust,
                   double t, uint32_t samples, dsp::Output &a) {
  a = cpp.evaluate(t);
  CheckBabyMr60bha2Output b{};
  if (!checkbaby_mr60bha2_evaluate(rust, t, &b)) return false;
  const auto same = [](float x, float y) {
    return (std::isnan(x) && std::isnan(y)) || std::fabs(x - y) < 0.001f;
  };
  if (a.frames_ok != 2 * samples || b.frames_ok != a.frames_ok ||
      a.phase_frames_ok != samples || b.phase_frames_ok != samples ||
      a.checksum_errors || b.checksum_errors || !a.phase_dsp_active || !b.phase_dsp_active ||
      !a.in_bed_valid || !b.in_bed_valid || !a.in_bed || !b.in_bed || a.motion || b.motion ||
      static_cast<uint8_t>(a.status) != b.status || !same(a.breath_rate, b.breath_rate) ||
      !same(a.heart_rate, b.heart_rate)) {
    std::fprintf(stderr, "Parity at %.1f s: C++ %s %.2f %.2f, Rust %u %.2f %.2f\n",
                 t, dsp::vital_status_str(a.status), a.breath_rate, a.heart_rate,
                 static_cast<unsigned>(b.status), b.breath_rate, b.heart_rate);
    return false;
  }
  return true;
}

// R1 oscillator controls.
enum class Expected { NoPrimary, Withheld, Detuned, Coincident, Crosstalk };
struct Signal {
  const char *name;
  double primary, harmonic, secondary, delta_hz;
  bool dedicated;
  double coupling;
  Expected expected;
};

bool check_window(const Signal &s, int fs, int order, CheckBabyMr60bha2Processor *rust,
                  unsigned &false_outputs, unsigned &ambiguous_outputs) {
  dsp::Mr60bha2Processor cpp;
  if (!checkbaby_mr60bha2_init(rust, nullptr)) return false;
  constexpr double centre = 2.16;
  const int end = s.expected == Expected::Detuned ? 25 : 12;
  for (int i = 0; i <= end * fs; ++i) {
    const double t = static_cast<double>(i) / fs;
    const double carrier = tau * centre * t;
    const double h = s.harmonic * std::sin(carrier);
    const double second = t <= 12 ? s.secondary * std::sin(carrier + tau * s.delta_hz * t + 0.43) : 0;
    // Keep the dedicated field active after the secondary stops, as in R1.
    const double dither = 0.006 * std::sin(tau * 3.91 * t);
    const float dedicated = s.dedicated ? static_cast<float>(second + dither + s.coupling * h) : 0.0f;
    // Verify the injected copy independently of whether either DSP reports it.
    if (s.expected == Expected::Crosstalk &&
        (second != 0.0 || std::fabs(dedicated - dither - 0.06 * std::sin(carrier)) > 1e-6)) return false;
    const float total = static_cast<float>(s.primary * std::sin(carrier / order) + h + second);
    if (!feed_pair(cpp, rust, t, total, 0.0f, dedicated)) return false;
    if (i != 12 * fs && i != 25 * fs) continue;

    dsp::Output a{};
    if (!evaluate_pair(cpp, rust, t, i + 1, a)) return false;
    if (s.expected == Expected::NoPrimary)
      return a.status == dsp::VitalStatus::UNUSABLE && std::isnan(a.breath_rate) && std::isnan(a.heart_rate);
    if (a.status != dsp::VitalStatus::PERIODIC || !matches(a.breath_rate, centre / order)) return false;
    if (s.expected == Expected::Withheld || t > 12) {
      if (!std::isnan(a.heart_rate)) return false;
    } else if (s.expected == Expected::Detuned) {
      if (!matches(a.heart_rate, centre + s.delta_hz)) return false;
    } else if (!std::isnan(a.heart_rate)) {
      // Neither a matching frequency nor agreement proves an independent
      // source. Count leakage as false. A future shared veto may withhold it.
      if (!matches(a.heart_rate, centre)) return false;
      if (s.expected == Expected::Crosstalk) ++false_outputs;
      else ++ambiguous_outputs;
    }
  }
  return true;
}

bool secondary_parity(CheckBabyMr60bha2Processor *rust) {
  const Signal cases[] = {
      {"flat", 0, 0, 0, 0, false, 0, Expected::NoPrimary},
      {"mixed secondary only", 0, 0, 0.14, 0, false, 0, Expected::NoPrimary},
      {"dedicated secondary only", 0, 0, 0.14, 0, true, 0, Expected::NoPrimary},
      {"primary only", 0.50, 0, 0, 0, false, 0, Expected::Withheld},
      {"mixed harmonic", 0.50, 0.10, 0, 0, false, 0, Expected::Withheld},
      {"isolated harmonic", 0.50, 0.10, 0, 0, true, 0, Expected::Withheld},
      {"mixed coincidence", 0.50, 0.10, 0.14, 0, false, 0, Expected::Withheld},
      {"dedicated coincidence", 0.50, 0.10, 0.14, 0, true, 0, Expected::Coincident},
      {"harmonic copy only", 0.50, 0.10, 0, 0, true, 0.60, Expected::Crosstalk},
      {"detuned then stopped", 0.50, 0.10, 0.14, 0.18, true, 0, Expected::Detuned},
  };
  unsigned false_outputs = 0, ambiguous_outputs = 0;
  for (int fs : {10, 20}) {
    for (int order : {2, 3, 4}) {
      for (const auto &s : cases) {
        if (!check_window(s, fs, order, rust, false_outputs, ambiguous_outputs)) {
          std::fprintf(stderr, "Secondary parity failed for %s, fs=%d Hz, order=%d\n", s.name, fs, order);
          return false;
        }
      }
    }
  }
  std::printf("Synthetic secondary parity: false outputs with crosstalk %u/6, "
              "ambiguous outputs at dedicated coincidence %u/6\n", false_outputs, ambiguous_outputs);
  return true;
}

// #20: either oscillator can disappear while valid UART traffic continues.
bool dropout(CheckBabyMr60bha2Processor *rust, int fs, int rate, bool stop_primary) {
  dsp::Mr60bha2Processor cpp;
  auto config = checkbaby_mr60bha2_default_config();
  config.profile = CHECKBABY_PROFILE_INFANT;
  if (!checkbaby_mr60bha2_init(rust, &config)) return false;
  bool ok = true;
  for (int i = 0; i <= 30 * fs; ++i) {
    const double t = static_cast<double>(i) / fs;
    const float b = t < 14 || !stop_primary ? static_cast<float>(0.6 * std::sin(tau * 0.7 * t)) : 0.0f;
    const float h = t < 14 || stop_primary ? static_cast<float>(0.15 * std::sin(tau * rate / 60.0 * t)) : 0.0f;
    if (!feed_pair(cpp, rust, t, b + h, b, h)) return false;
    if (i == 0 || i % (2 * fs) != 0) continue;
    dsp::Output out{};
    bool valid = evaluate_pair(cpp, rust, t, i + 1, out);
    if (t == 12) {
      valid &= out.status == dsp::VitalStatus::PERIODIC && matches(out.breath_rate, 0.7) &&
               (stop_primary || matches(out.heart_rate, 2.3));
    } else if (stop_primary && t >= 18) {
      // A tone in or next to the breathing band leaves the end undecided. One well above it does not.
      valid &= std::isnan(out.heart_rate) &&
               (rate == 144 && t >= 20
                    ? out.status == dsp::VitalStatus::NO_MOTION && out.breath_rate == 0.0f
                    : out.status == dsp::VitalStatus::UNUSABLE && std::isnan(out.breath_rate));
    } else if (!stop_primary && t >= 18) {
      valid &= out.status == dsp::VitalStatus::PERIODIC && matches(out.breath_rate, 0.7) &&
               std::isnan(out.heart_rate);
    }
    if (!valid) {
      std::fprintf(stderr, "#20 stop %s, fs=%d Hz, secondary=%d/min, t=%.0f s: %s %.2f %.2f\n",
                   stop_primary ? "primary" : "secondary", fs, rate, t,
                   dsp::vital_status_str(out.status), out.breath_rate, out.heart_rate);
      ok = false;
    }
  }
  return ok;
}

bool dropout_parity(CheckBabyMr60bha2Processor *rust) {
  bool ok = true;
  for (int fs : {10, 20}) {
    for (int rate : {60, 76, 80, 82, 84, 85, 90, 92, 94, 96, 144})
      ok &= dropout(rust, fs, rate, true);
    ok &= dropout(rust, fs, 138, false);
  }
  return ok;
}

}  // namespace

int main() {
  if (sizeof(CheckBabyMr60bha2Config) != checkbaby_mr60bha2_config_size()) {
    std::fprintf(stderr, "Config ABI size mismatch: C++=%zu Rust=%zu\n", sizeof(CheckBabyMr60bha2Config),
                 checkbaby_mr60bha2_config_size());
    return 1;
  }
  if (sizeof(CheckBabyMr60bha2Output) != checkbaby_mr60bha2_output_size()) {
    std::fprintf(stderr, "Output ABI size mismatch: C++=%zu Rust=%zu\n", sizeof(CheckBabyMr60bha2Output),
                 checkbaby_mr60bha2_output_size());
    return 1;
  }

  const size_t proc_size = checkbaby_mr60bha2_processor_size();
  const size_t proc_align = checkbaby_mr60bha2_processor_align();
  void *mem = nullptr;
  if (posix_memalign(&mem, proc_align < sizeof(void *) ? sizeof(void *) : proc_align, proc_size) != 0) {
    return 2;
  }
  auto *proc = static_cast<CheckBabyMr60bha2Processor *>(mem);
  CheckBabyMr60bha2Config cfg = checkbaby_mr60bha2_default_config();

  // Reject invalid profile discriminant, NaN config fields, and misaligned pointers cleanly.
  CheckBabyMr60bha2Config bad_profile = cfg;
  bad_profile.profile = 99;
  if (checkbaby_mr60bha2_init(proc, &bad_profile)) {
    std::free(mem);
    return 10;
  }
  CheckBabyMr60bha2Config bad_nan = cfg;
  bad_nan.uart_timeout_s = NAN;
  if (checkbaby_mr60bha2_init(proc, &bad_nan)) {
    std::free(mem);
    return 11;
  }
  CheckBabyMr60bha2Config bad_yaw = cfg;
  bad_yaw.bed_yaw_deg = 120.0f;
  if (checkbaby_mr60bha2_init(proc, &bad_yaw)) {
    std::free(mem);
    return 17;
  }
  auto *misaligned = reinterpret_cast<CheckBabyMr60bha2Processor *>(static_cast<uint8_t *>(mem) + 1);
  if (proc_align > 1 && checkbaby_mr60bha2_init(misaligned, &cfg)) {
    std::free(mem);
    return 12;
  }

  if (!checkbaby_mr60bha2_init(proc, &cfg)) {
    std::free(mem);
    return 3;
  }
  if (checkbaby_mr60bha2_feed(proc, 0x01, NAN)) {
    std::free(mem);
    return 13;
  }
  cfg.profile = CHECKBABY_PROFILE_ADULT;
  cfg.bed_yaw_deg = 35.0f;
  if (!checkbaby_mr60bha2_set_config(proc, &cfg)) {
    std::free(mem);
    return 14;
  }
  cfg.profile = CHECKBABY_PROFILE_INFANT;
  cfg.bed_yaw_deg = 0.0f;
  if (!checkbaby_mr60bha2_set_config(proc, &cfg)) {
    std::free(mem);
    return 15;
  }

  // Feed 0x0A16 (0.72 m -> 72 cm), 0x0A14 (35.0/min), and 0xFFFF (fw 1.6.12).
  std::vector<uint8_t> dist_p;
  push_u32(dist_p, 1U);
  push_f32(dist_p, 0.72f);
  std::vector<uint8_t> breath_p;
  push_f32(breath_p, 35.0f);
  std::vector<uint8_t> fw_p = {0x01, 0x01, 0x06, 0x0C};

  for (const auto &pkt : {frame(0x0A16, dist_p), frame(0x0A14, breath_p), frame(0xFFFF, fw_p)}) {
    for (uint8_t b : pkt) {
      checkbaby_mr60bha2_feed(proc, b, 1.0);
    }
  }

  CheckBabyMr60bha2Output out{};
  if (checkbaby_mr60bha2_evaluate(proc, NAN, &out)) {
    std::free(mem);
    return 16;
  }
  if (!checkbaby_mr60bha2_evaluate(proc, 1.5, &out)) {
    std::free(mem);
    return 4;
  }
  if (!secondary_parity(proc)) {
    std::free(mem);
    return 18;
  }
  if (!dropout_parity(proc)) {
    std::free(mem);
    return 19;
  }
  std::free(mem);

  if (out.status != CHECKBABY_STATUS_PERIODIC || !out.in_bed_valid || !out.in_bed ||
      std::fabs(out.breath_rate - 35.0f) > 0.1f || std::fabs(out.distance_cm - 72.0f) > 0.1f ||
      !out.has_firmware || out.fw_major != 1 || out.fw_sub != 6 || out.fw_modified != 12) {
    std::fprintf(stderr, "Unexpected FFI output: status=%u breath=%.1f dist=%.1f fw=%u.%u.%u\n", out.status,
                 static_cast<double>(out.breath_rate), static_cast<double>(out.distance_cm), out.fw_major, out.fw_sub,
                 out.fw_modified);
    return 5;
  }

  std::printf("RUST FFI SMOKE TEST PASSED (processor=%zu B align=%zu B, config=%zu B, output=%zu B)\n", proc_size,
              proc_align, sizeof(CheckBabyMr60bha2Config), sizeof(CheckBabyMr60bha2Output));
  return 0;
}
