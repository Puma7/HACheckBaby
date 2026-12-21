#pragma once

#include "esphome/core/component.h"
#include "esphome/core/defines.h"
#include "esphome/components/uart/uart.h"
#ifdef USE_BINARY_SENSOR
#include "esphome/components/binary_sensor/binary_sensor.h"
#endif
#ifdef USE_SENSOR
#include "esphome/components/sensor/sensor.h"
#endif
#ifdef USE_TEXT_SENSOR
#include "esphome/components/text_sensor/text_sensor.h"
#endif

#include <string>
#include "mr60bha2_dsp.h"
#include "research.h"
#include "update_guard.h"
#ifdef USE_CHECKBABY_UPDATE_GUARD
#include "esphome/components/safe_mode/safe_mode.h"
#endif

namespace esphome {
namespace checkbaby_mr60bha2 {

class CheckBabyMR60BHA2Component : public Component, public uart::UARTDevice {
 public:
  float get_setup_priority() const override { return setup_priority::LATE; }
  void setup() override;
  void dump_config() override;
  void loop() override;

  // Configuration setters called by ESPHome codegen and runtime HA controls.
  void set_profile_infant(bool infant) {
    this->processor_.set_profile(infant ? checkbaby_mr60bha2_dsp::Profile::INFANT
                                        : checkbaby_mr60bha2_dsp::Profile::ADULT);
  }
  void set_use_2d_zone(bool enabled) { this->processor_.config().use_2d_zone = enabled; }
  void set_bed_x_min_cm(float v) { this->processor_.config().bed_x_min_cm = v; }
  void set_bed_x_max_cm(float v) { this->processor_.config().bed_x_max_cm = v; }
  void set_bed_y_min_cm(float v) { this->processor_.config().bed_y_min_cm = v; }
  void set_bed_y_max_cm(float v) { this->processor_.config().bed_y_max_cm = v; }
  void set_bed_yaw_deg(float v) { this->processor_.set_bed_yaw_deg(v); }
  void set_bed_distance_min_cm(float v) { this->processor_.config().bed_distance_min_cm = v; }
  void set_bed_distance_max_cm(float v) { this->processor_.config().bed_distance_max_cm = v; }
  void set_enter_delay_s(float v) { this->processor_.config().enter_delay_s = v; }
  void set_leave_delay_s(float v) { this->processor_.config().leave_delay_s = v; }
  void set_publish_interval_ms(uint32_t ms) { this->publish_interval_ms_ = ms; }
#ifdef USE_CHECKBABY_UPDATE_GUARD
  // Confirms a new OTA image only after it reached Home Assistant and read the radar.
  void set_update_guard(safe_mode::SafeModeComponent *safe_mode, uint32_t min_uptime_ms, uint32_t deadline_ms,
                        uint32_t min_radar_frames, uint32_t api_hold_ms) {
    this->safe_mode_ = safe_mode;
    this->guard_config_ = {min_uptime_ms, deadline_ms, min_radar_frames, api_hold_ms};
  }
#endif
  const char *update_status() const { return this->guard_.status(); }

  // The generated setters above run once, before setup. Live controls read back
  // the effective calibration and only install a complete, validated candidate.
  using RadarConfig = checkbaby_mr60bha2_dsp::Config;
  const RadarConfig &calibration() const { return this->processor_.config(); }
  bool is_infant() const { return this->calibration().profile == checkbaby_mr60bha2_dsp::Profile::INFANT; }

  template<typename T> void update_setting(T RadarConfig::*field, T value) {
    auto candidate = this->calibration();
    candidate.*field = value;
    this->config_rejected_ = !checkbaby_mr60bha2_dsp::Mr60bha2Processor::valid_config(candidate);
    if (this->config_rejected_) {
      this->status_set_warning("CheckBaby rejected calibration. Check min/max and valid ranges.");
      return;
    }
    this->status_clear_warning();
    if (this->calibration().*field != value) {
      this->processor_.reconfigure(candidate);
      this->clear_research_();
    }
  }

  // Volatile shadow settings. They have no write path to the live processor.
  using ResearchConfig = checkbaby_mr60bha2_dsp::ResearchConfig;
  const ResearchConfig &research() const { return this->research_config_; }
  const char *research_mode() const { return this->mode_; }
  void set_research_mode(const std::string &name);
  void set_research_bit(uint8_t bit, bool enabled);
  void update_research(float ResearchConfig::*field, float value);

#ifdef USE_BINARY_SENSOR
  SUB_BINARY_SENSOR(in_bed)
  SUB_BINARY_SENSOR(motion)
  SUB_BINARY_SENSOR(config_rejected)
#endif
#ifdef USE_SENSOR
  SUB_SENSOR(breath_rate)
  SUB_SENSOR(heart_rate)
  SUB_SENSOR(distance)
  SUB_SENSOR(num_targets)
  SUB_SENSOR(phase_amplitude)
  SUB_SENSOR(phase_snr)
  SUB_SENSOR(phase_rate)
  SUB_SENSOR(checksum_errors)
  SUB_SENSOR(invalid_frames)
  SUB_SENSOR(loop_stack_free)
  SUB_SENSOR(max_eval_us)
  SUB_SENSOR(max_loop_gap_ms)
  SUB_SENSOR(uart_discard_events)
  SUB_SENSOR(heartbeat)
  SUB_SENSOR(research_a)
  SUB_SENSOR(research_b)
  SUB_SENSOR(research_c)
  SUB_SENSOR(research_d)
  SUB_SENSOR(research_e)
  SUB_SENSOR(research_fit_c)
  SUB_SENSOR(research_fit_d)
  SUB_SENSOR(research_fit_e)
  SUB_SENSOR(research_id)
  SUB_SENSOR(research_samples)
  SUB_SENSOR(research_span)
  SUB_SENSOR(research_max_slice_us)
  SUB_SENSOR(research_cost_us)
  SUB_SENSOR(research_drops)
#endif
#ifdef USE_TEXT_SENSOR
  SUB_TEXT_SENSOR(vital_status)
  SUB_TEXT_SENSOR(firmware_version)
  SUB_TEXT_SENSOR(source)
  SUB_TEXT_SENSOR(position_source)
  SUB_TEXT_SENSOR(quality)
  SUB_TEXT_SENSOR(research_record)
  SUB_TEXT_SENSOR(update_status)
#endif

 protected:
  void step_update_guard_(uint32_t now_ms);
  void publish_update_status_();
  checkbaby_mr60bha2_update::UpdateGuard guard_;
  checkbaby_mr60bha2_update::GuardConfig guard_config_{};
#ifdef USE_CHECKBABY_UPDATE_GUARD
  safe_mode::SafeModeComponent *safe_mode_{nullptr};
#endif
  uint32_t radar_frames_{0};
  void clear_research_();
  void advance_research_(double now_s);
  void publish_research_(bool ready);
  ResearchConfig research_config_{};
  checkbaby_mr60bha2_dsp::ResearchSweep sweep_;
  const char *mode_{"Off"};
  bool recorded_{false};
  bool record_initialized_{false};
  uint32_t research_max_slice_us_{0};
  uint32_t research_cost_us_{0};
  uint32_t research_drops_{0};
  checkbaby_mr60bha2_dsp::Mr60bha2Processor processor_;
  checkbaby_mr60bha2_dsp::MonotonicMillis clock_;
  uint32_t publish_interval_ms_{2000};
  uint32_t last_publish_ms_{0};
  uint32_t heartbeat_counter_{0};
  bool config_rejected_{false};
  bool loop_started_{false};
  uint32_t last_loop_ms_{0};
  uint32_t max_loop_gap_ms_{0};
  uint32_t max_eval_us_{0};
  uint32_t uart_discard_events_{0};
  uint32_t last_firmware_key_{0xFFFFFFFFU};
};

}  // namespace checkbaby_mr60bha2
}  // namespace esphome
