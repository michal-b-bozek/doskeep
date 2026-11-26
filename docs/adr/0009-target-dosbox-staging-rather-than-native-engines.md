# 9. Target DOSBox Staging rather than native engines

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

Some DOS games have open-source reimplementations that read the original data files and run natively.
Dune II has three: Dune Dynasty, Dune Legacy and OpenDUNE.
Where one exists, it often plays better than emulation, with conveniences such as unit queues and zoom.
Most DOS games have none.

People who kept their original discs and diskettes usually want the game as it was.
Whatever engine a game package depends on must install from the distribution, or the package does not install.

Checked on 2026-11-26:

- Fedora 43 packages DOSBox Staging 0.82.2 as `dosbox-staging`;
- Debian 13 packages only DOSBox 0.74, which does not take the `--noprimaryconf` and `--nolocalconf` options doskeep uses to keep a person's own DOSBox settings out of a game;
- Flathub offers DOSBox Staging as `io.github.dosbox-staging`;
- none of Dune Dynasty, Dune Legacy or OpenDUNE is packaged by Fedora or RPM Fusion.

Checked on 2026-11-27: the Flathub build may open files only in the home folder, so it cannot read the game files and settings that packages install under `/usr/share`.

## Decision

1. **DOSBox Staging runs every game.**
   One engine and one configuration model serve any DOS title, without engine work per game.
2. **The runtime package depends on it where the distribution ships it.**
   On Fedora, `doskeep-runtime` requires `dosbox-staging`.
   On Debian it only recommends it, and the person installs DOSBox Staging some other way, outside Flatpak, such as from its own Linux download or by building it.
   A setting points doskeep at it if it is not on `PATH` as `dosbox`.
3. **The recipe format leaves room for another engine.**
   An `engine:` field could later pick a native engine for a recipe, without changing how game data is laid out.
   Until such an engine is packaged, there is no such field.

## Consequences

- One engine, one configuration model, any DOS game.
- The game plays as it did, which is the point for preserved media.
- No modern conveniences that a reimplementation offers.
- On Debian, installing doskeep needs one extra step for DOSBox, and that step is not yet tested for playing.
- If a distribution packages a native engine, a new ADR can add it through the `engine:` field.

## Options considered

- **Prefer a native engine where one exists, falling back to DOSBox:** no such engine is packaged for Fedora, so the package could not depend on it, and every user would be asked to compile one before playing.
- **Native engines only, packaging the data for an engine the user finds:** the same failure, for every game.
- **Classic DOSBox, which Debian ships:** an older engine without the options doskeep needs, and without the configuration keys the shipped settings use.
- **DOSBox-X:** a capable emulator, but not packaged by Fedora, and its configuration differs from Staging's, so the shipped settings would need a second form.
- **Flathub's DOSBox Staging, as the way to play on Debian:** it cannot read the files that game packages install, as checked above.
