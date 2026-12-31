"""Reads gettext .po files. Names of translators in the header are never kept."""

import re
from dataclasses import dataclass, field

_ESC = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "a": "\a", "b": "\b", "f": "\f", "v": "\v"}


@dataclass
class Entry:
    line: int
    source: str = ""
    plural: str | None = None
    context: str | None = None
    forms: dict = field(default_factory=dict)  # which form: text
    lines: dict = field(default_factory=dict)  # which form: line
    flags: set = field(default_factory=set)


@dataclass
class File:
    entries: list
    header: dict
    header_line: int
    problems: list  # (line, text) for lines that aren't valid


def unquote(s):
    return re.sub(r"\\(x[0-9A-Fa-f]{1,2}|[0-7]{1,3}|.)", lambda m: _ESC.get(m[1]) or (chr(int(m[1][1:], 16)) if re.match("x.", m[1]) else chr(int(m[1], 8)) if m[1][0] in "01234567" else m[1]), s)


def read(text):
    entries, problems = [], []
    now, slot = None, None

    def add(piece):
        if slot == "msgid":
            now.source += piece
        elif slot == "msgid_plural":
            now.plural += piece
        elif slot == "msgctxt":
            now.context += piece
        elif slot is not None:
            now.forms[slot] += piece

    flags = set()
    for n, raw in enumerate(text.removeprefix("\ufeff").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            if line.startswith("#,"):
                flags |= {x.strip() for x in line[2:].split(",")}
            elif line.startswith("#~"):
                flags = set()
            slot = None if line.startswith("#~") else slot
            continue
        m = re.fullmatch(r'(msgctxt|msgid_plural|msgid|msgstr)(?:\[(\d+)\])?\s*"((?:[^"\\]|\\.)*)"', line)
        if m:
            word, which, piece = m[1], m[2], unquote(m[3])
            if word == "msgctxt" or (word == "msgid" and not (now and slot == "msgctxt")):
                now = Entry(n, flags=flags)
                entries.append(now)
                flags = set()
            if now is None or (which and word != "msgstr"):
                problems.append((n, "This line has no text to belong to."))
                continue
            slot = word
            if word == "msgctxt":
                now.context = ""
            elif word == "msgid_plural":
                now.plural = ""
            elif word == "msgstr":
                slot = int(which or 0)
                if slot in now.forms:
                    problems.append((n, f"Form {slot} is given twice."))
                now.forms[slot], now.lines[slot] = "", n
            add(piece)
            continue
        m = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', line)
        if m and slot is not None and now:
            add(unquote(m[1]))
        else:
            problems.append((n, "This line isn't valid in a .po file."))
    header, at = {}, 0
    if entries and entries[0].source == "" and entries[0].context is None:
        top = entries.pop(0)
        at = top.line
        for row in top.forms.get(0, "").split("\n"):
            k, colon, v = row.partition(":")
            if colon and k.strip().lower() in ("plural-forms", "language"):
                header[k.strip().lower()] = v.strip()
    return File(entries, header, at, problems)
