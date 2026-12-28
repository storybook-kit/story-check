"""The script and series checkers: a story's text and its place in the timeline, against the bible."""
from __future__ import annotations

import re

from .bible import within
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


def check_series(bible):
    """Every story, and their order: `number` rises with the date."""
    out, last = [], None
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
