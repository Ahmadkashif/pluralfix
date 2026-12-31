# Status

**State:** done.

**Tests:** `uv run pytest` from a clean copy: 49 passed.

**Demo:** `uv run pluralfix demo`, offline, under a second, writes `demo/index.html`.

| Criterion | Evidence |
|---|---|
| 1. Lost numbers | `test_a_form_for_many_numbers_must_show_the_number` |
| 2. CLDR | `test_every_language_gets_a_header_that_follows_cldr`, `test_cldr_classes_agree_with_its_own_examples`, `test_names_the_numbers_that_differ_from_cldr` |
| 3. Blanks | `test_agrees_with_what_python_really_does`, `test_blanks_without_names_keep_their_order`, `test_curly_blanks` |
| 4. Allowed choices | `test_harmless_choices_are_not_listed` |
| 5. Safe reading | `test_refuses_bad_expressions`, `test_dividing_by_zero_is_a_finding_and_not_a_crash`, `test_reads_the_format` |
| 6. Comparison | `scripts/plant.py`, `test_readme_numbers_match_the_results` |

The page was viewed at 1000 and 500 pixels wide.

**Known gaps**

- The changes and the tool have the same author.
- Two wording and severity rules were corrected after the score on Wagtail. The scores were run again and did not change.
- GNU msgfmt was not compared, because it was not installed.
- The name says "fix", but it changes no files. It lists what to fix and prints the right plural rule.
