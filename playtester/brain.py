"""The player agent's mind: Claude, playing as the persona (local.py: a local model).

Each turn is one request, built afresh: the persona, the aiKid's notes, the few turns
still remembered and the screen as the aiKid read it. Nothing else reaches the model,
so it knows the game only from its screens. One answer per turn, in a fixed shape
(structured output): what the aiKid thinks, types and feels.
"""

from dataclasses import dataclass
from typing import Literal, Protocol

import anthropic
from anthropic.types.beta import BetaTextBlockParam
from pydantic import BaseModel, Field

from kid import Kid, Seen, Turn

DEFAULT_MODEL: str = "claude-opus-5-5"
# Refused requests are re-run on a substitute model chosen by the API. A kids' game
# should never trip a refusal, but a run shouldn't end on one either.
FALLBACK_BETA: str = "server-side-fallback-2026-07-01"

# US dollars per million tokens (input, output, cache read), as of 2026-11. Only for the
# cost estimate printed during a run; the Console's Usage page has the real figure.
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
# Local models cost nothing; their tokens are priced as the cheapest Claude model, so the
# figure shows the least a Claude run would have cost: what running locally saves.
CHEAPEST_MODEL: str = "claude-haiku-5-5"

Feeling = Literal["curious", "excited", "happy", "proud", "confused", "bored", "frustrated"]


class Move(BaseModel):
    """The aiKid's answer to one screen."""

    thought: str = Field(description="What goes through your head now, said out loud.")
    command: str = Field(description="Exactly what you type next: one line.")
    feeling: Feeling
    noticed: str = Field(description="Something on this screen that looks important, or ''.")
    hard_words: list[str] = Field(description="Words on this screen you didn't understand.")
    notes: str = Field(description="What you keep in your head about this game, short lines.")
    howto: str = Field(description="What you've worked out about how to play, short lines.")
    quit: bool = Field(description="True only if you stop playing now.")


@dataclass
class Spend:
    """Tokens used so far, and what they cost (an estimate)."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    dollars: float = 0.0

    def add(self, model: str, usage: anthropic.types.beta.BetaUsage) -> None:
        self.add_tokens(
            model,
            fresh=usage.input_tokens,
            output=usage.output_tokens,
            cache_write=usage.cache_creation_input_tokens or 0,
            cache_read=usage.cache_read_input_tokens or 0,
        )

    def add_tokens(
        self, model: str, fresh: int, output: int, cache_write: int = 0, cache_read: int = 0
    ) -> None:
        """Count tokens, priced as `model` (a model not in PRICES is priced as the default)."""
        self.input_tokens += fresh + cache_write
        self.output_tokens += output
        self.cache_read_tokens += cache_read
        price_in, price_out, price_cache = PRICES.get(model, PRICES[DEFAULT_MODEL])
        self.dollars += (
            fresh * price_in
            + cache_write * price_in * 1.25
            + cache_read * price_cache
            + output * price_out
        ) / 1_000_000


class Mind(Protocol):
    """What plays the aiKid: Claude (Brain), or a local model (local.LocalBrain)."""

    model: str  # the name shown in the report
    spend: Spend
    cost_note: str  # what the cost figure means, for the console and the report
    unreadable: int  # turns whose answer couldn't be read (local models only)

    def decide(self, kid: Kid, seen: Seen) -> Move: ...

    def debrief(self, kid: Kid, outcome: str) -> str: ...


def system_prompt(kid: Kid) -> str:
    """Who the model is playing, and how its screens and answers work."""
    p = kid.persona
    return f"""\
You are {p.name}, {p.age} years old. {p.about}

{p.experience}

Right now you are playing a computer game. It is a text game: the screen shows text, and \
you play by typing commands. You know nothing about this game except what its screen has \
shown you. Play it the way you really would at {p.age}: you are not a tester, and nobody is \
watching or marking you.

How the screen is shown to you:
- Text the game showed in colour is wrapped in a tag named after the colour, like \
<white>word</white> or <yellow>some words</yellow>. That is only how it looked; nobody has \
told you what the colours mean.
- On a long screen you read only the start. A line like [... 85 more words you didn't \
read ...] marks what you skipped: you know there was more, but not what it said.
- Sometimes your fingers slip, and you see what you really typed.

Each turn, answer with:
- thought: what goes through your head right now, one or two short sentences, the way you \
would say it out loud to a friend sitting next to you.
- command: exactly what you type next, one line, typed the way you would type it.
- feeling: how you feel right now.
- noticed: if something on this screen looks important to you (a clue, something to try, \
someone to talk to), say what in a few words; otherwise ''.
- hard_words: words on this screen you didn't understand, often none.
- notes: what you keep in your head about this game's story so far: people, places, \
things, what you're trying to find out. At most {p.traits.notes_lines} short lines.
- howto: what you've worked out about how to play: which commands work and how to type \
them, how to talk to people, what seems to help when you're stuck. At most \
{p.traits.howto_lines} short lines.
- quit: true only if you would stop playing now; then say why in your thought.

Your notes and howto replace the earlier ones each turn: what you leave out, you forget.

Stay {p.name}: a {p.age}-year-old's words, patience and attention. You may use what you know \
about the real world, as much as someone your age knows, but nothing about this game that \
you could only know from outside it."""


def turn_prompt(kid: Kid, seen: Seen) -> str:
    """This turn's request: notes, the remembered turns, and the screen now."""
    parts: list[str] = [f"Turn {kid.turn_number}."]
    parts.append("Your notes about this game:\n" + (kid.notes or "(nothing yet)"))
    parts.append("Your howto:\n" + (kid.howto or "(nothing yet)"))
    recent: list[Turn] = kid.recent()
    if recent:
        lines: list[str] = ["What happened just before (oldest first):"]
        thinking: set[int] = {turn.number for turn in kid.kept_thoughts()}
        for turn in recent:
            lines.append(f"<screen>\n{turn.seen.text}\n</screen>")
            if turn.number in thinking:
                lines.append(f"You thought: {turn.thought}")
            if not turn.typed and not turn.intended:  # the last screen of an earlier sitting
                lines.append("(You stopped playing here.)")
            elif turn.typed != turn.intended:
                lines.append(f"You typed: {turn.typed}   (you meant: {turn.intended})")
            else:
                lines.append(f"You typed: {turn.typed}")
        parts.append("\n".join(lines))
    elif kid.turn_number == 1:
        parts.append("You have just started the game.")
    if kid.just_back:
        parts.append("You stopped playing for a while, and now you've come back to the game.")
    parts.append(f"Now the screen shows:\n<screen>\n{seen.text}\n</screen>")
    if seen.tired:
        parts.append("You have been playing for a long time, and you're getting tired.")
    if seen.bored:
        parts.append("Nothing new has happened for a while, and you're getting bored.")
    if seen.time_up:
        parts.append(
            "It's getting late: you'll have to stop playing soon. You'd like to stop at a good "
            "moment, when you've just found something out or got somewhere."
        )
    return "\n\n".join(parts)


def debrief_question(kid: Kid, outcome: str) -> str:
    """The question after a sitting: how did it go?"""
    recent: str = "\n".join(
        f"You typed: {turn.typed}. You thought: {turn.thought}" for turn in kid.recent()
    )
    return (
        f"You have stopped playing ({outcome}) after {len(kid.turns)} turns.\n\n"
        f"Your notes about this game:\n{kid.notes or '(nothing)'}\n\n"
        f"Your howto:\n{kid.howto or '(nothing)'}\n\nYour last turns:\n{recent}\n\n"
        "The grown-up who made the game asks you how it went. Answer honestly, in your own "
        "words, in a few short paragraphs: what was fun, what was boring or confusing, "
        "where you got stuck, what you think the game wanted you to do or find out, and "
        "whether you'd play again. Don't answer with JSON this time; just talk."
    )


class Brain:
    """Asks Claude for the aiKid's next move."""

    cost_note: str = "estimate"
    unreadable: int = 0  # structured output: every answer can be read

    def __init__(self, model: str) -> None:
        self.model: str = model
        self.client: anthropic.Anthropic = anthropic.Anthropic()
        self.spend: Spend = Spend()

    def _system(self, kid: Kid) -> list[BetaTextBlockParam]:
        # The same for the whole run, so it is cached once long enough to be.
        return [
            {"type": "text", "text": system_prompt(kid), "cache_control": {"type": "ephemeral"}}
        ]

    def decide(self, kid: Kid, seen: Seen) -> Move:
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            thinking={"type": "adaptive"},
            output_config={"effort": kid.persona.traits.effort},
            system=self._system(kid),
            messages=[{"role": "user", "content": turn_prompt(kid, seen)}],
            output_format=Move,
        )
        self.spend.add(self.model, response.usage)
        if response.stop_reason == "refusal":
            raise RuntimeError("The model declined this turn (stop reason: refusal).")
        if response.parsed_output is None:
            raise RuntimeError(f"No move in the answer (stop reason: {response.stop_reason}).")
        return response.parsed_output

    def debrief(self, kid: Kid, outcome: str) -> str:
        """Afterwards, the aiKid tells the grown-up who made the game how it went."""
        question: str = debrief_question(kid, outcome)
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            thinking={"type": "adaptive"},
            output_config={"effort": kid.persona.traits.effort},
            system=self._system(kid),
            messages=[{"role": "user", "content": question}],
        )
        self.spend.add(self.model, response.usage)
        return "\n".join(block.text for block in response.content if block.type == "text")
