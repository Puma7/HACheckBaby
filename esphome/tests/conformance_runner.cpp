// C++17 conformance runner for esphome/components/checkbaby_mr60bha2/mr60bha2_dsp.h.
// Executes the exact same scenario file as `firmware-rs/crates/mr60bha2-cli conformance`
// and prints identical canonical lines so CI can diff C++ vs. Rust output directly.

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#include "mr60bha2_dsp.h"

using namespace checkbaby_mr60bha2_dsp;

namespace {

void append_u16_be(std::vector<uint8_t> &v, uint16_t x) {
  v.push_back(static_cast<uint8_t>((x >> 8) & 0xFF));
  v.push_back(static_cast<uint8_t>(x & 0xFF));
}

void append_u16_le(std::vector<uint8_t> &v, uint16_t x) {
  v.push_back(static_cast<uint8_t>(x & 0xFF));
  v.push_back(static_cast<uint8_t>((x >> 8) & 0xFF));
}

void append_u32_le(std::vector<uint8_t> &v, uint32_t x) {
  v.push_back(static_cast<uint8_t>(x & 0xFF));
  v.push_back(static_cast<uint8_t>((x >> 8) & 0xFF));
  v.push_back(static_cast<uint8_t>((x >> 16) & 0xFF));
  v.push_back(static_cast<uint8_t>((x >> 24) & 0xFF));
}

void append_i32_le(std::vector<uint8_t> &v, int32_t x) {
  uint32_t u = 0;
  std::memcpy(&u, &x, sizeof(u));
  append_u32_le(v, u);
}

void append_f32_le(std::vector<uint8_t> &v, float x) {
  uint32_t u = 0;
  std::memcpy(&u, &x, sizeof(u));
  append_u32_le(v, u);
}

void feed_encoded(Mr60bha2Processor &proc, uint16_t frame_type, const std::vector<uint8_t> &payload, double t_s) {
  std::vector<uint8_t> frame;
  frame.reserve(9 + payload.size());
  frame.push_back(FRAME_SOF);
  append_u16_be(frame, 0x0001);
  append_u16_be(frame, static_cast<uint16_t>(payload.size()));
  append_u16_be(frame, frame_type);
  frame.push_back(calc_checksum(frame.data(), 7));
  frame.insert(frame.end(), payload.begin(), payload.end());
  frame.push_back(calc_checksum(payload.data(), payload.size()));
  for (uint8_t b : frame) {
    proc.feed(b, t_s);
  }
}

std::string fmt_opt_f32(float v) {
  if (!std::isfinite(v)) {
    return "nan";
  }
  const float clean = (std::fabs(v) < 0.05f) ? 0.0f : v;
  char buf[32];
  std::snprintf(buf, sizeof(buf), "%.1f", static_cast<double>(clean));
  return std::string(buf);
}

int hex_nibble(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
  if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
  return -1;
}

}  // namespace

int main(int argc, char **argv) {
  if (argc != 2) {
    std::fprintf(stderr, "usage: %s <conformance_scenarios.txt>\n", argv[0]);
    return 1;
  }
  std::ifstream in(argv[1]);
  if (!in) {
    std::fprintf(stderr, "error: cannot open %s\n", argv[1]);
    return 1;
  }

  std::string scenario = "default";
  Mr60bha2Processor proc;
  std::string line;
  while (std::getline(in, line)) {
    const size_t first = line.find_first_not_of(" \t\r\n");
    if (first == std::string::npos || line[first] == '#') {
      continue;
    }
    std::istringstream iss(line.substr(first));
    std::string cmd;
    iss >> cmd;

    if (cmd == "SCENARIO") {
      iss >> scenario;
      proc = Mr60bha2Processor{};
    } else if (cmd == "PROFILE") {
      std::string p;
      iss >> p;
      proc.set_profile(p == "adult" ? Profile::ADULT : Profile::INFANT);
    } else if (cmd == "LEAVE_DELAY") {
      float v = 60.0f;
      iss >> v;
      proc.config().leave_delay_s = v;
    } else if (cmd == "ENTER_DELAY") {
      float v = 10.0f;
      iss >> v;
      proc.config().enter_delay_s = v;
    } else if (cmd == "BED_ZONE") {
      float x0 = -45.0f, x1 = 45.0f, y0 = 25.0f, y1 = 120.0f;
      iss >> x0 >> x1 >> y0 >> y1;
      proc.set_bed_zone(x0, x1, y0, y1);
    } else if (cmd == "BED_YAW") {
      float deg = 0.0f;
      iss >> deg;
      proc.set_bed_yaw_deg(deg);
    } else if (cmd == "BED_WINDOW") {
      // Use the distance window instead of the rectangle.
      float lo = 25.0f, hi = 130.0f;
      iss >> lo >> hi;
      proc.config().use_2d_zone = false;
      proc.set_distance_window(lo, hi);
    } else if (cmd == "RAW_HEX") {
      double t_s = 0.0;
      std::string hex;
      iss >> t_s >> hex;
      if (hex.size() % 2 != 0) return 2;
      for (size_t i = 0; i < hex.size(); i += 2) {
        int hi = hex_nibble(hex[i]);
        int lo = hex_nibble(hex[i + 1]);
        if (hi < 0 || lo < 0) return 2;
        proc.feed(static_cast<uint8_t>((hi << 4) | lo), t_s);
      }
    } else if (cmd == "PHASE") {
      double t_s = 0.0;
      float total = 0.0f, breath = 0.0f, heart = 0.0f;
      iss >> t_s >> total >> breath >> heart;
      std::vector<uint8_t> p;
      append_f32_le(p, total);
      append_f32_le(p, breath);
      append_f32_le(p, heart);
      feed_encoded(proc, FRAME_PHASE, p, t_s);
    } else if (cmd == "PHASE_SINE") {
      double t_start = 0.0, dt_s = 0.1;
      uint32_t count = 0;
      float b_amp = 0.0f, b_hz = 0.0f, h_amp = 0.0f, h_hz = 0.0f, tx = 0.0f, ty = 0.65f;
      iss >> t_start >> count >> dt_s >> b_amp >> b_hz >> h_amp >> h_hz >> tx >> ty;
      for (uint32_t i = 0; i < count; ++i) {
        const double t = t_start + static_cast<double>(i) * dt_s;
        if (i % 5 == 0) {
          std::vector<uint8_t> tp;
          append_u32_le(tp, 1U);
          append_f32_le(tp, tx);
          append_f32_le(tp, ty);
          append_i32_le(tp, 0);
          append_i32_le(tp, 1);
          feed_encoded(proc, FRAME_TARGET_INFO, tp, t);
        }
        const float tf = static_cast<float>(t);
        const float total = b_amp * std::sin(kTwoPi * b_hz * tf) + h_amp * std::sin(kTwoPi * h_hz * tf);
        std::vector<uint8_t> pp;
        append_f32_le(pp, total);
        append_f32_le(pp, 0.0f);
        append_f32_le(pp, 0.0f);
        feed_encoded(proc, FRAME_PHASE, pp, t);
      }
    } else if (cmd == "CHANNELS") {
      // Both phase channels with their own tone, and an evaluation every 2 s that is not printed.
      double t_start = 0.0, dt_s = 0.1, evaluated = 0.0;
      uint32_t count = 0;
      float a_amp = 0.0f, a_hz = 0.0f, b_amp = 0.0f, b_hz = 0.0f;
      iss >> t_start >> count >> dt_s >> a_amp >> a_hz >> b_amp >> b_hz;
      evaluated = t_start;
      for (uint32_t i = 0; i < count; ++i) {
        const double t = t_start + static_cast<double>(i) * dt_s;
        const float tf = static_cast<float>(t);
        std::vector<uint8_t> dp, pp;
        append_u32_le(dp, 1U);
        append_f32_le(dp, 70.0f);
        feed_encoded(proc, FRAME_DISTANCE, dp, t);
        append_f32_le(pp, a_amp * std::sin(kTwoPi * a_hz * tf));
        append_f32_le(pp, b_amp * std::sin(kTwoPi * b_hz * tf));
        append_f32_le(pp, 0.0f);
        feed_encoded(proc, FRAME_PHASE, pp, t);
        if (t - evaluated >= 2.0) {
          evaluated = t;
          proc.evaluate(t);
        }
      }
    } else if (cmd == "BREATH") {
      double t_s = 0.0;
      float r = 0.0f;
      iss >> t_s >> r;
      std::vector<uint8_t> p;
      append_f32_le(p, r);
      feed_encoded(proc, FRAME_BREATH_RATE, p, t_s);
    } else if (cmd == "HEART") {
      double t_s = 0.0;
      float r = 0.0f;
      iss >> t_s >> r;
      std::vector<uint8_t> p;
      append_f32_le(p, r);
      feed_encoded(proc, FRAME_HEART_RATE, p, t_s);
    } else if (cmd == "DIST") {
      double t_s = 0.0;
      uint32_t flag = 0;
      float range = 0.0f;
      iss >> t_s >> flag >> range;
      std::vector<uint8_t> p;
      append_u32_le(p, flag);
      append_f32_le(p, range);
      feed_encoded(proc, FRAME_DISTANCE, p, t_s);
    } else if (cmd == "DIST4") {
      double t_s = 0.0;
      float range = 0.0f;
      iss >> t_s >> range;
      std::vector<uint8_t> p;
      append_f32_le(p, range);
      feed_encoded(proc, FRAME_DISTANCE, p, t_s);
    } else if (cmd == "ALT") {
      double t_s = 0.0;
      float x = 0.0f, y = 0.0f;
      iss >> t_s >> x >> y;
      std::vector<uint8_t> p;
      append_f32_le(p, x);
      append_f32_le(p, y);
      feed_encoded(proc, FRAME_ALT_POSITION, p, t_s);
    } else if (cmd == "TARGETS") {
      double t_s = 0.0;
      uint32_t n = 0;
      iss >> t_s >> n;
      std::vector<uint8_t> p;
      append_u32_le(p, n);
      for (uint32_t i = 0; i < n; ++i) {
        float x = 0.0f, y = 0.0f;
        int32_t dop = 0, cid = 0;
        iss >> x >> y >> dop >> cid;
        append_f32_le(p, x);
        append_f32_le(p, y);
        append_i32_le(p, dop);
        append_i32_le(p, cid);
      }
      feed_encoded(proc, FRAME_TARGET_INFO, p, t_s);
    } else if (cmd == "POINTCLOUD") {
      double t_s = 0.0;
      uint32_t n = 0;
      iss >> t_s >> n;
      std::vector<uint8_t> p;
      append_u32_le(p, n);
      for (uint32_t i = 0; i < n; ++i) {
        append_f32_le(p, 0.5f);
        append_f32_le(p, 1.0f);
        append_i32_le(p, 0);
        append_i32_le(p, 1);
      }
      feed_encoded(proc, FRAME_POINT_CLOUD, p, t_s);
    } else if (cmd == "HUMAN") {
      double t_s = 0.0;
      uint32_t v = 0;
      iss >> t_s >> v;
      std::vector<uint8_t> p;
      append_u16_le(p, static_cast<uint16_t>(v));
      feed_encoded(proc, FRAME_HUMAN_EXIST, p, t_s);
    } else if (cmd == "FW") {
      double t_s = 0.0;
      uint32_t pr = 0, maj = 0, sub = 0, mod = 0;
      iss >> t_s >> pr >> maj >> sub >> mod;
      std::vector<uint8_t> p = {static_cast<uint8_t>(pr), static_cast<uint8_t>(maj), static_cast<uint8_t>(sub),
                                static_cast<uint8_t>(mod)};
      feed_encoded(proc, FRAME_FIRMWARE, p, t_s);
    } else if (cmd == "STATUS") {
      double t_s = 0.0;
      uint32_t code = 0;
      iss >> t_s >> code;
      std::vector<uint8_t> p;
      append_u16_le(p, static_cast<uint16_t>(code));
      feed_encoded(proc, FRAME_STATUS_CODE, p, t_s);
    } else if (cmd == "EVAL") {
      double t_s = 0.0;
      iss >> t_s;
      const Output out = proc.evaluate(t_s);
      std::string fw = "none";
      if (out.has_firmware) {
        char buf[32];
        std::snprintf(buf, sizeof(buf), "%u.%u.%u", static_cast<unsigned>(out.fw_major),
                      static_cast<unsigned>(out.fw_sub), static_cast<unsigned>(out.fw_modified));
        fw = buf;
      }
      const std::string sc = out.has_status_code ? std::to_string(out.status_code) : "none";
      std::printf(
          "SCENARIO=%s t=%.2f status=%s in_bed_valid=%u in_bed=%u motion=%u phase_dsp=%u breath=%s heart=%s dist=%s "
          "targets=%u in_bed_targets=%u phase_hz=%s frames=%u phase_frames=%u cksum_err=%u fw=%s sc=%s\n",
          scenario.c_str(), t_s, vital_status_str(out.status), out.in_bed_valid ? 1U : 0U, out.in_bed ? 1U : 0U,
          out.motion ? 1U : 0U, out.phase_dsp_active ? 1U : 0U, fmt_opt_f32(out.breath_rate).c_str(),
          fmt_opt_f32(out.heart_rate).c_str(), fmt_opt_f32(out.distance_cm).c_str(), out.target_count,
          out.targets_in_bed, fmt_opt_f32(out.phase_rate_hz).c_str(), out.frames_ok, out.phase_frames_ok,
          out.checksum_errors, fw.c_str(), sc.c_str());
    } else {
      std::fprintf(stderr, "error: unknown directive '%s'\n", cmd.c_str());
      return 1;
    }
  }
  return 0;
}
