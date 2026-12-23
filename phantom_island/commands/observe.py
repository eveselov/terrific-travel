"""Commands for the observers: who comments on your play (observers/watch.py)."""

from observers.watch import about, listing, switch_off, switch_on, tell

from .command import Command

OFF: frozenset[str] = frozenset({"off", "away", "bye", "none", "stop"})
# Words that mean "come along", the default: `observer parrot on` is `observer parrot`.
ON: frozenset[str] = frozenset({"on", "along", "come", "start"})


class CmdObserver(Command):
    """
    Ask an observer along: someone who watches you play and comments.

    Usage:
      observer             - who could come along
      observer <name> on   - ask one along, for example: observer parrot on
      observer <name> off  - send one away
      observer off         - send them all away
      observer about       - how yours work, and where their files are

    Observers aren't part of the story and know nothing about the mystery: they are
    only here for the fun. Only you hear yours. Several can come along, and they take
    turns. Talk to them with tell.

    Each observer is a file in the folder observers/personas. Change the file, and
    the observer changes: its name, its colour, how chatty it is, its lines, and what
    its AI is told about who it is.
    """

    key = "observer"
    aliases = ["observers"]
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        words: list[str] = self.args.strip().lower().split()
        offs: list[str] = [word for word in words if word in OFF]
        named: list[str] = [word for word in words if word not in OFF | ON]
        if not named and not offs:
            self.caller.msg(listing(self.caller))
        elif offs:  # `observer off`, `observer parrot off`, `observer off parrot`
            self.caller.msg(switch_off(self.caller, " ".join(named)))
        elif words[0] in ("about", "info"):
            self.caller.msg(about(self.caller))
        else:
            self.caller.msg(switch_on(self.caller, " ".join(named)))


class CmdTell(Command):
    """
    Talk to one of your observers.

    Usage:
      tell <name> <something>
      tell <something>

    It answers, in its own way. Without a name, you talk to the observer you talked
    to last, or the one that came along last. To talk to the people of the story, use
    ask instead.

    Examples:
      tell squawk hello
      tell what do you think of this place?
    """

    key = "tell"
    locks = "cmd:all()"
    help_category = "General"

    def func(self) -> None:
        tell(self.caller, self.args)
