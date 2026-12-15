// Replay isolated windows or consecutive decisions using the controller's parser, live gate and A-E sweep.
// Each window is length-prefixed. The estimators receive no truth or scenario IDs.
#include "research.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <iostream>

using namespace checkbaby_mr60bha2_dsp;

namespace {
void put_float(uint8_t *dst, float x) {
  uint32_t bits;
  std::memcpy(&bits, &x, sizeof(bits));
  for (int i = 0; i < 4; ++i) dst[i] = static_cast<uint8_t>(bits >> (8 * i));
}

template<size_t N>
bool packet(Mr60bha2Processor &p, uint16_t type, const uint8_t (&d)[N], double t) {
  const uint8_t h[] = {FRAME_SOF, 0, 1, 0, N, uint8_t(type >> 8), uint8_t(type)};
  for (auto v : h) p.feed(v, t);
  p.feed(calc_checksum(h, sizeof(h)), t);
  for (auto v : d) p.feed(v, t);
  return p.feed(calc_checksum(d, N), t);
}

bool report(Mr60bha2Processor &p, double end) {
  const auto out = p.evaluate(end);
  ResearchSweep sweep;
  if (sweep.begin(p, out, end, {31})) {
    unsigned steps = 0;
    do {
      if (++steps > 168 || !sweep.current(p, end)) return false;
    } while (!sweep.step());
  }
  const auto &r = sweep.result();
  std::printf("%s %u", vital_status_str(out.status), unsigned(r.samples));
  for (float v : r.rates) std::printf(" %.9g", v);
  std::putchar('\n');
  return true;
}
}  // namespace

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  int n;
  while (std::cin >> n) {
    // Negative lengths introduce a stream with multiple evaluation points.
    int first = 0, stride = 0;
    if (n < 0) {
      if (n < -1024 || !(std::cin >> first >> stride) || first < 2 || first > -n || stride < 1) return 2;
      n = -n;
    }
    if (n < 2 || n > 1024) return 2;
    Mr60bha2Processor p;
    double end = -1;
    for (int i = 0; i < n; ++i) {
      double t;
      float x;
      if (!(std::cin >> t >> x) || !std::isfinite(t) || !std::isfinite(x) ||
          t < 0 || t <= end) return 3;
      uint8_t distance[8] = {1}, phase[12]{};
      put_float(distance + 4, 70);
      put_float(phase, x);
      if (!packet(p, FRAME_DISTANCE, distance, t) || !packet(p, FRAME_PHASE, phase, t)) return 4;
      end = t;
      if ((i + 1 == n || (stride && i + 1 >= first && (i + 1 - first) % stride == 0)) &&
          !report(p, end)) return 5;
    }
  }
  return std::cin.eof() ? 0 : 1;
}

