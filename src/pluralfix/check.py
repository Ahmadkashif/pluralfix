"""Finds translations that will show a wrong form, lose a number or a name, or stop the program."""

import re
from collections import Counter
from dataclasses import dataclass

from .po import read
from .rules import BadRule, differs, from_header, language

_PERCENT = re.compile(r"%(?:\((?P<name>[^()]*)\))?(?P<flags>[#0\-+ ]*)(?:\*|\d+)?(?P<cut>\.(?:\*|\d*))?[hlL]?(?P<type>[diouxXeEfFgGcrsa%])")
_BRACE = re.compile(r"\{\{|\}\}|\{([^{}]*)\}")
WORDS = {"crash": "can stop the program", "lost": "shows the wrong text", "differs": "differs from CLDR", "note": "worth knowing"}


@dataclass(frozen=True)
class Finding:
    line: int
    level: str  # crash, lost, differs, note
    kind: str
    text: str
    source: str = ""
    shown: str = ""
    number: int | None = None  # a number that shows the problem


def percent(text):
    """(blanks, leftovers): blanks as (name or '', type), leftovers as pieces around a % that means nothing."""
    blanks, rest, i = [], [], 0
    while (i := text.find("%", i)) >= 0:
        m = _PERCENT.match(text, i)
        if not m:
            rest.append(text[i : i + 24])
            i += 1
            continue
        if m["type"] != "%":
            blanks.append((m["name"] or "", m["type"], m[0]))
        i = m.end()
    return blanks, rest


def braces(text):
    return [(re.split(r"[!:.\[]", m[1])[0].strip(), "", m[0]) for m in _BRACE.finditer(text) if m[1] is not None]


def _style(entry):
    """Which kind of blanks the program fills in, by the flags, or by the source when it has none."""
    if "no-python-format" in entry.flags:
        return None
    if "python-format" in entry.flags or "c-format" in entry.flags:
        return "percent"
    both = entry.source + (entry.plural or "")
    if re.search(r"%\(\w+\)[a-z]", both):
        return "percent"
    if "python-brace-format" in entry.flags or re.search(r"(?<!\{)\{\w*\}(?!\})", both):
        return "brace"
    return None


def _number_blanks(entry, find):
    """Blanks that hold the count: those the singular leaves out, else whole numbers, else names such as count."""
    many = find(entry.plural)
    one = {b[0] for b in find(entry.source)}
    if len({b[0] for b in many}) == 1:
        return {many[0][0]}
    out = {b[0] for b in many if b[0] not in one}
    whole = {b[0] for b in many if b[1] in ("d", "i")}
    named = {b[0] for b in many if re.search(r"count|num|total|(^|_)n$|^n(_|$)|limit|length|days|quantity", b[0], re.I)}
    return out or (whole if len(whole) == 1 else whole & named or named if len(whole & named or named) == 1 else set())


def few(numbers):
    return ", ".join(f"{n:,}" for n in numbers[:4]) + (" and more" if len(numbers) > 4 else "")


def blanks(entry, form, rule):
    """Problems with the blanks of one translated text."""
    text, line = entry.forms[form], entry.lines[form]
    style = _style(entry)
    if not style:
        return
    find = (lambda s: percent(s)[0]) if style == "percent" else braces
    if style == "percent" and any(percent(s)[1] for s in (entry.source, entry.plural or "")):
        return  # the source itself isn't a valid pattern
    wanted = find(entry.plural if entry.plural is not None else entry.source)
    allowed = wanted + find(entry.source)
    got = find(text)
    base = dict(source=entry.source, shown=text)
    names, had = {b[0] for b in wanted}, {b[0] for b in got}
    missing = [b for b in wanted if b[0] not in had]
    broken = percent(text)[1] if style == "percent" else []
    # gettext also uses a form for numbers that the rule sends there, so one number may be written as a word
    covers = rule.covers.get(form, []) if rule and entry.plural is not None else []
    if covers == [0]:
        missing = []  # a text only for 0 is often a sentence of its own, such as "nothing chosen"
    elif entry.plural is not None and len(covers) <= 1:
        number = _number_blanks(entry, find)
        in_one = {b[0] for b in find(entry.source)}
        missing = [b for b in missing if b[0] not in number and (b[0] in in_one or form != 0)]
    if broken:
        yield Finding(line, "crash", "broken blank", f"{broken[0].split()[0]!r} isn't a finished blank{f', it should be {missing[0][2]!r}' if missing else ''}.", **base)
        missing = missing[1:]
    spaced = {b[2] for b in wanted if " " in b[2].split(")")[-1]}
    for b in got if style == "percent" else ():
        inside_word = re.search(re.escape(b[2]) + r"\w", text) or b[1] not in {w[1] for w in wanted if w[0] == b[0]}
        if b[0] and " " in b[2].split(")")[-1] and not spaced and inside_word:
            yield Finding(line, "crash" if b[1] in "diouxXeEfFgGc" else "lost", "broken blank", f"{b[2]!r} is read as one blank, so the letter {b[1]!r} is swallowed.", **base)
    cut = {b[2] for b in wanted if "." in b[2]}
    for b in got if style == "percent" else ():
        if b[1] in "sr" and "." in b[2].split(")")[-1] and not cut:
            keep = re.search(r"\.(\d*)", b[2].split(")")[-1])[1] or "0"
            yield Finding(line, "lost", "broken blank", f"{b[2]!r} cuts the text to {keep} letters.", **base)
    if style == "brace" and text.count("{") != text.count("}"):
        yield Finding(line, "crash", "broken blank", "A curly bracket is missing.", **base)
        missing = missing[1:]
    unnamed = "" in names or "" in had
    if unnamed and style == "percent":
        a = [_loose(b[1]) for b in wanted if not b[0]]
        b = [_loose(x[1]) for x in got if not x[0]]
        ok = [a, [_loose(x[1]) for x in find(entry.source) if not x[0]]]
        if b not in ok and not (len(covers) == 1 and len(b) < len(a)):
            why = "in another order" if sorted(a) == sorted(b) else f"{len(b)} instead of {len(a)}" if len(a) != len(b) else "of other types"
            level = "lost" if not a and set(b) <= {"s", "r"} else "crash"  # with names, a bare %s prints all the values at once
            yield Finding(line, level, "blanks without names", "The other blanks have names, and this one doesn't." if not a else f"The blanks are filled in order, and here they are {why}.", **base)
        missing = [m for m in missing if m[0]]
    extra = [b for b in got if b[0] and b[0] not in {x[0] for x in allowed}]
    if style == "brace" and not all(b[0] for b in allowed):
        a, b = Counter(x[0] for x in wanted)[""], Counter(x[0] for x in got)[""]
        if a != b and not extra:
            yield Finding(line, "crash" if b > a else "lost", "lost blank" if b < a else "unknown blank", f"There are {b} empty blanks instead of {a}.", **base)
        extra = [] if all(b[0].isdigit() for b in extra) else extra
        missing = [m for m in missing if m[0]]
    for b in extra:
        near = missing.pop(0) if missing else None
        yield Finding(line, "crash", "unknown blank", f"The program doesn't fill in {b[2]!r}{f'. The source has {near[2]!r}' if near else ''}.", **base)
    types = {b[0]: b[1] for b in allowed}
    for b in got:
        if style == "percent" and b[0] and types.get(b[0]) in ("s", "r") and b[1] in "diouxXeEfFgG":
            yield Finding(line, "crash", "blank of another type", f"{b[2]!r} accepts only numbers, and the source allows any text.", **base)
    number = _number_blanks(entry, find) if entry.plural is not None else set()
    for b in dict.fromkeys(missing):
        if b[0] in number and covers == [0, 1]:
            yield Finding(line, "note", "zero reads as one", "This form is used for 0 as well as 1, and it doesn't show the number.", number=0, **base)
        elif b[0] in number:
            yield Finding(line, "lost", "lost number", f"This form is used for {few(covers)}, but it doesn't show the number.", number=next((n for n in covers if n > 1), None), **base)
        else:
            yield Finding(line, "lost", "lost blank", f"{b[2]!r} is in the source and missing here.", **base)


def _loose(t):
    return "d" if t in "diu" else t


def check(text, code=None):
    """(findings, language, number of translated texts looked at)"""
    po = read(text)
    code = language(code) or language(po.header.get("language"))
    out = [Finding(n, "crash", "unreadable line", why) for n, why in po.problems]
    plurals = [e for e in po.entries if e.plural is not None and "fuzzy" not in e.flags and any(e.forms.values())]
    rule = None
    try:
        rule = from_header(po.header.get("plural-forms"))
    except BadRule as e:
        if plurals or po.header.get("plural-forms"):
            out.append(Finding(po.header_line, "crash" if po.header.get("plural-forms") else "lost", "no plural rule", f"Plural rule: {e}."))
    if rule:
        high = sorted(f for f in rule.covers if f >= rule.count)
        if high:
            out.append(Finding(po.header_line, "crash", "rule out of range", f"The rule asks for form {high[0]} (for {few(rule.covers[high[0]])}), but the file says it has {rule.count} form{'s' * (rule.count != 1)}, counted from 0.", number=rule.covers[high[0]][0]))
        if code:
            d = differs(rule, code)
            small = [n for n in d if n <= 1000]
            groups = {}
            for n in small or d:
                groups.setdefault(d[n], []).append(n)
            for (own, other), numbers in groups.items():
                out.append(Finding(po.header_line, "differs" if small else "note", "plural rule", f"{few(numbers)}: takes the form for {other!r}, and CLDR puts {'them' if len(numbers) > 1 else 'it'} in {own!r}.", number=numbers[0]))
    looked = 0
    for e in po.entries:
        if "fuzzy" in e.flags or not any(e.forms.values()):
            continue
        if e.plural is not None and rule:
            for f in range(rule.count):
                if not e.forms.get(f) and f in rule.covers:
                    out.append(Finding(e.lines.get(f, e.line), "lost", "missing form", f"Form {f} is empty. It is used for {few(rule.covers[f])}.", e.source, "", rule.covers[f][0]))
            for f in sorted(e.forms):
                if f >= rule.count:
                    out.append(Finding(e.lines[f], "note", "extra form", f"Form {f} is never used, because the file says it has {rule.count}.", e.source, e.forms[f]))
        for f, t in e.forms.items():
            if t:
                looked += 1
                out += blanks(e, f, rule)
    return sorted(out, key=lambda x: x.line), code, looked
