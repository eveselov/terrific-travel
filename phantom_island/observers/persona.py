"""
Observers' personas: one YAML file each in `observers/personas/`, written to be read and
edited by the players themselves (see observers/README.md).

A file is read again whenever it has changed, so an edit shows in the game at the
observer's next line, without a reload.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PERSONAS_DIR: Path = Path(__file__).parent / "personas"

# What an observer reacts to. `hello` and `bye` are said when it's switched on and off,
# `chat` answers a player's `tell` when no AI is thinking for it, and `mystery` when the
# player asks it about the mystery (it knows nothing, and no AI is asked), `idle` once
# when the player has typed nothing for its `pause` seconds.
EVENTS: tuple[str, ...] = (
    "hello",
    "bye",
    "arrive",
    "found",
    "ask",
    "typo",
    "hint",
    "chat",
    "mystery",
    "idle",
)

# The colours an observer may speak in. Yellow, white and cyan are taken: they carry
# meaning in this game (clues, words to follow up, the report's verdict).
COLOURS: dict[str, str] = {
    "green": "|g",
    "magenta": "|m",
    "blue": "|b",
    "red": "|r",
}
TAKEN_COLOURS: frozenset[str] = frozenset({"yellow", "white", "cyan"})

# Who thinks up an observer's lines: `default` takes the game's setting (OBSERVER_MIND).
MINDS: tuple[str, ...] = ("default", "scripted", "local", "claude")

MIN_CHATTINESS: int = 1
MAX_CHATTINESS: int = 5
# `pause`: 0 (never) or this many seconds, at least: a pause shorter than that is
# someone reading.
MIN_PAUSE: int = 30
MAX_PAUSE: int = 600


class PersonaError(Exception):
    """A persona file that can't be used, with a message a player can act on."""


@dataclass(frozen=True)
class Persona:
    """One observer, as its file describes it."""

    id: str  # the file name without `.yaml`: what players type
    name: str
    colour: str  # an Evennia colour code, from COLOURS
    chattiness: int  # 1 (quiet) to 5 (chatty)
    mind: str  # one of MINDS
    personality: str  # what an AI is told about who it is
    lines: dict[str, tuple[str, ...]]  # ready-made lines per event, used without AI
    pause: int = 0  # seconds without a word from the player before it speaks up; 0: never

    @property
    def file(self) -> str:
        """Where the file is, as players would find it from the game folder."""
        return f"observers/personas/{self.id}.yaml"


# Per persona id: the file's modification time and what was read from it.
_cache: dict[str, tuple[float, Persona]] = {}


def persona_ids() -> list[str]:
    """The ids of all persona files, in alphabetical order."""
    return sorted(path.stem for path in PERSONAS_DIR.glob("*.yaml"))


def load_persona(persona_id: str) -> Persona:
    """The persona in `<persona_id>.yaml`, read again if the file has changed."""
    path: Path = PERSONAS_DIR / f"{persona_id}.yaml"
    if not path.is_file():
        raise PersonaError(f"There is no observer called {persona_id}.")
    changed: float = path.stat().st_mtime
    cached: tuple[float, Persona] | None = _cache.get(persona_id)
    if cached is not None and cached[0] == changed:
        return cached[1]
    try:
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        mark: Any = getattr(error, "problem_mark", None)
        where: str = f" (line {mark.line + 1})" if mark is not None else ""
        raise PersonaError(f"{path.name} isn't written correctly{where}.") from error
    persona: Persona = parse_persona(persona_id, data)
    _cache[persona_id] = (changed, persona)
    return persona


def parse_persona(persona_id: str, data: Any) -> Persona:
    """Check a persona file's data and make a Persona of it."""
    file: str = f"{persona_id}.yaml"
    if not isinstance(data, dict):
        raise PersonaError(f"{file} should be a list of fields, like name: and lines:.")
    name: Any = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise PersonaError(f"{file} needs a name: line.")
    colour_name: str = str(data.get("colour", "green")).strip().lower()
    if colour_name in TAKEN_COLOURS:
        raise PersonaError(
            f"{file}: {colour_name} is taken, it means something in this game. "
            f"Pick one of: {', '.join(COLOURS)}."
        )
    if colour_name not in COLOURS:
        raise PersonaError(f"{file}: colour should be one of: {', '.join(COLOURS)}.")
    chattiness: Any = data.get("chattiness", 3)
    if not isinstance(chattiness, int) or not MIN_CHATTINESS <= chattiness <= MAX_CHATTINESS:
        raise PersonaError(
            f"{file}: chattiness should be a number from {MIN_CHATTINESS} to {MAX_CHATTINESS}."
        )
    mind: str = str(data.get("mind", "default")).strip().lower()
    if mind not in MINDS:
        raise PersonaError(f"{file}: mind should be one of: {', '.join(MINDS)}.")
    personality: Any = data.get("personality", "")
    if not isinstance(personality, str):
        raise PersonaError(f"{file}: personality should be some text.")
    pause: Any = data.get("pause", 0)
    if not isinstance(pause, int) or not (pause == 0 or MIN_PAUSE <= pause <= MAX_PAUSE):
        raise PersonaError(
            f"{file}: pause should be 0 (never) or a number of seconds "
            f"from {MIN_PAUSE} to {MAX_PAUSE}."
        )
    raw_lines: Any = data.get("lines") or {}
    if not isinstance(raw_lines, dict):
        raise PersonaError(f"{file}: lines should list events, like arrive: and found:.")
    unknown: list[str] = [str(key) for key in raw_lines if key not in EVENTS]
    if unknown:
        raise PersonaError(
            f"{file}: lines has {', '.join(unknown)}, which isn't an event. "
            f"The events are: {', '.join(EVENTS)}."
        )
    lines: dict[str, tuple[str, ...]] = {}
    for event, value in raw_lines.items():
        items: list[Any] = value if isinstance(value, list) else [value]
        texts: tuple[str, ...] = tuple(str(item).strip() for item in items if item)
        if texts:
            lines[str(event)] = texts
    return Persona(
        id=persona_id,
        name=name.strip(),
        colour=COLOURS[colour_name],
        chattiness=chattiness,
        mind=mind,
        personality=personality.strip(),
        lines=lines,
        pause=pause,
    )
