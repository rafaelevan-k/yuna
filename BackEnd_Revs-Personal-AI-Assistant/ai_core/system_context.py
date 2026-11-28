import datetime
import psutil
import platform
import os

def get_system_time_context() -> str:
    now = datetime.datetime.now()

    return (
        f"Current date: {now.strftime('%A, %d %B %Y')}\n"
        f"Current time: {now.strftime('%H:%M:%S')}"
    )


def get_running_apps(limit: int = 8) -> str:
    apps = set()

    for proc in psutil.process_iter(attrs=["name"]):
        name = proc.info.get("name")
        if name:
            apps.add(name)

    app_list = sorted(apps)[:limit]

    return "Running applications:\n" + "\n".join(f"- {app}" for app in app_list)

def get_uploaded_files_context() -> str:
    folder = "api/uploads"
    if not os.path.exists(folder):
        return "No uploaded files."
    
    files = os.listdir(folder)
    if not files:
        return "No upload files."
    return "Uploaded files:\n" + "\n".join(f"- {f}" for f in files)

def build_system_context() -> str:
    return f"""
=== SYSTEM CONTEXT ===
OS: {platform.system()} {platform.release()}

{get_system_time_context()}

{get_running_apps()}

{get_uploaded_files_context()}
=== END SYSTEM CONTEXT ===
"""
    