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

#ifdef USE_BINARY_SENSOR
  SUB_BINARY_SENSOR(in_bed)
  SUB_BINARY_SENSOR(motion)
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
  SUB_SENSOR(heartbeat)
#endif
#ifdef USE_TEXT_SENSOR
  SUB_TEXT_SENSOR(vital_status)
  SUB_TEXT_SENSOR(firmware_version)
#endif

 protected:
  checkbaby_mr60bha2_dsp::Mr60bha2Processor processor_;
  checkbaby_mr60bha2_dsp::MonotonicMillis clock_;
  uint32_t publish_interval_ms_{2000};
  uint32_t last_publish_ms_{0};
  uint32_t heartbeat_counter_{0};
  uint32_t last_firmware_key_{0xFFFFFFFFU};
};

}  // namespace checkbaby_mr60bha2
}  // namespace esphome
