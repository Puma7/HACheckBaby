// Build-only port of the R2 "line" diagnostic. A caller must first select a
// native suffix. No interaction with the controller or its observation state.
#pragma once

#include <cmath>
#include <cstddef>

namespace checkbaby_diagnostics {

struct Sample {
  double time;
  float phase;
};

inline double line_crossings(const Sample *samples, std::size_t count, double prior) {
  if (!samples || count < 30 || count > 256 || !(prior >= 19.8 && prior <= 90)) return NAN;
  const double end = samples[count - 1].time;
  const double span = end - samples[0].time;
  if (!std::isfinite(span) || span < 5) return NAN;
  const int fs = static_cast<int>(std::nearbyint((count - 1) / span));
  // At least 5 seconds and at most 256 observations imply at most 51 Hz.
  if (fs < 8 || fs > 51) return NAN;

  std::size_t first = 0;
  double time_mean = 0, phase_mean = 0;
  for (std::size_t i = 0; i < count; ++i) {
    const auto &s = samples[i];
    if (!std::isfinite(s.time) || !std::isfinite(s.phase)) return NAN;
    if (i) {
      const double gap = s.time - samples[i - 1].time;
      if (gap <= 0 || gap > 0.15) return NAN;
    }
    if (s.time - end < -5) {
      first = i + 1;
    } else {
      time_mean += s.time - end;
      phase_mean += s.phase;
    }
  }
  time_mean /= count - first;
  phase_mean /= count - first;
  double cross = 0, square = 0;
  for (std::size_t i = first; i < count; ++i) {
    const double t = (samples[i].time - end) - time_mean;
    cross += t * (samples[i].phase - phase_mean);
    square += t * t;
  }
  if (!(square > 0)) return NAN;
  const double slope = cross / square;

  // Five seconds on a uniform grid. Keep just the short symmetric kernel
  // and its input ring. Both incomplete edges are dropped, as in R2.
  const int radius = static_cast<int>(std::nearbyint(0.12 * fs));
  if (radius < 1 || radius > 6) return NAN;
  const int width = 2 * radius + 1;
  double kernel[13], ring[13];
  double weight = 0;
  for (int j = 0; j < width; ++j) {
    const double z = (j - radius) / (0.055 * fs);
    kernel[j] = std::exp(-0.5 * z * z);
    weight += kernel[j];
  }
  std::size_t right = 1;
  int next = 0;
  double low = INFINITY, high = -INFINITY, previous = NAN;
  double roots[3] = {NAN, NAN, NAN};
  for (int index = -5 * fs; index <= 0; ++index) {
    const double grid = static_cast<double>(index) / fs;
    while (right + 1 < count && samples[right].time - end < grid) ++right;
    const auto &a = samples[right - 1];
    const auto &b = samples[right];
    const double ratio = (grid - (a.time - end)) / (b.time - a.time);
    const double x = a.phase + ratio * (static_cast<double>(b.phase) - a.phase);
    ring[next] = x - phase_mean - slope * (grid - time_mean);
    next = (next + 1) % width;
    if (index + 5 * fs < width - 1) continue;

    double y = 0;
    for (int j = 0; j < width; ++j) y += ring[(next + j) % width] * kernel[j];
    y /= weight;
    const int center = index - radius;
    if (center >= -fs) {
      if (y < low) low = y;
      if (y > high) high = y;
    }
    if (std::isfinite(previous) && previous != y && std::signbit(previous) != std::signbit(y)) {
      roots[0] = roots[1];
      roots[1] = roots[2];
      roots[2] = (center - 1 - previous / (y - previous)) / fs;
    }
    previous = y;
  }
  const double period = 60 / prior;
  if (high - low < 0.10 || !std::isfinite(roots[0]) || -roots[2] > 0.7 * period) return NAN;
  for (int j = 1; j <= 2; ++j) {
    const double half = roots[j] - roots[j - 1];
    if (half < 0.28 * period || half > 0.72 * period) return NAN;
  }
  const double rate = 60 / (roots[2] - roots[0]);
  return rate >= 19.8 && rate <= 90 ? rate : NAN;
}

}  // namespace checkbaby_diagnostics
