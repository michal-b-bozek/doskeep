# 11. Run the game's own installer on first launch

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

Games that came on diskettes were usually copied to the hard disk and run.
CD-ROM games often were not: they came with an installer that put a few files on the hard disk, and asked which sound card the machine had.
The CD-ROM edition of Dune is one: its `INSTALL.EXE` writes `C:\DUNECD\DUNE.BAT`, and the game streams its speech and video from the disc.

The sound card is a choice about the machine the game plays on, made by the person playing it.
Building a package must stay non-interactive and give the same result each time.
A first launch that went wrong must be recoverable.

DOSBox Staging can run with no window, as the check recorded in [ADR 10](0010-seed-a-writable-copy-rather-than-an-overlay-mount.md) shows, so an installer could be driven at build time.
Whether it should be is the question.

The installer, the marker and the program to run reach the launcher through `game.ini`, a file each game package holds.
A game package built by one doskeep release may be launched by a `doskeep-run` from a later one.

## Decision

1. **A recipe may name the game's own installer,** with the drive it runs from.
   On first launch, the launcher runs it inside DOSBox against the person's writable C:, with the disc mounted, before the game.
2. **A recipe names an install marker,** a file the installer leaves behind, such as `DUNECD\DUNE.BAT`.
   The launcher treats a C: drive with the marker as installed, and runs the game.
   Without the marker, it runs the installer.
   If the installer exits without leaving the marker, the launcher says so plainly rather than dropping the person at a DOS prompt.
3. **A separate setup program,** where a game has one, runs with `--setup`.
   `--install` runs the installer again and keeps the C: drive, saves included.
   `--reinstall` starts again from a clean copy, installer included.
4. **`game.ini` is a file format kept between versions.**
   `doskeep-run` reads every `game.ini` an earlier release wrote.
   A game package requires a `doskeep-runtime` at least as new as the doskeep that built it, so a newer format never meets an older reader.
   A change that drops a key or gives one a new meaning needs a new decision.

## Consequences

- The sound card choice is the person's, made in the game's own screens.
- A game's setup program, such as a `SETUP.EXE` that chooses the sound card, runs only when the person asks, with `--setup`.
- The first launch runs an installer from the early 1990s, not the game, and the launcher says so before it starts.
- The marker is a guess: an installer stopped midway may leave it without finishing.
  `--install` runs the installer again, and `--reinstall` starts from a clean copy.
- A recipe for a game with an installer needs someone to find out what its installer writes.
- `game.ini` can gain keys freely, but never lose one or change what one means.
- Upgrading doskeep never breaks an installed game package, and a game package built by a newer doskeep pulls in a newer runtime.

## Options considered

- **Run the installer at build time and package its result:** possible with no window, but one person's sound card answer would be built into a package, and it is wrong for every machine with another card.
  Driving an interactive program from a script is fragile too.
- **Reproduce each installer's effects in Python:** unbounded work for every title, and a second implementation of something the game already does.
- **Skip the installer and copy the disc's files by hand:** many installers write files that are on no disc, such as the batch file Dune's generates.
- **Pin the runtime to the exact doskeep version:** every doskeep upgrade would block or break the installed game packages until each one is rebuilt.
- **A format version in `game.ini`, checked by `doskeep-run`:** an older runtime would still fail, only at launch rather than at install.
