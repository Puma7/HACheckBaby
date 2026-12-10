// C++ smoke test linking directly against the Rust `mr60bha2-dsp` static library (`--features ffi`).
// Verifies C ABI struct sizes, zero-allocation in-place init, UART frame parsing, and DSP output.

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "checkbaby_mr60bha2_ffi.h"

namespace {

uint8_t ck(const uint8_t *d, size_t n) {
  uint8_t acc = 0;
  for (size_t i = 0; i < n; ++i) acc ^= d[i];
  return static_cast<uint8_t>(~acc);
}

std::vector<uint8_t> frame(uint16_t type, const std::vector<uint8_t> &payload) {
  std::vector<uint8_t> f;
  f.push_back(0x01);
  f.push_back(0x00);
  f.push_back(0x01);
  f.push_back(static_cast<uint8_t>(payload.size() >> 8));
  f.push_back(static_cast<uint8_t>(payload.size() & 0xFF));
  f.push_back(static_cast<uint8_t>(type >> 8));
  f.push_back(static_cast<uint8_t>(type & 0xFF));
  f.push_back(ck(f.data(), 7));
  f.insert(f.end(), payload.begin(), payload.end());
  f.push_back(ck(payload.data(), payload.size()));
  return f;
}

void push_f32(std::vector<uint8_t> &v, float x) {
  uint32_t u = 0;
  std::memcpy(&u, &x, sizeof(u));
  for (int i = 0; i < 4; ++i) v.push_back(static_cast<uint8_t>((u >> (8 * i)) & 0xFF));
}

void push_u32(std::vector<uint8_t> &v, uint32_t u) {
  for (int i = 0; i < 4; ++i) v.push_back(static_cast<uint8_t>((u >> (8 * i)) & 0xFF));
}

}  // namespace

int main() {
  if (sizeof(CheckBabyMr60bha2Config) != checkbaby_mr60bha2_config_size()) {
    std::fprintf(stderr, "Config ABI size mismatch: C++=%zu Rust=%zu\n", sizeof(CheckBabyMr60bha2Config),
                 checkbaby_mr60bha2_config_size());
    return 1;
  }
  if (sizeof(CheckBabyMr60bha2Output) != checkbaby_mr60bha2_output_size()) {
    std::fprintf(stderr, "Output ABI size mismatch: C++=%zu Rust=%zu\n", sizeof(CheckBabyMr60bha2Output),
                 checkbaby_mr60bha2_output_size());
    return 1;
  }

  const size_t proc_size = checkbaby_mr60bha2_processor_size();
  const size_t proc_align = checkbaby_mr60bha2_processor_align();
  void *mem = nullptr;
  if (posix_memalign(&mem, proc_align < sizeof(void *) ? sizeof(void *) : proc_align, proc_size) != 0) {
    return 2;
  }
  auto *proc = static_cast<CheckBabyMr60bha2Processor *>(mem);
  CheckBabyMr60bha2Config cfg = checkbaby_mr60bha2_default_config();

  // Reject invalid profile discriminant, NaN config fields, and misaligned pointers cleanly.
  CheckBabyMr60bha2Config bad_profile = cfg;
  bad_profile.profile = 99;
  if (checkbaby_mr60bha2_init(proc, &bad_profile)) {
    std::free(mem);
    return 10;
  }
  CheckBabyMr60bha2Config bad_nan = cfg;
  bad_nan.uart_timeout_s = NAN;
  if (checkbaby_mr60bha2_init(proc, &bad_nan)) {
    std::free(mem);
    return 11;
  }
  CheckBabyMr60bha2Config bad_yaw = cfg;
  bad_yaw.bed_yaw_deg = 120.0f;
  if (checkbaby_mr60bha2_init(proc, &bad_yaw)) {
    std::free(mem);
    return 17;
  }
  auto *misaligned = reinterpret_cast<CheckBabyMr60bha2Processor *>(static_cast<uint8_t *>(mem) + 1);
  if (proc_align > 1 && checkbaby_mr60bha2_init(misaligned, &cfg)) {
    std::free(mem);
    return 12;
  }

  if (!checkbaby_mr60bha2_init(proc, &cfg)) {
    std::free(mem);
    return 3;
  }
  if (checkbaby_mr60bha2_feed(proc, 0x01, NAN)) {
    std::free(mem);
    return 13;
  }
  cfg.profile = CHECKBABY_PROFILE_ADULT;
  cfg.bed_yaw_deg = 35.0f;
  if (!checkbaby_mr60bha2_set_config(proc, &cfg)) {
    std::free(mem);
    return 14;
  }
  cfg.profile = CHECKBABY_PROFILE_INFANT;
  cfg.bed_yaw_deg = 0.0f;
  if (!checkbaby_mr60bha2_set_config(proc, &cfg)) {
    std::free(mem);
    return 15;
  }

  // Feed 0x0A16 (0.72 m -> 72 cm), 0x0A14 (35.0/min), and 0xFFFF (fw 1.6.12).
  std::vector<uint8_t> dist_p;
  push_u32(dist_p, 1U);
  push_f32(dist_p, 0.72f);
  std::vector<uint8_t> breath_p;
  push_f32(breath_p, 35.0f);
  std::vector<uint8_t> fw_p = {0x01, 0x01, 0x06, 0x0C};

  for (const auto &pkt : {frame(0x0A16, dist_p), frame(0x0A14, breath_p), frame(0xFFFF, fw_p)}) {
    for (uint8_t b : pkt) {
      checkbaby_mr60bha2_feed(proc, b, 1.0);
    }
  }

  CheckBabyMr60bha2Output out{};
  if (checkbaby_mr60bha2_evaluate(proc, NAN, &out)) {
    std::free(mem);
    return 16;
  }
  if (!checkbaby_mr60bha2_evaluate(proc, 1.5, &out)) {
    std::free(mem);
    return 4;
  }
  std::free(mem);

  if (out.status != CHECKBABY_STATUS_PERIODIC || !out.in_bed_valid || !out.in_bed ||
      std::fabs(out.breath_rate - 35.0f) > 0.1f || std::fabs(out.distance_cm - 72.0f) > 0.1f ||
      !out.has_firmware || out.fw_major != 1 || out.fw_sub != 6 || out.fw_modified != 12) {
    std::fprintf(stderr, "Unexpected FFI output: status=%u breath=%.1f dist=%.1f fw=%u.%u.%u\n", out.status,
                 static_cast<double>(out.breath_rate), static_cast<double>(out.distance_cm), out.fw_major, out.fw_sub,
                 out.fw_modified);
    return 5;
  }

  std::printf("RUST FFI SMOKE TEST PASSED (processor=%zu B align=%zu B, config=%zu B, output=%zu B)\n", proc_size,
              proc_align, sizeof(CheckBabyMr60bha2Config), sizeof(CheckBabyMr60bha2Output));
  return 0;
}
