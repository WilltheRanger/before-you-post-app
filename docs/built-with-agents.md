# How several AI agents built this together

AI coding agents wrote much of this code, often several at the same time. Four people told them what to build and
decided what goes in. This is how that worked, what the agents caught, and what went wrong.

![A chart of all 107 pull requests as bars, from December 19 to 25. On Monday, December 21, at 8 PM Eastern, 23 were open at once, and 17 of them were merged within 12 minutes. 91 were merged in 24 sittings, 16 were not.](images/pull-requests.jpg)

## How the work was split

- **One job, one thread.** A main chat takes what a person asks for and hands it to the thread that has the job, or
  opens a new one. There were 51: 19 for the design and the site, 11 for plans and research, 10 for the server and its
  tests, 6 for the film, and 5 to keep the repository tidy. 25 of them are from before building opened.
- **Every thread that writes code has its own copy and its own branch,** so several can work at once.
- **Pull requests say what nobody has tried.** 68 of the 107 name something that wasn't tested.

## What held it together

| What | What it is for |
|---|---|
| [AGENTS.md](../AGENTS.md) | The rules every agent reads first: what the app may never show, send or keep, and when to stop and ask a person |
| [decisions.md](decisions.md) | What is settled, and who settled it, so that a new agent doesn't open it again |
| Shared notes | An agent forgets everything when its thread ends. So it writes down what the next one would have to find out again: 58 short notes, a subject each |
| [Made-up answers](../pilot/README.md#quick-start-no-keys) | The server runs without Google, so an agent can try a whole fix for free, as often as it likes |
| [Tests on every pull request](../.github/workflows/tests.yml) | About 2,700, all offline |

**What an agent may not do by itself:** merge, pay for anything, put the server live, delete a branch, open the sealed
test photos, or write to somebody outside. It asks, mostly with two to four choices and one of them recommended, so a yes
takes one tap.

## What they caught

It is hard to doubt your own work, for an agent too. So we had agents try to break what others had built.

- **Photos that passed unseen.** One read the whole server and found five ways in which a photo could pass although
  nobody had looked properly. It showed each one with a small test before it repaired it, and a person merged the repairs
  on December 21:

  | A photo could pass although | The test |
  |---|---|
  | the list of its clues couldn't be read, which counted as "no clues" | [`test_a_reply_we_cannot_read_is_an_error_never_a_photo_without_clues`](../pilot/tests/test_spotter.py) |
  | the map was down, or hadn't been asked about all its names | [`test_with_the_map_down_words_the_phone_read_are_not_waved_through`](../pilot/tests/test_pipeline.py), [`test_every_name_in_the_photo_is_looked_up_in_one_question`](../pilot/tests/test_pipeline.py) |
  | a number plate, a ticket or a code could still be read | [`test_a_plate_tag_ticket_or_code_that_can_still_be_read_fails`](../pilot/tests/test_searchable.py) |
  | an AI had named the suburb or the street next door | [`test_naming_the_suburb_or_street_next_door_is_a_leak_too`](../pilot/tests/test_pipeline.py) |
  | nobody had answered whether the street could be told | [`test_an_unusable_or_missing_street_answer_is_unknown`](../pilot/tests/test_searchable.py) |

  Two days later came [900 fixes of drawings](../pilot/tests/test_never_passes.py) in which any part can fail, come late
  or answer nonsense. They found two more holes.
- **Made-up names that gave homes away.** Every street name we make up says where you don't live. Somebody who had seen
  ten of them could rule out all but 4 of 300 homes. Now 175 are left ([how we measured it](made-up-names.md)).
- **A result that was too good.** On 15 new photos our fix hid more than blur boxes did. We asked the AI again a day
  later, and the lead was gone. So we say everywhere [that they are about even](thursday.md#asked-again-on-december-24).
- **A repair that did harm.** Covering leftover letters looked right on [drawings](../pilot/tests/test_traces.py). On 15
  real photos it helped one, made one worse, and put leaves on a clean water tank. So the next pull request switched it off,
  and a person merged that ([the decision](decisions.md#threat-model-and-rules)). Some old letters stay in, and we say so.

[Everything that got through, and what stops it now](../SECURITY.md)

## What went wrong

- **Building got easier than deciding.** Four finished pull requests never went in, among them a fixer that works in
  airplane mode and a painted new place behind the people. Each took an agent less than two hours. Whether it belongs in
  the app was still a person's call.
- **They write too much.** Left alone, agents fill every screen and document with words. The result screen went back as
  "too word heavy", and it wasn't the only one.
- **Notes spoil a blind test.** An agent that has read our notes can't guess fairly where our photos were taken. So every
  guess in [the main test](thursday.md) comes from a new AI that sees one picture and one question.
- **Branches drift apart.** More than once, two of them changed the same screens on the same day. Now all open branches
  are put together on a throwaway copy and tested before a person is asked for a yes.

## The app works the same way

There, too, several AIs share the work and none has the last word. One finds the clues, one judges them, one paints. Then
our own code reads the result and [decides](../README.md#how-it-works).

Counted on December 25. You won't find the agents in our commits: those carry the name of the person who answers for
them, so we say it here.
