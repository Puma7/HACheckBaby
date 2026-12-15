// Direct kernel differential test. Synthetic prior and fallback only.
#include "old.h"
#include "adaptive_lab.h"
#include <random>
#include <cstdio>
#include <cstdlib>
template <class T>
int run(T& lab, float* t, float* x, int n, float prior, float e) {
  lab.begin(t, x, n, prior, e, true);
  for (int step = 1; step < 100000; ++step)
    if (lab.step()) return step;
  std::abort();
}
bool same(float a, float b) { return a == b || (std::isnan(a) && std::isnan(b)); }
int main() {
  std::mt19937 prng(678901);
  auto u = [&]() { return float(double(prng()) / 4294967296.); };
  alpha4::AdaptiveLab a;
  checkbaby_mr60bha2_dsp::AdaptiveLab b;
  float t[256], x[256];
  int changed = 0, slower = 0, reported = 0, veto = 0, used = 0;
  long long old = 0, current = 0;
  for (int k = 0; k < 12000; ++k) {
    int fs = 8 + int(u() * 25);
    int n = std::min(256, fs * (7 + int(u() * 6)) + 1);
    float rate = 20.4f + 60.f * u(), prior = std::round(rate / 1.2f) * 1.2f, e = u() < 0.5f ? rate : NAN;
    float amp = .14f + .26f * u(), h = .05f * u(), noise = .057f * u(), onset = .2f + 1.8f * u();
    float drift = .08f * (u() - .5f), delta = (u() - .5f) * 26, slip = (u() - .5f) * 2.5f, phi = 6.28f * u();
    if (k % 2 == 0) slip = 0;
    if (k % 3 == 0) delta = 0;
    for (int i = 0; i < n; ++i) {
      t[i] = std::round(1000 * (i + 1 - n + (i == n - 1 ? 0 : .16f * (u() - .5f))) / fs) / 1000;
      float elapsed = std::max(0.f, onset + t[i]);
      float m = .104719755f * (rate * t[i] + delta * elapsed) + (elapsed > 0 ? slip : 0) + phi;
      float scale = elapsed > 0 && k % 7 == 0 ? .12f : 1.f;
      x[i] = scale * (amp * std::sin(m) + h * std::cos(2 * m)) + (2 * u() - 1) * noise + drift * t[i];
    }
    for (int i = n - 1; i >= 0; --i) x[i] -= x[0];
    int s = run(a, t, x, n, prior, e), r = run(b, t, x, n, prior, e);
    old += s;
    current += r;
    slower += r > s;
    reported += std::isfinite(a.r4);
    veto += std::isfinite(a.r2) && !std::isfinite(a.r4);
    used += std::isfinite(a.r4) && a.r2 != a.r4;
    if (!same(a.r2, b.r2) || !same(a.r4, b.r4)) {
      if (changed++ < 10) std::printf("Mismatch %d: fs %d r4 %.6f -> %.6f\n", k, fs, a.r4, b.r4);
    }
  }
  std::printf(
      "12000 windows, R4 %d, veto %d, changed R2 %d, differing outputs %d, steps %lld -> %lld, more steps "
      "%d\n",
      reported, veto, used, changed, old, current, slower);
  return changed > 0;
}
