# pluralfix

Languages count in different ways: in Russian, 21 takes the same word form as 1, so a translation that says "Delete 1 file" is also shown for 21 files. pluralfix reads gettext translation files (`.po`) and lists the exact numbers that get a wrong text, plus names and numbers that a translation lost or broke.

![The demo page](demo/screenshot.png)

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12.

```sh
uv run pluralfix demo                 # writes demo/index.html
uv run pluralfix check locale/        # every .po file below a folder
uv run pluralfix rule pl              # the header line that follows Unicode's rule
```

```
 shows the wrong text:
  line 11: This form is used for 1, 21, 31, 41 and more, but it doesn't show the number.
      'Delete 1 file' -> 'Удалить 1 файл'
```

`check` ends with 1 when a text can stop the program or shows something wrong, so it can guard a build. It never changes your files. For a plural rule it prints the right line, and texts are left to a translator.

## What it lists

- **Can stop the program:** a blank such as `%(name)s` that is misspelled, unfinished or of another type, or a plural rule that asks for a form the file doesn't have.
- **Shows the wrong text:** a name that is missing, an empty plural form, or a form used for many numbers that doesn't show the number.
- **Differs from CLDR:** numbers that the file's plural rule puts elsewhere than [Unicode's language data](https://cldr.unicode.org/) does. This can be a choice, so it is not called wrong.
- **Notes**, with `--all`: for example a French form for 0 and 1 that says "one hour".

## How it works

It works out which form each number from 0 to 1,000 gets, and a few numbers from a million up, both by the file's own rule and by CLDR. So it knows that a German form for 1 may say "a file", while a Russian one may not. The rule is read by a small parser and never run as code. No language model is used, and the tool has no dependencies.

## Results

**In real software.** I built it on Django's translations, then ran it on those of Wagtail, a website editor.

- In Wagtail, 112 of 2,455 translated texts with a plural serve many numbers but don't show the number. 69 of them write the digit 1. They are in 9 languages. I checked one case in Wagtail's source: the title for deleting images passes any count, so 21 images in Russian would say 1.
- Django has none of these. It has 5 other texts to fix, such as a Swedish `%(months)s` where the program fills in `%(month)s`.
- In Django, 14 of 94 languages have a plural rule that differs from CLDR for some number up to 1,000. In Wagtail it is 9 of 58.

**Against other checks.** I put one change at a time into real Wagtail texts.

| Share listed | Cases | Babel's check | Plain check | pluralfix |
|---|---|---|---|---|
| Mistakes | 875 | 19.0% | 99.5% | 99.9% |
| Harmless changes | 600 | 25.2% | 74.7% | 0.0% |

The plain check asks for exactly the same blanks as in the source. It finds mistakes just as well, so the gain is in fewer false alarms. On the untouched files it lists 196 texts in Wagtail and 86 in Django, and pluralfix lists 112 and 5.

## Limits

- **I wrote both the changes and the tool**, so real mistakes may be harder. The four kinds of harmless change were chosen because gettext allows them.
- GNU `msgfmt --check` is the usual tool for this and is not in the comparison, because it was not installed on the machine I used.
- It can't tell whether a word is right, only which numbers it is used for. It doesn't know if a program ever shows a number such as 21.
- "Doesn't show the number" includes texts that name no number at all, which may be fine.
- Only `.po` files are read, with `%` and `{}` blanks. CLDR rules for decimals are left out, because gettext counts whole numbers.

## Tests

```sh
uv run pytest
uv run python scripts/plant.py TARBALL     # the comparison
uv run python scripts/look.py TARBALL all  # every finding in a source download
```

## Data

CLDR's plural rules are included under the Unicode License. No Django or Wagtail text is. See [DATA_LICENSES.md](DATA_LICENSES.md). The shop in the demo is made up. The code is MIT.
