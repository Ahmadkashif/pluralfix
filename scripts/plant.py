"""Plants one mistake, or one harmless change, in real translations and compares three checks.

uv run python scripts/plant.py data/full.tgz [--save FILE KEY]
"""

import collections
import copy
import json
import random
import re
import sys
from pathlib import Path

from babel.messages.catalog import Catalog
from look import po_files

from pluralfix.check import _number_blanks, _style, blanks, braces, percent
from pluralfix.po import read
from pluralfix.rules import BadRule, from_header, language

EACH = 150


def plain(entry, form, rule):
    """The strongest simple check: exactly the same blanks as the source, or as the singular in a form for one number."""
    find = lambda s: collections.Counter((b[0], b[1]) for b in (percent(s)[0] if _style(entry) == "percent" else braces(s)))  # noqa: E731
    got = find(entry.forms[form])
    if got == find(entry.plural if entry.plural is not None else entry.source):
        return False
    return not (entry.plural is not None and len(rule.covers.get(form, [])) == 1 and got == find(entry.source))


def babel(entry, code, rule):
    """Babel's own checkers, as run by `pybabel compile`."""
    c = Catalog(locale=None)
    c._num_plurals, c._plural_expr = rule.count, "n"
    ids = (entry.source, entry.plural) if entry.plural is not None else entry.source
    forms = tuple(entry.forms.get(i, "") for i in range(rule.count)) if entry.plural is not None else entry.forms[0]
    m = c.add(ids, forms, flags=entry.flags)
    return any(True for _ in m.check(c))


def ours(entry, form, rule):
    return any(f.level in ("crash", "lost") for f in blanks(entry, form, rule))


def named(text):
    return [m[0] for m in re.finditer(r"%\(\w+\)[a-z]|(?<!\{)\{\w+\}(?!\})", text)]


def slip(name, r):
    i = r.randrange(len(name))
    way = r.randrange(3)
    return name[:i] + name[i + 1 :] if way == 0 and len(name) > 1 else name[:i] + r.choice("aeinorst") + name[i + 1 :] if way == 1 else name + r.choice("sen")


def mistakes(e, form, rule, r):
    text = e.forms[form]
    names, style, covers = named(text), _style(e), rule.covers.get(form, [])
    if not names:
        return
    b = r.choice(names)
    word = re.search(r"\w+", b)[0]
    yield "a slip in a blank's name", text.replace(b, b.replace(word, slip(word, r)), 1)
    if style == "percent":
        yield "the letter after a blank left out", text.replace(b, b[:-1], 1)
        yield "a space inside a blank", text.replace(b, b.replace("%(", "% ("), 1)
    else:
        yield "a bracket of a blank left out", text.replace(b, b[:-1], 1)
    number = _number_blanks(e, (lambda s: percent(s)[0]) if style == "percent" else braces) if e.plural is not None else set()
    if word not in number and covers != [0] and text.count(b) == 1:
        yield "a name left out", text.replace(b, "", 1)
    if word in number and len(covers) > 2 and text.count(b) == 1:
        yield "the number written as 1 in a form for many numbers", text.replace(b, "1", 1)


def harmless(e, form, rule, r):
    text, covers = e.forms[form], rule.covers.get(form, [])
    names = list(dict.fromkeys(named(text)))
    style = _style(e)
    if len(names) > 1:
        a, b = names[:2]
        yield "two blanks swapped", text.replace(a, "\0").replace(b, a).replace("\0", b)
    d = [x for x in names if x.startswith("%") and x.endswith("d")]
    if d:
        yield "a number blank written as text", text.replace(d[0], d[0][:-1] + "s")
    if e.plural is not None and len(covers) == 1:
        number = _number_blanks(e, (lambda s: percent(s)[0]) if style == "percent" else braces)
        b = next((x for x in names if re.search(r"\w+", x)[0] in number), None)
        if b and text.count(b) == 1:
            yield "the number as a word in a form for one number", text.replace(b, "x", 1)
    if names:
        yield "a blank used twice", text + " " + names[0]


def score(path, seed=0):
    r = random.Random(seed)
    pools = collections.defaultdict(list)
    for _, code, text in po_files(path):
        po = read(text)
        try:
            rule = from_header(po.header.get("plural-forms"))
        except BadRule:
            continue
        for e in po.entries:
            if "fuzzy" in e.flags or not all(e.forms.values()) or not _style(e) or (e.plural is not None and len(e.forms) != rule.count):
                continue
            for form in e.forms:
                if form not in rule.covers or plain(e, form, rule) or ours(e, form, rule):
                    continue  # begin only from texts that both checks accept
                for harm, some in (("mistake", mistakes), ("harmless", harmless)):
                    for kind, new in some(e, form, rule, r):
                        if new != e.forms[form]:
                            pools[harm, kind].append((e, form, rule, new, code))
    out = {}
    for (harm, kind), pool in sorted(pools.items()):
        by = collections.defaultdict(list)
        for x in pool:
            by[x[4]].append(x)
        codes, some = sorted(by), []
        while len(some) < min(EACH, len(pool)):  # languages take turns
            for c in codes:
                if by[c]:
                    some.append(by[c].pop(r.randrange(len(by[c]))))
        row = collections.Counter(cases=0)
        for e, form, rule, new, code in some[:EACH]:
            e = copy.copy(e)
            e.forms = {**e.forms, form: new}
            row.update({"cases": 1, "pluralfix": ours(e, form, rule), "plain": plain(e, form, rule), "babel": babel(e, code, rule)})
        out[f"{harm}: {kind}"] = {k: int(v) for k, v in row.items()}
    for harm in ("mistake", "harmless"):
        out[harm] = dict(sum((collections.Counter(v) for k, v in out.items() if k.startswith(harm + ":")), collections.Counter()))
    return out


if __name__ == "__main__":
    out = score(sys.argv[1])
    for k, v in out.items():
        print(f"{k:<62}{v['cases']:>6}  " + "  ".join(f"{x} {v.get(x, 0) / v['cases']:.1%}" for x in ("pluralfix", "plain", "babel")))
    if "--save" in sys.argv:
        f, key = Path(sys.argv[-2]), sys.argv[-1]
        f.write_text(json.dumps((json.loads(f.read_text()) if f.exists() else {}) | {key: out}, indent=1) + "\n")
