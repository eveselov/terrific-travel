"""
Room

Rooms are simple containers that has no location of their own.

Phantom Island has these room typeclasses:

- `Room`: Limbo and every place in the port and on the island;
- `ShipRoom`: a room aboard the ship, whose view depends on where the ship is;
- `Deck`: the ship's one room (DECISIONS.md, 36), a `ShipRoom` that also carries the `sail`
  command. The chart house, with the instruments and books, is a detail of it.

The rooms are built from the content files by `world/builder.py`, not by hand.
"""

from typing import TYPE_CHECKING, Any

from evennia.objects.objects import DefaultRoom
from evennia.utils.utils import iter_to_str

from world.clues import show_marks
from world.content import CharacterSpec, PositionSpec, load_content
from world.expedition import current_position
from world.focus import render_focus_html
from world.links import link, linked, look_at, short_name
from world.maps import (
    MapLocation,
    MapView,
    build_map_view,
    render_map_html,
    render_no_map_html,
    room_map_location,
    ship_map_location,
    text_map,
)
from world.places import place_id_of

from .inhabitants import Inhabitant
from .objects import ObjectParent

if TYPE_CHECKING:
    from .characters import Character


class Room(ObjectParent, DefaultRoom):
    """
    Rooms are like any Object, except their location is None
    (which is default). They also use basetype_setup() to
    add locks so they cannot be puppeted or picked up.
    (to change that, use at_object_creation instead)

    See mygame/typeclasses/objects.py for a list of
    properties and methods available on all Objects.

    Set by the world builder from the content files:

    - tag `<place id>` in category `place`: which place this room is;
    - tag `<map key>` in category `map` and attribute `map_pos`: where it is on a map;
    - attribute `image`: URL of its picture for the Focus pane (optional).
    """

    ship_kind: str | None = None  # "deck" for the ship's room

    @property
    def place_id(self) -> str | None:
        """The place id from the content files, or None for rooms built by hand."""
        return place_id_of(self)

    @property
    def image_url(self) -> str | None:
        """URL of this room's picture, or None if it has none."""
        url: Any = self.attributes.get("image")
        return str(url) if url else None

    def map_location(self) -> MapLocation | None:
        """Which map this room is on, and where."""
        return room_map_location(self)

    def map_view(self) -> MapView | None:
        """The map seen from this room, or None if it is on no map."""
        location: MapLocation | None = self.map_location()
        if location is None:
            return None
        return build_map_view(self, location, ship_kind=self.ship_kind)

    def map_text(self) -> str:
        """The map seen from this room, in words."""
        return text_map(self.map_view())

    def situation_text(self) -> str:
        """Extra description that depends on where the ship is: here, if she is moored here."""
        place_id: str | None = self.place_id
        if place_id is None:
            return ""
        position: PositionSpec = current_position()
        return position.shore if position.ashore == place_id else ""

    def get_display_desc(self, looker: Any, **kwargs: Any) -> str:
        """
        The description and what depends on the ship's position, in `join_desc`'s order.

        Paragraphs are separated with Evennia's `|/` line break: `format_appearance` squeezes
        blank lines out of the text, but `|/` only becomes a line break after that.

        A white word here is something to look at, and a click on it says so: `look beams`.
        """
        desc: str = super().get_display_desc(looker, **kwargs)
        extra: str = self.situation_text()
        text: str = self.join_desc(desc, extra) if extra else desc
        return linked(text.replace("\n\n", "\n|/"), look_at)

    def join_desc(self, desc: str, extra: str) -> str:
        """The room's own description, then what depends on the ship's position."""
        return f"{desc}\n\n{extra}"

    def get_display_exits(self, looker: Any, **kwargs: Any) -> str:
        """
        `Exits: northwest, northeast, and aboard`, each white and clickable (Vincent's idea,
        2026-12-12), as the game writes exits elsewhere (`go`).
        """
        exits: list[Any] = self.filter_visible(
            self.contents_get(content_type="exit"), looker, **kwargs
        )
        names: list[str] = [
            link(str(exit_obj.key), f"|w{exit_obj.get_display_name(looker, **kwargs)}|n")
            for exit_obj in exits
        ]
        return f"|wExits:|n {iter_to_str(names, endsep=', and')}" if names else ""

    def get_display_characters(self, looker: Any, **kwargs: Any) -> str:
        """
        `Characters: Elder Ama and Tui`: those who can be talked to are white, and a click
        greets them (`ask ama`). The crew while `crew_talk` is off, and other players, stay
        plain: a click on them would lead nowhere (CLAUDE.md, design rule 1).
        """
        characters: list[Any] = self.filter_visible(
            self.contents_get(content_type="character"), looker, **kwargs
        )
        names: list[str] = []
        for character in characters:
            name: str = character.get_display_name(looker, **kwargs)
            spec: CharacterSpec | None = (
                character.spec if isinstance(character, Inhabitant) else None
            )
            if spec is not None and (not spec.crew or load_content().crew_talk):
                name = link(f"ask {short_name(spec.name, spec.aliases)}", f"|w{name}|n")
            names.append(name)
        return f"|wCharacters:|n {iter_to_str(names, endsep=', and')}" if names else ""

    def send_visuals(self, viewer: "Character") -> None:
        """
        Send this room's map and picture to a viewer's web client.

        Text-only clients ignore these messages, so this is safe to call for any viewer.
        """
        self.send_map(viewer)
        viewer.msg(focus=render_focus_html(self.key, self.image_url))

    def send_map(self, viewer: "Character") -> None:
        """Send this room's map to a viewer's web client (again, when a new path opens)."""
        view: MapView | None = self.map_view()
        viewer.msg(map=render_map_html(view) if view is not None else render_no_map_html())


class ShipRoom(Room):
    """
    A room aboard the ship. It never moves: what is seen from it, and which map it shows,
    follow the ship's position (`world/content/ship.yaml`).
    """

    ship_kind = "deck"

    def position_text(self, position: PositionSpec) -> str:
        """What is seen from the ship here; its clue (the empty sea, C4) shows in yellow."""
        return show_marks(position.deck)

    @property
    def image_url(self) -> str | None:
        """The view from the ship where she is (ship.yaml, a position's `image`), else its own."""
        view: str | None = current_position().image
        return view if view is not None else super().image_url

    def map_location(self) -> MapLocation | None:
        """The ship's rooms are wherever the ship is."""
        return ship_map_location(current_position(), load_content())

    def situation_text(self) -> str:
        from world.council import status_line  # late: the council needs the ship's rooms

        seen: str = self.position_text(current_position())
        status: str = status_line()
        return f"{seen}\n{status}" if status else seen

    def join_desc(self, desc: str, extra: str) -> str:
        """
        What is seen from the ship here first, then the ship herself: the Deck's own text
        never changes, and a player who skims stopped before the news (playtest 2026-11-25).
        """
        return f"{extra}\n\n{desc}"


class Deck(ShipRoom):
    """The ship's Deck: the view of sea and sky, the chart house, and where `sail` works."""

    def at_object_creation(self) -> None:
        """Give the Deck its `sail` command (a cmdset on the room, for those in it)."""
        super().at_object_creation()
        self.cmdset.add("commands.ship.DeckCmdSet", persistent=True)
