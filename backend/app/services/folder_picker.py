"""
Dialog "pilih folder" bawaan Windows, dibuka oleh backend (yang berjalan di PC
Revs), karena browser tidak boleh memberi tahu path lengkap sebuah folder.

Dialog dijalankan di proses Python terpisah supaya Tk tidak bentrok dengan
thread server. Hanya satu dialog yang boleh terbuka pada satu waktu.
"""
import json
import subprocess
import sys
import threading

_SCRIPT = r"""
import json, sys, tkinter
from tkinter import filedialog
root = tkinter.Tk()
root.withdraw()
root.attributes("-topmost", True)   # muncul di depan browser
root.update()
path = filedialog.askdirectory(parent=root, title="Pilih folder project untuk Yuna", initialdir=sys.argv[1] or None, mustexist=True)
root.destroy()
print(json.dumps(path or None))
"""

_lock = threading.Lock()


class PickerBusy(RuntimeError):
    pass


def pick_folder(initial: str = "", timeout: float = 600) -> str | None:
    """Path folder yang dipilih, atau None kalau dibatalkan."""
    if not _lock.acquire(blocking=False):
        raise PickerBusy("Dialog pilih folder sudah terbuka di layar.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", _SCRIPT, initial or ""],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "Dialog gagal dibuka.")
        lines = result.stdout.strip().splitlines()
        return json.loads(lines[-1]) if lines else None
    except subprocess.TimeoutExpired:
        return None
    finally:
        _lock.release()
