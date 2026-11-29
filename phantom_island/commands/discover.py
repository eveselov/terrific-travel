"""Commands for discovering things: looking, examining, reading, using, and the journal."""

from typing import Any

from evennia.commands.default.general import CmdGet as DefaultCmdGet
from evennia.commands.default.general import CmdLook as DefaultCmdLook

from typeclasses.rooms import Room
from typeclasses.things import Thing
from world.clues import journal_sources_text, journal_text, think_text
from world.discovery import act, look_at, nothing_more, notice_surroundings, show_focus_for
from world.hints import hint
from world.notebook import READ_IT, notebook_text, sources_text
from world.ways import where_is_thing

from .command import Command


class CmdGet(DefaultCmdGet):
    """
    Pick something up and carry it with you.

    Usage:
      get <thing>
      take <thing>
      pick up <thing>

    Some things can be carried: a book or the chart ashore.
    Put them down again with drop. inventory (or i) shows what you carry.

    Examples:
      get sextant
      take chart
      get guides
    """

    aliases = ["grab", "take", "pick up"]
    help_category = "General"

    def func(self) -> None:
        """
        As Evennia's get, and a plural (`get guides`) takes every one of them here. What
        the caller already carries is said so, not "Could not find" (playtest 2026-11-26:
        a player who had the chart concluded she hadn't).
        """
        caller: Any = self.caller
        group: list[Any] = self.plural_group()
        if group:
            for obj in group:
                self.args = str(obj.key)
                super().func()
            return
        here: Any = caller.location
        if (
            here is not None
            and self.args.strip()
            and not caller.search(self.args, location=here, quiet=True)
        ):
            carried: list[Any] = list(
                caller.search(self.args, location=caller, quiet=True)
            ) or self.plural_group(caller)
            if carried:
                names: list[str] = [str(obj.get_display_name(caller)) for obj in carried]
                listed: str = " and ".join(f"the {name}" for name in names)
                caller.msg(f"You already have {listed}. (|winventory|n shows what you carry.)")
                return
            elsewhere: str | None = where_is_thing(caller, self.args)  # and the way there
            if elsewhere is not None:
                caller.msg(elsewhere)
                return
        super().func()

    def plural_group(self, where: Any = None) -> list[Any]:
        """
        The things here (or in `where`) a plural means, when nothing is called by that word
        itself: `get guides` takes the plant guide and the animal guide (playtest
        2026-11-25).
        """
        caller: Any = self.caller
        place: Any = caller.location if where is None else where
        words: list[str] = [w for w in self.args.lower().split() if w not in ("the", "both", "all")]
        if not words or not words[-1].endswith("s") or place is None:
            return []
        if caller.search(self.args, location=place, quiet=True):
            return []
        kind: str = " ".join([*words[:-1], words[-1][:-1]])  # `guides` -> `guide`
        found: list[Any] = []
        for obj in place.contents:
            if not isinstance(obj, Thing) or obj.spec is None or not obj.spec.portable:
                continue
            names: list[str] = [str(obj.key).lower()]
            names.extend(str(alias).lower() for alias in obj.aliases.all())
            if any(name.endswith(kind) for name in names):
                found.append(obj)
        return found


class CmdLook(DefaultCmdLook):
    """
    Look around, or at something.

    Usage:
      look
      look <something>
      watch <something>

    Words shown in white in a description are worth a look, or a question. Some things show
    more to someone carrying the right book or chart.

    Examples:
      look
      look compass
      look beams
    """

    aliases = ["l", "ls", "watch"]  # `watch sky`, as the texts say (playtest 2026-11-22)
    help_category = "General"

    def func(self) -> None:
        caller: Any = self.caller
        text: str = self.args.strip()
        if not text:
            super().func()
            location: Any = caller.location
            if isinstance(location, Room):  # back from a thing's card to the room's picture
                location.send_visuals(caller)
            notice_surroundings(caller)
            return
        if look_at(caller, text):  # a thing or a detail of the room
            return
        # Named in the description but with no detail of its own: no "Could not find".
        if not caller.search(text, quiet=True):
            plain: str | None = nothing_more(caller, text)
            if plain is not None:
                self.msg(plain)
                return
        # A thing of the game that is somewhere else: where it is, and the way there.
        if not caller.search(text, quiet=True):
            elsewhere: str | None = where_is_thing(caller, text)
            if elsewhere is not None:
                self.msg(elsewhere)
                return
        # Anything else (a character, an exit...): as Evennia's own look does, then the
        # Focus pane follows what was looked at.
        target: Any = caller.search(text)
        if not target:
            return
        self.msg(text=(caller.at_look(target), {"type": "look"}), options=None)
        show_focus_for(caller, target)


class CmdExamine(Command):
    """
    Take a closer look at something.

    Usage:
      examine <something>
      x <something>

    Like look, but closer: sometimes you notice more.

    Example:
      examine compass
    """

    key = "examine"
    aliases = ["x"]
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        target: str = self.args.strip()
        if not target:
            self.caller.msg("What do you want to examine? (For example: |wexamine compass|n)")
            return
        if not look_at(self.caller, target, close=True):
            elsewhere: str | None = where_is_thing(self.caller, target)
            self.caller.msg(elsewhere or f"You don't see any '{target}' here.")


class CmdRead(Command):
    """
    Read something: a book, a chart, an instrument's scale.

    Usage:
      read <something>

    Everyone in the room hears what you read out.

    Examples:
      read plant guide
      read chronometer
    """

    key = "read"
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        act(self.caller, "read", self.args)


class CmdUse(Command):
    """
    Use something, such as an instrument.

    Usage:
      use <something>

    Everyone in the room sees what happens.

    Example:
      use sextant
    """

    key = "use"
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        act(self.caller, "use", self.args)


class CmdJournal(Command):
    """
    Read the expedition's journal.

    Usage:
      journal
      journal all
      journal sources

    The journal starts with the expedition's task. Every clue anyone in the
    expedition finds is written below it. Clues are shown in yellow when you find
    them. Once a clue has proved what it was for, it moves down to the used ones,
    in grey. journal all shows every clue in full. journal sources shows who
    found each clue, where, and from whom or what, so you can compare what
    different sources said.
    """

    key = "journal"
    aliases = ["notes", "clues"]
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        if self.args.strip().lower() in ("sources", "source", "who"):
            self.caller.msg(journal_sources_text(self.caller))
        elif self.args.strip().lower() in ("all", "full", "everything"):
            self.caller.msg(journal_text(self.caller, everything=True))
        else:
            self.caller.msg(journal_text(self.caller))


class CmdHint(Command):
    """
    Get a hint: what the expedition could do next.

    Usage:
      hint

    The first hint is a gentle nudge. Type hint again for a clearer one, and a
    third time for exactly what to type. Once the expedition finds something new,
    the hints start gently again. Aboard, the Good Hope gives the hint; anywhere else,
    you think it over with the journal.
    """

    key = "hint"
    aliases = ["stuck"]
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        hint(self.caller)


class CmdThink(Command):
    """
    Think about what the expedition has found.

    Usage:
      think
      think <word>       (only the questions about it: think compass, think 2)

    When clues in the journal fit together, a question about them comes up:
    how far do seabirds fly, what else could a ship's oak be used for... The
    game won't answer these questions. Talk them over, or ask someone who
    might know. Under each question are the ideas from your notebook that
    help, and where to learn the ones you don't have yet. Working them out
    helps with the report.
    """

    key = "think"
    aliases = ["wonder", "questions"]
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        self.caller.msg(think_text(self.caller, self.args))


class CmdNotebook(Command):
    """
    Read your notebook: the ideas you've learned about how the world works.

    Usage:
      notebook
      notebook sources

    The journal holds the expedition's clues, shared by everyone. Your notebook is
    your own: how latitude works, why coral grows only under the sea... An entry
    grows as you learn more about it, from people, books, and doing things yourself.
    notebook sources shows who taught you what, and who else knows it.
    """

    key = "notebook"
    aliases = ["knowledge", "ideas"]
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        self.caller.attributes.add(READ_IT, True)  # no more "Type notebook" hints
        if self.args.strip().lower() in ("sources", "source", "who"):
            self.caller.msg(sources_text(self.caller))
        else:
            self.caller.msg(notebook_text(self.caller))
