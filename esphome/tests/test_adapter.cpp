// Host integration test. Only ESPHome I/O is simulated. Link checkbaby_mr60bha2.cpp.
#include "checkbaby_mr60bha2.h"
#include "esphome/core/hal.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sstream>
#include <vector>

using namespace checkbaby_mr60bha2_dsp;
using esphome::checkbaby_mr60bha2::CheckBabyMR60BHA2Component;
using esphome::sensor::Sensor;

namespace {

void check(bool condition, const char *expr, int line) {
  if (!condition) {
    std::fprintf(stderr, "FAIL line %d at %u ms: %s\n", line, unsigned(esphome::millis()), expr);
    std::exit(1);
  }
}
#define CHECK(expr) check((expr), #expr, __LINE__)

void put_f32(uint8_t *p, float value) {
  uint32_t bits;
  std::memcpy(&bits, &value, sizeof(bits));
  for (int i = 0; i < 4; ++i) p[i] = uint8_t(bits >> (8 * i));
}

struct Rig {
  CheckBabyMR60BHA2Component hub;
  Sensor breath, heart, beat, discards, rates[7], id, drops, span, samples;
  esphome::text_sensor::TextSensor status, source, quality, record, lab_tick;
  esphome::binary_sensor::BinarySensor bed, motion;

  Rig() {
    hub.set_breath_rate_sensor(&breath);
    hub.set_heart_rate_sensor(&heart);
    hub.set_heartbeat_sensor(&beat);
    hub.set_uart_discard_events_sensor(&discards);
    hub.set_vital_status_text_sensor(&status);
    hub.set_source_text_sensor(&source);
    hub.set_quality_text_sensor(&quality);
    hub.set_in_bed_binary_sensor(&bed);
    hub.set_motion_binary_sensor(&motion);
    hub.set_research_a_sensor(&rates[0]);
    hub.set_research_b_sensor(&rates[1]);
    hub.set_research_c_sensor(&rates[2]);
    hub.set_research_d_sensor(&rates[3]);
    hub.set_research_e_sensor(&rates[4]);
    hub.set_research_r2_sensor(&rates[5]);
    hub.set_research_r4_sensor(&rates[6]);
    hub.set_research_id_sensor(&id);
    hub.set_research_drops_sensor(&drops);
    hub.set_research_samples_sensor(&samples);
    hub.set_research_span_sensor(&span);
    hub.set_research_record_text_sensor(&record);
    hub.set_research_tick_text_sensor(&lab_tick);
    hub.set_enter_delay_s(0);
    esphome::test_time_ms = 0;
    hub.loop();  // Empty startup queue before the first timestamped observation.
  }

  template<size_t N> void queue(uint16_t type, const uint8_t (&payload)[N]) {
    const uint8_t header[] = {FRAME_SOF, 0, 1, 0, N, uint8_t(type >> 8), uint8_t(type)};
    for (auto b : header) hub.bytes.push_back(b);
    hub.bytes.push_back(calc_checksum(header, sizeof(header)));
    for (auto b : payload) hub.bytes.push_back(b);
    hub.bytes.push_back(calc_checksum(payload, N));
  }

  // 10 Hz phase samples of a 0.707 Hz reference tone, one target at 70 cm.
  void tick(uint32_t ms, float amplitude = 0.6f, bool report_distance = true) {
    esphome::test_time_ms = ms;
    if (ms % 100 == 0) {
      uint8_t distance[8] = {1}, phase[12]{};
      put_f32(distance + 4, 70);
      put_f32(phase, amplitude * std::sin(kTwoPi * 0.707f * ms / 1000));
      if (report_distance) queue(FRAME_DISTANCE, distance);
      queue(FRAME_PHASE, phase);
    }
    hub.loop();
    CHECK(hub.bytes.empty());
  }

  void until(uint32_t end_ms, uint32_t step_ms = 10) {
    while (esphome::millis() < end_ms) tick(esphome::millis() + step_ms);
  }

  void expect_blank(const char *state = "waiting") const {
    CHECK(record.state == state);
    for (const auto &rate : rates) CHECK(rate.has_state() && std::isnan(rate.state));
    CHECK(std::isnan(id.state) && std::isnan(samples.state) && std::isnan(span.state));
  }
};

void test_controls() {
  Rig rig;
  auto &hub = rig.hub;
  unsigned bit = 1;
  for (const char *name : {"A", "B", "C", "D", "E"}) {
    hub.set_research_mode(name);
    CHECK(std::string(hub.research_mode()) == name && hub.research().mask == bit);
    bit <<= 1;
  }
  hub.set_research_mode("All");
  CHECK(hub.research().mask == 31);
  hub.set_research_bit(4, false);
  CHECK(std::string(hub.research_mode()) == "Custom" && hub.research().mask == 27);
  hub.set_research_bit(4, true);
  hub.set_research_bit(3, false);
  hub.set_research_mode("invalid");
  CHECK(hub.research().mask == 31);
  hub.update_research(&ResearchConfig::window_s, 8);
  hub.update_research(&ResearchConfig::window_s, NAN);
  hub.update_research(&ResearchConfig::min_fit, 1);
  CHECK(hub.research().window_s == 8 && hub.research().min_fit == ResearchConfig{}.min_fit);

  Rig reboot;
  CHECK(std::string(reboot.hub.research_mode()) == "Off" && reboot.hub.research().mask == 0);
  CHECK(reboot.hub.research().window_s == ResearchConfig{}.window_s);
  reboot.until(2000);
  reboot.expect_blank("off");
}

void test_lab_number_steps_and_record() {
  Rig rig;
  auto &hub = rig.hub;
  hub.set_research_mode("All");
  auto set = [&](float window, float radius, float fit) {
    hub.update_research(&ResearchConfig::window_s, window);
    hub.update_research(&ResearchConfig::radius_hz, radius);
    hub.update_research(&ResearchConfig::min_fit, fit);
  };
  auto expect = [&](float window, float radius, float fit) {
    const auto &cfg = hub.research();
    CHECK(cfg.window_s == window && cfg.radius_hz == radius && cfg.min_fit == fit);
  };

  // Direct API calls can bypass a number control's step size. Reject
  // invalid inputs even if rounding would bring them back into range.
  set(8, 0.02f, 0.5f);
  set(5.99f, 0.0099f, 0.249f);
  set(12.01f, 0.0401f, 0.951f);
  set(NAN, INFINITY, -INFINITY);
  expect(8, 0.02f, 0.5f);

  set(6.01f, 0.0101f, 0.251f);
  expect(6, 0.01f, 0.25f);
  rig.until(14200);
  set(6, 0.01f, 0.25f);
  CHECK(rig.record.state.find(",I,31,6.00,0.0100,0.250,61,6.000,") != std::string::npos);
  set(11.99f, 0.0399f, 0.949f);
  expect(12, 0.04f, 0.95f);
  rig.until(16200);
  set(12, 0.04f, 0.95f);
  CHECK(rig.record.state.find(",I,31,12.00,0.0400,0.950,121,12.000,") != std::string::npos);

  set(6.999f, 0.020041f, 0.5004f);
  expect(7, 0.02f, 0.5f);
  rig.until(18200);
  CHECK(rig.record.state.find(",I,31,7.00,0.0200,0.500,71,7.000,") != std::string::npos);
  const auto previous = rig.record.state;
  set(7.001f, 0.0199f, 0.499f);
  CHECK(rig.record.state == previous);  // Same applied settings, no cancellation.
  set(7.25f, 0.026f, 0.59f);
  expect(7.5f, 0.025f, 0.6f);
  rig.expect_blank();
}

bool same(float x, float y) { return x == y || (std::isnan(x) && std::isnan(y)); }

void check_live(const Rig &on, const Rig &off) {
  CHECK(on.beat.publications == off.beat.publications && on.beat.state == off.beat.state);
  CHECK(on.breath.publications == off.breath.publications && same(on.breath.state, off.breath.state));
  CHECK(same(on.heart.state, off.heart.state) && on.status.state == off.status.state);
  CHECK(on.source.state == off.source.state && on.quality.state == off.quality.state);
  CHECK(on.bed.has_state() == off.bed.has_state() && on.bed.state == off.bed.state);
  CHECK(on.motion.state == off.motion.state && on.discards.state == off.discards.state);
}

void check_record(const Rig &rig, unsigned expected_id) {
  std::istringstream stream(rig.record.state);
  std::vector<std::string> fields;
  for (std::string value; std::getline(stream, value, ',');) fields.push_back(value);
  CHECK(fields.size() == 19 && fields[0] == "v1");
  CHECK(std::stoul(fields[1]) == expected_id && rig.id.state == expected_id && rig.beat.state == expected_id);
  CHECK(std::stod(fields[2]) == 2 * expected_id);  // Last sample, not the later completion time.
  CHECK(fields[3] == "I" && fields[4] == "31");
  CHECK(std::stof(fields[8]) == rig.samples.state && std::stof(fields[9]) == rig.span.state);
  CHECK(rig.status.state == "periodic" && rig.rates[0].state == rig.breath.state);
  for (unsigned i = 0; i < 5; ++i) {
    CHECK(std::fabs(std::stof(fields[10 + i]) - rig.rates[i].state) < 0.001f);
    CHECK(std::fabs(rig.rates[i].state - (i == 0 ? 42.0f : 42.42f)) < 0.1f);
  }
}

void test_adaptive_limits() {
  AdaptiveLab lab;
  float t[256], x[256];
  auto run = [&](int n) {
    lab.begin(t, x, n, 42, 42, true);
    for (unsigned i = 0; i < 100000; ++i) if (lab.step()) return;
    CHECK(false);
  };
  for (int i = 0; i < 256; ++i) {
    t[i] = std::round((i - 255) * 5000.0 / 255) / 1000;
    x[i] = 0.3f * std::sin(kTwoPi * 0.7f * t[i]);
  }
  run(256);
  CHECK(std::isfinite(lab.r2) && lab.r4 == lab.r2);
  run(257);
  CHECK(std::isnan(lab.r2) && std::isnan(lab.r4));
  t[100] = t[99];
  run(256);
  CHECK(std::isnan(lab.r2) && std::isnan(lab.r4));
  t[100] = t[99] + 0.02f;
  x[100] = NAN;
  run(256);
  CHECK(std::isnan(lab.r2) && std::isnan(lab.r4));
  for (int i = 0; i < 256; ++i) x[i] = 0;
  run(256);
  CHECK(std::isnan(lab.r2) && std::isnan(lab.r4));
}

void test_adaptive_presets() {
  Rig on, off;
  on.hub.set_research_mode("R4");
  CHECK(on.hub.research().mask == 113);
  for (unsigned ms = 1; ms <= 15500; ++ms) {
    off.tick(ms);
    on.tick(ms);
    check_live(on, off);
  }
  CHECK(on.record.state.find("v2,7,14.000,I,113,") == 0);
  CHECK(esphome::HighFrequencyLoopRequester::active == 0);
  CHECK(on.lab_tick.state == "t1,7,14000");
  CHECK(on.record.state.find(",14000,14") != std::string::npos);
  CHECK(on.drops.state == 0 && on.id.state == 7);
  for (int i : {4, 5, 6}) CHECK(std::abs(on.rates[i].state - 42.42f) < 0.2f);
  on.hub.set_research_mode("R2");
  on.expect_blank();
  on.until(16500, 1);
  CHECK(on.record.state.find("v2,8,16.000,I,49,") == 0);
  CHECK(std::isfinite(on.rates[5].state) && std::isnan(on.rates[6].state));
  on.hub.set_research_bit(2, true);
  CHECK(on.hub.research().mask == 19);
  on.expect_blank();
  on.hub.set_research_mode("R4");
  on.until(18010, 1);
  CHECK(esphome::HighFrequencyLoopRequester::active == 1);
  on.hub.set_research_mode("Off");
  CHECK(esphome::HighFrequencyLoopRequester::active == 0);
  on.until(19300, 1);
  on.expect_blank("off");
  on.hub.set_research_mode("R4");
  on.until(22100, 100);
  CHECK(on.drops.state > 0);
  on.expect_blank();
  on.hub.update_setting(&Config::profile, Profile::ADULT);
  CHECK(esphome::HighFrequencyLoopRequester::active == 0);
  on.until(38000, 1);
  on.expect_blank();
  std::printf("Adaptive workspace %zu bytes. Hub %zu bytes on host.\n", sizeof(AdaptiveLab), sizeof(on.hub));
}

void test_paired_results_and_discard() {
  Rig off, on;
  on.hub.set_research_mode("All");
  for (unsigned ms = 10; ms <= 16200; ms += 10) {
    off.tick(ms);
    on.tick(ms);
    check_live(on, off);
    if (ms == 14200 || ms == 16200) check_record(on, ms / 2000);
  }
  off.expect_blank("off");
  CHECK(on.drops.state == 0 && on.discards.state == 0);

  // Near-full ring between publications invalidates even the last completed record.
  on.hub.bytes.resize(896);
  on.tick(16210);
  on.expect_blank();
  on.until(18000);
  CHECK(on.discards.state == 1 && std::isnan(on.breath.state));
  on.expect_blank();

  // Let a fresh sweep start, then interrupt it with a gap in UART service.
  on.until(32000);
  CHECK(on.status.state == "periodic");
  on.tick(32300);
  on.expect_blank();
  on.until(34000);
  CHECK(on.discards.state == 2);
  on.expect_blank();
}

void test_discard_deadline_accounting() {
  for (uint32_t resume : {14300U, 16000U, 16001U}) {
    Rig rig;
    rig.hub.set_research_mode("R4");
    rig.until(14000, 1);
    CHECK(esphome::HighFrequencyLoopRequester::active == 1);
    CHECK(rig.discards.state == 0 && rig.drops.state == 0);

    // The blocked loop necessarily discards UART data. A pending comparison
    // is also overdue only if its two-second deadline has been reached.
    rig.tick(resume);
    rig.expect_blank();
    CHECK(esphome::HighFrequencyLoopRequester::active == 0);
    const unsigned missed = resume >= 16000 ? 1U : 0U;
    CHECK(rig.drops.state == missed);
    rig.until(resume + 2000, 1);  // Publish counters even after an early cancellation.
    CHECK(rig.discards.state == 1 && rig.drops.state == missed);
    rig.expect_blank();
  }
}

void test_delayed_record_publication() {
  for (uint32_t resume : {15999U, 16000U, 16001U}) {
    Rig rig;
    rig.hub.set_research_mode("R4");
    rig.until(14000, 1);
    CHECK(esphome::HighFrequencyLoopRequester::active == 1);
    const unsigned before = rig.record.publications;
    static uint32_t blocked_until;
    blocked_until = resume;
    // A slow numeric sensor callback runs after the computation finished
    // but before the paired text record can be published.
    rig.id.on_publish = [](const float &value) {
      if (std::isfinite(value)) esphome::test_time_ms = blocked_until;
    };
    rig.until(15999, 1);
    CHECK(esphome::millis() == resume);
    CHECK(esphome::HighFrequencyLoopRequester::active == 0);
    CHECK(rig.record.publications == before + 1);
    if (resume < 16000) {
      CHECK(rig.record.state.find("v2,7,14.000,I,113,") == 0);
      CHECK(rig.record.state.find(",14000,15999") != std::string::npos);
    } else {
      rig.expect_blank();
    }
    rig.tick(resume < 16000 ? 16000 : resume);
    CHECK(rig.drops.state == (resume < 16000 ? 0 : 1));
  }
}

void test_target_loss_between_publications(bool timeout) {
  Rig off, on;
  on.hub.set_research_mode("All");
  for (uint32_t ms = 10; ms <= 14200; ms += 10) {
    off.tick(ms);
    on.tick(ms);
  }
  check_record(on, 7);
  check_live(on, off);

  // Both the interruption and recovery happen between evaluations.
  // The range after recovery is unchanged. Phase frames keep arriving.
  if (timeout) {
    // At 24.21 s the last position (14.2 s) has expired. Phase packets
    // keep the UART alive until the position returns at 24.7 s.
    for (uint32_t ms = 14210; ms < 24700; ms += 10) {
      off.tick(ms, 0.6f, false);
      on.tick(ms, 0.6f, false);
      check_live(on, off);
      if (ms > 24200) on.expect_blank();
    }
  } else {
    // An explicit absence just 90 ms before the target returns.
    const uint8_t absent[1]{};
    off.queue(FRAME_DISTANCE, absent);
    on.queue(FRAME_DISTANCE, absent);
  }
  const uint32_t shift = timeout ? 10000 : 0;
  for (uint32_t ms = esphome::millis() + 10; ms <= 26000 + shift; ms += 10) {
    off.tick(ms, 0);
    on.tick(ms, 0);
    check_live(on, off);
    on.expect_blank();
    if (ms % 2000 == 0) {
      // Neither a periodic value nor a no_motion decision can refer to
      // evidence collected before the interruption.
      CHECK(on.status.state == "unusable" && std::isnan(on.breath.state));
    }
  }
  on.until(40200 + shift);
  check_record(on, 20 + shift / 2000);  // New periodic evidence can qualify normally.
}

void test_changes_and_deadlines() {
  Rig rig;
  auto &hub = rig.hub;
  hub.set_research_mode("All");
  rig.until(14200);
  check_record(rig, 7);
  hub.update_research(&ResearchConfig::window_s, 8);
  rig.expect_blank();
  rig.until(16000);
  hub.set_research_mode("A");  // Cancel the unfinished sweep.
  rig.until(16200);
  rig.expect_blank();
  rig.until(18200);
  CHECK(rig.id.state == 9 && rig.rates[0].state == rig.breath.state);
  for (unsigned i = 1; i < 5; ++i) CHECK(std::isnan(rig.rates[i].state));
  hub.set_research_mode("Off");
  rig.expect_blank("off");
  hub.set_research_mode("All");

  // No spare loop passes between publications. Drop work without delaying the live channel.
  hub.set_publish_interval_ms(100);
  rig.until(19000, 100);
  CHECK(rig.drops.state > 0 && rig.status.state == "periodic" && std::isfinite(rig.breath.state));
  rig.expect_blank();
  hub.set_publish_interval_ms(2000);
  rig.until(21200);
  CHECK(std::isfinite(rig.rates[0].state));
  hub.update_setting(&Config::bed_x_min_cm, -30.0f);
  CHECK(hub.calibration().bed_x_min_cm == -30);
  rig.expect_blank();
}

}  // namespace

int main() {
  test_controls();
  test_adaptive_limits();
  test_adaptive_presets();
  test_lab_number_steps_and_record();
  test_paired_results_and_discard();
  test_discard_deadline_accounting();
  test_delayed_record_publication();
  test_target_loss_between_publications(false);
  test_target_loss_between_publications(true);
  test_changes_and_deadlines();
  std::puts("ESPHome adapter tests passed with simulated UART, clock and entities.");
}
