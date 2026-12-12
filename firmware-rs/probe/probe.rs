//! Link the FFI for inspection only. No board startup, I/O or runtime.
#![no_std]
#![no_main]

extern crate mr60bha2_dsp;

#[panic_handler]
fn panic(_info: &core::panic::PanicInfo) -> ! {
    loop {
        core::hint::spin_loop();
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    loop {
        core::hint::spin_loop();
    }
}
