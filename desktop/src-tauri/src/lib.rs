//! Yuna desktop: satu jendela transparan seukuran area kerja layar (di atas taskbar),
//! selalu di atas, dan tembus klik. Frontend yang memutuskan kapan klik ditangkap
//! (saat kursor ada di atas Yuna atau gelembung chat).
//!
//! Juga: backend ikut dinyalakan (lihat backend.rs), AivisSpeech Engine kalau suara Yuna
//! memakai AivisSpeech (aivis.rs), mulai bersama Windows (opsional),
//! shortcut global Ctrl+Shift+Space untuk memanggil Yuna dari aplikasi mana pun,
//! dan tahan Ctrl+Alt untuk bicara (talk_key.rs).
mod aivis;
mod backend;
mod surroundings;
mod talk_key;

use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition, PhysicalSize, RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tauri_plugin_opener::OpenerExt;

const WEB_APP_URL: &str = "http://localhost:5173";

/// Tutupi area kerja monitor utama (layar tanpa taskbar), jadi "lantai" Yuna = atas taskbar.
fn fit_to_work_area(window: &WebviewWindow) -> tauri::Result<()> {
    if let Some(monitor) = window.primary_monitor()? {
        let area = monitor.work_area();
        window.set_position(PhysicalPosition::new(area.position.x, area.position.y))?;
        window.set_size(PhysicalSize::new(area.size.width, area.size.height))?;
    }
    Ok(())
}

#[tauri::command]
fn refit(window: WebviewWindow) -> Result<(), String> {
    fit_to_work_area(&window).map_err(|e| e.to_string())
}

/// Sembunyikan jendela Yuna dari screenshot (selama menunggu jawaban), supaya
/// "lihat layarku" melihat layarmu, bukan Yuna dan gelembung chatnya.
#[tauri::command]
fn set_capture_hidden(window: WebviewWindow, hidden: bool) -> Result<(), String> {
    #[cfg(windows)]
    {
        #[link(name = "user32")]
        extern "system" {
            fn SetWindowDisplayAffinity(hwnd: *mut std::ffi::c_void, affinity: u32) -> i32;
        }
        const WDA_NONE: u32 = 0;
        const WDA_EXCLUDEFROMCAPTURE: u32 = 0x11;
        let hwnd = window.hwnd().map_err(|e| e.to_string())?;
        let affinity = if hidden { WDA_EXCLUDEFROMCAPTURE } else { WDA_NONE };
        if unsafe { SetWindowDisplayAffinity(hwnd.0 as _, affinity) } == 0 {
            return Err("SetWindowDisplayAffinity gagal".into());
        }
    }
    #[cfg(not(windows))]
    let _ = (window, hidden);
    Ok(())
}

/// Tampilkan / sembunyikan Yuna di desktop.
fn set_visible(app: &AppHandle, visible: bool) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = if visible { w.show() } else { w.hide() };
    }
}

/// Shortcut global: Yuna muncul (kalau disembunyikan), datang ke kursor, dan chat langsung terbuka.
/// Untuk bicara dipakai shortcut terpisah: tahan Ctrl+Alt (talk_key.rs).
fn summon(app: &AppHandle) {
    set_visible(app, true);
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.set_focus();
    }
    let _ = app.emit("summon", ());
}

/// Jendela Pengaturan (satu saja; kalau sudah terbuka, dibawa ke depan).
fn open_settings(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("settings") {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
        return;
    }
    // WebView2 menolak jendela kedua yang opsi browser-nya berbeda dari jendela pertama
    // (HRESULT 0x8007139F), jadi opsi jendela Yuna (autoplay, izin mikrofon) dipakai juga di sini.
    let browser_args = app
        .config()
        .app
        .windows
        .iter()
        .find(|w| w.label == "main")
        .and_then(|w| w.additional_browser_args.clone());
    let mut builder = WebviewWindowBuilder::new(app, "settings", WebviewUrl::App("settings.html".into()));
    if let Some(args) = browser_args {
        builder = builder.additional_browser_args(&args);
    }
    let built = builder
        .title("Pengaturan Yuna")
        .inner_size(560.0, 720.0)
        .min_inner_size(460.0, 520.0)
        .center()
        .focused(true)
        .build();
    if let Err(err) = built {
        eprintln!("Jendela Pengaturan gagal dibuka: {err}");
    }
}

// ------------------------------------------------------------------ perintah untuk Pengaturan
#[derive(serde::Serialize)]
struct DesktopState {
    autostart: bool,
    visible: bool,
}

#[tauri::command]
fn desktop_state(app: AppHandle) -> DesktopState {
    DesktopState {
        autostart: app.autolaunch().is_enabled().unwrap_or(false),
        visible: app.get_webview_window("main").and_then(|w| w.is_visible().ok()).unwrap_or(true),
    }
}

#[tauri::command]
fn set_autostart(app: AppHandle, enabled: bool) -> Result<bool, String> {
    let manager = app.autolaunch();
    if enabled { manager.enable() } else { manager.disable() }.map_err(|e| e.to_string())?;
    manager.is_enabled().map_err(|e| e.to_string())
}

#[tauri::command]
fn set_yuna_visible(app: AppHandle, visible: bool) {
    set_visible(&app, visible);
}

#[tauri::command]
fn restart_backend(app: AppHandle) {
    backend::restart(&app);
}

#[tauri::command]
fn open_web_app(app: AppHandle) -> Result<(), String> {
    app.opener().open_url(WEB_APP_URL, None::<&str>).map_err(|e| e.to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let summon_key = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::SHIFT), Code::Space);

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, None))
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(move |app, shortcut, event| {
                    if shortcut != &summon_key {
                        return;
                    }
                    if event.state() == ShortcutState::Pressed {
                        summon(app);
                    }
                })
                .build(),
        )
        .manage(backend::Backend::default())
        .manage(aivis::Aivis::default())
        .invoke_handler(tauri::generate_handler![
            refit,
            set_capture_hidden,
            backend::backend_status,
            desktop_state,
            set_autostart,
            set_yuna_visible,
            restart_backend,
            open_web_app,
            surroundings::surroundings
        ])
        .setup(move |app| {
            backend::start(app.handle());
            aivis::watch(app.handle());
            talk_key::start(app.handle());

            let window = app.get_webview_window("main").expect("jendela main tidak ada");
            fit_to_work_area(&window)?;
            window.set_ignore_cursor_events(true)?;
            window.show()?;

            // Shortcut bisa saja sudah dipakai aplikasi lain; Yuna tetap jalan tanpa shortcut
            if let Err(err) = app.global_shortcut().register(summon_key) {
                eprintln!("Shortcut Ctrl+Shift+Space tidak bisa dipasang: {err}");
            }

            // Tray: semua pengaturan ada di jendela Pengaturan (klik kiri ikon juga membukanya)
            let settings = MenuItem::with_id(app, "settings", "Pengaturan", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Keluar", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&settings, &quit])?;
            TrayIconBuilder::with_id("yuna")
                .icon(app.default_window_icon().expect("ikon app").clone())
                .tooltip("Yuna (Ctrl+Shift+Space, tahan Ctrl+Alt untuk bicara)")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                        open_settings(tray.app_handle());
                    }
                })
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "settings" => open_settings(app),
                    "quit" => app.exit(0),
                    _ => {}
                })
                .build(app)?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Yuna desktop gagal dibuat");

    app.run(|app, event| {
        if let RunEvent::Exit = event {
            backend::stop(app);
            aivis::stop(app);
        }
    });
}
