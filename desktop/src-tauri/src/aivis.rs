//! AivisSpeech Engine (suara Jepang) ikut menyala bersama Yuna, tapi hanya saat suara
//! Yuna memang diatur ke AivisSpeech (Pengaturan → Suara).
//!
//! - Setiap beberapa detik `settings.json` backend dicek: dipilih AivisSpeech → engine
//!   dinyalakan tanpa jendela; diganti ke suara lain → engine milik Yuna dimatikan (VRAM lega).
//! - Engine yang sudah jalan sendiri (aplikasi AivisSpeech dibuka) dipakai apa adanya.
//! - GPU dipakai kalau di aplikasi AivisSpeech mode GPU-nya aktif.
use std::fs::{self, File};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;

use serde_json::Value;
use tauri::{AppHandle, Manager};

use crate::backend;

const ADDR: &str = "127.0.0.1:10101";
const CHECK_EVERY: Duration = Duration::from_secs(5);

/// Engine yang dinyalakan Yuna (None = tidak ada / dijalankan aplikasi AivisSpeech sendiri).
#[derive(Default)]
pub struct Aivis(Mutex<Option<Child>>);

fn is_running() -> bool {
    let addr: SocketAddr = ADDR.parse().expect("alamat AivisSpeech");
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

fn read_json(path: PathBuf) -> Option<Value> {
    serde_json::from_str(&fs::read_to_string(path).ok()?).ok()
}

/// Suara Yuna diatur ke AivisSpeech?
fn wanted(app: &AppHandle) -> bool {
    read_json(backend::data_dir(app).join("settings.json"))
        .and_then(|s| s.pointer("/tts/engine").and_then(Value::as_str).map(|e| e == "aivis"))
        .unwrap_or(false)
}

fn engine_exe() -> Option<PathBuf> {
    let local = std::env::var_os("LOCALAPPDATA")?;
    let exe = PathBuf::from(local).join(r"Programs\AivisSpeech\AivisSpeech-Engine\run.exe");
    exe.is_file().then_some(exe)
}

/// Mode GPU sesuai pengaturan aplikasi AivisSpeech (engineSettings.*.useGpu).
fn use_gpu() -> bool {
    std::env::var_os("APPDATA")
        .and_then(|d| read_json(PathBuf::from(d).join(r"AivisSpeech\config.json")))
        .and_then(|c| c.get("engineSettings").cloned())
        .and_then(|e| e.as_object().map(|m| m.values().any(|v| v["useGpu"].as_bool() == Some(true))))
        .unwrap_or(false)
}

fn spawn(app: &AppHandle) -> Result<Child, String> {
    let exe = engine_exe().ok_or("AivisSpeech belum terpasang")?;
    let log_dir = app.path().app_log_dir().map_err(|e| e.to_string())?;
    fs::create_dir_all(&log_dir).map_err(|e| e.to_string())?;
    let log = File::create(log_dir.join("aivis.log")).map_err(|e| e.to_string())?;
    let log_err = log.try_clone().map_err(|e| e.to_string())?;

    let mut cmd = Command::new(&exe);
    cmd.args(["--host", "127.0.0.1", "--port", "10101"]);
    if use_gpu() {
        cmd.arg("--use_gpu");
    }
    cmd.current_dir(exe.parent().unwrap_or(&exe))
        .stdin(Stdio::null())
        .stdout(log)
        .stderr(log_err);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd.spawn().map_err(|e| format!("Gagal menjalankan AivisSpeech: {e}"))
}

/// Pantau pengaturan suara dan nyalakan/matikan engine sesuai pilihan.
pub fn watch(app: &AppHandle) {
    let app = app.clone();
    std::thread::spawn(move || loop {
        let state = app.state::<Aivis>();
        let mut child = state.0.lock().unwrap();
        // Engine milik Yuna berhenti sendiri (crash) → lupakan supaya bisa dinyalakan lagi
        if let Some(c) = child.as_mut() {
            if let Ok(Some(_)) = c.try_wait() {
                *child = None;
            }
        }
        let want = wanted(&app);
        if want && child.is_none() && !is_running() {
            match spawn(&app) {
                Ok(c) => *child = Some(c),
                Err(e) => eprintln!("{e}"),
            }
        } else if !want {
            if let Some(mut c) = child.take() {
                let _ = c.kill();
                let _ = c.wait();
            }
        }
        drop(child);
        std::thread::sleep(CHECK_EVERY);
    });
}

/// Matikan engine kalau Yuna yang menyalakannya.
pub fn stop(app: &AppHandle) {
    if let Some(mut c) = app.state::<Aivis>().0.lock().unwrap().take() {
        let _ = c.kill();
        let _ = c.wait();
    }
}
