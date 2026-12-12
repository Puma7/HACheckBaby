// Host-only synthetic phase windows. The estimator is the firmware header.
#include "mr60bha2_dsp.h"

#include <cmath>
#include <cstring>
#include <iomanip>
#include <iostream>

namespace {
using namespace checkbaby_mr60bha2_dsp;
constexpr double TAU = 6.283185307179586;

void put_float(uint8_t *dst, float value) {
  uint32_t bits;
  static_assert(sizeof(bits) == sizeof(value));
  std::memcpy(&bits, &value, sizeof(bits));
  for (int i = 0; i < 4; ++i) dst[i] = static_cast<uint8_t>(bits >> (8 * i));
}

template <size_t N>
void send(Mr60bha2Processor &processor, uint16_t type, const uint8_t (&payload)[N], double t) {
  const uint8_t header[] = {FRAME_SOF, 0, 1, 0, N, uint8_t(type >> 8), uint8_t(type)};
  for (auto byte : header) processor.feed(byte, t);
  processor.feed(calc_checksum(header, sizeof(header)), t);
  for (auto byte : payload) processor.feed(byte, t);
  processor.feed(calc_checksum(payload, N), t);
}

bool replay(int fs, int order, int delta_mhz, int secondary_pct, int harmonic_pct,
            int path, int centre_mhz, int index) {
  Mr60bha2Processor processor;
  uint8_t range[8] = {1};
  put_float(range + 4, 70.0f);
  const double centre = centre_mhz * 0.001;
  const double phase = index * 0.31;
  const double relative = 0.43 + TAU * index / 8;
  for (int i = 0; i <= 12 * fs; ++i) {
    const double t = static_cast<double>(i) / fs;
    const double carrier = TAU * centre * t + order * phase;
    const double fundamental = order ? 0.50 * std::sin(carrier / order) : 0.0;
    const double harmonic = 0.005 * harmonic_pct * std::sin(carrier);
    const double secondary = 0.005 * secondary_pct *
                             std::sin(carrier + TAU * delta_mhz * 0.001 * t + relative);
    // Out-of-band dither keeps the separate channel active even with no target
    // oscillator. Otherwise the DSP would revert to its mixed-channel path.
    const double dither = 0.006 * std::sin(TAU * 3.91 * t);
    const double dedicated = path ? secondary + dither + (path == 2 ? 0.60 * harmonic : 0.0) : 0.0;
    uint8_t payload[12]{};
    put_float(payload, static_cast<float>(fundamental + harmonic + secondary));
    put_float(payload + 8, static_cast<float>(dedicated));
    send(processor, FRAME_DISTANCE, range, t);
    send(processor, FRAME_PHASE, payload, t);
  }
  const auto out = processor.evaluate(12.0);
  const uint32_t samples = 12 * fs + 1;
  if (out.frames_ok != 2 * samples || out.phase_frames_ok != samples ||
      out.invalid_frames || out.checksum_errors || !out.phase_dsp_active ||
      !out.in_bed_valid || !out.in_bed || out.motion ||
      (out.status != VitalStatus::PERIODIC && out.status != VitalStatus::UNUSABLE) ||
      (out.status == VitalStatus::PERIODIC) != std::isfinite(out.breath_rate) ||
      (out.status == VitalStatus::PERIODIC &&
       (!std::isfinite(out.breath_fine_hz) || out.breath_fine_hz <= 0.0f)) ||
      (out.status != VitalStatus::PERIODIC && std::isfinite(out.heart_rate)) ||
      std::isinf(out.heart_rate) || std::isinf(out.breath_rate)) return false;
  std::cout << out.breath_rate / 60.0 << ' ' << out.heart_rate / 60.0 << ' '
            << out.breath_fine_hz << '\n';
  return true;
}
}  // namespace

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  std::cout << std::setprecision(10);
  int fs, order, delta, secondary, harmonic, path, centre, index;
  while (std::cin >> fs >> order >> delta >> secondary >> harmonic >> path >> centre >> index) {
    if (!replay(fs, order, delta, secondary, harmonic, path, centre, index)) {
      std::cerr << "Unexpected UART, occupancy, motion or output state\n";
      return 1;
    }
  }
  return std::cin.eof() ? 0 : 1;
}
