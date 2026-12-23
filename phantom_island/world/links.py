"""
Clickable white words (the grandson's idea, 2026-12-12).

A white word (`|wbeams|n`) is something to follow up. In the web client a click on it sends
the command a player would type for it, as if typed: `look beams` for a word in a room,
`ask fairweather about mission` for a word in Mrs. Fairweather's reply, the command itself
for a written-out command (`|wexamine compass|n`). This uses Evennia's link markup
(`|lc<command>|lt<shown text>|le`): the web client shows a link, telnet clients without MXP
just the white word, so typing still works everywhere. The content files don't change: the
game adds the links when it shows a text, where it knows what kind of text it is.

A click only ever sends a command the text already teaches, so it opens no new way (design
rule 1). A white word whose meaning isn't certain stays a plain white word.
"""

import re
from collections.abc import Callable

from world.content import COMMAND_WORDS, DIRECTION_ALIASES

# A white word already inside a link, or a white word: links are skipped, not linked twice.
_LINK_OR_WHITE: re.Pattern[str] = re.compile(r"(\|lc.*?\|le)|\|w(.+?)\|n", re.DOTALL)
# What a typed command looks like: words, numbers, spaces. No `<someone>`, no `Map:`.
_TYPED: re.Pattern[str] = re.compile(r"[a-z0-9' -]+")
# Words that are a whole command on their own, besides those in COMMAND_WORDS: the exits.
_OWN_COMMANDS: frozenset[str] = frozenset(
    {*DIRECTION_ALIASES, "begin", "start", "inventory", "say", "observer"}
)
# Commands that need an object: alone (`You can |wread|n it`) they are no command yet.
NEEDS_OBJECT: frozenset[str] = frozenset("read examine x use get take drop ask go say".split())
# A command ending with one of these is only its start: the text goes on to say the rest.
_UNFINISHED: frozenset[str] = frozenset({"to", "about"})

# What a white word means here: the command to send, or None to leave it plain.
Meaning = Callable[[str], str | None]


def link(command: str, shown: str) -> str:
    """`shown` as a link that sends `command`."""
    return f"|lc{command}|lt{shown}|le"


def typed(word: str) -> str | None:
    """The white word as a player would type it, or None if it can't be typed as it is."""
    text: str = " ".join(word.split())
    return text.lower() if _TYPED.fullmatch(text.lower()) and text else None


def command_of(word: str) -> str | None:
    """
    The white word as a whole command (`examine compass`, `northeast`, `report 1 a`), or None.
    Headings in white (`Your notebook`) and verbs alone (`read`) are no commands.
    """
    text: str | None = typed(word)
    if text is None:
        return None
    words: list[str] = text.split()
    first: str = words[0]
    if first not in COMMAND_WORDS and first not in _OWN_COMMANDS:
        return None
    if len(words) == 1 and first in NEEDS_OBJECT:
        return None
    if words[-1] in _UNFINISHED:  # `|wsail to|n a latitude and a longitude`
        return None
    return text


def short_name(name: str, aliases: tuple[str, ...]) -> str:
    """
    What a click calls someone or something: the first alias that is a word of the name
    (`hope` for the Good Hope, `chart` for Halcyon's chart), else the name (`tui`, `plant
    guide`). These are the names the hints teach.
    """
    words: list[str] = name.lower().replace(".", "").split()
    return next((alias for alias in aliases if alias in words), name.lower())


def look_at(word: str) -> str | None:
    """In a place's description: a command if written out, else something to look at."""
    command: str | None = command_of(word)
    if command is not None:
        return command
    text: str | None = typed(word)
    return f"look {text}" if text is not None else None


def about_thing(name: str) -> Meaning:
    """In a thing's description: `You can |wread|n it` means `read <the thing>`."""

    def meaning(word: str) -> str | None:
        text: str | None = typed(word)
        if text in NEEDS_OBJECT - {"ask", "go", "say"}:
            return f"{text} {name}"
        return command_of(word)

    return meaning


def ask_about(asked: str, is_topic: Callable[[str], bool]) -> Meaning:
    """
    In what a character says: one of their topics means `ask <them> about <it>`. A command
    written out goes first (`ask hope about birds` names the topic `birds` too), then the
    topics, so a word that is both (`report`) is a topic, as characters.yaml has it.
    """

    def meaning(word: str) -> str | None:
        command: str | None = command_of(word)
        if command is not None and " " in command:
            return command
        text: str | None = typed(word)
        if text is not None and is_topic(text):
            return f"ask {asked} about {text}"
        return command

    return meaning


def linked(text: str, meaning: Meaning = command_of) -> str:
    """The text with its white words as links, where `meaning` gives them a command."""

    def replace(match: re.Match[str]) -> str:
        if match.group(1) is not None:  # already a link
            return match.group(0)
        command: str | None = meaning(match.group(2))
        return link(command, match.group(0)) if command is not None else match.group(0)

    return _LINK_OR_WHITE.sub(replace, text)
