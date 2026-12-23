"""
Tests for the observers: their persona files, and how they comment and answer.

Run from the game directory with `uv run evennia test --settings settings.py .`
No AI runs here: a test either uses ready-made lines only, or a fake mind that answers at
once.
"""

from collections.abc import Callable
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, patch

from evennia.utils.test_resources import EvenniaTest

from commands.default_cmdsets import AccountCmdSet, CharacterCmdSet
from commands.observe import CmdObserver
from observers import watch
from observers.minds import Message, parse_choice
from observers.persona import (
    COLOURS,
    Persona,
    PersonaError,
    load_persona,
    parse_persona,
    persona_ids,
)
from world.links import linked

REQUIRED_LINES: tuple[str, ...] = (
    "hello",
    "bye",
    "arrive",
    "found",
    "typo",
    "chat",
    "mystery",
    "idle",
)


def persona(**changes: Any) -> Persona:
    """A small persona for tests, with every event's line given."""
    data: dict[str, Any] = {
        "name": "Max",
        "colour": "green",
        "chattiness": 5,
        "mind": "scripted",
        "personality": "A commentator.",
        "lines": {
            "hello": "Hello, {player}!",
            "bye": "Bye!",
            "arrive": "Into {place}!",
            "found": "Found it!",
            "ask": "Talking to {who}!",
            "typo": "{typed_loud}?",
            "hint": "Time-out!",
            "chat": "You said {said}.",
        },
    }
    data.update(changes)
    return parse_persona("max", data)


class TestPersonaFiles(TestCase):
    def test_every_persona_file_reads(self) -> None:
        ids: list[str] = persona_ids()
        self.assertIn("parrot", ids)
        for persona_id in ids:
            found: Persona = load_persona(persona_id)
            for event in REQUIRED_LINES:
                self.assertIn(event, found.lines, f"{persona_id}.yaml: no {event} lines")
            self.assertTrue(found.personality, f"{persona_id}.yaml: no personality")

    def test_every_ready_made_line_fills_in(self) -> None:
        facts: dict[str, str] = {
            "player": "Sam",
            "place": "the Market",
            "who": "Tui",
            "typed": "jmup",
            "typed_loud": "JMUP",
            "said": "hello",
        }
        for persona_id in persona_ids():
            for event, lines in load_persona(persona_id).lines.items():
                for line in lines:
                    filled: str = line.format_map(facts)
                    self.assertNotIn("{", filled, f"{persona_id}.yaml, {event}: {line}")

    def test_colours_with_a_meaning_are_refused(self) -> None:
        for colour in ("yellow", "white", "cyan"):
            with self.assertRaisesRegex(PersonaError, "taken"):
                persona(colour=colour)
        self.assertEqual(persona(colour="Magenta").colour, COLOURS["magenta"])

    def test_mistakes_are_explained(self) -> None:
        with self.assertRaisesRegex(PersonaError, "chattiness"):
            persona(chattiness=9)
        with self.assertRaisesRegex(PersonaError, "isn't an event"):
            persona(lines={"dance": "Wheee"})
        with self.assertRaisesRegex(PersonaError, "mind"):
            persona(mind="genius")
        with self.assertRaisesRegex(PersonaError, "name"):
            persona(name="")
        with self.assertRaisesRegex(PersonaError, "no observer"):
            load_persona("nobody-at-all")

    def test_an_observer_can_be_called_by_its_name(self) -> None:
        self.assertEqual(watch.find_persona_id("Squawk"), "parrot")
        self.assertEqual(watch.find_persona_id("parrot"), "parrot")

    def test_pauses_are_checked(self) -> None:
        self.assertEqual(persona(pause=60).pause, 60)
        self.assertEqual(persona().pause, 0)
        for wrong in (10, 9999, "soon"):
            with self.assertRaisesRegex(PersonaError, "pause"):
                persona(pause=wrong)

    def test_mind_settings(self) -> None:
        self.assertEqual(parse_choice("local:1.7b").detail, "1.7b")
        self.assertEqual(parse_choice("Claude").kind, "claude")
        self.assertEqual(parse_choice("wizard").kind, "scripted")


class TestLines(TestCase):
    def test_ready_made_lines_fill_in_what_they_know(self) -> None:
        max_: Persona = persona(lines={"arrive": "{player} into {place}, {nobody}!"})
        line: str | None = watch.ready_made(max_, "arrive", {"player": "Sam", "place": "Pier"})
        self.assertEqual(line, "Sam into Pier, {nobody}!")
        self.assertIsNone(watch.ready_made(max_, "found", {}))
        stray: Persona = persona(lines={"hint": "Oops {"})
        self.assertEqual(watch.ready_made(stray, "hint", {}), "Oops {")

    def test_ai_replies_are_kept_short(self) -> None:
        max_: Persona = persona()
        self.assertEqual(
            watch.cleaned(max_, 'Max: "What a move! Incredible! Jim, look at that!"'),
            "What a move! Incredible! Jim, look at that!",
        )
        long_reply: str = "Wow " * 100
        cut: str | None = watch.cleaned(max_, long_reply)
        assert cut is not None
        self.assertLessEqual(len(cut), watch.MAX_CHARS + 3)
        story: str = "Rrrawk! " + "Crackers for everyone on the whole island, please! " * 5
        self.assertEqual(
            watch.cleaned(max_, story),
            "Rrrawk! " + " ".join(["Crackers for everyone on the whole island, please!"] * 3),
        )
        self.assertIsNone(watch.cleaned(max_, ""))
        self.assertIsNone(watch.cleaned(max_, None))

    def test_ai_replies_that_sound_like_advice_are_dropped(self) -> None:
        max_: Persona = persona()
        for reply in (
            "Maybe the clue is in the cave!",
            "Try asking the old sailor!",
            "You should go north.",
            "Type look, folks!",
        ):
            self.assertIsNone(watch.cleaned(max_, reply), reply)
        self.assertEqual(watch.cleaned(max_, "Country roads!"), "Country roads!")

    def test_ai_replies_about_the_mystery_are_dropped(self) -> None:
        max_: Persona = persona()
        self.assertIsNone(watch.cleaned(max_, "The shipwreck is near the edge of the forest."))
        self.assertIsNone(watch.cleaned(max_, "I bet the Halcyon's compass is magic!"))
        self.assertEqual(watch.cleaned(max_, "Lovely weather today!"), "Lovely weather today!")
        # what the event said may be repeated: the place is its name, not a lead
        self.assertEqual(
            watch.cleaned(max_, "Into the Western Reef!", "Sam the Western Reef"),
            "Into the Western Reef!",
        )

    def test_only_the_spoken_words_are_kept(self) -> None:
        narrator: Persona = persona(name="Nigel")
        self.assertEqual(
            watch.cleaned(narrator, 'Nigel smiled gently. "What a fine explorer. Truly."'),
            "What a fine explorer. Truly.",
        )
        self.assertEqual(watch.cleaned(narrator, "Splendid! \U0001f389"), "Splendid!")

    def test_the_prompt_shows_the_style(self) -> None:
        prompt: str = watch.system_prompt(persona())
        self.assertIn(watch.RULES, prompt)
        self.assertIn("- Into the Pier!", prompt)

    def test_lines_cannot_add_colours(self) -> None:
        self.assertEqual(watch.styled(persona(), "a |rred|n word"), "|gMax: a ||rred||n word|n")


class ObserverTest(EvenniaTest):
    """With ready-made lines said at once, and every chance of speaking taken."""

    def setUp(self) -> None:
        super().setUp()
        self.max: Persona = persona()
        self.squawk: Persona = parse_persona(
            "parrot",
            {
                "name": "Squawk",
                "colour": "red",
                "chattiness": 1,
                "lines": {"bye": "Bye-bye!", "chat": "Rrrawk!"},
            },
        )
        for target, value in (
            ("observers.watch.PAUSE", 0),
            ("observers.watch.load_persona", MagicMock(side_effect=self._persona)),
            ("observers.watch.random.random", MagicMock(return_value=0.0)),
            ("observers.watch.find_persona_id", MagicMock(side_effect=lambda text: text)),
        ):
            patcher: Any = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.mind: Any = None
        mind_patch: Any = patch("observers.watch.get_mind", side_effect=lambda _m: self.mind)
        mind_patch.start()
        self.addCleanup(mind_patch.stop)
        self.sent: list[str] = []
        self.char1.msg = self._record

    def _persona(self, persona_id: str) -> Persona:
        if persona_id == "parrot":
            return self.squawk
        return self.max

    def _record(self, text: Any = None, **_kwargs: Any) -> None:
        self.sent.append(text[0] if isinstance(text, tuple) else str(text))

    def said(self) -> list[str]:
        """What the observer said (lines in its colour), since the last call."""
        lines: list[str] = [text for text in self.sent if text.startswith(self.max.colour)]
        self.sent.clear()
        return lines


class TestCommandNames(TestCase):
    def test_tell_means_only_talking_to_an_observer(self) -> None:
        # Evennia's `page` had the alias `tell` too: `tell` matched two commands
        names: list[tuple[str, ...]] = [
            (cmd.key, *cmd.aliases)
            for cmdset in (AccountCmdSet(), CharacterCmdSet())
            for cmd in cmdset.commands
        ]
        self.assertEqual([each[0] for each in names if "tell" in each], ["tell"])
        self.assertIn(("page",), names)


class TestScripted(ObserverTest):
    def test_off_by_default(self) -> None:
        watch.observe(self.char1, "found")
        self.assertEqual(self.said(), [])

    def test_switching_on_and_off(self) -> None:
        told: str = watch.switch_on(self.char1, "max")
        self.assertIn("Max is watching you now", told)
        self.assertIn("ready-made lines", told)
        self.assertEqual(self.said(), [f"|gMax: Hello, {self.char1.key}!|n"])
        self.assertIn("Max has gone", watch.switch_off(self.char1))
        self.assertEqual(self.said(), ["|gMax: Bye!|n"])
        watch.observe(self.char1, "found")
        self.assertEqual(self.said(), [])
        self.assertIn("No observer", watch.switch_off(self.char1))

    def test_several_can_come_along(self) -> None:
        watch.switch_on(self.char1, "max")
        self.assertIn("already with you", watch.switch_on(self.char1, "max"))
        self.assertIn("Squawk is watching you now", watch.switch_on(self.char1, "parrot"))
        self.assertEqual(watch.on_ids(self.char1), ["max", "parrot"])
        self.sent.clear()
        self.assertIn("Squawk has gone", watch.switch_off(self.char1, "parrot"))
        self.assertIn("|rSquawk: Bye-bye!|n", self.sent)
        self.assertEqual(watch.on_ids(self.char1), ["max"])
        self.assertIn("isn't with you. With you now: Max", watch.switch_off(self.char1, "parrot"))
        watch.switch_on(self.char1, "parrot")
        self.assertIn("Max and Squawk have gone", watch.switch_off(self.char1))
        self.assertEqual(watch.on_ids(self.char1), [])

    def test_several_take_turns(self) -> None:
        watch.switch_on(self.char1, "max")
        watch.switch_on(self.char1, "parrot")
        self.said()
        self.sent.clear()
        with patch("observers.watch.random.choices", return_value=[self.max]) as choices:
            watch.observe(self.char1, "found")
        self.assertEqual(self.said(), ["|gMax: Found it!|n"])  # one line only
        self.assertEqual(choices.call_args.args[1], [5, 1])  # the chattier more often
        watch.observe(self.char1, "found")
        self.assertEqual(self.sent, [])  # both quiet for a while

    def test_a_pause_gets_one_line(self) -> None:
        self.max = persona(pause=60, lines={"idle": "Quiet, folks..."})
        watch.switch_on(self.char1, "max")
        watch.switch_on(self.char1, "parrot")  # Squawk has no pause: it never minds
        self.char1.ndb.turn = 7
        self.sent.clear()
        with (
            patch("observers.watch.connected", return_value=True),
            patch("observers.watch.delay") as later,
        ):
            watch.quiet_for(self.char1, 7, 45)  # not yet: look again in a while
            self.assertEqual(self.sent, [])
            self.assertEqual(later.call_args.args[2:], (self.char1, 7, 45 + watch.QUIET_STEP))
            later.reset_mock()
            watch.quiet_for(self.char1, 7, 60)
            self.assertEqual(self.said(), ["|gMax: Quiet, folks...|n"])
            later.assert_not_called()  # once per pause
            watch.quiet_for(self.char1, 6, 60)  # the player has typed since
            self.assertEqual(self.sent, [])
        with patch("observers.watch.connected", return_value=False):
            watch.quiet_for(self.char1, 7, 60)  # gone: no pause
        self.assertEqual(self.sent, [])

    def test_tell_goes_to_the_one_named_or_the_last(self) -> None:
        watch.switch_on(self.char1, "max")
        watch.switch_on(self.char1, "parrot")
        self.sent.clear()
        watch.tell(self.char1, "hello")  # Squawk came along last
        self.assertIn('You tell Squawk: "hello"', self.sent[0])
        watch.tell(self.char1, "to observer max hello")
        watch.tell(self.char1, "and you?")  # Max was talked to last
        watch.tell(self.char1, "the weather")  # no name: the words as they are
        self.assertEqual(
            self.said(),
            [
                "|gMax: You said hello.|n",
                "|gMax: You said and you?.|n",
                "|gMax: You said the weather.|n",
            ],
        )

    def observer_command(self, args: str) -> None:
        command: CmdObserver = CmdObserver()
        command.caller = self.char1
        command.args = args
        command.func()

    def test_the_command_takes_on_and_off_either_side(self) -> None:
        self.observer_command("max on")
        self.assertEqual(watch.on_ids(self.char1), ["max"])
        self.observer_command("off max")
        self.assertEqual(watch.on_ids(self.char1), [])
        self.observer_command("on max")
        self.observer_command("max off")
        self.assertEqual(watch.on_ids(self.char1), [])
        self.sent.clear()
        self.observer_command("on")
        self.assertIn("Observers watch you play", self.sent[0])

    def test_the_list_offers_on_or_off(self) -> None:
        with patch("observers.watch.persona_ids", return_value=["max"]):
            self.assertIn("|wobserver max on|n", watch.listing(self.char1))
            watch.switch_on(self.char1, "max")
            listed: str = watch.listing(self.char1)
        self.assertIn("with you now. |wobserver max off|n", listed)
        self.assertIn("|lcobserver max off|lt", linked(listed))  # a link in the web client

    def test_comments_and_then_keeps_quiet_a_while(self) -> None:
        watch.switch_on(self.char1, "max")
        self.said()
        watch.observe(self.char1, "arrive", place="the Pier")
        self.assertEqual(self.said(), ["|gMax: Into the Pier!|n"])
        watch.observe(self.char1, "found")
        self.assertEqual(self.said(), [])  # too soon after the last line
        self.char1.ndb.observer_spoke = 1.0  # long ago
        watch.observe(self.char1, "typo", typed="jmup")
        self.assertEqual(self.said(), ["|gMax: JMUP?|n"])

    def test_chattiness_decides_how_often(self) -> None:
        watch.switch_on(self.char1, "max")
        self.said()
        with patch("observers.watch.random.random", return_value=0.6):
            watch.observe(self.char1, "arrive", place="the Pier")  # 0.5 * 5/5 = 0.5
            self.assertEqual(self.said(), [])
            watch.observe(self.char1, "found")  # 1.0 * 5/5 = 1.0
            self.assertEqual(self.said(), ["|gMax: Found it!|n"])

    def test_tell(self) -> None:
        watch.tell(self.char1, "hello")
        self.assertIn("No observer", self.sent[-1])
        watch.switch_on(self.char1, "max")
        self.said()
        watch.tell(self.char1, "max, nice day")
        self.assertIn('You tell Max: "nice day"', self.sent[0])
        self.assertEqual(self.said(), ["|gMax: You said nice day.|n"])

    def test_the_mystery_is_not_for_observers(self) -> None:
        self.max = persona(lines={"chat": "Chat!", "mystery": "No idea!"})
        watch.switch_on(self.char1, "max")
        self.said()
        watch.tell(self.char1, "where is the wreck?")
        self.assertEqual(self.said(), ["|gMax: No idea!|n"])


class FakeMind:
    """A mind that answers at once with the next of its replies."""

    label: str = "a fake AI"

    def __init__(self, *replies: str) -> None:
        self.replies: list[str] = list(replies)
        self.asked: list[list[Message]] = []

    def ready(self) -> bool:
        return True

    def think(self, system: str, messages: list[Message]) -> str:
        assert watch.RULES in system
        self.asked.append(messages)
        return self.replies.pop(0)


def at_once(
    mind: FakeMind, system: str, messages: list[Message], done: Callable[[str | None], None]
) -> None:
    done(mind.think(system, messages))


class TestThinking(ObserverTest):
    def setUp(self) -> None:
        super().setUp()
        patcher: Any = patch("observers.watch.think_later", at_once)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_ai_comments_and_falls_back_on_advice(self) -> None:
        self.mind = FakeMind("WHAT a move!", "Now try the cave!")
        watch.switch_on(self.char1, "max")
        self.assertEqual(self.said(), [f"|gMax: Hello, {self.char1.key}!|n"])  # ready-made
        self.char1.ndb.observer_spoke = 1.0
        watch.observe(self.char1, "arrive", place="the Pier")
        self.assertEqual(self.said(), ["|gMax: WHAT a move!|n"])
        self.assertIn("walked into the Pier", self.mind.asked[-1][0]["content"])
        self.char1.ndb.observer_spoke = 1.0
        watch.observe(self.char1, "found")
        self.assertEqual(self.said(), ["|gMax: Found it!|n"])  # the ready-made line
        self.assertNotIn("clue", self.mind.asked[-1][0]["content"].lower())

    def test_a_chat_remembers_a_few_lines(self) -> None:
        self.mind = FakeMind("One.", "Two.", "Three.", "Four.")
        watch.switch_on(self.char1, "max")
        for words in ("a", "b", "c", "d"):
            watch.tell(self.char1, words)
        self.assertEqual(self.said()[-1], "|gMax: Four.|n")
        last: list[Message] = self.mind.asked[-1]
        self.assertEqual(last[-1], {"role": "user", "content": "d"})
        self.assertEqual(len(last), watch.CHAT_MEMORY + 1)
        self.assertEqual(last[0], {"role": "user", "content": "a"})
        self.assertIn("max", self.char1.ndb.observer_chat)
        watch.switch_off(self.char1)
        self.assertEqual(self.char1.ndb.observer_chat, {})

    def test_a_late_answer_is_dropped(self) -> None:
        self.mind = FakeMind("Too late!")
        watch.switch_on(self.char1, "max")
        self.said()
        self.char1.ndb.observer_spoke = 1.0
        with patch("observers.watch.FRESH", -1.0):
            watch.observe(self.char1, "found")
        self.assertEqual(self.said(), [])
