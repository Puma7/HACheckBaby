// Host-only synthetic UART campaign. Ground truth stays outside the estimators.
#include "research.h"

#include <cstdio>
#include <cstdlib>

using namespace checkbaby_mr60bha2_dsp;

namespace {
constexpr double TAU = 6.283185307179586;
constexpr int SECONDS = 12;
enum Scene { OFFGRID, JITTER, LINEAR, REVERSAL, NEIGHBOR, CANCEL, NOISE, STOP, IMPOSTOR };
constexpr const char *NAMES[] = {
    "offgrid", "jitter", "linear", "reversal", "neighbor", "cancel", "noise", "stop", "impostor"};

void require(bool ok, const char *what) {
  if (!ok) {
    std::fprintf(stderr, "Parameter campaign failed: %s\n", what);
    std::exit(1);
  }
}

// SplitMix64. A fresh stream per seed and sampling rate, paired across scenes.
struct Source {
  uint64_t state;
  double draw() {
    uint64_t z = (state += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return static_cast<double>((z ^ (z >> 31)) >> 11) * 0x1.0p-53;
  }
};

void put_f32(uint8_t *p, float value) {
  uint32_t bits;
  std::memcpy(&bits, &value, sizeof(bits));
  for (int i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(bits >> (8 * i));
}

template<size_t N>
void send(Mr60bha2Processor &p, uint16_t type, const uint8_t (&d)[N], double t) {
  const uint8_t header[] = {FRAME_SOF, 0, 1, 0, N, uint8_t(type >> 8), uint8_t(type)};
  for (auto b : header) p.feed(b, t);
  p.feed(calc_checksum(header, 7), t);
  for (auto b : d) p.feed(b, t);
  require(p.feed(calc_checksum(d, N), t), "frame not parsed");
}

double generate(Mr60bha2Processor &p, int seed, int fs, Scene scene) {
  Source src{static_cast<uint64_t>(seed) * 100 + static_cast<unsigned>(fs)};
  const double side = src.draw() < 0.5 ? -1 : 1;
  const int bin = 25 + int(src.draw() * 33);
  const double f = 0.02 * bin + side * (0.003 + src.draw() * 0.006);
  const double direction = src.draw() < 0.5 ? -1 : 1;
  const double phi = TAU * src.draw(), noise_phi = TAU * src.draw(), echo_phi = TAU * src.draw();
  const double slope = direction * (0.012 + src.draw() * 0.008);
  const double bend = direction * (0.060 + src.draw() * 0.060);
  const double adjacent = direction * (0.065 + src.draw() * 0.075);
  const double beat = direction * (0.025 + src.draw() * 0.045);
  uint8_t distance[8] = {1};
  put_f32(distance + 4, 70);
  for (int i = 0; i <= SECONDS * fs; ++i) {
    const double t = double(i) / fs, u = t - 6;
    const double jitter = (2 * src.draw() - 1) * 0.15 / fs;
    const double stamp = t + (scene == OFFGRID || !i || i == SECONDS * fs ? 0 : jitter);
    // Integrate f + slope*u or f + bend*u^2/36. No phase resets at the turn.
    double cycles = f * t;
    if (scene == LINEAR) cycles += slope * u * u / 2;
    if (scene == REVERSAL) cycles += bend * u * u * u / 108;
    const double phase = TAU * cycles + phi;
    const double noise = 0.02 * (2 * src.draw() - 1);
    double x = 0.30 * std::sin(phase);
    if (scene == NEIGHBOR) x += 0.18 * std::sin(phase + TAU * adjacent * t + echo_phi);
    if (scene == CANCEL) x -= 0.28 * std::sin(phase + TAU * beat * (t - SECONDS));
    if (scene == STOP && t >= 10.8) x = 0;
    if (scene != OFFGRID) x += noise + 0.05 * std::sin(TAU * 2.2 * t + noise_phi) + 0.002 * t;
    if (scene == NOISE) x = noise;
    uint8_t payload[12]{};
    put_f32(payload, static_cast<float>(x));
    send(p, FRAME_DISTANCE, distance, stamp);
    send(p, FRAME_PHASE, payload, stamp);
  }
  // An unrelated periodic source is deliberately identical to JITTER.
  if (scene == STOP || scene == NOISE || scene == IMPOSTOR) return NAN;
  return 60 * (f + (scene == LINEAR ? 6 * slope : scene == REVERSAL ? bend : 0));
}

ResearchResult estimate(const Mr60bha2Processor &p, const Output &out, const ResearchConfig &cfg) {
  ResearchSweep sweep;
  const bool accepted = sweep.begin(p, out, SECONDS, cfg);
  require(accepted == (out.status == VitalStatus::PERIODIC), "DSP gating mismatch");
  if (accepted) {
    int steps = 0;
    do {
      require(++steps <= 168 && sweep.current(p, SECONDS), "invalid or unbounded sweep");
    } while (!sweep.step());
    const auto &r = sweep.result();
    require(r.rates[0] == out.breath_rate && r.span_s <= cfg.window_s, "snapshot mismatch");
    for (int i = 2; i < 5; ++i) {
      require(std::isnan(r.rates[i]) ? std::isnan(r.fit[i]) :
              r.fit[i] >= cfg.min_fit && r.fit[i] <= 1, "invalid explained energy");
    }
  }
  return sweep.result();
}

bool same(float a, float b) {
  return a == b || (std::isnan(a) && std::isnan(b));
}

void trial(int seed, int fs, Scene scene) {
  Mr60bha2Processor processor;
  const double truth = generate(processor, seed, fs, scene);
  require(std::isfinite(truth) == (scene < NOISE), "target label");
  const Output out = processor.evaluate(SECONDS);
  const auto baseline = estimate(processor, out, {31});
  for (float window : {6.f, 9.f, 12.f}) {
    for (float radius : {0.01f, 0.02f, 0.04f}) {
      ResearchResult prior;
      for (float gate : {0.25f, 0.50f, 0.95f}) {
        const auto r = estimate(processor, out, {31, window, radius, gate});
        for (int k = 0; k < 5; ++k) {
          const float v = r.rates[k];
          require(std::isnan(v) || (v >= 19.8f && v <= 90), "out of band rate");
          if (k < 2 || (window == 12 && radius == 0.02f && gate == 0.5f))
            require(same(v, baseline.rates[k]), "controls changed baseline");
          if (gate != 0.25f && std::isfinite(v))
            require(v == prior.rates[k], "stricter fit added or changed a rate");
        }
        std::printf("%d,%d,%s,%.10g,%.0f,%.2f,%.2f", seed, fs, NAMES[scene], truth, window, radius, gate);
        for (float v : r.rates) std::printf(",%.9g", v);
        std::puts("");
        prior = r;
      }
    }
  }
}
}  // namespace

int main(int argc, char **argv) {
  require(argc == 3, "specify first seed and count");
  const int first = std::atoi(argv[1]), count = std::atoi(argv[2]);
  require(first > 0 && first <= 10000 && count > 0 && count <= 100, "seed range");
  for (int seed = first; seed < first + count; ++seed)
    for (int fs : {10, 25})
      for (int mode = OFFGRID; mode <= IMPOSTOR; ++mode) trial(seed, fs, static_cast<Scene>(mode));
}
