// Host tests use the exact diagnostic header compiled into the C6 link probe.
#include "c6_crossings.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <iostream>

using checkbaby_diagnostics::line_crossings;
using checkbaby_diagnostics::Sample;

namespace {
void check(bool pass, int line) {
  if (!pass) {
    std::fprintf(stderr, "Crossings check failed at %d\n", line);
    std::exit(1);
  }
}
#define CHECK(expr) check((expr), __LINE__)

void controls() {
  Sample samples[256]{};
  // The R2 line fit absorbs part of this clean sine. Matching the implementation
  // is a separate question from matching the injected 48 cycles/min.
  constexpr int cadence[] = {8, 10, 25, 51};
  constexpr double reference[] = {48.79286076, 48.81810804, 48.82043889, 48.82703715};
  for (int k = 0; k < 4; ++k) {
    const int fs = cadence[k];
    const int count = 5 * fs + 1;
    for (int i = 0; i < count; ++i) {
      const double t = static_cast<double>(i) / fs;
      samples[i] = {t, static_cast<float>(0.35 + 0.035 * t + 0.32 * std::sin(5.026548245743669 * t + 0.5))};
    }
    CHECK(std::abs(line_crossings(samples, count, 48) - reference[k]) < 0.001);
    CHECK(std::isnan(line_crossings(samples, count - 1, 48)));
    CHECK(std::isnan(line_crossings(samples, count, NAN)));
    CHECK(std::isnan(line_crossings(samples, count, 95)));
    samples[3].phase = INFINITY;
    CHECK(std::isnan(line_crossings(samples, count, 48)));
    samples[3].phase = 0;
    samples[3].time = samples[2].time;
    CHECK(std::isnan(line_crossings(samples, count, 48)));
  }
  CHECK(std::isnan(line_crossings(nullptr, 121, 48)));
  CHECK(std::isnan(line_crossings(samples, 257, 48)));
  for (int i = 0; i <= 120; ++i) samples[i] = {i / 10.0, 0.35f};
  CHECK(std::isnan(line_crossings(samples, 121, 48)));
  for (int i = 0; i <= 120; ++i) {
    samples[i].phase = static_cast<float>(0.32 * std::sin(5.026548245743669 * samples[i].time + 0.5));
  }
  samples[3].time += 0.065;  // 165 ms gap even outside the last five seconds.
  CHECK(std::isnan(line_crossings(samples, 121, 48)));
}
}  // namespace

int main() {
  controls();
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  Sample suffix[256];
  int count;
  while (std::cin >> count) {
    double prior;
    if (count < 1 || count > 256 || !(std::cin >> prior)) return 2;
    for (int i = 0; i < count; ++i) {
      if (!(std::cin >> suffix[i].time >> suffix[i].phase)) return 3;
    }
    const double result = line_crossings(suffix, count, prior);
    if (std::isnan(result)) std::puts("nan");
    else std::printf("%.17g\n", result);
  }
  return std::cin.eof() ? 0 : 4;
}
