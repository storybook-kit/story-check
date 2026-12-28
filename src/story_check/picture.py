"""The picture checker: what an agent sees on a page, compared with the state table and the bible.

The agent is never told what a picture should show. It gets the names and looks of everything the bible knows, and the
same neutral questions for every panel of the page. This module compares its answers with the table.
"""
from __future__ import annotations

from .bible import within
from .eyes import Question
from .findings import Finding, page_of
from .schema import BOX, FLAG, NUMBER, TEXT, array, choice, obj
from .state import moments, named_questions, unbent

CHECKER = "picture"
FACING = ("left", "right", "viewer", "away")
POSES = ("standing", "walking", "running", "jumping", "sitting", "lying", "bowing", "other")
UPRIGHT = ("standing", "walking", "sitting")
RELATIONS = ("in", "on", "under", "left-of", "right-of", "in-front-of", "behind", "beside", "above", "below", "held-by", "not-seen", "unclear")
COLORS = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "brown", "tan", "gray", "black", "white")
NEAR = 0.25          # how far a measured size may be from the wanted one, as a part of it: boxes drawn by eye are no better
UNSEEN = 0.05        # a difference below this part of the ruler's height is not noticed, whatever its proportion
SIDE_BY_SIDE = 0.1   # how far two characters' sizes may be from the bible's, as a part of the ruler, before one looks the wrong age
SAME_FLOOR = 0.05    # feet this close, as a part of the taller one's height, stand at the same distance from us
STRIKING = 0.15      # from this part of the ruler's height on, a thing that may not grow has plainly grown


def _story_date(bible, book):
    return bible.stories.get(book.story, {}).get("date")


def _vocabulary(bible, date, rows):
    """What the agent may name. A prop outside its dates is left out, so that a prop of a later book leaves the questions of the earlier ones as they were."""
    named = {name for a, b in _pairs(rows) for name in (a, b)}
    for m in (m for r in rows for m in moments(r)):
        named |= {*m.get("props", {}), *m.get("absent", [])}
        for now in m.get("who", {}).values():
            named |= {now["holds"]} if isinstance(now.get("holds"), str) else {*now.get("holds", [])}
    people, things, marks = {}, {}, {}
    for c in bible.characters.values():
        stage = bible.stage_on(c["id"], date) if date else None
        people[c["id"]] = (stage or {}).get("look") or c.get("look") or c.get("name", c["id"])
    for p in bible.props.values():
        if not date or within(date, p) or p["id"] in named:
            things[p["id"]] = p.get("look", p["id"])
    for name in sorted({r["place"] for r in rows if r.get("place")}):
        for m in bible.places.get(name, {}).get("landmark", []):
            marks[m["id"]] = m.get("look", m["id"])
    return people, things, marks


def _pairs(rows):
    out = []
    for row in rows:
        for a, _, b, *_ in row.get("show", []):
            if (a, b) not in out:
                out.append((a, b))
    return sorted(out)


def _asked(bible, rows):
    """Closed questions of the bible and of the page's rows, by id."""
    return {q["id"]: q for row in rows for q in _questions(bible, row)}


def _questions(bible, row):
    own = bible.places.get(row.get("place"), {}).get("question", []) + row.get("question", [])
    taken = {q["id"] for q in own}
    return own + [q for q in named_questions(bible, row) if q["id"] not in taken]


def question(bible, book, edition, page):
    """The question for one page, or None when the page has no picture file or no rows."""
    rows = [r for r in edition.pictures if page_of(r["at"]) == page]
    if page not in edition.pages or not rows:
        return None
    people, things, marks = _vocabulary(bible, _story_date(bible, book), rows)
    names = list(people) + list(things) + list(marks)
    pairs, asked = _pairs(rows), _asked(bible, rows)
    lines = ["Look at one page of a picture book or comic and report exactly what is drawn, panel by panel, in reading order "
             "(a page with one picture has one panel). Do not guess at the story and do not repair what looks odd: if something "
             "is on the wrong side, too big or there twice, report it as drawn. Look closely before you answer.",
             "", "Boxes are [left, top, right, bottom] in the page's own pixels, tight around what is visible.",
             "", "Characters, by id:"]
    lines += [f"- {k}: {v}" for k, v in people.items()]
    lines += ["", "Things, by id:"] + [f"- {k}: {v}" for k, v in things.items()]
    if marks:
        lines += ["", "Parts of the setting, by id:"] + [f"- {k}: {v}" for k, v in marks.items()]
    lines += ["", "List only what can be seen, one entry for each time it is drawn. `whole`: all of it is visible, nothing cut off or hidden. "
              "`depth`: whether a thing stands at the same distance from the viewer as the nearest character, nearer, or farther. "
              "`wet`: water drips from it, or its hair or spines hang wet. `count` of a part of the setting: how many there are; for steps, count the steps. "
              "`others`: any other person, animal, part of a body, or thing worn or attached that is not in the lists. "
              "`letters`: writing painted into the picture itself, not balloons, captions or sound words."]
    if pairs:
        lines += ["", "For every panel, say how the first of each pair lies to the second; name every relation that is true, "
                  "not-seen when one of them is not drawn. `on` means standing or lying on top of it, `in` means inside it or in its water:"]
        lines += [f"- {a} / {b}" for a, b in pairs]
    if asked:
        lines += ["", "For every panel, answer these with one of the options, or not-seen:"]
        lines += [f"- {k}: {q['ask']} ({' / '.join(q['options'])})" for k, q in sorted(asked.items())]
    panel = {
        "panel": NUMBER,
        "characters": array(obj(who=choice(people), box=BOX, whole=FLAG, facing=choice(FACING), pose=choice(POSES), wet=FLAG,
                                    holds=array(TEXT))),
        "things": array(obj(what=choice(things or ["none"]), box=BOX, whole=FLAG, depth=choice(("same", "nearer", "farther")),
                                state=TEXT)),
        "others": array(TEXT), "letters": array(TEXT)}
    if marks:
        panel["setting"] = array(obj(what=choice(marks), box=BOX, color=choice(COLORS), count=NUMBER))
    if pairs:
        panel["pairs"] = array(obj(a=choice(names), b=choice(names), relations=array(choice(RELATIONS))))
    if asked:
        panel["answers"] = array(obj(id=choice(asked), answer=TEXT))
    return Question(f"picture-{page}", "\n".join(lines), [edition.pages[page]], obj(panels=array(obj(**panel))), [page])


def _height(box):
    return box[3] - box[1]


def _longest(box):
    return max(box[2] - box[0], box[3] - box[1])


def measured(bible, seen):
    """Each prop's size against its ruler in one panel, where both can be measured: {prop: size}."""
    out = {}
    for t in seen["things"]:
        ruler = bible.props.get(t["what"], {}).get("against")
        who = [c for c in seen["characters"] if c["who"] == ruler]
        if not ruler or len(who) != 1 or not t["whole"] or t["depth"] != "same" or not who[0]["whole"] or who[0]["pose"] not in UPRIGHT:
            continue
        if _height(who[0]["box"]) > 0:
            out[t["what"]] = max(out.get(t["what"], 0), round(_longest(t["box"]) / _height(who[0]["box"]), 2))
    return out


def _stage(bible, who, story):
    """The stage a character is in during a story: the one the story names, or the one of its date. {} when there is none."""
    character, date = bible.characters.get(who, {}), story.get("date")
    named = [s for s in character.get("stage", []) if s["id"] == story.get("stage", {}).get(who)]
    return (named[0] if named else bible.stage_on(who, date) if character and date else None) or {}


def heights(bible, who, story):
    """How tall a character is during a story against the ruler, by pose: {"standing": 0.6, "sitting": 0.55}, as far as the bible says."""
    entry = {**bible.characters.get(who, {}), **_stage(bible, who, story)}
    return {pose: entry[key] for pose, key in (("standing", "height"), ("sitting", "sitting")) if entry.get(key)}


def _side_by_side(bible, story, row, seen):
    """Two characters whose feet are on one line, compared with their sizes in the bible."""
    by_name = {}
    for c in seen["characters"]:
        by_name.setdefault(c["who"], []).append(c)
    known = []
    for who, ones in by_name.items():
        want = heights(bible, who, story).get(ones[0]["pose"])
        if len(ones) == 1 and ones[0]["whole"] and want and _height(ones[0]["box"]) > 0:
            known.append((want, who, ones[0]))
    known.sort(key=lambda k: (k[0], k[1]))
    for i, (small, who, a) in enumerate(known):
        for tall, other, b in known[i + 1:]:
            if abs(a["box"][3] - b["box"][3]) > SAME_FLOOR * max(_height(a["box"]), _height(b["box"])):
                continue
            size = round(tall * _height(a["box"]) / _height(b["box"]), 2)
            if abs(size - small) <= SIDE_BY_SIDE:
                continue
            # whoever comes out too small may only have lowered its head, which a standing one does to eat or to sniff
            if (a if size < small else b)["pose"] == "standing":
                continue
            stage = _stage(bible, who, story) or bible.characters[who]
            rule = stage.get("size", {}).get("rule") or stage.get("rule") or {}
            yield Finding(CHECKER, row["at"], f"{who} / {other}", "height", f"{who}, {a['pose']}, measures {size} beside {other}, {b['pose']}; the bible says {small}", rule.get("grade", "DISTRACTS"),
                          f"{who} has another age here.", f"Draw {who} at {small}, where {other} {b['pose']} is {tall}.", rule.get("id", ""))


def _differs(size, want):
    return abs(size - want) > max(NEAR * want, UNSEEN)


def _expected(row):
    """Everybody and everything a row shows, over all its moments."""
    who, props = {}, {}
    for part in [row, *row.get("moment", [])]:
        for name, now in part.get("who", {}).items():
            who.setdefault(name, []).append({**row.get("who", {}).get(name, {}), **now})
        for name, now in part.get("props", {}).items():
            props.setdefault(name, []).append({**row.get("props", {}).get(name, {}), **now})
    return who, props


def _compare_panel(bible, row, seen):
    at = row["at"]

    def f(about, kind, wrong, grade, believes="", repair="", entry=None):
        rule = (entry or {}).get("rule", {})
        return Finding(CHECKER, at, about, kind, wrong, rule.get("grade", grade), believes, repair, rule.get("id", ""))

    who, props = _expected(row)
    single = "moment" not in row
    drawn = {}
    for c in seen["characters"]:
        drawn.setdefault(c["who"], []).append(c)
    things = {}
    for t in seen["things"]:
        things.setdefault(t["what"], []).append(t)
    absent = set(row.get("absent", []))

    for name, wanted in who.items():
        if name not in drawn:
            if not any(w.get("hidden") for w in wanted):
                yield f(name, "missing", f"{name} is not in the picture", "BREAKS", f"{name} has gone.", f"Draw {name}, or change the table.")
            continue
        if len(drawn[name]) > 1 and single:
            yield f(name, "twice", f"{name} is drawn {len(drawn[name])} times", "BREAKS", f"There are two of {name}.", f"Draw {name} once.")
            continue
        if not single:
            continue
        one, want = drawn[name][0], wanted[0]
        facing = want.get("facing")
        if facing in ("left", "right") and one["facing"] in ("left", "right") and one["facing"] != facing:
            yield f(name, "facing", f"{name} faces {one['facing']}, not {facing}", "DISTRACTS", f"{name} goes back the way he came.",
                    f"Turn {name} to the {facing}.")
        if "wet" in want and want["wet"] != one["wet"]:
            yield f(f"{name}: wet", "wet", f"{name} is {'wet' if one['wet'] else 'dry'}, not {'wet' if want['wet'] else 'dry'}", "DISTRACTS",
                    "Time has passed.", "Add wet hair and drops." if want["wet"] else "Dry the coat.")
    for name in drawn:
        if name not in who:
            yield f(name, "extra", f"{name} is in the picture and {'must not be' if name in absent else 'not in the table'}",
                    "BREAKS" if name in absent else "SMALL", f"{name} is here too.", f"Take {name} out, or add {name} to the table.")
    for name in props:
        if name not in things and not any(p.get("hidden") for p in props[name]):
            yield f(name, "missing", f"{name} is not in the picture", "DISTRACTS", f"The {name} is gone.", f"Draw the {name}.", bible.props.get(name))
        elif single and len(things.get(name, [])) > props[name][0].get("count", 1) and bible.props.get(name, {}).get("one_only"):
            yield f(name, "twice", f"{name} is drawn {len(things[name])} times", "BREAKS", "There are two of them.", "Draw it once.", bible.props[name])
    for name in sorted(absent & set(things)):
        yield f(name, "extra", f"{name} is in the picture and must not be", "BREAKS", "It is another day, or something was left out.",
                f"Take the {name} out.", bible.props.get(name))
    if single:
        for name, size in measured(bible, seen).items():
            want = props.get(name, [{}])[0].get("size")
            if want and _differs(size, want):
                yield f(name, "size", f"{name} measures {size} of {bible.props[name]['against']}, the table says {want}",
                        "BREAKS" if size - want >= STRIKING and bible.props[name].get("size") == "only-shrinks" else "DISTRACTS",
                        f"The {name} changed, or it is another one.", f"Draw the {name} at {want}.", bible.props[name])

    pairs = {(p["a"], p["b"]): p["relations"] for p in seen.get("pairs", [])}
    for a, wanted, b, *grade in row.get("show", []):
        wanted = wanted if isinstance(wanted, list) else [wanted]
        got = pairs.get((a, b), ["not-seen"])
        # seen from the front, a thing under another one is also below it
        if {w.replace("under", "below") for w in wanted} & {g.replace("under", "below") for g in got}:
            continue
        says = " or ".join(wanted)
        if set(got) <= {"not-seen", "unclear"}:
            yield f(f"{a} / {b}", "unseen", f"one cannot see that {a} is {says} {b}", "DISTRACTS", repair=f"Show {a} {says} {b}.")
        else:
            yield f(f"{a} / {b}", "position", f"{a} is {', '.join(got)} {b}; it should be {says}", grade[0] if grade else "BREAKS",
                    "The pictures do not follow from each other.", f"Show {a} {says} {b}.")
    yield from _compare_setting(bible, row, seen, f)


def _compare_setting(bible, row, seen, f):
    place = bible.places.get(row.get("place"), {})
    marks = {m["id"]: m for m in place.get("landmark", [])}
    found = {}
    for s in seen.get("setting", []):
        found.setdefault(s["what"], []).append(s)
    for name, ones in found.items():
        mark = marks.get(name)
        if mark is None:
            continue
        colors = mark.get("color")
        for color in sorted({o["color"] for o in ones} - set(colors or [o["color"] for o in ones])):
            yield f(name, "color", f"the {name} is {color}, not {' or '.join(colors)}", "DISTRACTS", f"It is another {name}.",
                    f"Paint the {name} {colors[0]}.", mark)
        if mark.get("one_only") and len(ones) > 1:
            yield f(name, "twice", f"there are {len(ones)} of {name}", "DISTRACTS", "It is another place.", "Keep one.", mark)
        if "count" in mark and all(o["count"] > mark["count"] for o in ones):
            yield f(name, "count", f"{ones[0]['count']} {name}, not {mark['count']}", "DISTRACTS", "It is another house.", f"Paint {mark['count']}.", mark)
    order = place.get("left_to_right", [])
    if row.get("view") == "mirrored":
        order = order[::-1]
    line = [(n, found[n][0]["box"]) for n in order if len(found.get(n, [])) == 1]
    for (a, box_a), (b, box_b) in zip(line, line[1:]):
        if box_b[2] <= box_a[0]:
            yield f(f"{a} / {b}", "order", f"the {b} is left of the {a}, and belongs right of it", "DISTRACTS", "It is another place, or the way back.",
                    "Flip the picture, or move one of them.", place)
    answers = {a["id"]: a["answer"] for a in seen.get("answers", [])}
    for q in _questions(bible, row):
        expect = q["expect"] if isinstance(q["expect"], list) else [q["expect"]]
        got = answers.get(q["id"], "not-seen")
        if got != "not-seen" and got not in expect:
            yield f(q["id"], "answer", f"{q['ask']} {got}. It should be: {' or '.join(expect)}", "DISTRACTS", q.get("believes", ""), q.get("repair", ""), q)


def _growth(bible, edition, looks):
    """A prop that may only shrink, measured from picture to picture, where the table gives no size to compare with."""
    last = {}
    for row in edition.pictures:
        seen = looks.get(row["at"])
        if seen is None or row.get("aside") or "moment" in row:
            continue
        for name, size in measured(bible, seen).items():
            before = last.get(name)
            stated = row.get("props", {}).get(name, {}).get("size")
            if bible.props[name].get("size") == "only-shrinks" and not stated and before and size > before[0] and _differs(size, before[0]):
                yield Finding(CHECKER, row["at"], name, "grew", f"{name} measures {size} of {bible.props[name]['against']} here and {before[0]} in {before[1]}",
                              "BREAKS" if size - before[0] >= STRIKING else "DISTRACTS", "It is growing, or it is another one.", f"Draw the {name} no bigger than in {before[1]}.", bible.rule_id(bible.props[name]))
            # the smallest picture so far is what a reader compares with
            if before is None or size < before[0]:
                last[name] = (size, row["at"])


def check(bible, book, edition, answers):
    """Compare the answers, {page: answer}, with the table. Pages without an answer are left out, never passed."""
    out, looks = [], {}
    for page, answer in answers.items():
        rows = [r for r in edition.pictures if page_of(r["at"]) == page]
        panels = sorted(answer["panels"], key=lambda p: p["panel"])
        if len(panels) != len(rows):
            out.append(Finding(CHECKER, page, "panels", "panels", f"the page has {len(panels)} pictures, the table has {len(rows)}", "DISTRACTS",
                               repair="Correct the table or the page."))
            continue
        for row, seen in zip(rows, panels):
            looks[row["at"]] = seen
            out += _compare_panel(bible, row, seen)
            if not row.get("aside"):
                out += _side_by_side(bible, bible.stories.get(book.story, {}) if book else {}, row, seen)
            if seen["letters"]:
                out.append(Finding("rights", row["at"], "letters", "letters", f"writing in the art: {'; '.join(seen['letters'])}", "DISTRACTS",
                                   repair="Take the writing out of the picture."))
    out += _growth(bible, edition, looks)
    return unbent(bible, edition, out)
