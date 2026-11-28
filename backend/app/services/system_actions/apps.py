import platform
import subprocess

# Hanya aplikasi di whitelist ini yang boleh dibuka dari chat.
ALLOWED_APPS = {
    "notepad": "notepad",
    "vscode": "code",
    "chrome": "chrome",
    "explorer": "explorer",
    "spotify": "spotify",
    "whatsapp": "whatsapp",
    "edge": "msedge",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "cmd": "cmd",
}


def open_app(app: str) -> str:
    app = app.lower()
    if app not in ALLOWED_APPS:
        return f"Aku tidak diizinkan membuka aplikasi '{app}'."

    command = ALLOWED_APPS[app]  # konstanta, bukan input user
    try:
        if platform.system() == "Windows":
            subprocess.Popen(f'start "" "{command}"', shell=True)
        else:
            subprocess.Popen([command])
        return f"Aplikasi {app} sudah aku buka."
    except Exception as e:
        return f"Gagal membuka aplikasi {app}: {e}"
