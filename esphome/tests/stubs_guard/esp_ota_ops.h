#pragma once

// The ESP-IDF calls the update guard uses, with test-controlled state.
typedef int esp_err_t;
#define ESP_OK 0
typedef enum {
  ESP_OTA_IMG_NEW = 0,
  ESP_OTA_IMG_PENDING_VERIFY = 1,
  ESP_OTA_IMG_VALID = 2,
  ESP_OTA_IMG_INVALID = 3,
  ESP_OTA_IMG_ABORTED = 4,
  ESP_OTA_IMG_UNDEFINED = -1,
} esp_ota_img_states_t;
struct esp_partition_t {
  unsigned address;
};
inline esp_partition_t test_running_partition{0x10000};
inline esp_partition_t test_invalid_partition{0x1d0000};
inline esp_ota_img_states_t test_ota_state = ESP_OTA_IMG_UNDEFINED;
inline bool test_last_update_invalid = false;
inline unsigned test_rollbacks = 0;
inline const esp_partition_t *esp_ota_get_running_partition() { return &test_running_partition; }
inline esp_err_t esp_ota_get_state_partition(const esp_partition_t *, esp_ota_img_states_t *state) {
  *state = test_ota_state;
  return ESP_OK;
}
inline const esp_partition_t *esp_ota_get_last_invalid_partition() {
  return test_last_update_invalid ? &test_invalid_partition : nullptr;
}
// The real call does not return on success. Returning lets the test see the fallback reboot.
inline esp_err_t esp_ota_mark_app_invalid_rollback_and_reboot() {
  ++test_rollbacks;
  return -1;
}
