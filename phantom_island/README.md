# Phantom Island

The first Terrific Travel adventure (working title): an expedition with a mystery at its centre. The players, alone or together, look for a ship that vanished fifteen years ago and find out why nobody ever found her.

This is an Evennia game directory, created with `evennia --init phantom_island`, separate from
the playground in `../game/`. It has its own database, `secret_settings.py` and `mypy.ini`.

## Documents

| File | What it is |
|---|---|
| [docs/DECISIONS.md](docs/DECISIONS.md) | Settled decisions and development stages. Start here. |
| [docs/GAME_STORY.md](docs/GAME_STORY.md) | The story, structure, characters and clue table (draft). |
| [docs/GAME_AUTHORING.md](docs/GAME_AUTHORING.md) | How to write the story in the YAML files: what goes where, recipes, rules. Spoilers. |
| [docs/GAME_GUIDE.md](docs/GAME_GUIDE.md) | The game from the players' side: how to play. |
| [docs/GAME_INCEPTION.md](docs/GAME_INCEPTION.md) | The design conversation, kept for history. |

## Running

From the repository root, after `uv sync` (see [../BUILD.md](../BUILD.md)):

```powershell
cd phantom_island
uv run evennia migrate      # first time only: creates server/evennia.db3
uv run evennia start        # first start asks for the superuser (admin) account
```

Connect with a browser at <http://localhost:4011>, or with telnet/a MUD client at
`localhost:4010`. The ports are Evennia's defaults plus 10, so this game can run at the same
time as `game/` (4000/4001).

You were right that two tabs with two accounts is the way to do it. Tabs fail because they share the same browser session: you're logged in as Admin on the game's website, and every web client tab in that browser automatically logs in as Admin too. Each player needs a separate browser session.

**To use a second account** on the same computer (for testing and demo) open the second player at `http://127.0.0.1:4011`. The browser treats them as two different sites, each with its own login.

**Switching accounts:** In the web client: type quit. This back at the welcome screen, where connect <name> <password> logs in as someone else. (Logging into the same account twice kicks out the first connection.)

**Using telnet:** Switch on Windows' own telnet (Start → type "Turn Windows features on or off" → check Telnet Client → OK. No restart is needed); Then `telnet localhost 4010` works from any command prompt. To leave, type `quit` in the game. If you get stuck, press `Ctrl+]` and type `quit` at the telnet> prompt.

## Building the world

The world is built from the story content files in [world/content/](world/content/): places,
the ship and the maps, as YAML. On a new database it's built by itself the first time the
server starts. Otherwise, log in as the superuser and type:

```
batchcode build
```

Run it again whenever you've edited a YAML file. Rooms are updated in place, so nobody gets
moved, and the exits are made again from the files. A mistake in a file (an exit to a place
that doesn't exist, a position outside its map...) stops the build with a message naming the
file and the entry.

## Playing stage A1

New characters start in Limbo, which is the title page. Type `begin` to go into the Society
Office. From there:

- walk with compass directions (`se`, `east`...); `look` lists a room's exits;
- on the Quay, `aboard` takes you onto the ship's Deck, the ship's one room (its chart house
  keeps the instruments and books: `look chart house`);
- on the Deck, `sail` says what you can order. From port, give the island's position from the
  chart (`read chart`): `sail to 14 south 40 west`; at sea, `sail west` or
  `sail home`. The voyage is told in a few lines, one every few seconds. The ship won't leave
  while another connected player is still ashore (players in Limbo don't count);
- at the island, `ashore` lands you on Lagoon Beach;
- `map` describes the current map in words (for telnet) and redraws the Map pane.

The web client has three panes: Main (the text), **Map** and **Focus** (the room's picture, a
placeholder card for now). Main shows each command you type in light green after a divider
line, so the log reads as one section per command (login lines with a password aren't shown;
telnet clients show what you type themselves). Another player's turns (what they ask, say,
read or do, their comings and goings) start with a fainter dotted line and a muted first
line, so they sit between your own sections without looking like them. The server tags
those messages (`Character.msg`, and a turn count in `server/conf/inputfuncs.py`). The map switches between the port plan, the *Halcyon*'s sea chart
(with the ship's track) and the island map. Everything in Map and Focus is also in the text.

In stage A1 nothing is gated yet: you can sail straight to the island.

## Playing stage A2

The characters of the story stand in their places, and rooms list them under
"Characters". Talk to them with `ask`:

- `ask barnaby` greets Old Barnaby, who suggests a few topics;
- `ask barnaby about the storm` asks about one (`ask barnaby storm` works too). Words in
  white in an answer are worth asking about next; unknown topics get a polite "don't know";
- with only one person in the room, the name can be left out: `ask about storm`, or just
  `ask storm`. With several, the game asks whom you mean;
- one topic at a time: `ask fairweather about halcyon chart` answers *halcyon* and
  suggests asking about *chart* next;
- `ask` is for the story's characters. Another player gets a pointer to `say`, and
  something to look at (`ask beams`) gets a pointer to `look beams`;
- aboard, `ask hope about longitude` (or `ask ship`) asks the ship herself, the Good Hope;
- everyone in the room hears the conversation.

Who is where (as admin, `teleport Village` and so on gets you there quickly): Mrs. Fairweather in
the Society Office, Old Barnaby on the Quay, Silas Crane in the Market, Elder Ama and Tui
in the Village, Jonah Pike at the Boat Cove.

What they say is in [world/content/characters.yaml](world/content/characters.yaml)
(spoilers!). After editing replies, `reload` is enough; after adding characters or
changing where they stand, also `batchcode build`. In A2 everyone gives their first
answer: Crane doesn't admit the truth yet, and Ama doesn't wait for respect. Those come
with the clues and conditions in A3 and A4.

## Playing stage A3

Clues can now be found, and every clue goes into the expedition's shared **journal**:

- **Two colours carry meaning** (`help colours`): white words are worth following up (ask
  about them, or look at them), yellow words are a clue. A journal line always follows the
  yellow text, and every connected player hears about the new clue.
- `look <something>` looks at things (`look compass`) and at parts of a room
  (`look beams`); `examine <something>` (or `x`) looks closer. Builders still have Evennia's
  own `@examine` (and `ex`).
- **Things**: the compass in the Market (it stays on Crane's stall) and, in the chart house
  on the Deck, the sextant and the chronometer (both stay there), the *Halcyon*'s chart and
  two guide books. `get` and `drop` the portable ones. Carrying a book or the chart shows more of what you look at: the plant
  guide in the Village and at the Spring, the animal guide on the Beach, the chart on the
  Hilltop. Carried things go back to their place when their carrier leaves the game, and
  also when the server starts cold or on `batchcode build`, if their carrier isn't being played.
- Looking at a thing, a detail or a character shows its picture in the Focus pane, or a
  card with its name (`image:` in the content files; every one has a picture since 2026-11-27);
  looking at anything else, a plain `look` or moving on brings back the room's picture.
- `read <thing>` and `use <thing>` are heard by the whole room. The longitude puzzle: at sea,
  `use sextant` (the noon sight), then `read chronometer`. Anyone can do either step.
- `journal` shows the expedition's task, then everything found, one line per clue, in the
  order it was found. `journal sources` adds who found each clue, where and from whom or
  what. A clue confirmed later by another source keeps one entry, and the new source is
  added to it ("again by Admin, Quay, from Old Barnaby").
- Crane tells the truth about the compass once the coral in its hinge (`examine compass`)
  is in the journal. Ama still waits for respect, which comes in A4.
- **Late joiners**: while the ship is away, `begin` puts a new player on the Deck with a
  line about being seasick below. The journal is how they catch up.

Nothing waits for time (DECISIONS.md, 38): the Western Reef is always open ("you wait until
the tide goes out" is part of its text), the birds are there at the charted position in the
evening, and noon is whenever you use the sextant ("you wait for noon").

To try it (spoilers):

```
uv run evennia reload        (new code: a reload is needed, then)
batchcode build              (as admin: places the things)
journal                      → the task, no clues yet
teleport Market
look compass                 → C1
examine compass              → C2
ask crane about compass      → now he admits the truth, C3
teleport Deck
sail to 14 south 40 west     → after the passage, the empty sea, C4
look sky                     → the birds, C6
use sextant
read chronometer             → 40 W: C4 again, confirmed (C5 is measured at the island)
journal
```

What each clue is, and the line it writes in the journal, is in
[world/content/clues.yaml](world/content/clues.yaml). The things are in
[world/content/things.yaml](world/content/things.yaml), and the details of each place in
`places.yaml` and `ship.yaml`. The content check stops the build if a text with a `clue`
has no `[[marked]]` part, if a marked part has no `clue`, or if a clue, thing or flag
doesn't exist.

To start again without resetting the database, use `startover` (developers only):

```
startover                 (says what it would do)
startover yes             (a new expedition: the ship in port)
startover at sea yes      (the ship already at the charted position)
startover island yes      (the ship already at the island)
```

It forgets the journal and the flags, puts the ship where asked, puts every thing back and
sends every player character, online or not, to Limbo; `begin` then leads to the Society
Office, or to the Deck if the ship is away. Accounts and characters are kept. (It isn't
called `reset`: that is Evennia's own command, and it reboots the server.)

## Playing stage A4 (under way)

A4 is built one step at a time (the order is in docs/GAME_INCEPTION.md). Built so far:

- **The 1-degree error** (2026-11-16): the island is at 14 S, 41 W, half a day's sail west
  of the chart's position, so the white terns seen there at dusk can really be flying home
  to it. The chronometer at the island reads 164 minutes after home noon.
- **The report** (`report`, DECISIONS.md, 29 and 32), anywhere and at any moment. `report`
  alone is the case board: the task's three questions, each with the possibilities met so
  far. A possibility opens with the clues that raise it, and the right one never opens
  alone. `report 1 b` answers, `report 2` shows one question. A wrong choice is turned down with a hint; the right one is accepted
  only once the journal holds its proof. One player's answer counts for everyone, and the
  journal shows it under the task. Once all three are answered, every connected player sees
  the epilogue's first page, and `report more` turns the pages.

- **Connection questions** (`think`, DECISIONS.md, 30): once the clues a question needs are
  in the journal, `think` lists it. They link clues and never give the answer. Seven of
  them, in `connections` at the end of [world/content/clues.yaml](world/content/clues.yaml).

- **The council** (`council`, DECISIONS.md, 34 and 35): at the chart's position the
  Ship offers a council, which asks the decision's three parts one at a time (which number
  is wrong, which side, how far), each accepted only once the journal shows it. Where it
  stands is kept in flags (`line_settled`...), so it carries on where it stopped. Orders
  there can be positions: `sail to 14 south 45 west` is read as west. A second council,
  aboard at the island, puts the Society's other two questions together (DECISIONS.md, 37).
  A council that `concludes` report questions shows its conclusion in the report, and ends
  by naming the command that signs it (`report 2 d`): the council guides, the report
  records and signs. Content in [world/content/councils.yaml](world/content/councils.yaml),
  code in `world/council.py`.

- **Find first, reflect later** (DECISIONS.md, 33): a find prints the scene, then one dim,
  indented line for the journal and the notebook together (`world/notices.py`). Nothing
  about the report or `think` is announced then: `journal`, `think` and `report` mark with
  "(new)" what a player hasn't seen there yet, and a pushed hint mentions it. Until Mrs.
  Fairweather's *mission* (or the Ship's *expedition*) sets the `briefed` flag, the journal
  and the report only introduce themselves.

- **Hints** (`hint`, DECISIONS.md, 31): the next step at three levels, a nudge first and
  the exact command last, starting over when something new is found. After 20 commands
  without progress, a hint comes by itself, and 20 later the next level. The Ship speaks aboard, the journal
  elsewhere. The situations are in [world/content/hints.yaml](world/content/hints.yaml).

To try it (spoilers):

```
uv run evennia reload        (new code)
startover island yes         (as admin: the ship at the island)
report                       → the case board: what the Society believes, nothing more
report 1 a                   → turned down, with a hint
teleport Market
examine compass              → the coral, and a quiet line: noted in the journal
report 1                     → now also the deep ocean, and a reef near the island (new)
report 1 d                   → right, but no proof in the journal yet: where to look
```

The choices, the proof each answer needs, and the epilogue are in
[world/content/report.yaml](world/content/report.yaml).

## How it fits together

| Part | Files |
|---|---|
| Story content (YAML) and its typed loader | `world/content/*.yaml`, `world/content.py` |
| World builder (`batchcode build`) | `world/builder.py`, `world/build.py`, `server/conf/at_initial_setup.py` |
| Expedition state (where the ship is, her track, the journal, flags) | `typeclasses/scripts.py` (`Expedition`), `world/expedition.py` |
| Clues, yellow marks and the journal | `world/content/clues.yaml`, `world/clues.py`, `commands/discover.py` (`journal`) |
| Things, details, `look`/`examine`/`read`/`use` | `world/content/things.yaml`, `typeclasses/things.py`, `world/discovery.py`, `commands/discover.py` |
| Late joiners (`begin` while the ship is away) | `typeclasses/exits.py`, `world/ship.py` |
| Hints (`hint`, and pushed after a while without progress) | `world/content/hints.yaml`, `world/hints.py`, `commands/command.py` (the clock) |
| The report and the epilogue (`report`) | `world/content/report.yaml`, `world/report.py`, `commands/report.py` |
| Starting over (`startover`, for developers) | `world/reset.py`, `commands/admin.py` |
| Rooms: land, and the ship's Deck | `typeclasses/rooms.py` |
| Sailing, and the `ashore`/`aboard` exits | `world/ship.py`, `commands/ship.py` (`sail`) |
| Map and Focus panes, `map` command | `world/maps.py`, `world/focus.py`, `commands/explore.py` |
| Focus pictures | `web/static/phantom_island/pictures/`; details, places and the Deck's views are drawn by `tools/draw_pictures.py` (characters and things by hand) |
| Characters and `ask` | `world/content/characters.yaml`, `typeclasses/inhabitants.py`, `world/conversation.py`, `commands/talk.py` |
| Observers (`observer`, `tell`): AI for fun, outside the mystery (DECISIONS.md, 42) | `observers/` (its README is for the kids), `commands/observe.py`, `OBSERVER_MIND` in `server/conf/settings.py` |
| Web client | `web/templates/webclient/webclient.html`, `web/static/webclient/js/plugins/`, `web/static/phantom_island/` (pane styles, map pictures) |

When you change `panes.css` or `panes.js`, bump `ASSET_VERSION` in `webclient.html`; otherwise
browsers keep using their cached copy.

The map code is copied from the playground (`game/world/maps.py`) and changed: maps come from
YAML, the ship is drawn wherever she is, and the room picture goes to the Focus pane instead of
the text scroll.

## Checks

From inside this folder:

```powershell
uv run mypy .
uv run evennia test --settings settings.py .
```

Ruff runs from the repository root and covers all games.

## Status

Stage A1 (island skeleton): 12 places plus the Limbo prologue, the ship with `sail`, and the
Map and Focus panes with placeholder pictures. Tests check that every place can be reached and
that two players aboard see each other.

Stage A2 (scripted inhabitants): six inhabitants and the Ship, 41 scripted topics, and the
`ask` command.

Stage A3 (discovery and the shared journal): 13 clues as data, each written into the one
shared journal with who found it and where, and announced to every connected player. Details
and things to `look` at and `examine`, and things to `read`, `use` and carry: the compass, the
sextant and chronometer (the longitude puzzle, which two players can share), the *Halcyon*'s
chart and two guide books. White marks words to follow up, yellow marks clues. Crane admits
the truth once the coral is found. Late joiners start on the Deck while the ship is away.
Carried things go home when their carrier isn't being played. The Focus pane shows a card for
whatever is being looked at.
Playing it also changed how conversation reads:
- `ask` with only one person around needs no name (`ask halcyon`).
- Several topics at once get one answer and a nudge to ask about the next.
- Players and things to look at get a pointer to `say` or `look`.
- The web client's log now shows turns: each command you type in green after a dashed line,
  and another player's turns after a fainter dotted line.

`startover` (developers only) starts a new expedition without resetting the database,
optionally with the ship already at sea or at the island.

Stage A4 (the mystery and the ending), under way: the chart's error is now 1 degree, and the
`report` with its epilogue, the connection questions (`think`) and the hints (`hint`) are
built. So are the gates: the ship leaves port once Crane has confessed (C3), and on the
island paths are learned (DECISIONS.md, 40): the Village from the Hilltop, the Reef through
Tui, the Cove through Elder Ama, whose respect is named, taught and acknowledged (41). One
clue, one job (39): each answer needs the clues that prove it, and names them. Time is told,
not kept (38). Still to decide: the water casks and `show <thing> to <character>`.
