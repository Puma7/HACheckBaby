// Synthetic UART replay of the actual processor. Host only; no serial device.
#include "mr60bha2_dsp.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>

namespace {
using namespace checkbaby_mr60bha2_dsp;
constexpr double tau = 6.2831853071795864769;
static_assert(sizeof(float) == 4);

void require(bool ok, const char *why) {
  if (!ok) {
    std::fprintf(stderr, "Replay error: %s\n", why);
    std::exit(1);
  }
}

void word(uint8_t *p, uint32_t v) {
  for (int i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(v >> (8*i));
}

void real(uint8_t *p, float x) {
  uint32_t v;
  std::memcpy(&v, &x, sizeof(v));
  word(p, v);
}

// Header fields are big-endian. The payload words are little-endian.
// Use a separate encoder and feed every byte through the production parser.
void frame(Mr60bha2Processor &proc, double t, uint16_t type, const uint8_t *data, uint8_t n) {
  const uint8_t header[] = {FRAME_SOF, 0, 1, 0, n, static_cast<uint8_t>(type >> 8),
                            static_cast<uint8_t>(type)};
  uint8_t sum = 0xff;
  for (const uint8_t b : header) {
    proc.feed(b, t);
    sum ^= b;
  }
  proc.feed(sum, t);
  sum = 0xff;
  for (unsigned i = 0; i < n; ++i) {
    proc.feed(data[i], t);
    sum ^= data[i];
  }
  require(proc.feed(sum, t), "frame not parsed");
}

void distance(Mr60bha2Processor &proc, double t, bool occupied) {
  uint8_t p[8]{};
  word(p, 1);
  real(p + 4, 70.0f);
  if (!occupied) p[0] = 0;
  frame(proc, t, FRAME_DISTANCE, p, occupied ? 8 : 1);
}

void gross_motion(Mr60bha2Processor &proc, double t) {
  uint8_t p[20]{};
  word(p, 1);
  real(p + 8, 0.70f);
  word(p + 12, 3);
  word(p + 16, 1);
  frame(proc, t, FRAME_TARGET_INFO, p, sizeof(p));
}

char status(const Output &out) {
  require(out.invalid_frames == 0 && out.checksum_errors == 0, "frame error");
  if (out.status == VitalStatus::PERIODIC) {
    require(out.phase_dsp_active && out.in_bed && out.in_bed_valid &&
            std::isfinite(out.breath_rate) && out.breath_rate > 0, "invalid periodic decision");
    return 'P';
  }
  if (out.status == VitalStatus::NO_MOTION) {
    require(out.breath_rate == 0 && out.phase_dsp_active && out.in_bed_valid && out.in_bed,
            "invalid quiet decision");
    return 'N';
  }
  require(std::isnan(out.breath_rate), "rate without decision");
  if (out.status == VitalStatus::UNUSABLE) return 'U';
  if (out.status == VitalStatus::GROSS_MOTION) return 'G';
  if (out.status == VitalStatus::BED_EMPTY) return 'E';
  require(false, "unexpected raw fallback");
  return '?';
}

// Output one token per trace. First character is the pre-event decision at
// 24 s, then one per 2 s evaluation during the gap and 16 s of follow-up.
std::string run(const std::string &kind, double amp, int fs, double hz, int phase,
                int offset, int gap) {
  Mr60bha2Processor proc;
  const int event = 24 * fs + offset;
  const int step = 2 * fs;
  const double angle = tau * phase / 8;
  const auto wave = [=](int tick) {
    return std::sin(tau * hz * tick / fs + angle) - std::sin(angle);
  };
  std::string decisions;
  for (int i = 0; i < event + gap + 16 * fs; ++i) {
    const int d = i - event;
    const bool during = d >= 0 && d < gap;
    const double t = static_cast<double>(i) / fs - (kind == "rollback" && d >= 0 ? 0.5 : 0.0);
    if (!during || kind == "phase_gap") {
      distance(proc, t, kind != "leave" || d < 0);
    }
    if (kind == "gross" && d == 0) gross_motion(proc, t);
    if (!during || kind == "position_gap") {
      // Anchor both sides at the same displacement. Stopping holds the
      // current value, never a jump to zero from an arbitrary phase.
      double x = d < gap ? 0.60 * wave(d - gap) : amp * wave(d - gap);
      if (kind == "onset" && d < 0) x = 0;
      if (kind == "restart" && d < 0) x = i < 16 * fs ? 0.60 * wave(i - 16 * fs) : 0;
      if (kind == "in_band") x += 0.12 * std::cos(tau * 0.55 * d / fs);
      if (kind == "out_band") x += 0.08 * std::cos(tau * 2.20 * d / fs);
      uint8_t p[12]{};  // total phase only; dedicated channels inactive
      real(p, static_cast<float>(x));
      frame(proc, t, FRAME_PHASE, p, sizeof(p));
    }
    if (i % step == 0) {
      const auto decision = status(proc.evaluate(t));
      if (i >= 24 * fs) decisions += decision;
    }
  }
  return decisions;
}
}  // namespace

int main() {
  std::string name;
  double amp, hz;
  int fs, phase, offset, gap;
  while (std::cin >> name >> amp >> fs >> hz >> phase >> offset >> gap) {
    require(fs >= 8 && fs <= 25 && offset > 0 && offset <= 2 * fs && gap >= 0 && gap <= 12 * fs,
            "invalid grid");
    std::cout << run(name, amp, fs, hz, phase, offset, gap) << '\n';
  }
  return std::cin.eof() ? 0 : 1;
}
