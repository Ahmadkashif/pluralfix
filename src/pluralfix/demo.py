import json
import re
from importlib.resources import files

from .check import WORDS, check
from .cli import lines
from .po import read
from .rules import class_of, from_header, header_for, language

DATA = files("pluralfix") / "data"
SHOP = {"ru": "Russian", "pl": "Polish", "fr": "French", "de": "German"}
RIGHT = {"ru": {"one": "Удалить {} файл", "few": "Удалить {} файла", "many": "Удалить {} файлов"}, "pl": {"one": "Usuń {} plik", "few": "Usuń {} pliki", "many": "Usuń {} plików"}}


def sheet(code):
    """What the shop shows for every number from 0 to 120, next to the right text where the two differ."""
    text = (DATA / f"shop/{code}.po").read_text()
    found, _, _ = check(text, code)
    po = read(text)
    rule, e = from_header(po.header["plural-forms"]), po.entries[0]
    rows = []
    for n in range(121):
        shown = re.sub(r"%\(count\)s", str(n), e.forms[rule.pick(n)])
        want = RIGHT.get(code, {}).get(class_of(language(code), n), "").format(n)
        rows.append([rule.pick(n), shown, want if want and want != shown else ""])
    return {"code": code, "name": SHOP[code], "rows": rows, "header": po.header["plural-forms"], "cldr": header_for(language(code), True)[0],
            "found": [{"line": f.line, "level": f.level, "words": WORDS[f.level], "text": f.text, "source": f.source, "shown": f.shown} for f in found if f.level != "note"]}  # fmt: skip


def run(out):
    results = json.loads((DATA / "results.json").read_text())
    for code in SHOP:
        print(f"{SHOP[code]}, made up:")
        found = [f for f in check((DATA / f"shop/{code}.po").read_text(), code)[0] if f.level != "note"]
        print("\n".join(x for f in found for x in lines(f)) or "  nothing found")
    n = results["numbers_wagtail"]
    print(f"\nRecorded, Wagtail's real translations: {n['lost number']} of {n['plural texts']:,} texts with a plural are used for many numbers but don't show the number.")
    page = (DATA / "page.html").read_text()
    data = {"shop": [sheet(c) for c in SHOP], "results": results}
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    print(f"Wrote {out / 'index.html'}")
