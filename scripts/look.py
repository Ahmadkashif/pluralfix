"""Runs the check over every .po file in a source tarball. uv run python scripts/look.py data/full.tgz [KIND]"""

import collections
import json
import re
import sys
import tarfile
from pathlib import Path

from pluralfix.check import check
from pluralfix.rules import language


def po_files(path):
    with tarfile.open(path) as t:
        for m in t:
            if m.isfile() and m.name.endswith(".po") and "/locale/" in m.name and "/test" not in m.name:
                code = re.search(r"/locale/([^/]+)/", m.name)[1]
                if not code.startswith("en"):
                    yield m.name.split("/", 1)[1], code, t.extractfile(m).read().decode()


def save(path, file, key):
    """Counts for the README: what each check lists in the real files, by distinct translated text."""
    from plant import plain

    from pluralfix.check import _style
    from pluralfix.po import read
    from pluralfix.rules import BadRule, from_header

    row = collections.Counter()
    langs = {}
    for _, code, text in po_files(path):
        found, lang, k = check(text, code)
        row["files"] += 1
        row["texts"] += k
        langs.setdefault(code, set())
        row["texts listed by pluralfix"] += len({f.line for f in found if f.level in ("crash", "lost") and f.source})
        for f in found:
            if f.kind == "plural rule":
                langs[code].add(f.level)
        po = read(text)
        try:
            rule = from_header(po.header.get("plural-forms"))
        except BadRule:
            row["files without a rule"] += 1
            continue
        row["texts listed by the plain check"] += sum(plain(e, f, rule) for e in po.entries if "fuzzy" not in e.flags and _style(e) for f, t in e.forms.items() if t and f in rule.covers)
    row["languages"] = len(langs)
    row["languages in CLDR"] = sum(language(c) is not None for c in langs)
    row["languages whose rule differs"] = sum("differs" in v for v in langs.values())
    row["languages that differ only from a million"] = sum(v == {"note"} for v in langs.values())
    f = Path(file)
    f.write_text(json.dumps((json.loads(f.read_text()) if f.exists() else {}) | {key: dict(row)}, indent=1) + "\n")
    print(dict(row))


if __name__ == "__main__":
    if "--save" in sys.argv:
        save(sys.argv[1], *sys.argv[-2:])
        sys.exit()
    tally, looked, n = collections.Counter(), 0, 0
    for name, code, text in po_files(sys.argv[1]):
        found, lang, k = check(text, code)
        looked += k
        n += 1
        if lang is None:
            tally["language not in CLDR"] += 1
        for f in found:
            tally[f.level, f.kind] += 1
            if len(sys.argv) > 2 and sys.argv[2] in (f.kind, f.level, "all"):
                print(name.split("/locale/")[0][-18:], code, f.line, f.level, f.kind, "|", f.text, "|", f.source[:70].replace("\n", "\\n"), "|", f.shown[:90].replace("\n", "\\n"))
    print(n, "files", looked, "texts")
    for k, v in tally.most_common():
        print(v, k)
