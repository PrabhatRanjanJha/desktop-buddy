import pytest

from tools.app_matching import canonical_name, find_matches, is_denied, normalize_name, suggest


@pytest.mark.parametrize("name", [
    "cmd", "cmd.exe", "powershell", "Windows PowerShell", "Command Prompt",
    "command prmpt", "windows terminal", "Registry Editor", "task manager",
])
def test_denied(name):
    assert is_denied(name)


@pytest.mark.parametrize("name", ["notepad", "calculator", "paint", "google chrome", "file explorer", "spotify"])
def test_allowed(name):
    assert not is_denied(name)


def test_normalize():
    assert normalize_name("The Calculator app") == "calculator"
    assert canonical_name("calc") == "calculator"
    assert canonical_name("Chrome") == "google chrome"


def test_chrome_matches_google_chrome():
    assert find_matches("chrome", ["Google Chrome", "Chrome Remote Desktop"]) == ["Google Chrome"]


def test_ambiguous_partial_names_return_all():
    hits = find_matches("visual studio", ["Visual Studio Code", "Visual Studio Installer"])
    assert len(hits) == 2


def test_no_match():
    assert find_matches("zzz", ["Google Chrome"]) == []


def test_suggest_never_launches_just_hints():
    assert suggest("calculatr", ["calculator", "notepad"]) == "calculator"
    assert suggest("zzzz", ["calculator", "notepad"]) is None