// Synthetic UART replay against the actual DSP and diagnostic firmware headers.
#include "research.h"

#include <cstdio>
#include <cstdlib>
#include <vector>

using namespace checkbaby_mr60bha2_dsp;

namespace {
constexpr double TAU = 6.283185307179586;
struct Sample { double t, x; };
using Window = std::vector<Sample>;

void put_f32(uint8_t *p, float value) {
  uint32_t v;
  std::memcpy(&v, &value, sizeof(v));
  for (int i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(v >> (8 * i));
}

template<size_t N>
void send(Mr60bha2Processor &p, uint16_t type, const uint8_t (&d)[N], double t) {
  const uint8_t header[] = {FRAME_SOF, 0, 1, 0, N, uint8_t(type >> 8), uint8_t(type)};
  for (auto b : header) p.feed(b, t);
  p.feed(calc_checksum(header, 7), t);
  for (auto b : d) p.feed(b, t);
  if (!p.feed(calc_checksum(d, N), t)) std::abort();
}

void feed(Mr60bha2Processor &p, double t, float total) {
  uint8_t dist[8] = {1}, phase[12]{};
  put_f32(dist + 4, 70.0f);
  put_f32(phase, total);
  send(p, FRAME_DISTANCE, dist, t);
  send(p, FRAME_PHASE, phase, t);
}

// Original offline double-precision objective. The reference sees injected
// float samples and their UART times. The embedded code sees parser output.
double score(const Window &s, double hz, bool tapered) {
  double g[5][5]{};
  const double span = s.back().t - s.front().t;
  for (const Sample &v : s) {
    const double t = v.t - s.front().t;
    const double u = t / span;
    const double w = tapered ? 0.5 - 0.5 * std::cos(TAU * u) : 1;
    const double r[] = {1, u - 0.5, std::cos(TAU * hz * t), std::sin(TAU * hz * t), v.x};
    for (int i = 0; i < 5; ++i)
      for (int j = 0; j < 5; ++j) g[i][j] += w * r[i] * r[j];
  }
  for (int k = 0; k < 2; ++k) {
    if (g[k][k] < 1e-10) return 0;
    for (int i = k + 1; i < 5; ++i)
      for (int j = k + 1; j < 5; ++j) g[i][j] -= g[i][k] * g[k][j] / g[k][k];
  }
  const double a = g[2][2], b = g[2][3], d = g[3][3], c = g[2][4], e = g[3][4];
  const double det = a * d - b * b;
  if (det <= 1e-10 || g[4][4] <= 1e-10) return 0;
  return std::clamp((c*c*d + e*e*a - 2*b*c*e) / (det*g[4][4]), 0., 1.);
}

// Local ternary search with the same coarse seed and radius as the sweep.
double refine(const Window &s, double f, bool tapered, double radius = 0.02) {
  double lo = std::max(0.33, f - radius), hi = std::min(1.50, f + radius);
  for (int i = 0; i < 16; ++i) {
    const double l = lo + (hi - lo) / 3, h = hi - (hi - lo) / 3;
    if (score(s, l, tapered) < score(s, h, tapered)) lo = l;
    else hi = h;
  }
  return 30 * (lo + hi);  // Cycles per minute
}

double two_halves(const Window &s, double f) {
  const auto it = s.begin() + s.size() / 2;
  const Window a(s.begin(), it), b(it, s.end());
  const double ta = (a.front().t + a.back().t) / 2, tb = (b.front().t + b.back().t) / 2;
  const double r1 = refine(a, f, true, 0.085), r2 = refine(b, f, true, 0.085);
  return r2 + (r2 - r1) * (s.back().t - tb) / (tb - ta);
}

void replay(int mode, int fs, int trial) {
  // Reuse seeds across scenarios and sampling rates. Timestamp jitter affects
  // reception only, leaving the known instantaneous frequency unchanged.
  uint32_t state = (trial + 1) * 19373u;
  auto uniform = [&state]() {
    state = 1664525u * state + 1013904223u;
    return state / 4294967296.;
  };
  const double centre = 27 + 49 * uniform(), phase = TAU * uniform();
  const double p2 = TAU * uniform(), p3 = TAU * uniform();
  const int last = fs * 12, first = std::max(0, last + 1 - int(PHASE_RING_CAP));
  const double mid = (first + last) / (2. * fs);
  const double slope = mode == 3 ? 1 : mode == 4 ? -1 : 0;
  Window s;
  Mr60bha2Processor p;
  for (int i = 0; i <= last; ++i) {
    const double t = i / double(fs), jitter = 0.08 * (2 * uniform() - 1) / fs;
    const double stamp = t + (i == 0 || i == last || mode == 0 ? 0 : jitter);
    const double theta = TAU * (centre * t + 0.5 * slope * (t - mid) * (t - mid)) / 60 + phase;
    double x = 0.32 * std::sin(theta);
    if (mode != 0) x += 0.028 * (2 * uniform() - 1) + 0.09 * std::sin(TAU * 2.15 * t + p2) + 0.004 * t;
    if (mode == 2) x += 0.14 * std::sin(TAU * (centre / 60 + 0.101) * t + p3);
    feed(p, stamp, static_cast<float>(x));
    if (i >= first) s.push_back({stamp, static_cast<float>(x)});
  }
  const auto y = p.evaluate(12);
  ResearchSweep sweep;
  int slices = 0;
  double plain = NAN, tapered = NAN, endpoint = NAN;
  const bool accepted = sweep.begin(p, y, 12, {31});
  if (accepted != (y.status == VitalStatus::PERIODIC)) std::abort();
  if (accepted) {
    do {
      if (++slices > 168 || !sweep.current(p, 12)) std::abort();
    } while (!sweep.step());
    if (sweep.result().samples != s.size() || sweep.result().rates[0] != y.breath_rate) std::abort();
    plain = refine(s, y.breath_rate / 60., false);
    tapered = refine(s, y.breath_rate / 60., true);
    endpoint = two_halves(s, y.breath_rate / 60.);
  }
  const auto &r = sweep.result();
  const char *names[] = {"clean", "jitter", "neighbor", "rising", "falling"};
  std::printf("%s,%d,%d,%s,%d,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f\n",
              names[mode], fs, trial, vital_status_str(y.status), slices, centre, centre + slope * (12 - mid),
              r.rates[0], r.rates[1], r.rates[2], r.rates[3], r.rates[4], plain, tapered, endpoint);
}
}  // namespace

int main() {
  std::puts("scene,fs_hz,trial,status,slices,centre,end,A,B,C,D,E,ref_C,ref_D,ref_E");
  for (int mode = 0; mode < 5; ++mode)
    for (int fs : {10, 25})
      for (int trial = 0; trial < 240; ++trial) replay(mode, fs, trial);
}

