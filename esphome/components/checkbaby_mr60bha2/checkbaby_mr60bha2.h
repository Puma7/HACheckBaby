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

#include "mr60bha2_dsp.h"

namespace esphome {
namespace checkbaby_mr60bha2 {

class CheckBabyMR60BHA2Component : public Component, public uart::UARTDevice {
 public:
  float get_setup_priority() const override { return setup_priority::LATE; }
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
    }
  }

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
#endif
#ifdef USE_TEXT_SENSOR
  SUB_TEXT_SENSOR(vital_status)
  SUB_TEXT_SENSOR(firmware_version)
  SUB_TEXT_SENSOR(source)
  SUB_TEXT_SENSOR(position_source)
  SUB_TEXT_SENSOR(quality)
#endif

 protected:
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
