//! Backend Yuna (FastAPI) ikut dinyalakan bersama aplikasi desktop.
//!
//! - Kalau port 8000 sudah dipakai (backend dijalankan sendiri lewat start_yuna.bat),
//!   aplikasi tidak menyalakan backend kedua dan tidak mematikannya saat keluar.
//! - Kalau belum, backend dijalankan tanpa jendela console dan dimatikan lagi saat Yuna keluar.
//! - Lokasi bisa diatur di `backend.json` (folder data aplikasi):
//!   `{ "backend_dir": "E:\\...\\backend", "python": "F:\\yuna_venv\\Scripts\\python.exe" }`
use std::fs::{self, File};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::Deserialize;
use tauri::{AppHandle, Emitter, Manager};

const ADDR: &str = "127.0.0.1:8000";

/// Proses backend yang dinyalakan oleh aplikasi ini (None = tidak ada / dijalankan orang lain)
/// dan statusnya untuk frontend: "starting", "ready", atau pesan error.
pub struct Backend {
    child: Mutex<Option<Child>>,
    status: Mutex<String>,
}

impl Default for Backend {
    fn default() -> Self {
        Self { child: Mutex::new(None), status: Mutex::new("starting".into()) }
    }
}

fn set_status(app: &AppHandle, status: &str) {
    *app.state::<Backend>().status.lock().unwrap() = status.to_string();
    let _ = app.emit("backend", status);
}

/// Status terakhir, untuk frontend yang baru siap setelah event "backend" dikirim.
#[tauri::command]
pub fn backend_status(state: tauri::State<'_, Backend>) -> String {
    state.status.lock().unwrap().clone()
}

#[derive(Deserialize, Default)]
struct Config {
    backend_dir: Option<PathBuf>,
    python: Option<PathBuf>,
}

pub fn is_running() -> bool {
    let addr: SocketAddr = ADDR.parse().expect("alamat backend");
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

fn load_config(app: &AppHandle) -> Config {
    app.path()
        .app_config_dir()
        .ok()
        .and_then(|dir| fs::read_to_string(dir.join("backend.json")).ok())
        .and_then(|text| serde_json::from_str(&text).ok())
        .unwrap_or_default()
}

/// Folder backend: dari backend.json, atau folder repo tempat aplikasi ini di-build.
fn backend_dir(config: &Config) -> PathBuf {
    config
        .backend_dir
        .clone()
        .unwrap_or_else(|| Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join("..").join("backend"))
}

/// Folder data backend (riwayat, settings.json, dll.).
pub fn data_dir(app: &AppHandle) -> PathBuf {
    backend_dir(&load_config(app)).join("data")
}

/// Python yang dipakai, urutannya sama dengan start_yuna.bat: YUNA_VENV → F:\yuna_venv → backend\venv.
fn python(config: &Config, dir: &Path) -> Option<PathBuf> {
    let mut candidates = Vec::new();
    candidates.extend(config.python.clone());
    if let Some(venv) = std::env::var_os("YUNA_VENV") {
        candidates.push(PathBuf::from(venv).join("Scripts").join("python.exe"));
    }
    candidates.push(PathBuf::from(r"F:\yuna_venv\Scripts\python.exe"));
    candidates.push(dir.join("venv").join("Scripts").join("python.exe"));
    candidates.into_iter().find(|p| p.is_file())
}

fn spawn(app: &AppHandle) -> Result<Child, String> {
    let config = load_config(app);
    let dir = backend_dir(&config);
    if !dir.join("app").join("main.py").is_file() {
        return Err(format!("Folder backend tidak ditemukan: {}", dir.display()));
    }
    let py = python(&config, &dir).ok_or("Python untuk backend tidak ditemukan (venv belum dibuat?)")?;

    // Output backend disimpan ke backend.log untuk dicek kalau ada masalah
    let log_dir = app.path().app_log_dir().map_err(|e| e.to_string())?;
    fs::create_dir_all(&log_dir).map_err(|e| e.to_string())?;
    let log = File::create(log_dir.join("backend.log")).map_err(|e| e.to_string())?;
    let log_err = log.try_clone().map_err(|e| e.to_string())?;

    let mut cmd = Command::new(&py);
    cmd.args(["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"])
        .current_dir(&dir)
        .stdin(Stdio::null())
        .stdout(log)
        .stderr(log_err);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd.spawn().map_err(|e| format!("Gagal menjalankan backend: {e}"))
}

/// Nyalakan backend kalau belum jalan, lalu kabari frontend ("backend" event):
/// "ready" saat siap dipakai, atau pesan error kalau gagal.
pub fn start(app: &AppHandle) {
    let app = app.clone();
    std::thread::spawn(move || {
        set_status(&app, "starting");
        if is_running() {
            set_status(&app, "ready");
            return;
        }
        let child = match spawn(&app) {
            Ok(child) => child,
            Err(err) => {
                set_status(&app, &err);
                return;
            }
        };
        *app.state::<Backend>().child.lock().unwrap() = Some(child);

        let started = Instant::now();
        while started.elapsed() < Duration::from_secs(60) {
            if is_running() {
                set_status(&app, "ready");
                return;
            }
            // Proses sudah berhenti sebelum siap → ada error (lihat backend.log)
            if let Some(child) = app.state::<Backend>().child.lock().unwrap().as_mut() {
                if let Ok(Some(_)) = child.try_wait() {
                    set_status(&app, "Backend berhenti saat dinyalakan. Cek backend.log.");
                    return;
                }
            }
            std::thread::sleep(Duration::from_millis(400));
        }
        set_status(&app, "Backend belum juga siap setelah 60 detik. Cek backend.log.");
    });
}

/// Matikan backend kalau aplikasi ini yang menyalakannya.
pub fn stop(app: &AppHandle) {
    if let Some(mut child) = app.state::<Backend>().child.lock().unwrap().take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

/// Untuk menu tray: matikan backend milik aplikasi ini lalu nyalakan lagi.
pub fn restart(app: &AppHandle) {
    // Langsung "starting", supaya backend_status tidak lagi menjawab "ready" lama selama dimatikan
    set_status(app, "starting");
    let owned = app.state::<Backend>().child.lock().unwrap().is_some();
    stop(app);
    let app2 = app.clone();
    std::thread::spawn(move || {
        // tunggu port 8000 dilepas dulu
        let started = Instant::now();
        while owned && is_running() && started.elapsed() < Duration::from_secs(5) {
            std::thread::sleep(Duration::from_millis(200));
        }
        start(&app2);
    });
}
