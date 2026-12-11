//! Apa yang terjadi di sekitar Yuna, untuk kegiatannya saat idle:
//! - `ledge`: tepi atas jendela yang sedang aktif (tempat Yuna bisa duduk)
//! - `idle_secs`: sudah berapa lama keyboard & mouse tidak disentuh (Yuna tertidur)
//! - `music`: Spotify / Apple Music sedang memutar lagu (Yuna bergoyang)
//!
//! Semua koordinat dalam piksel fisik layar; sisi JS yang mengubahnya ke koordinat jendela Yuna.
use serde::Serialize;

#[derive(Serialize, Default)]
pub struct Ledge {
    /// Pengenal jendela, supaya Yuna bisa ikut bergeser saat jendelanya dipindah
    id: u64,
    left: i32,
    right: i32,
    top: i32,
}

#[derive(Serialize, Default)]
pub struct Surroundings {
    ledge: Option<Ledge>,
    /// Jendela yang sedang diduduki Yuna (`perch`): posisinya sekarang, None = sudah ditutup,
    /// diminimalkan, atau dimaksimalkan
    perch: Option<Ledge>,
    idle_secs: u32,
    music: bool,
}

#[tauri::command]
pub async fn surroundings(perch: Option<u64>) -> Surroundings {
    // Media session WinRT bisa makan beberapa milidetik: jangan di thread utama
    tauri::async_runtime::spawn_blocking(move || imp::read(perch)).await.unwrap_or_default()
}

#[cfg(windows)]
mod imp {
    use super::{Ledge, Surroundings};
    use windows::Media::Control::{
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    };
    use windows::Win32::Foundation::{HWND, RECT};
    use windows::Win32::Graphics::Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED, DWMWA_EXTENDED_FRAME_BOUNDS};
    use windows::Win32::System::SystemInformation::GetTickCount;
    use windows::Win32::UI::Input::KeyboardAndMouse::{GetLastInputInfo, LASTINPUTINFO};
    use windows::Win32::UI::WindowsAndMessaging::{
        GetClassNameW, GetForegroundWindow, GetWindowThreadProcessId, IsIconic, IsWindow, IsWindowVisible, IsZoomed,
    };

    /// Kelas jendela milik shell (desktop, taskbar) yang bukan tempat duduk
    const SHELL_CLASSES: [&str; 5] = ["Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"];
    /// Aplikasi musik yang membuat Yuna bergoyang (AppUserModelID sesi medianya)
    const MUSIC_APPS: [&str; 2] = ["spotify", "applemusic"];

    pub fn read(perch: Option<u64>) -> Surroundings {
        Surroundings {
            ledge: unsafe { seat(GetForegroundWindow()) },
            perch: perch.and_then(|id| unsafe { seat(HWND(id as *mut _)) }),
            idle_secs: idle_secs(),
            music: music_playing(),
        }
    }

    fn idle_secs() -> u32 {
        let mut info = LASTINPUTINFO { cbSize: std::mem::size_of::<LASTINPUTINFO>() as u32, dwTime: 0 };
        unsafe {
            if !GetLastInputInfo(&mut info).as_bool() {
                return 0;
            }
            GetTickCount().wrapping_sub(info.dwTime) / 1000
        }
    }

    /// Tepi atas jendela ini, kalau bisa diduduki (terlihat, tidak diminimalkan/dimaksimalkan).
    unsafe fn seat(hwnd: HWND) -> Option<Ledge> {
        unsafe {
            if hwnd.is_invalid()
                || !IsWindow(Some(hwnd)).as_bool()
                || !IsWindowVisible(hwnd).as_bool()
                || IsIconic(hwnd).as_bool()
                || IsZoomed(hwnd).as_bool()
            {
                return None;
            }
            let mut pid = 0u32;
            GetWindowThreadProcessId(hwnd, Some(&mut pid));
            if pid == std::process::id() {
                return None; // jendela Yuna sendiri (atau Pengaturan)
            }
            let mut class = [0u16; 64];
            let len = GetClassNameW(hwnd, &mut class) as usize;
            let class = String::from_utf16_lossy(&class[..len]);
            if SHELL_CLASSES.contains(&class.as_str()) {
                return None;
            }
            let mut cloaked = 0u32;
            let _ = DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, &mut cloaked as *mut _ as *mut _, 4);
            if cloaked != 0 {
                return None; // jendela tersembunyi (mis. di virtual desktop lain)
            }
            let mut r = RECT::default();
            DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, &mut r as *mut _ as *mut _, std::mem::size_of::<RECT>() as u32).ok()?;
            Some(Ledge { id: hwnd.0 as u64, left: r.left, right: r.right, top: r.top })
        }
    }

    fn music_playing() -> bool {
        let Ok(manager) = Manager::RequestAsync().and_then(|op| op.join()) else { return false };
        let Ok(sessions) = manager.GetSessions() else { return false };
        sessions.into_iter().any(|session| {
            let app = session.SourceAppUserModelId().map(|id| id.to_string().to_lowercase()).unwrap_or_default();
            MUSIC_APPS.iter().any(|m| app.contains(m))
                && session
                    .GetPlaybackInfo()
                    .and_then(|info| info.PlaybackStatus())
                    .is_ok_and(|status| status == Status::Playing)
        })
    }
}

#[cfg(not(windows))]
mod imp {
    pub fn read(_perch: Option<u64>) -> super::Surroundings {
        super::Surroundings::default()
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn reads_without_panicking() {
        let s = super::imp::read(None);
        println!("{}", serde_json::to_string(&s).unwrap());
    }
}
