// Host-only input for tests/test_radar_chain.py. Synthetic phase components,
// ideal delivery and a single stationary target. No ESPHome runtime or device.
#include "mr60bha2_dsp.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <string_view>

namespace {
using namespace checkbaby_mr60bha2_dsp;

void put_float(uint8_t *dest, float value) {
  uint32_t bits;
  std::memcpy(&bits, &value, sizeof(bits));
  for (int i = 0; i < 4; ++i) dest[i] = static_cast<uint8_t>(bits >> (8 * i));
}

template <size_t N>
void send(Mr60bha2Processor &processor, uint16_t type, const uint8_t (&payload)[N], double at) {
  const uint8_t header[] = {FRAME_SOF, 0, 1, 0, N, static_cast<uint8_t>(type >> 8), static_cast<uint8_t>(type)};
  for (uint8_t b : header) processor.feed(b, at);
  processor.feed(calc_checksum(header, sizeof(header)), at);
  for (uint8_t b : payload) processor.feed(b, at);
  processor.feed(calc_checksum(payload, N), at);
}

void run(std::string_view scenario) {
  Mr60bha2Processor processor;
  uint8_t distance[8] = {1};
  put_float(distance + 4, 70.0f);
  for (int i = 0; i <= 1200; ++i) {
    const double t = i / 10.0;
    const double angle = 6.283185307179586 * t;
    const double breath = (t < 14 || scenario == "breath42") ? 0.6 * std::sin(angle * 0.7) : 0;
    const double heart = (t < 14 || scenario == "heart92") ? 0.15 * std::sin(angle * 92 / 60) : 0;
    const double masked = t >= 14 && scenario == "masked42"
                              ? 0.1 * std::sin(angle * 0.7) + 0.4 * std::sin(angle * 0.15)
                              : 0;
    uint8_t phase[12];
    put_float(phase, static_cast<float>(breath + heart + masked));
    put_float(phase + 4, static_cast<float>(breath));
    put_float(phase + 8, static_cast<float>(heart));
    send(processor, FRAME_DISTANCE, distance, t);
    send(processor, FRAME_PHASE, phase, t);
    if (i > 0 && i % 20 == 0) {
      const auto out = processor.evaluate(t);
      std::printf("%s,%d,%s,%.1f,%.1f,%d\n", scenario.data(), i / 10, vital_status_str(out.status),
                  out.breath_rate, out.heart_rate, i / 20);
    }
  }
}
}  // namespace

int main() {
  std::puts("case,t,status,rate,pulse,counter");
  for (const char *name : {"flat", "heart92", "breath42", "masked42"}) run(name);
}
