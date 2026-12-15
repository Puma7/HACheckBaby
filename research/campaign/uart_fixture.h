// Host-only synthetic UART input for adapter replays.
#pragma once
#include "checkbaby_mr60bha2.h"
#include "esphome/core/hal.h"

#include <cmath>
#include <cstring>

using namespace checkbaby_mr60bha2_dsp;
using esphome::checkbaby_mr60bha2::CheckBabyMR60BHA2Component;

namespace {
void put(uint8_t *p, float x) {
  uint32_t bits;
  std::memcpy(&bits, &x, sizeof(bits));
  for (int i = 0; i < 4; ++i) p[i] = uint8_t(bits >> (8 * i));
}

template<size_t N>
void packet(CheckBabyMR60BHA2Component &hub, uint16_t type, const uint8_t (&d)[N]) {
  const uint8_t h[] = {FRAME_SOF, 0, 1, 0, N, uint8_t(type >> 8), uint8_t(type)};
  for (auto v : h) hub.bytes.push_back(v);
  hub.bytes.push_back(calc_checksum(h, sizeof(h)));
  for (auto v : d) hub.bytes.push_back(v);
  hub.bytes.push_back(calc_checksum(d, N));
}
}  // namespace
