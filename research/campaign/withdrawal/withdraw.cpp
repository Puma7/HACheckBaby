// Offline comparison only. Candidate decisions cannot modify processor state.
#include "mr60bha2_dsp.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>

namespace {
using namespace checkbaby_mr60bha2_dsp;

void frame(Mr60bha2Processor &p, double t, uint16_t type, const float x) {
  uint8_t bytes[21]{FRAME_SOF, 0, 1, 0, 12, 0x0a, 0x13};
  if (type == FRAME_DISTANCE) {
    bytes[4] = 8;
    bytes[6] = 0x16;
    bytes[8] = 1;
  }
  uint32_t bits;
  static_assert(sizeof(bits) == sizeof(x));
  std::memcpy(&bits, &x, sizeof(bits));
  const int at = type == FRAME_DISTANCE ? 12 : 8;
  for (int k = 0; k < 4; ++k) bytes[at + k] = static_cast<uint8_t>(bits >> (8*k));
  bytes[7] = calc_checksum(bytes, 7);
  const int n = 8 + bytes[4];
  bytes[n] = calc_checksum(bytes + 8, bytes[4]);
  for (int k = 0; k < n; ++k) p.feed(bytes[k], t);
  if (!p.feed(bytes[n], t)) std::abort();
}

// Minimum continuous peak-to-peak excursion over any interval of a sinusoid
// occurs when the interval is centered on an extremum. Sampled points may
// miss the extremum. Fractions below one are experimental tolerance factors.
bool keep(const Mr60bha2Processor &p, const Output &out, double seconds, double fraction,
          double amplitude) {
  if (out.status != VitalStatus::PERIODIC) return false;
  double low = INFINITY, high = -INFINITY, start = out.phase_end_s;
  for (size_t j = p.phase_sample_count(); j > 0; --j) {
    const auto &s = p.phase_sample(j-1);
    if (s.t_s < out.phase_start_s || out.phase_end_s - s.t_s > seconds + 1e-8) break;
    start = s.t_s;
    const double x = out.from_breath_channel ? s.breath_phase : s.unwrapped_total;
    low = std::min(low, x);
    high = std::max(high, x);
  }
  const double cycles = (out.phase_end_s - start) * out.breath_fine_hz;
  return cycles > 0 && high - low >= fraction * amplitude *
      (1 - std::cos(3.141592653589793 * std::min(1.0, cycles)));
}

void run(const std::string &name, int fs, double f, double angle, int lead) {
  constexpr double tau = 6.283185307179586;
  const int event = 20 * fs - lead;
  const bool held = name.find("stop") == 0;
  const bool weak = name == "weak" || name == "weak_noise";
  const double a = weak ? 0.09 : 0.60;
  const double next = held ? 0 : name == "drop" ? 0.095 : name == "faint" ? 0.04 : a;
  const double later = name == "change" ? (f > 0.6 ? 0.47 : 1.07) : f;
  uint32_t seed = 198703u + static_cast<uint32_t>(fs * 7 + lead);
  Mr60bha2Processor p;
  for (int i = 0; i < event + 16 * fs; ++i) {
    const double t = static_cast<double>(i) / fs;
    const double d = static_cast<double>(i - event) / fs;
    double v = (d < 0 ? a : next) * (std::sin(tau * (d < 0 ? f : later) * d + angle)
                                      - std::sin(angle));
    seed = seed * 1664525u + 1013904223u;
    if (name.find("noise") != std::string::npos)
      v += 0.030 * (static_cast<double>(seed) / 2147483648.0 - 1);
    if (name == "stop_tone") v += 0.12 * std::cos(tau * 0.61 * d);
    if (name == "stop_fast") v += 0.08 * std::cos(tau * 2.3 * d);
    frame(p, t, FRAME_DISTANCE, 70);
    frame(p, t, FRAME_PHASE, static_cast<float>(v));
    if (i % (2 * fs)) continue;
    const auto out = p.evaluate(t);
    if (out.checksum_errors || out.invalid_frames) std::abort();
    if (d < 0) continue;
    const bool live = out.status == VitalStatus::PERIODIC;
    const bool match = live && std::fabs(out.breath_rate - 60 * later) <= 3.0 + 1e-4;
    std::cout << name << ' ' << d << ' ' << match << ' ' << live << ' '
              << keep(p, out, 1.0, 0.5, 0.08) << ' '
              << keep(p, out, 0.75, 0.25, out.phase_amplitude) << ' '
              << keep(p, out, 1.25, 0.50, out.phase_amplitude) << '\n';
  }
}
}  // namespace

int main() {
  std::string name;
  int fs, lead;
  double f, angle;
  while (std::cin >> name >> fs >> f >> angle >> lead) run(name, fs, f, angle, lead);
  return std::cin.eof() ? 0 : 1;
}
