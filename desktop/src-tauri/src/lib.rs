//! Yuna desktop: satu jendela transparan seukuran area kerja layar (di atas taskbar),
//! selalu di atas, dan tembus klik. Frontend yang memutuskan kapan klik ditangkap
//! (saat kursor ada di atas Yuna atau gelembung chat).
//!
//! Juga: backend ikut dinyalakan (lihat backend.rs), AivisSpeech Engine kalau suara Yuna
//! memakai AivisSpeech (aivis.rs), mulai bersama Windows (opsional),
//! dan shortcut global Ctrl+Shift+Space untuk memanggil Yuna dari aplikasi mana pun.
mod aivis;
mod backend;

use tauri::menu::{CheckMenuItem, Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition, PhysicalSize, RunEvent, WebviewWindow, Wry};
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

/// Tampilkan / sembunyikan Yuna dan samakan teks menu tray-nya.
fn set_visible(app: &AppHandle, visible: bool) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = if visible { w.show() } else { w.hide() };
    }
    if let Some(item) = app.try_state::<MenuItem<Wry>>() {
        let _ = item.set_text(if visible { "Sembunyikan Yuna" } else { "Tampilkan Yuna" });
    }
}

/// Shortcut global: Yuna muncul (kalau disembunyikan), datang ke kursor, dan chat langsung terbuka.
/// Kalau tombolnya ditahan, frontend mulai mendengarkan sampai dilepas ("summon-release").
fn summon(app: &AppHandle) {
    set_visible(app, true);
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.set_focus();
    }
    let _ = app.emit("summon", ());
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
                    match event.state() {
                        ShortcutState::Pressed => summon(app),
                        ShortcutState::Released => {
                            let _ = app.emit("summon-release", ());
                        }
                    }
                })
                .build(),
        )
        .manage(backend::Backend::default())
        .manage(aivis::Aivis::default())
        .invoke_handler(tauri::generate_handler![refit, set_capture_hidden, backend::backend_status])
        .setup(move |app| {
            backend::start(app.handle());
            aivis::watch(app.handle());

            let window = app.get_webview_window("main").expect("jendela main tidak ada");
            fit_to_work_area(&window)?;
            window.set_ignore_cursor_events(true)?;
            window.show()?;

            // Shortcut bisa saja sudah dipakai aplikasi lain; Yuna tetap jalan tanpa shortcut
            if let Err(err) = app.global_shortcut().register(summon_key) {
                eprintln!("Shortcut Ctrl+Shift+Space tidak bisa dipasang: {err}");
            }

            let autostart_on = app.autolaunch().is_enabled().unwrap_or(false);
            let toggle = MenuItem::with_id(app, "toggle", "Sembunyikan Yuna", true, None::<&str>)?;
            let summon_item = MenuItem::with_id(app, "summon", "Panggil Yuna", true, Some("Ctrl+Shift+Space"))?;
            let web = MenuItem::with_id(app, "web", "Buka Yuna di browser", true, None::<&str>)?;
            let autostart =
                CheckMenuItem::with_id(app, "autostart", "Mulai bersama Windows", true, autostart_on, None::<&str>)?;
            let restart = MenuItem::with_id(app, "restart", "Mulai ulang backend", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Keluar", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&summon_item, &toggle, &web, &autostart, &restart, &quit])?;
            app.manage(toggle.clone());

            TrayIconBuilder::with_id("yuna")
                .icon(app.default_window_icon().expect("ikon app").clone())
                .tooltip("Yuna (Ctrl+Shift+Space)")
                .menu(&menu)
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "summon" => summon(app),
                    "toggle" => {
                        let visible = app.get_webview_window("main").and_then(|w| w.is_visible().ok());
                        set_visible(app, !visible.unwrap_or(true));
                    }
                    "web" => {
                        let _ = app.opener().open_url(WEB_APP_URL, None::<&str>);
                    }
                    "autostart" => {
                        let manager = app.autolaunch();
                        let want = !manager.is_enabled().unwrap_or(false);
                        let _ = if want { manager.enable() } else { manager.disable() };
                        let _ = autostart.set_checked(manager.is_enabled().unwrap_or(false));
                    }
                    "restart" => backend::restart(app),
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
