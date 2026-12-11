import ctypes
import os
import re
import subprocess
import threading
import time
import webbrowser
from ctypes import wintypes
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import BaseModel, ConfigDict, Field, field_validator
from tools.app_matching import canonical_name, find_matches, is_denied, suggest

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
        value = value.casefold()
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


DENIED_REQUESTED_APPLICATIONS = (
    "cmd", "command prompt", "powershell", "windows powershell", "pwsh",
    "terminal", "windows terminal", "wt", "wscript", "cscript", "mshta",
    "regedit", "registry editor", "mmc", "taskmgr", "task manager",
)
DENIED_TARGETS = {
    "cmd.exe", "powershell.exe", "powershell_ise.exe", "pwsh.exe", "wt.exe",
    "wscript.exe", "cscript.exe", "mshta.exe", "regedit.exe", "mmc.exe",
    "taskmgr.exe", "bash.exe", "wsl.exe", "rundll32.exe", "regsvr32.exe",
    "msiexec.exe", "reg.exe", "schtasks.exe", "sc.exe", "net.exe",
    "net1.exe", "certutil.exe", "bitsadmin.exe", "cmstp.exe",
}

_LNK_RESOLUTION_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($env:BUDDY_LNK_PATH); "
    "Write-Output $shortcut.TargetPath"
)
_LNK_CACHE: dict[tuple[str, int], str | None] = {}
_LNK_CACHE_LOCK = threading.Lock()


def normalized_app_name(value: str) -> str:
    normalized = re.sub(r"\s+", " ", value.strip()).casefold()
    if normalized.endswith(".exe"):
        normalized = normalized[:-4].rstrip()
    return normalized


def is_denied_requested_name(value: str) -> bool:
    normalized = normalized_app_name(value)
    return any(
        re.search(rf"(?<!\w){re.escape(denied)}(?!\w)", normalized)
        for denied in DENIED_REQUESTED_APPLICATIONS
    )


def is_denied_target(path: str) -> bool:
    return Path(path).name.casefold() in DENIED_TARGETS


def start_menu_program_roots() -> list[Path]:
    roots: list[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    common = os.environ.get("ProgramData", r"C:\ProgramData")
    roots.append(Path(common) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return [root.resolve() for root in roots if root.is_dir()]


def path_is_within(path: Path, roots: list[Path]) -> bool:
    candidate = os.path.normcase(os.path.abspath(str(path)))
    for root in roots:
        normalized_root = os.path.normcase(os.path.abspath(str(root)))
        try:
            if os.path.commonpath((candidate, normalized_root)) == normalized_root:
                return True
        except ValueError:
            continue
    return False


def allowed_application_roots() -> list[Path]:
    candidates = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
    ]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(str(Path(local_app_data) / "Programs"))
    candidates.append(os.environ.get("WINDIR", r"C:\Windows"))
    return [Path(root) for root in candidates if root]


def validate_application_target(target: str | Path) -> Path | None:
    candidate = Path(target)
    if not candidate.is_absolute():
        return None
    try:
        candidate = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if (
        candidate.suffix.casefold() != ".exe"
        or not candidate.is_file()
        or not path_is_within(candidate, allowed_application_roots())
    ):
        return None
    return candidate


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


def resolve_lnk_target(path: str, allowed_roots: list[Path] | None = None) -> str | None:
    shortcut = Path(path)
    roots = [root.resolve() for root in (allowed_roots or start_menu_program_roots())]
    try:
        resolved_shortcut = shortcut.resolve(strict=True)
        modified_ns = resolved_shortcut.stat().st_mtime_ns
    except (OSError, RuntimeError):
        return None
    if resolved_shortcut.suffix.casefold() != ".lnk" or not path_is_within(resolved_shortcut, roots):
        return None
    cache_key = (str(resolved_shortcut).casefold(), modified_ns)
    with _LNK_CACHE_LOCK:
        if cache_key in _LNK_CACHE:
            cached = _LNK_CACHE[cache_key]
            validated = validate_application_target(cached) if cached else None
            _LNK_CACHE[cache_key] = str(validated) if validated else None
            return _LNK_CACHE[cache_key]

    env = os.environ.copy()
    env["BUDDY_LNK_PATH"] = str(resolved_shortcut)
    env.pop("BUDDY_TOKEN", None)
    try:
        result = subprocess.run(
            [
                r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                _LNK_RESOLUTION_SCRIPT,
            ],
            capture_output=True,
            text=True,
            timeout=3,
            shell=False,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        target_text = result.stdout.strip()
        target = validate_application_target(target_text) if result.returncode == 0 and target_text else None
        target_text = str(target) if target else None
    except (OSError, RuntimeError, subprocess.SubprocessError):
        target_text = None
    with _LNK_CACHE_LOCK:
        _LNK_CACHE[cache_key] = target_text
    return target_text


def open_application_handler(
    args: OpenApplicationArgs,
    popen=subprocess.Popen,
    start_menu_lookup: bool | None = None,
    snapshot_windows=get_visible_windows,
    lnk_resolver=None,
) -> ToolResult:
    requested = normalized_app_name(args.name)
    if is_denied_requested_name(args.name) or is_denied(args.name):
        return ToolResult(status="DENIED", message="That application is not allowed.")

    aliases = {
        "notepad": r"C:\Windows\System32\notepad.exe",
        "calculator": r"C:\Windows\System32\calc.exe",
        "paint": r"C:\Windows\System32\mspaint.exe",
        "file explorer": r"C:\Windows\explorer.exe",
    }
    target: str | None = aliases.get(canonical_name(args.name)) or aliases.get(requested)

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
    shortcuts: dict[str, str] = {}
    if target is None and lookup_enabled:
        for base in start_menu_program_roots():
            for path in base.rglob("*.lnk"):
                shortcuts.setdefault(path.stem, str(path))
        matches = find_matches(args.name, list(shortcuts))
        if len(matches) == 1:
            target = shortcuts[matches[0]]
        elif len(matches) > 1:
            return ToolResult(status="FAILED", message="Multiple matches: " + ", ".join(matches[:8]))

    if target is None:
        hint = suggest(args.name, list(aliases) + list(shortcuts))
        return ToolResult(
            status="FAILED",
            message=f"No application found named {args.name}.",
            data={"suggestion": hint} if hint else None,
        )

    if target.lower().endswith(".lnk"):
        resolver = lnk_resolver or resolve_lnk_target
        resolved_target = resolver(target)
        if not resolved_target:
            return ToolResult(status="FAILED", message=f"Could not safely resolve shortcut for {args.name}.")
        target = resolved_target

    target_path = Path(target)
    try:
        canonical_target = target_path.resolve(strict=True) if target_path.is_absolute() else target_path
    except (OSError, RuntimeError):
        return ToolResult(status="FAILED", message="Application target does not exist.")
    if is_denied_target(str(canonical_target)):
        return ToolResult(status="DENIED", message="The resolved application is not allowed.")
    validated_target = validate_application_target(target_path)
    if not validated_target:
        return ToolResult(
            status="FAILED",
            message="Application target must be an existing executable under an approved Windows application folder.",
        )
    target = str(validated_target)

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
        description="Open an application or regular program, including a web browser.",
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
