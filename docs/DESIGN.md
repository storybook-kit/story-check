# story-check: the design

A series keeps its rules as data (the bible). A command checks a book against them and keeps the findings. The tool is general and public; a bible stays in the repository of its series.

## The bible

TOML files, because people can read and edit them and Python reads them without a library. Records that the tool writes are JSON.

```
bible/series.toml       name, volumes and what they print, which checkers apply
bible/characters.toml   looks by stage, approved pictures, sizes, what never changes, what they know and would never do
bible/places.toml       order from left to right, objects, counts (steps), seen from outside and inside, from when to when
bible/props.toml        size and state, and which way they may change
bible/timeline.toml     each story's date, stage, home, season, volume; what may not appear before when
bible/style.toml        each edition's line, color, lettering limits
bible/facts.toml        what is true, who said it, what is made up
books/<id>/story.md     the approved text
books/<id>/<edition>/state.toml       one row for each picture
books/<id>/<edition>/pictures/*.json  one record for each picture
books/<id>/<edition>/findings.json, looks/, pictures/
books/<id>/releases/<product>/<n>.json
```

Every rule has `id`, `source` and `date`. `source = "owner"` wins over every other source; among owner rules the latest date wins. A rule can say that it may be broken on purpose (`may_bend = true`, for "either is fine"); the picture then keeps the reason. When a rule changes, the pages that were checked against its old text are due again.

An invented example, filled:

```toml
# characters.toml
[[character]]
id = "nib"
name = "Nib"
never = ["wears clothes", "crosses water alone"]
[[character.stage]]
id = "small"
from = 2001-03-01
until = 2001-08-31
height = 0.6                  # top of the head, standing, against the ruler, a sitting Odd = 1
sitting = 0.5                 # the same, sitting; two characters with their feet on one line are measured against each other
look = "short pale spines, one bent spine over the left ear"
approved = "sheets/nib-small-v2.png"
rule = { id = "NIB-SMALL", source = "owner", date = 2026-01-04, words = "He is small until the autumn." }

# props.toml
[[prop]]
id = "candle"
measure = "height against Nib standing"
size = "only-shrinks"
size_at = { bridge = 0.5, stairs = 0.35 }   # a size for each station of the way
from = 2001-06-01             # and `until`: earlier books are not asked about it, so their pages stay done; a table that shows it all the same gets the finding `out-of-time`
rule = { id = "CANDLE-SHRINKS", source = "script", date = 2026-01-05 }

# places.toml
[[place]]
id = "way-home"
left_to_right = ["mill", "stream", "bridge", "stairs", "blue-door"]
count = { stairs = 3 }
rule = { id = "WAY-HOME", source = "owner", date = 2026-01-05 }

# questions.toml: each is written once, and asked where `questions = ["way-round"]` stands: in a picture's row for that picture,
# (`question`, without the s, holds a whole question instead of names, for one row or for every picture of a place),
# in a `[[prop]]` for every picture that shows it, in a `[[place.landmark]]` for every picture that is, or has somebody, beside it
[[question]]
id = "way-round"
ask = "Between which things does the path run?"
options = ["through the gate", "round the end of the fence", "no gate is seen", "cannot tell"]
expect = ["through the gate", "no gate is seen", "cannot tell"]
believes = "He could walk round it, so the struggle at the gate is needless."
repair = "Paint the gate across the path, with fence on both sides."
rule = { id = "NO-WAY-ROUND", source = "owner", date = 2026-01-06, grade = "DISTRACTS" }

[[question]]
id = "far-side"
ask = "Where are the ends of the branch?"
options = ["outside, behind the door frame", "inside, in front of it", "one of each", "no branch is seen"]
expect = ["outside, behind the door frame", "no branch is seen"]
rule = { id = "TOO-BIG-FAR-SIDE", source = "owner", date = 2026-01-06, grade = "DISTRACTS" }

# state.toml: what each picture must show
[[picture]]
at = "4.2"                    # page 4, panel 2
place = "way-home"
beside = "bridge"
questions = ["way-round"]
who = { nib = { facing = "right", pose = "standing", wet = false, holds = "candle" } }
props = { candle = { size = 0.5, state = "lit" } }
absent = ["odd"]
words = "Still burning."
```

A picture that shows several moments at once, such as one character three times on a spread, lists them in order as `[[picture.moment]]`.

The finding `height` says that of two characters who share a floor line one is more than a tenth of the ruler too big or too small beside the other. The line is shared when their feet are within a twentieth of the taller one's height. A pair is left alone when one of them is cut off, is in a pose the bible has no size for, or comes out too small while standing: its head may be down.

## A record for every picture

Written when the picture is made, completed by the checks: series, story, edition, page, panel and version; date, time of day, season, weather and stage in the story world; who, where, facing, expression, clothes, wet or dry, props, what is behind; tool, model, prompt, references and sheets with their hashes, edits, rights; the rules checked, by whom, with what result; the picture it replaces and why. `story-check find` answers questions over all records: every picture with one door, one coat, or made from a sheet that has been replaced.

## Fresh eyes

The checkers below compare with the plan, and the plan is what blinds: whoever wrote it sees what is meant. `fresh` therefore carries no list of faults, no kinds and no marks. Its design is only what is shown and to whom: a picture alone, a figure large, a figure from all its pages, the whole book; two viewers each, one open question, no plan. A second kind of question, without pictures, lays the answers side by side and copies their sentences; the program refuses a sentence that was not said.

There is deliberately no way to argue with it: no decline, no grade, no second try on the same picture. A remark ends when the picture has changed and new viewers do not make it. What two viewers want mended blocks the export when one of them saw the picture or the book whole: whoever sees a piece cut out finds faults in a classic as well; whether something must be mended is a line in the viewer's own list, which the program looks up there, never a judgement of whoever makes the book or lays the answers side by side. That two sentences mean the same fault is the judgement of the agent that lays them side by side. The rest is handed over with it. What no viewer can know (how the real animal behaves, how it sounds read aloud, how it prints) stands in every report.

## One hand

Every other look is at one book. Its owner saw at a glance what none of them could say: that the drawing changes from book to book. Viewers who are asked to sort pictures without a hint put two such books in one pile and explain the difference away. `hand` therefore starts from a false claim, that several illustrators drew the character, and counts whether two viewers find the same seams. A drawing holds when both contradict. The answers lie in `hand/KIND/` of the series, since they belong to no single book.

## The checkers

An agent that is told what to find tends to find it. So the agent with eyes never sees the state table: it reports what is in each picture, with boxes in pixels, and the program compares that report with the table and the bible.

| Checker | Compares | Eyes |
|---|---|---|
| `script` | text with bible: ages, places, seasons, order, things that can't be there yet, volume | no |
| `state` | each row with the row before it: sizes, wet and dry, position, who holds what | no |
| `picture` | what was seen with the row: who, where, facing, size from boxes, steps counted, left and right | yes |
| `likeness` | the character with the approved picture of that stage | yes |
| `setting` | what was seen with the place, inside against outside, and with other books | yes |
| `series` | stories with each other: stages, homes, returning things, volumes | no |
| `reader` | the pages alone, read by someone who has not seen the script; then laid beside the script | yes |
| `count` | each number a page's words give of things that can be seen, with how many the picture shows | yes |
| `retouch` | a mended page with the picture it replaced: every change besides the mend, and whether the mend was done | yes |
| `words` | reading age (each edition says its own; a comic for every age has none), repetition, lettering limits, words against state; double meanings, reading aloud | partly |
| `lettering` | the writing on the page, copied by an agent that does not know the script, against the script and the volume's lines | yes |
| `rights` | privacy words, faces, signs and letters in the art; hands over to existing checks | partly |

A finding has page and panel, checker, rule id, what is wrong, what a reader would believe, the smallest repair, and a grade: BREAKS THE STORY, DISTRACTS or SMALL. It is `open` until a new version of the picture has been looked at and no longer shows it, or a person has `seen` the repair, or it is `declined` with a reason and a name; what the `reader` stumbled over ends only with a changed picture and a new reading. The grade follows what a child who follows, counts or looks for somebody would ask, not what the book's notes allow. A report on a book ends with every finding that is open or declined, the reason, and who decided. `findings.json` keeps what people decided, so it belongs under version control; it carries a format number, and a story-check that does not know the format refuses the file. Format 2 came with fresh eyes and retired editions, so that an older story-check, whose gate knows neither, stops at anything written since.

`story-check gate` refuses export while a BREAKS is open **or a page has not been looked at since it changed**, by the checkers and by fresh eyes, or two fresh viewers want the same thing mended, or two viewers find the same seams in a character. Each run stores the hashes of the pages, rules and sheets it used; only what changed is looked at again. Without `--eyes` nothing is spent; `story-check plan` lists the questions a run with `--eyes` would ask.

## Orders, editions and releases

**Two orders, kept apart.** Story order comes from dates in the timeline. A series says whether volumes go by story time, by release, or do not exist. Release order is the number within the volume, with date and edition. The volume on a cover, its name on the back cover and the list of stories by volume are checked against the story's date and the stage in the pictures.

**A release** has a number, date, channel, exact files with hashes, the version of each picture's record, the hash of the text, the words of each picture, the printer's or shop's number, ISBN if any, who approved it, a public change log, and an internal one that names findings and rules. A release is never rewritten, and two can be compared page by page. Where its files are kept outside this computer stands beside it, in `copies/release-N/`, one file for each place, since copies are often made later. Places are added and never rewritten, so two computers can add their own; one that no longer holds is deleted by hand. A release whose pages or files have no place fails the check, also one recorded before places existed: `release copy` for each mends that. A story-check older than this ignores the folder.

| | Correction | New edition |
|---|---|---|
| What changed | misprints, or a mended picture that leaves the story as it was | text, pages, title or art changed in substance |
| ISBN | stays | new: "significant changes to any part or parts of a publication" (ISBN Users' Manual, 6.2). Title, language, dimensions and format always need one; cover design and price do not |
| Shop | a new file in the same listing | KDP: a new title when the page count changes by more than 10% ([help page](https://kdp.amazon.com/en_US/help/topic/G202176900)) |
| Copyright page | unchanged | says that it is a revised edition, with the new ISBN; the year of the new version is enough in the notice ([17 USC 401](https://www.copyright.gov/title17/92chap4.html)) |

The manual does not say when a mended picture is "significant". That is the owner's decision each time: the tool brings the case with both pictures side by side, and stores the answer and its reason.

**What a buyer may open** is the owner's rule, stored with the product. The first rule supported: the edition bought and every later one of the same product. Older editions stay available. A preview, shown to somebody before the first release, is kept but is not a release: nobody bought it. A comic, a print or a film of the same story is another product.

## Not in the first version

- Film: its script and state table work; moving pictures are not looked at.
- Measuring size when two things stand at different depths. The record says so and the check is skipped, not guessed.
- Finding similar published works. The checker asks for the result of the existing search and its date.
- Uploading to shops, and any web page. Reports are Markdown and JSON.
