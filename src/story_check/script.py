"""The script and series checkers: a story's text and its place in the timeline, against the bible."""
from __future__ import annotations

import re

from .bible import GRADES, within
from .eyes import Question
from .findings import Finding

SEASONS = {"north": ("winter", "spring", "summer", "autumn"), "south": ("summer", "autumn", "winter", "spring")}


def season(date, hemisphere="north"):
    """The season by calendar months: December to February is the northern winter."""
    return SEASONS[hemisphere][date.month % 12 // 3]


def check_story(bible, story):
    """One story's entry in the timeline: stages, home, season and volume on its date."""
    at, date = story["id"], story["date"]
    out = []

    def add(about, kind, wrong, grade, repair, rule="", believes=""):
        out.append(Finding("series", "", f"{at}: {about}", kind, wrong, grade, believes, repair, rule))

    for who, stage in story.get("stage", {}).items():
        real = bible.stage_on(who, date)
        if real is None:
            add(who, "no-stage", f"the bible gives {who} no stage on {date}", "SMALL", "Add a stage for that date.")
        elif real["id"] != stage:
            add(who, "stage", f"{who} is {stage}, but on {date} {who} is {real['id']}", "BREAKS",
                f"Use the look {real['id']}, or move the story.", bible.rule_id(real), f"{who} is the wrong age beside the other books.")
    home = bible.places.get(story.get("home"))
    if home and not within(date, home):
        add(home["id"], "home", f"on {date} nobody lives in {home['id']}", "BREAKS", "Use the home of that date, or move the story.",
            bible.rule_id(home), "They moved house and back.")
    hemisphere = bible.series.get("hemisphere", "north")
    if story.get("season") and "until" not in story and story["season"] != season(date, hemisphere):
        add("season", "season", f"the season is {story['season']}, but {date} is in {season(date, hemisphere)}", "DISTRACTS",
            "Correct the season or the date.")
    if bible.volumes_by == "story-time" and story.get("volume") is not None:
        right = next((v for v in bible.volumes if within(date, v)), None)
        if right is None or right["number"] != story["volume"]:
            belongs = f"volume {right['number']}" if right else "no volume"
            add("volume", "volume", f"the story is in volume {story['volume']}, but {date} belongs to {belongs}", "BREAKS",
                "Correct the volume, or move the story.", bible.rule_id(right or {}), "It happens in another part of the life.")
    return out


def check_places(bible):
    """Places that share a `home` are views of one home, whichever books they come from, and must fit together.

    A part named in several views is the same thing. A door says what it `joins`; a view that only sees it from afar marks
    it `far = true`. Parts that two views share lie in the same order, or in the mirrored one, as from inside and outside.
    """
    out, homes = [], {}
    for place in bible.places.values():
        if place.get("home"):
            homes.setdefault(place["home"], []).append(place)

    def add(place, about, kind, wrong, believes, repair):
        out.append(Finding("series", "", f"{place['id']}: {about}", kind, wrong, "BREAKS", believes, repair, bible.rule_id(place)))

    for home, views in homes.items():
        parts = {}
        for view in views:
            for part in view.get("landmark", []):
                parts.setdefault(part["id"], []).append((view, part))
        for name, seen in parts.items():
            joined, by = next(((set(part["joins"]), view) for view, part in seen if part.get("joins")), (None, None))
            for view, part in seen:
                if joined and view["id"] not in joined and not part.get("far"):
                    add(view, name, "door", f"the {name} of {home} joins {' and '.join(sorted(joined))} ({by['id']}); here it opens into {view['id']}",
                        "These are two different homes.", f"Say how {view['id']} lies to them, or give it another door.")
                for key in ("color", "count"):
                    first = next((other for other in seen if key in other[1]), None)
                    if key in part and part[key] != first[1][key]:
                        add(view, f"{name} {key}", "part", f"the {name} has {key} {part[key]} here and {first[1][key]} in {first[0]['id']}",
                            "These are two different homes.", "Make them the same.")
        for i, one in enumerate(views):
            for two in views[i + 1:]:
                order = [[x for x in v.get("left_to_right", []) if x in w.get("left_to_right", [])] for v, w in ((one, two), (two, one))]
                if order[0] not in (order[1], order[1][::-1]):
                    add(two, one["id"], "layout", f"left to right it is {', '.join(order[1])} here and {', '.join(order[0])} in {one['id']}",
                        "These are two different homes.", "Give both the same order, or the mirrored one.")
    return out


def check_series(bible):
    """Every story, and their order: `number` rises with the date. And the places the books share."""
    out, last = check_places(bible), None
    for story in bible.stories.values():
        out += check_story(bible, story)
    for story in sorted((s for s in bible.stories.values() if "number" in s), key=lambda s: s["number"]):
        if last and story["date"] < last["date"]:
            out.append(Finding("series", "", story["id"], "order",
                               f"number {story['number']} ({story['date']}) comes after number {last['number']} ({last['date']}) but happens before it",
                               "DISTRACTS", repair="Correct the numbers or the dates."))
        last = story
    return out


def _pattern(words):
    return re.compile(r"\b(" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in words) + r")\b", re.IGNORECASE)


def check_text(bible, book):
    """The words of a story: things that may not be there on its date, or never."""
    story = bible.stories.get(book.story)
    if story is None and not bible.stories:
        return []       # books that stand alone, without a timeline
    if story is None:
        return [Finding("script", "", book.story, "unlisted", f"{book.story} is not in the timeline", "DISTRACTS",
                        repair="Add the story to the timeline.")]
    out = []
    for w in bible.watches:
        if "only_in" in w and story["id"] in w["only_in"]:
            continue
        # a watch without dates is a thing that never appears
        if ("from" in w or "until" in w) and within(story["date"], w):
            continue
        hit = _pattern(w["words"]).search(book.text)
        if hit:
            line = book.text.count("\n", 0, hit.start()) + 1
            out.append(Finding("script", "", w["rule"]["id"], "watch",
                               f"line {line} of the text says {hit.group(0)!r}, which may not appear on {story['date']}",
                               w["rule"].get("grade", "DISTRACTS"), "It comes from another time.", "Leave it out, or change the story's date.",
                               w["rule"]["id"]))
    for name, edition in book.editions.items():
        if bible.volumes_by != "none" and edition.volume is not None and edition.volume != story.get("volume"):
            out.append(Finding("script", "", f"{name}: volume", "cover-volume",
                               f"the cover says volume {edition.volume}, the timeline says {story.get('volume')}", "BREAKS",
                               "It happens in another part of the life.", "Correct the cover or the timeline."))
    return out


def _object(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _entry(bible, story):
    """What the bible says about one story's moment, each line with its rule's id: {id: line}."""
    date, out = story["date"], {}
    until = f" to {story['until']}" if "until" in story else ""
    out["DATE"] = f"it happens on {date}{until}, {'beginning ' if until else ''}in {story.get('season') or season(date, bible.series.get('hemisphere', 'north'))}"
    for who, name in story.get("stage", {}).items():
        c = bible.characters[who]
        stage = next(s for s in c["stage"] if s["id"] == name)
        size = f"; standing height {stage['height']} (the ruler is 1)" if "height" in stage else ""
        out[bible.rule_id(stage, f"{who.upper()}-STAGE")] = f"{c.get('name', who)} is then {stage.get('look', name)}{size}"
        if c.get("stage") and "from" in c["stage"][0]:
            out[f"{who.upper()}-FIRST"] = f"{c.get('name', who)} first appears on {c['stage'][0]['from']}"
        for key, says in (("never", "would never"), ("knows", "knows"), ("not_yet", "does not know yet")):
            if c.get(key) or stage.get(key):
                out[f"{who.upper()}-{key.upper()}"] = f"{c.get('name', who)} {says}: {'; '.join([*c.get(key, []), *stage.get(key, [])])}"
    home = bible.places.get(story.get("home"))
    if home:
        out[bible.rule_id(home, "HOME")] = f"home is {home.get('name', home['id'])}: {home.get('look', '')}".rstrip(": ")
    for w in bible.watches:
        if ("from" in w or "until" in w) and not within(date, w):
            out[w["rule"]["id"]] = f"may not appear at that time: {', '.join(w['words'])}"
    return out


def question(bible, book):
    """The question that reads a text against its own moment in the timeline, or None without text or entry."""
    story = bible.stories.get(book.story)
    if story is None or not book.text.strip():
        return None
    entry = _entry(bible, story)
    prompt = ("A series of picture books has a timeline. Below are what it says about the moment of one story, and the story's text with its notes. "
              "List only what in the text cannot be true at that moment: a season, weather, plant or holiday of another time of year; a size, age or skill that does "
              "not fit; a room, stairs, furniture or place that this home does not have; something that comes only later; something a character would never do. "
              "A story may leave the home and go somewhere else, may invent an event, a joke or an animal that talks, and need not mention what the entry says: none of these is a "
              "fault. Quote the words. An empty list is a good answer. BREAKS: it contradicts the other books; DISTRACTS: somebody who knows them wonders; "
              "SMALL: a matter of taste.\n\n<entry>\n" + "\n".join(f"{k}: {v}" for k, v in entry.items()) + f"\n</entry>\n\n<text>\n{book.text}\n</text>")
    item = _object(words={"type": "string"}, rule={"type": "string", "enum": list(entry)}, wrong={"type": "string"}, repair={"type": "string"},
                   grade={"type": "string", "enum": list(GRADES)})
    return Question("script", prompt, [], _object(contradictions={"type": "array", "items": item}), checker="script")


def check_answer(bible, answer):
    return [Finding("script", "", c["words"][:60], "contradiction", f"\"{c['words']}\": {c['wrong']}", c["grade"], repair=c["repair"],
                    rule=c["rule"] if c["rule"] in bible.rules else "") for c in answer["contradictions"]]
