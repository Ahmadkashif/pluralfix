# Spec

**User:** a developer or translation manager whose app is translated with gettext `.po` files.

## Acceptance criteria

1. Lists plural forms that serve many numbers but don't show the number, with a number that shows the problem.
2. Names the numbers for which a file's plural rule differs from Unicode CLDR, and prints a rule that agrees with CLDR for every language it covers.
3. Lists lost, misspelled and broken blanks, and says "can stop the program" only when Python would fail.
4. Doesn't list choices that gettext allows, such as "a file" in a form used only for 1.
5. Never runs a file's plural rule as code, and survives broken files.
6. Is compared with a plain check and with Babel on a project not used while building.

## Out of scope

Judging the wording, changing files, formats other than `.po`, and plural rules for decimals.
