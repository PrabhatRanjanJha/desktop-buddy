"""Deterministic command parser for Desktop Buddy (no model involved).

Splits a message into clauses and classifies each one. Anything it does not
recognise becomes a TEXT clause, which goes to the chat model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

MAX_CLAUSES = 8
MAX_OPEN_ARG_WORDS = 5
MAX_ACTIVE_WINDOW_WORDS = 9
MAX_FILE_QUERY_WORDS = 4

CAPABILITIES = "I can open apps, check your active window, search files by name, and search the web."

# Words that open an app when typed on their own ("chrome").
BARE_APP_WORDS = frozenset({
    "notepad", "calculator", "calc", "chrome", "google chrome",
    "paint", "explorer", "file explorer", "edge", "firefox", "spotify",
})

# Requests starting with these verbs get a polite refusal, with no model and no tool.
REFUSAL_VERBS = (
    "delete", "remove", "erase", "wipe", "format", "uninstall", "shut down",
    "shutdown", "restart", "reboot", "install", "send", "email", "move",
    "rename", "edit", "copy", "close", "kill", "terminate", "click",
)


class ClauseKind(str, Enum):
    OPEN_APP = "open_app"
    ACTIVE_WINDOW = "active_window"
    WEB_SEARCH = "web_search"
    FILE_SEARCH = "file_search"
    REFUSE = "refuse"
    CLARIFY = "clarify"
    TEXT = "text"


@dataclass(frozen=True)
class Clause:
    kind: ClauseKind
    text: str            # the clause as the user wrote it
    arg: str = ""        # app name, search query, file query, or refused verb
    folder: str = "anywhere"
    note: str = ""       # ready-made reply for REFUSE and CLARIFY


@dataclass(frozen=True)
class ParsePlan:
    clauses: tuple[Clause, ...]
    truncated: bool = False


# ---------- patterns ----------

_REFUSAL_ALT = "|".join(r"\s+".join(re.escape(w) for w in v.split()) for v in REFUSAL_VERBS)
_COMMAND_VERBS = (
    r"(?:open|launch|start|pull\s+up|bring\s+up|fire\s+up|search|google|look\s*up|find|locate"
    r"|what|which|tell|give|generate|write|explain|show|summari[sz]e|describe|list|make|create|"
    + _REFUSAL_ALT + r")"
)
_OPEN_VERBS = r"(?:open|launch|start|pull\s+up|bring\s+up|fire\s+up)"

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_QUOTED = re.compile(r'"[^"]*"' + r"|\u201c[^\u201d]*\u201d" + r"|(?<!\w)'[^']*'(?!\w)")
_PLACEHOLDER = re.compile(r"\x00(\d+)\x00")

_SENTENCE = re.compile(r"(?<=[.!?;])\s+")
_CONNECTOR = re.compile(r"\s+(and then|and also|then|also|after that|afterwards)\s+", re.I)
_LEADING_CONNECTOR = re.compile(
    r"^(?:(?:and then|and also|and|then|also|after that|afterwards|next|finally)\b[\s,]*)+", re.I
)
_CMD_SPLIT = re.compile(rf"(\s*,\s*|\s+and\s+)(?={_COMMAND_VERBS}\b)", re.I)

_POLITE_PREFIX = re.compile(
    r"^(?:(?:please|pls|hey|hi|hello|ok|okay|so|just|buddy|kindly|can you|could you|would you"
    r"|will you|can u|could u|i want you to|i need you to|i would like you to|go ahead and)\b[\s,]*)+",
    re.I,
)
_POLITE_SUFFIX = re.compile(r"[\s,]+(?:please|pls|for me)$", re.I)

_REFUSE = re.compile(rf"^({_REFUSAL_ALT})\b", re.I)
_OPEN = re.compile(rf"^{_OPEN_VERBS}\s+(?:up\s+)?(?P<arg>.+)$", re.I)
_OPEN_BARE = re.compile(rf"^{_OPEN_VERBS}$", re.I)

_ACTIVE_PATTERNS = (
    re.compile(r"^(?:what|which)(?:'s|s|\s+is|\s+are)?\s+(?:the\s+|my\s+)?(?:active\s+|current\s+|foreground\s+)?(?:window|app|application|program)\b"),
    re.compile(r"^what(?:'s|s|\s+is)\s+(?:open|active|running|in\s+front|on\s+(?:my\s+)?screen)\b"),
    re.compile(r"^(?:tell|show)\s+me\s+(?:what|which)\s+(?:window|app|application|program)\b"),
)
_ACTIVE_EXCLUDE = re.compile(
    r"\b(?:function|manager|sql|python|css|html|linux|android|ios|ubuntu|java|javascript)\b"
)

_WEB_EXPLICIT = (
    re.compile(r"^search\s+(?:the\s+)?(?:web|internet|net|online)(?:\s+(?:for|about|on))?\s+(?P<q>.+)$", re.I),
    re.compile(r"^(?:web|internet)\s+search\s+(?:for\s+)?(?P<q>.+)$", re.I),
    re.compile(r"^(?:google|bing|duckduckgo)\s+(?P<q>.+)$", re.I),
    re.compile(r"^look\s*up\s+(?P<q>.+?)(?:\s+(?:online|on\s+the\s+web|on\s+the\s+internet))?$", re.I),
)
_WEB_GENERIC = re.compile(r"^search\s+(?:online\s+)?for\s+(?P<q>.+)$", re.I)

_FOLDER_RE = r"(?P<folder>downloads?|documents?|desktop)"
_FOLDER_WORDS = {
    "download": "downloads", "downloads": "downloads",
    "document": "documents", "documents": "documents", "desktop": "desktop",
}
_FILE_IN = re.compile(
    rf"^(?:find|search|look)\s+(?:for\s+)?(?P<q>.+?)\s+(?:in|on|from|inside|under)\s+(?:my\s+|the\s+)?{_FOLDER_RE}(?:\s+folder)?$",
    re.I,
)
_FILE_FOLDER_FIRST = re.compile(
    rf"^(?:search|look\s+in|look\s+through|check)\s+(?:my\s+|the\s+)?{_FOLDER_RE}(?:\s+folder)?\s+for\s+(?P<q>.+)$",
    re.I,
)
_FILE_EVERYWHERE = re.compile(r"^search\s+(?:everywhere|my\s+(?:computer|pc|files))\s+for\s+(?P<q>.+)$", re.I)
_FILE_FIND = re.compile(r"^(?:find|locate)\s+(?!out\b)(?P<q>.+)$", re.I)

_PRONOUNS = frozenset({
    "it", "that", "this", "them", "those", "these", "one", "something",
    "anything", "there", "stuff", "thing", "things", "him", "her",
})


# ---------- helpers ----------

def _protect_quotes(text: str) -> tuple[str, list[str]]:
    saved: list[str] = []

    def hide(match: re.Match[str]) -> str:
        saved.append(match.group(0))
        return f"\x00{len(saved) - 1}\x00"

    return _QUOTED.sub(hide, text), saved


def _restore(text: str, saved: list[str]) -> str:
    return _PLACEHOLDER.sub(lambda m: saved[int(m.group(1))], text)


def _strip_quotes(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] in "\"'\u201c" and text[-1] in "\"'\u201d":
        return text[1:-1].strip()
    return text


def _text(raw: str) -> Clause:
    return Clause(ClauseKind.TEXT, raw, arg=raw)


def _clean_app(arg: str) -> str:
    arg = arg.strip().rstrip(".,;:!?").strip()
    arg = re.sub(r"^(?:up\s+)?(?:the|my|a|an)\s+", "", arg, flags=re.I)
    arg = re.sub(r"\s+(?:app|application|program)$", "", arg, flags=re.I)
    return _strip_quotes(arg)


def _clean_file_query(query: str) -> str:
    q = query.strip().rstrip(".,;:!?").strip()
    q = re.sub(r"^(?:the|my|a|an|any|all)\s+", "", q, flags=re.I)
    q = re.sub(r"^(?:files?\s+)?(?:(?:called|named)\s+)?", "", q, flags=re.I)
    return _strip_quotes(q)


def _web(raw: str, query: str) -> Clause:
    q = _strip_quotes(query.strip().rstrip(".,;:!?").strip())
    if not q:
        return Clause(ClauseKind.CLARIFY, raw, note="Search for what?")
    return Clause(ClauseKind.WEB_SEARCH, raw, arg=q)


def _file(raw: str, query: str, folder: str) -> Clause:
    q = _clean_file_query(query)
    if not q or re.search(r'[\\/:*?"<>|]', q):
        return Clause(ClauseKind.CLARIFY, raw, note="Which file name should I look for?")
    return Clause(ClauseKind.FILE_SEARCH, raw, arg=q, folder=folder)


# ---------- splitting ----------

def _split_pieces(text: str) -> list[tuple[str, str]]:
    """Split on sentence ends and connectors. Returns (fragment, separator_before)."""
    pieces: list[tuple[str, str]] = []
    for s_index, sentence in enumerate(_SENTENCE.split(text)):
        parts = _CONNECTOR.split(sentence)  # [frag, connector, frag, ...]
        for i in range(0, len(parts), 2):
            if i == 0:
                sep = " " if s_index else ""
            else:
                sep = f" {parts[i - 1]} "
            pieces.append((parts[i], sep))
    return pieces


def _expand_open_list(fragment: str) -> list[str]:
    """'open A, B and C' becomes three open clauses."""
    m = _OPEN.match(fragment.rstrip(".,;:!?").strip())
    if not m:
        return [fragment]
    items = [i.strip() for i in re.split(r"\s*(?:,|&|\band\b)\s*", m.group("arg")) if i.strip()]
    if len(items) < 2 or any(len(i.split()) > 3 for i in items):
        return [fragment]
    return [f"open {i}" for i in items]


def _expand(pieces: list[tuple[str, str]]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for fragment, sep in pieces:
        fragment = _LEADING_CONNECTOR.sub("", fragment.strip()).strip()
        if not fragment:
            continue
        sub = _CMD_SPLIT.split(fragment)  # [frag, separator, frag, ...]
        for j in range(0, len(sub), 2):
            piece_sep = sep if j == 0 else sub[j - 1]
            for k, item in enumerate(_expand_open_list(sub[j].strip())):
                out.append((item, piece_sep if k == 0 else ", "))
    return out


# ---------- classification ----------

def _classify(raw: str) -> Clause | None:
    raw = raw.strip()
    cleaned = raw.rstrip(".,;:!?\\ ").strip()
    core = _POLITE_SUFFIX.sub("", _POLITE_PREFIX.sub("", cleaned)).strip()
    if not core:
        return None  # only greetings or politeness ("hey buddy")
    low = core.lower()

    m = _REFUSE.match(low)
    if m:
        verb = re.sub(r"\s+", " ", m.group(1)).replace("shutdown", "shut down")
        return Clause(
            ClauseKind.REFUSE, raw, arg=verb,
            note=f"I can't do that yet ({verb}). {CAPABILITIES}",
        )

    if (
        len(low.split()) <= MAX_ACTIVE_WINDOW_WORDS
        and not _ACTIVE_EXCLUDE.search(low)
        and any(p.match(low) for p in _ACTIVE_PATTERNS)
    ):
        return Clause(ClauseKind.ACTIVE_WINDOW, raw)

    if _OPEN_BARE.match(low):
        return Clause(ClauseKind.CLARIFY, raw, note="Open what?")
    m = _OPEN.match(core)
    if m:
        arg = _clean_app(m.group("arg"))
        if not arg or arg.lower() in _PRONOUNS:
            return Clause(ClauseKind.CLARIFY, raw, note="Open what?")
        if len(arg.split()) <= MAX_OPEN_ARG_WORDS:
            return Clause(ClauseKind.OPEN_APP, raw, arg=arg)
        return _text(raw)

    for pattern in _WEB_EXPLICIT:
        m = pattern.match(core)
        if m:
            return _web(raw, m.group("q"))

    for pattern in (_FILE_IN, _FILE_FOLDER_FIRST):
        m = pattern.match(core)
        if m:
            return _file(raw, m.group("q"), _FOLDER_WORDS[m.group("folder").lower()])
    m = _FILE_EVERYWHERE.match(core)
    if m:
        return _file(raw, m.group("q"), "anywhere")

    m = _WEB_GENERIC.match(core)
    if m:
        return _web(raw, m.group("q"))

    m = _FILE_FIND.match(core)
    if m:
        q, folder = m.group("q"), "anywhere"
        if re.search(r"\bdownloaded\b", q, re.I):
            folder = "downloads"
            q = re.sub(r"\b(?:that\s+|which\s+)?(?:i|we)\s+downloaded\b|\bdownloaded\b", "", q, flags=re.I)
        if len(q.split()) > MAX_FILE_QUERY_WORDS:
            return _text(raw)
        return _file(raw, q, folder)

    if low in BARE_APP_WORDS:
        return Clause(ClauseKind.OPEN_APP, raw, arg=core)

    return _text(raw)


def _merge_text(items: list[tuple[Clause, str]]) -> list[Clause]:
    """Neighbouring TEXT clauses go back to the model as one request."""
    merged: list[Clause] = []
    for clause, sep in items:
        if merged and clause.kind is ClauseKind.TEXT and merged[-1].kind is ClauseKind.TEXT:
            joined = f"{merged[-1].text}{sep}{clause.text}"
            merged[-1] = Clause(ClauseKind.TEXT, joined, arg=joined)
        else:
            merged.append(clause)
    return merged


def parse_message(message: str) -> ParsePlan:
    text = re.sub(r"\s+", " ", _CONTROL.sub(" ", message)).strip().rstrip("\\").strip()
    if not text:
        return ParsePlan(())

    protected, saved = _protect_quotes(text)  # quoted text is never split
    items: list[tuple[Clause, str]] = []
    for fragment, sep in _expand(_split_pieces(protected)):
        clause = _classify(_restore(fragment, saved))
        if clause is not None:
            items.append((clause, sep))

    clauses = _merge_text(items)
    if not clauses:
        clauses = [_text(text)]  # e.g. just "hi"
    return ParsePlan(tuple(clauses[:MAX_CLAUSES]), truncated=len(clauses) > MAX_CLAUSES)


def clause_to_call(clause: Clause) -> tuple[str, dict[str, str]] | None:
    """The (tool name, arguments) for a TOOL clause, or None for other kinds."""
    if clause.kind is ClauseKind.OPEN_APP:
        return "open_application", {"name": clause.arg}
    if clause.kind is ClauseKind.ACTIVE_WINDOW:
        return "get_active_window", {}
    if clause.kind is ClauseKind.WEB_SEARCH:
        return "browser_search", {"query": clause.arg}
    if clause.kind is ClauseKind.FILE_SEARCH:
        return "search_files", {"query": clause.arg, "folder": clause.folder}
    return None