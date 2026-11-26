# Agent operating contract: data

## Where am I?

The DOSBox Staging settings doskeep ships.
At launch, DOSBox reads `base.conf`, then the game's own `dosbox.conf`, then the player's `~/.config/doskeep/<id>.conf`.
The game's `dosbox.conf` holds the profiles its recipe names, then the recipe's own block.

## Local boundaries

- `base.conf` holds only defaults that suit every early-1990s DOS game.
  A setting that one game needs goes in its recipe.
- Every setting must be one that DOSBox Staging 0.82.2, as Fedora 43 ships it, accepts; check with `doskeep validate`.
- Never set a CPU speed in `base.conf`: each recipe sets `cpu_cycles`, with `cpu_cycles_protected = auto`.
- Never set `cycles` anywhere; [DOSBox settings](../docs/reference/recipes.md#dosbox-settings) says why.
- Profiles follow the rules in [profiles/README.md](profiles/README.md): each names a hardware category, never a number, each is named by a shipped recipe, and none repeats `base.conf`.

## Direct ownership

| Path | Responsibility |
| --- | --- |
| `base.conf` | The base config, under every game; a change here reaches every recipe |
| `profiles/dualopl2.conf` | The profile for games whose music was written for two OPL2 chips |
| `profiles/README.md` | The rules for adding or changing a profile |

## How to work

- `doskeep validate <recipe>` checks `base.conf`, and a recipe's combined settings, against the installed DOSBox.
  From a checkout, it reads `data/base.conf` and `data/profiles/`.
- `mise run test` runs the unit tests.
  `tests/unit/test_shipped_recipes.py` checks that the shipped profiles are the same set as the ones the recipes name, and that no profile or recipe repeats a `base.conf` setting.
