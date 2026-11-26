# DOSBox profiles

A profile is a named block of DOSBox settings for a kind of game.
A recipe names the profiles it needs, such as:

```yaml
dosbox_profiles: [dualopl2]
```

When doskeep builds the package, it writes them, in the recipe's order, into the game's `dosbox.conf`, before the recipe's own `dosbox_conf`.
At launch, DOSBox reads `base.conf` underneath them.

The combined settings go into the game's package, so an installed game keeps working when the profiles change.

## Rules

- **Every shipped profile is named by a shipped recipe, and every profile a shipped recipe names is shipped.**
  A unit test checks both directions.
  Add a profile when a recipe needs it, not before.
- **A profile names a hardware category, never a number.**
  "This game's music was written for two OPL2 chips", the sound chips of early sound cards, is a fact about the game's hardware.
  A CPU speed such as `cpu_cycles = 18500` is a number someone tuned by playing, so it stays in the recipe.
- **A profile does not repeat `base.conf`.**
  It applies on top of `base.conf`, so it sets only what differs.
  `dualopl2.conf` changes `oplmode`, and leaves `sbtype` to `base.conf`.
- **A profile is for hardware that more than one game is known to need, even if only one shipped recipe uses it so far.**
  One game's unusual setting stays in its recipe ([ADR 15](../../docs/adr/0015-name-dosbox-profiles-composed-at-build-time.md)).

## Shipped profiles

| Profile | For |
| --- | --- |
| `dualopl2` | Games whose music was written for two OPL2 chips, where DOSBox's automatic choice of an OPL3 chip changes how the music sounds |
