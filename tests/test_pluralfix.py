import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from pluralfix.check import check, percent
from pluralfix.cli import main
from pluralfix.po import read
from pluralfix.rules import NUMBERS, BadRule, cldr, class_of, compile_rule, differs, from_header, header_for, language

ROOT = Path(__file__).parents[1]
DATA = ROOT / "src/pluralfix/data"
RU = "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<12 || n%100>14) ? 1 : 2);"
EN = "nplurals=2; plural=(n != 1);"


def po(rule, body, lang="xx"):
    return f'msgid ""\nmsgstr ""\n"Language: {lang}\\n"\n"Last-Translator: Some Person <a@example.org>\\n"\n"Plural-Forms: {rule}\\n"\n\n{body}\n'


def one(source, shown, flag="python-format"):
    return f"#, {flag}\nmsgid {json.dumps(source)}\nmsgstr {json.dumps(shown, ensure_ascii=False)}\n"


def many(source, plural, *forms, flag="python-format"):
    return f"#, {flag}\nmsgid {json.dumps(source)}\nmsgid_plural {json.dumps(plural)}\n" + "".join(f"msgstr[{i}] {json.dumps(f, ensure_ascii=False)}\n" for i, f in enumerate(forms))


def kinds(text, code=None):
    return [(f.level, f.kind) for f in check(text, code)[0] if f.level != "note"]


# rules


def test_every_language_gets_a_header_that_follows_cldr():
    for code in cldr()["plurals-type-cardinal"]:
        header, names = header_for(code)
        rule = from_header(header)
        assert rule.count == len(names)
        assert all(names[rule.pick(n)] == class_of(code, n) for n in NUMBERS), code
        assert differs(rule, code) == {}


def test_cldr_classes_agree_with_its_own_examples():
    """CLDR lists sample numbers with every rule. Whole ones must land in the class they are listed under."""
    checked = 0
    for code, rules in cldr()["plurals-type-cardinal"].items():
        for k, v in rules.items():
            m = re.search(r"@integer ([^@]*)", v)
            for piece in re.split(r",\s*", m[1].strip()) if m else ():
                if re.fullmatch(r"\d+(~\d+)?", piece):
                    a, b = (piece.split("~") * 2)[:2]
                    for n in range(int(a), int(b) + 1):
                        assert class_of(code, n) == k.rsplit("-", 1)[1], (code, n)
                        checked += 1
    assert checked > 3000


@pytest.mark.parametrize("text, n, want", [("n != 1", 0, 1), ("n==1 ? 0 : n==2 ? 1 : 2", 2, 1), ("!(n%10) || n>5 && n<7", 6, 1), ("(n+1)*2-3/2", 4, 9), ("n==0 ? 1 ? 5 : 6 : 7", 0, 5)])
def test_reads_c_expressions(text, n, want):
    assert compile_rule(text)(n) == want


@pytest.mark.parametrize("text", ["", "n ==", "__import__('os')", "n n", "(n", "n ? 1", "x", "n; n", "(" * 500 + "n" + ")" * 500, "!" * 5000 + "n"])
def test_refuses_bad_expressions(text):
    with pytest.raises(BadRule):
        compile_rule(text)


def test_dividing_by_zero_is_a_finding_and_not_a_crash():
    assert ("crash", "no plural rule") in kinds(po("nplurals=2; plural=(1/n);", ""))


def test_names_the_numbers_that_differ_from_cldr():
    assert list(differs(from_header(EN), "ru"))[:5] == [2, 3, 4, 21, 22]
    assert list(differs(from_header(EN), "hi")) == [0]
    assert min(differs(from_header("nplurals=2; plural=(n > 1);"), "fr")) == 1_000_000
    assert differs(from_header("nplurals=4; plural=(n==1 ? 0 : n==5 ? 1 : n==6 ? 2 : 3);"), "de") == {}  # more forms than needed do no harm


def test_rule_that_asks_for_a_form_the_file_lacks():
    f = check(po("nplurals=2; plural=(n==1 ? 0 : n==2 ? 1 : 2);", ""), "de")[0]
    assert f[0].kind == "rule out of range" and f[0].number == 0


def test_language_names():
    assert [language(x) for x in ("pt_BR", "pt_PT", "sr_Latn", "sr@latin", "zh_Hans", "xx", None)] == ["pt", "pt-PT", "sr", "sr", "zh", None, None]


# texts


def test_a_form_for_many_numbers_must_show_the_number():
    bad = many("Delete 1 file", "Delete %(count)s files", "Удалить 1 файл", "Удалить %(count)s файла", "Удалить %(count)s файлов")
    found = [f for f in check(po(RU, bad), "ru")[0]]
    assert [(f.kind, f.number) for f in found] == [("lost number", 21)]


@pytest.mark.parametrize(
    "rule, entry",
    [
        (EN, many("Delete 1 file", "Delete %(count)s files", "Eine Datei löschen", "%(count)s Dateien löschen")),
        (EN, many("%(n)d file in %(where)s", "%(n)d files in %(where)s", "Eine Datei in %(where)s", "In %(where)s: %(n)s Dateien")),
        (EN, one("%(a)s of %(b)s", "%(b)s, %(a)s, %(b)s")),
        (EN, one("100% sure", "100% de certeza", flag="x")),
        (EN, one("%d%% done", "%d%% fertig")),
        (EN, one("Hello {name}", "Hallo {name}", flag="python-brace-format")),
        ("nplurals=1; plural=0;", many("%d file", "%d files", "%d ファイル")),
    ],
)
def test_harmless_choices_are_not_listed(rule, entry):
    assert kinds(po(rule, entry)) == []


@pytest.mark.parametrize("shown", ["Hola %(nombre)s", "Hola %(name)", "Hola %(name", "Hola % (name)s", "Hola %(name)d", "Hola %(name)s 100%", "Hola %s %(name)s", "Hola %(name) s", "Hola %(name) día", "Hola", "Hola %(name).s", "Hola %(names)s"])
def test_agrees_with_what_python_really_does(shown):
    """'crash' is only said when Python itself fails, and every changed result is listed."""
    found = [f for f in check(po(EN, one("Hello %(name)s", shown)))[0]]
    try:
        result = shown % {"name": "Ana"}
    except (KeyError, TypeError, ValueError):
        assert {f.level for f in found} >= {"crash"}
    else:
        assert "crash" not in {f.level for f in found}
        assert bool(found) == ("Ana" not in result or "'Ana'" in result)


def test_blanks_without_names_keep_their_order():
    assert kinds(po(EN, one("%s has %d files", "%d Dateien hat %s"))) == [("crash", "blanks without names")]
    assert kinds(po(EN, one("%s has %d files", "%s hat %d Dateien"))) == []


def test_curly_blanks():
    assert kinds(po(EN, one("Hi {name}", "Hallo {nmae}", flag="python-brace-format"))) == [("crash", "unknown blank")]
    assert kinds(po(EN, one("Hi {name}", "Hallo {name", flag="python-brace-format"))) == [("crash", "broken blank")]


def test_empty_form_is_listed_but_untranslated_and_fuzzy_texts_are_not():
    assert kinds(po(EN, many("%d file", "%d files", "%d Datei", ""))) == [("lost", "missing form")]
    assert kinds(po(EN, many("%d file", "%d files", "", ""))) == []
    assert kinds(po(EN, one("Hi %(name)s", "Hallo", flag="fuzzy, python-format"))) == []


# files


def test_reads_the_format():
    text = po(EN, '#~ msgid "old"\n#~ msgstr "alt"\n\n#: a.py:3\nmsgctxt "menu"\nmsgid ""\n"Open "\n"\\"it\\"\\n"\nmsgstr "Auf\\tmachen"\n')
    f = read(text)
    assert [(e.context, e.source, e.forms) for e in f.entries] == [("menu", 'Open "it"\n', {0: "Auf\tmachen"})]
    assert f.problems == [] and "Some Person" not in repr(f)
    assert read("rubbish\n").problems and read("").entries == []


def test_command(tmp_path, capsys):
    d = tmp_path / "locale/ru/LC_MESSAGES"
    d.mkdir(parents=True)
    (d / "django.po").write_text(po(RU, one("Hi %(name)s", "Привет, %(имя)s"), lang=""))
    assert main(["check", str(tmp_path)]) == 1
    assert "'%(имя)s'" in capsys.readouterr().out
    (d / "django.po").write_text(po(RU, one("Hi %(name)s", "Привет, %(name)s"), lang=""))
    assert main(["check", str(tmp_path)]) == 0
    assert main(["check", str(tmp_path / "none")]) == 2
    assert main(["rule", "xx"]) == 2
    assert main(["rule", "fr", "--short"]) == 0
    assert "nplurals=2; plural=(n<=1 ? 0 : 1);" in capsys.readouterr().out


def test_percent_finds_pieces():
    assert percent("%(a)s %d %% %")[0] == [("a", "s", "%(a)s"), ("", "d", "%d")]


def test_demo_page_is_self_contained(tmp_path):
    p = subprocess.run([sys.executable, "-c", f"from pluralfix.cli import main; main(['demo','--out',{str(tmp_path)!r}])"], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    page = (tmp_path / "index.html").read_text()
    assert not re.search(r"https?://|src=|@import|url\(", page) and "made up" in page


def test_readme_numbers_match_the_results():
    readme = (ROOT / "README.md").read_text()
    r = json.loads((DATA / "results.json").read_text())
    for group in ("mistake", "harmless"):
        v = r["planted_wagtail"][group]
        for who in ("babel", "plain", "pluralfix"):
            assert f"{v.get(who, 0) / v['cases']:.1%}" in readme
    n = r["numbers_wagtail"]
    for x in (n["lost number"], n["and write the digit 1"], n["plural texts"], r["wagtail"]["texts listed by the plain check"], r["django"]["texts listed by the plain check"]):
        assert f"{x:,}" in readme
