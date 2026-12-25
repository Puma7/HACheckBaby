#include "checkbaby_mr60bha2.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#ifdef USE_ESP32
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#endif
#ifdef USE_CHECKBABY_UPDATE_GUARD
#ifndef USE_OTA_ROLLBACK
#error "The CheckBaby update guard needs esp32: framework: advanced: enable_ota_rollback: true and safe_mode"
#endif
#include <esp_ota_ops.h>
#include "esphome/core/application.h"
#include "esphome/components/api/api_server.h"
#endif

namespace esphome {
namespace checkbaby_mr60bha2 {

static const char *const TAG = "checkbaby_mr60bha2";

using checkbaby_mr60bha2_update::Action;
using checkbaby_mr60bha2_update::Boot;

void CheckBabyMR60BHA2Component::setup() {
  Boot boot = Boot::NORMAL;
#ifdef USE_CHECKBABY_UPDATE_GUARD
  // Read before anything confirms the image. ESPHome leaves a pending image
  // unconfirmed when OTA rollback is built in and safe_mode waits long enough.
  // The define covers the whole image, so a second hub without a guard of its own
  // gets here too. The image is not its business.
  const bool guarded = this->safe_mode_ != nullptr;
  esp_ota_img_states_t state = ESP_OTA_IMG_UNDEFINED;
  if (guarded && esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK) {
    if (state == ESP_OTA_IMG_PENDING_VERIFY) {
      boot = Boot::PENDING;
    } else if (state == ESP_OTA_IMG_NEW) {
      // The bootloader would have moved a new image to "pending verify" if it could roll back.
      boot = Boot::NO_ROLLBACK;
    }
  }
  if (guarded && boot == Boot::NORMAL && esp_ota_get_last_invalid_partition() != nullptr) boot = Boot::ROLLED_BACK;
  if (!this->guard_config_.valid()) this->guard_config_ = {};
#endif
  this->guard_.begin(boot, this->guard_config_);
  this->publish_update_status_();
}

void CheckBabyMR60BHA2Component::publish_update_status_() {
#ifdef USE_TEXT_SENSOR
  if (this->update_status_text_sensor_ != nullptr) this->update_status_text_sensor_->publish_state(this->guard_.status());
#endif
}

void CheckBabyMR60BHA2Component::step_update_guard_(uint32_t now_ms) {
#ifdef USE_CHECKBABY_UPDATE_GUARD
  if (this->safe_mode_ == nullptr || this->guard_.done()) return;
  const bool api = api::global_api_server != nullptr && api::global_api_server->is_connected_with_state_subscription();
  const Action action = this->guard_.step(now_ms, api, this->radar_frames_);
  if (action == Action::CONFIRM) {
    if (this->guard_.boot() == Boot::PENDING) {
      ESP_LOGI(TAG, "New firmware reached Home Assistant and read %u radar frames; keeping it",
               static_cast<unsigned>(this->radar_frames_));
    }
    // Resets the boot-loop counter and, after an update, confirms the image.
    this->safe_mode_->mark_successful();
    this->publish_update_status_();
  } else if (action == Action::ROLL_BACK) {
    ESP_LOGE(TAG, "New firmware failed its check (%s); returning to the previous firmware", this->guard_.failure());
    this->publish_update_status_();
    // Give the log and the status a moment to leave, then let the bootloader
    // restore the previous image. Any other reset before confirmation does the same.
    this->set_timeout("update_guard", 2000, []() {
      esp_ota_mark_app_invalid_rollback_and_reboot();
      App.reboot();
    });
  }
#else
  (void) now_ms;
#endif
}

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
#ifdef USE_CHECKBABY_UPDATE_GUARD
  if (this->safe_mode_ != nullptr) {
    ESP_LOGCONFIG(TAG, "  Update guard: %s (confirm after %u s with %u radar frames and %u s of Home Assistant, "
                  "roll back after %u s)",
                  this->guard_.status(), static_cast<unsigned>(this->guard_config_.min_uptime_ms / 1000),
                  static_cast<unsigned>(this->guard_config_.min_radar_frames),
                  static_cast<unsigned>(this->guard_config_.api_hold_ms / 1000),
                  static_cast<unsigned>(this->guard_config_.deadline_ms / 1000));
  }
#endif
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

void CheckBabyMR60BHA2Component::set_research_mode(const std::string &name) {
  static constexpr const char *names[] = {"Off", "A", "B", "C", "D", "E", "All", "Custom"};
  const uint8_t masks[] = {0, 1, 2, 4, 8, 16, 31, this->research_config_.mask};
  for (size_t i = 0; i < sizeof(masks) / sizeof(masks[0]); ++i) {
    if (name != names[i]) continue;
    if (name == this->mode_) return;
    this->mode_ = names[i];
    this->research_config_.mask = masks[i];
    this->clear_research_();
    return;
  }
}

void CheckBabyMR60BHA2Component::set_research_bit(uint8_t bit, bool enabled) {
  if (bit == 0 || bit > 16 || (bit & (bit - 1)) != 0) return;
  auto &mask = this->research_config_.mask;
  if (bool(mask & bit) == enabled) return;
  mask = enabled ? mask | bit : mask & ~bit;
  this->mode_ = mask ? "Custom" : "Off";
  this->clear_research_();
}

void CheckBabyMR60BHA2Component::update_research(float ResearchConfig::*field, float value) {
  auto candidate = this->research_config_;
  candidate.*field = value;
  if (!checkbaby_mr60bha2_dsp::ResearchSweep::valid_config(candidate)) return;
  // Direct API writes can bypass the UI step size. Snap only valid inputs
  // to the YAML grid so Lab Record describes the exact settings used.
  const float steps_per_unit = field == &ResearchConfig::window_s ? 2.0f
                             : field == &ResearchConfig::radius_hz ? 200.0f : 20.0f;
  candidate.*field = std::round(value * steps_per_unit) / steps_per_unit;
  if (candidate.*field == this->research_config_.*field) return;
  this->research_config_ = candidate;
  this->clear_research_();
}

void CheckBabyMR60BHA2Component::clear_research_() {
  this->sweep_.invalidate();
  this->publish_research_(false);
}

void CheckBabyMR60BHA2Component::publish_research_(bool ready) {
  this->recorded_ = ready;
  this->record_initialized_ = true;
  [[maybe_unused]] const auto &r = this->sweep_.result();
#ifdef USE_SENSOR
  auto send = [](sensor::Sensor *s, float value) {
    if (s != nullptr) s->publish_state(value);
  };
  send(this->research_a_sensor_, r.rates[0]);
  send(this->research_b_sensor_, r.rates[1]);
  send(this->research_c_sensor_, r.rates[2]);
  send(this->research_d_sensor_, r.rates[3]);
  send(this->research_e_sensor_, r.rates[4]);
  send(this->research_fit_c_sensor_, r.fit[2]);
  send(this->research_fit_d_sensor_, r.fit[3]);
  send(this->research_fit_e_sensor_, r.fit[4]);
  send(this->research_samples_sensor_, ready ? r.samples : NAN);
  send(this->research_span_sensor_, r.span_s);
  send(this->research_cost_us_sensor_, ready ? this->research_cost_us_ : NAN);
  send(this->research_id_sensor_, ready ? this->heartbeat_counter_ : NAN);
#endif
#ifdef USE_TEXT_SENSOR
  if (this->research_record_text_sensor_ == nullptr) return;
  if (!ready) {
    this->research_record_text_sensor_->publish_state(this->research_config_.mask ? "waiting" : "off");
    return;
  }
  // One bounded, locale-independent record for pairing results in HA.
  // Sensor publications themselves are separate API messages.
  const auto &cfg = this->research_config_;
  char record[230];
  const int length = std::snprintf(
      record, sizeof(record),
      "v1,%u,%.3f,%s,%u,%.2f,%.4f,%.3f,%u,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.4f,%.4f,%.4f,%u",
      static_cast<unsigned>(this->heartbeat_counter_), r.end_s, this->is_infant() ? "I" : "A",
      static_cast<unsigned>(cfg.mask), cfg.window_s, cfg.radius_hz, cfg.min_fit,
      static_cast<unsigned>(r.samples), r.span_s, r.rates[0], r.rates[1], r.rates[2], r.rates[3],
      r.rates[4], r.fit[2], r.fit[3], r.fit[4], static_cast<unsigned>(this->research_cost_us_));
  this->research_record_text_sensor_->publish_state(
      length > 0 && static_cast<size_t>(length) < sizeof(record) ? record : "invalid");
#endif
}

void CheckBabyMR60BHA2Component::advance_research_(double now_s) {
  if (!this->sweep_.busy() && !this->recorded_) return;
  if (!this->sweep_.current(this->processor_, now_s)) {
    this->clear_research_();
    return;
  }
  if (!this->sweep_.busy()) return;
  // Cooperative budget between UART service passes. One step can overrun
  // the time target. Measure the actual maximum and skip queued UART work.
  const uint32_t start = micros();
  for (unsigned i = 0; i < 8 && !this->available() && micros() - start < 1500U; ++i) {
    const bool ready = this->sweep_.step();
    const uint32_t elapsed = micros() - start;
    this->research_max_slice_us_ = std::max(this->research_max_slice_us_, elapsed);
    if (ready) {
      this->research_cost_us_ += elapsed;
      if (millis() - this->last_publish_ms_ >= this->publish_interval_ms_) {
        ++this->research_drops_;
        this->clear_research_();
      } else {
        this->publish_research_(true);
      }
      return;
    }
  }
  this->research_cost_us_ += micros() - start;
}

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
    if (this->recorded_ || this->sweep_.busy()) this->clear_research_();
  }

  if (now_ms - this->last_publish_ms_ < this->publish_interval_ms_) {
    this->advance_research_(now_s);
    return;
  }
  this->last_publish_ms_ = now_ms;

  const uint32_t start_us = micros();
  [[maybe_unused]] const auto out = this->processor_.evaluate(now_s);
  const uint32_t elapsed_us = micros() - start_us;
  this->max_eval_us_ = std::max(this->max_eval_us_, elapsed_us);
  this->radar_frames_ = out.frames_ok;
  this->step_update_guard_(now_ms);
  this->heartbeat_counter_ = (this->heartbeat_counter_ + 1U) % 1000000U;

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
    // A radar that cannot tell where or whose the movement is does not see stillness.
    if (out.in_bed_valid && std::strcmp(out.quality, "ambiguous_target") != 0) {
      this->motion_binary_sensor_->publish_state(out.motion);
    } else {
      invalidate_binary_sensor_impl(this->motion_binary_sensor_, 0);
    }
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
    this->heartbeat_sensor_->publish_state(static_cast<float>(this->heartbeat_counter_));
  }
#endif
  // No changes to the live output, even when the previous fit missed its deadline.
  if (this->sweep_.busy()) {
    ++this->research_drops_;
    this->clear_research_();
  }
  if (this->research_config_.mask) {
    const uint32_t start = micros();
    const bool accepted = this->sweep_.begin(this->processor_, out, now_s, this->research_config_);
    this->research_cost_us_ = micros() - start;
    this->research_max_slice_us_ = std::max(this->research_max_slice_us_, this->research_cost_us_);
    if (!accepted && (this->recorded_ || !this->record_initialized_)) this->clear_research_();
  } else if (!this->record_initialized_) {
    this->clear_research_();
  }
#ifdef USE_SENSOR
  if (this->research_max_slice_us_sensor_ != nullptr) {
    this->research_max_slice_us_sensor_->publish_state(this->research_max_slice_us_);
  }
  if (this->research_drops_sensor_ != nullptr) {
    this->research_drops_sensor_->publish_state(this->research_drops_);
  }
#endif
}

}  // namespace checkbaby_mr60bha2
}  // namespace esphome
