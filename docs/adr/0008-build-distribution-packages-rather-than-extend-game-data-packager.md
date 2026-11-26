# 8. Build distribution packages rather than extend game-data-packager

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

doskeep's aim is to run DOS games a person owns under DOSBox, installed and removed like any other package on Fedora and Debian, with the game in the applications menu.
Debian's [game-data-packager](https://wiki.debian.org/Games/GameDataPackager) already turns game media that may not be redistributed into distribution packages.
It is packaged for Fedora in RPM Fusion and can emit `.rpm` files, so a second tool in the same space needs a reason.

Checked against RPM Fusion's `game-data-packager` 76-5.fc43, the package rather than its documentation:

- it ships 261 recipes, and none of them uses its DOSBox plugin: they hand the game to engines such as ScummVM, Doom ports, a Z-machine and ECWolf;
- its DOSBox code is marked by its author as a proof of concept, and emits packages that depend on a `dosgame` runtime the Fedora build does not ship, so they would not install;
- its one Dune recipe, for Dune II, installs data for the Dune Legacy engine, which neither Fedora nor RPM Fusion packages, and there is no recipe for the first Dune.

game-data-packager's central idea holds regardless: a recipe holds no game data and can be shared, while the package built from it holds nothing else and cannot.

## Decision

1. **doskeep is a focused tool for the DOSBox case,** building RPM packages for Fedora and deb packages for Debian (Ubuntu unchecked) from one recipe format.
2. **Recipes are shareable; game data is not.**
   A recipe describes where a game's files sit in its media and how to run them, and holds nothing from the game itself.
   doskeep builds each package on the machine of the person who owns the media, and the project never distributes one.
3. **game-data-packager stays the answer where it fits.**
   For the games it supports through a native engine, such as ScummVM adventures, id shooters and Infocom titles, the README sends people to it.

## Consequences

- A small tool that does one thing on two distribution families, and works on both.
- Two tools sit in adjacent space; the README draws the line between them.
- doskeep owns its packaging for two formats, and the tests must show each one installs.

## Options considered

- **Add DOSBox recipes to game-data-packager:** its DOSBox path would need a new runtime and a rework, not a recipe, and its packages on Fedora would still need a runtime the distribution does not ship.
- **Fix game-data-packager's DOSBox support upstream first:** the right long-term contribution, but a much larger change in someone else's project, with no working result for Fedora until it lands.
- **Hand-written spec and control files per game:** each game repeats the same packaging, and a fix reaches only the files someone remembers to edit.
- **No packages, a launcher over a folder of games:** nothing appears in the menu or comes off with the package manager, and the game's files sit wherever they were copied.
