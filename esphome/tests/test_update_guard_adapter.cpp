// Host test of the hub's update guard path with simulated ESP-IDF partition
// state, safe_mode and Home Assistant connection. Build with stubs_guard first:
//   -I esphome/tests/stubs_guard -I esphome/tests/stubs
#include "checkbaby_mr60bha2.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#include "esphome/core/application.h"
#include "esphome/components/api/api_server.h"
#include <esp_ota_ops.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>

using namespace checkbaby_mr60bha2_dsp;
using esphome::checkbaby_mr60bha2::CheckBabyMR60BHA2Component;

namespace {

void check(bool condition, const char *expr, int line) {
  if (!condition) {
    std::fprintf(stderr, "FAIL line %d at %u ms: %s\n", line, unsigned(esphome::millis()), expr);
    std::exit(1);
  }
}
#define CHECK(expr) check((expr), #expr, __LINE__)

struct Rig {
  CheckBabyMR60BHA2Component hub;
  esphome::safe_mode::SafeModeComponent safe_mode;
  esphome::api::APIServer api;
  esphome::text_sensor::TextSensor status;

  Rig(esp_ota_img_states_t state, bool last_invalid = false) {
    test_ota_state = state;
    test_last_update_invalid = last_invalid;
    test_rollbacks = 0;
    esphome::App.reboots = 0;
    esphome::api::global_api_server = &api;
    esphome::test_time_ms = 0;
    hub.set_update_guard(&safe_mode, 60000, 600000, 20, 30000);
    hub.set_update_status_text_sensor(&status);
    hub.setup();
    hub.loop();
  }

  void distance_frame() {
    uint8_t payload[8] = {1};
    const float cm = 70;
    std::memcpy(payload + 4, &cm, sizeof(cm));
    const uint8_t header[] = {FRAME_SOF, 0, 1, 0, sizeof(payload), uint8_t(FRAME_DISTANCE >> 8), uint8_t(FRAME_DISTANCE)};
    for (auto b : header) hub.bytes.push_back(b);
    hub.bytes.push_back(calc_checksum(header, sizeof(header)));
    for (auto b : payload) hub.bytes.push_back(b);
    hub.bytes.push_back(calc_checksum(payload, sizeof(payload)));
  }

  // Run until end_ms in 100 ms steps; radar decides whether frames arrive.
  void until(uint32_t end_ms, bool radar) {
    while (esphome::millis() < end_ms) {
      esphome::test_time_ms += 100;
      if (radar) distance_frame();
      hub.loop();
    }
  }
};

void test_good_update_is_confirmed_once() {
  Rig rig(ESP_OTA_IMG_PENDING_VERIFY);
  CHECK(rig.status.state == "Checking new firmware");
  rig.api.subscribed = true;
  rig.until(58000, true);
  CHECK(rig.safe_mode.marks == 0);  // Not before the minimum uptime.
  rig.until(64000, true);
  CHECK(rig.safe_mode.marks == 1);
  CHECK(rig.status.state == "Update confirmed");
  rig.until(700000, true);
  CHECK(rig.safe_mode.marks == 1 && test_rollbacks == 0 && rig.hub.timeouts.empty());
}

void test_update_without_radar_rolls_back() {
  Rig rig(ESP_OTA_IMG_PENDING_VERIFY);
  rig.api.subscribed = true;
  rig.until(598000, false);
  CHECK(rig.hub.timeouts.empty());
  rig.until(604000, false);
  CHECK(rig.status.state == "Rolling back");
  CHECK(rig.safe_mode.marks == 0);  // Never confirmed.
  CHECK(rig.hub.timeouts.size() == 1);
  rig.hub.run_timeouts();
  CHECK(test_rollbacks == 1);
  // If ESP-IDF refuses, a plain reset still leaves the image unconfirmed.
  CHECK(esphome::App.reboots == 1);
}

void test_update_without_home_assistant_rolls_back() {
  Rig rig(ESP_OTA_IMG_PENDING_VERIFY);
  rig.until(604000, true);
  CHECK(rig.status.state == "Rolling back" && rig.safe_mode.marks == 0);
  rig.hub.run_timeouts();
  CHECK(test_rollbacks == 1);
}

void test_ordinary_boot_needs_neither() {
  Rig rig(ESP_OTA_IMG_VALID);
  CHECK(rig.status.state == "Ready");
  rig.until(64000, false);
  CHECK(rig.safe_mode.marks == 1 && test_rollbacks == 0 && rig.hub.timeouts.empty());
}

void test_status_after_rollback_and_without_rollback_support() {
  Rig back(ESP_OTA_IMG_VALID, true);
  CHECK(back.status.state == "Last update rolled back");
  back.until(64000, false);
  CHECK(back.safe_mode.marks == 1 && test_rollbacks == 0);

  Rig old_bootloader(ESP_OTA_IMG_NEW);
  CHECK(old_bootloader.status.state == "Updated without rollback protection");
  old_bootloader.until(700000, false);
  CHECK(old_bootloader.safe_mode.marks == 1 && test_rollbacks == 0);
}

// A second radar hub in the same image has no guard of its own. Its silence must
// not undo the update that the guarded hub has already confirmed.
void test_hub_without_guard_leaves_the_image_alone() {
  Rig rig(ESP_OTA_IMG_PENDING_VERIFY);
  CheckBabyMR60BHA2Component other;
  esphome::text_sensor::TextSensor other_status;
  other.set_update_status_text_sensor(&other_status);
  other.setup();
  CHECK(other_status.state == "Ready");
  // Nor does it claim to watch over the image.
  test_config_log.clear();
  other.dump_config();
  CHECK(!test_config_log.empty() && test_config_log.find("Update guard") == std::string::npos);
  rig.hub.dump_config();
  CHECK(test_config_log.find("Update guard: Checking new firmware") != std::string::npos);
  rig.api.subscribed = true;
  while (esphome::millis() < 700000) {
    rig.until(esphome::millis() + 100, true);
    other.loop();
  }
  CHECK(rig.status.state == "Update confirmed" && rig.safe_mode.marks == 1);
  CHECK(other_status.state == "Ready" && other_status.publications == 1);
  CHECK(other.timeouts.empty() && test_rollbacks == 0);
}

}  // namespace

int main() {
  test_good_update_is_confirmed_once();
  test_update_without_radar_rolls_back();
  test_update_without_home_assistant_rolls_back();
  test_ordinary_boot_needs_neither();
  test_status_after_rollback_and_without_rollback_support();
  test_hub_without_guard_leaves_the_image_alone();
  std::puts("Update guard adapter tests passed");
  return 0;
}
