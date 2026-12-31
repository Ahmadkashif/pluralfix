# Data sources

| Data | Use | Fetched | In this repo |
|---|---|---|---|
| [Unicode CLDR 49, `plurals.json`](https://github.com/unicode-org/cldr-json) | The plural rules | 2026-12-31, one file | Yes, unchanged, in `src/pluralfix/data/`, with `CLDR-LICENSE` |
| [Django](https://github.com/django/django), `.po` files | Building and trying out | 2026-12-31, one source download | No |
| [Wagtail](https://github.com/wagtail/wagtail), `.po` files | The final comparison | 2026-12-31, one source download | No |

## Licences, quoted

- CLDR, https://www.unicode.org/license.txt, "UNICODE LICENSE V3": "Permission is hereby granted, free of charge, to any person obtaining a copy of data files"
- Django, file `LICENSE`, BSD 3-clause: "Redistribution and use in source and binary forms, with or without modification, are permitted"
- Wagtail, file `LICENSE`, BSD 3-clause: "Redistribution and use in source and binary forms, with or without modification, are permitted"

Only counts from Django and Wagtail are in the repo, in `src/pluralfix/data/results.json`. The headers of `.po` files name translators. The tool drops those lines, and none are kept or shown.

The shop in the demo (`src/pluralfix/data/shop/`) and its translations are made up.
