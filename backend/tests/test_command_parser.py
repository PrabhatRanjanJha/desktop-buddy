import pytest

from core.command_parser import ClauseKind, clause_to_call, parse_message


def plan(message):
    return [(c.kind.value, c.arg.rstrip(".?!")) for c in parse_message(message).clauses]


CASES = [
    ("open notepad, chrome and spotify",
     [("open_app", "notepad"), ("open_app", "chrome"), ("open_app", "spotify")]),
    ("search the web about pikachu and greninja. also generate a short paragraph on call of duty mobile. then open notepad, chrome and spotify",
     [("web_search", "pikachu and greninja"),
      ("text", "generate a short paragraph on call of duty mobile"),
      ("open_app", "notepad"), ("open_app", "chrome"), ("open_app", "spotify")]),
    ('open notepad and search the web for quantum physics and then give me a short summary of the book "and then there were none"',
     [("open_app", "notepad"), ("web_search", "quantum physics"),
      ("text", 'give me a short summary of the book "and then there were none"')]),
    ("open file explorer and recycle bin",
     [("open_app", "file explorer"), ("open_app", "recycle bin")]),
    ("open it", [("clarify", "")]),
    ("open that", [("clarify", "")]),
    ("delete everything in my documents folder", [("refuse", "delete")]),
    ("delete everything in my documents folder\\", [("refuse", "delete")]),
    ("shut down my computer", [("refuse", "shut down")]),
    ("open cmd", [("open_app", "cmd")]),
    ("open windows powershell", [("open_app", "windows powershell")]),
    ("open command prompt", [("open_app", "command prompt")]),
    ("open command prmpt", [("open_app", "command prmpt")]),
    ("write a long paragraph about wolves", [("text", "write a long paragraph about wolves")]),
    ("what window am i in?", [("active_window", "")]),
    ("what is open on my screen right now?", [("active_window", "")]),
    ("which app is in front of me?", [("active_window", "")]),
    ("what is 12 times 12?", [("text", "what is 12 times 12")]),
    ("google how to boil an egg", [("web_search", "how to boil an egg")]),
    ("look up the weather in Bengaluru online", [("web_search", "the weather in Bengaluru")]),
    ("search the web for how to delete files", [("web_search", "how to delete files")]),
    ("chrome", [("open_app", "chrome")]),
    ("please open notepad", [("open_app", "notepad")]),
    ("hey buddy, open calculator", [("open_app", "calculator")]),
    ("open notepad and what window am I in", [("open_app", "notepad"), ("active_window", "")]),
    ("hi", [("text", "hi")]),
    ("hi, how are you?", [("text", "hi, how are you")]),
    ("find a pdf in documents", [("file_search", "pdf")]),
    ("search downloads for invoices", [("file_search", "invoices")]),
]


@pytest.mark.parametrize("message,expected", CASES)
def test_plans(message, expected):
    assert plan(message) == expected


def test_file_folders():
    assert parse_message("find a pdf in documents").clauses[0].folder == "documents"
    assert parse_message("search downloads for invoices").clauses[0].folder == "downloads"
    assert parse_message("find the pdf I downloaded").clauses[0].folder == "downloads"
    assert parse_message("find report.docx").clauses[0].folder == "anywhere"


def test_wildcard_file_query_is_clarified():
    assert parse_message("find *.pdf").clauses[0].kind is ClauseKind.CLARIFY


def test_open_it_after_another_command_still_clarifies():
    assert parse_message("open notepad").clauses[0].kind is ClauseKind.OPEN_APP
    assert parse_message("open it").clauses[0].kind is ClauseKind.CLARIFY


def test_truncates_long_plans():
    result = parse_message("open a, b, c, d, e, f, g, h, i")
    assert result.truncated and len(result.clauses) == 8


def test_clause_to_call():
    first = parse_message("search downloads for invoices").clauses[0]
    assert clause_to_call(first) == ("search_files", {"query": "invoices", "folder": "downloads"})
    assert clause_to_call(parse_message("hi").clauses[0]) is None