# Layout and configuration

## Installed layout

| Path | Contents |
| --- | --- |
| `/usr/share/doskeep/recipes/<id>/` | A shipped recipe's folder: `recipe.yaml`, and its icon, `icon.svg` |
| `/usr/share/doskeep/profiles/` | The DOSBox profiles that recipes name |
| `/usr/share/doskeep/base.conf` | The base config, the DOSBox settings every game starts from |
| `/usr/share/doskeep/lib/` (RPM) | doskeep's private Python package and metadata, outside `site-packages` so Fedora Python upgrades do not erase `doskeep-runtime` or game packages ([ADR 18](../adr/0018-publish-doskeeps-packages-as-release-files.md)) |
| `/usr/share/doskeep/games/<id>/game.ini` | What `doskeep-run` mounts and runs |
| `/usr/share/doskeep/games/<id>/dosbox.conf` | The game's DOSBox settings: its profiles, then its recipe's own block, combined when the package was built |
| `/usr/share/doskeep/games/<id>/data/` | The files of a game with no installer, read-only |
| `/usr/share/doskeep/games/<id>/media/` | The disc image of a CD-ROM game, read-only and never copied |
| `/usr/bin/doskeep-<id>` (RPM), `/usr/games/doskeep-<id>` (deb) | The game's command, which runs `doskeep-run <id>`; Debian Policy 11.11 puts games in `/usr/games` |
| `/usr/share/man/man6/doskeep-<id>.6` | The game's man page, `doskeep-<id>(6)` |
| `/usr/share/applications/doskeep-<id>.desktop` | The menu entry |
| `/usr/share/metainfo/io.github.michal_b_bozek.doskeep.<id>.metainfo.xml` | The description that software centres show (AppStream metadata) |
| `/usr/share/icons/hicolor/<size>/apps/doskeep-<id>.png` | The game's icon, when its recipe names one in the media that converts |
| `/usr/share/icons/hicolor/scalable/apps/doskeep-<id>.svg` | The recipe's own icon, when the media gives none ([Icons](recipes.md#icons)) |
| `/usr/share/licenses/doskeep-game-<id>/LICENSE.icon` (RPM) | The licence of a shipped recipe's icon, only when the package holds one ([Icons](recipes.md#icons)) |
| `/usr/share/doc/doskeep-game-<id>/copyright` (deb) | The package's licences, with a stanza for a shipped recipe's icon when the package holds one ([Icons](recipes.md#icons)) |

Each game package is named `doskeep-game-<id>`.
It is built for every architecture (`noarch`), depends on a `doskeep-runtime` at least as new as the doskeep that built it, and has the recipe's licence, `LicenseRef-Proprietary-Game-Data` unless the recipe sets another.
A package that holds the icon of a recipe doskeep ships also names MIT, for that icon; an icon beside any other recipe takes the package's own licence ([Icons](recipes.md#icons)).
Game commands start with `doskeep-` because game titles clash with other commands, such as `/usr/bin/dune` ([ADR 12](../adr/0012-prefix-game-commands-with-doskeep.md)).

## game.ini

`game.ini` tells `doskeep-run` how to start a game.
doskeep writes it when it builds the package, from the recipe.
It is an INI file, and `doskeep-run` reads every `game.ini` an earlier release wrote ([ADR 11](../adr/0011-run-the-games-own-installer-on-first-launch.md)).

| Section | Key | Meaning |
| --- | --- | --- |
| `[game]` | `id` | The game id; required, and it must match the game's folder name |
| `[game]` | `name` | The game's name; the id when missing |
| `[game]` | `longname` | The title `doskeep-run` shows; the name when missing |
| `[media]` | `type` | `tree` for a game with no installer, or `disc` for a CD-ROM game; `tree` when missing, and any other value fails |
| `[media]` | `tree` | The folder of a `tree` game's files, beside `game.ini`; `data` when missing |
| `[media]` | `image` | The disc image, beside `game.ini`, such as `media/game.iso`, mounted as D: |
| `[install]` | `drive` | The drive the installer runs from; `D` when missing |
| `[install]` | `exec` | The installer, run on the first launch and with `--install` |
| `[install]` | `marker` | The DOS path on C: that shows the installer has run; needs `exec` |
| `[setup]` | `workdir` | The folder on C: the setup program runs in; the `[run]` folder when missing |
| `[setup]` | `exec` | The setup program, run with `--setup` |
| `[run]` | `workdir` | The folder on C: the game runs in; the root of C: when missing |
| `[run]` | `exec` | The program that starts the game; required |

The `[install]` and `[setup]` sections are there only when the recipe names an installer or a setup program.
A program whose name ends in `.bat` runs with `CALL`.

## Per-user paths

| Path | Contents |
| --- | --- |
| `$XDG_DATA_HOME/doskeep/<id>/c/` | The game's C: drive folder, where your saves are; `~/.local/share/doskeep/<id>/c/` by default |
| `$XDG_CONFIG_HOME/doskeep/<id>.conf` | Your own DOSBox settings for the game, applied last; `~/.config/doskeep/<id>.conf` by default |

The game's C: drive folder is a folder of yours that DOSBox mounts as C: whenever the game runs.
On the first launch of a game with no installer, `doskeep-run` copies the game's files into it and makes them writable by you.
DOSBox then mounts that copy, and the packaged files are never written to ([ADR 10](../adr/0010-seed-a-writable-copy-rather-than-an-overlay-mount.md)).
A game with an installer starts with an empty C: drive folder, which its installer fills.

## Environment variables

doskeep reads these variables once, when a command starts.
A bad value fails the command at once, naming the variable, before anything else happens.
A variable set to an empty value counts as unset.

| Variable | Default | Meaning |
| --- | --- | --- |
| `DOSKEEP_RECIPE_DIR` | | Directories to search for recipes before the packaged ones, separated by `:`; each must be a directory ([ADR 14](../adr/0014-layer-recipe-directories-and-validate-them.md)) |
| `DOSKEEP_PROFILE_DIR` | `data/profiles` in the current folder, if it exists, else `/usr/share/doskeep/profiles` | The one directory of profiles; it replaces the default and must be a directory |
| `DOSKEEP_GAMES_DIR` | `/usr/share/doskeep/games` | Where installed games are looked up |
| `DOSKEEP_BASE_CONF` | `/usr/share/doskeep/base.conf` | The base config |
| `DOSKEEP_DOSBOX` | `dosbox` | The DOSBox program, run directly rather than through a shell; point it at a wrapper script to add arguments |
| `DOSKEEP_LOG_LEVEL` | `warning` | `debug`, `info`, `warning` or `error`, in any case; `--verbose` overrides it with `info` |
| `XDG_DATA_HOME` | `~/.local/share` | Where the games' C: drive folders are; a relative path is ignored |
| `XDG_CONFIG_HOME` | `~/.config` | Where your own DOSBox settings are read from; a relative path is ignored |
| `DEBFULLNAME`, `DEBEMAIL` | | Who built a game package, for the RPM `Packager` and the deb `Maintainer` |
| `NAME`, `EMAIL` | | The same, read when the two above are unset |

doskeep searches for recipes in this order:

1. the directories in `DOSKEEP_RECIPE_DIR`, in the order given;
2. `recipes` in the current folder;
3. `/usr/share/doskeep/recipes`.

A directory named twice is searched once.

The packager is written as `Name <email>`.
Each half comes from the first variable that sets it, and then from `git config user.name` and `user.email`.
When either half is still missing, the packager is `doskeep <doskeep@localhost>`.

`doskeep validate` runs DOSBox with `SDL_VIDEODRIVER=offscreen`.
DOSBox then opens no window, but still checks the display, render and CPU settings it would skip with no video driver.
Everywhere else, doskeep leaves your own `SDL_VIDEODRIVER` alone.

`doskeep-run` passes its environment on to DOSBox.
It adds `SDL_VIDEO_X11_WMCLASS`, `SDL_VIDEO_WAYLAND_WMCLASS` and `SDL_APP_ID`, each set to `doskeep-<id>`, so the game's window groups with its own menu entry.

## DOSBox configuration layers

DOSBox reads three layers, and a later layer wins over an earlier one:

1. `base.conf`: the base config, defaults for every early-1990s DOS game.
2. The game's `dosbox.conf`: the profiles its recipe names, in the recipe's order, then the recipe's own `dosbox_conf`, combined when the package was built.
3. `~/.config/doskeep/<id>.conf`: your own settings.

A layer that does not exist is left out.
DOSBox always gets `--noprimaryconf --nolocalconf`, so DOSBox's own configuration files cannot change how a game runs.
When the current folder holds `data/base.conf`, as a clone does, `doskeep validate` checks that file unless `DOSKEEP_BASE_CONF` is set.
`doskeep-run` never reads the current folder.

To change a game's speed for yourself, write `cpu_cycles` in your own file, and `cpu_cycles_protected` too if you want protected mode to run at another speed; [DOSBox settings](recipes.md#dosbox-settings) says why never to write `cycles`.

`doskeep-run` and its flags are described in [Commands](commands.md#doskeep-run).
