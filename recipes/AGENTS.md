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
- The `id` is the name of the recipe's folder, which holds `recipe.yaml` and `icon.svg`.

## Direct ownership

| Path | Responsibility |
| --- | --- |
| `dune/recipe.yaml` | Dune, the CD-ROM edition: a CD-ROM game with an installer, which runs on first launch, and the `dualopl2` profile |
| `dune/icon.svg` | Dune's icon: original MIT artwork, lettering from a font credited in NOTICE |
| `dune2/recipe.yaml` | Dune II: a game with no installer, as a directory |
| `dune2/icon.svg` | Dune II's icon: original MIT artwork, lettering from a font credited in NOTICE |
| `polanie/recipe.yaml` | Polanie: a game with no installer, as a directory, checked against the Polish DOS release |
| `polanie/icon.svg` | Polanie's icon: original MIT artwork, lettering from a font credited in NOTICE |

## How to work

- `doskeep validate <id>` checks a recipe and its DOSBox settings, and `doskeep build <id> --source <media>` builds it.
- `mise run test` runs the checks on every shipped recipe and icon.
- A new shipped recipe adds a folder `<id>/` and two rows to the table above, one for `<id>/recipe.yaml` and one for `<id>/icon.svg`, and the rest that step 1 of [Proposing a recipe](../CONTRIBUTING.md#proposing-a-recipe) lists.
- A new recipe field goes into `src/doskeep/recipe.py` and the recipe reference in the same change.
