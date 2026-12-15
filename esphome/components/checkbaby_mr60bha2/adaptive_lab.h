// Diagnostic-only, resumable R2/R3/R4. The owner pins an already accepted
// suffix until completion or cancellation. No access to live processor state.
#pragma once
#include <algorithm>
#include <cmath>

namespace checkbaby_mr60bha2_dsp {
class AdaptiveLab {
 public:
  float r2 = NAN, r4 = NAN;

  void begin(const float *times, const float *phase, int count, float prior, float alternate, bool compete) {
    t_ = times;
    x_ = phase;
    n_ = count;
    prior_ = prior;
    e_ = alternate;
    compete_ = compete;
    r2 = r4 = NAN;
    stage_ = FINISHED;
    if (!t_ || !x_ || n_ < 30 || n_ > 256 || !(prior >= 19.8f && prior <= 90) ||
        (!std::isnan(e_) && !(e_ >= 19.8f && e_ <= 90)) || (n_ - 1) + 1e-4f < -8.f * t_[0] ||
        t_[n_ - 1] != 0 || !(-t_[0] >= 5 && -t_[0] <= 12))
      return;
    index_ = 0;
    first_ = 0;
    mean_ = 0;
    stage_ = CHECK;
  }

  // At most eight observations of a fit, or a bounded block of grid search.
  bool step() {
    switch (stage_) {
      case CHECK:
        check_();
        break;
      case LINE:
        line_();
        break;
      case GRID:
        interpolate_();
        break;
      case SMOOTH:
        smooth_();
        break;
      case PHASE:
        phase_();
        break;
      case FIT:
        fit_();
        break;
      case TAIL:
        prepare_tail_();
        break;
      case STEP:
      case SLIP:
      case RAMP:
      case MIXED:
        search_();
        break;
      case FINISHED:
        break;
    }
    return stage_ == FINISHED;
  }

 private:
  enum Stage { CHECK, LINE, GRID, SMOOTH, PHASE, FIT, TAIL, STEP, SLIP, RAMP, MIXED, FINISHED };
  static constexpr double TAU = 6.283185307179586;
  static constexpr float K = TAU / 60;
  Stage stage_{FINISHED};
  const float *t_, *x_;
  int n_, first_, index_, fs_, radius_, last_;
  bool compete_;
  float prior_, e_;
  double mean_, omega_, m_[4][5], grid_[256], y_[256], kernel_[13], roots_[3];
  double low_, high_, zero_, previous_, xy_, xx_, sy_, yy_;
  static double quantile_(const double *v, int n, double p) {
    double at = p * (n - 1);
    int i = int(at);
    return v[i] + (at - i) * (v[std::min(i + 1, n - 1)] - v[i]);
  }
  // UART reception time has millisecond resolution. Recover it before
  // comparing support boundaries or rounding the effective sample rate.
  double time_(int i) const { return std::round(t_[i] * 1000.f) / 1000.; }
  void check_() {
    const int stop = std::min(n_, index_ + 16);
    for (; index_ < stop; ++index_) {
      const int i = index_;
      if (!std::isfinite(t_[i]) || !std::isfinite(x_[i]) ||
          (i && !(t_[i] - t_[i - 1] >= 0.009998f && t_[i] - t_[i - 1] <= 0.150002f))) {
        stage_ = FINISHED;
        return;
      }
      if (t_[i] < -5)
        first_ = i + 1;
      else
        mean_ += time_(i);
    }
    if (index_ < n_) return;
    mean_ /= n_ - first_;
    omega_ = TAU * prior_ / 60;
    for (auto &row : m_)
      for (auto &v : row) v = 0;
    index_ = first_;
    stage_ = LINE;
  }

  template <int D, typename T>
  static bool solve_(T (&m)[D][D + 1]) {
    for (int j = 0; j < D; ++j) {
      for (int k = j + 1; k < D; ++k)
        if (std::abs(m[k][j]) > std::abs(m[j][j])) std::swap(m[k], m[j]);
      const T pivot = m[j][j];
      if (!(std::abs(pivot) > 1e-10)) return false;
      for (int k = j; k <= D; ++k) m[j][k] /= pivot;
      for (int i = 0; i < D; ++i)
        if (i != j) {
          const T scale = m[i][j];
          for (int k = j; k <= D; ++k) m[i][k] -= scale * m[j][k];
        }
    }
    return true;
  }
  double corrected_(int i) const { return x_[i] - m_[0][4] - m_[1][4] * (time_(i) - mean_); }
  void line_() {
    const int stop = std::min(n_, index_ + 8);
    for (; index_ < stop; ++index_) {
      const double u = time_(index_) - mean_;
      const double row[] = {1, u, std::sin(omega_ * u), std::cos(omega_ * u), x_[index_]};
      for (int i = 0; i < 4; ++i)
        for (int j = 0; j <= 4; ++j) m_[i][j] += row[i] * row[j];
    }
    if (index_ < n_) return;
    stage_ = FINISHED;
    if (!solve_(m_)) return;
    int recent = 0;
    for (int i = n_ - 1; i >= first_ && t_[i] >= -1; --i) grid_[recent++] = corrected_(i);
    std::sort(grid_, grid_ + recent);
    if (quantile_(grid_, recent, 0.9) - quantile_(grid_, recent, 0.1) < 0.10) return;
    fs_ = int(std::nearbyint((n_ - 1) / -time_(0)));
    if (fs_ < 8 || fs_ > 51) {
      finish_r2_(e_);
      return;
    }
    last_ = 5 * fs_;
    radius_ = int(std::nearbyint(0.12 * fs_));
    index_ = 0;
    first_ = 1;
    stage_ = GRID;
  }
  void interpolate_() {
    const int stop = std::min(last_ + 1, index_ + 8);
    for (; index_ < stop; ++index_) {
      const double t = double(index_ - last_) / fs_;
      while (first_ + 1 < n_ && time_(first_) < t) ++first_;
      const double left = time_(first_ - 1), f = (t - left) / (time_(first_) - left);
      const double v = corrected_(first_ - 1);
      grid_[index_] = v + f * (corrected_(first_) - v);
    }
    if (index_ <= last_) return;
    double sum = 0;
    for (int j = -radius_; j <= radius_; ++j) {
      double z = j / (0.055 * fs_);
      sum += kernel_[j + radius_] = std::exp(-0.5 * z * z);
    }
    for (int j = 0; j <= 2 * radius_; ++j) kernel_[j] /= sum;
    low_ = INFINITY;
    high_ = -INFINITY;
    for (auto &v : roots_) v = NAN;
    index_ = radius_;
    stage_ = SMOOTH;
  }
  void smooth_() {
    const int stop = std::min(last_ - radius_ + 1, index_ + 8);
    for (; index_ < stop; ++index_) {
      const int i = index_;
      double y = 0;
      for (int j = -radius_; j <= radius_; ++j) y += grid_[i + j] * kernel_[j + radius_];
      y_[i] = y;
      if (i >= last_ - fs_) {
        low_ = std::min(low_, y);
        high_ = std::max(high_, y);
      }
      if (i > radius_ && std::signbit(y) != std::signbit(y_[i - 1]) && y != y_[i - 1]) {
        roots_[0] = roots_[1];
        roots_[1] = roots_[2];
        roots_[2] = (i - 1 - last_ - y_[i - 1] / (y - y_[i - 1])) / fs_;
      }
    }
    if (index_ <= last_ - radius_) return;
    const double period = 60. / prior_;
    if (high_ - low_ < 0.10 || !std::isfinite(roots_[0]) || -roots_[2] > 0.7 * period) return finish_r2_(e_);
    for (int j = 1; j <= 2; ++j) {
      double half = roots_[j] - roots_[j - 1];
      if (half < 0.28 * period || half > 0.72 * period) return finish_r2_(e_);
    }
    zero_ = 60 / (roots_[2] - roots_[0]);
    if (!(zero_ >= 19.8 && zero_ <= 90)) return finish_r2_(e_);
    xy_ = xx_ = sy_ = yy_ = previous_ = 0;
    index_ = first_ = last_ - int(std::floor(1.65 * fs_));
    stage_ = PHASE;
  }
  void phase_() {
    const int b = last_ - radius_, stop = std::min(b + 1, index_ + 8);
    for (; index_ < stop; ++index_) {
      const int i = index_;
      const double d = i == b ? 3 * y_[i] - 4 * y_[i - 1] + y_[i - 2] : y_[i + 1] - y_[i - 1];
      const double q = d * fs_ / (2 * omega_);
      if (std::hypot(y_[i], q) <= 0.05) return finish_r2_(e_);
      double theta = std::atan2(y_[i], q);
      if (i > first_) theta += TAU * std::nearbyint((previous_ - theta) / TAU);
      previous_ = theta;
      double t = (i - 0.5 * (first_ + b)) / fs_;
      xy_ += theta * t;
      xx_ += t * t;
      sy_ += theta;
      yy_ += theta * theta;
    }
    if (index_ <= b) return;
    const double count = b - first_ + 1;
    const double phase = xy_ / xx_ * 60 / TAU;
    if ((yy_ - sy_ * sy_ / count - xy_ * xy_ / xx_) / count >= 0.35 * 0.35 ||
        !(phase >= 19.8 && phase <= 90) || std::abs(phase - zero_) > 3)
      return finish_r2_(e_);
    const double rate = (2 * zero_ + phase) / 3;
    finish_r2_(plausible_(rate) ? float(rate) : e_);
  }
  bool plausible_(double rate) const {
    return rate >= 19.8 && rate * -time_(0) >= 150 && (90 - rate) * -time_(0) >= 60;
  }
  void finish_r2_(float value) {
    stage_ = FINISHED;
    r2 = value;
    if (!compete_ || !std::isfinite(value)) return;
    r4 = value;
    if (n_ >= 56 && t_[0] <= -7) start_fit_(true);
  }

  // R4 requires a finite R2 but never uses the R3 value in its search.
  // Compute R3 only if R4 actually requests a fallback. R3 can retain R2,
  // but cannot withdraw it. An explicit R4 veto must never fall back.
  bool harmonic_;
  int stride_;
  int tail_, trial_, recent_, worst_, item_, delta_, best_delta_;
  float g_[6][7], beta_[6], energy_, fit_loss_, rate_, candidate_;
  float base_loss_, best_, best_end_, limit_, sum_, end_sum_, age_, offset_;
  float tail_y_[256], prefix_[257];
  float unchanged_[25], fixed_;
  // Within an offset group, older change points extend the common suffix.
  // Cache only the newest fully shifted samples, in their original sum order.
  float shared_sum_;
  int shared_index_, first_age_;
  float age_for_(int i) const {
    return harmonic_ ? (2 + i) / 10.f : (15 + 10 * i) / 100.f;
  }
  void start_fit_(bool harmonic) {
    stage_ = FIT;
    harmonic_ = harmonic;
    first_ = 0;
    fit_loss_ = INFINITY;
    while (t_[first_] < (harmonic ? -8.f : -7.f)) ++first_;
    tail_ = first_;
    while (t_[tail_] < (harmonic ? -2.f : -2.6f)) ++tail_;
    trial_ = 0;
    next_rate_();
  }
  void next_rate_() {
    // Visit the prior and nearby frequencies first to tighten the bound
    // early. Preserve the ascending grid's lower-rate tie break.
    while (trial_ <= (harmonic_ ? 80 : 48)) {
      const int j = trial_++;
      const int offset = (j & 1) ? -(j + 1) / 2 : j / 2;
      candidate_ = prior_ + offset * (harmonic_ ? 0.25f : 0.5f);
      if (candidate_ >= 19.8f && candidate_ <= 90) {
        reset_fit_(std::max(1, (tail_ - first_) / 20));
        return;
      }
    }
    const float bound = harmonic_ ? 0.032f : 0.030f;
    if (!(fit_loss_ <= bound * bound) || std::hypot(beta_[2], beta_[3]) < 0.15f) return finish_model_();
    stage_ = TAIL;
    index_ = tail_;
    prefix_[tail_] = 0;
    recent_ = 0;
    worst_ = n_ - 1;
  }
  void finish_model_() {
    if (harmonic_ && std::isfinite(r4))
      start_fit_(false);
    else
      stage_ = FINISHED;
  }
  void reset_fit_(int stride) {
    stride_ = stride;
    for (auto &row : g_)
      for (auto &v : row) v = 0;
    index_ = first_;
    energy_ = 0;
  }
  template <int D>
  void score_fit_() {
    float m[D][D + 1];
    for (int i = 0; i < D; ++i) {
      for (int j = 0; j < D; ++j) m[i][j] = g_[std::min(i, j)][std::max(i, j)];
      m[i][D] = g_[i][6];
    }
    if (!solve_(m)) {
      if (stride_ > 1) return reset_fit_(1);
      return next_rate_();
    }
    float loss = energy_;
    for (int i = 0; i < D; ++i) loss -= m[i][D] * g_[i][6];
    // A subset's minimal sum of squares is a lower bound for the full
    // sum. Keep the FULL denominator. Refit survivors in original order.
    // Allow slack for float cancellation and retain inconclusive cases.
    if (stride_ > 1) {
      const float bound = harmonic_ ? 0.032f : 0.030f;
      const float ceiling = std::min(fit_loss_, bound * bound) * (tail_ - first_);
      if (std::isfinite(loss) && loss > ceiling + 0.0001f * (1 + energy_)) return next_rate_();
      return reset_fit_(1);
    }
    loss /= (tail_ - first_);
    if (loss < fit_loss_ || (std::isfinite(loss) && loss == fit_loss_ && candidate_ < rate_)) {
      fit_loss_ = loss;
      rate_ = candidate_;
      for (int j = 0; j < 6; ++j) beta_[j] = j < D ? m[j][D] : 0;
    }
    next_rate_();
  }
  void fit_() {
    const int stop = std::min(tail_, index_ + 8 * stride_);
    const int dim = harmonic_ ? 6 : 4;
    for (; index_ < stop; index_ += stride_) {
      const float t = t_[index_], a = K * candidate_ * t, s = std::sin(a), c = std::cos(a), y = x_[index_];
      const float row[] = {1, t, s, c, 2 * s * c, c * c - s * s};
      for (int i = 0; i < dim; ++i) {
        for (int j = i; j < dim; ++j) g_[i][j] += row[i] * row[j];
        g_[i][6] += row[i] * y;
      }
      energy_ += y * y;
    }
    if (index_ < tail_) return;
    if (harmonic_)
      score_fit_<6>();
    else
      score_fit_<4>();
  }
  float error_(int i, float shift) const {
    const float a = K * rate_ * t_[i] + shift, s = std::sin(a), c = std::cos(a);
    const float d =
        tail_y_[i] - (s * beta_[2] + c * beta_[3] + 2 * s * c * beta_[4] + (c * c - s * s) * beta_[5]);
    return d * d;
  }
  void prepare_tail_() {
    const int stop = std::min(n_, index_ + 16);
    for (; index_ < stop; ++index_) {
      const int i = index_;
      tail_y_[i] = x_[i] - beta_[0] - beta_[1] * t_[i];
      prefix_[i + 1] = prefix_[i] + error_(i, 0);
      if (t_[i] >= (harmonic_ ? -0.8f : -0.2f)) {
        if (!recent_ || std::abs(tail_y_[i]) > std::abs(tail_y_[worst_])) worst_ = i;
        grid_[recent_++] = std::abs(tail_y_[i]);
      }
    }
    if (index_ < n_) return;
    if (harmonic_) {
      std::sort(grid_, grid_ + recent_);
      if (quantile_(grid_, recent_, 0.8) < 0.13) {
        // Fit a positive gain after deleting the largest impulse.
        const float shift = std::atan2(beta_[3], beta_[2]);
        float ww = 0, wz = 0, zz = 0;
        for (int i = n_ - recent_; i < n_; ++i)
          if (i != worst_) {
            const float w = std::sin(K * rate_ * t_[i] + shift), z = tail_y_[i];
            ww += w * w;
            wz += w * z;
            zz += z * z;
          }
        const float gain = wz / std::max(ww, 1e-8f);
        if (recent_ < 2 || gain < 0.035f ||
            zz - 2 * gain * wz + gain * gain * ww > 0.035f * 0.035f * (recent_ - 1))
          r4 = NAN;
        return finish_model_();
      }
    }
    // Every hypothesis at a given age has the same unchanged prefix.
    // Reuse it as a lower bound while visiting the changed suffix.
    for (int j = 0; j < (harmonic_ ? 19 : 25); ++j) {
      const auto end = std::upper_bound(t_ + tail_, t_ + n_, -age_for_(j));
      unchanged_[j] = prefix_[end - t_];
    }
    base_loss_ = prefix_[n_];
    // Above this limit even a fit just passing the final residual test
    // already beats the required mixed-model ratio. Leave a rounding margin.
    const float cap = harmonic_ ? 0.034f * 0.034f / 0.60f : 0.035f * 0.035f;
    best_ = std::min(base_loss_, (cap + 1e-6f) * (n_ - tail_));
    best_delta_ = 0;
    best_end_ = 0;
    stage_ = STEP;
    first_age_ = 0;
    item_ = 0;
    index_ = -1;
  }
  void search_() {
    // Work backwards and stop as soon as the partial sum cannot win.
    // Before the change the residual is exactly the no-change prefix.
    const int ages = harmonic_ ? 19 : 25;
    const int count = ages * (stage_ == STEP ? 29 : stage_ == MIXED ? 15 * 17 : 65);
    for (int budget = 0; budget < 32; ++budget) {
      if (index_ < 0) {
        if (item_ == count) return next_grid_();
        const int group = item_ / ages;
        const int age_index = item_ % ages;
        if (age_index == 0) {
          shared_sum_ = 0;
          shared_index_ = n_ - 1;
          // Pure steps and pure slips have already competed. Neither
          // can beat the stricter threshold of the mixed grid.
          if (stage_ == MIXED && (group / 17 == 7 || group % 17 == 8)) {
            item_ += ages;
            continue;
          }
        }
        // All remaining ages share this suffix. A fully consumed tail
        // or a suffix already over budget rules out the entire group.
        if (shared_index_ < tail_ || shared_sum_ > best_) {
          item_ += ages - age_index;
          continue;
        }
        // Prefix losses decrease with age and the best loss never rises
        // within one model, so previously rejected ages stay rejected.
        if (age_index < first_age_) {
          item_ += first_age_ - age_index;
          continue;
        }
        ++item_;
        fixed_ = unchanged_[age_index];
        if (fixed_ > best_) {
          first_age_ = age_index + 1;
          if (first_age_ == ages) return next_grid_();
          continue;
        }
        age_ = age_for_(age_index);
        delta_ = stage_ == STEP ? group - 14 : stage_ == MIXED ? 2 * (group / 17) - 14 : 0;
        offset_ = stage_ == STEP ? 0 : stage_ == MIXED ? ((group % 17) - 8) / 10.f : (group - 32) / 20.f;
        sum_ = shared_sum_;
        end_sum_ = 0;
        index_ = shared_index_;
        if (sum_ + fixed_ > best_) {
          index_ = -1;
          continue;
        }
      }
      const float elapsed = t_[index_] + age_;
      if (elapsed > 0) {
        const float shift =
            K * delta_ * elapsed + offset_ * (stage_ == RAMP ? std::min(1.f, elapsed / 0.3f) : 1.f);
        const float sq = error_(index_, shift);
        sum_ += sq;
        if (stage_ == SLIP || (stage_ == RAMP && elapsed >= 0.3f)) {
          shared_sum_ = sum_;
          shared_index_ = index_ - 1;
        }
        if (t_[index_] >= -0.2f) end_sum_ += sq;
        if (sum_ + fixed_ > best_) {
          index_ = -1;
          continue;
        }
        if (--index_ >= tail_) continue;
      } else {
        sum_ += prefix_[index_ + 1];
        if (!harmonic_ && index_ >= n_ - recent_) end_sum_ += prefix_[index_ + 1] - prefix_[n_ - recent_];
      }
      if (sum_ < best_ || (sum_ == best_ && (stage_ == SLIP || stage_ == RAMP))) {
        best_ = sum_;
        best_end_ = end_sum_;
        best_delta_ = delta_;
      }
      index_ = -1;
    }
  }
  void next_grid_() {
    const int size = n_ - tail_;
    if (!harmonic_) {
      if (std::abs(best_delta_) >= 4 && plausible_(rate_ + best_delta_) && best_ <= 0.75f * base_loss_ &&
          best_ <= 0.035f * 0.035f * size && best_end_ <= 0.045f * 0.045f * recent_)
        r4 = rate_ + best_delta_;
      return finish_model_();
    }
    item_ = 0;
    if (stage_ == STEP) {
      // A slip can only remove the step. If it is already absent and
      // the mixed model is excluded, no remaining grid can change the rate.
      if ((best_delta_ == 0 || best_ > 0.75f * base_loss_) && best_ <= 0.026f * 0.026f * size) {
        if (!plausible_(rate_)) return finish_model_();
        r4 = rate_;
        stage_ = FINISHED;
        return;
      }
      stage_ = SLIP;
      return;
    }
    if (stage_ == SLIP) {
      stage_ = RAMP;
      return;
    }
    if (stage_ == RAMP) {
      if (best_ > 0.75f * base_loss_) best_delta_ = 0;
      if (best_ > 0.026f * 0.026f * size) {
        limit_ = best_;
        trial_ = best_delta_;
        best_ *= 0.60f;
        stage_ = MIXED;
        return;
      }
    } else if (!(best_ < 0.60f * limit_)) {
      best_ = limit_;
      best_delta_ = trial_;
    }
    if (best_ <= 0.034f * 0.034f * size && plausible_(rate_ + best_delta_)) {
      r4 = rate_ + best_delta_;
      stage_ = FINISHED;
    } else {
      finish_model_();
    }
  }
};
static_assert(sizeof(AdaptiveLab) <= 8192, "Bound static adaptive workspace");
}  // namespace checkbaby_mr60bha2_dsp
