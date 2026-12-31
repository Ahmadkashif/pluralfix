"""Plural rules: the expression in a .po header, and Unicode's CLDR rule for the same language."""

import json
import re
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

NUMBERS = [*range(1001), 1_000_000, 1_000_001, 1_000_002, 1_000_005, 1_000_011, 1_000_021, 2_000_000, 10_000_000]
_TOKEN = re.compile(r"\s*(\d+|n|==|!=|<=|>=|&&|\|\||[<>%!?:()+\-*/])")
_LEVELS = [["||"], ["&&"], ["==", "!="], ["<", ">", "<=", ">="], ["+", "-"], ["*", "/", "%"]]


class BadRule(ValueError):
    pass


def compile_rule(text):
    """The C expression of a header as a function of n. Nothing is ever handed to eval."""
    tokens, i = [], 0
    text = text.strip().rstrip(";").strip()
    while i < len(text):
        m = _TOKEN.match(text, i)
        if not m:
            raise BadRule(f"{text[i:].strip()[:12]!r} can't stand in a plural rule")
        tokens.append(m[1])
        i = m.end()
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def take(want=None):
        nonlocal pos
        t = peek()
        if t is None or (want and t != want):
            raise BadRule(f"expected {want or 'more'} but found {t or 'the end'}")
        pos += 1
        return t

    def choice(depth):
        if depth > 60:
            raise BadRule("the rule is nested too deeply")
        test = binary(0, depth)
        if peek() != "?":
            return test
        take()
        yes = choice(depth + 1)
        take(":")
        no = choice(depth + 1)
        return lambda n: yes(n) if test(n) else no(n)

    def binary(level, depth):
        if level == len(_LEVELS):
            return unary(depth)
        left = binary(level + 1, depth)
        while peek() in _LEVELS[level]:
            left = join(left, take(), binary(level + 1, depth))
        return left

    def join(a, op, b):
        def divide(x, y):
            if y == 0:
                raise BadRule("the rule divides by zero")
            return x // y

        return {
            "||": lambda n: int(bool(a(n) or b(n))), "&&": lambda n: int(bool(a(n) and b(n))),
            "==": lambda n: int(a(n) == b(n)), "!=": lambda n: int(a(n) != b(n)),
            "<": lambda n: int(a(n) < b(n)), ">": lambda n: int(a(n) > b(n)), "<=": lambda n: int(a(n) <= b(n)), ">=": lambda n: int(a(n) >= b(n)),
            "+": lambda n: a(n) + b(n), "-": lambda n: a(n) - b(n), "*": lambda n: a(n) * b(n),
            "/": lambda n: divide(a(n), b(n)), "%": lambda n: a(n) - b(n) * divide(a(n), b(n)),
        }[op]  # fmt: skip

    def unary(depth):
        t = take()
        if depth > 60:
            raise BadRule("the rule is nested too deeply")
        if t == "!":
            inner = unary(depth + 1)
            return lambda n: int(not inner(n))
        if t == "(":
            inner = choice(depth + 1)
            take(")")
            return inner
        if t == "n":
            return lambda n: n
        if t.isdigit():
            return lambda n, v=int(t): v
        raise BadRule(f"{t!r} can't stand here")

    out = choice(0)
    if peek() is not None:
        raise BadRule(f"{peek()!r} is left over at the end")
    return out


@dataclass
class Rule:
    count: int
    text: str
    pick: object  # number to form
    covers: dict  # form: the numbers from NUMBERS that use it


def from_header(value):
    m = re.search(r"nplurals\s*=\s*(\d+)\s*;\s*plural\s*=\s*([^;]+)", value or "")
    if not m:
        raise BadRule("there is no plural rule in the header" if not value else "the header line isn't complete")
    pick, covers = compile_rule(m[2]), {}
    for n in NUMBERS:
        covers.setdefault(pick(n), []).append(n)
    return Rule(int(m[1]), m[2].strip(), pick, covers)


@cache
def cldr():
    return json.loads((files("pluralfix") / "data/plurals.json").read_text())["supplemental"]


def language(code):
    """The CLDR language for a folder name such as pt_BR or sr_Latn, or None."""
    known = cldr()["plurals-type-cardinal"]
    parts = re.split(r"[-_@.]", code or "")
    if len(parts) > 1 and f"{parts[0].lower()}-{parts[1].upper()}" in known:
        return f"{parts[0].lower()}-{parts[1].upper()}"
    return parts[0].lower() if parts[0].lower() in known else None


def _relations(rule):
    """The conditions for whole numbers: a list of 'or' parts, each a list of (mod, wanted, ranges)."""
    out = []
    for part in rule.split("@")[0].strip().split(" or "):
        keep, possible = [], bool(part.strip())
        for r in filter(None, part.strip().split(" and ")):
            what, mod, op, ranges = re.fullmatch(r"(\w)(?: % (\d+))? (!?=) (.+)", r.strip()).groups()
            ranges = [tuple(int(x) for x in (a.split("..") * 2)[:2]) for a in ranges.strip().split(",")]
            if what in "ni":
                keep.append((int(mod or 0), op == "=", ranges))
            elif any(a <= 0 <= b for a, b in ranges) != (op == "="):
                possible = False  # needs decimals, which a whole number doesn't have
        if possible:
            out.append(keep)
    return out


def _fits(parts, n):
    return any(all(any(a <= (n % mod if mod else n) <= b for a, b in ranges) == wanted for mod, wanted, ranges in p) for p in parts)


@cache
def classes(code):
    """{class: conditions} for whole numbers, 'other' last, without classes that no whole number reaches."""
    every = {k.rsplit("-", 1)[1]: _relations(v) for k, v in cldr()["plurals-type-cardinal"][code].items()}
    used = {next((k for k, p in every.items() if k != "other" and _fits(p, n)), "other") for n in NUMBERS}
    return {k: p for k, p in every.items() if k in used}


@cache
def class_of(code, n):
    return next((k for k, p in classes(code).items() if k != "other" and _fits(p, n)), "other")


def _written(parts):
    def one(mod, wanted, ranges):
        x = f"n%{mod}" if mod else "n"
        bits = [f"{x}=={a}" if a == b else f"{x}>={a} && {x}<={b}" if a else f"{x}<={b}" for a, b in ranges]
        s = " || ".join(f"({b})" if "&&" in b and len(bits) > 1 else b for b in bits)
        if not wanted:
            return f"{x}!={ranges[0][0]}" if len(bits) == 1 and ranges[0][0] == ranges[0][1] else f"!({s})"
        return f"({s})" if len(bits) > 1 else s

    each = [" && ".join(one(*r) for r in p) for p in parts]
    return " || ".join(f"({e})" if "&&" in e and len(each) > 1 else e for e in each)


def header_for(code, short=False):
    """(the header value, [class of each form]). short leaves out a class met only from a million up."""
    some = classes(code)
    if short:
        small = {class_of(code, n) for n in range(1001)}
        some = {k: p for k, p in some.items() if k in small}
    names = [k for k in some if k != "other" or len(some) == 1 or any(class_of(code, n) == "other" for n in NUMBERS)]
    if names[-1] != "other":
        names = [k for k in names if k != "other"]
    text = str(len(names) - 1)
    for i in range(len(names) - 2, -1, -1):
        text = f"{_written(some[names[i]])} ? {i} : {text}"
    return f"nplurals={len(names)}; plural=({text});", names


def differs(rule, code):
    """Numbers whose form belongs mostly to another CLDR class: {number: (its class, the class its form serves)}."""
    out = {}
    serves = {}
    for form, numbers in rule.covers.items():
        tally = {}
        for n in numbers:
            tally[class_of(code, n)] = tally.get(class_of(code, n), 0) + 1
        serves[form] = max(tally, key=tally.get)
    for form, numbers in rule.covers.items():
        for n in numbers:
            if class_of(code, n) != serves[form]:
                out[n] = (class_of(code, n), serves[form])
    return dict(sorted(out.items()))
