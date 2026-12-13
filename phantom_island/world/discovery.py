"""
Discovery: looking at details and things (`look beams`), looking closer (`examine compass`),
reading and using things (`read chronometer`, `use sextant`).

What each shows comes from the content files: details from `places.yaml` (and, seen from the
Deck, from the ship's current position in `ship.yaml`), things from `things.yaml`. Whatever
reveals a clue writes it into the shared journal (`world/clues.py`).

Looking is private: only the looker reads it (the journal line still goes to everyone).
Reading and using are heard by the whole room, like conversations, so players working
together share a noon sight.
"""

from typing import Any

from evennia.objects.objects import DefaultCharacter
from evennia.utils.ansi import strip_ansi

from typeclasses.inhabitants import Inhabitant
from typeclasses.rooms import Deck, Room, ShipRoom
from typeclasses.things import Thing
from world import notices
from world.clues import discover, show_marks, unseen
from world.content import (
    ActionSpec,
    CharacterSpec,
    Content,
    LookSpec,
    PlaceSpec,
    PositionSpec,
    Reveal,
    StepSpec,
    ThingSpec,
    find_look,
    load_content,
    match_words,
    names_whole,
    normalise_words,
)
from world.expedition import current_position, get_expedition
from world.focus import render_focus_html
from world.links import Meaning, about_thing, linked, short_name
from world.links import look_at as look_at_word
from world.notebook import learn
from world.places import all_things, place_id_of

VERBS: tuple[str, ...] = ("read", "use")


def things_at_hand(caller: Any) -> list[Thing]:
    """The things the caller carries, then the things in their room."""
    found: list[Thing] = [obj for obj in caller.contents if isinstance(obj, Thing)]
    location: Any = caller.location
    if location is not None:
        found.extend(obj for obj in location.contents if isinstance(obj, Thing))
    return [thing for thing in found if thing.spec is not None]


def carried_ids(caller: Any) -> set[str]:
    """The thing ids of everything the caller carries."""
    return {obj.thing_id for obj in caller.contents if isinstance(obj, Thing) and obj.thing_id}


def find_thing_at_hand(caller: Any, text: str) -> Thing | None:
    """The thing at hand the caller means, or None."""
    candidates: list[tuple[Thing, tuple[str, ...]]] = []
    for thing in things_at_hand(caller):
        spec: ThingSpec | None = thing.spec
        if spec is not None:
            candidates.append((thing, spec.look.words))
    return match_words(text, candidates)


def location_details(caller: Any) -> list[LookSpec]:
    """The details of the caller's room, and from the Deck, those of the ship's position."""
    location: Any = caller.location
    if not isinstance(location, Room):
        return []
    content: Content = load_content()
    details: list[LookSpec] = []
    place: PlaceSpec | None = content.places.get(location.place_id or "")
    if place is not None:
        details.extend(place.details.values())
    if isinstance(location, Deck):
        details.extend(current_position().details.values())
    elif content.from_shore is not None and place is not None:
        if current_position().ashore == place.id:  # the ship lies off this shore
            details.append(content.from_shore)
    return details


def nothing_more(caller: Any, text: str) -> str | None:
    """
    The safety net for `look` (playtest 2026-11-22): something the room's description names
    but that has no detail of its own isn't "not found". It answers that there's nothing
    more to see, or None if the description doesn't name it.
    """
    location: Any = caller.location
    wanted: str = normalise_words(text)
    if not isinstance(location, Room) or not wanted:
        return None
    seen: str = normalise_words(strip_ansi(location.get_display_desc(caller)))
    if f" {wanted} " not in f" {seen} ":
        return None
    return f"You take a good look at the {wanted}, but there's no more to it than you've seen."


def show_look(
    caller: Any,
    look: LookSpec,
    close: bool,
    title: str,
    image: str | None = None,
    thing: str | None = None,
) -> None:
    """
    Show a detail or thing to the caller, and write any clue it reveals into the journal.
    The Focus pane shows its picture, or a card with its `title` (DECISIONS.md, 16: whatever
    is being examined), until the caller looks around or moves on.

    A click on a white word in a detail looks at it; in a thing (`thing` is its short name),
    a white verb acts on the thing (`You can |wread|n it`: `read chronometer`).
    """
    meaning: Meaning = about_thing(thing) if thing is not None else look_at_word
    first: Reveal = look.close if close and look.close is not None else look.desc
    carried: set[str] = carried_ids(caller)
    things: dict[str, ThingSpec] = load_content().things
    # Each part shown, with what showed it, for the journal: "the beams", and "the beams,
    # with the plant guide" for what a carried book adds.
    shown: list[tuple[Reveal, str]] = [(first, f"the {title}")]
    shown.extend(
        (extra, f"the {title}, with the {things[thing_id].name}")
        for thing_id, extra in look.extras.items()
        if thing_id in carried
    )
    caller.msg("\n\n".join(linked(show_marks(reveal.text), meaning) for reveal, _ in shown))
    picture: str | None = image if image is not None else look.image
    caller.msg(focus=render_focus_html(title[:1].upper() + title[1:], picture))
    found: set[str] = set()
    with notices.together():
        for reveal, source in shown:
            if reveal.clue is not None and reveal.clue not in found:
                found.add(reveal.clue)
                discover(reveal.clue, caller, source)
        for reveal, source in shown:
            learn(caller, reveal.teaches, source)  # looking is private: only the looker learns


def look_at(caller: Any, text: str, close: bool = False) -> bool:
    """
    `look <text>` (or, with `close`, `examine <text>`) at a thing or a detail.

    Returns False if there is no such thing or detail here, so the default `look` can try
    (for characters, exits and anything else).
    """
    thing: Thing | None = find_thing_at_hand(caller, text)
    detail: LookSpec | None = find_look(text, location_details(caller))
    # A whole name wins over one word of another: `chart house` is the chart house, not the
    # chart (playtest 2026-11-25: the guides on its shelf were never seen).
    if thing is not None and detail is not None and thing.spec is not None:
        if names_whole(text, detail.words) and not names_whole(text, thing.spec.look.words):
            thing = None
    if thing is not None and thing.spec is not None:
        spec: ThingSpec = thing.spec
        show_look(
            caller, spec.look, close, spec.name, spec.image, short_name(spec.name, spec.aliases)
        )
        return True
    if detail is not None:
        show_look(caller, detail, close, detail.id)
        return True
    return False


WELCOME_KEY: str = "aboard:welcome"  # `seen` once a player has met the crew


def notice_surroundings(caller: Any) -> None:
    """
    After the caller saw their room: a place may set a flag when someone arrives (the
    Hilltop's view of the village smoke, DECISIONS.md, 40); on the Deck, the view may reveal
    a clue (C4).
    """
    place_id: str | None = place_id_of(caller.location) if caller.location is not None else None
    place: PlaceSpec | None = load_content().places.get(place_id) if place_id else None
    if place is not None and place.sets is not None:
        get_expedition().set_flag(place.sets)
    if isinstance(caller.location, Deck):
        welcome: str | None = load_content().welcome
        if welcome is not None and unseen(caller, [WELCOME_KEY]):  # the crew, once
            caller.msg(show_marks(welcome))
            get_expedition().mark_seen(caller.id, [WELCOME_KEY])
        position: PositionSpec = current_position()
        if position.clue is not None:
            discover(position.clue, caller)


def _outcome(caller: Any, action: ActionSpec) -> Reveal:
    """What an action does here and now, remembering any flag it sets."""
    step: StepSpec | None = None
    if isinstance(caller.location, ShipRoom):
        step = action.at.get(current_position().id)
    if step is None:
        if action.default.sets is not None:
            get_expedition().set_flag(action.default.sets)
        return action.default
    if not get_expedition().met(step.needs):
        return Reveal(text=step.otherwise or step.text, clue=None)
    if step.sets is not None:
        get_expedition().set_flag(step.sets)
    return step.reveal


def act(caller: Any, verb: str, text: str) -> bool:
    """`read <thing>` or `use <thing>`. Returns True if something happened."""
    if not text.strip():
        caller.msg(f"What do you want to {verb}?")
        return False
    thing: Thing | None = find_thing_at_hand(caller, text)
    spec: ThingSpec | None = thing.spec if thing is not None else None
    if spec is None:
        caller.msg(f"You don't see any '{text.strip()}' here.")
        return False
    action: ActionSpec | None = spec.read if verb == "read" else spec.use
    if action is None:
        caller.msg(f"You can't {verb} the {spec.name}.")
        return False
    location: Any = caller.location
    place_id: str | None = location.place_id if isinstance(location, Room) else None
    if action.only_in is not None and place_id != action.only_in:
        caller.msg(show_marks(action.elsewhere or f"You can't {verb} the {spec.name} here."))
        return False

    # One `together()` for the whole action: what a flag it sets makes happen (a path, a
    # council's proof) is told after the scene, not before it.
    with notices.together():
        outcome: Reveal = _outcome(caller, action)
        caller.msg(f"You {verb} the {spec.name}.")
        text_shown: str = show_marks(outcome.text)
        if location is not None:
            location.msg_contents(
                f"{caller.key} {verb}s the {spec.name}.", exclude=[caller], from_obj=caller
            )
            location.msg_contents(text_shown, from_obj=caller)
        else:
            caller.msg(text_shown)
        watching: list[Any] = []
        if location is not None:
            watching = [
                c
                for c in location.contents_get(content_type="character")
                if c is not caller and not isinstance(c, Inhabitant)
            ]
        if outcome.clue is not None:
            discover(outcome.clue, caller, f"the {spec.name}")
        learn(caller, outcome.teaches, f"the {spec.name}", watching)
    return True


def return_things_home(character: Any) -> list[Thing]:
    """Put the things a character carries back in their places. Returns them."""
    returned: list[Thing] = []
    for obj in list(character.contents):
        if isinstance(obj, Thing) and obj.home is not None:
            obj.move_to(obj.home, quiet=True, move_type="teleport")
            returned.append(obj)
    return returned


def carried_by_a_player(thing: Thing) -> bool:
    """True if the thing is in the hands of a character someone is playing right now."""
    carrier: Any = thing.location
    if carrier is None or isinstance(carrier, Room):
        return False
    return bool(carrier.sessions.count())


def return_stray_things() -> list[Thing]:
    """
    Put back every thing carried by a character nobody is playing: one whose player left
    while the server was down, or who never logged out properly (DECISIONS.md, 6b: no dead
    ends). Returns the things moved.
    """
    returned: list[Thing] = []
    for thing in all_things():
        if not isinstance(thing, Thing) or thing.home is None:
            continue
        if isinstance(thing.location, Room) or carried_by_a_player(thing):
            continue
        thing.move_to(thing.home, quiet=True, move_type="teleport")
        returned.append(thing)
    return returned


def show_focus_for(caller: Any, target: Any) -> None:
    """
    After `look <target>` at something that isn't a thing or a detail: a character gets
    their picture (or a card with their name) in the Focus pane; anything else (an exit,
    the room itself) brings back the room's picture, so the pane never shows something the
    player has stopped looking at.
    """
    if isinstance(target, Inhabitant):
        spec: CharacterSpec | None = target.spec
        image: str | None = spec.image if spec is not None else None
        caller.msg(focus=render_focus_html(str(target.key), image))
        return
    if isinstance(target, DefaultCharacter):  # another player
        caller.msg(focus=render_focus_html(str(target.key), None))
        return
    location: Any = caller.location
    if isinstance(location, Room):
        location.send_visuals(caller)
