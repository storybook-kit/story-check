# story-check

Checks a picture book, a comic or a whole series of them against its own rules, and checks whether each picture can follow from the one before it.

A series keeps its rules as data: how old and how big each character is on a date, what is left and right of what, what may only get smaller, what may not appear yet. Each book has a state table with one row for each picture. `story-check` reads both and reports what breaks the story, what distracts, and what is small.

```sh
pip install git+https://github.com/storybook-kit/story-check
story-check -s SERIES bible                      # is the bible itself in order?
story-check -s SERIES run                        # every book and the timeline
story-check -s SERIES run BOOK/EDITION           # one edition of one book
story-check -s SERIES findings BOOK/EDITION      # what is still open
story-check -s SERIES decline BOOK/EDITION ID --by NAME --reason "It is a dream."
```

```
BREAKS THE STORY  page 4.1  [state CANDLE]  candle is 0.55 here and was 0.4 in 3.2
    a reader would believe: It is another one, or it changed by magic.
    repair: Draw candle at 0.4 or smaller.
```

Exit codes: 0 nothing open, 1 something is open, 2 could not run. `--json` prints JSON. The tool needs Python 3.11 and nothing else.

## A series

`tests/fixtures/clean` is a small complete one.

| File | Holds |
|---|---|
| `bible/series.toml` | the name, and whether volumes go by story time, by release or not at all |
| `bible/characters.toml` | each character's stages, with dates, height and look |
| `bible/places.toml` | what lies left and right of what, where a place leads, from when to when |
| `bible/props.toml` | whether a thing may grow or shrink, its size at each station, its states |
| `bible/timeline.toml` | each story's date, season, stages, home and volume; words that may not appear before a date |
| `books/BOOK/book.toml` | which story it is, and where its text is |
| `books/BOOK/EDITION/state.toml` | one row for each picture |

Every rule has an `id`, a `source` and a `date`, and a finding names the rule it breaks. A rule with `may_bend = true` can be broken on purpose: the picture says `bends = { RULE-ID = "why" }`.

In a state table, a change the story explains carries its reason, `because = { nib = "he wades in" }`. A memory or another place at the same moment is `aside = true`. A picture that shows several moments lists them as `[[picture.moment]]`.

A finding stays open until a later run no longer reports it, or somebody declines it with a name and a reason.

[docs/DESIGN.md](docs/DESIGN.md) describes the whole system, including the parts that are not built yet: looking at the pictures, the blind reader, the export gate, picture records and releases.

## License

Copyright (C) 2026 the story-check authors. Licensed under the GNU Affero General Public License, version 3 only (AGPL-3.0-only); see LICENSE.
