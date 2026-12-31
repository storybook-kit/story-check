# story-check

Checks a picture book, a comic or a whole series of them against its own rules, and checks whether each picture can follow from the one before it.

A series keeps its rules as data: how old and how big each character is on a date, what is left and right of what, what may only get smaller, what may not appear yet. Each book has a state table with one row for each picture. `story-check` reads both and reports what breaks the story, what distracts, and what is small.

```sh
pip install git+https://github.com/storybook-kit/story-check
story-check -s SERIES bible                      # is the bible itself in order?
story-check -s SERIES bible --same-as origin/main  # exit 1 when this checkout's bible/ has drifted from the one kept on main
story-check -s SERIES run                        # every book and the timeline
story-check -s SERIES run BOOK/EDITION           # one edition of one book
story-check -s SERIES plan BOOK/EDITION          # which pages an agent has not looked at yet; costs nothing
story-check -s SERIES run BOOK/EDITION --eyes    # let it look at those pages
story-check -s SERIES fresh BOOK/EDITION --eyes  # what people who know nothing think of the pictures
story-check -s SERIES hand BOOK/EDITION --eyes   # is each character one drawing, also beside the other books?
story-check -s SERIES gate BOOK/EDITION          # exit 0 only when the edition may be exported
story-check -s SERIES findings BOOK/EDITION      # what is still open
story-check -s SERIES decide BOOK/EDITION ID --by NAME --repair "Paint the door blue."
story-check -s SERIES decline BOOK/EDITION ID --by NAME --reason "It is a dream."
story-check -s SERIES seen BOOK/EDITION ID --by NAME --what "Blue in version 3."
story-check -s SERIES grade BOOK/EDITION ID DISTRACTS --by NAME --reason "A child would look for the dog."
story-check -s SERIES left BOOK/EDITION          # what is still there, why, and who decided
```

`bible --same-as REF` compares `bible/` with its copy at git REF and names each file that is `changed`, `missing` (at REF only) or `extra` (here only); files ignored by git are not compared. Exit 1 when any differs, 2 with nothing on stdout when git cannot tell (unknown ref, not a repository, no git). With `--json`: `same_as`, `same` and `differ`, a list of `{file, state}`.

```
BREAKS THE STORY  page 4.1  [state CANDLE]  candle is 0.55 here and was 0.4 in 3.2
    a reader would believe: It is another one, or it changed by magic.
    repair: Draw candle at 0.4 or smaller.
```

`run` ends with what nobody looked at: a page without a picture, a figure or place the bible names no approved picture of, a character of whom nobody has checked whether it is the same drawing in the other books (`hand`), a retired edition (`nobody_looked` in the JSON).

Exit codes: 0 nothing open, 1 something is open, 2 could not run. `run` also exits 0 when nothing is open yet and pages are still to be looked at; it says how many (`due` in the JSON). Only `gate` answers whether a book is safe to export. `--json` prints JSON. The tool needs Python 3.11 and nothing else; looking at pictures also needs an agent, and `fresh` needs Pillow to cut figures out.

## Fresh eyes

Whoever knows the plan sees what is meant. A list of facts to tick off passes a picture that holds every fact and still shows an arm no body has. So before anything else counts, `fresh` shows the pictures to viewers who know nothing, and asks each one open question: what do you honestly think of it? What matters is what they are shown:

- each picture alone;
- each animal and person cut out large;
- each animal and person from all its pages, side by side;
- the whole book, in order.

Two viewers get each of these, and none hears of another, of the plan, of a doubt or of an earlier remark. Then their answers are laid side by side. Each viewer also lists, in their own words, what would have to be mended before they would buy the book. The report has four parts, and before them whatever was said about the whole, such as a style without anything of its own:

1. What two or more want mended, one of whom saw the picture or the book whole, **blocks the book**.
2. What two or more want mended who saw only pieces cut out does not block. It is **to be tried once** in a new painting.
3. What two said, or one wants mended, **goes along** with the finished book.
4. How many more there are, each said by one viewer who can live with it (all of them are in `--json`).

The report ends with what nobody could have seen. Every sentence in it is checked against what the viewer said.

**Nobody can close, decline or grade what they said**, and there is no command that asks again about the same picture. Change the picture, and new viewers see it. The same holds for what the `reader` stumbles over.

```sh
story-check fresh --pictures 1.png 2.png --keep looks --eyes            # loose pictures; with --book also as a whole
story-check fresh --pictures p*.png --keep looks --dummy --eyes         # sketches with the real words, before anything is painted
story-check fresh --pictures 10.png 11.png 12.png --keep looks --book --shown "They are three pages in a row; the rest of the book is not here." --eyes
story-check -s SERIES retire BOOK/EDITION --by NAME --reason "It is painted anew."
```

Without `--eyes` it prints what is kept, and costs nothing. `--at-once 3` asks three viewers at a time. A book of 16 pictures with two figures raises about a hundred questions; a dummy raises three. `[edition] dummy = true` in state.toml marks an edition as a dummy. `--shown TEXT` tells whoever sees the whole how the pages lie, or that some are missing, never what they mean; it needs `--book` or `--dummy`, and an edition says it as `shown = "…"` in state.toml. Cutting figures out needs Pillow: `pip install "story-check[fresh] @ git+https://github.com/storybook-kit/story-check"`. With `--json`: `due`, `remarks` (each with `pages`, `what`, `said`, `overall` for what is about the whole, and `verdict`: `blocks`, `try-once`, `goes-along` or `minor`; `null` while something is due), `nobody_looked`, `failed` and `cost_usd`. Exit code 1 when something blocks or is still due.

How this came about: a finished picture book had passed every checker below. Its owner stopped at once at an arm that hung to the knee, at a figure cut in half, and at a tail that grew from a cat's side. On those pictures, and ten others, viewers who saw one picture found the arm and the half figure at once, whatever the wording of the question. The tail was found only when the cat was cut out large, and that the cat was painted in two manners only when it lay beside itself. The blind reader had reported the arm, and somebody who knew the plan had declined it.

Viewers find something in every picture, so an empty list means that something went wrong. They are politer than a buyer.

**The yardstick.** First, everything that two viewers said was to block. They agreed on 56 remarks about three plates of *The Tale of Tom Kitten* (Beatrix Potter, 1907), so that rule would have stopped a classic. The rule above was then tried with new viewers on the same three plates and on six pictures that an owner had rejected. Nothing blocks the classic, and eleven things block the six pictures, the arm to the knee first of all. Not everything was found: this time nobody named the tail. So a single fault in the drawing of a body can slip through, and every report says so: somebody has to look at every page at full size. The rule was made while looking at these pictures and has been tried on few others. A figure less than a third as large as the largest one in its picture is not shown large, because there any brush stroke looks like a fault.

**What a second round shows.** Each changed version goes to two new viewers who hear nothing of the first ones. One comic's dummy had seven things that both readers wanted mended, its next version four, and none of the seven came up again. A picture book's dummy went from eight to five, and one of the eight was left. So count two things from round to round: how many there are, and how many old ones are left. Painted anew as a whole, a page can lose what was right: on three pages in a row the furniture was mended, and the cat became another cat. Look at such a sequence yourself before you ask viewers.

`retire` marks an edition that is replaced: its findings are kept, whatever had been declined is open again, no checker asks about it any more, and it can never be exported. To take it back, delete its `retired.json`.

## One hand

A series needs one drawing of each character, from page to page and from book to book. `fresh` does not see that: asked about one book, nobody can compare it with another, and asked to sort pictures of two books, viewers put any difference down to the light.

So `hand` tells two viewers something false: these pictures of one character were drawn by several illustrators, and the list is lost. Which are whose? Where there are seams, both cut at the same places and say what gave them away. Where one hand drew it, they have to contradict.

```sh
story-check hand --character frog --from-book first a*.png --from-book second b*.png --keep looks --eyes
story-check -s SERIES hand BOOK/EDITION --eyes
```

`one-hand`: both contradict. `seams`: both cut alike (an adjusted Rand index of 0.5 or more); this blocks the export. `unclear`: they cut at different places, or only one does. For an edition, `[edition.figures]` in state.toml names its characters by what `fresh` calls them, such as `frog = "green frog"`; each is then compared with the other editions of the same kind that name it. An edition without that table is not held back, and `run` says that nobody has looked. At most eight pictures of each book are shown. `--at-once 3` asks about three characters at a time. Exit code 1 when a character comes apart or has not been looked at; an `unclear` one is 0, so read the `verdict`. With `--json`: `characters`, each with `due` and `verdict` (`null` while due), then `agree` and `viewers`; `nobody_looked`, `failed`, `cost_usd`.

The measure was tried twice. One puppy, painted for two books by an image model, seven pictures each: both viewers cut exactly between the books. One frog from ten pages of a book drawn in code: both answered that they find no second hand. Two limits belong to every result. Pictures in nearly the same pose are easy to keep alike, so the character has to run, sleep and turn. And a character who grows older between two books is meant to change; compare the same age as well. One hand is not yet a living one: that is for `fresh`.

## The checkers

These compare the pictures with the plan. They help whoever paints, and they can stop a book; that they find nothing accepts none.

| Checker | Compares | Agent |
|---|---|---|
| `state` | each row of the state table with the rows before it | no |
| `series` | the timeline with the stages, homes and volumes; and the views of one home that different books show with each other | no |
| `script` | a story's text with the bible | for reading the text |
| `picture` | what is on a page with the state table and the bible: who, where, facing, sizes measured from boxes, steps counted, sides | yes |
| `likeness`, `setting` | a page with the approved picture of a character's stage, or of a place | yes |
| `lettering` | the writing on a page with the `words` of its rows, and with what each volume prints on its cover, back or last page | yes |
| `count` | every number the words on a page give of things that can be seen ("all ten of her legs", "four chicks") with how many the picture shows; asked only of a book whose text numbers something | yes |
| `retouch` | a mended page with the picture it replaced: whatever changed besides the mend, and whether the mend was done | yes |
| `reader` | the finished pages alone, read by somebody who has not seen the text; then that account with the text | yes |
| `words` | word and balloon limits, reading grade; reading aloud | for reading aloud |
| `rights` | writing painted into the art | yes |

A mend is looked at when the edition names the picture it replaced, in `state.toml`:

```toml
[edition.before]
5 = { file = "before/p005.webp", meant = "two of the crab's legs painted out, so she has ten" }
```

`meant` says what the mend was for; without it every difference is asked for, and a page may then be given as the file alone (`6 = "before/p006.webp"`). The file is found like a page in `[edition.pages]`: from the edition's folder, with `~` for the home folder. Taking a page's entry out of the table (the page was put back as it was, or painted anew) closes what the look found on it. The look is asked again when either picture or `meant` changes, and a finding about a change that a corrected `meant` now names closes once the new look no longer reports it; a picture before that is not on this computer keeps the gate closed.

`count` asks only of pages whose words, as the state table gives them, name a number of two or more; an edition whose table gives no words asks of every page once the book's text names one.

**The agent never sees the state table.** It gets the names and looks of what the bible knows, and neutral questions such as "at which end are the steps highest?". It reports what is drawn, and the program compares. An agent that is told what to find tends to find it.

The agent is the `claude` command, with the model `opus`. For another one, set `STORY_CHECK_AGENT` to a command that reads `{"prompt", "images", "schema", "model", "effort"}` as JSON on stdin and prints `{"answer": ..., "cost_usd": ...}`. Pages are sent to whatever service that agent uses. `claude` runs in a temporary folder that holds copies of the pages it is asked about, and may read only there; your own command sets its own limits. An answer that does not have the asked shape is refused and not kept. Answers are kept in `looks/` with a hash of the question and the pictures, so only what changed is asked again. `run` without `--eyes`, `plan` and every other command cost nothing.

Without an answer nothing passes: a page that has not been looked at since it changed keeps the gate closed, as does an open finding that BREAKS THE STORY, a picture that fresh eyes have not seen, something that two fresh viewers want mended, a character named in `[edition.figures]` that `hand` has not looked at or in which two viewers find the same seams, or a retired edition.

### How well it sees

On a finished 16-page comic with nine known story breaks, the picture checker found all nine and called nothing else BREAKS THE STORY. Three things limit what that proves:

- The state table had been written after the faults were known, and a few of its questions were shaped by them.
- How size differences are graded was adjusted after the first run on that same comic.
- The blind reader, which had no such help, saw eight of the nine and called three of them BREAKS THE STORY. So the table is worth its work, and the reader catches what nobody thought to put in it.

An agent does not say the same thing twice. Its small remarks differ from run to run, the plain faults do not. Read DISTRACTS and SMALL as a careful person's opinion. What comes from comparing with the plan can be declined with a reason; what the reader stumbled over cannot. `run --eyes --again` gives you a second reading of what has not changed; it adds to the findings and closes none.

Measured sizes are read from boxes drawn by eye, good to about a quarter. They are only taken where a thing and its ruler are whole and equally far away.

## A series

`tests/fixtures/clean` is a small complete one.

| File | Holds |
|---|---|
| `bible/series.toml` | the name, and whether volumes go by story time, by release or not at all; `[[volumes.print]]` says what every book of a volume prints: `page`, `text` with `{number}` and `{title}`, and `kind` when it holds for one kind of edition |
| `bible/characters.toml` | each character's stages, with dates, look, and size against one ruler: `height` standing and `sitting`; two who share a floor line, standing or sitting, are measured against each other |
| `bible/places.toml` | what lies left and right of what, where a place leads, its parts with color and count, questions to ask of every picture of that place |
| `bible/props.toml` | whether a thing may grow or shrink, its size at each station, its states |
| `bible/questions.toml` | questions with their options and the expected answers, each written once and asked only where a picture's row, a prop or a part of a place names it: `questions = ["ID"]` |
| `bible/timeline.toml` | each story's date, season, stages, home and volume; words that may not appear before a date |
| `books/BOOK/book.toml` | which story it is, and where its text is |
| `books/BOOK/EDITION/state.toml` | one row for each picture; `[edition.pages]` names the finished pages, in the order in which a reader turns them |

Every rule has an `id`, a `source` and a `date`, and a finding names the rule it breaks. A rule may also stand in a section of its own in any of these bible files, such as `[passing]` in `style.toml`. A rule with `may_bend = true` can be broken on purpose: the picture says `bends = { RULE-ID = "why" }`.

In a state table, a change the story explains carries its reason, `because = { nib = "he wades in" }`. A memory or another place at the same moment is `aside = true`. A picture that shows several moments lists them as `[[picture.moment]]`.

A finding stays open until a later run no longer reports it, or somebody declines it with a name and a reason; a finding of the `reader` cannot be declined, graded or marked as seen. One that an agent saw also needs a changed picture or table: looking twice and missing it once is no repair. `decide` writes down which repair will be made, and keeps the finding open until it is seen. `seen` closes one whose repair a person saw; a run that still reports the fault opens it again. If it had been declined, who declined it and why is kept with it.

`findings.json` holds these decisions (declined, decided, graded, seen), and no run can make them again: keep it under version control.

### Grades, and what is left alone

- **BREAKS THE STORY**: a reader follows a wrong story, or none.
- **DISTRACTS**: a reader stops and wonders, or a child who follows, counts or looks for somebody or something would ask about it.
- **SMALL**: only a second look finds it, and no child would ask.

That the book's own notes allow something does not make it small. If the notes say "the duck may be missing" and a child would ask where the duck is, it DISTRACTS, and the reason says: the notes allow this; the notes should change. `grade` gives a finding the grade a person decided on, and later runs keep it.

A `run` on a book or an edition ends with **Left alone**: one line for each finding that is open or was declined, with the reason and who decided. It covers the book's text and that edition, or all editions when only the book is named; a run on the whole series prints no such list. `left` prints the list by itself, to hand over with a finished book. With `--json` both give it as `left`, each record with its `book` and `edition` (empty for the text).

When the wording of the grades changes, answers a reader gave before still count, with the grades of that time. `run` names them (`worded_before` in the JSON); `run --eyes --again --checker reader` asks again.

In `characters.toml` and `places.toml`, `approved = "sheets/nib.png"` names the picture that `likeness` and `setting` compare with, one for all editions or one for each kind (`approved = { comic = "…", storybook = "…" }`). `in_use` does the same for a sheet that pages were made from and that nobody has approved by itself. Places with the same `home` are views of one home, and what one book says of a door must hold in the next: a landmark with `joins = ["yard", "kitchen"]` opens nowhere else, unless a view only sees it from afar (`far = true`).

A prop with `needs_reason = true` changes its `state` only where the row says why.

## Records and releases

`record` writes a JSON file for each version of a page: its place in the story world, what it shows, how it was made (`--made FILE` from the painter), and how it was checked. `find` searches them: `--has blue-door`, `--stage nib:small`, `--sheet FILE`, or `--stale` for pictures made from a sheet that has been replaced. The painter's file names its `references` and `sheets` from the series' folder.

```sh
story-check -s SERIES record BOOK/EDITION --made made.json
story-check -s SERIES find --has blue-door --stage nib:small
story-check -s SERIES release record BOOK/EDITION --kind first --channel shop --date 2026-01-10 --approved-by Ann --note "The first edition." --why "It is ready."
story-check -s SERIES release preview BOOK/EDITION --date 2026-01-02 --seen-by Ann --note "The proof." --why "It was shown before it could be bought."
story-check -s SERIES release copy BOOK/PRODUCT --preview 1 --at "https://drive.example/proof" --date 2026-01-02
story-check -s SERIES release case BOOK/EDITION --out case.html
story-check -s SERIES release list BOOK/PRODUCT          # and check
story-check -s SERIES release compare BOOK/PRODUCT --old 1 --new 2
story-check -s SERIES release access BOOK/PRODUCT --bought 1
story-check -s SERIES release history BOOK --out HISTORY.md
story-check -s SERIES release agree BOOK/PRODUCT shop/1.json shop/2.json
```

A product is what a buyer buys: `[edition] product` in state.toml, or the edition's kind. File names are kept from the series' folder where the file lies in it, so a release can be checked on another computer.

`release record` writes down what was published: number, date, channel, the hash of every page and file, who approved it, what changed for a buyer and why. It is refused while the gate is closed; `--past` records a book that is out already, together with the gate's reasons. A release is never rewritten. `release preview` keeps in the same way what somebody was shown before it could be bought: it has its own numbers, needs no open gate, and no buyer's rights hang on it; the first release is compared with the last preview. `release list` shows both, and `release check` says whether each one can still be made again; `release compare` lists the pages that differ and names the pictures whose balloons, captions or sounds changed, as `release case` does (for a release recorded before the words were kept, both say that it is not known), and `release case` puts changed pages side by side for the owner, who decides whether it is a correction or a new edition. `release access` says which releases the buyer of one may open, by the rule in `series.toml` (`[releases] access = "later-free"` or `"bought-only"`).

A record holds hashes, not the files. `--copy PLACE` on `record` and `preview`, or `release copy` later, writes down where the files are kept outside this computer. `--holds` says which: `pages`, `files` (the published ones), `all`, or `other` for art the record does not list, with a `--note`. `release check` exits 1 while the pages or the files of a release or preview have no such place, also for those recorded before this existed; in JSON they are under `no_copy` and `previews_no_copy`, apart from files that are gone or changed. The tool cannot look at a place: it keeps what it is told. It refuses a path on the disk the book is on, and cannot tell when two disks are in one computer. Write a name or an address, never a link that lets its reader in: the note lies in plain text beside the record.

`release history` puts every release and preview of a book on one page in plain words, the newest first: what changed for a reader, why, which pages, who approved or saw it, the files' sums and where they are kept (with more than four files, how many there are; `--json` lists each with its sum). One whose files have no copy written down says NOT FINISHED. The page is made from the records, so make it again after each one. With `--json`: `title`, `products` (for each product one list, newest first, of the records with `copies` and `no_copy`; `kind` is `preview` for a preview) and `out`, the file written.

`release agree` compares the records with those a shop or printer tool keeps of its own: JSON files with `files`, each with a `sha256`, given oldest first. It exits 1 when one of them names files that no release or preview has, or when the last one names those of an older release than the newest here. With `--json`: `agree`, and `problems` with `file`, `kind` (`unknown-files` or `older-than-newest`) and `says`.

[docs/DESIGN.md](docs/DESIGN.md) explains why it is built this way, and what it leaves out.

## License

Copyright (C) 2026 the story-check authors. Licensed under the GNU Affero General Public License, version 3 only (AGPL-3.0-only); see LICENSE.
