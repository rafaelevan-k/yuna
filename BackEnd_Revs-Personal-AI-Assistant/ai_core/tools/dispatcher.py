from ai_core.tools.open_app import open_app
from ai_core.tools.open_file import open_file
from ai_core.tools.open_folder import open_folder
from ai_core.tools.file_reader import list_uploaded_files, read_file

def dispatch_tool(tool_call: dict) -> str:
    name = tool_call.get("name")
    args = tool_call.get("args", {})

    # 🔥 NORMALISASI ARGUMENT
    if name == "open_app":
        return open_app(args.get("app") or args.get("name"))

    if name == "open_file":
        return open_file(args.get("path"))

    if name == "open_folder":
        return open_folder(args.get("path"))

    if name == "read_file":
        return read_file(args.get("filename"))

    if name == "list_files":
        return list_uploaded_files()

    return "Tool tidak dikenali."
