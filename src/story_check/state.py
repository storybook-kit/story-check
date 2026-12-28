"""The state checker: can each row of a state table follow from the rows before it?

A row marked `aside = true` (a memory, a wish, another place at the same moment) is left out of the chain. A change the
story explains carries its reason: `because = { nib = "he wades through the stream" }`, by character, prop, or "time".

A picture that shows several moments at once (one character three times on a spread) lists them in order as
`[[picture.moment]]`. Each moment inherits what the picture says and is checked as a row of its own, named "8 (2)".
"""
from __future__ import annotations

from .bible import within
from .findings import Finding

CHECKER = "state"
CARRIED = ("wet", "holds", "wears")
TIMES = ("dawn", "morning", "noon", "afternoon", "evening", "night")
TOLERANCE = 0.02     # sizes in a table are written to two decimals


def _show(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(map(str, value)) or "nothing"
    return str(value) if value != "" else "nothing"


def moments(row):
    """The rows one picture stands for: itself, or one for each of its moments in order."""
    parts = row.get("moment")
    if not parts:
        return [row]
    shared = {k: v for k, v in row.items() if k != "moment"}
    out = []
    for i, part in enumerate(parts, 1):
        one = {**shared, **part, "at": f"{row['at']} ({i})"}
        for key in ("who", "props"):
            names = {**shared.get(key, {}), **part.get(key, {})}
            one[key] = {n: {**shared.get(key, {}).get(n, {}), **part.get(key, {}).get(n, {})} for n in names}
        out.append(one)
    return out


def named_questions(bible, row):
    """The bible's questions a picture answers: those the row names, and those of the props it shows and of the parts of the place it, or somebody in it, is beside."""
    names = list(_as_list(row.get("questions")))
    for part in moments(row):
        marks = {m["id"]: m for m in bible.places.get(part.get("place"), {}).get("landmark", [])}
        spots = [part.get("beside"), *(now.get("beside") for now in part.get("who", {}).values())]
        for entry in [bible.props.get(p, {}) for p in part.get("props", {})] + [marks.get(spot, {}) for spot in spots]:
            names += _as_list(entry.get("questions"))
    return [bible.questions[n] for n in dict.fromkeys(names) if n in bible.questions]


def _references(bible, row, date):
    at = row["at"]
    for who in row.get("who", {}):
        if who not in bible.characters:
            yield Finding(CHECKER, at, who, "unknown", f"{who} is not a character in the bible", "SMALL",
                          repair="Add the character to the bible, or correct the name.")
    for prop in row.get("props", {}):
        if prop not in bible.props:
            yield Finding(CHECKER, at, prop, "unknown", f"{prop} is not a prop in the bible", "SMALL",
                          repair="Add the prop to the bible, or correct the name.")
        elif date and not within(date, bible.props[prop]):
            yield Finding(CHECKER, at, prop, "out-of-time", f"{prop} is in the picture, and the bible has it only {_span(bible.props[prop])}; the story is on {date}", "DISTRACTS",
                          "It is there before it came, or after it was gone.", "Take it out, or correct its dates in the bible.", bible.rule_id(bible.props[prop]))
    for name in _as_list(row.get("questions")):
        if name not in bible.questions:
            yield Finding(CHECKER, at, name, "unknown", f"{name} is not a question in the bible", "SMALL",
                          repair="Add the question to the bible, or correct the name.")
    if row.get("place") and row["place"] not in bible.places:
        yield Finding(CHECKER, at, row["place"], "unknown", f"{row['place']} is not a place in the bible", "SMALL",
                      repair="Add the place to the bible, or correct the name.")
    for name in row.get("absent", []):
        if name in row.get("who", {}) or name in row.get("props", {}):
            yield Finding(CHECKER, at, name, "both", f"{name} is listed as shown and as absent", "DISTRACTS",
                          repair="Keep one of the two.")


def _span(entry):
    return " ".join(f"{word} {entry[word]}" for word in ("from", "until") if word in entry)


def _holding(row):
    holders = {}
    for who, now in row.get("who", {}).items():
        for prop in _as_list(now.get("holds")):
            holders.setdefault(prop, []).append(who)
    for prop, who in holders.items():
        if len(who) > 1:
            yield Finding(CHECKER, row["at"], prop, "held-twice", f"{' and '.join(sorted(who))} both hold {prop}", "BREAKS",
                          "There are two of them.", "Let one of them hold it.")


def _as_list(value):
    if value in (None, "", False):
        return []
    return value if isinstance(value, list) else [value]


def _sizes(bible, row, last, because):
    for prop, now in row.get("props", {}).items():
        entry = bible.props.get(prop)
        if entry is None:
            continue
        rule = bible.rule_id(entry)
        before = last.get(prop, {})
        size, old = now.get("size"), before.get("size")
        way = entry.get("size", "any")
        if size is not None and old is not None:
            was = f"{prop} is {size} here and was {old} in {before['size_at']}"
            grew, shrank = size > old + TOLERANCE, size < old - TOLERANCE
            if (grew and way in ("only-shrinks", "constant")) or (shrank and way in ("only-grows", "constant")):
                yield Finding(CHECKER, row["at"], prop, "size", was, "BREAKS", "It is another one, or it changed by magic.",
                              f"Draw {prop} at {old} or {'smaller' if way == 'only-shrinks' else 'larger' if way == 'only-grows' else 'exactly that'}.", rule)
            elif shrank and entry.get("sheds") and not now.get("sheds") and prop not in because:
                yield Finding(CHECKER, row["at"], prop, "no-pieces", f"{was}, and no pieces are shown", "DISTRACTS",
                              "It shrank for no reason.", "Show the pieces it lost, or keep its size.", rule)
        station, wanted = now.get("station", row.get("beside")), entry.get("size_at", {})
        if size is not None and station in wanted and abs(size - wanted[station]) > TOLERANCE:
            yield Finding(CHECKER, row["at"], prop, "station-size", f"{prop} is {size} at the {station}; the bible says {wanted[station]} there",
                          "DISTRACTS", repair=f"Draw it at {wanted[station]}, or change the bible.", rule=rule)
        states = entry.get("states", [])
        state, old_state = now.get("state"), before.get("state")
        if state is not None and states and state not in states:
            yield Finding(CHECKER, row["at"], prop, "unknown-state", f"{prop} is {state}; the bible knows {', '.join(states)}",
                          "SMALL", repair="Use one of the bible's states, or add this one.", rule=rule)
        elif state and old_state in states and entry.get("one_way") and states.index(state) < states.index(old_state):
            yield Finding(CHECKER, row["at"], prop, "state-back",
                          f"{prop} is {state} here and was already {old_state} in {before['state_at']}", "BREAKS",
                          "The pictures are in the wrong order.", f"Show it {old_state}.", rule)


def _people(bible, row, last, because, carried):
    for who, now in row.get("who", {}).items():
        before = last.get(who, {})
        if who in because:
            continue
        for key in carried:
            if key in now and key in before and now[key] != before[key]:
                yield Finding(CHECKER, row["at"], f"{who}: {key}", "changed",
                              f"{who}, {key}: {_show(now[key])} here, {_show(before[key])} in {before[key + '_at']}, and nothing says why",
                              "BREAKS" if key == "wet" else "DISTRACTS", "Something happened that was not shown.",
                              f"Keep it as in {before[key + '_at']}, or show how it changed.")
        place, spot = row.get("place"), now.get("beside", row.get("beside"))
        old_place, old_spot = before.get("place"), before.get("beside")
        if not place or not old_place:
            continue
        entry = bible.places.get(place, {})
        rule = bible.rule_id(entry)
        if place != old_place:
            leads = bible.places.get(old_place, {}).get("leads_to")
            if leads is not None and place not in leads:
                yield Finding(CHECKER, row["at"], who, "jumped", f"{who} is in {place} and was in {old_place}; no way leads there",
                              "BREAKS", f"{who} is in two places.", "Show the way, or say it in words.", bible.rule_id(bible.places[old_place]))
            continue
        order = entry.get("left_to_right", [])
        if spot not in order or old_spot not in order:
            continue
        step = order.index(spot) - order.index(old_spot)
        if step < 0 and entry.get("one_way"):
            yield Finding(CHECKER, row["at"], who, "went-back", f"{who} is at the {spot} and was already at the {old_spot} in {before['beside_at']}",
                          "BREAKS", f"{who} went back, or the pictures are in the wrong order.",
                          f"Show {who} at the {old_spot} or further, or show the way back.", rule)
        elif abs(step) > 1:
            yield Finding(CHECKER, row["at"], who, "skipped", f"{who} goes from the {old_spot} to the {spot} without passing the {order[order.index(old_spot) + (1 if step > 0 else -1)]}",
                          "DISTRACTS", "A picture is missing.", "Show the part between, or say it in words.", rule)


def _time(row, last, because):
    now, old = row.get("time"), last.get("time")
    if now is None or "time" in because:
        return
    if now not in TIMES:
        yield Finding(CHECKER, row["at"], "time", "unknown", f"time {now!r} is not one of {', '.join(TIMES)}", "SMALL",
                      repair="Use one of those words.")
    elif old in TIMES and TIMES.index(now) < TIMES.index(old):
        yield Finding(CHECKER, row["at"], "time", "earlier", f"it is {now} here and was {old} in {last['time_at']}, on the same day",
                      "BREAKS", "It is the next day, or the pictures are in the wrong order.", f"Keep the light of the {old}, or start a new `day`.")


def unbent(bible, edition, found):
    """Leave out what a picture breaks on purpose: `bends = { RULE-ID = "why" }`, for a rule that has `may_bend = true`.

    Bending a rule that does not allow it is itself a finding, so a reason cannot switch off a rule that must hold.
    """
    bent = {(p["at"], rule): why for p in edition.pictures for rule, why in p.get("bends", {}).items()}
    kept = [f for f in found if not (f.rule and (f.at.split(" ")[0], f.rule) in bent and bible.rules[f.rule].may_bend)]
    for (at, rule), why in bent.items():
        if rule not in bible.rules:
            kept.append(Finding(CHECKER, at, rule, "bend-unknown", f"{rule} is not a rule in the bible", "SMALL", repair="Correct the rule's id."))
        elif not bible.rules[rule].may_bend:
            kept.append(Finding(CHECKER, at, rule, "bend-refused", f"{rule} does not say that it may be broken", "DISTRACTS",
                                repair="Keep the rule, or have its owner add `may_bend = true`.", rule=rule))
        elif not why.strip():
            kept.append(Finding(CHECKER, at, rule, "bend-reason", f"{rule} is broken on purpose, without a reason", "SMALL",
                                repair="Write the reason.", rule=rule))
    return kept


def check(bible, edition, date=None):
    """Findings for one edition's state table. `date` is the day of the story, for props that exist only at some time."""
    carried = tuple(bible.series.get("continuity", {}).get("carries", CARRIED))
    people, props, clock, day = {}, {}, {}, None
    out = []
    for row in (m for picture in edition.pictures for m in moments(picture)):
        out += _references(bible, row, date)
        out += _holding(row)
        if row.get("aside"):
            continue
        if row.get("day", day) != day:
            # a new day: hair dries, people travel, the light starts again; sizes and states of things stay
            people, clock, day = {}, {}, row["day"]
        because = row.get("because", {})
        out += _sizes(bible, row, props, because)
        out += _people(bible, row, people, because, carried)
        out += _time(row, clock, because)
        at = row["at"]
        if "time" in row:
            clock = {"time": row["time"], "time_at": at}
        for who, now in row.get("who", {}).items():
            kept = people.setdefault(who, {})
            facts = {k: now[k] for k in carried if k in now}
            facts |= {k: v for k, v in (("place", row.get("place")), ("beside", now.get("beside", row.get("beside")))) if v}
            for k, v in facts.items():
                kept[k], kept[k + "_at"] = v, at
        for prop, now in row.get("props", {}).items():
            kept = props.setdefault(prop, {})
            for k in ("size", "state"):
                if k in now:
                    kept[k], kept[k + "_at"] = now[k], at
    return unbent(bible, edition, out)
