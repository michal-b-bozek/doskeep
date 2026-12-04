# How doskeep is put together, and why

## The problem

DOS games are usually kept as a folder somewhere, and started with a DOSBox command line that someone has to remember.
That works, but it does not survive a reinstall of the system, and it does not put the game in the applications menu.
Each game's settings also have to be found again from scratch.

doskeep makes each game a package.
Its settings live in a recipe, under version control.
Its files install read-only under `/usr/share`, and its saves live in your home directory.
The whole game comes off again with `dnf remove` or `apt remove`.

## Why it exists

doskeep was made for games that were bought on diskettes and CD-ROMs in the early 1990s, and are still owned.
Media of that age wears out: magnetic diskettes lose their data, and pressed discs decay.
A game copied off in time, as a directory, an archive or a disc image, is safe.
But a folder of old files is not a game you can start from the menu.

doskeep packages media you supply, and nothing else ([ADR 13](../adr/0013-doskeep-never-uses-the-network-it-packages-only-media-you-supply.md)).
It never uses the network, so it cannot be used to fetch a game.
Recipes can be shared freely, because they hold no game data.
The packages built from them cannot be shared, because they hold the game.

## What already existed

Debian's [game-data-packager](https://wiki.debian.org/Games/GameDataPackager) is the closest earlier tool, and the model for doskeep's recipes.
If it supports your game through a native engine, such as ScummVM or a Doom engine, use it instead.
Its DOSBox support is an unfinished experiment that no recipe uses, and doskeep fills that gap; [ADR 8](../adr/0008-build-distribution-packages-rather-than-extend-game-data-packager.md) has the evidence.

Some games have modern rewrites of their engine, such as Dune Dynasty, Dune Legacy and OpenDUNE for Dune II.
doskeep runs the original game under DOSBox Staging instead, for any title ([ADR 9](../adr/0009-target-dosbox-staging-rather-than-native-engines.md)).

## The pieces

doskeep is a library with two thin command-line front ends, `doskeep` and `doskeep-run`.
Each front end reads the arguments and the settings, sets up logging, calls the library, prints the results, and turns errors into exit statuses.
The library modules take values and raise their own errors.
Apart from `config.py`, which reads the settings once, they never print, exit or read the environment.

- **`config.py`** reads the environment once, with two narrow exceptions, into one settings object that cannot change, and fails with the variable's name before anything else happens.
  A test checks that no other module reads the environment.
- **`recipe.py`** loads a recipe into typed values.
  A recipe is where data of any shape enters doskeep, from outside, so this is the one place that checks rather than assumes.
  It reports each bad field against its file and field.
- **`builder.py`** turns a recipe and your media into a build folder: the files a package will hold.
  It finds the game in whatever you supplied, matches DOS paths ignoring case, unpacks archives safely, and converts an icon or takes the recipe's own.
  It combines the DOSBox settings, and writes `game.ini`, the menu entry, the software-centre metadata and the man page.
  It knows nothing about any package format, so one build folder serves both formats.
- **`packaging/`** wraps the build folder in a package: `rpm.py` runs `rpmbuild`, and `deb.py` runs `dpkg-deb`.
  `packaging/` picks the format from `--format`, or from the system it runs on.
  A third format would be one more module here, and nothing else.
- **`lint.py`** checks a game's combined DOSBox settings for `doskeep validate`.
  It runs the installed DOSBox over them with no window and reads back what DOSBox says.
  It also reads the text for faults that DOSBox would pass over in silence.
- **`game.py`** is the library that `doskeep-run`, the launcher, uses.
  It reads `game.ini`, copies a game with no installer to the game's C: drive folder, chooses what to run (the installer, the setup program or the game), and builds the DOSBox command line.
- **`command.py`** holds what the two front ends share: plain-text help and errors, and the exit statuses.
- **`cli.py`** is the `doskeep` command.
  **`launcher.py`** is only the front end of `doskeep-run`, the launcher, which every game's `doskeep-<id>` command calls.

In the diagram, a solid arrow points from a module to one it calls, and a dotted arrow shows where files go.

```mermaid
flowchart LR
  you([You]) --> cli["doskeep<br/>cli.py"]
  you --> wrap["doskeep-ID<br/>command"]
  wrap --> run["doskeep-run<br/>launcher.py"]
  cli --> command["command.py<br/>help, errors, exit statuses"]
  run --> command
  cli --> config["config.py<br/>settings"]
  run --> config
  cli --> recipe["recipe.py<br/>load and check the YAML"]
  cli --> builder["builder.py<br/>find the game, fill a build folder"]
  cli --> pack["packaging/<br/>rpm.py, deb.py"]
  cli --> lint["lint.py<br/>check the DOSBox settings"]
  pack --> builder
  lint --> builder
  media[("your media<br/>directory, archive, disc image")] -.-> builder
  pack -.-> pkg[("doskeep-game-ID<br/>RPM or deb")]
  pkg -. "dnf or apt install" .-> run
  run --> game["game.py<br/>what to run, DOSBox command line"]
  lint --> dosbox["DOSBox Staging"]
  game --> dosbox
```

The package is the only link between building a game and running it.
It holds the game's files or disc image, `game.ini`, and all the DOSBox settings the recipe asked for.
doskeep combines those settings when it builds the package, from named profiles and the recipe's own block ([ADR 15](../adr/0015-name-dosbox-profiles-composed-at-build-time.md)).
At launch, DOSBox reads the shared base config first, then the package's settings, then your own.

Each game gets a C: drive folder in your data directory, which DOSBox mounts as C: ([ADR 10](../adr/0010-seed-a-writable-copy-rather-than-an-overlay-mount.md)).
For a game with no installer, the launcher copies the packaged files there on the first launch.
For a CD-ROM game, that folder starts empty, and the launcher first runs the game's own installer, so the choice of sound card is yours ([ADR 11](../adr/0011-run-the-games-own-installer-on-first-launch.md)).

Every decision behind this shape is in the [decision records](../adr/README.md).

## How it is tested

There are two kinds of test.

The unit tests, in `tests/unit/`, follow the package module by module.
They cover the logic that can be tested on its own: recipe checks, settings, DOS path matching, finding a game in its media, safe unpacking, the files the builder writes, both package formats, what a launch runs, and the DOSBox command line.
Some tests guard rules that span several files:

- only `config.py` reads the environment;
- no module imports a network library;
- the shipped profiles are exactly the ones the recipes name;
- the version and the licence agree everywhere they are written.

The container tests, one on Fedora 43 and one on Debian 13, are the main check.
In a fresh container, each builds doskeep's own packages, and installs them with the distribution's own dependencies.
It then builds games with the installed doskeep and installs them.
On Fedora, which packages DOSBox Staging, it also runs them in DOSBox with no window.
The tests use the installed commands rather than the Python modules, so a fault in the packaging cannot hide.
A release publishes the very packages these tests built, installed and passed ([ADR 18](../adr/0018-publish-doskeeps-packages-as-release-files.md)).

DOSBox Staging runs with no window (headless) under `SDL_VIDEODRIVER=offscreen`, with mouse capture turned off.
The Fedora tests start each game's DOSBox settings that way, and fail if DOSBox reports any setting as invalid.
`doskeep validate` asks DOSBox the same question about a recipe.
That shows that DOSBox starts and accepts the settings doskeep wrote, not that a game plays.
Nothing reads back what DOSBox draws, so whether a game really plays is still checked by a person at a desktop, and recorded in the recipe's `maturity`.
