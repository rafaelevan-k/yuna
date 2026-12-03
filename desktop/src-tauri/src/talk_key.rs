//! Tahan Ctrl+Alt untuk bicara ke Yuna (push-to-talk), dari aplikasi mana pun.
//!
//! Shortcut global biasa butuh tombol selain modifier, jadi Ctrl+Alt saja dipantau lewat
//! hook keyboard tingkat rendah Windows (cara yang sama dipakai push-to-talk Discord).
//! Hook hanya MENGAMATI: setiap tombol tetap diteruskan ke aplikasi yang sedang dipakai.
//!
//! Event ke frontend:
//! - "talk-start"  : Ctrl kiri/kanan + Alt KIRI ditekan, tanpa tombol lain
//! - "talk-end"    : salah satunya dilepas → kirim ucapannya
//! - "talk-cancel" : ada tombol lain ditekan selama ditahan (mis. Ctrl+Alt+Del, Ctrl+Alt+T),
//!                   berarti itu shortcut lain, bukan bicara → rekaman dibuang
//!
//! Alt kanan sengaja tidak dihitung: di banyak layout keyboard Alt kanan = AltGr, yang oleh
//! Windows dikirim sebagai Ctrl+Alt dan dipakai untuk mengetik huruf khusus.

/// Keadaan tombol, terpisah dari Windows supaya mudah dites.
#[derive(Default)]
pub struct TalkKeys {
    ctrl: bool,
    alt: bool,
    other: bool,  // tombol lain ditekan selama Ctrl/Alt ditahan
    active: bool, // sedang bicara
}

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum Talk {
    Start,
    End,
    Cancel,
}

const VK_CONTROL: u32 = 0x11;
const VK_MENU: u32 = 0x12;
const VK_LCONTROL: u32 = 0xA2;
const VK_RCONTROL: u32 = 0xA3;
const VK_LMENU: u32 = 0xA4;
const VK_RMENU: u32 = 0xA5;

impl TalkKeys {
    /// Satu tombol ditekan (down = true) atau dilepas. Return event yang perlu dikirim.
    pub fn key(&mut self, vk: u32, down: bool) -> Option<Talk> {
        let held_before = self.ctrl || self.alt;
        match vk {
            VK_LCONTROL | VK_RCONTROL | VK_CONTROL => self.ctrl = down,
            VK_LMENU | VK_MENU => self.alt = down,
            VK_RMENU => {} // AltGr, bukan Alt
            _ => {
                if down && held_before {
                    self.other = true;
                    if self.active {
                        self.active = false;
                        return Some(Talk::Cancel);
                    }
                }
                return None;
            }
        }
        if !self.ctrl && !self.alt {
            self.other = false; // semua dilepas: siap untuk tekanan berikutnya
        }
        if down && self.ctrl && self.alt && !self.other && !self.active {
            self.active = true;
            return Some(Talk::Start);
        }
        if !down && self.active {
            self.active = false;
            return Some(Talk::End);
        }
        None
    }
}

#[cfg(windows)]
mod hook {
    use super::{Talk, TalkKeys};
    use std::ffi::c_void;
    use std::sync::mpsc::{channel, Sender};
    use std::sync::{Mutex, OnceLock};
    use tauri::{AppHandle, Emitter, Manager};

    #[repr(C)]
    struct KbdLlHookStruct {
        vk_code: u32,
        scan_code: u32,
        flags: u32,
        time: u32,
        extra_info: usize,
    }

    #[repr(C)]
    struct Msg {
        hwnd: *mut c_void,
        message: u32,
        w_param: usize,
        l_param: isize,
        time: u32,
        pt: [i32; 2],
    }

    type HookProc = unsafe extern "system" fn(i32, usize, isize) -> isize;

    #[link(name = "user32")]
    extern "system" {
        fn SetWindowsHookExW(id: i32, proc_: HookProc, hmod: *mut c_void, thread: u32) -> *mut c_void;
        fn CallNextHookEx(hook: *mut c_void, code: i32, w_param: usize, l_param: isize) -> isize;
        fn GetMessageW(msg: *mut Msg, hwnd: *mut c_void, min: u32, max: u32) -> i32;
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn GetModuleHandleW(name: *const u16) -> *mut c_void;
    }

    const WH_KEYBOARD_LL: i32 = 13;
    const WM_KEYDOWN: usize = 0x100;
    const WM_KEYUP: usize = 0x101;
    const WM_SYSKEYDOWN: usize = 0x104;
    const WM_SYSKEYUP: usize = 0x105;

    static STATE: OnceLock<Mutex<TalkKeys>> = OnceLock::new();
    static EVENTS: OnceLock<Mutex<Sender<Talk>>> = OnceLock::new();

    unsafe extern "system" fn on_key(code: i32, w_param: usize, l_param: isize) -> isize {
        if code >= 0 {
            let down = match w_param {
                WM_KEYDOWN | WM_SYSKEYDOWN => Some(true),
                WM_KEYUP | WM_SYSKEYUP => Some(false),
                _ => None,
            };
            if let (Some(down), Some(state)) = (down, STATE.get()) {
                let vk = (*(l_param as *const KbdLlHookStruct)).vk_code;
                let event = state.lock().ok().and_then(|mut s| s.key(vk, down));
                // Hook harus cepat: kirim ke thread lain, jangan emit dari sini
                if let (Some(event), Some(tx)) = (event, EVENTS.get()) {
                    if let Ok(tx) = tx.lock() {
                        let _ = tx.send(event);
                    }
                }
            }
        }
        CallNextHookEx(std::ptr::null_mut(), code, w_param, l_param) // tombol tetap diteruskan
    }

    pub fn start(app: &AppHandle) {
        let (tx, rx) = channel::<Talk>();
        if STATE.set(Mutex::new(TalkKeys::default())).is_err() || EVENTS.set(Mutex::new(tx)).is_err() {
            return; // sudah berjalan
        }

        let app = app.clone();
        std::thread::spawn(move || {
            for event in rx {
                let name = match event {
                    Talk::Start => {
                        if let Some(w) = app.get_webview_window("main") {
                            let _ = w.show(); // muncul kalau disembunyikan; fokus tetap di aplikasimu
                        }
                        "talk-start"
                    }
                    Talk::End => "talk-end",
                    Talk::Cancel => "talk-cancel",
                };
                let _ = app.emit(name, ());
            }
        });

        // Hook tingkat rendah butuh thread dengan message loop sendiri
        std::thread::spawn(|| unsafe {
            let hook = SetWindowsHookExW(WH_KEYBOARD_LL, on_key, GetModuleHandleW(std::ptr::null()), 0);
            if hook.is_null() {
                eprintln!("Tahan Ctrl+Alt untuk bicara tidak bisa dipasang");
                return;
            }
            let mut msg = std::mem::zeroed::<Msg>();
            while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {}
        });
    }
}

#[cfg(windows)]
pub use hook::start;

#[cfg(not(windows))]
pub fn start(_app: &tauri::AppHandle) {}

#[cfg(test)]
mod tests {
    use super::*;

    const CTRL: u32 = VK_LCONTROL;
    const ALT: u32 = VK_LMENU;
    const T: u32 = 0x54;
    const DEL: u32 = 0x2E;

    fn press(keys: &mut TalkKeys, steps: &[(u32, bool)]) -> Vec<Talk> {
        steps.iter().filter_map(|&(vk, down)| keys.key(vk, down)).collect()
    }

    #[test]
    fn hold_ctrl_alt_talks_until_released() {
        let mut k = TalkKeys::default();
        // Windows mengulang keydown selama ditahan: tetap satu Start
        let events = press(&mut k, &[(CTRL, true), (ALT, true), (ALT, true), (CTRL, true), (ALT, false), (CTRL, false)]);
        assert_eq!(events, vec![Talk::Start, Talk::End]);
    }

    #[test]
    fn either_order_works() {
        let mut k = TalkKeys::default();
        assert_eq!(press(&mut k, &[(ALT, true), (VK_RCONTROL, true), (VK_RCONTROL, false), (ALT, false)]), vec![Talk::Start, Talk::End]);
    }

    #[test]
    fn other_shortcut_cancels() {
        let mut k = TalkKeys::default();
        let events = press(&mut k, &[(CTRL, true), (ALT, true), (DEL, true), (DEL, false), (ALT, false), (CTRL, false)]);
        assert_eq!(events, vec![Talk::Start, Talk::Cancel]);
    }

    #[test]
    fn key_pressed_before_alt_is_not_talk() {
        let mut k = TalkKeys::default();
        // Ctrl+T lalu Alt (mis. Ctrl+T+Alt di aplikasi lain): bukan bicara
        assert!(press(&mut k, &[(CTRL, true), (T, true), (ALT, true), (ALT, false), (T, false), (CTRL, false)]).is_empty());
        // Setelah semua dilepas, Ctrl+Alt berikutnya bekerja lagi
        assert_eq!(press(&mut k, &[(CTRL, true), (ALT, true), (CTRL, false)]), vec![Talk::Start, Talk::End]);
    }

    #[test]
    fn altgr_is_ignored() {
        let mut k = TalkKeys::default();
        // AltGr = Ctrl kiri palsu + Alt kanan
        assert!(press(&mut k, &[(CTRL, true), (VK_RMENU, true), (0x45, true), (0x45, false), (VK_RMENU, false), (CTRL, false)]).is_empty());
    }

    #[test]
    fn typing_without_modifiers_does_nothing() {
        let mut k = TalkKeys::default();
        assert!(press(&mut k, &[(T, true), (T, false)]).is_empty());
    }
}
