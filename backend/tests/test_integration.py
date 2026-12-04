import os
import subprocess

import pytest

from tools.definitions import get_active_window_handler, open_application_handler, OpenApplicationArgs, resolve_known_folder


pytestmark = pytest.mark.integration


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
