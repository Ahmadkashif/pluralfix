import argparse
import sys
from pathlib import Path

from .check import WORDS, check
from .rules import header_for, language


def files(paths):
    for p in map(Path, paths):
        yield from sorted(p.rglob("*.po")) if p.is_dir() else [p]


def code_of(path):
    """The language from a path such as locale/pt_BR/LC_MESSAGES/django.po or from the file's own name."""
    parts = path.resolve().parts
    if "LC_MESSAGES" in parts:
        return parts[parts.index("LC_MESSAGES") - 1]
    return path.stem if language(path.stem) else None


def lines(f):
    out = [f"  line {f.line}: {f.text}"]
    if f.source:
        out.append(f"      {f.source.strip()!r} -> {f.shown.strip()!r}")
    return out


def main(argv=None):
    top = argparse.ArgumentParser(prog="pluralfix", description="Find translations that will use the wrong plural form or lose a name or a number.")
    sub = top.add_subparsers(dest="do", required=True)
    s = sub.add_parser("check", help="check .po files, or every .po file in a folder")
    s.add_argument("path", nargs="+")
    s.add_argument("--lang", help="the language, when neither the path nor the file says it")
    s.add_argument("--all", action="store_true", help="also list notes, such as differences only from a million up")
    s = sub.add_parser("rule", help="print the header line that follows CLDR for a language")
    s.add_argument("lang")
    s.add_argument("--short", action="store_true", help="leave out a form that is needed only from a million up")
    s = sub.add_parser("demo", help="check a made-up shop and write a page")
    s.add_argument("--out", type=Path, default=Path("demo"))
    a = top.parse_args(argv)
    if a.do == "demo":
        from .demo import run

        run(a.out)
        return 0
    if a.do == "rule":
        code = language(a.lang)
        if not code:
            print(f"CLDR has no plural rule for {a.lang!r}.", file=sys.stderr)
            return 2
        header, names = header_for(code, a.short)
        print(f'"Plural-Forms: {header}\\n"')
        print("Forms: " + ", ".join(f"{i} is {n!r}" for i, n in enumerate(names)))
        return 0
    bad = seen = texts = 0
    tally = {}
    for path in files(a.path):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"Can't read {path}: {e}", file=sys.stderr)
            bad = 2
            continue
        found, code, n = check(text, a.lang or code_of(path))
        seen, texts = seen + 1, texts + n
        for f in found:
            tally[f.level] = tally.get(f.level, 0) + 1
        shown = [f for f in found if f.level != "note" or a.all]
        if shown or code is None:
            print(f"{path}" + ("" if code else "  (language unknown to CLDR, so its plural rule wasn't compared)"))
        for level in WORDS:
            some = [f for f in shown if f.level == level]
            if some:
                print(f" {WORDS[level]}:")
                print("\n".join(x for f in some for x in lines(f)))
    if not seen:
        print("No .po files found.", file=sys.stderr)
        return 2
    print(f"{seen:,} file{'s' * (seen != 1)}, {texts:,} translated texts. Findings: " + ", ".join(f"{v} {tally.get(k, 0)}" for k, v in WORDS.items() if k != "note" or a.all) + ".")
    return bad or int(bool(tally.get("crash") or tally.get("lost")))
