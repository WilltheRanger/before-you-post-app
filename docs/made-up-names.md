# Made-up names that say little

A street sign in a photo gets another name, and only one that no street within 25 miles of you has, so that it can't
lead to a neighbour. But our code is public, and whoever knows it can turn that rule round: this home is not near a
street of that name. On December 24 we attacked our own names that way.

## The hole

Until then a sign got one of 839 ordinary names, such as Elm Dr. We drew 600 homes the way Americans live, a big town
more often than a small one, and asked the server's [map](../pilot/README.md#the-map) which names are free around each.
Half of the homes pick the names below, the other 300 try them. The attacker sees several photos by one person, each
with another made-up name, and has our code and the same map.

| Names seen | Homes left of 300, until December 24 | Homes left since then |
|---:|---:|---:|
| 1 | 154 | 284 |
| 2 | 82 | 270 |
| 5 | 17 | 230 |
| 10 | 4 | 175 |

Signs in the style of another country were worse: some homes had none of our British names free, because High Street
and Park Road are all over America.

## The repair

- **Names that hardly any area has.** Each of the 304 American names is still a real street in many towns, but at least
  90 of 100 homes have none within 25 miles, so knowing that you have none says next to nothing. The names for signs
  in the style of another country were picked again by the same rule, and each is an ordinary one there.
- **One visit, one set of names.** The same street, house number or plate gets the same made-up one in all photos that
  somebody fixes in one go, also after going on to a stronger level. So ten photos of one corner show one name and not
  ten, and nobody sees a door that has another number in each photo. The server keeps no list for that: the app sends a
  random number that it forgets when it closes, and each name is drawn from that number and what the sign really says.
- **Every free name is as likely as any other.** One that always came first would say something whenever it is missing.

## What it still says

- After ten names a little more than half of the homes are left. A made-up name can't say nothing at all as long as it
  has to stay away from you.
- A corner of two rare names may exist nowhere, so somebody who looks it up can tell that the sign was changed. That
  doesn't tell them where it stands.
- We measured American homes only.

`python scripts/street_names.py` in [pilot/](../pilot) measures it again, for free, and `--pick` picks the American names
again.
