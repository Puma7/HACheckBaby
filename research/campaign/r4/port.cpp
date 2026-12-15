// Host-only numerical checks on accepted suffixes. -1 encodes unavailable E.
#include "c6_adaptive.h"
#include <cstdio>
#include <iostream>

using namespace checkbaby_diagnostics;

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  AdaptiveScratch scratch{};
  Sample s[256]{};
  for (int i = 0; i <= 120; ++i) {
    const double t = i / 10.0;
    s[i] = {t, static_cast<float>(0.35 + 0.035 * t + 0.32 * std::sin(5.026548245743669 * t + 0.5))};
  }
  if (!(std::abs(adaptive(s, 121, 48, NAN, scratch) - 48) < 0.5)) return 1;
  if (!std::isnan(adaptive(nullptr, 121, 48, 48, scratch)) ||
      !std::isnan(adaptive(s, 257, 48, 48, scratch)) || !std::isnan(adaptive(s, 30, 48, 48, scratch)) ||
      !std::isnan(adaptive(s, 121, NAN, 48, scratch)))
    return 2;
  s[2].time = 0.1;
  if (!std::isnan(adaptive(s, 121, 48, 48, scratch))) return 3;
  s[2].time = 0.2;
  s[3].phase = INFINITY;
  if (!std::isnan(adaptive(s, 121, 48, 48, scratch))) return 4;
  for (auto& v : s) v.phase = 0.1f;
  if (!std::isnan(adaptive(s, 121, 48, 48, scratch))) return 5;
  int n;
  while (std::cin >> n) {
    double prior, e;
    if (n < 1 || n > 256 || !(std::cin >> prior >> e)) return 6;
    for (int i = 0; i < n; ++i)
      if (!(std::cin >> s[i].time >> s[i].phase)) return 7;
    const double result = adaptive(s, n, prior, e == -1 ? NAN : e, scratch);
    if (std::isnan(result))
      std::puts("nan");
    else
      std::printf("%.17g\n", result);
  }
  return std::cin.eof() ? 0 : 8;
}
