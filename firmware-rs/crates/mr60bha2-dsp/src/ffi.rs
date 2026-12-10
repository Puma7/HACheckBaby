//! Optional C ABI (`--features ffi`) allowing C/C++ firmware (e.g. ESP-IDF or
//! future Rust-enabled ESPHome builds) to drive [`Mr60bha2Processor`] directly
//! without any dynamic allocation.
//!
//! Callers allocate storage of size `checkbaby_mr60bha2_processor_size()` and
//! alignment `checkbaby_mr60bha2_processor_align()`, initialize it via
//! `checkbaby_mr60bha2_init()`, then call `feed` and `evaluate`.

#![allow(unsafe_code)]

use crate::{Config, Mr60bha2Processor, Output};

/// Size in bytes required to hold an in-place [`Mr60bha2Processor`].
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_processor_size() -> usize {
    core::mem::size_of::<Mr60bha2Processor>()
}

/// Alignment in bytes required for an in-place [`Mr60bha2Processor`].
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_processor_align() -> usize {
    core::mem::align_of::<Mr60bha2Processor>()
}

/// ABI size of [`Config`] for cross-language layout checks.
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_config_size() -> usize {
    core::mem::size_of::<Config>()
}

/// ABI size of [`Output`] for cross-language layout checks.
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_output_size() -> usize {
    core::mem::size_of::<Output>()
}

/// Return a default [`Config`] struct by value.
#[unsafe(no_mangle)]
pub extern "C" fn checkbaby_mr60bha2_default_config() -> Config {
    Config::default()
}

/// Initialize a caller-owned [`Mr60bha2Processor`] buffer in place.
///
/// # Safety
/// `slot` must point to writable memory of at least `checkbaby_mr60bha2_processor_size()`
/// bytes aligned to `checkbaby_mr60bha2_processor_align()`. If `cfg` is non-null, it must
/// point to a valid [`Config`].
#[unsafe(no_mangle)]
pub unsafe extern "C" fn checkbaby_mr60bha2_init(
    slot: *mut Mr60bha2Processor,
    cfg: *const Config,
) -> bool {
    if slot.is_null() {
        return false;
    }
    let config = if cfg.is_null() {
        Config::default()
    } else {
        // SAFETY: Caller guarantees `cfg` points to a valid `Config`.
        unsafe { *cfg }
    };
    // SAFETY: Caller guarantees `slot` is valid, properly aligned writable storage.
    unsafe {
        slot.write(Mr60bha2Processor::new(config));
    }
    true
}

/// Feed a single UART byte into an initialized processor. Returns `true` when a complete
/// checksum-valid frame was parsed.
///
/// # Safety
/// `proc` must point to an initialized [`Mr60bha2Processor`] created by `checkbaby_mr60bha2_init`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn checkbaby_mr60bha2_feed(
    proc: *mut Mr60bha2Processor,
    byte: u8,
    now_s: f64,
) -> bool {
    // SAFETY: Caller guarantees `proc` is valid and exclusively borrowed during the call.
    let Some(p) = (unsafe { proc.as_mut() }) else {
        return false;
    };
    p.feed(byte, now_s).is_some()
}

/// Evaluate current vital status and rates into `out`.
///
/// # Safety
/// `proc` must point to an initialized [`Mr60bha2Processor`], and `out` must point to writable
/// [`Output`] storage.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn checkbaby_mr60bha2_evaluate(
    proc: *mut Mr60bha2Processor,
    now_s: f64,
    out: *mut Output,
) -> bool {
    // SAFETY: Caller guarantees both pointers are valid and properly aligned.
    let (Some(p), Some(dst)) = (unsafe { proc.as_mut() }, unsafe { out.as_mut() }) else {
        return false;
    };
    *dst = p.evaluate(now_s);
    true
}
