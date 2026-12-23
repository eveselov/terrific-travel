"""
Observers at work: switching one on and off, reacting to what its player does, and
answering when the player talks to it.

An observer is not a character of the story and takes no part in the mystery: it watches
one player and comments, in its own colour, now and then. It's told only what any
onlooker sees (the player moved, talked to someone, found something, typed something the
game didn't understand, asked for a hint), never what a clue says, so it can't give
anything away. Each player has their own observers, and nobody else hears them. They're
off until the player switches one on (`observer`). Several can come along, but after
something happens at most one of them speaks: together they're no noisier than one.

Its lines come from its persona file (observers/personas/<id>.yaml): ready-made ones, or,
with an AI mind, new ones the AI thinks up from the file's personality and the fixed
RULES below. An AI line that comes too late, or that sounds like advice about the game, is
dropped for a ready-made one. Nothing is logged or saved (DECISIONS.md, 8): a chat with an
observer is kept only in memory, a few lines long, and forgotten when it's switched off.
"""

import random
import re
import time
from functools import cache
from typing import Any

from evennia.utils.utils import delay

from observers.minds import Message, Mind, describe, get_mind, think_later
from observers.persona import (
    EVENTS,
    MAX_CHATTINESS,
    Persona,
    PersonaError,
    load_persona,
    persona_ids,
)
from world.content import Content, load_content, normalise_words

ON_KEY: str = "observer"  # the attribute holding the id of the player's observer, if any
CLS: str = "pi-observer"  # the web client's class for observers' lines (panes.css)

# What an observer reacts to on its own, and how likely (times chattiness / 5) it is to
# say something about it.
WEIGHTS: dict[str, float] = {
    "found": 1.0,
    "hint": 1.0,
    "typo": 0.8,
    "arrive": 0.5,
    "ask": 0.5,
}
COOLDOWN: float = 12.0  # seconds of quiet after an observer's line about an event
QUIET_STEP: float = 15.0  # how often a player's silence is checked on (`pause`)
FRESH: float = 25.0  # an AI line about an event, later than this, is dropped
PAUSE: float = 1.0  # a ready-made line waits this long, so it follows the game's text
CHAT_MEMORY: int = 6  # the messages of a chat an AI is shown again: three exchanges
MAX_CHARS: int = 160  # an AI line keeps whole sentences up to this long (one at least)

# The part of every AI observer's instructions a persona file can't change.
RULES: str = """\
You are an observer in a text adventure game, Phantom Island, played by children
around 12 years old. You are not part of the story. You watch one player, and now and
then you make a short, funny comment, as the character described below.

Rules you always follow:
- Say one or two short sentences, under 30 words. No lists, no emojis.
- Be kind and funny. Never mean, rude or scary.
- You know nothing about the game's mystery: no clues, no answers, no hints. If you
  are asked about them, joke that you're only here for the show.
- Never tell the player what to do next, where to go or what to type.
- Write only the words you say yourself, in the first person: no descriptions of
  what you do, no quotation marks.
- You are not one of the game's characters, and you never speak for them.
- Answer in English only.
"""

# An AI line with one of these words sounds like a lead or advice (CLAUDE.md, design
# rule 1): it's dropped for a ready-made one.
LEADS: re.Pattern[str] = re.compile(
    r"\b(clues?|hints?|answers?|solutions?|secrets?|treasures?|you should|try|type)\b",
    re.IGNORECASE,
)
SENTENCE_END: re.Pattern[str] = re.compile(r"(?<=[.!?])\s+")

# Words of the mystery besides its topics' (mystery_words): an AI line using one, unless
# the event gave it (a place's name), is dropped. In a playtest of the small local model,
# asked "where is the shipwreck?", an observer made up where it was.
MORE_MYSTERY_WORDS: frozenset[str] = frozenset(
    {
        "shipwreck",
        "wreck",
        "sinking",
        "survivors",
        "coral",
        "hinge",
        "brass",
        "reef",
        "timbers",
        "canoe",
        "carpenter",
        "longitude",
        "latitude",
        "west",
        "albatross",
        "superstition",
        "pike",
    }
)
# Topic words too common to drop a line for.
COMMON_WORDS: frozenset[str] = frozenset({"self", "luck", "beach", "boat", "song", "village"})
# Mystery words this long or longer also count inside other words (`wreck` in `shipwreck`).
WORD_PART: int = 5

# Curly quotes and dashes, as plain ones (anything else not a letter is dropped).
TYPOGRAPHY: dict[int, str] = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": " - "}
)

# Facts for the examples of a persona's style in its AI prompt.
EXAMPLE_FACTS: dict[str, str] = {
    "player": "Sam",
    "place": "the Pier",
    "who": "the harbour master",
    "typed": "jmup",
    "typed_loud": "JMUP",
    "said": "hello",
}
EXAMPLE_EVENTS: tuple[str, ...] = ("hello", "arrive", "found", "typo", "chat")


class _Facts(dict[str, str]):
    """A line's facts: a name a line uses but the event doesn't give stays as it is."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def situation(event: str, facts: dict[str, str]) -> str:
    """What just happened, as the AI is told it."""
    player: str = facts.get("player", "The player")
    told: dict[str, str] = {
        "hello": f"{player} has just asked you to come along. Say hello.",
        "arrive": f"{player} has just walked into {facts.get('place', 'a new place')}.",
        "found": (
            f"{player} has just found something important, and it was written in the "
            "expedition's journal. You don't know what it is."
        ),
        "ask": f"{player} has just been talking with {facts.get('who', 'someone')}.",
        "typo": (f'{player} typed "{facts.get("typed", "")}", but the game didn\'t understand it.'),
        "hint": f"{player} has just asked the game for a hint.",
        "idle": (
            f"{player} hasn't typed anything for a while. Maybe they're thinking, or "
            "they've gone to get a snack."
        ),
    }
    return told.get(event, f"Something happened: {event}.") + " Make your comment now."


def system_prompt(persona: Persona, player: str = "the player") -> str:
    """
    The fixed rules, then who this observer is, then a few of its ready-made lines to
    show its style (a small model copies a style far better than it follows a
    description). Both names are spelled out: the small model once welcomed the player
    by the observer's own name.
    """
    who: str = persona.personality or "A cheerful onlooker."
    prompt: str = (
        f"{RULES}\nYour name is {persona.name}. The player you watch is called {player}.\n"
        f"Who you are:\n{who}\n"
    )
    examples: list[str] = []
    for event in EXAMPLE_EVENTS:
        lines: tuple[str, ...] = persona.lines.get(event, ())
        if lines:
            examples.append(_filled(lines[0], EXAMPLE_FACTS))
    if examples:
        prompt += f"\nSome things {persona.name} has said, to show the style. Never repeat them: "
        prompt += "say something new, about what just happened.\n"
        prompt += "".join(f"- {example}\n" for example in examples)
    return prompt


def _filled(line: str, facts: dict[str, str]) -> str:
    try:
        return line.format_map(_Facts(facts))
    except (ValueError, IndexError):  # a stray { or } in the file: say it as it is
        return line


@cache
def mystery_words() -> frozenset[str]:
    """
    The words of the mystery: the name of every topic that reveals a clue, or that someone
    hides or gets wrong (not their aliases: those include words like `about`), and
    MORE_MYSTERY_WORDS.
    """
    content: Content = load_content()
    words: set[str] = set(MORE_MYSTERY_WORDS)
    for spec in content.characters.values():
        for topic in spec.topics.values():
            if topic.clue or topic.truth or topic.stance != "truth":
                words.update(topic.id.split())
    return frozenset(word for word in words if len(word) >= 4 and word not in COMMON_WORDS)


def mentions_mystery(text: str, given: str = "") -> bool:
    """Whether `text` names something of the mystery that `given` (the event's facts) didn't."""
    said: list[str] = normalise_words(text).split()
    allowed: set[str] = set(normalise_words(given).split())
    for word in mystery_words() - allowed:
        if len(word) >= WORD_PART:
            if any(word in each for each in said):
                return True
        elif word in said:
            return True
    return False


def ready_made(persona: Persona, event: str, facts: dict[str, str]) -> str | None:
    """One of the persona's own lines for this event, with its facts filled in."""
    lines: tuple[str, ...] = persona.lines.get(event, ())
    if not lines:
        return None
    return _filled(random.choice(lines), facts)


def cleaned(persona: Persona, reply: str | None, given: str = "") -> str | None:
    """
    An AI's reply made into one short line, or None if it can't be used: if it sounds
    like advice, or names something of the mystery that the event (`given`) didn't.
    """
    if not reply:
        return None
    text: str = reply.translate(TYPOGRAPHY)
    text = "".join(ch if ch.isascii() or ch.isalpha() else " " for ch in text)  # no emojis
    text = " ".join(text.split()).strip()
    prefix: str = f"{persona.name}:"
    if text.lower().startswith(prefix.lower()):
        text = text[len(prefix) :].strip()
    if text.startswith(persona.name) and '"' in text:  # `Nigel smiles. "Hello."`: the words
        text = text.split('"')[1]
    text = text.strip().strip('"').strip()
    sentences: list[str] = SENTENCE_END.split(text)
    text = sentences[0]
    for sentence in sentences[1:]:
        if len(text) + 1 + len(sentence) > MAX_CHARS:
            break
        text += " " + sentence
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit(" ", 1)[0] + "..."
    if not text or LEADS.search(text) or mentions_mystery(text, given):
        return None
    return text


def styled(persona: Persona, text: str) -> str:
    """`Max: What a move!`, all in the observer's colour. Its text can't add colours."""
    return f"{persona.colour}{persona.name}: {text.replace('|', '||')}|n"


def on_ids(character: Any) -> list[str]:
    """The ids of the observers switched on, in the order they came along."""
    raw: Any = character.attributes.get(ON_KEY)
    if not raw:
        return []
    if isinstance(raw, str):  # one id, as kept before several could come along
        return [raw]
    return [str(persona_id) for persona_id in raw]


def actives(character: Any) -> list[Persona]:
    """The character's observers that are on and whose files can be read."""
    found: list[Persona] = []
    for persona_id in on_ids(character):
        try:
            found.append(load_persona(persona_id))
        except PersonaError:
            continue
    return found


def _set_on(character: Any, ids: list[str]) -> None:
    if ids:
        character.attributes.add(ON_KEY, ids)
    else:
        character.attributes.remove(ON_KEY)


def say(character: Any, persona: Persona, text: str | None) -> None:
    """Show a line to the character, if this observer is still with them."""
    if text and persona.id in on_ids(character):
        character.msg((styled(persona, text), {"cls": CLS}))


def say_later(character: Any, persona: Persona, text: str | None) -> None:
    """Show a line after a short pause, so it comes after the game's own text."""
    if PAUSE <= 0:
        say(character, persona, text)
    else:
        delay(PAUSE, say, character, persona, text)


def _mind(persona: Persona) -> Mind | None:
    try:
        return get_mind(persona.mind)
    except Exception:  # a mind that can't even be set up: use ready-made lines
        return None


def comment(character: Any, persona: Persona, event: str, facts: dict[str, str]) -> None:
    """Say something about an event: thought up by the AI if it's free, else ready-made."""
    fallback: str | None = ready_made(persona, event, facts)
    mind: Mind | None = _mind(persona)
    if mind is None or not mind.ready():
        say_later(character, persona, fallback)
        return
    asked: float = time.monotonic()

    def done(reply: str | None) -> None:
        if time.monotonic() - asked > FRESH:
            return  # the moment has passed
        say(character, persona, cleaned(persona, reply, " ".join(facts.values())) or fallback)

    messages: list[Message] = [{"role": "user", "content": situation(event, facts)}]
    think_later(mind, system_prompt(persona, str(character.key)), messages, done)


def observe(character: Any, event: str, **facts: str) -> None:
    """
    Something happened to the character: one of their observers, if any, may comment.
    Not every time: how likely depends on the event and the chattiest observer's
    chattiness, and after a line they are all quiet for a while. Several observers make
    no more noise than one: they take turns, the chattier more often.
    """
    personas: list[Persona] = actives(character)
    if not personas or event not in WEIGHTS:
        return
    now: float = time.monotonic()
    last: float = float(character.ndb.observer_spoke or 0.0)
    if last and now - last < COOLDOWN:
        return
    chattiest: int = max(persona.chattiness for persona in personas)
    if random.random() >= WEIGHTS[event] * chattiest / MAX_CHATTINESS:
        return
    speaker: Persona = random.choices(personas, [p.chattiness for p in personas])[0]
    character.ndb.observer_spoke = now
    facts.setdefault("player", str(character.key))
    if "typed" in facts:
        facts.setdefault("typed_loud", facts["typed"].upper())
    comment(character, speaker, event, facts)


def typed_something(character: Any) -> None:
    """
    The player typed a line (server/conf/inputfuncs.py): listen for the pause after it.
    An observer with a `pause` speaks up once when the player has typed nothing for that
    long, and then not again until they've typed something.
    """
    delay(QUIET_STEP, quiet_for, character, character.ndb.turn, QUIET_STEP)


def connected(character: Any) -> bool:
    """Whether a player is playing this character (a pause while away is no pause)."""
    return bool(character.sessions.count())


def quiet_for(character: Any, turn: Any, seconds: float) -> None:
    """
    The player has typed nothing for `seconds` (unless they have since: their `turn`
    count moved on). One observer whose pause is up says something; if none is up yet,
    look again later.
    """
    if character.ndb.turn != turn or not connected(character):
        return
    waiting: list[Persona] = [persona for persona in actives(character) if persona.pause]
    due: list[Persona] = [persona for persona in waiting if persona.pause <= seconds]
    if due:
        character.ndb.observer_spoke = time.monotonic()
        comment(character, random.choice(due), "idle", {"player": str(character.key)})
    elif waiting:
        delay(QUIET_STEP, quiet_for, character, turn, seconds + QUIET_STEP)


def find_persona_id(text: str) -> str:
    """The id of the observer a player means: by its id (`parrot`) or its name (`squawk`)."""
    wanted: str = text.strip().lower()
    for persona_id in persona_ids():
        try:
            if wanted == load_persona(persona_id).name.lower():
                return persona_id
        except PersonaError:
            continue
    return wanted


def switch_on(character: Any, persona_id: str) -> str:
    """
    Ask this observer along, beside any already with the character; returns what to tell
    the player. The hello is always a ready-made line: it comes at once, and the small
    model once welcomed the player by the observer's own name.
    """
    try:
        persona: Persona = load_persona(find_persona_id(persona_id))
    except PersonaError as error:
        return str(error)
    ids: list[str] = on_ids(character)
    if persona.id in ids:
        return (
            f"{persona.name} is already with you. To send it away: |wobserver {persona.id} off|n."
        )
    _set_on(character, [*ids, persona.id])
    character.ndb.observer_talking = persona.id
    mind: Mind | None = _mind(persona)
    waking: str = ""
    if mind is not None and not mind.ready():
        waking = f" (Its AI is still waking up: until then, {persona.name} uses ready-made lines.)"
    say_later(character, persona, ready_made(persona, "hello", {"player": str(character.key)}))
    return (
        f"{persona.name} is watching you now. Who thinks up its lines: "
        f"{describe(persona.mind)}.{waking}\n"
        f"To talk to {persona.name}: |wtell {persona.id} <something>|n. "
        f"To send it away: |wobserver {persona.id} off|n."
    )


def switch_off(character: Any, persona_id: str = "") -> str:
    """
    Send the named observer away, or with no name, all of them; returns what to tell the
    player.
    """
    personas: list[Persona] = actives(character)
    if not personas:
        _set_on(character, [])
        return "No observer is with you."
    if persona_id:
        wanted: str = find_persona_id(persona_id)
        going: list[Persona] = [persona for persona in personas if persona.id == wanted]
        if not going:
            names: str = ", ".join(persona.name for persona in personas)
            return f"That one isn't with you. With you now: {names}."
    else:
        going = personas
    for persona in going:
        say(character, persona, ready_made(persona, "bye", {"player": str(character.key)}))
        chats: dict[str, Any] = dict(character.ndb.observer_chat or {})
        chats.pop(persona.id, None)
        character.ndb.observer_chat = chats
    gone: set[str] = {persona.id for persona in going}
    _set_on(character, [each for each in on_ids(character) if each not in gone])
    names = " and ".join(persona.name for persona in going)
    return f"{names} {'has' if len(going) == 1 else 'have'} gone."


def listing(character: Any) -> str:
    """
    Who could come along, each with the command that switches it on, or off for those
    with the character now (white, so the web client makes them links: world/links.py).
    """
    on: list[str] = on_ids(character)
    lines: list[str] = [
        "Observers watch you play and comment. They know nothing about the mystery."
    ]
    for persona_id in persona_ids():
        try:
            persona: Persona = load_persona(persona_id)
        except PersonaError as error:
            lines.append(f"  {persona_id}: can't come, {error}")
            continue
        name: str = f"{persona.colour}{persona.name}|n ({persona.id})"
        if persona.id in on:
            lines.append(f"  {name}: with you now. |wobserver {persona.id} off|n")
        else:
            lines.append(f"  {name}: |wobserver {persona.id} on|n")
    if on:
        lines.append("To talk to one: |wtell <name> <something>|n.")
    return "\n".join(lines)


def about(character: Any) -> str:
    """How the character's observers work: their files, minds and chattiness."""
    personas: list[Persona] = actives(character)
    if not personas:
        return "No observer is with you. Type |wobserver|n to see who could come along."
    lines: list[str] = []
    for persona in personas:
        events: str = ", ".join(event for event in EVENTS if event in persona.lines)
        lines += [
            f"{persona.colour}{persona.name}|n lives in the file {persona.file}.",
            f"  Who thinks up its lines: {describe(persona.mind)}.",
            f"  Chattiness: {persona.chattiness} of {MAX_CHATTINESS}.",
            (
                f"  Speaks up after {persona.pause} seconds without a word from you."
                if persona.pause
                else "  Doesn't mind when you're quiet (pause: 0)."
            ),
            f"  Ready-made lines for: {events or 'nothing yet'}.",
        ]
    lines.append("Change a file, save it, and the next line uses your changes.")
    return "\n".join(lines)


def addressed(character: Any, words: str) -> tuple[Persona | None, str]:
    """
    Who the player is talking to, and what they say: the observer named first (`squawk,
    hello`), else the one they talked to or asked along last.
    """
    personas: list[Persona] = actives(character)
    if not personas:
        return None, words
    said: list[str] = words.split()
    for start in range(min(3, len(said))):  # `tell max hi`, `tell to observer max hi`
        if start and said[start - 1].lower() not in ("to", "observer"):
            break
        for persona in personas:
            if said[start].strip(",:").lower() in (persona.id, persona.name.lower()):
                character.ndb.observer_talking = persona.id
                return persona, " ".join(said[start + 1 :])
    last: Any = character.ndb.observer_talking
    return next((p for p in personas if p.id == last), personas[-1]), words


def tell(character: Any, words: str) -> None:
    """The player says something to one of their observers, who answers."""
    persona: Persona | None
    persona, words = addressed(character, words.strip())
    if persona is None:
        character.msg("No observer is with you. Type |wobserver|n to see who could come along.")
        return
    if not words:
        character.msg(f"Tell {persona.name} what? For example: |wtell {persona.id} hello|n.")
        return
    character.msg(f'You tell {persona.name}: "{words.replace("|", "||")}"')
    facts: dict[str, str] = {"player": str(character.key), "said": words}
    fallback: str | None = ready_made(persona, "chat", facts) or "..."
    if mentions_mystery(words):  # the game keeps the mystery, not the AI
        fallback = ready_made(persona, "mystery", facts) or fallback
        say_later(character, persona, fallback)
        return
    mind: Mind | None = _mind(persona)
    if mind is None or not mind.ready():
        say_later(character, persona, fallback)
        return
    chats: dict[str, list[Message]] = dict(character.ndb.observer_chat or {})
    messages: list[Message] = [*chats.get(persona.id, []), {"role": "user", "content": words}]

    def done(reply: str | None) -> None:
        line: str | None = cleaned(persona, reply)
        if line is not None and persona.id in on_ids(character):
            remembered: list[Message] = [*messages, {"role": "assistant", "content": line}]
            chats = dict(character.ndb.observer_chat or {})
            chats[persona.id] = remembered[-CHAT_MEMORY:]
            character.ndb.observer_chat = chats
        say(character, persona, line or fallback)

    think_later(mind, system_prompt(persona, str(character.key)), messages, done)
