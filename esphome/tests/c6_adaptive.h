// Isolated R2 diagnostic. Only for a native-approved suffix, never a live output.
#pragma once

#include <algorithm>
#include <cmath>
#include "c6_crossings.h"

namespace checkbaby_diagnostics {

struct AdaptiveScratch {
  double grid[256], smooth[256];
};

inline double quantile(const double* sorted, int n, double p) {
  const double at = p * (n - 1);
  const int i = static_cast<int>(at);
  return sorted[i] + (at - i) * (sorted[std::min(i + 1, n - 1)] - sorted[i]);
}

inline double adaptive(const Sample* s, int n, double prior, double e, AdaptiveScratch& buf) {
  if (!s || n < 30 || n > 256 || !(prior >= 19.8 && prior <= 90) ||
      (!std::isnan(e) && !(e >= 19.8 && e <= 90)))
    return NAN;
  const double end = s[n - 1].time, span = end - s[0].time;
  if (!std::isfinite(span) || span < 5) return NAN;
  int first = 0;
  double mean = 0;
  for (int i = 0; i < n; ++i) {
    if (!std::isfinite(s[i].phase) || !std::isfinite(s[i].time)) return NAN;
    if (i && (s[i].time <= s[i - 1].time || s[i].time - s[i - 1].time > 0.15)) return NAN;
    if (s[i].time - end < -5)
      first = i + 1;
    else
      mean += s[i].time - end;
  }
  mean /= n - first;
  constexpr double tau = 6.283185307179586;
  const double omega = tau * prior / 60;
  // Joint constant, drift, sine and cosine fit. Pivot the four normal equations.
  double m[4][5]{};
  for (int i = first; i < n; ++i) {
    const double t = (s[i].time - end) - mean;
    const double row[] = {1, t, std::sin(omega * t), std::cos(omega * t), s[i].phase};
    for (int j = 0; j < 4; ++j)
      for (int k = 0; k < 5; ++k) m[j][k] += row[j] * row[k];
  }
  for (int j = 0; j < 4; ++j) {
    for (int k = j + 1; k < 4; ++k)
      if (std::abs(m[k][j]) > std::abs(m[j][j])) std::swap(m[k], m[j]);
    const double pivot = m[j][j];
    if (std::abs(pivot) < 1e-10) return NAN;
    for (int k = j; k < 5; ++k) m[j][k] /= pivot;
    for (int i = 0; i < 4; ++i) {
      if (i == j) continue;
      const double scale = m[i][j];
      for (int k = j; k < 5; ++k) m[i][k] -= scale * m[j][k];
    }
  }
  auto corrected = [&](int i) { return s[i].phase - m[0][4] - m[1][4] * ((s[i].time - end) - mean); };
  int recent = 0;
  for (int i = first; i < n; ++i)
    if (s[i].time - end >= -1) buf.grid[recent++] = corrected(i);
  std::sort(buf.grid, buf.grid + recent);
  if (quantile(buf.grid, recent, 0.9) - quantile(buf.grid, recent, 0.1) < 0.10) return NAN;

  const int fs = static_cast<int>(std::nearbyint((n - 1) / span));
  if (fs < 8 || fs > 51) return e;
  const int last = 5 * fs, r = static_cast<int>(std::nearbyint(0.12 * fs));
  int right = 1;
  for (int i = 0; i <= last; ++i) {
    const double t = double(i - last) / fs;
    while (right + 1 < n && s[right].time - end < t) ++right;
    const double f = (t - (s[right - 1].time - end)) / (s[right].time - s[right - 1].time);
    buf.grid[i] = corrected(right - 1) + f * (corrected(right) - corrected(right - 1));
  }
  double kernel[13], sum = 0;
  for (int j = -r; j <= r; ++j) {
    const double z = j / (0.055 * fs);
    sum += kernel[j + r] = std::exp(-0.5 * z * z);
  }
  double* y = buf.smooth;
  double low = INFINITY, high = -INFINITY, roots[3] = {NAN, NAN, NAN};
  for (int i = r; i <= last - r; ++i) {
    y[i] = 0;
    for (int j = -r; j <= r; ++j) y[i] += buf.grid[i + j] * kernel[j + r] / sum;
    if (i >= last - fs) {
      low = std::min(low, y[i]);
      high = std::max(high, y[i]);
    }
    if (i > r && std::signbit(y[i]) != std::signbit(y[i - 1]) && y[i] != y[i - 1]) {
      roots[0] = roots[1];
      roots[1] = roots[2];
      roots[2] = (i - 1 - last - y[i - 1] / (y[i] - y[i - 1])) / fs;
    }
  }
  const double period = 60 / prior;
  if (high - low < 0.10 || !std::isfinite(roots[0]) || -roots[2] > 0.7 * period) return e;
  for (int j = 1; j <= 2; ++j) {
    const double half = roots[j] - roots[j - 1];
    if (half < 0.28 * period || half > 0.72 * period) return e;
  }
  const double zero = 60 / (roots[2] - roots[0]);
  if (!(zero >= 19.8 && zero <= 90)) return e;

  // Unwrap quadrature on the final 1.65 s. The last derivative is one-sided.
  const int b = last - r, a = last - static_cast<int>(std::floor(1.65 * fs));
  double xy = 0, xx = 0, sy = 0, yy = 0, previous = 0;
  for (int i = a; i <= b; ++i) {
    const double d = i == b ? 3 * y[i] - 4 * y[i - 1] + y[i - 2] : y[i + 1] - y[i - 1];
    const double q = d * fs / (2 * omega);
    if (std::hypot(y[i], q) <= 0.05) return e;
    double theta = std::atan2(y[i], q);
    if (i > a) theta += tau * std::nearbyint((previous - theta) / tau);
    previous = theta;
    const double t = (i - 0.5 * (a + b)) / fs;
    xy += theta * t;
    xx += t * t;
    sy += theta;
    yy += theta * theta;
  }
  const double count = b - a + 1;
  if ((yy - sy * sy / count - xy * xy / xx) / count >= 0.35 * 0.35) return e;
  const double phase = xy / xx * 60 / tau;
  if (!(phase >= 19.8 && phase <= 90) || std::abs(phase - zero) > 3) return e;
  const double result = (2 * zero + phase) / 3;
  return result / 60 * span >= 2.5 && (1.5 - result / 60) * span >= 1 ? result : e;
}

}  // namespace checkbaby_diagnostics
