"""Change single values of a TOML file and leave every other byte as it is.

Used for config.toml: comments, unknown keys, order, spacing and line ends belong to the person who
wrote them. Supported is the shape of config.toml: top-level keys and one level of ``[section]``.
Everything else stays readable but is not edited: ``patch`` returns None when an edit would touch it,
or when the result does not parse to exactly the expected values. The caller then decides.
"""

import copy
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import toml

REMOVE = object()
_HEADER = re.compile(r"[ \t]*\[[ \t]*(?:([A-Za-z0-9_-]+)|\"([^\"\\\n]+)\")[ \t]*\][ \t]*(?:#[^\n]*)?\r?(?:\n|$)")
_KEY = re.compile(r"[ \t]*(?:([A-Za-z0-9_-]+)|\"([^\"\\\n]+)\"|'([^'\n]+)')[ \t]*=[ \t]*")
_BARE = re.compile(r"[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class _Entry:
    section: str | None  # "" for the top level, None inside a table that is not edited
    key: str
    line: int
    start: int
    end: int
    next_line: int


def read(text: str) -> dict:
    """Parse as ``toml.load`` does for a file: the library loses values when it sees Windows line ends."""
    return toml.loads(text.lstrip("\ufeff").replace("\r\n", "\n"))


def _string_end(text: str, i: int) -> int:
    quote = text[i]
    triple = text.startswith(quote * 3, i)
    close = quote * 3 if triple else quote
    i += len(close)
    while i < len(text):
        if quote == '"' and text[i] == "\\":
            i += 2
            continue
        if text.startswith(close, i):
            i += len(close)
            # Up to two quotes may stand directly before the closing three.
            while triple and i < len(text) and text[i] == quote:
                i += 1
            return i
        if text[i] == "\n" and not triple:
            raise ValueError("string without an end")
        i += 1
    raise ValueError("string without an end")


def _value_end(text: str, i: int) -> int:
    """Index after the value that starts at i, without the space and comment behind it."""
    depth, last = 0, i
    while i < len(text):
        char = text[i]
        if char in "\"'":
            i = last = _string_end(text, i)
            continue
        if char == "#":
            if depth == 0:
                return last
            i = text.find("\n", i)
            if i == -1:
                break
            continue
        if char == "\n" and depth == 0:
            return last
        if char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        i += 1
        if char not in " \t\r\n":
            last = i
    if depth:
        raise ValueError("array without an end")
    return last


def _line_end(text: str, i: int) -> int:
    found = text.find("\n", i)
    return len(text) if found == -1 else found + 1


def _scan(text: str) -> tuple[list[_Entry], dict[str, int]]:
    """Every key with its place, and for every section the place behind its header."""
    entries: list[_Entry] = []
    sections: dict[str, int] = {}
    section: str | None = ""
    i = 1 if text.startswith("\ufeff") else 0
    while i < len(text):
        rest = text[i:_line_end(text, i)].strip()
        if not rest or rest.startswith("#"):
            i = _line_end(text, i)
            continue
        if rest.startswith("["):
            header = _HEADER.match(text, i)
            section = (header.group(1) or header.group(2)) if header else None
            i = _line_end(text, i)
            if section is not None:
                if section in sections:
                    raise ValueError("section twice")
                sections[section] = i
            continue
        found = _KEY.match(text, i)
        if not found:
            # A dotted key, for example. Find its end, never edit it.
            equals = text.find("=", i)
            if equals == -1:
                raise ValueError("line that is not TOML")
            i = _line_end(text, _value_end(text, equals + 1))
            continue
        end = _value_end(text, found.end())
        following = _line_end(text, end)
        entries.append(_Entry(section, next(g for g in found.groups() if g), i, found.end(), end, following))
        i = following
    return entries, sections


def patch(text: str, changes: Mapping[tuple[str, str], Any], dump: Callable[[Any], str]) -> str | None:
    """``changes`` maps (section, key) to the new value or REMOVE; section "" is the top level.

    ``dump`` writes one value as TOML. Returns the new text, or None when it can not be done safely.
    """
    if not changes:
        return text
    if any(isinstance(value, dict) for value in changes.values()):
        return None
    try:
        expected = copy.deepcopy(read(text))
        entries, sections = _scan(text)
    except (ValueError, IndexError):  # TomlDecodeError is a ValueError
        return None
    newline = "\r\n" if "\r\n" in text else "\n"
    edits: list[tuple[int, int, str]] = []
    inserts: dict[int, list[str]] = {}
    new_sections: dict[str, list[str]] = {}
    for (section, key), value in changes.items():
        if not _BARE.fullmatch(key) or (section and not _BARE.fullmatch(section)):
            return None
        target = expected if not section else expected.setdefault(section, {})
        places = [e for e in entries if e.section == section and e.key == key]
        if not isinstance(target, dict) or len(places) > 1 or isinstance(target.get(key), dict):
            return None
        if value is REMOVE:
            target.pop(key, None)
            edits.extend((e.line, e.next_line, "") for e in places)
            continue
        written = dump(value)
        target[key] = toml.loads(f"x = {written}")["x"]
        if places:
            edits.append((places[0].start, places[0].end, written))
            continue
        line = f"{key} = {written}{newline}"
        same = [e.next_line for e in entries if e.section == section]
        if section and section not in sections:
            new_sections.setdefault(section, []).append(line)
        elif same:
            inserts.setdefault(max(same), []).append(line)
        else:
            top = 1 if text.startswith("\ufeff") else 0
            inserts.setdefault(sections[section] if section else top, []).append(line)
    for place, lines in inserts.items():
        before = newline if place and not text[:place].endswith(("\n", "\ufeff")) else ""
        edits.append((place, place, before + "".join(lines)))
    for start, end, new in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        text = text[:start] + new + text[end:]
    for section, lines in new_sections.items():
        if text and not text.endswith("\n"):
            text += newline
        text += f"{newline if text else ''}[{section}]{newline}" + "".join(lines)
    try:
        return text if read(text) == expected else None
    except (ValueError, IndexError):
        return None
