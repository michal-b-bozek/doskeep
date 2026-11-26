# Agent operating contract: recipes

## Where am I?

The recipes doskeep ships: one folder per game, named after its id, holding `recipe.yaml`, which says where the game sits in its media, what to run, and how to tune DOSBox for it, and `icon.svg`, its icon.
Recipes hold instructions, never game data, so they can be shared.
The schema is in [docs/reference/recipes.md](../docs/reference/recipes.md).

## Local boundaries

- A shipped recipe, and its icon, meet every rule in [Proposing a recipe](../CONTRIBUTING.md#proposing-a-recipe); `tests/unit/test_shipped_recipes.py` checks the rules a program can.
- Check `exec`, `workdir` and `marker` against real media, with `doskeep inspect`, before trusting them.
  Never invent them from memory or from another release of the game.
- `maturity` is honest: never raise it for a person, and never invent a name for `provenance.verified-by`.
- The CPU speed stays in the recipe.
  A setting `data/base.conf` already has with the same value does not belong in `dosbox_conf`, and a setting for a class of games belongs in a profile under `data/profiles/`.
- The `id` becomes the command `doskeep-<id>` and a path component, so it is lowercase letters, digits and dashes.
- A new recipe adds a row to the README's Tested games table.
- A shipped recipe has its own icon, named `icon.svg` in the recipe's folder, which is original artwork under the MIT licence.
  It takes nothing from the game: no box art, logo, screenshot or sprite, traced or copied.
  Lettering may echo a title's style, such as its colours and the kind of letters, but its letters come from a font under the SIL Open Font License, named in a comment in the file.
  It is a self-contained 128 by 128 SVG, with no script, no raster image and no link to another file.

## Direct ownership

| Path | Responsibility |
| --- | --- |
| `dune/recipe.yaml` | Dune, the CD-ROM edition: a CD-ROM game with an installer, which runs on first launch, and the `dualopl2` profile |
| `dune2/recipe.yaml` | Dune II: a game with no installer, as a directory |
| `polanie/recipe.yaml` | Polanie: a game with no installer, as a directory, checked against the Polish DOS release |
| `dune/icon.svg` | The Dune recipe's own icon |
| `dune2/icon.svg` | The Dune II recipe's own icon |
| `polanie/icon.svg` | The Polanie recipe's own icon |

## How to work

- `doskeep validate <id>` checks a recipe and its DOSBox settings, and `doskeep build <id> --source <media>` builds it.
- `mise run test` runs the checks on every shipped recipe and icon.
- A new shipped recipe also adds its id to `test_the_shipped_games_are_exactly_these` in `tests/unit/test_shipped_recipes.py`, a folder `<id>/` and two rows to the table above, one for `<id>/recipe.yaml` and one for `<id>/icon.svg`, and a row to the README's tested-games table.
- A new recipe field goes into `src/doskeep/recipe.py` and the recipe reference in the same change.
