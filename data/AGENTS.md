# Agent operating contract: data

## Where am I?

The DOSBox Staging settings doskeep ships.
At launch, DOSBox reads `base.conf`, then the game's own `dosbox.conf`, then the player's `~/.config/doskeep/<id>.conf`.
The game's `dosbox.conf` holds the profiles its recipe names, then the recipe's own block.

## Local boundaries

- `base.conf` holds only defaults that suit every early-1990s DOS game.
  A setting that one game needs goes in its recipe.
- Every setting must be one that DOSBox Staging 0.82.2, as Fedora 43 ships it, accepts.
- Never set a CPU speed in `base.conf`: each recipe sets `cpu_cycles`, with `cpu_cycles_protected = auto`.
- Never set `cycles` anywhere; [DOSBox settings](../docs/reference/recipes.md#dosbox-settings) says why.

## Direct ownership

| Path | Responsibility |
| --- | --- |
| `base.conf` | The base config, under every game; a change here reaches every recipe |

## How to work

- `mise run test` runs the unit tests.
