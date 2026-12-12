/* C/C++ FFI header for the Rust `mr60bha2-dsp` crate (`--features ffi`).
 *
 * NOT A MEDICAL DEVICE. Output is a breathing-movement hint only.
 */
#ifndef CHECKBABY_MR60BHA2_FFI_H
#define CHECKBABY_MR60BHA2_FFI_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum CheckBabyMr60bha2Profile {
  CHECKBABY_PROFILE_INFANT = 0,
  CHECKBABY_PROFILE_ADULT = 1,
};

enum CheckBabyMr60bha2VitalStatus {
  CHECKBABY_STATUS_UNUSABLE = 0,
  CHECKBABY_STATUS_BED_EMPTY = 1,
  CHECKBABY_STATUS_GROSS_MOTION = 2,
  CHECKBABY_STATUS_PERIODIC = 3,
  CHECKBABY_STATUS_NO_MOTION = 4,
  CHECKBABY_STATUS_RAW_LOW = 5,
};

typedef struct CheckBabyMr60bha2Config {
  uint8_t profile;
  bool use_2d_zone;
  float bed_x_min_cm;
  float bed_x_max_cm;
  float bed_y_min_cm;
  float bed_y_max_cm;
  float bed_yaw_deg;
  float bed_distance_min_cm;
  float bed_distance_max_cm;
  float enter_delay_s;
  float leave_delay_s;
  float phase_window_s;
  float recent_quiet_s;
  float gross_motion_rad_s;
  float gross_motion_hold_s;
  float uart_timeout_s;
  float min_breath_amp_rad;
  float min_breath_snr;
  float min_heart_amp_rad;
  float min_heart_snr;
  int32_t gross_motion_doppler;
} CheckBabyMr60bha2Config;

typedef struct CheckBabyMr60bha2Output {
  uint8_t status;
  bool in_bed_valid;
  bool in_bed;
  bool motion;
  bool phase_dsp_active;
  float breath_rate;
  float heart_rate;
  float distance_cm;
  float phase_amplitude;
  float phase_snr;
  float phase_rate_hz;
  uint32_t target_count;
  uint32_t targets_in_bed;
  uint32_t frames_ok;
  uint32_t phase_frames_ok;
  uint32_t checksum_errors;
  uint16_t status_code;
  bool has_status_code;
  uint8_t fw_major;
  uint8_t fw_sub;
  uint8_t fw_modified;
  bool has_firmware;
} CheckBabyMr60bha2Output;

typedef struct CheckBabyMr60bha2Processor CheckBabyMr60bha2Processor;

size_t checkbaby_mr60bha2_processor_size(void);
size_t checkbaby_mr60bha2_processor_align(void);
size_t checkbaby_mr60bha2_config_size(void);
size_t checkbaby_mr60bha2_output_size(void);
CheckBabyMr60bha2Config checkbaby_mr60bha2_default_config(void);
bool checkbaby_mr60bha2_init(CheckBabyMr60bha2Processor *slot, const CheckBabyMr60bha2Config *cfg);
bool checkbaby_mr60bha2_set_config(CheckBabyMr60bha2Processor *proc, const CheckBabyMr60bha2Config *cfg);
bool checkbaby_mr60bha2_feed(CheckBabyMr60bha2Processor *proc, uint8_t byte, double now_s);
bool checkbaby_mr60bha2_evaluate(CheckBabyMr60bha2Processor *proc, double now_s, CheckBabyMr60bha2Output *out);

#ifdef __cplusplus
}
#endif

#endif /* CHECKBABY_MR60BHA2_FFI_H */
