# Qwen3 Model Failure As PlayTester

**Q:** *I am trying to use local models with Max. 0.6B looks helpless. Is it a final verdict on its applicability to the task, or am I missing something?*

```
uv run python playtester/playtester.py phantom_island --persona max --reset --model qwen3-0.6b
Loading qwen3-0.6b...
W1125 18:11:19.774000 18596 Lib\site-packages\torch\distributed\elastic\multiprocessing\redirects.py:29] NOTE: Redirects are currently not supported in Windows or MacOs.
Loading weights: 100%|██████████████████████████████████████████████████████████████| 311/311 [00:00<00:00, 333.72it/s]
[reset] startover yes: New expedition started. The ship's track: port.
Max is playing Phantom Island. Max has about 31 minutes today. Ctrl+C stops.
   1 [curious] > <white>begin</white>  $0.00
       I'm curious about the game and the story of the ship, <cyan>Phantom Island</cyan>!
   2 [curious] > help  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
   3 [curious] > help  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
   4 [curious] > hlp (meant help)  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
   5 [curious] > hlp  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
   6 [curious] > hlp  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
   7 [curious] > hlp  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
   8 [curious] > hlp  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
   9 [curious] > hlp  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!
  10 [curious] > hlp  $0.00
       I'm curious about the game and the story of the ship, Phantom Island!

Max: stopped by you (Ctrl+C).
```

## Claude About Qwen3-0.6B

Mostly yes: 0.6B is too small for this task. But your log also shows two faults in the playtester, and the first would affect any model.

**What went wrong:**

1. **It typed the colour tags.** Turn 1 sent `<white>begin</white>` to the game, which doesn't know that command. The tags are how the program shows colours to the model, and a small model copies them literally. The program should strip tags from what the model types, since no kid would type them. It's a one-line fix that helps every model.
2. **It copied its own past.** The remembered turns include lines like "You typed: hlp (you meant: help)". From turn 5 on, the model just repeats the last command it sees there, typo included, and it repeats its thought word for word. Small models do this: they continue the text in front of them instead of reasoning about it.
3. **The prompt is too much for 0.6B.** A persona, rules for reading the screen, eight answer fields in JSON, and several earlier turns are a lot for a model this size. It manages the JSON format and nothing more.

**What could make small models better:**
- strip tags from commands;
- a much shorter prompt for local models;
- one worked example of a good answer;
- discouraging repetition when the model generates text;
- letting the model think before answering;
- the strongest option: let it *choose* the next command from candidates taken from the screen (the exits, the white words, a few basic commands), the way `llm_lab` ranks intents, instead of writing one.

**Why it's still a verdict on 0.6B:** even with all of that, it would at best follow hints. Spotting false leads, getting confused the way a kid does, and explaining afterwards what was unclear is the reasoning a 0.6B model doesn't have. A multiple-choice player would also be a different test from a kid typing freely. On this PC, 1.7B plays sensibly but takes about 100 seconds a turn on the CPU, and 4B would be slower still.

**The cheap option that works is Haiku 5.5.** A 200-turn run with Max is about 400,000 tokens in at $0.10 per million and 100,000 out at $0.50 per million, so roughly **10 cents a run**. That's an estimate from Max's earlier runs, not a measurement. Haiku is far stronger than any local model here, and runs in seconds a turn:

```cmd
uv run python playtester/playtester.py phantom_island --persona max --reset --model claude-haiku-5-5
```

Local models are still useful for trying the playtester itself, offline and for free.

Shall I make the tag fix? It's small and helps every model. The small-model changes are worth doing only if you want local play for its own sake.

## Claude About Qwen3-1.7B

It is better: 1.7B reads the screen and tries sensible commands. Two things to watch in these five turns, though:

- **It makes things up.** At turn 4 it thinks "I just talked to Mrs. Fairweather", which never happened. What actually happened: it typed `meeting`, which the game accepted as another word for `council`, and got "There's nothing to hold a council about here." It then read that as a conversation. When the kid's thoughts invent events, the report's "confused" and "thought was important" sections get less trustworthy. So check its findings against the transcript, which shows what the game really said.
- **It repeats itself.** Turn 2 repeats `begin` with the same thought word for word. That's the same copying 0.6B did, in a milder form.

**On time:** at about 100 seconds a turn, Max's 30-minute sitting (about 60 turns) will take well over an hour and a half of real time. You can stop it with Ctrl+C at any point, and the report is still written. The interview at the end takes another minute or two. The cost shown stays near $0.00: that's the Haiku-priced figure, so the saving is real but small.

To judge whether 1.7B is useful, compare its report with a Haiku run of the same persona over a similar number of turns. A Haiku run costs about 10 cents by my estimate and finishes in minutes. If the two find the same problems in the game, 1.7B is usable when you're offline. If 1.7B mostly finds its own confusions, Haiku is the better cheap option.

My earlier offer still stands: strip colour tags from commands, which 0.6B tripped over and which helps every model.

## Conclusion about using Qwen3 in PlayTester

**Q:** *I have two questions about that:*

1. *Is it still worth doing? Even Haiku appeared too weak to solve the game, so Qwen3-1.7 will be most likely absolutely helpless, not worth effort.*
2. *Would the change affect the code (in game? in PlayTester?) by making it more complex?*


**1. Is it still worth doing?** No. I'd leave the local models as they are.

- **They can't do the job the playtester is for.** Its job is to find where a kid gets stuck. Haiku is far stronger than Qwen3-1.7B and still never finished. Even with all five changes, 1.7B would at best type sensible commands for a while. It would get stuck long before the parts of the game you need tested, and its being stuck would say nothing about the game.
- **It's slow here.** On this PC, 1.7B takes about 100 seconds a turn on the CPU. A 150-turn run would take over four hours, for findings a $0.10 Haiku run gives better.
- **What they're good for already works:** trying the playtester itself, its telnet, reports, sittings and memory, at no cost. 0.6B does that today: it answers in valid JSON, which is all a plumbing check needs.

**2. Would it make the code more complex?** The game wouldn't change at all; only the playtester would, and some of the changes would cost more than they look:

| Change | Where | Cost |
|---|---|---|
| 1. Think first | already done | none |
| 4. Lower temperature | one number in `local.py` | trivial |
| 2. Shorter prompt with fewer answer fields | a second prompt next to `brain.py`'s | **Splits the prompts.** Local runs would no longer be comparable with Claude runs (DESIGN.md: "same prompts, same limits, so the reports compare"), and the report would lose the fields it builds on (`noticed`, `hard_words`). |
| 3. No repeated "You typed" lines | the turn prompt | Changes what every model sees, Claude too, or splits the prompt again. |
| 5. Choose the command from a list | a new screen parser, plus a different answer format | **The biggest.** The game's screens would need parsing for exits, white words and things. It also changes what is being tested: a kid picking from a menu isn't a kid typing. |

So 4 is free but pointless on its own, and 2, 3 and 5 make the playtester more complex, and less true to its design, for a player that still couldn't finish.

**My recommendation:** leave the local models as they are, as a free way to test the playtester. Mark this list in your notes file as considered and not pursued. If a much stronger small model appears later, the place to try it is already there (`local.MODELS`).

*Clarified 2026-11-28:* "the local models" here are the playtester's own `--model qwen3-0.6b` / `qwen3-1.7b` / `qwen3-4b` option ([local.py](../local.py)), where Qwen3 plays the aiKid instead of Claude. That's the only place Qwen3 is used. The game's characters don't use any model yet (that's the later AI-characters phase, tried out in `llm_lab/`). "A free way to test the playtester" means checking the playtester's own code (telnet, logs, reports, sittings) after a change without paying for API calls. It doesn't mean testing the game. If that check isn't wanted, the option and `local.py` can be removed.