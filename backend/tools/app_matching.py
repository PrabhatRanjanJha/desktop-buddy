"""Name matching for open_application: aliases, whole-word matching, typos."""
import difflib
import re

DENIED_NAMES = frozenset({
    "cmd", "command prompt", "powershell", "windows powershell", "pwsh", "terminal",
    "windows terminal", "wt", "wscript", "cscript", "mshta", "regedit",
    "registry editor", "mmc", "taskmgr", "task manager",
})

# typed name -> canonical name used by the built-in table and Start Menu lookup
ALIASES = {
    "calc": "calculator", "windows calculator": "calculator",
    "explorer": "file explorer", "files": "file explorer",
    "mspaint": "paint",
    "chrome": "google chrome",
}


def normalize_name(value: str) -> str:
    text = re.sub(r"\s+", " ", value.strip()).casefold()
    text = re.sub(r"\.exe$", "", text)
    text = re.sub(r"^(?:the|my)\s+", "", text)
    text = re.sub(r"\s+(?:app|application|program)$", "", text)
    return text.strip()


def canonical_name(value: str) -> str:
    name = normalize_name(value)
    return ALIASES.get(name, name)


def is_denied(value: str, cutoff: float = 0.8) -> bool:
    """True for denied names, names containing one as a whole word, and near-typos."""
    name = normalize_name(value)
    if not name:
        return False
    for denied in DENIED_NAMES:
        if name == denied or re.search(rf"\b{re.escape(denied)}\b", name):
            return True
    return bool(difflib.get_close_matches(name, DENIED_NAMES, n=1, cutoff=cutoff))


def find_matches(requested: str, shortcut_names: list[str]) -> list[str]:
    """Shortcut names matching the request: exact first, then whole-word containment."""
    normalized = {name: normalize_name(name) for name in shortcut_names}
    for want in dict.fromkeys([canonical_name(requested), normalize_name(requested)]):
        if not want:
            continue
        exact = [name for name, norm in normalized.items() if norm == want]
        if exact:
            return exact
        words = set(want.split())
        hits = [name for name, norm in normalized.items() if words <= set(norm.split())]
        if hits:
            return sorted(hits, key=len)
    return []


def suggest(requested: str, known_names: list[str], cutoff: float = 0.8) -> str | None:
    """A 'did you mean' hint. NEVER launch from this; only show it to the user."""
    pool = {normalize_name(name): name for name in known_names}
    close = difflib.get_close_matches(canonical_name(requested), list(pool), n=1, cutoff=cutoff)
    return pool[close[0]] if close else None