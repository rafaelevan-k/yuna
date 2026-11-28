from ai_core.tools.executor import open_path
from ai_core.tools.file_reader import list_uploaded_files, read_file

TOOLS = {
    "open_path": {
        "description": "Membuka file, folder, atau aplikasi di disk D/E",
        "handler": open_path,
    },
    "read_files": {
        "description": "Membaca isi file yang diupload (txt, csv, pdf, dll)",
        "handler": read_file,
    },
    "list_uploaded_files": {
        "description": "Melihat daftar file yang sudah diupload",
        "handler": list_uploaded_files,
    }
}
