#include "checkbaby_mr60bha2.h"
#include <cstdio>
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

namespace esphome {
namespace checkbaby_mr60bha2 {

static const char *const TAG = "checkbaby_mr60bha2";

void CheckBabyMR60BHA2Component::dump_config() {
  [[maybe_unused]] const auto &cfg = this->processor_.config();
  ESP_LOGCONFIG(TAG, "CheckBaby MR60BHA2 (Not a medical device):");
  ESP_LOGCONFIG(TAG, "  Profile: %s",
                cfg.profile == checkbaby_mr60bha2_dsp::Profile::INFANT ? "infant" : "adult");
  ESP_LOGCONFIG(TAG, "  2D Bed Zone: %s (X: %.0f..%.0f cm, Y: %.0f..%.0f cm, yaw: %.0f deg)",
                cfg.use_2d_zone ? "enabled" : "disabled", cfg.bed_x_min_cm, cfg.bed_x_max_cm,
                cfg.bed_y_min_cm, cfg.bed_y_max_cm, cfg.bed_yaw_deg);
  ESP_LOGCONFIG(TAG, "  Distance Window: %.0f..%.0f cm (enter %.0f s, leave %.0f s)",
                cfg.bed_distance_min_cm, cfg.bed_distance_max_cm, cfg.enter_delay_s, cfg.leave_delay_s);
  ESP_LOGCONFIG(TAG, "  Publish interval: %u ms", static_cast<unsigned>(this->publish_interval_ms_));
#ifdef USE_BINARY_SENSOR
  LOG_BINARY_SENSOR("  ", "In Bed", this->in_bed_binary_sensor_);
  LOG_BINARY_SENSOR("  ", "Motion", this->motion_binary_sensor_);
#endif
#ifdef USE_SENSOR
  LOG_SENSOR("  ", "Breathing Rate", this->breath_rate_sensor_);
  LOG_SENSOR("  ", "Heart Rate", this->heart_rate_sensor_);
  LOG_SENSOR("  ", "Distance", this->distance_sensor_);
  LOG_SENSOR("  ", "Target Count", this->num_targets_sensor_);
  LOG_SENSOR("  ", "Phase Amplitude", this->phase_amplitude_sensor_);
  LOG_SENSOR("  ", "Phase SNR", this->phase_snr_sensor_);
  LOG_SENSOR("  ", "Phase Rate", this->phase_rate_sensor_);
  LOG_SENSOR("  ", "Checksum Errors", this->checksum_errors_sensor_);
  LOG_SENSOR("  ", "Heartbeat", this->heartbeat_sensor_);
#endif
#ifdef USE_TEXT_SENSOR
  LOG_TEXT_SENSOR("  ", "Vital Status", this->vital_status_text_sensor_);
  LOG_TEXT_SENSOR("  ", "Radar Firmware", this->firmware_version_text_sensor_);
#endif
}

#ifdef USE_BINARY_SENSOR
namespace {
template<typename T>
auto invalidate_binary_sensor_impl(T *sensor, int) -> decltype(sensor->invalidate_state(), void()) {
  if (sensor->has_state()) {
    sensor->invalidate_state();
  }
}

template<typename T>
void invalidate_binary_sensor_impl(T *sensor, long) {
  (void) sensor;
}
}  // namespace
#endif

void CheckBabyMR60BHA2Component::loop() {
  const uint32_t now_ms = millis();
  const double now_s = this->clock_.update(now_ms);

  uint8_t byte = 0;
  while (this->available()) {
    if (this->read_byte(&byte)) {
      this->processor_.feed(byte, now_s);
    }
  }

  if (now_ms - this->last_publish_ms_ < this->publish_interval_ms_) {
    return;
  }
  this->last_publish_ms_ = now_ms;

  [[maybe_unused]] const auto out = this->processor_.evaluate(now_s);

  // Publish every interval: Home Assistant's ESPHome integration drops identical
  // text_sensor states, so numeric sensors with force_update: true and the
  // incrementing heartbeat counter prove liveness while vital_status stays steady.
#ifdef USE_TEXT_SENSOR
  if (this->vital_status_text_sensor_ != nullptr) {
    this->vital_status_text_sensor_->publish_state(checkbaby_mr60bha2_dsp::vital_status_str(out.status));
  }
  if (this->firmware_version_text_sensor_ != nullptr) {
    const uint32_t fw_key = out.has_firmware
                                ? ((1U << 24) | (static_cast<uint32_t>(out.fw_major) << 16) |
                                   (static_cast<uint32_t>(out.fw_sub) << 8) |
                                   static_cast<uint32_t>(out.fw_modified))
                                : 0U;
    if (fw_key != this->last_firmware_key_) {
      if (out.has_firmware) {
        char fw_buf[24];
        std::snprintf(fw_buf, sizeof(fw_buf), "%u.%u.%u", static_cast<unsigned>(out.fw_major),
                      static_cast<unsigned>(out.fw_sub), static_cast<unsigned>(out.fw_modified));
        this->firmware_version_text_sensor_->publish_state(fw_buf);
      } else {
        this->firmware_version_text_sensor_->publish_state("unknown");
      }
      this->last_firmware_key_ = fw_key;
    }
  }
#endif
#ifdef USE_BINARY_SENSOR
  if (this->in_bed_binary_sensor_ != nullptr) {
    if (out.in_bed_valid) {
      this->in_bed_binary_sensor_->publish_state(out.in_bed);
    } else {
      invalidate_binary_sensor_impl(this->in_bed_binary_sensor_, 0);
    }
  }
  if (this->motion_binary_sensor_ != nullptr) {
    this->motion_binary_sensor_->publish_state(out.motion);
  }
#endif
#ifdef USE_SENSOR
  if (this->breath_rate_sensor_ != nullptr) {
    this->breath_rate_sensor_->publish_state(out.breath_rate);
  }
  if (this->heart_rate_sensor_ != nullptr) {
    this->heart_rate_sensor_->publish_state(out.heart_rate);
  }
  if (this->distance_sensor_ != nullptr) {
    this->distance_sensor_->publish_state(out.distance_cm);
  }
  if (this->num_targets_sensor_ != nullptr) {
    this->num_targets_sensor_->publish_state(static_cast<float>(out.target_count));
  }
  if (this->phase_amplitude_sensor_ != nullptr) {
    this->phase_amplitude_sensor_->publish_state(out.phase_amplitude);
  }
  if (this->phase_snr_sensor_ != nullptr) {
    this->phase_snr_sensor_->publish_state(out.phase_snr);
  }
  if (this->phase_rate_sensor_ != nullptr) {
    this->phase_rate_sensor_->publish_state(out.phase_rate_hz);
  }
  if (this->checksum_errors_sensor_ != nullptr) {
    this->checksum_errors_sensor_->publish_state(static_cast<float>(out.checksum_errors));
  }
  if (this->heartbeat_sensor_ != nullptr) {
    this->heartbeat_counter_ = (this->heartbeat_counter_ + 1U) % 1000000U;
    this->heartbeat_sensor_->publish_state(static_cast<float>(this->heartbeat_counter_));
  }
#endif
}

}  // namespace checkbaby_mr60bha2
}  // namespace esphome
