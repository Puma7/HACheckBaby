#include "checkbaby_mr60bha2.h"
#include <cstdio>
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#ifdef USE_ESP32
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#endif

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

  // Bound work to the queue snapshot. UART bytes carry no acquisition
  // timestamps. Do not spread an old burst out at an assumed sample rate.
  // Repeated phase timestamps in a normal pass are rejected by the DSP.
  const uint32_t gap = this->loop_started_ ? now_ms - this->last_loop_ms_ : 0U;
  this->max_loop_gap_ms_ = std::max(this->max_loop_gap_ms_, gap);
  this->last_loop_ms_ = now_ms;
  const size_t queued = this->available();
  const size_t capacity = this->parent_->get_rx_buffer_size();
  // Leave room for one hardware FIFO before the software ring fills. The
  // UART API has no reliable per-frame overflow bit. Fail closed on suspicion.
  const size_t limit = capacity > 128 ? capacity - 128 : capacity;
  bool discard = gap >= 250U || (queued > 0 && (!this->loop_started_ || queued >= limit));
  this->loop_started_ = true;
  for (size_t i = 0; i < queued; ++i) {
    uint8_t byte;
    if (!this->read_byte(&byte)) {
      discard = true;
      break;
    }
    if (!discard) this->processor_.feed(byte, now_s);
  }
  if (discard) {
    ++this->uart_discard_events_;
    this->processor_.reset_tracking();
  }

  if (now_ms - this->last_publish_ms_ < this->publish_interval_ms_) {
    return;
  }
  this->last_publish_ms_ = now_ms;

  const uint32_t start_us = micros();
  [[maybe_unused]] const auto out = this->processor_.evaluate(now_s);
  const uint32_t elapsed_us = micros() - start_us;
  this->max_eval_us_ = std::max(this->max_eval_us_, elapsed_us);

  // Publish every interval: Home Assistant's ESPHome integration drops identical
  // text_sensor states, so numeric sensors with force_update: true and the
  // incrementing heartbeat counter prove liveness while vital_status stays steady.
#ifdef USE_TEXT_SENSOR
  if (this->source_text_sensor_ != nullptr) this->source_text_sensor_->publish_state(out.source);
  if (this->position_source_text_sensor_ != nullptr) this->position_source_text_sensor_->publish_state(out.position_source);
  if (this->quality_text_sensor_ != nullptr) this->quality_text_sensor_->publish_state(out.quality);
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
  if (this->config_rejected_binary_sensor_ != nullptr) {
    this->config_rejected_binary_sensor_->publish_state(this->config_rejected_);
  }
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
  if (this->invalid_frames_sensor_ != nullptr) this->invalid_frames_sensor_->publish_state(out.invalid_frames);
  if (this->max_eval_us_sensor_ != nullptr) this->max_eval_us_sensor_->publish_state(this->max_eval_us_);
  if (this->max_loop_gap_ms_sensor_ != nullptr) this->max_loop_gap_ms_sensor_->publish_state(this->max_loop_gap_ms_);
  if (this->uart_discard_events_sensor_ != nullptr) {
    this->uart_discard_events_sensor_->publish_state(this->uart_discard_events_);
  }
#ifdef USE_ESP32
  if (this->loop_stack_free_sensor_ != nullptr) {
    this->loop_stack_free_sensor_->publish_state(uxTaskGetStackHighWaterMark(nullptr));
  }
#endif
  if (this->heartbeat_sensor_ != nullptr) {
    this->heartbeat_counter_ = (this->heartbeat_counter_ + 1U) % 1000000U;
    this->heartbeat_sensor_->publish_state(static_cast<float>(this->heartbeat_counter_));
  }
#endif
}

}  // namespace checkbaby_mr60bha2
}  // namespace esphome
