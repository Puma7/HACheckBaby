// Standalone C++17 integration tests. Synthetic UART signals, no device required.
#include "research.h"

#include <cstdio>
#include <cstdlib>

using namespace checkbaby_mr60bha2_dsp;

namespace {

static_assert(sizeof(ResearchSweep) <= 4096, "Keep the diagnostic buffer bounded");
constexpr double TAU = 6.283185307179586;
constexpr ResearchConfig ALL{31};

void check(bool condition, const char *expr, int line) {
  if (!condition) {
    std::fprintf(stderr, "FAIL line %d: %s\n", line, expr);
    std::exit(1);
  }
}
#define CHECK(expr) check((expr), #expr, __LINE__)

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
  CHECK(p.feed(calc_checksum(d, N), t));
}

void feed(Mr60bha2Processor &p, double t, float total, float breath = 0) {
  uint8_t dist[8] = {1}, phase[12]{};
  put_f32(dist + 4, 70.0f);
  put_f32(phase, total);
  put_f32(phase + 4, breath);
  send(p, FRAME_DISTANCE, dist, t);
  send(p, FRAME_PHASE, phase, t);
}

// Accepted phase frames at their original timestamps, including linear drift.
Output tone(Mr60bha2Processor &p, double hz = 0.707, unsigned fs = 10, double start = 0,
            bool dedicated = false, double interference = 0) {
  for (unsigned i = 0; i <= 12 * fs; ++i) {
    const double jitter = dedicated && i && i < 12 * fs ? 0.008 * std::sin(i) : 0;
    const double t = double(i) / fs + jitter;
    const float x = 0.6 * std::sin(TAU * hz * t + 0.4) + 0.003 * t + interference * std::sin(TAU * 2.1 * t);
    feed(p, start + t, dedicated ? 0 : x, dedicated ? x : 0);
    if (!i) p.evaluate(start);
  }
  return p.evaluate(start + 12);
}

void blank(const ResearchResult &r) {
  CHECK(!r.samples && std::isnan(r.span_s) && std::isnan(r.end_s));
  for (unsigned i = 0; i < 5; ++i) CHECK(std::isnan(r.rates[i]) && std::isnan(r.fit[i]));
}

ResearchResult finish(ResearchSweep &s) {
  for (int calls = 1; calls <= 168; ++calls) {
    CHECK(s.busy());
    blank(s.result());
    if (s.step()) {
      CHECK(!s.busy() && !s.step());
      return s.result();
    }
  }
  CHECK(false);
  return {};
}

void test_snapshot_and_masks() {
  Mr60bha2Processor p;
  const auto out = tone(p);
  CHECK(out.status == VitalStatus::PERIODIC && !out.from_breath_channel);
  ResearchSweep s;
  CHECK(!s.busy() && !s.step() && !s.current(p, 12));
  CHECK(!s.begin(p, out, 12, {}));
  blank(s.result());
  CHECK(s.begin(p, out, 12, ALL));
  CHECK(s.current(p, 12));
  const auto r = finish(s);
  CHECK(s.current(p, 12) && !s.current(p, 12.31));
  CHECK(r.samples == 121 && r.span_s == 12 && r.end_s == 12);
  CHECK(r.rates[0] == out.breath_rate && std::fabs(r.rates[0] - 42) < 0.001f);
  CHECK(r.rates[1] == out.breath_fine_hz * 60 && std::fabs(r.rates[1] - 42.42) < 0.05);
  CHECK(std::isnan(r.fit[0]) && std::isnan(r.fit[1]));
  for (unsigned k = 2; k < 5; ++k) {
    CHECK(std::fabs(r.rates[k] - 42.42) < 0.03);
    CHECK(r.fit[k] > 0.999f && r.fit[k] <= 1);
  }
  for (unsigned j = 0; j < 5; ++j) {
    ResearchConfig cfg{static_cast<uint8_t>(1u << j)};
    CHECK(s.begin(p, out, 12, cfg));
    const auto single = finish(s);
    for (unsigned i = 0; i < 5; ++i) {
      CHECK(i == j ? single.rates[i] == r.rates[i] : std::isnan(single.rates[i]));
      CHECK(i == j && i >= 2 ? single.fit[i] == r.fit[i] : std::isnan(single.fit[i]));
    }
  }
  CHECK(s.begin(p, out, 12, ALL) && !s.step());
  // Overwrite the entire ring while the snapshot is still being processed.
  for (int i = 1; i <= 300; ++i) feed(p, 12 + i * 0.1, 0.0f);
  CHECK(p.evaluate(42).status != VitalStatus::PERIODIC);
  CHECK(!s.current(p, 42));
  const auto copy = finish(s);
  for (unsigned i = 0; i < 5; ++i) CHECK(copy.rates[i] == r.rates[i]);
  CHECK(!s.begin(p, out, 12, ALL));
  blank(s.result());
}

void test_limits_and_invalidation() {
  CHECK(ResearchSweep::valid_config({0, 6, 0.01f, 0.25f}));
  CHECK(ResearchSweep::valid_config({31, 12, 0.04f, 0.95f}));
  CHECK(!ResearchSweep::valid_config({32}));
  CHECK(!ResearchSweep::valid_config({81}));
  CHECK(ResearchSweep::valid_config({49}) && ResearchSweep::valid_config({113}));
  CHECK(!ResearchSweep::valid_config({1, 5}));
  CHECK(!ResearchSweep::valid_config({1, NAN}));
  CHECK(!ResearchSweep::valid_config({1, 13}));
  CHECK(!ResearchSweep::valid_config({1, 12, 0}));
  CHECK(!ResearchSweep::valid_config({1, 12, INFINITY}));
  CHECK(!ResearchSweep::valid_config({1, 12, 0.04f, NAN}));
  CHECK(!ResearchSweep::valid_config({1, 12, 0.04f, 1}));
  Mr60bha2Processor p;
  ResearchSweep s;
  const auto out = tone(p);
  CHECK(s.begin(p, out, 12, ALL) && !s.step());
  s.invalidate();
  CHECK(!s.busy() && !s.step() && !s.current(p, 12));
  blank(s.result());
  CHECK(s.begin(p, out, 12, ALL) && !s.step());
  CHECK(s.begin(p, out, 12, {1}) && s.step());
  CHECK(std::isnan(s.result().rates[2]));
  CHECK(!s.begin(p, out, 12.31, ALL));
  blank(s.result());
  CHECK(!s.begin(p, out, 11.99, ALL));
  CHECK(!s.begin(p, out, NAN, ALL));
  auto bad = out;
  bad.motion = true;
  CHECK(!s.begin(p, bad, 12, ALL));
  bad = out;
  bad.in_bed = false;
  CHECK(!s.begin(p, bad, 12, ALL));
  bad = out;
  bad.in_bed_valid = false;
  CHECK(!s.begin(p, bad, 12, ALL));
  bad = out;
  bad.phase_dsp_active = false;
  CHECK(!s.begin(p, bad, 12, ALL));
  bad = out;
  bad.status = VitalStatus::NO_MOTION;
  CHECK(!s.begin(p, bad, 12, ALL));
  bad = out;
  bad.phase_start_s = 0.05;
  CHECK(!s.begin(p, bad, 12, ALL));
  bad = out;
  bad.breath_rate = NAN;
  CHECK(!s.begin(p, bad, 12, ALL));
  CHECK(s.begin(p, out, 12, ALL) && !s.step());
  CHECK(!s.current(p, 11.99) && !s.current(p, NAN));
  feed(p, 12.1, 0);
  CHECK(s.current(p, 12.1));
  feed(p, 12.4, 0);
  CHECK(!s.current(p, 12.4));
  CHECK(!s.begin(p, p.evaluate(12.4), 12.4, ALL));

  Mr60bha2Processor moved;
  const auto periodic = tone(moved);
  CHECK(s.begin(moved, periodic, 12, ALL));
  feed(moved, 12.1, 0.0f);
  CHECK(!s.begin(moved, periodic, 12.1, ALL));  // Stale output after another frame.
  CHECK(s.begin(moved, moved.evaluate(12.1), 12.1, ALL));
  finish(s);
  feed(moved, 12.2, 2.5f);
  CHECK(!s.current(moved, 12.2));  // Motion even before the next evaluate().

  Mr60bha2Processor empty;
  CHECK(s.begin(empty, tone(empty), 12, ALL));
  const uint8_t absent[1]{};
  send(empty, FRAME_DISTANCE, absent, 12.1);
  CHECK(!s.current(empty, 12.1));
}

void test_timestamps_and_bounds() {
  ResearchSweep s;
  Mr60bha2Processor p;
  const auto out = tone(p, 0.707, 25);
  CHECK(s.begin(p, out, 12, ALL));
  const auto full = finish(s);
  CHECK(full.samples == 256 && std::fabs(full.span_s - 10.2f) < 1e-4);
  CHECK(s.begin(p, out, 12, {31, 6, 0.04f}));
  const auto short_fit = finish(s);
  CHECK(short_fit.samples == 151 && short_fit.span_s == 6);
  CHECK(short_fit.rates[0] == full.rates[0] && short_fit.rates[1] == full.rates[1]);
  for (unsigned i = 2; i < 5; ++i) {
    CHECK(std::fabs(full.rates[i] - 42.42) < 0.04);
    CHECK(std::fabs(short_fit.rates[i] - 42.42) < 0.04);
  }

  Config cfg;
  cfg.profile = Profile::ADULT;
  Mr60bha2Processor adult(cfg);
  const auto a = tone(adult, 0.43, 10, 4.5e6, true);
  CHECK(a.from_breath_channel);
  CHECK(!s.begin(adult, a, 4.5e6 + 12, {113}));
  Mr60bha2Processor secondary;
  const auto second = tone(secondary, 0.707, 10, 0, true);
  CHECK(second.from_breath_channel && second.status == VitalStatus::PERIODIC);
  CHECK(!s.begin(secondary, second, 12, {49}));
  CHECK(!s.begin(secondary, second, 12, {113}));
  Mr60bha2Processor low_band(cfg);
  const auto low = tone(low_band, 0.43);
  CHECK(!low.from_breath_channel && low.status == VitalStatus::PERIODIC);
  CHECK(!s.begin(low_band, low, 12, {113}));
  CHECK(s.begin(adult, a, 4.5e6 + 12, ALL));
  const auto long_uptime = finish(s);
  for (unsigned i = 2; i < 5; ++i) CHECK(std::fabs(long_uptime.rates[i] - 25.8) < 0.04);
  CHECK(s.begin(adult, a, 4.5e6 + 12, {16, 6}));
  CHECK(std::isnan(finish(s).rates[4]));  // Fewer than 1.5 cycles per half.

  // The chosen six-second suffix is below 8 Hz but the full live window
  // meets the cadence requirement. Do not lose the A/B observations.
  Mr60bha2Processor slow;
  for (int i = 0; i <= 105; ++i) {
    const double t = i <= 60 ? i / 10.0 : 6 + (i - 60) / 7.5;
    feed(slow, t, 0.6 * std::sin(TAU * 0.707 * t));
  }
  const auto b = slow.evaluate(12);
  CHECK(s.begin(slow, b, 12, {31, 6}));
  const auto suffix = finish(s);
  CHECK(suffix.rates[0] == b.breath_rate && suffix.rates[1] == b.breath_fine_hz * 60);
  for (unsigned i = 2; i < 5; ++i) CHECK(std::isnan(suffix.rates[i]));
}

void test_interference_and_slope() {
  ResearchSweep s;
  Mr60bha2Processor p;
  const auto out = tone(p, 0.72, 10, 0, false, 0.25);
  CHECK(s.begin(p, out, 12, ALL));
  const auto mixed = finish(s);
  CHECK(s.begin(p, out, 12, {31, 12, 0.02f, 0.95f}));
  const auto strict = finish(s);
  for (unsigned i = 2; i < 5; ++i) {
    CHECK(mixed.fit[i] > 0.8f && mixed.fit[i] < 0.9f);
    CHECK(std::isnan(strict.fit[i]) && std::isnan(strict.rates[i]));
  }
  CHECK(strict.rates[0] == mixed.rates[0] && strict.rates[1] == mixed.rates[1]);

  for (int direction : {-1, 1}) {
    Mr60bha2Processor chirp;
    for (int i = 0; i <= 120; ++i) {
      const double t = i / 10.0;
      const double phase = TAU * (0.72 * t + direction * (t - 6) * (t - 6) / 120);
      feed(chirp, t, 0.5 * std::sin(phase));
      if (!i) chirp.evaluate(t);
    }
    const auto c = chirp.evaluate(12);
    CHECK(s.begin(chirp, c, 12, ALL));
    const auto r = finish(s);
    CHECK(std::fabs(r.rates[3] - 43.2) < 0.2);                   // Window centre
    CHECK(std::fabs(r.rates[4] - (43.2 + 6 * direction)) < 0.5);  // End of window
    // At the minimum radius the true half-window peaks are outside the
    // local search. No extrapolation from clipped boundaries.
    CHECK(s.begin(chirp, c, 12, {16, 12, 0.01f}));
    CHECK(std::isnan(finish(s).rates[4]));
  }
}

}  // namespace

int main() {
  test_snapshot_and_masks();
  test_limits_and_invalidation();
  test_timestamps_and_bounds();
  test_interference_and_slope();
  std::printf("Research sweep tests passed (%zu bytes of fixed storage).\n", sizeof(ResearchSweep));
}
