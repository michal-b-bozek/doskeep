# 15. Name DOSBox profiles, composed at build time

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

Every game runs under a base DOSBox configuration that suits early-1990s DOS games, and many need a few settings of their own.
A free-text DOSBox block in each recipe is the obvious place for those settings, and it invites copying.
A block that repeats the base settings looks like tuning, does nothing, and is the part most likely to be copied into the next recipe.

Any collection of game configurations is pushed towards "just add the setting to this one recipe".
A collection that gives in ends with a different, one-off block for every game, which nobody can review.

Some settings are categories: facts about the game's hardware, such as a second OPL2 sound chip or an EGA card, which many games share.
CPU speed is not: a cycle count is a number someone finds by playing the game, and it differs for nearly every title.

An installed game must keep working when the set of profiles changes.
When something goes wrong, someone needs to read the whole configuration a game runs with.

## Decision

1. **A recipe names zero or more profiles,** shared fragments of DOSBox configuration shipped with doskeep, and may add a block of its own.
2. **Profiles are categorical, never numeric.**
   A profile says what kind of hardware a game wants, and there are no speed tiers.
   The CPU speed stays in each recipe's own block.
3. **Profiles compose:** a recipe may name several, applied in order, so a game that needs two categories names both rather than needing a combined profile.
4. **The configuration is composed at build time.**
   The package holds one DOSBox configuration, the recipe's profiles then its own block, with each part labelled.
   At launch it is layered over the base config and under the person's own overrides.
5. **A name that matches no profile fails the build** and `doskeep validate`, rather than being dropped.
6. **The profiles shipped are exactly those the shipped recipes name,** and no shipped recipe repeats a setting of the base config with the same value.
   Tests check both.
   A profile names a hardware category, such as a second OPL2 chip, that more than one game is known to need, even if only one shipped recipe uses it yet.
   A setting that only one game is known to need stays in that recipe's block.

## Consequences

- A recipe's own settings are short enough to tell at a glance whether a game is ordinary.
- Reusing a name is easier than copying a block.
- An installed game holds its whole configuration and keeps working whatever happens to the profile set.
- A game's settings come from several sources, and the labelled configuration in the package shows how they combine.
- A recipe from elsewhere may name a profile this doskeep does not ship, and fails until it is added.

## Options considered

- **A free-text block in each recipe as the only mechanism, relying on review:** nothing in the format resists copying.
- **Profiles looked up at launch:** smaller packages, but a change to a profile would change installed games, and a removed profile would break them.
- **Tiered presets for everything, CPU speed included:** rounding CPU speeds into a few tiers discards the one thing someone learned by playing the game.
- **Speculative profiles for categories no recipe uses yet:** they go untested, and set a pattern nobody has needed.
