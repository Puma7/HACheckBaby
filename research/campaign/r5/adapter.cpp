// Real ESPHome adapter on simulated UART and clock. No labels enter this process.
#include "../uart_fixture.h"
#include <iostream>

int main(int argc, char **argv) {
  const bool adaptive = argc == 2 && std::strcmp(argv[1], "R4") == 0;
  if (argc != 1 && !adaptive) return 6;
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  unsigned fs, ticks;
  while (std::cin >> fs) {
    if ((fs != 10 && fs != 25) || !(std::cin >> ticks) || ticks < 1 || ticks > 60) return 1;
    esphome::test_time_ms = 0;
    CheckBabyMR60BHA2Component hub;
    esphome::text_sensor::TextSensor record, status;
    hub.set_vital_status_text_sensor(&status);
    esphome::sensor::Sensor heartbeat, drops, discarded;
    hub.set_heartbeat_sensor(&heartbeat);
    hub.set_research_record_text_sensor(&record);
    hub.set_research_drops_sensor(&drops);
    hub.set_uart_discard_events_sensor(&discarded);
    hub.set_enter_delay_s(0);
    hub.set_research_mode(adaptive ? "R4" : "All");
    hub.loop();
    unsigned published = 0;
    for (unsigned ms = 5; ms <= 2000 * ticks + 500; ms += 5) {
      esphome::test_time_ms = ms;
      if (ms % (1000/fs) == 0) {
        float x;
        if (!(std::cin >> x) || !std::isfinite(x)) return 2;
        uint8_t distance[8] = {1}, phase[12]{};
        put(distance + 4, 70);
        put(phase, x);
        packet(hub, FRAME_DISTANCE, distance);
        packet(hub, FRAME_PHASE, phase);
      }
      const unsigned before = record.publications;
      // Optional numerical parity run. Extra service passes model no elapsed
      // time. This cannot measure latency or establish a target deadline.
      hub.loop();
      if (adaptive && ms % 2000 <= 500 && ms >= 2000 && before == record.publications) {
        for (int i = 1; i < 32 && before == record.publications; ++i) hub.loop();
      }
      if (!hub.bytes.empty()) return 3;
      if (before != record.publications) published = ms;
      if (ms >= 2500 && ms % 2000 == 500) {
        if (heartbeat.state != ms/2000 || discarded.state != 0 || drops.state != 0) return 4;
        std::cout << unsigned(heartbeat.state) << ' ' << published << ' ' << status.state << ' ' << record.state << '\n';
      }
    }
  }
  return std::cin.eof() ? 0 : 5;
}
