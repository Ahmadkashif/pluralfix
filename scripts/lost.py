"""Counts forms that are used for many numbers and don't show the number. uv run python scripts/lost.py TARBALL [--save FILE KEY]"""

import collections
import json
import re
import sys
from pathlib import Path

from look import po_files

from pluralfix.check import check
from pluralfix.po import read

row, langs, messages = collections.Counter(), collections.defaultdict(set), set()
for name, code, text in po_files(sys.argv[1]):
    found = [f for f in check(text, code)[0] if f.kind == "lost number"]
    with_plural = sum(e.plural is not None and any(e.forms.values()) and "fuzzy" not in e.flags for e in read(text).entries)
    row["plural texts"] += with_plural
    for f in found:
        row["lost number"] += 1
        row["and write the digit 1"] += bool(re.search(r"(?<!\d)1(?!\d)", f.shown))
        langs[code].add((name, f.line))
        messages.add(f.source)
row["languages"], row["source texts"] = len(langs), len(messages)
print(dict(row), {k: len(v) for k, v in sorted(langs.items(), key=lambda x: -len(x[1]))})
if "--save" in sys.argv:
    f = Path(sys.argv[-2])
    f.write_text(json.dumps((json.loads(f.read_text()) if f.exists() else {}) | {sys.argv[-1]: dict(row) | {"by language": {k: len(v) for k, v in sorted(langs.items())}}}, indent=1) + "\n")
