//! Yuna desktop: satu jendela transparan seukuran area kerja layar (di atas taskbar),
//! selalu di atas, dan tembus klik. Frontend yang memutuskan kapan klik ditangkap
//! (saat kursor ada di atas Yuna atau gelembung chat).
use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{Manager, PhysicalPosition, PhysicalSize, WebviewWindow};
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![refit])
        .setup(|app| {
            let window = app.get_webview_window("main").expect("jendela main tidak ada");
            fit_to_work_area(&window)?;
            window.set_ignore_cursor_events(true)?;
            window.show()?;

            let toggle = MenuItem::with_id(app, "toggle", "Sembunyikan Yuna", true, None::<&str>)?;
            let web = MenuItem::with_id(app, "web", "Buka Yuna di browser", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Keluar", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&toggle, &web, &quit])?;

            let toggle_item = toggle.clone();
            TrayIconBuilder::with_id("yuna")
                .icon(app.default_window_icon().expect("ikon app").clone())
                .tooltip("Yuna")
                .menu(&menu)
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "toggle" => {
                        if let Some(w) = app.get_webview_window("main") {
                            let visible = w.is_visible().unwrap_or(true);
                            let _ = if visible { w.hide() } else { w.show() };
                            let label = if visible { "Tampilkan Yuna" } else { "Sembunyikan Yuna" };
                            let _ = toggle_item.set_text(label);
                        }
                    }
                    "web" => {
                        let _ = app.opener().open_url(WEB_APP_URL, None::<&str>);
                    }
                    "quit" => app.exit(0),
                    _ => {}
                })
                .build(app)?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("Yuna desktop gagal berjalan");
}
