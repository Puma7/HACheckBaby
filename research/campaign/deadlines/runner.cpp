// Compare identical UART streams under finite service schedules on the host.
// Simulated time advances between passes, never within one. No target timing.
#include "../uart_fixture.h"
#include <iostream>
#include <vector>

struct Probe : CheckBabyMR60BHA2Component {
  esphome::sensor::Sensor heartbeat, rate, heart, discarded, drops;
  esphome::text_sensor::TextSensor record, status;
  Probe(const char *mode) {
    set_heartbeat_sensor(&heartbeat);
    set_breath_rate_sensor(&rate);
    set_heart_rate_sensor(&heart);
    set_vital_status_text_sensor(&status);
    set_research_record_text_sensor(&record);
    set_research_drops_sensor(&drops);
    set_uart_discard_events_sensor(&discarded);
    set_enter_delay_s(0);
    set_research_mode(mode);
    esphome::test_time_ms = 0;
    loop();
  }
  bool pending() const { return comparing_(); }
  void sample(float value) {
    uint8_t distance[8] = {1}, phase[12]{};
    put(distance + 4, 70);
    put(phase, value);
    packet(*this, FRAME_DISTANCE, distance);
    packet(*this, FRAME_PHASE, phase);
  }
};

struct Live {
  float rate, heart;
  std::string status;
};
bool equal_value(float a, float b) { return a == b || (std::isnan(a) && std::isnan(b)); }

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  unsigned fs;
  while (std::cin >> fs) {
    if (fs != 10 && fs != 25) return 1;
    std::vector<float> x(26 * fs);
    for (auto &v : x)
      if (!(std::cin >> v) || !std::isfinite(v)) return 2;
    Live reference[14]{};
    for (const char *mode : {"Off", "R2", "R4"}) {
      const bool control = mode[0] == 'O';
      for (unsigned gap : {1u, 5u, 10u}) {
        if (control && gap != 1) continue;
        Probe hub(mode);
        bool started = false;
        unsigned prior_drops = 0;
        std::string result;
        for (unsigned ms = gap; ms <= 26000; ms += gap) {
          esphome::test_time_ms = ms;
          const unsigned period = 1000 / fs;
          if (ms % period == 0) hub.sample(x[ms / period - 1]);
          const unsigned before = hub.record.publications;
          hub.loop();
          if (!hub.bytes.empty()) return 3;
          const unsigned id = ms / 2000;
          if (ms % 2000 != 0) {
            if (hub.record.publications != before && hub.record.state.rfind("v2,", 0) == 0) {
              if (!started || !result.empty() || hub.pending()) return 4;
              result = hub.record.state;
            }
            continue;
          }
          if (hub.heartbeat.state != id || hub.discarded.state != 0) return 5;
          if (control) {
            reference[id] = {hub.rate.state, hub.heart.state, hub.status.state};
            continue;
          }
          const auto &ref = reference[id];
          if (!equal_value(ref.rate, hub.rate.state) || !equal_value(ref.heart, hub.heart.state) ||
              ref.status != hub.status.state)
            return 6;
          const unsigned missed = unsigned(hub.drops.state) - prior_drops;
          if (missed > 1 || (missed && (!started || !result.empty()))) return 7;
          if (id >= 8) {
            if (result.empty()) result = missed ? "missed" : started ? "cancelled" : "waiting";
            std::cout << mode << ' ' << gap << ' ' << id - 1 << ' ' << result << '\n';
          }
          result.clear();
          started = hub.pending();
          prior_drops = unsigned(hub.drops.state);
        }
        hub.set_research_mode("Off");
        if (esphome::HighFrequencyLoopRequester::active) return 8;
      }
    }
  }
  return std::cin.eof() ? 0 : 9;
}
