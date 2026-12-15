// Diagnostic comparisons for the MR60BHA2 phase channel. No HA or ESPHome
// dependencies. A sweep cannot write to the processor or qualify a live rate.
#pragma once

#include "mr60bha2_dsp.h"

namespace checkbaby_mr60bha2_dsp {

struct ResearchConfig {
  uint8_t mask = 0;            // A..E bits or paired presets 49 / 113. Off at startup.
  float window_s = 12.0f;      // Maximum suffix for the experimental fits C..E.
  float radius_hz = 0.02f;     // Local search about A. Short halves use a wider search.
  float min_fit = 0.5f;        // Explained detrended energy, not a medical confidence.
};

struct ResearchResult {
  float rates[5] = {NAN, NAN, NAN, NAN, NAN};  // Movements per minute.
  float fit[5] = {NAN, NAN, NAN, NAN, NAN};    // C/D fit fraction, E weaker half.
  float span_s = NAN;                          // Actual C..E input support.
  uint16_t samples = 0;
  double end_s = NAN;
};

class ResearchSweep {
 public:
  static bool valid_config(const ResearchConfig &cfg) {
    // Comparisons reject NaN and infinity as well as out-of-domain settings.
    return (cfg.mask <= 31 || cfg.mask == 49 || cfg.mask == 113) && cfg.window_s >= 6 && cfg.window_s <= 12 &&
           cfg.radius_hz >= 0.01f && cfg.radius_hz <= 0.04f &&
           cfg.min_fit >= 0.25f && cfg.min_fit <= 0.95f;
  }

  void invalidate() {
    busy_ = false;
    pending_ = ResearchResult{};
    result_ = ResearchResult{};
  }

  const float *times() const { return time_; }
  const float *phase() const { return x_; }
  bool busy() const { return busy_; }
  const ResearchResult &result() const { return result_; }

  // Check before taking a slice and while displaying a completed sweep. The
  // caller also owns the deadline and invalidates on control changes.
  bool current(const Mr60bha2Processor &processor, double now_s) const {
    const double end = busy_ ? pending_.end_s : result_.end_s;
    return std::isfinite(end) && processor.phase_current(end, now_s);
  }

  // Call with the output of the current evaluate(). The snapshot must not
  // cross calibration, motion, loss of a source, or a new acquisition epoch.
  // Keep this object on the component, not on the loop stack.
  bool begin(const Mr60bha2Processor &processor, const Output &out, double now_s,
             const ResearchConfig &cfg) {
    invalidate();
    const size_t count = processor.phase_sample_count();
    if (!valid_config(cfg) || !cfg.mask || !std::isfinite(now_s) ||
        !std::isfinite(out.phase_start_s) || !std::isfinite(out.phase_end_s) ||
        out.status != VitalStatus::PERIODIC || !out.phase_dsp_active ||
        !out.in_bed_valid || !out.in_bed || out.motion ||
        count < 16 || count > PHASE_RING_CAP || out.phase_end_s > now_s ||
        processor.phase_sample(count - 1).t_s != out.phase_end_s ||
        !processor.phase_current(out.phase_end_s, now_s)) {
      return false;
    }
    const bool infant = processor.config().profile == Profile::INFANT;
    // The adaptive trials only model total phase in the higher frequency band.
    if (cfg.mask > 31 && (!infant || out.from_breath_channel)) return false;
    low_ = infant ? 0.33f : 0.15f;
    high_ = infant ? 1.50f : 0.60f;
    heart_low_ = infant ? 1.50f : 0.80f;
    base_ = out.breath_rate / 60.0f;
    const float full_span = static_cast<float>(out.phase_end_s - out.phase_start_s);
    if (!(full_span >= 5 && base_ >= low_ && base_ <= high_)) return false;

    // Copy only the winning channel. Times are local to the end of the
    // window, preserving precision across long uptimes. The DSP may feed
    // more UART frames while the fit runs without changing any input here.
    size_t i = 0;
    while (i < count && processor.phase_sample(i).t_s < out.phase_start_s) ++i;
    if (i == count || processor.phase_sample(i).t_s != out.phase_start_s) return false;
    const size_t first = i;
    const double cutoff = out.phase_end_s - cfg.window_s;
    size_t n = 0;
    float reference = 0;
    double previous = out.phase_start_s;
    for (; i < count; ++i) {
      const auto &p = processor.phase_sample(i);
      if (i != first && !(p.t_s - previous >= 0.01 && p.t_s - previous <= 0.15)) return false;
      previous = p.t_s;
      if (p.t_s < cutoff) continue;
      const float y = out.from_breath_channel ? p.breath_phase : p.unwrapped_total;
      if (!std::isfinite(y)) return false;
      if (n == 0) reference = y;
      x_[n] = y - reference;
      if (!std::isfinite(x_[n])) return false;
      time_[n] = static_cast<float>(p.t_s - out.phase_end_s);
      ++n;
    }
    if (n < 16 || -time_[0] < 5.0f) return false;
    cfg_ = cfg;
    pending_.samples = static_cast<uint16_t>(n);
    pending_.span_s = -time_[0];
    pending_.end_s = out.phase_end_s;
    // A and B are observations of the live search, with its own full window.
    if (cfg.mask & 1) pending_.rates[0] = out.breath_rate;
    if ((cfg.mask & 2) && plausible_(out.breath_fine_hz, full_span)) {
      pending_.rates[1] = out.breath_fine_hz * 60;
    }
    first_hz_ = NAN;
    // A shorter suffix may be too sparsely sampled for the fits even
    // though the full DSP window used by A/B was accepted.
    stage_ = DONE;
    if (static_cast<float>(n - 1) + 1e-4f >= 8.0f * pending_.span_s) {
      stage_ = 1;
      next_stage_();
    }
    busy_ = true;
    return true;
  }

  // One slice processes at most 32 original observations. Each fit uses two
  // three-point parabolas plus one evaluation at the refined frequency.
  // Call between UART service passes and cancel on a missed deadline.
  // True is returned exactly once, when a whole snapshot becomes visible.
  bool step() {
    if (!busy_) return false;
    if (stage_ < DONE) {
      const size_t stop = std::min(end_, cursor_ + 32);
      for (; cursor_ < stop; ++cursor_) accumulate_(cursor_);
      if (cursor_ < end_) return false;
      if (!next_probe_(score_())) next_stage_();
    }
    if (stage_ < DONE) return false;
    result_ = pending_;
    busy_ = false;
    return true;
  }

 private:
  static constexpr unsigned DONE = 6;
  bool plausible_(float f, float span) const {
    return f >= low_ && f <= high_ && f * span >= 2.5f && (heart_low_ - f) * span >= 1;
  }

  void next_stage_() {
    // 2 = C rectangular fit, 3 = D Hann fit, 4 and 5 = E's two Hann fits.
    while (++stage_ < DONE) {
      if (!(cfg_.mask & (1u << std::min(stage_, 4u)))) continue;
      if (stage_ == 5 && !std::isfinite(first_hz_)) continue;
      const size_t n = pending_.samples;
      start_ = stage_ == 5 ? n / 2 : 0;
      end_ = stage_ == 4 ? n / 2 : n;
      const float span = time_[end_ - 1] - time_[start_];
      if (static_cast<float>(end_ - start_ - 1) + 1e-4f < 8.0f * span) continue;
      if (span * base_ < (stage_ >= 4 ? 1.5f : 2.5f)) continue;
      midpoint_ = (time_[start_] + time_[end_ - 1]) * 0.5f;
      inv_span_ = 1.0f / span;
      const float r = stage_ >= 4 ? std::min(0.12f, 4.25f * cfg_.radius_hz) : cfg_.radius_hz;
      left_ = std::max(low_, base_ - r);
      right_ = std::min(high_, base_ + r);
      probe_ = 0;
      reset_probe_(left_);
      return;
    }
  }

  void reset_probe_(float f) {
    hz_ = f;
    cursor_ = start_;
    std::memset(gram_, 0, sizeof(gram_));
  }

  void accumulate_(size_t i) {
    const float dt = time_[i] - midpoint_;
    const float u = dt * inv_span_;
    if (probe_ == 0) weight_[i] = stage_ == 2 ? 1.0f : 0.5f + 0.5f * std::cos(kTwoPi * u);
    const float angle = kTwoPi * hz_ * dt;
    const float row[5] = {1, u, std::cos(angle), std::sin(angle), x_[i]};
    for (size_t r = 0; r < 5; ++r) {
      const float w = weight_[i] * row[r];
      for (size_t c = r; c < 5; ++c) gram_[r][c] += w * row[c];
    }
  }

  // Weighted least squares for intercept, slope, cosine and sine at the
  // actual UART reception times. Eliminate intercept and slope jointly
  // from data and basis. Keep the cross term of the nonorthogonal pair.
  float score_() {
    auto &g = gram_;
    for (size_t k = 0; k < 2; ++k) {
      if (!(g[k][k] > 1e-6f)) return NAN;
      for (size_t i = k + 1; i < 5; ++i) {
        const float q = g[k][i] / g[k][k];
        for (size_t j = i; j < 5; ++j) g[i][j] -= q * g[k][j];
      }
    }
    const float a = g[2][2], b = g[2][3], d = g[3][3], c = g[2][4], e = g[3][4];
    const float det = a * d - b * b;
    if (!(det > 1e-6f * a * d && g[4][4] > 1e-8f * g[0][0])) return NAN;
    const float score = (c * c * d - 2 * b * c * e + e * e * a) / (det * g[4][4]);
    return std::isfinite(score) && score <= 1.001f ? std::min(1.0f, score) : NAN;
  }

  // A peak outside the search interval, a flat curve or a singular fit
  // is a reason to abstain. Never clip a reported rate to the band edge.
  bool next_probe_(float score) {
    if (!std::isfinite(score)) return false;
    if (probe_ == 6) {
      store_fit_(score);
      return false;
    }
    const float mid = (left_ + right_) * 0.5f;
    const unsigned index = probe_++ % 3;
    values_[index] = score;
    if (index < 2) {
      reset_probe_(index == 0 ? mid : right_);
      return true;
    }
    const float curvature = 2 * values_[1] - values_[0] - values_[2];
    if (!(curvature > 1e-6f)) return false;
    const float width = right_ - left_;
    const float peak = mid + 0.25f * width * (values_[2] - values_[0]) / curvature;
    if (!(peak > left_ && peak < right_)) return false;
    if (probe_ == 3) {
      left_ = std::max(left_, peak - 0.125f * width);
      right_ = std::min(right_, peak + 0.125f * width);
      reset_probe_(left_);
    } else {
      reset_probe_(peak);
    }
    return true;
  }

  void store_fit_(float score) {
    if (score < cfg_.min_fit) return;
    float f = hz_;
    if (stage_ >= 4) {
      if (hz_ < low_ || hz_ > high_ || hz_ < 1.5f * inv_span_) return;
      if (stage_ == 4) {
        first_hz_ = hz_;
        first_time_ = midpoint_;
        first_score_ = score;
        return;
      }
      // Time zero is the final sample. Extrapolation assumes a linear
      // frequency change and can fail in the presence of a second tone.
      f += (hz_ - first_hz_) * (-midpoint_) / (midpoint_ - first_time_);
      score = std::min(first_score_, score);
    }
    if (!plausible_(f, pending_.span_s)) return;
    const size_t index = std::min(stage_, 4u);
    pending_.rates[index] = 60 * f;
    pending_.fit[index] = score;
  }

  // Fixed storage, no heap allocations or sample-sized arrays on the stack.
  float time_[PHASE_RING_CAP], x_[PHASE_RING_CAP], weight_[PHASE_RING_CAP];
  float gram_[5][5], values_[3];
  ResearchConfig cfg_{};
  ResearchResult result_{}, pending_{};
  size_t cursor_, start_, end_;
  float low_, high_, heart_low_, base_, left_, right_, midpoint_, inv_span_, hz_;
  float first_hz_, first_time_, first_score_;
  unsigned stage_, probe_;
  bool busy_ = false;
};

}  // namespace checkbaby_mr60bha2_dsp
