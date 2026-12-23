# Observers

Observers watch you play Phantom Island and make funny comments. They are not part of
the story and know nothing about the mystery. They're just there for the fun.

In the game:

| Type | What happens |
|---|---|
| `observer` | See who could come along |
| `observer parrot` | Ask Squawk the parrot along (or `commentator`, or `narrator`) |
| `tell squawk hello` | Say something to Squawk (`tell hello` talks to the one you talked to last) |
| `observer about` | How your observers work, and where their files are |
| `observer parrot off` | Send Squawk away (`observer off` sends them all away) |

Only you hear your observers. Several can come along, but they take turns: after
something happens, at most one of them speaks, and the chattier ones more often. You
can also call an observer by its name: `observer squawk`.

## Make your own observer

Each observer is one file in the `personas` folder: `parrot.yaml` is Squawk. Change
a file, save it, and the observer changes in the game straight away. To make a new
observer, copy a file and give the copy a new name: `pirate.yaml` becomes `observer pirate`.

What goes in the file:

- **name**: what the observer is called.
- **colour**: green, magenta, blue or red. Yellow, white and cyan are taken: they mean
  something in this game.
- **chattiness**: 1 (hardly ever speaks) to 5 (talks all the time).
- **pause**: if you type nothing for this many seconds, the observer says something,
  just once, until you type again. 0 means it never minds.
- **mind**: who thinks up what it says (see below).
- **personality**: who the observer is, written for the AI. This is called a
  **prompt**. Write it as if you were telling an actor who to play.
- **lines**: ready-made lines, a few for each event. The game picks one at random.

The events are:

| Event | When |
|---|---|
| `hello` | You ask the observer along |
| `bye` | You send it away |
| `arrive` | You go somewhere |
| `found` | You find something for the journal |
| `ask` | You talk to someone |
| `typo` | You type something the game doesn't understand |
| `hint` | You ask for a hint |
| `chat` | You `tell` it something |
| `mystery` | You ask it about the mystery (it never knows anything) |
| `idle` | You've typed nothing for a while (see **pause**) |

In a line, `{player}` becomes your name, `{place}` where you went, `{who}` who you
talked to, `{typed}` what you typed (`{typed_loud}` in CAPITALS), and `{said}` what
you told it.

## Minds: with AI and without

- `scripted`: no AI. The observer only says its ready-made lines.
- `local`: a small AI that runs on this computer. It's free, and nothing leaves the
  house. It's not very clever.
- `claude`: Claude, a big AI on the internet. It's much funnier, and it costs a little
  money for each line.
- `default`: whatever the game is set to.

With an AI, the observer makes up new lines from its **personality** and a few of its
ready-made lines, which show the AI its style. The game also gives the AI some rules you
can't change: be kind, keep it short, and never talk about the mystery. If the AI is busy,
too slow, or says something that sounds like a clue, the observer uses one of its
ready-made lines instead.

Things to try:

- Give two copies of the same observer different minds, and play with each. Can you
  tell which one is the AI? How?
- Change one word in the personality ("excited" to "sleepy") and see what changes.
- Make an observer that's the opposite of Max: bored, grumpy, or very, very shy.
