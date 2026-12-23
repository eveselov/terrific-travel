"""
Input functions

Input functions are always called from the client (they handle server
input, hence the name).

This module is loaded by being included in the
`settings.INPUT_FUNC_MODULES` tuple.

All *global functions* included in this module are considered
input-handler functions and can be called by the client to handle
input.

An input function must have the following call signature:

    cmdname(session, *args, **kwargs)

Where session will be the active session and *args, **kwargs are extra
incoming arguments and keyword properties.

A special command is the "default" command, which is will be called
when no other cmdname matches. It also receives the non-found cmdname
as argument.

    default(session, cmdname, *args, **kwargs)

"""

# def oob_echo(session, *args, **kwargs):
#     """
#     Example echo function. Echoes args, kwargs sent to it.
#
#     Args:
#         session (Session): The Session to receive the echo.
#         args (list of str): Echo text.
#         kwargs (dict of str, optional): Keyed echo text
#
#     """
#     session.msg(oob=("echo", args, kwargs))
#
#
# def default(session, cmdname, *args, **kwargs):
#     """
#     Handles commands without a matching inputhandler func.
#
#     Args:
#         session (Session): The active Session.
#         cmdname (str): The (unmatched) command name
#         args, kwargs (any): Arguments to function.
#
#     """
#     pass

from typing import Any

from django.conf import settings
from evennia.server import inputfuncs as _evennia_inputfuncs

from observers.watch import typed_something

# What the web client sends every few minutes to keep the connection open: not a turn.
_IDLE: frozenset[str] = frozenset({str(settings.IDLE_COMMAND), "idle"})


def text(session: Any, *args: Any, **kwargs: Any) -> None:
    """
    Evennia's own text input, after counting the line as a new turn of the player who typed
    it. The count lets the other players' web clients start a new "their turn" block at
    each command they type (see `Character.msg` in typeclasses/characters.py), and their
    observers notice a pause after it (observers/watch.py). The web client's keep-alive
    `idle` isn't a turn.
    """
    puppet: Any = session.puppet
    line: str = str(args[0]).strip() if args else ""
    if puppet is not None and line not in _IDLE:
        puppet.ndb.turn = (puppet.ndb.turn or 0) + 1
        typed_something(puppet)
    _evennia_inputfuncs.text(session, *args, **kwargs)
