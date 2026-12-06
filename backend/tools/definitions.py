import ctypes
import os
import re
import subprocess
import time
import webbrowser
from ctypes import wintypes
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import BaseModel, ConfigDict, Field, field_validator

from tools.registry import Risk, Tool, ToolRegistry
from tools.results import ToolResult


def strict_model(cls: type[BaseModel]) -> type[BaseModel]:
    cls.model_config = ConfigDict(extra="forbid")
    return cls


def no_controls(value: str) -> str:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("control characters are not allowed")
    return value


def is_reparse_point(stat_result) -> bool:
    return bool(getattr(stat_result, "st_file_attributes", 0) & 0x400)


@strict_model
class GetActiveWindowArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pass


@strict_model
class SearchFilesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=200)
    folder: str

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        value = no_controls(value)
        if ".." in value or any(ch in value for ch in "/\\:*?\"<>|"):
            raise ValueError("invalid search query")
        return value

    @field_validator("folder")
    @classmethod
    def validate_folder(cls, value: str) -> str:
        if value not in {"downloads", "documents", "desktop", "anywhere"}:
            raise ValueError("folder must be downloads, documents, desktop, or anywhere")
        return value


@strict_model
class OpenApplicationArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=64)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = no_controls(value)
        if not re.fullmatch(r"[A-Za-z0-9 ._-]+", value):
            raise ValueError("invalid application name")
        return value


@strict_model
class BrowserSearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=200)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        return no_controls(value)


def get_active_window_handler(args: BaseModel) -> ToolResult:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ToolResult(status="FAILED", message="No foreground window exists.")

    title = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, title, 512)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

    process = kernel32.OpenProcess(0x1000, False, pid.value)
    image_name = ctypes.create_unicode_buffer(1024)
    image_size = wintypes.DWORD(1024)
    if process:
        kernel32.QueryFullProcessImageNameW(process, 0, image_name, ctypes.byref(image_size))
        kernel32.CloseHandle(process)
    name = os.path.basename(image_name.value) if image_name.value else "unknown"
    return ToolResult(
        status="SUCCEEDED",
        message="Foreground window found.",
        data={"process": name, "pid": pid.value, "title": title.value[:120]},
    )


def resolve_known_folder(folder: str) -> Path:
    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", wintypes.BYTE * 8),
        ]

    def guid(text: str) -> GUID:
        parts = text.replace("-", "").lower()
        value = GUID()
        value.Data1 = int(parts[0:8], 16)
        value.Data2 = int(parts[8:12], 16)
        value.Data3 = int(parts[12:16], 16)
        for i in range(8):
            value.Data4[i] = int(parts[16 + i * 2:18 + i * 2], 16)
        return value

    folder_ids = {
        "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
        "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
        "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    }
    if folder not in folder_ids:
        raise ValueError("invalid folder")
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.SHGetKnownFolderPath.argtypes = [
        ctypes.POINTER(GUID),
        wintypes.DWORD,
        wintypes.HANDLE,
        ctypes.POINTER(ctypes.c_wchar_p),
    ]
    shell32.SHGetKnownFolderPath.restype = wintypes.LONG
    folder_guid = guid(folder_ids[folder])
    path_ptr = ctypes.c_wchar_p()
    result = shell32.SHGetKnownFolderPath(
        ctypes.byref(folder_guid), 0, None, ctypes.byref(path_ptr)
    )
    if result != 0:
        raise OSError("Known Folder lookup failed")
    path = path_ptr.value
    ctypes.windll.ole32.CoTaskMemFree(path_ptr)
    return Path(path)


def search_files_handler(
    args: SearchFilesArgs,
    folder_resolver=resolve_known_folder,
) -> ToolResult:
    if args.folder == "anywhere":
        roots = [folder_resolver("downloads"), folder_resolver("documents"), folder_resolver("desktop")]
    else:
        roots = [folder_resolver(args.folder)]
    roots = list(dict.fromkeys(r for r in roots if r.exists()))
    needle = args.query.casefold()
    started = time.monotonic()
    results: list[dict] = []

    for root in roots:
        for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
            if time.monotonic() - started >= 5:
                break
            current_path = Path(current)
            if len(current_path.relative_to(root).parts) >= 6:
                dirs[:] = []
            dirs[:] = [
                d for d in dirs
                if not d.startswith(".")
                and not (current_path / d).is_symlink()
                and not (
                    (current_path / d).exists()
                    and is_reparse_point((current_path / d).stat())
                )
            ]
            for name in files:
                if len(results) >= 20 or time.monotonic() - started >= 5:
                    break
                if name.startswith(".") or needle not in name.casefold():
                    continue
                path = current_path / name
                try:
                    if path.is_symlink():
                        continue
                    stat = path.stat()
                    if is_reparse_point(stat):
                        continue
                    if path.exists():
                        results.append({
                            "name": name,
                            "folder": str(current_path),
                            "size": stat.st_size,
                            "modified": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stat.st_mtime)),
                        })
                except (OSError, ValueError):
                    continue
        if len(results) >= 20:
            break
    message = f"{len(results)} matches found." if results else "No matches found."
    return ToolResult(status="SUCCEEDED", message=message, data={"results": results[:20]})


DENIED_APPLICATIONS = {
    "cmd", "powershell", "pwsh", "windows terminal", "wt", "wscript",
    "cscript", "mshta", "regedit", "mmc", "taskmgr",
}


def normalized_app_name(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def get_visible_windows() -> set[str]:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found: set[str] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_window(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            if title.value:
                found.add(title.value[:120])
        return True

    user32.EnumWindows(enum_window, 0)
    return found


def resolve_lnk_target(path: str) -> str | None:
    if not path.lower().endswith(".lnk"):
        return path
    script = (
        "$ErrorActionPreference='Stop';"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($args[0]);"
        "Write-Output $s.TargetPath"
    )
    try:
        result = subprocess.run(
            [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
             "-NoProfile", "-NonInteractive", "-Command", script, path],
            capture_output=True,
            text=True,
            timeout=3,
            shell=False,
        )
        target = result.stdout.strip()
        return target if result.returncode == 0 and target else None
    except (OSError, subprocess.SubprocessError):
        return None


def open_application_handler(
    args: OpenApplicationArgs,
    popen=subprocess.Popen,
    start_menu_lookup: bool | None = None,
    snapshot_windows=get_visible_windows,
    lnk_resolver=None,
) -> ToolResult:
    requested = normalized_app_name(args.name)
    if requested in DENIED_APPLICATIONS:
        return ToolResult(status="DENIED", message="That application is not allowed.")

    aliases = {
        "notepad": r"C:\Windows\System32\notepad.exe",
        "calculator": r"C:\Windows\System32\calc.exe",
        "paint": r"C:\Windows\System32\mspaint.exe",
        "file explorer": r"C:\Windows\explorer.exe",
    }
    target: str | None = aliases.get(requested)

    config_path = Path(__file__).resolve().parents[1] / "data" / "applications.json"
    if target is None and config_path.exists():
        import json
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            target = config.get(args.name.casefold())
        except (OSError, json.JSONDecodeError):
            pass

    lookup_enabled = (
        os.environ.get("BUDDY_START_MENU_LOOKUP", "1") != "0"
        if start_menu_lookup is None
        else start_menu_lookup
    )
    if target is None and lookup_enabled:
        candidates: list[str] = []
        roots = [
            Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" if os.environ.get("APPDATA") else None,
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        ]
        for base in roots:
            if not base:
                continue
            start_menu = base
            if not start_menu.exists():
                continue
            for path in start_menu.rglob("*.lnk"):
                stem = normalized_app_name(path.stem)
                if stem == requested or stem.startswith(requested):
                    candidates.append(str(path))
        unique = list(dict.fromkeys(candidates))
        if len(unique) == 1:
            target = unique[0]
        elif len(unique) > 1:
            names = ", ".join(Path(p).stem for p in unique[:8])
            return ToolResult(status="FAILED", message=f"Multiple matches: {names}")

    if target is None:
        return ToolResult(status="FAILED", message=f"No application found named {args.name}.")

    if target.lower().endswith(".lnk"):
        resolver = lnk_resolver or resolve_lnk_target
        resolved_target = resolver(target)
        if not resolved_target:
            return ToolResult(status="FAILED", message=f"Could not resolve shortcut for {args.name}.")
        target = resolved_target

    resolved_name = normalized_app_name(Path(target).stem)
    if resolved_name in DENIED_APPLICATIONS or any(
        denied in normalized_app_name(target) for denied in DENIED_APPLICATIONS
    ):
        return ToolResult(status="DENIED", message="The resolved application is not allowed.")

    before = snapshot_windows()
    try:
        process = popen([target], shell=False)
    except (OSError, ValueError):
        return ToolResult(status="FAILED", message=f"Could not launch {args.name}.")

    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        time.sleep(0.1)
        after = snapshot_windows()
        if after - before:
            return ToolResult(status="SUCCEEDED", message=f"{args.name} opened.")
        if process.poll() is not None and process.returncode not in (0, None):
            return ToolResult(status="FAILED", message=f"{args.name} failed to start.")
    return ToolResult(status="NOT_VERIFIED", message=f"{args.name} launched, but a new window was not confirmed.")


def browser_search_handler(args: BrowserSearchArgs) -> ToolResult:
    url = "https://www.google.com/search?q=" + quote_plus(args.query)
    try:
        webbrowser.open(url)
    except Exception:
        return ToolResult(status="FAILED", message="Could not open the default browser.")
    return ToolResult(
        status="NOT_VERIFIED",
        message="Search opened in the default browser; page load not verified.",
        data={"url": url},
    )


def build_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(Tool(
        name="get_active_window",
        description="Get the foreground window process and title.",
        risk=Risk.READ,
        parameters=GetActiveWindowArgs,
        handler=get_active_window_handler,
        timeout_s=3,
    ))
    registry.register(Tool(
        name="search_files",
        description="Search filenames in known folders.",
        risk=Risk.READ,
        parameters=SearchFilesArgs,
        handler=search_files_handler,
        timeout_s=5,
    ))
    registry.register(Tool(
        name="open_application",
        description="Open a safe Windows application.",
        risk=Risk.LOW,
        parameters=OpenApplicationArgs,
        handler=open_application_handler,
        timeout_s=10,
    ))
    registry.register(Tool(
        name="browser_search",
        description="Open a web search in the default browser.",
        risk=Risk.LOW,
        parameters=BrowserSearchArgs,
        handler=browser_search_handler,
        timeout_s=5,
    ))
    if os.environ.get("BUDDY_DEV_TOOLS") == "1":
        pass
    return registry
