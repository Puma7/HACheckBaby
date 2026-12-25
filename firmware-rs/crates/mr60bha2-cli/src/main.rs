//! Host CLI for CheckBaby MR60BHA2 DSP:
//! - `conformance <scenarios.txt>`: run shared C++/Rust conformance scenarios and emit canonical lines
//! - `replay <capture_file> [--profile infant|adult] [--eval-s 2.0]`:
//!   replay a real raw-binary or hex-dumped UART capture from an MR60BHA2 module and inspect
//!   version, frame-type counts and checksums. Only timestamped hex supports
//!   acquisition cadence and vital status estimates.
//!
//! NOT A MEDICAL DEVICE. Output is a breathing-movement hint only.

use std::collections::BTreeMap;
use std::env;
use std::fs;
use std::io::{self, BufRead};
use std::process::ExitCode;

use mr60bha2_dsp::{
    encode_frame, Config, Mr60bha2Processor, Output, Profile, FRAME_ALT_POSITION,
    FRAME_BREATH_RATE, FRAME_DISTANCE, FRAME_FIRMWARE, FRAME_HEART_RATE, FRAME_HUMAN_EXIST,
    FRAME_PHASE, FRAME_POINT_CLOUD, FRAME_STATUS_CODE, FRAME_TARGET_INFO, MAX_FRAME_LEN,
};

const TWO_PI: f32 = core::f32::consts::TAU;

fn fmt_opt_f32(v: f32) -> String {
    if v.is_finite() {
        // Avoid "-0.0" formatting discrepancy between libc and Rust.
        let clean = if v.abs() < 0.05 { 0.0 } else { v };
        format!("{clean:.1}")
    } else {
        "nan".to_string()
    }
}

fn format_eval_line(scenario: &str, t_s: f64, out: &Output) -> String {
    let fw = if out.has_firmware {
        format!("{}.{}.{}", out.fw_major, out.fw_sub, out.fw_modified)
    } else {
        "none".to_string()
    };
    let sc = if out.has_status_code {
        out.status_code.to_string()
    } else {
        "none".to_string()
    };
    format!(
        "SCENARIO={} t={:.2} status={} in_bed_valid={} in_bed={} motion={} phase_dsp={} breath={} heart={} dist={} targets={} in_bed_targets={} phase_hz={} frames={} phase_frames={} cksum_err={} fw={} sc={}",
        scenario,
        t_s,
        out.status.as_str(),
        u8::from(out.in_bed_valid),
        u8::from(out.in_bed),
        u8::from(out.motion),
        u8::from(out.phase_dsp_active),
        fmt_opt_f32(out.breath_rate),
        fmt_opt_f32(out.heart_rate),
        fmt_opt_f32(out.distance_cm),
        out.target_count,
        out.targets_in_bed,
        fmt_opt_f32(out.phase_rate_hz),
        out.frames_ok,
        out.phase_frames_ok,
        out.checksum_errors,
        fw,
        sc,
    )
}

fn parse_hex(s: &str) -> Result<Vec<u8>, String> {
    let clean: String = s.chars().filter(|c| !c.is_whitespace()).collect();
    if clean.len() % 2 != 0 {
        return Err(format!("odd hex length: {}", clean.len()));
    }
    let mut out = Vec::with_capacity(clean.len() / 2);
    for pair in clean.as_bytes().chunks_exact(2) {
        let hex_str = std::str::from_utf8(pair).map_err(|e| e.to_string())?;
        let byte = u8::from_str_radix(hex_str, 16).map_err(|e| e.to_string())?;
        out.push(byte);
    }
    Ok(out)
}

fn feed_encoded(proc: &mut Mr60bha2Processor, frame_type: u16, payload: &[u8], t_s: f64) {
    let mut buf = [0u8; MAX_FRAME_LEN];
    let n = encode_frame(0x0001, frame_type, payload, &mut buf).expect("frame fits");
    for &b in &buf[..n] {
        proc.feed(b, t_s);
    }
}

fn run_conformance(path: &str, out_w: &mut impl io::Write) -> Result<(), String> {
    let file = fs::File::open(path).map_err(|e| format!("open {path}: {e}"))?;
    let reader = io::BufReader::new(file);
    let mut scenario = String::from("default");
    let mut proc = Mr60bha2Processor::default();

    for (line_no, line_res) in reader.lines().enumerate() {
        let line = line_res.map_err(|e| e.to_string())?;
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }
        let parts: Vec<&str> = trimmed.split_whitespace().collect();
        let cmd = parts[0];
        let p_f64 = |idx: usize| -> Result<f64, String> {
            parts
                .get(idx)
                .ok_or_else(|| format!("line {}: missing arg {idx}", line_no + 1))?
                .parse::<f64>()
                .map_err(|e| format!("line {}: {e}", line_no + 1))
        };
        let p_f32 = |idx: usize| -> Result<f32, String> {
            parts
                .get(idx)
                .ok_or_else(|| format!("line {}: missing arg {idx}", line_no + 1))?
                .parse::<f32>()
                .map_err(|e| format!("line {}: {e}", line_no + 1))
        };
        let p_u32 = |idx: usize| -> Result<u32, String> {
            parts
                .get(idx)
                .ok_or_else(|| format!("line {}: missing arg {idx}", line_no + 1))?
                .parse::<u32>()
                .map_err(|e| format!("line {}: {e}", line_no + 1))
        };
        let p_i32 = |idx: usize| -> Result<i32, String> {
            parts
                .get(idx)
                .ok_or_else(|| format!("line {}: missing arg {idx}", line_no + 1))?
                .parse::<i32>()
                .map_err(|e| format!("line {}: {e}", line_no + 1))
        };

        match cmd {
            "SCENARIO" => {
                scenario = parts
                    .get(1)
                    .ok_or_else(|| format!("line {}: missing scenario name", line_no + 1))?
                    .to_string();
                proc = Mr60bha2Processor::new(Config::default());
            }
            "PROFILE" => {
                let p = match parts.get(1).copied() {
                    Some("infant") => Profile::Infant,
                    Some("adult") => Profile::Adult,
                    other => return Err(format!("line {}: unknown profile {other:?}", line_no + 1)),
                };
                proc.set_profile(p);
            }
            "LEAVE_DELAY" => {
                proc.config_mut().leave_delay_s = p_f32(1)?;
            }
            "ENTER_DELAY" => {
                proc.config_mut().enter_delay_s = p_f32(1)?;
            }
            "BED_ZONE" => {
                proc.set_bed_zone(p_f32(1)?, p_f32(2)?, p_f32(3)?, p_f32(4)?);
            }
            "BED_YAW" => {
                proc.set_bed_yaw_deg(p_f32(1)?);
            }
            "BED_WINDOW" => {
                // Use the distance window instead of the rectangle.
                proc.config_mut().use_2d_zone = false;
                proc.set_distance_window(p_f32(1)?, p_f32(2)?);
            }
            "RAW_HEX" => {
                let t_s = p_f64(1)?;
                let hex = parts
                    .get(2)
                    .ok_or_else(|| format!("line {}: missing hex", line_no + 1))?;
                for b in parse_hex(hex)? {
                    proc.feed(b, t_s);
                }
            }
            "PHASE" => {
                let t_s = p_f64(1)?;
                let mut payload = [0u8; 12];
                payload[0..4].copy_from_slice(&p_f32(2)?.to_le_bytes());
                payload[4..8].copy_from_slice(&p_f32(3)?.to_le_bytes());
                payload[8..12].copy_from_slice(&p_f32(4)?.to_le_bytes());
                feed_encoded(&mut proc, FRAME_PHASE, &payload, t_s);
            }
            "PHASE_SINE" => {
                let t_start = p_f64(1)?;
                let count = p_u32(2)?;
                let dt_s = p_f64(3)?;
                let breath_amp = p_f32(4)?;
                let breath_hz = p_f32(5)?;
                let heart_amp = p_f32(6)?;
                let heart_hz = p_f32(7)?;
                let tx = p_f32(8)?;
                let ty = p_f32(9)?;
                for i in 0..count {
                    let t = t_start + f64::from(i) * dt_s;
                    if i % 5 == 0 {
                        let mut tp = [0u8; 20];
                        tp[0..4].copy_from_slice(&1u32.to_le_bytes());
                        tp[4..8].copy_from_slice(&tx.to_le_bytes());
                        tp[8..12].copy_from_slice(&ty.to_le_bytes());
                        tp[12..16].copy_from_slice(&0i32.to_le_bytes());
                        tp[16..20].copy_from_slice(&1i32.to_le_bytes());
                        feed_encoded(&mut proc, FRAME_TARGET_INFO, &tp, t);
                    }
                    let tf = t as f32;
                    let total = breath_amp * libm::sinf(TWO_PI * breath_hz * tf)
                        + heart_amp * libm::sinf(TWO_PI * heart_hz * tf);
                    let mut pp = [0u8; 12];
                    pp[0..4].copy_from_slice(&total.to_le_bytes());
                    feed_encoded(&mut proc, FRAME_PHASE, &pp, t);
                }
            }
            "CHANNELS" => {
                // Both phase channels with their own tone, and an evaluation every 2 s that is not printed.
                let t_start = p_f64(1)?;
                let count = p_u32(2)?;
                let dt_s = p_f64(3)?;
                let (total_amp, total_hz) = (p_f32(4)?, p_f32(5)?);
                let (breath_amp, breath_hz) = (p_f32(6)?, p_f32(7)?);
                let mut evaluated = t_start;
                for i in 0..count {
                    let t = t_start + f64::from(i) * dt_s;
                    let tf = t as f32;
                    let mut dp = [0u8; 8];
                    dp[0..4].copy_from_slice(&1u32.to_le_bytes());
                    dp[4..8].copy_from_slice(&70.0f32.to_le_bytes());
                    feed_encoded(&mut proc, FRAME_DISTANCE, &dp, t);
                    let total = total_amp * libm::sinf(TWO_PI * total_hz * tf);
                    let breath = breath_amp * libm::sinf(TWO_PI * breath_hz * tf);
                    let mut pp = [0u8; 12];
                    pp[0..4].copy_from_slice(&total.to_le_bytes());
                    pp[4..8].copy_from_slice(&breath.to_le_bytes());
                    feed_encoded(&mut proc, FRAME_PHASE, &pp, t);
                    if t - evaluated >= 2.0 {
                        evaluated = t;
                        proc.evaluate(t);
                    }
                }
            }
            "BREATH" => {
                let t_s = p_f64(1)?;
                feed_encoded(&mut proc, FRAME_BREATH_RATE, &p_f32(2)?.to_le_bytes(), t_s);
            }
            "HEART" => {
                let t_s = p_f64(1)?;
                feed_encoded(&mut proc, FRAME_HEART_RATE, &p_f32(2)?.to_le_bytes(), t_s);
            }
            "DIST" => {
                let t_s = p_f64(1)?;
                let mut payload = [0u8; 8];
                payload[0..4].copy_from_slice(&p_u32(2)?.to_le_bytes());
                payload[4..8].copy_from_slice(&p_f32(3)?.to_le_bytes());
                feed_encoded(&mut proc, FRAME_DISTANCE, &payload, t_s);
            }
            "DIST4" => {
                let t_s = p_f64(1)?;
                feed_encoded(&mut proc, FRAME_DISTANCE, &p_f32(2)?.to_le_bytes(), t_s);
            }
            "ALT" => {
                let t_s = p_f64(1)?;
                let mut payload = [0u8; 8];
                payload[0..4].copy_from_slice(&p_f32(2)?.to_le_bytes());
                payload[4..8].copy_from_slice(&p_f32(3)?.to_le_bytes());
                feed_encoded(&mut proc, FRAME_ALT_POSITION, &payload, t_s);
            }
            "TARGETS" => {
                let t_s = p_f64(1)?;
                let n = p_u32(2)? as usize;
                let mut payload = Vec::with_capacity(4 + n * 16);
                payload.extend_from_slice(&(n as u32).to_le_bytes());
                for i in 0..n {
                    let base = 3 + i * 4;
                    payload.extend_from_slice(&p_f32(base)?.to_le_bytes());
                    payload.extend_from_slice(&p_f32(base + 1)?.to_le_bytes());
                    payload.extend_from_slice(&p_i32(base + 2)?.to_le_bytes());
                    payload.extend_from_slice(&p_i32(base + 3)?.to_le_bytes());
                }
                feed_encoded(&mut proc, FRAME_TARGET_INFO, &payload, t_s);
            }
            "POINTCLOUD" => {
                let t_s = p_f64(1)?;
                let n = p_u32(2)? as usize;
                let mut payload = Vec::with_capacity(4 + n * 16);
                payload.extend_from_slice(&(n as u32).to_le_bytes());
                for _ in 0..n {
                    payload.extend_from_slice(&0.5f32.to_le_bytes());
                    payload.extend_from_slice(&1.0f32.to_le_bytes());
                    payload.extend_from_slice(&0i32.to_le_bytes());
                    payload.extend_from_slice(&1i32.to_le_bytes());
                }
                feed_encoded(&mut proc, FRAME_POINT_CLOUD, &payload, t_s);
            }
            "HUMAN" => {
                let t_s = p_f64(1)?;
                let v = p_u32(2)? as u16;
                feed_encoded(&mut proc, FRAME_HUMAN_EXIST, &v.to_le_bytes(), t_s);
            }
            "FW" => {
                let t_s = p_f64(1)?;
                let payload = [
                    p_u32(2)? as u8,
                    p_u32(3)? as u8,
                    p_u32(4)? as u8,
                    p_u32(5)? as u8,
                ];
                feed_encoded(&mut proc, FRAME_FIRMWARE, &payload, t_s);
            }
            "STATUS" => {
                let t_s = p_f64(1)?;
                let code = p_u32(2)? as u16;
                feed_encoded(&mut proc, FRAME_STATUS_CODE, &code.to_le_bytes(), t_s);
            }
            "EVAL" => {
                let t_s = p_f64(1)?;
                let out = proc.evaluate(t_s);
                writeln!(out_w, "{}", format_eval_line(&scenario, t_s, &out))
                    .map_err(|e| e.to_string())?;
            }
            other => return Err(format!("line {}: unknown directive '{other}'", line_no + 1)),
        }
    }
    Ok(())
}

fn frame_name(ft: u16) -> &'static str {
    match ft {
        FRAME_TARGET_INFO => "0x0A04 TargetInfo",
        FRAME_POINT_CLOUD => "0x0A08 PointCloud",
        FRAME_PHASE => "0x0A13 Phase",
        FRAME_BREATH_RATE => "0x0A14 BreathRate",
        FRAME_HEART_RATE => "0x0A15 HeartRate",
        FRAME_DISTANCE => "0x0A16 Distance",
        FRAME_ALT_POSITION => "0x0A17 AltPosition",
        FRAME_STATUS_CODE => "0x0A29 StatusCode",
        FRAME_HUMAN_EXIST => "0x0F09 HumanExist",
        FRAME_FIRMWARE => "0xFFFF Firmware",
        _ => "Unknown",
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum ReplayFormat {
    Auto,
    Binary,
    Hex,
    TimestampedHex,
}

fn split_hex_line(line: &str, format: ReplayFormat, line_no: usize) -> Result<(Option<f64>, &str), String> {
    match format {
        ReplayFormat::Hex => Ok((None, line)),
        ReplayFormat::TimestampedHex => {
            let (first, rest) = line
                .split_once(char::is_whitespace)
                .ok_or_else(|| format!("line {}: expected '<timestamp> <hex>'", line_no + 1))?;
            let ts = first
                .parse::<f64>()
                .map_err(|e| format!("line {}: invalid timestamp '{first}': {e}", line_no + 1))?;
            if !ts.is_finite() {
                return Err(format!("line {}: non-finite timestamp", line_no + 1));
            }
            Ok((Some(ts), rest.trim()))
        }
        ReplayFormat::Auto => {
            let Some((first, rest)) = line.split_once(char::is_whitespace) else {
                return Ok((None, line));
            };
            let rest_trimmed = rest.trim();
            // Integer prefixes can be hex words. Only auto-detect an
            // unambiguous fractional timestamp. Explicit timestamped-hex
            // accepts integer seconds as well.
            if first.contains('.') {
                let ts = first.parse::<f64>()
                    .map_err(|e| format!("line {}: invalid timestamp: {e}", line_no + 1))?;
                if !ts.is_finite() {
                    return Err(format!("line {}: non-finite timestamp", line_no + 1));
                }
                Ok((Some(ts), rest_trimmed))
            } else {
                Ok((None, line))
            }
        }
        ReplayFormat::Binary => unreachable!("binary format does not split text lines"),
    }
}

fn format_replay_line(label: &str, t: f64, out: &Output) -> String {
    format!(
        "{} source={} position_source={} quality={} invalid_frames={}",
        format_eval_line(label, t, out), out.source, out.position_source, out.quality, out.invalid_frames
    )
}

fn run_replay(args: &[String], out_w: &mut impl io::Write) -> Result<(), String> {
    let path = args.first().ok_or_else(|| {
        "usage: mr60bha2-cli replay <file> [--profile infant|adult] [--format auto|binary|hex|timestamped-hex] [--eval-s 2.0] [--bed-yaw deg] [--bed-zone x_min,x_max,y_min,y_max] [--bed-distance min,max]"
            .to_string()
    })?;
    let mut cfg = Config::default();
    let mut format = ReplayFormat::Auto;
    let mut eval_s: f64 = 2.0;

    let mut idx = 1;
    while idx < args.len() {
        match args[idx].as_str() {
            "--profile" => {
                idx += 1;
                cfg.profile = match args.get(idx).map(String::as_str) {
                    Some("infant") => Profile::Infant,
                    Some("adult") => Profile::Adult,
                    other => return Err(format!("invalid --profile {other:?}")),
                };
            }
            "--format" => {
                idx += 1;
                format = match args.get(idx).map(String::as_str) {
                    Some("auto") => ReplayFormat::Auto,
                    Some("binary") => ReplayFormat::Binary,
                    Some("hex") => ReplayFormat::Hex,
                    Some("timestamped-hex") => ReplayFormat::TimestampedHex,
                    other => return Err(format!("invalid --format {other:?}")),
                };
            }
            "--eval-s" => {
                idx += 1;
                eval_s = args
                    .get(idx)
                    .ok_or("missing --eval-s value")?
                    .parse::<f64>()
                    .map_err(|e| e.to_string())?;
                if !eval_s.is_finite() || eval_s <= 0.0 {
                    return Err("--eval-s must be positive".to_string());
                }
            }
            "--bed-yaw" => {
                idx += 1;
                let yaw = args
                    .get(idx)
                    .ok_or("missing --bed-yaw value")?
                    .parse::<f32>()
                    .map_err(|e| e.to_string())?;
                if !yaw.is_finite() || !(-90.0..=90.0).contains(&yaw) {
                    return Err("--bed-yaw must be finite within [-90, 90]".to_string());
                }
                cfg.bed_yaw_deg = yaw;
            }
            "--bed-distance" => {
                idx += 1;
                let range = args.get(idx).ok_or("missing --bed-distance value")?;
                let (lo, hi) = range.split_once(',').ok_or("--bed-distance expects min,max")?;
                let lo = lo.trim().parse::<f32>().map_err(|e| e.to_string())?;
                let hi = hi.trim().parse::<f32>().map_err(|e| e.to_string())?;
                if !lo.is_finite() || !hi.is_finite() || lo < 0.0 || lo >= hi {
                    return Err("--bed-distance requires finite 0 <= min < max".to_string());
                }
                cfg.bed_distance_min_cm = lo;
                cfg.bed_distance_max_cm = hi;
            }
            "--bed-zone" => {
                idx += 1;
                let raw_zone = args.get(idx).ok_or("missing --bed-zone value")?;
                let vals: Result<Vec<f32>, _> =
                    raw_zone.split(',').map(|s| s.trim().parse::<f32>()).collect();
                let vals = vals.map_err(|e| format!("invalid --bed-zone: {e}"))?;
                if vals.len() != 4 || vals.iter().any(|v| !v.is_finite()) {
                    return Err("--bed-zone expects x_min,x_max,y_min,y_max (4 finite numbers)".to_string());
                }
                if vals[0] >= vals[1] || vals[2] < 0.0 || vals[2] >= vals[3] {
                    return Err("--bed-zone requires x_min < x_max and 0 <= y_min < y_max".to_string());
                }
                cfg.bed_x_min_cm = vals[0];
                cfg.bed_x_max_cm = vals[1];
                cfg.bed_y_min_cm = vals[2];
                cfg.bed_y_max_cm = vals[3];
            }
            other => return Err(format!("unknown flag '{other}'")),
        }
        idx += 1;
    }

    let raw = fs::read(path).map_err(|e| format!("read {path}: {e}"))?;
    let mut proc = Mr60bha2Processor::new(cfg);
    let mut counts: BTreeMap<u16, u32> = BTreeMap::new();
    let mut next_eval: Option<f64> = None;
    let mut last_t: Option<f64> = None;

    // Auto-detect text hex capture vs raw binary unless --format was set explicitly.
    // Raw binary TinyFrame captures contain ASCII control bytes (0x01 SOF, 0x00 length/ID bytes),
    // whereas text hex captures may include UTF-8 comments (e.g. `# Säugling`) without control chars.
    let is_text_hex = match format {
        ReplayFormat::Binary => false,
        ReplayFormat::Hex | ReplayFormat::TimestampedHex => true,
        ReplayFormat::Auto => std::str::from_utf8(&raw).ok().is_some_and(|s| {
            s.lines().any(|l| !l.trim().is_empty())
                && s.bytes()
                    .all(|b| !b.is_ascii_control() || matches!(b, b'\t' | b'\r' | b'\n'))
        }),
    };

    if is_text_hex {
        let text = std::str::from_utf8(&raw)
            .map_err(|e| format!("invalid UTF-8 for hex capture: {e}"))?;
        let mut timed = None;
        for (line_no, line) in text.lines().enumerate() {
            let trimmed = line.trim();
            if trimmed.is_empty() || trimmed.starts_with('#') {
                continue;
            }
            let (parsed_ts, hex_part) = split_hex_line(trimmed, format, line_no)?;
            if timed.is_some_and(|v| v != parsed_ts.is_some()) {
                return Err(format!("line {}: mixed timed and untimed records, specify --format", line_no + 1));
            }
            timed = Some(parsed_ts.is_some());
            let bytes = parse_hex(hex_part)?;
            let Some(t_s) = parsed_ts else {
                for b in bytes {
                    proc.feed_with(b, 0.0, |ft| *counts.entry(ft).or_insert(0) += 1);
                }
                continue;
            };
            // Prevent a non-progressing evaluation cursor for epoch logs.
            if !(t_s + eval_s).is_finite() || t_s + eval_s <= t_s {
                return Err(format!("line {}: unrepresentable evaluation interval", line_no + 1));
            }
            if let Some(prev_t) = last_t {
                if t_s < prev_t {
                    return Err(format!(
                        "line {}: non-monotonic timestamp {t_s} < {prev_t}",
                        line_no + 1
                    ));
                }
            }

            let eval_cursor = next_eval.get_or_insert(
                // Anchor to 0 for small relative captures (< eval_s), or to first timestamp for epoch logs.
                if t_s >= 0.0 && t_s < eval_s {
                    eval_s
                } else {
                    t_s + eval_s
                },
            );
            // Causal ordering: evaluate every checkpoint strictly before `t_s` BEFORE feeding this record.
            // Checkpoints at exact `t_s` wait until a later timestamp arrives or EOF so multiple frames
            // logged with the same timestamp are all visible at `t_s`.
            while *eval_cursor < t_s {
                let out = proc.evaluate(*eval_cursor);
                writeln!(out_w, "{}", format_replay_line("replay", *eval_cursor, &out))
                    .map_err(|e| e.to_string())?;
                *eval_cursor += eval_s;
            }

            for b in bytes {
                proc.feed_with(b, t_s, |ft| {
                    *counts.entry(ft).or_insert(0) += 1;
                });
            }
            last_t = Some(t_s);
        }
        if let (Some(eval_cursor), Some(final_t)) = (next_eval.as_mut(), last_t) {
            while *eval_cursor <= final_t {
                let out = proc.evaluate(*eval_cursor);
                writeln!(out_w, "{}", format_replay_line("replay", *eval_cursor, &out))
                    .map_err(|e| e.to_string())?;
                *eval_cursor += eval_s;
            }
        }
    } else {
        // A byte stream records neither idle periods nor acquisition times.
        // The zero is a parser placeholder. Never evaluate a timed status from it.
        for b in raw {
            proc.feed_with(b, 0.0, |ft| *counts.entry(ft).or_insert(0) += 1);
        }
    }

    writeln!(out_w, "--- SUMMARY ---").map_err(|e| e.to_string())?;
    if let Some(final_t) = last_t {
        let final_out = proc.evaluate(final_t);
        writeln!(out_w, "{}", format_replay_line("final", final_t, &final_out))
            .map_err(|e| e.to_string())?;
    } else {
        let info = proc.evaluate(0.0);
        let fw = if info.has_firmware {
            format!("{}.{}.{}", info.fw_major, info.fw_sub, info.fw_modified)
        } else {
            "none".to_string()
        };
        writeln!(out_w, "UNTIMED frames={} phase_frames={} cksum_err={} fw={}",
            info.frames_ok, info.phase_frames_ok, info.checksum_errors, fw)
            .map_err(|e| e.to_string())?;
        writeln!(out_w, "Counts only. For timing and estimates use --format timestamped-hex.")
            .map_err(|e| e.to_string())?;
    }
    for (ft, cnt) in &counts {
        writeln!(out_w, "FRAME 0x{ft:04X} ({}) = {cnt}", frame_name(*ft))
            .map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    let mut stdout = io::stdout().lock();
    let result = match args.first().map(String::as_str) {
        Some("conformance") => match args.get(1) {
            Some(path) => run_conformance(path, &mut stdout),
            None => Err("usage: mr60bha2-cli conformance <scenarios.txt>".to_string()),
        },
        Some("replay") => run_replay(&args[1..], &mut stdout),
        _ => Err(
            "usage:\n  mr60bha2-cli conformance <scenarios.txt>\n  mr60bha2-cli replay <capture.bin|hex> [--profile infant|adult] [--format auto|binary|hex|timestamped-hex] [--eval-s 2.0] [--bed-yaw deg] [--bed-zone x_min,x_max,y_min,y_max] [--bed-distance min,max]"
                .to_string(),
        ),
    };

    match result {
        Ok(()) => ExitCode::SUCCESS,
        Err(msg) => {
            eprintln!("error: {msg}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn encode_vec(ft: u16, payload: &[u8]) -> Vec<u8> {
        let mut buf = [0u8; MAX_FRAME_LEN];
        let n = encode_frame(0x0001, ft, payload, &mut buf).unwrap();
        buf[..n].to_vec()
    }

    fn hex_str(bytes: &[u8]) -> String {
        bytes.iter().map(|b| format!("{b:02X}")).collect()
    }

    fn spaced_hex_str(bytes: &[u8]) -> String {
        bytes
            .iter()
            .map(|b| format!("{b:02X}"))
            .collect::<Vec<_>>()
            .join(" ")
    }

    #[test]
    fn parse_hex_handles_whitespace_and_rejects_invalid() {
        assert_eq!(parse_hex("01 0A ff\n").unwrap(), vec![0x01, 0x0A, 0xFF]);
        assert!(parse_hex("01A").is_err());
        assert!(parse_hex("ZZ").is_err());
    }

    #[test]
    fn shared_conformance_scenarios_run_cleanly() {
        let scenarios = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../../esphome/tests/conformance_scenarios.txt");
        let mut out = Vec::new();
        run_conformance(scenarios.to_str().unwrap(), &mut out).unwrap();
        let text = String::from_utf8(out).unwrap();
        let lines: Vec<&str> = text.lines().collect();
        let expected = fs::read_to_string(&scenarios).unwrap().lines()
            .filter(|line| line.trim_start().starts_with("EVAL ")).count();
        assert!(expected >= 31);
        assert_eq!(lines.len(), expected);
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=infant_phase_and_breath_hold")
                && l.contains("status=periodic")
                && l.contains("fw=1.6.12")
                && l.contains("sc=2")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=infant_phase_and_breath_hold") && l.contains("status=no_motion")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=distance_meters_legacy4_alt_position_and_resync")
                && l.contains("dist=72.0")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=alt_position_crib_zone") && l.contains("status=bed_empty")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=false_positive_header_embedded_frame_recovery")
                && l.contains("fw=1.6.12")
                && l.contains("status=periodic")
                && l.contains("breath=34.0")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=alt_position_gross_motion_clears_breathing_evidence")
                && l.contains("t=2.50")
                && l.contains("status=gross_motion")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=alt_position_gross_motion_clears_breathing_evidence")
                && l.contains("t=7.50")
                && l.contains("status=unusable")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=corner_mount_rotated_crib_zone_rejects_parent")
                && l.contains("t=1.50")
                && l.contains("targets=2 in_bed_targets=1")
                && l.contains("status=unusable")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=corner_mount_rotated_crib_zone_rejects_parent")
                && l.contains("t=14.50")
                && l.contains("status=bed_empty")
        }));
        assert!(lines.iter().any(|l| {
            l.contains("SCENARIO=corner_mount_rotated_crib_zone_rejects_parent")
                && l.contains("t=26.50")
                && l.contains("in_bed=1")
                && l.contains("status=periodic")
        }));
        // Pin expected outcomes, including the positive control. A matching
        // regression in both implementations would otherwise pass comparison.
        for (scenario, status, rates) in [
            ("weak04 t=14.00", "periodic", "breath=30.0 heart=nan"),
            ("weak04 t=18.00", "unusable", "breath=nan heart=nan"),
            ("weak04 t=54.00", "unusable", "breath=nan heart=nan"),
            ("weak06 t=14.00", "periodic", "breath=30.0 heart=nan"),
            ("weak06 t=18.00", "unusable", "breath=nan heart=nan"),
            ("weak06 t=20.00", "unusable", "breath=nan heart=nan"),
            ("weak06 t=26.00", "unusable", "breath=nan heart=nan"),
            ("alias95 t=12.00", "unusable", "breath=nan heart=nan"),
            ("alias_exact t=12.00", "unusable", "breath=nan heart=nan"),
            ("harmonic3 t=12.00", "periodic", "breath=42.0 heart=nan"),
            (
                "phase_position_interrupted t=14.20",
                "periodic",
                "breath=42.0 heart=nan",
            ),
            (
                "phase_position_interrupted t=16.00",
                "unusable",
                "breath=nan heart=nan",
            ),
            (
                "phase_position_interrupted t=26.00",
                "periodic",
                "breath=42.0 heart=nan",
            ),
            (
                "phase_position_interrupted t=30.50",
                "unusable",
                "breath=nan heart=nan",
            ),
            (
                "raw_position_interrupted t=0.20",
                "unusable",
                "breath=nan heart=nan",
            ),
            (
                "raw_position_interrupted t=0.30",
                "periodic",
                "breath=36.0 heart=nan",
            ),
            (
                "position_expired t=10.10",
                "unusable",
                "breath=nan heart=nan",
            ),
            (
                "position_expired t=10.20",
                "periodic",
                "breath=36.0 heart=nan",
            ),
            (
                "backwards_evaluation t=1.99",
                "unusable",
                "breath=nan heart=nan",
            ),
            (
                "conflict_expires t=10.10",
                "unusable",
                "breath=nan heart=nan",
            ),
            (
                "conflict_expires t=10.20",
                "periodic",
                "breath=36.0 heart=nan",
            ),
            (
                "in_band_pair t=12.00",
                "periodic",
                "breath=42.0 heart=144.0",
            ),
        ] {
            let prefix = format!("SCENARIO={scenario} status={status} ");
            assert!(
                lines
                    .iter()
                    .any(|l| l.starts_with(&prefix) && l.contains(rates)),
                "expected {prefix}... {rates}"
            );
        }
    }

    #[test]
    fn replay_requires_time_for_rates_and_rejects_bursts() {
        let path = env::temp_dir().join(format!("checkbaby_timing_{}.log", std::process::id()));
        let mut binary = Vec::new();
        let mut plain = String::new();
        let mut timed = String::new();
        let mut burst = String::new();
        let mut target = vec![1, 0, 0, 0];
        target.extend_from_slice(&0.0f32.to_le_bytes());
        target.extend_from_slice(&0.70f32.to_le_bytes());
        target.extend_from_slice(&[0, 0, 0, 0, 1, 0, 0, 0]);
        for i in 0..=120 {
            let time = f64::from(i) / 10.0;
            let mut add_frame = |frame: Vec<u8>| {
                let hex = hex_str(&frame);
                binary.extend_from_slice(&frame);
                plain.push_str(&format!("{hex}\n"));
                timed.push_str(&format!("{time:.3} {hex}\n"));
                burst.push_str(&format!("{:.3} {hex}\n", (time * 2.0).ceil() / 2.0));
            };
            if i % 5 == 0 {
                add_frame(encode_vec(FRAME_TARGET_INFO, &target));
            }
            let mut phase = [0u8; 12];
            let x = 0.6 * (TWO_PI * 1.3 * time as f32).sin();
            phase[..4].copy_from_slice(&x.to_le_bytes());
            add_frame(encode_vec(FRAME_PHASE, &phase));
        }
        let replay = |input: &[u8]| {
            fs::write(&path, input).unwrap();
            let mut out = Vec::new();
            run_replay(&[path.to_string_lossy().into_owned()], &mut out)
                .map(|()| String::from_utf8(out).unwrap())
        };
        let regular = replay(timed.as_bytes()).unwrap();
        assert!(regular.contains("SCENARIO=final t=12.00 status=periodic"));
        assert!(regular.contains("breath=78.0 heart=nan"));
        assert!(regular.contains("phase_hz=10.0"));
        assert!(regular.contains("source=phase position_source=2d quality=periodic"));
        let coalesced = replay(burst.as_bytes()).unwrap();
        assert!(!coalesced.contains("status=periodic"));
        assert!(!coalesced.contains("heart=162.0"));
        for input in [binary.as_slice(), plain.as_bytes()] {
            let summary = replay(input).unwrap();
            assert!(summary.contains("UNTIMED frames=146"));
            assert!(summary.contains("FRAME 0x0A13 (0x0A13 Phase) = 121"));
            for forbidden in ["SCENARIO=", "phase_hz=", "breath=", "heart=", "status="] {
                assert!(!summary.contains(forbidden));
            }
        }
        assert!(replay(b"0.0 01\n01\n").is_err());
        let _ = fs::remove_file(path);
    }

    #[test]
    fn replay_supports_timestamped_hex_spaced_hex_causal_eval_and_resync_counts() {
        let tmp = env::temp_dir();
        let pid = std::process::id();
        let hex_path = tmp.join(format!("checkbaby_replay_{pid}.hex"));
        let bin_path = tmp.join(format!("checkbaby_replay_{pid}.bin"));
        let epoch_path = tmp.join(format!("checkbaby_replay_epoch_{pid}.hex"));
        let spaced_path = tmp.join(format!("checkbaby_replay_spaced_{pid}.hex"));
        let gap_path = tmp.join(format!("checkbaby_replay_gap_{pid}.hex"));
        let resync_path = tmp.join(format!("checkbaby_replay_resync_{pid}.bin"));

        let fw_frame = encode_vec(FRAME_FIRMWARE, &[0, 1, 6, 12]);
        let mut dist_payload = [0u8; 8];
        dist_payload[0..4].copy_from_slice(&1u32.to_le_bytes());
        dist_payload[4..8].copy_from_slice(&0.70f32.to_le_bytes());
        let dist_frame = encode_vec(FRAME_DISTANCE, &dist_payload);
        let breath_frame = encode_vec(FRAME_BREATH_RATE, &34.0f32.to_le_bytes());
        let status_frame = encode_vec(FRAME_STATUS_CODE, &2u16.to_le_bytes());

        // 1) Timestamped hex with UTF-8 comment: checkpoint at 2.00 must run BEFORE 2.10 status frame!
        let hex_content = format!(
            "# Messung für Kinderzimmer (UTF-8 Kommentar)\n0.50 {}\n1.00 {}\n1.50 {}\n2.10 {}\n",
            hex_str(&fw_frame),
            hex_str(&dist_frame),
            hex_str(&breath_frame),
            hex_str(&status_frame),
        );
        fs::write(&hex_path, hex_content).unwrap();

        let mut out_hex = Vec::new();
        let hex_args = vec![
            hex_path.to_string_lossy().into_owned(),
            "--profile".to_string(),
            "infant".to_string(),
            "--eval-s".to_string(),
            "2.0".to_string(),
        ];
        run_replay(&hex_args, &mut out_hex).unwrap();
        let text_hex = String::from_utf8(out_hex).unwrap();
        // Causal check: at t=2.00, status frame at t=2.10 has NOT arrived yet (sc=none),
        // while final summary at t=2.10 DOES have sc=2.
        assert!(text_hex.lines().any(|l| l.contains("SCENARIO=replay t=2.00") && l.contains("sc=none")));
        assert!(text_hex.lines().any(|l| l.contains("SCENARIO=final t=2.10") && l.contains("sc=2")));
        assert!(text_hex.contains("fw=1.6.12"));
        assert!(text_hex.contains("dist=70.0"));
        let mut radial = Vec::new();
        run_replay(
            &[hex_path.to_string_lossy().into_owned(), "--bed-zone".into(),
              "0,75,90,135".into(), "--bed-distance".into(), "50,85".into()],
            &mut radial,
        ).unwrap();
        assert!(String::from_utf8(radial).unwrap().contains("status=periodic"));
        assert!(text_hex.contains("FRAME 0xFFFF (0xFFFF Firmware) = 1"));
        assert!(text_hex.contains("FRAME 0x0A16 (0x0A16 Distance) = 1"));

        // 2) Causal gap check (1.0 s -> 60.0 s): checkpoint at 20.0 s must report UNUSABLE (UART timeout),
        //    never leaking the 60.0 s breath frame backwards in time!
        let gap_content = format!(
            "1.0 {}\n1.0 {}\n60.0 {}\n60.0 {}\n",
            hex_str(&dist_frame),
            hex_str(&breath_frame),
            hex_str(&dist_frame),
            hex_str(&breath_frame),
        );
        fs::write(&gap_path, gap_content).unwrap();
        let mut out_gap = Vec::new();
        run_replay(
            &[
                gap_path.to_string_lossy().into_owned(),
                "--eval-s".to_string(),
                "10.0".to_string(),
            ],
            &mut out_gap,
        )
        .unwrap();
        let text_gap = String::from_utf8(out_gap).unwrap();
        assert!(text_gap.lines().any(|l| l.contains("SCENARIO=replay t=20.00") && l.contains("status=unusable")));
        assert!(text_gap.lines().any(|l| l.contains("SCENARIO=replay t=60.00") && l.contains("status=periodic")));

        // 3) Plain whitespace-separated hex bytes (`01 00 01 ...`): `01` must NOT be stripped as timestamp!
        let spaced_content = format!(
            "{}\n{}\n{}\n",
            spaced_hex_str(&fw_frame),
            spaced_hex_str(&dist_frame),
            spaced_hex_str(&breath_frame),
        );
        fs::write(&spaced_path, spaced_content).unwrap();
        let mut out_spaced = Vec::new();
        run_replay(&[spaced_path.to_string_lossy().into_owned()], &mut out_spaced).unwrap();
        let text_spaced = String::from_utf8(out_spaced).unwrap();
        assert!(text_spaced.contains("fw=1.6.12"));
        assert!(text_spaced.contains("UNTIMED"));
        assert!(!text_spaced.contains("status="));
        assert!(text_spaced.contains("FRAME 0xFFFF (0xFFFF Firmware) = 1"));
        assert!(text_spaced.contains("FRAME 0x0A16 (0x0A16 Distance) = 1"));
        assert!(text_spaced.contains("FRAME 0x0A14 (0x0A14 BreathRate) = 1"));

        // 4) Unix epoch timestamps anchor cleanly without looping from 0.
        let epoch_content = format!(
            "# Unix epoch timestamps\n1700000000.50 {}\n1700000001.00 {}\n1700000003.00 {}\n",
            hex_str(&fw_frame),
            hex_str(&dist_frame),
            hex_str(&breath_frame),
        );
        fs::write(&epoch_path, epoch_content).unwrap();
        let mut out_epoch = Vec::new();
        run_replay(
            &[
                epoch_path.to_string_lossy().into_owned(),
                "--eval-s".to_string(),
                "2.0".to_string(),
            ],
            &mut out_epoch,
        )
        .unwrap();
        let text_epoch = String::from_utf8(out_epoch).unwrap();
        assert!(text_epoch.contains("SCENARIO=replay t=1700000002.50"));
        assert!(text_epoch.contains("SCENARIO=final t=1700000003.00") && text_epoch.contains("status=periodic"));

        // 5) Raw binary capture works and multi-frame resync counts EVERY recovered frame in histogram.
        let mut bin_content = Vec::new();
        bin_content.extend_from_slice(&fw_frame);
        bin_content.extend_from_slice(&dist_frame);
        bin_content.extend_from_slice(&breath_frame);
        bin_content.extend_from_slice(&status_frame);
        fs::write(&bin_path, bin_content).unwrap();

        let mut out_bin = Vec::new();
        run_replay(
            &[
                bin_path.to_string_lossy().into_owned(),
                "--profile".to_string(),
                "adult".to_string(),
            ],
            &mut out_bin,
        )
        .unwrap();
        let text_bin = String::from_utf8(out_bin).unwrap();
        assert!(text_bin.contains("fw=1.6.12"));
        assert!(text_bin.contains("UNTIMED"));
        assert!(!text_bin.contains("phase_hz="));
        assert!(text_bin.contains("FRAME 0x0A14 (0x0A14 BreathRate) = 1"));

        // False-positive header claiming 25-byte payload enclosing BOTH fw (13 B) + breath (13 B):
        // when the 25th payload byte + trailing byte fail checksum, BOTH frames are recovered in ONE feed() call!
        let mut fake_hdr = vec![0x01u8, 0x00, 0x01, 0x00, 25, 0x0A, 0x14];
        fake_hdr.push(mr60bha2_dsp::calc_checksum(&fake_hdr));
        let mut resync_bin = fake_hdr;
        resync_bin.extend_from_slice(&fw_frame);
        resync_bin.extend_from_slice(&breath_frame);
        fs::write(&resync_path, resync_bin).unwrap();
        let mut out_resync = Vec::new();
        run_replay(&[resync_path.to_string_lossy().into_owned()], &mut out_resync).unwrap();
        let text_resync = String::from_utf8(out_resync).unwrap();
        assert!(text_resync.contains("frames=2"));
        assert!(text_resync.contains("FRAME 0xFFFF (0xFFFF Firmware) = 1"));
        assert!(text_resync.contains("FRAME 0x0A14 (0x0A14 BreathRate) = 1"));

        // 6) Corner-mount replay flags (--bed-yaw + --bed-zone) apply rotated crib zone and reject invalid values.
        let mut t_payload = Vec::with_capacity(4 + 32);
        t_payload.extend_from_slice(&2u32.to_le_bytes());
        // Parent outside left crib rail: sensor (-0.467, 0.406) -> crib (-15, 60) -> rejected
        t_payload.extend_from_slice(&(-0.467f32).to_le_bytes());
        t_payload.extend_from_slice(&0.406f32.to_le_bytes());
        t_payload.extend_from_slice(&0i32.to_le_bytes());
        t_payload.extend_from_slice(&1i32.to_le_bytes());
        // Baby straight ahead of boresight: sensor (0.00, 0.90) -> crib (+51.6, +73.7) -> accepted
        t_payload.extend_from_slice(&0.00f32.to_le_bytes());
        t_payload.extend_from_slice(&0.90f32.to_le_bytes());
        t_payload.extend_from_slice(&0i32.to_le_bytes());
        t_payload.extend_from_slice(&2i32.to_le_bytes());
        let corner_path = tmp.join(format!("checkbaby_test_corner_{pid}.hex"));
        let corner_content = format!(
            "1.00 {}\n1.00 {}\n",
            hex_str(&encode_vec(FRAME_TARGET_INFO, &t_payload)),
            hex_str(&breath_frame),
        );
        fs::write(&corner_path, corner_content).unwrap();
        let mut out_corner = Vec::new();
        run_replay(
            &[
                corner_path.to_string_lossy().into_owned(),
                "--bed-yaw".to_string(),
                "35".to_string(),
                "--bed-zone".to_string(),
                "0,75,20,135".to_string(),
            ],
            &mut out_corner,
        )
        .unwrap();
        let text_corner = String::from_utf8(out_corner).unwrap();
        assert!(text_corner.contains("targets=2 in_bed_targets=1"));
        assert!(text_corner.contains("status=unusable"));

        // Reject invalid flags / non-positive intervals / out-of-range yaw or bed-zone.
        for bad_args in [
            vec![bin_path.to_string_lossy().into_owned(), "--eval-s".to_string(), "0".to_string()],
            vec![bin_path.to_string_lossy().into_owned(), "--bed-yaw".to_string(), "120".to_string()],
            vec![bin_path.to_string_lossy().into_owned(), "--bed-distance".to_string(), "75,75".to_string()],
            vec![bin_path.to_string_lossy().into_owned(), "--bed-distance".to_string(), "0,nan".to_string()],
            vec![bin_path.to_string_lossy().into_owned(), "--bed-zone".to_string(), "50,10,20,120".to_string()],
            vec![bin_path.to_string_lossy().into_owned(), "--bed-zone".to_string(), "0,60,-5,120".to_string()],
        ] {
            assert!(run_replay(&bad_args, &mut Vec::new()).is_err());
        }

        for p in [hex_path, bin_path, epoch_path, spaced_path, gap_path, resync_path, corner_path] {
            let _ = fs::remove_file(p);
        }
    }
}

