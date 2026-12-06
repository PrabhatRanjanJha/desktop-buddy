import csv
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.definitions import (
    OpenApplicationArgs,
    get_active_window_handler,
    open_application_handler,
    resolve_known_folder,
    resolve_lnk_target,
    start_menu_program_roots,
)


pytestmark = pytest.mark.integration


def process_ids(prefixes: tuple[str, ...]) -> set[str]:
    rows = csv.reader(
        subprocess.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True).splitlines()
    )
    return {
        row[1]
        for row in rows
        if len(row) > 1 and row[0].casefold().startswith(prefixes)
    }


@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1")
def test_known_folders_resolve():
    for name in ("downloads", "documents", "desktop"):
        path = resolve_known_folder(name)
        assert path.exists(), name


@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1")
def test_real_active_window():
    result = get_active_window_handler(None)
    assert result.status in {"SUCCEEDED", "FAILED"}


@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1")
def test_real_notepad_launch():
    launched_pids = []
    def tracked_popen(args, shell=False):
        process = subprocess.Popen(args, shell=shell)
        launched_pids.append(process.pid)
        return process
    try:
        result = open_application_handler(
            OpenApplicationArgs(name="notepad"),
            popen=tracked_popen,
        )
        assert result.status in {"SUCCEEDED", "NOT_VERIFIED"}
    finally:
        for pid in launched_pids:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1")
def test_real_special_name_shortcut_resolves_without_launching(tmp_path):
    powershell = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
    notepad = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "notepad.exe"
    if not powershell.exists() or not notepad.exists():
        pytest.skip("Windows PowerShell or Notepad is unavailable")

    shortcut_dir = tmp_path / "Programs"
    shortcut_dir.mkdir()
    shortcut = shortcut_dir / "a; b $(calc).lnk"
    env = os.environ.copy()
    env.pop("BUDDY_TOKEN", None)
    env["BUDDY_TEST_LNK"] = str(shortcut)
    env["BUDDY_TEST_TARGET"] = str(notepad)
    script = (
        "$ErrorActionPreference='Stop';"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:BUDDY_TEST_LNK);"
        "$s.TargetPath=$env:BUDDY_TEST_TARGET;$s.Save()"
    )
    subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
        shell=False,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    launched_before = process_ids(("calc", "calculator", "notepad"))
    assert resolve_lnk_target(str(shortcut), [shortcut_dir]) == str(notepad.resolve())
    assert notepad.exists()
    assert process_ids(("calc", "calculator", "notepad")) == launched_before


@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1")
def test_resolve_real_start_menu_shortcut_if_available():
    roots = start_menu_program_roots()
    shortcuts = [path for root in roots for path in root.rglob("*.lnk")]
    if not shortcuts:
        pytest.skip("No Start Menu shortcuts are installed")
    for shortcut in shortcuts[:10]:
        target = resolve_lnk_target(str(shortcut), roots)
        if target:
            assert Path(target).is_file()
            return
    pytest.skip("No safe resolvable Start Menu shortcut among the first 10 entries")
