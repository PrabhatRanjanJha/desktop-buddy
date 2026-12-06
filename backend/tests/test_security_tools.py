import asyncio
import os
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from security.action_validator import ActionValidator
from security.approvals import ApprovalManager
from security.permissions import Decision, permission_decision
from tools.definitions import (
    BrowserSearchArgs,
    OpenApplicationArgs,
    SearchFilesArgs,
    browser_search_handler,
    open_application_handler,
    search_files_handler,
    is_reparse_point,
    resolve_lnk_target,
)
from tools.registry import Risk
from tools.definitions import build_registry


def test_action_validator_rejections():
    registry = build_registry()
    validator = ActionValidator(registry)
    assert validator.validate("missing", {}).message == "Unknown tool: missing"
    assert validator.validate("search_files", {"query": "a", "folder": "desktop", "extra": 1}).message.startswith("Invalid arguments:")
    assert validator.validate("search_files", {"query": "a"}).message.startswith("Invalid arguments:")
    assert validator.validate("open_application", {"name": 3}).message.startswith("Invalid arguments:")

    for query in ("../test", "a/b", r"a\b", "a*b", "C:a"):
        result = validator.validate("search_files", {"query": query, "folder": "desktop"})
        assert hasattr(result, "message")

    first = validator.validate("get_active_window", {})
    assert first is not None
    repeated = validator.validate("get_active_window", {})
    assert hasattr(repeated, "message")

    calls = ActionValidator(build_registry())
    calls.validate("browser_search", {"query": "one"})
    calls.validate("browser_search", {"query": "two"})
    calls.validate("browser_search", {"query": "three"})
    calls.validate("browser_search", {"query": "four"})
    assert hasattr(calls.validate("browser_search", {"query": "five"}), "message")


def test_search_folder_enum_is_case_insensitive():
    assert SearchFilesArgs(query="report", folder="Documents").folder == "documents"
    with pytest.raises(ValidationError):
        SearchFilesArgs(query="*", folder="documents")


def test_permissions():
    assert permission_decision(Risk.READ) == Decision.ALLOW
    assert permission_decision(Risk.CONFIRM) == Decision.ASK
    os.environ["BUDDY_ASK_BEFORE_LOW_RISK"] = "1"
    assert permission_decision(Risk.LOW) == Decision.ASK
    os.environ.pop("BUDDY_ASK_BEFORE_LOW_RISK", None)


def test_reparse_attribute_helper():
    assert is_reparse_point(type("Stat", (), {"st_file_attributes": 0x400})())
    assert not is_reparse_point(type("Stat", (), {"st_file_attributes": 0x20})())


def test_search_files(tmp_path):
    (tmp_path / "alpha.txt").write_text("not read", encoding="utf-8")
    (tmp_path / "ALPHABET.md").write_text("not read", encoding="utf-8")
    (tmp_path / ".hidden.txt").write_text("secret", encoding="utf-8")
    (tmp_path / ".hidden-dir").mkdir()
    (tmp_path / ".hidden-dir" / "alpha.txt").write_text("secret", encoding="utf-8")
    result = search_files_handler(
        SearchFilesArgs(query="alpha", folder="desktop"),
        folder_resolver=lambda folder: tmp_path,
    )
    assert result.status == "SUCCEEDED"
    assert len(result.data["results"]) == 2


def test_browser_search_encoding(monkeypatch):
    monkeypatch.setattr("tools.definitions.webbrowser.open", lambda url: True)
    result = browser_search_handler(BrowserSearchArgs(query="desk buddy & ai"))
    assert result.status == "NOT_VERIFIED"
    assert "desk+buddy+%26+ai" in result.data["url"]


def test_open_application_deny_and_shell_false(monkeypatch):
    popen_calls = []
    fake_process = type("P", (), {"poll": lambda self: None})()
    def fake_popen(args, shell=False):
        popen_calls.append((args, shell))
        return fake_process
    denied = open_application_handler(
        OpenApplicationArgs(name="powershell"),
        popen=fake_popen,
        snapshot_windows=lambda: set(),
    )
    assert denied.status == "DENIED"
    assert not popen_calls


def test_resolved_shortcut_target_is_denied(tmp_path, monkeypatch):
    programs = tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    programs.mkdir(parents=True)
    (programs / "unsafe.lnk").write_bytes(b"shortcut")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    popen_calls = []
    fake_process = type("P", (), {"poll": lambda self: None})()
    def fake_popen(args, shell=False):
        popen_calls.append((args, shell))
        return fake_process
    result = open_application_handler(
        OpenApplicationArgs(name="unsafe"),
        popen=fake_popen,
        start_menu_lookup=True,
        snapshot_windows=lambda: set(),
        lnk_resolver=lambda path: r"C:\Windows\System32\cmd.exe",
    )
    assert result.status == "DENIED"


@pytest.mark.parametrize("name", ["windows powershell", "Command Prompt", "cmd.exe"])
def test_dangerous_requested_application_names_are_denied(name):
    calls = []
    result = open_application_handler(
        OpenApplicationArgs(name=name),
        popen=lambda *args, **kwargs: calls.append((args, kwargs)),
        snapshot_windows=lambda: set(),
    )
    assert result.status == "DENIED"
    assert not calls


@pytest.mark.parametrize(
    ("target_name", "target_location", "expected_status"),
    [
        ("setup.bat", "allowed", "FAILED"),
        ("safe.exe", "outside", "FAILED"),
        ("cmd.exe", "allowed", "DENIED"),
    ],
)
def test_shortcut_target_validation(
    tmp_path, monkeypatch, target_name, target_location, expected_status
):
    programs = tmp_path / "profile" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    programs.mkdir(parents=True)
    (programs / "candidate.lnk").write_bytes(b"shortcut")
    allowed_root = tmp_path / "allowed"
    allowed_root.mkdir()
    outside_root = tmp_path / "outside"
    outside_root.mkdir()
    allowed_target = allowed_root / target_name if target_location == "allowed" else outside_root / target_name
    allowed_target.write_bytes(b"placeholder executable")
    monkeypatch.setenv("APPDATA", str(programs.parents[3]))
    monkeypatch.setenv("ProgramData", str(tmp_path / "common"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "program-files"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "program-files-x86"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("WINDIR", str(allowed_root))
    result = open_application_handler(
        OpenApplicationArgs(name="candidate"),
        popen=lambda *args, **kwargs: pytest.fail("unsafe target must not launch"),
        start_menu_lookup=True,
        snapshot_windows=lambda: set(),
        lnk_resolver=lambda path: str(allowed_target),
    )
    assert result.status == expected_status


def test_ambiguous_start_menu_match(tmp_path, monkeypatch):
    programs = tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    programs.mkdir(parents=True)
    (programs / "edge.lnk").write_bytes(b"one")
    (programs / "edge dev.lnk").write_bytes(b"two")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    result = open_application_handler(
        OpenApplicationArgs(name="edge"),
        start_menu_lookup=True,
        snapshot_windows=lambda: set(),
    )
    assert result.status == "FAILED"
    assert "edge" in result.message


def test_shortcut_resolver_uses_fixed_command_and_caches(tmp_path, monkeypatch):
    programs = tmp_path / "Programs"
    programs.mkdir()
    shortcut = programs / "a; b $(calc).lnk"
    shortcut.write_bytes(b"shortcut")
    target_root = tmp_path / "Windows"
    target_root.mkdir()
    target = target_root / "notepad.exe"
    target.write_bytes(b"exe")
    monkeypatch.setenv("WINDIR", str(target_root))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "PF"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "PF86"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, stdout=str(target), stderr="")

    monkeypatch.setattr("tools.definitions.subprocess.run", fake_run)
    roots = [programs]
    assert resolve_lnk_target(str(shortcut), roots) == str(target.resolve())
    assert resolve_lnk_target(str(shortcut), roots) == str(target.resolve())
    assert len(calls) == 1
    command, options = calls[0]
    assert command[-2] == "-Command"
    assert len(command) == 5
    assert options["shell"] is False
    assert options["creationflags"] == subprocess.CREATE_NO_WINDOW
    assert options["env"]["BUDDY_LNK_PATH"] == str(shortcut.resolve())
    assert "BUDDY_LNK_PATH" in command[-1]
    assert "calc" not in command[-1]


def test_dev_tool_absent(monkeypatch):
    monkeypatch.delenv("BUDDY_DEV_TOOLS", raising=False)
    assert "debug_confirm_demo" not in build_registry().names()
    monkeypatch.setenv("BUDDY_DEV_TOOLS", "1")
    assert "debug_confirm_demo" not in build_registry().names()


@pytest.mark.asyncio
async def test_approval_approve_and_wrong_ids():
    manager = ApprovalManager()
    call_id, future = manager.create("Open Notepad")
    assert manager.respond("wrong", True) is False
    assert manager.respond(call_id, True) is True
    assert await future is True
    assert manager.respond(call_id, True) is False
